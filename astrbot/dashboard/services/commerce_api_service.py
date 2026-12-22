from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, nullcontext
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from cryptography.fernet import Fernet, InvalidToken

from astrbot.core.utils.astrbot_path import get_astrbot_data_path

# Verified against docs.justoneapi.com OpenAPI definitions.
ENDPOINTS = {
    ("taobao", "search"): "/api/taobao/search-item-list/v2",
    ("taobao", "search_v1"): "/api/taobao/search-item-list/v1",
    ("taobao", "detail"): "/api/taobao/get-item-detail/v2",
    ("taobao", "reviews"): "/api/taobao/get-item-comment/v3",
    ("taobao", "questions"): "/api/taobao/get-social-feed/v1",
    ("taobao", "sales"): "/api/taobao/get-item-sale/v1",
    ("jd", "search"): "/api/jd/search-item-list/v1",
    ("jd", "detail"): "/api/jd/get-item-detail/v3",
    ("jd", "price"): "/api/jd/get-item-price/v2",
    ("jd", "reviews"): "/api/jd/get-item-comments/v1",
    ("douyin", "search"): "/api/douyin/search-video/v4",
    ("douyin", "detail"): "/api/douyin/get-video-detail/v2",
    ("douyin", "comments"): "/api/douyin/get-video-comment/v1",
    ("xiaohongshu", "search"): "/api/xiaohongshu/search-note/v2",
    ("xiaohongshu", "detail"): "/api/xiaohongshu/get-note-detail/v1",
    ("xiaohongshu", "comments"): "/api/xiaohongshu/get-note-comment/v2",
}
ERROR_MESSAGES = {
    100: "Just API 密钥无效或已失效",
    101: "Just API 密钥未激活",
    301: "商品数据采集失败，请稍后手动重试",
    302: "JustOne 请求频率超限，请稍后重试",
    303: "JustOne 每日配额已用完",
    400: "JustOne 请求参数错误",
    404: "未找到商品数据",
    500: "JustOne 服务内部错误",
    503: "JustOne 服务暂时不可用",
    600: "JustOne 账户没有此接口的权限",
    601: "JustOne 账户余额不足",
    602: "Just API TOKEN 消费限额已达到",
}


class CommerceApiError(ValueError):
    def __init__(
        self,
        message: str,
        status_code: int = 422,
        *,
        upstream_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        self.upstream_code = upstream_code
        self.retryable = retryable
        super().__init__(message)
        self.status_code = status_code


def _redact(value: Any, secrets: list[str]) -> Any:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]"
            if key.lower()
            in {
                "token",
                "api_key",
                "apikey",
                "authorization",
                "just_api_key",
                "tik_api_key",
                "tikhub_api_key",
            }
            else _redact(item, secrets)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item, secrets) for item in value]
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, "[REDACTED]").replace(
                    quote(secret, safe=""), "[REDACTED]"
                )
    return value


class CommerceApiService:
    """Encrypted local credentials and documented JustOne commerce endpoints."""

    def __init__(
        self,
        root: Path | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.root = (
            root if root is not None else Path(get_astrbot_data_path()) / "commerce_api"
        )
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.key_path = self.root / ".credential-key"
        self.config_path = self.root / "config.json"
        self._lock = threading.RLock()
        self._transport = transport

    def _fernet(self) -> Fernet:
        if not self.key_path.exists():
            if self.config_path.exists():
                raise CommerceApiError(
                    "密钥加密文件丢失，请恢复 commerce_api/.credential-key", 500
                )
            try:
                fd = os.open(self.key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(Fernet.generate_key())
            except FileExistsError:
                pass
        return Fernet(self.key_path.read_bytes())

    def _read(self) -> dict[str, Any]:
        if not self.config_path.exists():
            return {}
        try:
            data = json.loads(self.config_path.read_text("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Invalid configuration")
            fernet = self._fernet()
            for field in ("just_api_key", "tik_api_key", "tikhub_api_key"):
                if data.get(field):
                    data[field] = fernet.decrypt(data[field].encode()).decode()
            return data
        except (OSError, ValueError, InvalidToken, AttributeError) as exc:
            if isinstance(exc, CommerceApiError):
                raise
            raise CommerceApiError(
                "API 配置无法解密，请检查配置文件与加密文件是否匹配", 500
            ) from None

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            current = self._read()
            fernet = self._fernet()
            for field in ("just_api_key", "tik_api_key", "tikhub_api_key"):
                if field in payload and payload[field] is not None:
                    current[field] = str(payload[field]).strip()
            # Retain compatibility with configurations saved by the initial implementation.
            for field in ("model_config", "image_prompt"):
                if payload.get(field) is not None:
                    current[field] = payload[field]
            stored = dict(current)
            for field in ("just_api_key", "tik_api_key", "tikhub_api_key"):
                if stored.get(field):
                    stored[field] = fernet.encrypt(stored[field].encode()).decode()
            fd, filename = tempfile.mkstemp(dir=self.root, suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(stored, stream, ensure_ascii=False)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(filename, self.config_path)
            finally:
                Path(filename).unlink(missing_ok=True)
            return self.public_config()

    def public_config(self) -> dict[str, Any]:
        with self._lock:
            data = self._read()
        return {
            "just_api_key_set": bool(data.get("just_api_key")),
            "tik_api_key_set": bool(data.get("tik_api_key")),
            "tikhub_api_key_set": bool(data.get("tikhub_api_key")),
        }

    def get_secret(self, field: str) -> str:
        """Read a stored credential for server-side integrations only."""
        if field not in {"just_api_key", "tik_api_key", "tikhub_api_key"}:
            raise ValueError("Unsupported credential field")
        with self._lock:
            return str(self._read().get(field) or "")

    @asynccontextmanager
    async def batch_queries(
        self,
    ) -> AsyncIterator[Callable[[str, str, dict[str, Any]], Awaitable[Any]]]:
        """一个采集任务复用连接，任务结束或取消时关闭，不跨账户共享客户端。"""
        async with httpx.AsyncClient(timeout=120, transport=self._transport) as client:
            yield partial(self.query, _client=client)

    async def query(
        self,
        platform: str,
        action: str,
        params: dict[str, Any],
        *,
        _client: httpx.AsyncClient | None = None,
    ) -> Any:
        platform = "taobao" if platform == "tmall" else platform
        endpoint = ENDPOINTS.get((platform, action))
        if endpoint is None:
            raise CommerceApiError("不支持的平台或查询类型")
        params = dict(params)
        # Accept the old UI parameter while emitting the documented itemId field.
        if "item_id" in params:
            params.setdefault("itemId", params.pop("item_id"))
        if platform == "jd" and action == "price" and "itemId" in params:
            params.setdefault("itemIds", params.pop("itemId"))
        if platform == "douyin" and action == "detail" and "awemeId" in params:
            params.setdefault("videoId", params.pop("awemeId"))
        required = (
            "keyword"
            if action in {"search", "search_v1"}
            else "itemIds"
            if action == "price"
            else "videoId"
            if platform == "douyin" and action == "detail"
            else "awemeId"
            if platform == "douyin" and action == "comments"
            else "noteId"
            if platform == "xiaohongshu" and action in {"detail", "comments"}
            else "itemId"
        )
        allowed = {required}
        if action in {"search", "search_v1", "reviews", "questions"} or (
            platform == "douyin" and action == "comments"
        ):
            allowed.add("page")
        if platform == "douyin" and action == "search":
            allowed.update({"searchId", "sortType"})
        elif platform == "xiaohongshu" and action == "search":
            allowed.update({"sort", "noteType", "noteTime"})
        if platform == "xiaohongshu" and action == "comments":
            allowed.add("lastCursor")
        if platform == "taobao" and action == "reviews":
            allowed.add("orderType")
        if set(params) - allowed:
            raise CommerceApiError("查询包含不支持的参数")
        value = params.get(required)
        if (
            not isinstance(value, (str, int))
            or isinstance(value, bool)
            or not str(value).strip()
        ):
            raise CommerceApiError(f"请提供 {required}")
        params[required] = str(value).strip()
        if required == "keyword":
            if len(params[required]) > 200:
                raise CommerceApiError("关键词不能超过 200 个字符")
        elif required == "itemIds":
            if not re.fullmatch(r"\d+(,\d+){0,9}", params[required]):
                raise CommerceApiError(
                    "京东价格查询需提供 1 至 10 个数字商品 ID，以逗号分隔"
                )
        elif required not in {"keyword", "searchId", "lastCursor"} and not re.fullmatch(
            r"[A-Za-z0-9_-]{1,80}", params[required]
        ):
            raise CommerceApiError("内容或商品 ID 格式无效")
        if "page" in params:
            if not re.fullmatch(r"[1-9]\d{0,5}", str(params["page"])):
                raise CommerceApiError("页码必须为正整数")
            params["page"] = int(params["page"])
        if params.get("orderType", "feedbackdate") not in {"feedbackdate", "general"}:
            raise CommerceApiError("评价排序仅支持 feedbackdate 或 general")
        for name in ("searchId", "lastCursor"):
            if name in params:
                value = str(params[name])
                if (
                    not value.strip()
                    or len(value) > 1000
                    or any(ord(c) < 32 for c in value)
                ):
                    raise CommerceApiError(f"{name} 无效")
                params[name] = value
        if "sortType" in params and str(params["sortType"]) not in {"_0", "_1", "_2"}:
            raise CommerceApiError("抖音 sortType 仅支持 _0、_1 或 _2")
        if "sort" in params and str(params["sort"]) not in {
            "general",
            "popularity_descending",
            "time_descending",
        }:
            raise CommerceApiError("小红书排序方式无效")
        for name in ("noteType", "noteTime"):
            if name in params and len(str(params[name])) > 40:
                raise CommerceApiError(f"{name} 过长")
        with self._lock:
            config = self._read()
        key = config.get("just_api_key")
        if not key:
            raise CommerceApiError("请先在配置文件 → 模型配置中保存 JustOneAPI 密钥")
        try:
            async with (
                nullcontext(_client)
                if _client is not None
                else httpx.AsyncClient(timeout=120, transport=self._transport)
            ) as client:
                response = await client.get(
                    "https://api.justoneapi.com" + endpoint,
                    params={**params, "token": key},
                )
                response.raise_for_status()
                result = response.json()
        except httpx.TimeoutException:
            raise CommerceApiError("采集服务响应超时", 504, retryable=True) from None
        except httpx.HTTPStatusError as exc:
            raise CommerceApiError(
                f"JustOne 服务返回 HTTP {exc.response.status_code}，请检查账户状态或稍后重试",
                502,
                upstream_code=302 if exc.response.status_code == 429 else None,
                retryable=exc.response.status_code in {408, 500, 502, 503, 504},
            ) from None
        except httpx.RequestError:
            raise CommerceApiError("采集服务连接中断", 502, retryable=True) from None
        except ValueError:
            raise CommerceApiError("JustOne 返回了无法解析的响应", 502) from None
        if not isinstance(result, dict) or "code" not in result:
            raise CommerceApiError("JustOne 响应缺少业务状态码", 502)
        if str(result["code"]) != "0":
            code = (
                int(result["code"])
                if re.fullmatch(r"[0-9]{1,5}", str(result["code"]))
                else None
            )
            message = ERROR_MESSAGES.get(
                code, "JustOne 未能完成查询，请检查账户或稍后重试"
            )
            raise CommerceApiError(message, 502, upstream_code=code)
        return _redact(
            result,
            [key, config.get("tik_api_key", ""), config.get("tikhub_api_key", "")],
        )
