"""竞品内容扫描：真实数据采集（JustOneAPI / 轻量 URL 抓取 / 标准 opencli / 深度 TikHub）。

本模块只负责采集与结构化，不调用生成模型，也不编造数据：
所有条目都来自实际 HTTP 响应或 opencli 输出，并保留来源渠道与原始链接。
"""

from __future__ import annotations

import asyncio
import contextlib
import html
import json
import os
import re
import shutil
import time
import uuid
from collections.abc import Coroutine
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode, urlparse

import httpx

from .pharma_competitor_scope import ProductScope, has_reply_text

COMPETITOR_PLATFORMS = {
    "douyin": "抖音",
    "xiaohongshu": "小红书",
    "zhihu": "知乎",
    "ecommerce": "电商",
    "taobao": "淘宝/天猫",
    "jd": "京东",
}
COMPETITOR_MODES = {
    "light": "轻量（公开页面抓取）",
    "standard": "标准（opencli 采集）",
    "deep": "深度（TikHub API）",
    "justone": "Just API 实时采集",
}
COMPETITOR_ITEM_LIMIT = 1500
# 单次扫描共享请求额度，避免每件商品或每个平台各自开满连接。
JUSTONE_CONCURRENCY = 6
JUSTONE_PLATFORM_CONCURRENCY = 4
JUSTONE_REQUEST_SECONDS = 45
JUSTONE_RETRY_DELAY = 0.6
# 每个平台/接口独立计算，避免某类上游错误挤掉其他接口的重试。
JUSTONE_RETRY_LIMIT = 8
# 前端请求上限为 300 秒，给合并、写盘和返回结果留出时间。
JUSTONE_SCAN_SECONDS = 270
# 搜索翻页上限：单页约 10~20 条，5 页足够覆盖每词最多 50 条
TIKHUB_SEARCH_MAX_PAGES = 5
# api.tikhub.dev 为国内可直连域名，优先使用；api.tikhub.io 在国内常连接超时或响应体卡住
TIKHUB_FALLBACK_BASE_URLS = ("https://api.tikhub.dev", "https://api.tikhub.io")
# 单次请求（含读取响应体）的总时限，超时即切换线路，避免页面长时间转圈
# TikHub 官方说明上游耗时 30~60s（小红书搜索常超过 40s），单次时限需覆盖该区间
TIKHUB_ATTEMPT_TIMEOUT = 58
# 单个接口跨所有线路的总时限，防止逐条线路超时累加导致整体卡住
TIKHUB_REQUEST_BUDGET = 110
_TEXT_LIMIT = 600

_TITLE_KEYS = (
    "title",
    "display_title",
    "item_title",
    "itemTitle",
    "itemName",
    "goods_name",
    "product_name",
    "productName",
    "note_title",
    "name",
)
_BODY_KEYS = ("desc", "content", "excerpt", "text", "word", "description")
_FEEDBACK_BODY = {
    "comment": ("content", "text", "commentText"),
    "review": ("commentData", "rateContent", "content", "text"),
}
_FEEDBACK_IDS = {
    "comment": ("comment_id", "commentId", "cid", "id"),
    "review": ("comment_id", "commentId", "rateId", "rate_id", "id"),
}
_FEEDBACK_CONTAINERS = (
    "comments",
    "commentList",
    "comment_list",
    "rateList",
    "rateDetail",
    "reviews",
    "reviewList",
    "data",
    "result",
    "items",
    "records",
    "list",
)
_LIKE_KEYS = (
    "digg_count",
    "diggCount",
    "liked_count",
    "likedCount",
    "like_count",
    "voteup_count",
    "likeCount",
    "likes",
)
_COMMENT_KEYS = ("comment_count", "comments_count", "comment_num", "comments")
_SHARE_KEYS = ("share_count", "shared_count", "shares")
_COLLECT_KEYS = ("collect_count", "collected_count", "collects")
_HEAT_KEYS = ("hot_value", "play_count", "view_count")
_PRICE_KEYS = (
    "priceShow",
    "price_info",
    "priceInfo",
    "price",
    "promotion_price",
    "priceZKYuanDouble",
    "discntPriceYuan",
    "priceYuanDouble",
    "sale_price",
    "salePrice",
    "final_price",
    "finalPrice",
    "zk_final_price",
    "min_price",
    "minPrice",
    "price_show",
    "price_str",
    "priceStr",
)
_PRODUCT_IDS = (
    "num_iid",
    "item_id",
    "itemId",
    "nid",
    "product_id",
    "productId",
    "sku_id",
    "skuId",
    "id",
)
_SPEC_KEYS = (
    "spec",
    "specification",
    "sku_spec",
    "skuSpec",
    "product_spec",
    "productSpec",
    "item_spec",
    "itemSpec",
)
_SPEC_LABEL = re.compile(r"规格|净含量|装量|包装数量|容量|含量|包装单位|型号")
_PACK_SIZE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:mg|ml|g|毫克|毫升|克|片|粒|贴|支|袋|盒|瓶|包|丸)"
    r"(?:\s*[×xX*／/]\s*\d*(?:mg|ml|g|毫克|毫升|克|片|粒|贴|支|袋|盒|瓶|包|丸)?)*",
    re.I,
)
_ID_KEYS = (
    "aweme_id",
    "awemeId",
    "videoId",
    "note_id",
    "noteId",
    "comment_id",
    "commentId",
    "rateId",
    "cid",
    "item_id",
    "itemId",
    "num_iid",
    "nid",
    "product_id",
    "productId",
    "sku_id",
    "id",
)
_STAT_CONTAINERS = ("statistics", "interact_info", "stats", "stat")
_SALES_KEYS = (
    "sales",
    "sale_count",
    "sales_count",
    "sold",
    "sold_count",
    "month_sales",
    "monthSales",
    "realSales",
    "orderPayUV",
    "biz30day",
)
_PRICE_RE = re.compile(r"[¥￥]\s*(\d{1,5}(?:\.\d{1,2})?)")
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


class CompetitorCollectError(Exception):
    """采集失败（可安全展示给用户的中文信息）。"""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _clean_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = html.unescape(_TAG_RE.sub("", value))
    return _SPACE_RE.sub(" ", text).strip()


def _parse_count(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return int(value)
    if isinstance(value, str):
        text = value.strip().replace(",", "").replace("+", "")
        multiplier = 1
        if text.endswith("万") or text.lower().endswith("w"):
            multiplier, text = 10000, text[:-1]
        elif text.endswith("亿"):
            multiplier, text = 100000000, text[:-1]
        try:
            return int(float(text) * multiplier)
        except ValueError:
            return None
    return None


def _parse_price(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        match = re.fullmatch(
            r"[¥￥]?\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*元?", value.strip()
        )
        if not match:
            return None
        value = float(match[1].replace(",", "") + (match[2] or ""))
    if isinstance(value, int | float) and 0 < value < 100000:
        return float(value)
    return None


def _price_from_payload(payload: Any, ref_id: str = "") -> float | None:
    """只读取商品价格字段及已知包装层，不从推荐商品、优惠券、库存中取数。"""
    if isinstance(payload, list):
        for row in payload:
            if (price := _price_from_payload(row, ref_id)) is not None:
                return price
        return None
    if not isinstance(payload, dict):
        return None
    # 京东价格 V2 的 good_id 对应以分返回的价格。详情和搜索价格为元。
    if "good_id" in payload:
        if ref_id and str(payload["good_id"]) != ref_id:
            return None
        value = payload.get("price")
        if re.fullmatch(r"\d{1,8}(?:\.0+)?", str(value)):
            return _parse_price(float(value) / 100)
        return _parse_price(value)
    if ref_id and any(
        str(payload[key]) != ref_id
        for key in ("skuId", "sku_id", "itemId", "item_id")
        if payload.get(key) is not None
    ):
        return None
    if ref_id and isinstance(payload.get("data"), list | dict):
        return _price_from_payload(payload["data"], ref_id)
    for key in (*_PRICE_KEYS, "data", "items", "item", "result", "priceList"):
        if key not in payload:
            continue
        value = payload[key]
        if isinstance(value, (dict, list)):
            price = _price_from_payload(value, ref_id)
        elif key in _PRICE_KEYS:
            price = _parse_price(value)
        else:
            continue
        if price is not None:
            return price
    return None


def _sku_spec(value: Any) -> str:
    parts = []
    for prop in _clean_text(value).split(";"):
        # 京东 properties_name / 淘宝 props_names 可包含 pid:vid:属性:值。
        prop = re.sub(r"^\d+:\d+:", "", prop).strip()
        if not prop or prop.startswith(("其他信息:", "自营:")):
            continue
        parts.append(prop.removeprefix("规格:"))
    return "；".join(parts)[:100]


def _product_spec(node: dict[str, Any]) -> str:
    for key in _SPEC_KEYS:
        if spec := _clean_text(node.get(key)):
            return spec[:100]
    labels = node.get("labelOrder")
    for label in labels if isinstance(labels, list) else []:
        if not isinstance(label, dict):
            continue
        attrs = label.get("structuredUSPInfo")
        for attr in attrs if isinstance(attrs, list) else []:
            if isinstance(attr, dict) and _SPEC_LABEL.search(
                str(attr.get("propertyName"))
            ):
                if val := _clean_text(
                    attr.get("propertyValueName") or attr.get("propertyValue")
                ):
                    return val[:100]
    for key in (
        "product_props",
        "props",
        "properties",
        "sku_properties",
        "skuProperties",
    ):
        props = node.get(key)
        if isinstance(props, dict):
            props = [props]
        if not isinstance(props, list):
            continue
        for prop in props:
            if not isinstance(prop, dict):
                continue
            name = (
                prop.get("name")
                or prop.get("propertyName")
                or prop.get("prop_name")
                or prop.get("label")
            )
            value = (
                prop.get("value") or prop.get("propertyValue") or prop.get("prop_value")
            )
            for label, val in [(name, value)] if name else prop.items():
                if _SPEC_LABEL.search(str(label)) and _clean_text(val):
                    return f"{label}：{_clean_text(val)}"[:100]
    # props_name 可能列出所有 SKU，不能把其他规格拼到当前商品上。
    names = _clean_text(node.get("props_name") or node.get("propsName")).strip(";")
    if names and ";" not in names:
        return _sku_spec(names)
    match = _PACK_SIZE.search(_clean_text(node.get("title") or node.get("itemName")))
    return match[0][:80] if match else ""


def _product_detail(product: dict[str, Any], payload: Any) -> None:
    """只合并与搜索结果相符的商品。保留原商品 ID 和价格对应的规格。"""
    ref_id = str(product.get("ref_id") or "")
    if isinstance(payload, dict):
        payload = payload.get("item", payload)
    for node in payload if isinstance(payload, list) else [payload]:
        if not isinstance(node, dict) or not node:
            continue
        node_id = next((str(node[key]) for key in _PRODUCT_IDS if node.get(key)), "")
        if node_id and node_id != ref_id:
            continue
        if title := _clean_text(node.get("title")):
            product["title"] = title[:120]
            product["text"] = (
                _clean_text(node.get("desc_short") or node.get("desc")) or title
            )[:_TEXT_LIMIT]
        if url := _canonical_url(product["platform"], ref_id, node):
            product["url"] = url
        if brand := _clean_text(
            node.get("brand") or node.get("brandName") or node.get("brand_name")
        ):
            product["brand"] = brand[:60]
        price = _price_from_payload(node)
        spec = _product_spec(node)
        skus = node.get("skus")
        if isinstance(skus, dict):
            skus = skus.get("sku")
        if isinstance(skus, list):
            candidates = [row for row in skus if isinstance(row, dict)]
            if product["platform"] == "jd":
                sku = next(
                    (
                        row
                        for row in candidates
                        if str(row.get("sku_id") or row.get("skuId")) == ref_id
                    ),
                    None,
                )
                if sku:
                    price = price or _parse_price(sku.get("price"))
                    sku_spec = _sku_spec(sku.get("properties_name"))
                    if sku_spec and sku_spec != spec:
                        spec = " · ".join(part for part in (spec, sku_spec) if part)[
                            :100
                        ]
            else:
                # 淘宝详情的商品级价格可能是区间，只选有实际售价的匹配规格。
                options = [
                    (amount, _sku_spec(row.get("props_names")))
                    for row in candidates
                    if (amount := _parse_price(row.get("sale_price"))) is not None
                    and (
                        row.get("stock") is None
                        or (_parse_count(row.get("stock")) or 0) > 0
                    )
                ]
                if options:
                    amounts = [amount for amount, _ in options]
                    if price not in amounts:
                        price = (
                            product.get("price")
                            if product.get("price") in amounts
                            else min(amounts)
                        )
                    matched = {
                        label for amount, label in options if amount == price and label
                    }
                    if len(matched) == 1:
                        spec = matched.pop()
        if price is not None:
            product["price"] = price
            product["price_source"] = "商品详情"
        if spec:
            product["spec"] = spec
        if (sales := _first_count([node], _SALES_KEYS)) is not None and sales >= 0:
            product["sales"] = sales
        return


def _jd_price(product: dict[str, Any], payload: Any) -> None:
    price = _price_from_payload(payload, str(product.get("ref_id") or ""))
    if price is not None:
        if product.get("price") == round(price * 100, 2) and product.get(
            "price_source"
        ) in {"商品详情", "商品搜索"}:
            return
        product["price"] = price
        product["price_source"] = "京东价格 V2"


def upgrade_product(product: dict[str, Any]) -> None:
    """兼容历史项目中以类目 cid 保存的商品编号及未换算的价格。"""
    if (
        product.get("kind") != "product"
        or product.get("platform") not in {"taobao", "jd"}
        or product.get("source_mode") != "justone"
        or "price_source" in product
    ):
        return
    detail = product.get("detail_data")
    if (
        isinstance(detail, dict)
        and detail.get("num_iid")
        and str(detail.get("cid")) == str(product.get("ref_id"))
    ):
        product["ref_id"] = str(detail["num_iid"])
    product["price_source"] = "历史采集" if product.get("price") else ""
    _product_detail(product, detail)
    if product["platform"] == "jd":
        _jd_price(product, product.get("price_data"))
    ref_id = str(product.get("ref_id") or "")
    if not product.get("url") and ref_id.isdigit():
        product["url"] = (
            f"https://item.jd.com/{ref_id}.html"
            if product["platform"] == "jd"
            else f"https://item.taobao.com/item.htm?id={ref_id}"
        )
    if not product.get("spec"):
        product["spec"] = _product_spec(product)


def _first_count(sources: list[dict[str, Any]], keys: tuple[str, ...]) -> int | None:
    for source in sources:
        for key in keys:
            if key in source:
                number = _parse_count(source[key])
                if number is not None:
                    return number
    return None


def _author_of(node: dict[str, Any]) -> str:
    for key in ("author", "user", "user_info"):
        author = node.get(key)
        if isinstance(author, dict):
            name = author.get("nickname") or author.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()[:40]
        elif isinstance(author, str) and author.strip():
            return author.strip()[:40]
    return ""


_ZHIHU_API_RE = re.compile(
    r"^https?://api\.zhihu\.com/(answers|articles|questions|zvideos|pins)/(\d+)"
)
_ZHIHU_WEB_PATHS = {
    "answers": "https://www.zhihu.com/answer/{}",
    "articles": "https://zhuanlan.zhihu.com/p/{}",
    "questions": "https://www.zhihu.com/question/{}",
    "zvideos": "https://www.zhihu.com/zvideo/{}",
    "pins": "https://www.zhihu.com/pin/{}",
}


def zhihu_web_url(url: str, question_url: str = "") -> str:
    """把知乎 API 链接（api.zhihu.com，需登录）转换为可直接打开的网页链接。"""
    match = _ZHIHU_API_RE.match(url)
    if not match:
        return url
    kind, item_id = match.groups()
    if kind == "answers":
        question = _ZHIHU_API_RE.match(question_url)
        if question and question.group(1) == "questions":
            return (
                f"https://www.zhihu.com/question/{question.group(2)}/answer/{item_id}"
            )
    return _ZHIHU_WEB_PATHS[kind].format(item_id)


def _xsec_token_of(node: dict[str, Any]) -> str:
    value = node.get("xsec_token")
    return value.strip() if isinstance(value, str) else ""


def _xhs_note_url(ref_id: str, xsec_token: str, keyword: str) -> str:
    """小红书网页端必须携带 xsec_token，否则跳转 404「当前笔记暂时无法浏览」。"""
    if xsec_token:
        query = urlencode({"xsec_token": xsec_token, "xsec_source": "pc_search"})
        return f"https://www.xiaohongshu.com/explore/{ref_id}?{query}"
    # 无 token 时退回关键词搜索页，保证链接可打开
    if keyword:
        return f"https://www.xiaohongshu.com/search_result?{urlencode({'keyword': keyword})}"
    return ""


def _canonical_url(
    platform: str,
    ref_id: str,
    node: dict[str, Any],
    *,
    xsec_token: str = "",
    keyword: str = "",
) -> str:
    for key in (
        "share_url",
        "url",
        "link",
        "item_url",
        "detail_url",
        "product_url",
        "auctionURL",
        "landUrl",
    ):
        value = node.get(key)
        if isinstance(value, str) and value.startswith("//"):
            value = "https:" + value
        if isinstance(value, str) and value.startswith(("http://", "https://")):
            question = node.get("question")
            question_url = question.get("url", "") if isinstance(question, dict) else ""
            return zhihu_web_url(value, str(question_url))[:500]
    if (
        ref_id
        and platform == "douyin"
        and any(key in node for key in ("aweme_id", "awemeId", "videoId"))
    ):
        return f"https://www.douyin.com/video/{ref_id}"
    if ref_id and platform == "xiaohongshu" and "cid" not in node:
        return _xhs_note_url(ref_id, xsec_token, keyword)[:500]
    return ""


def _node_to_item(
    node: dict[str, Any],
    *,
    platform: str,
    kind: str,
    keyword: str,
    channel: str,
    parent_id: str,
    parent_ref: str,
    xsec_token: str = "",
) -> dict[str, Any] | None:
    title = ""
    for key in _TITLE_KEYS:
        title = _clean_text(node.get(key))
        if title:
            break
    if not title and isinstance(node.get("question"), dict):
        title = _clean_text(
            node["question"].get("name") or node["question"].get("title")
        )
    body = ""
    for key in _FEEDBACK_BODY.get(kind, _BODY_KEYS):
        body = _clean_text(node.get(key))
        if body:
            break
    if kind in _FEEDBACK_BODY:
        # 商品标题、用户昵称、系统默认评价都不能作为评论原话。
        if not has_reply_text(body):
            return None
        title = ""
    text = body or title
    if not text or (len(text) < 4 and kind not in {"product", "review", "question"}):
        return None
    stat_sources = [node] + [
        node[key] for key in _STAT_CONTAINERS if isinstance(node.get(key), dict)
    ]
    likes = _first_count(
        stat_sources, ("praiseCnt", *_LIKE_KEYS) if kind == "review" else _LIKE_KEYS
    )
    comments = _first_count(stat_sources, _COMMENT_KEYS)
    heat = _first_count(stat_sources, _HEAT_KEYS)
    price = (
        _price_from_payload(node)
        if kind == "product"
        else _parse_price(node.get("price"))
    )
    ref_id = ""
    id_keys = _FEEDBACK_IDS.get(kind, _PRODUCT_IDS if kind == "product" else _ID_KEYS)
    for key in id_keys:
        value = node.get(key)
        if isinstance(value, str | int) and not isinstance(value, bool) and str(value):
            ref_id = str(value)[:80]
            break
    if kind != "product" and kind not in _FEEDBACK_BODY:
        ref_id = ref_id or parent_id
    url = _canonical_url(
        platform,
        "" if kind in _FEEDBACK_BODY else ref_id,
        node,
        xsec_token=_xsec_token_of(node) or xsec_token,
        keyword=keyword,
    )
    if kind == "hot":
        if heat is None and likes is None:
            return None
    elif kind == "product":
        if not title or not ref_id:
            return None
        if not url and ref_id.isdigit():
            if platform == "jd":
                url = f"https://item.jd.com/{ref_id}.html"
            elif platform == "taobao":
                url = f"https://item.taobao.com/item.htm?id={ref_id}"
    elif (
        likes is None
        and comments is None
        and price is None
        and not url
        and kind not in {"comment", "question", "review"}
    ):
        return None
    return {
        "item_id": "",
        "platform": platform,
        "kind": kind,
        "channel": channel,
        "keyword": keyword[:40],
        "title": title[:120],
        "text": text[:_TEXT_LIMIT],
        "author": _author_of(node),
        "likes": likes,
        "comments": comments,
        "shares": _first_count(stat_sources, _SHARE_KEYS),
        "collects": _first_count(stat_sources, _COLLECT_KEYS),
        "heat": heat,
        "price": price,
        **(
            {
                "price_source": "商品搜索" if price else "",
                "spec": _product_spec(node),
                "brand": _clean_text(
                    node.get("brand") or node.get("brandName") or node.get("brand_name")
                )[:60],
            }
            if kind == "product"
            else {}
        ),
        "sales": _first_count(stat_sources, _SALES_KEYS),
        "url": url,
        "ref_id": ref_id,
        "parent_ref": parent_ref,
        "collected_at": _now(),
    }


def _feedback_key(text: str) -> str:
    return _SPACE_RE.sub("", text).casefold().rstrip("，。！？,.!?")


def _top_feedback(rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """同一来源下先按评论自身获赞量排序，再按完整正文去重并截取。"""
    unique = {}
    for row in sorted(rows, key=lambda r: r.get("likes") or 0, reverse=True):
        key = _feedback_key(row["text"])
        if key:
            unique.setdefault(key, row)
    return list(unique.values())[:limit]


def extract_items(
    payload: Any,
    *,
    platform: str,
    kind: str,
    keyword: str,
    channel: str,
    parent_ref: str = "",
    limit: int = 60,
    scope: ProductScope | None = None,
    parent_url: str = "",
) -> list[dict[str, Any]]:
    """从任意结构的 JSON 中抽取「最外层」的内容条目，避免把作者/音乐等子对象当成内容。"""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    feedback = kind in _FEEDBACK_BODY

    def walk(node: Any, parent_id: str, depth: int, token: str = "") -> None:
        if (not feedback and len(items) >= limit) or depth > 8:
            return
        if isinstance(node, list):
            for child in node:
                walk(child, parent_id, depth + 1, token)
            return
        if not isinstance(node, dict):
            return
        if feedback and not (
            any(field in node for field in _FEEDBACK_IDS[kind])
            and any(field in node for field in _FEEDBACK_BODY[kind])
        ):
            # 只展开评论接口的记录容器，不递归读取商家回复、追评、作者资料等。
            for field in _FEEDBACK_CONTAINERS:
                child = node.get(field)
                if isinstance(child, dict | list):
                    walk(child, "", depth + 1)
                    return
        # 小红书搜索结果的 xsec_token 常挂在外层 item 上，需向下传递给笔记节点
        token = _xsec_token_of(node) or token
        item = _node_to_item(
            node,
            platform=platform,
            kind=kind,
            keyword=keyword,
            channel=channel,
            parent_id=parent_id,
            parent_ref=parent_ref,
            xsec_token=token,
        )
        if feedback:
            if item and (not scope or scope.useful_reply(item)):
                item["url"] = parent_url or item["url"]
                item["source_type"] = "social" if kind == "comment" else "ecommerce"
                items.append(item)
            return
        if item is not None:
            key = (item["ref_id"] if kind in {"product", "post"} else "") or item[
                "text"
            ][:80]
            if key not in seen:
                seen.add(key)
                items.append(item)
            return
        own_id = next(
            (str(node[k]) for k in _ID_KEYS if isinstance(node.get(k), str | int)),
            parent_id,
        )
        for child in node.values():
            if isinstance(child, dict | list):
                walk(child, own_id, depth + 1, token)

    walk(payload, "", 0)
    return _top_feedback(items, limit) if feedback else items


def _meta_value(payload: Any, names: tuple[str, ...]) -> Any:
    """Find common pagination metadata in JustOne's nested data wrappers."""
    if isinstance(payload, dict):
        for name in names:
            if name in payload and not isinstance(payload[name], dict | list):
                return payload[name]
        for value in payload.values():
            found = _meta_value(value, names)
            if found is not None:
                return found
    elif isinstance(payload, list):
        for value in payload[:2]:
            found = _meta_value(value, names)
            if found is not None:
                return found
    return None


def _justone_has_more(payload: Any) -> bool | None:
    value = _meta_value(payload, ("has_more", "hasMore", "has_next", "hasNext"))
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if str(value).strip().lower() in {"0", "false", "no", "none", ""}:
        return False
    if str(value).strip().lower() in {"1", "true", "yes"}:
        return True
    return None


def _records_from_api(
    payload: Any,
    *,
    platform: str,
    kind: str,
    keyword: str,
    channel: str,
    parent_ref: str = "",
    limit: int = 100,
) -> list[dict[str, Any]]:
    return extract_items(
        payload,
        platform=platform,
        kind=kind,
        keyword=keyword,
        channel=channel,
        parent_ref=parent_ref,
        limit=limit,
    )


def _jd_price_rows(payload: Any) -> dict[str, dict[str, Any]]:
    """批量价格只按明确的商品编号关联，禁止按返回顺序推测归属。"""
    rows = {}
    pending = [payload]
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            # 包装层也可能有 id，不能把它当成子记录的商品编号。
            children = [
                node[key]
                for key in ("data", "items", "result", "priceList")
                if isinstance(node.get(key), (list, dict))
            ]
            if children:
                pending.extend(children)
                continue
            for key in ("good_id", "skuId", "sku_id", "itemId", "item_id", "id"):
                if node.get(key) is not None:
                    ref = str(node[key])
                    if _price_from_payload(node, ref) is not None:
                        rows[ref] = node
                    break
    return rows


async def collect_justone(
    commerce_api: Any,
    platforms: list[str],
    keywords: list[str],
    *,
    social_count: int = 100,
    ecommerce_count: int = 10,
    product_name: str = "",
    supplement: bool = False,
    previous_posts: set[tuple[str, str]] | None = None,
    scope: ProductScope | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """采集抖音/小红书内容及淘宝/京东商品，数据仅来自 JustOne API 响应。"""
    social_count = max(1, min(int(social_count), 500))
    ecommerce_count = max(1, min(int(ecommerce_count), 10))
    expanded_platforms: list[str] = []
    for platform in platforms:
        if platform == "tmall":
            platform = "taobao"
        # 兼容旧版界面保存的泛化电商平台值。
        aliases = ("taobao", "jd") if platform == "ecommerce" else (platform,)
        for alias in aliases:
            if alias not in expanded_platforms:
                expanded_platforms.append(alias)
    platforms = expanded_platforms
    keywords = list(dict.fromkeys(k.strip()[:100] for k in keywords if k.strip()))[:8]
    if scope:
        keywords = scope.queries(keywords)
    if not platforms:
        raise CompetitorCollectError("请至少选择一个采集平台", status_code=422)
    if not keywords:
        raise CompetitorCollectError(
            "请提供产品名称、适应症或竞品关键词", status_code=422
        )

    warnings: list[str] = []
    taobao_v1 = False
    loop = asyncio.get_running_loop()
    deadline = loop.time() + JUSTONE_SCAN_SECONDS
    slots = asyncio.Semaphore(JUSTONE_CONCURRENCY)
    limits = {
        name: asyncio.Semaphore(JUSTONE_PLATFORM_CONCURRENCY) for name in platforms
    }
    unavailable: set[tuple[str, str]] = set()
    account_error = ""
    retries_by_endpoint: dict[tuple[str, str], int] = {}
    failures: dict[tuple[str, str], int] = {}
    consecutive: dict[tuple[str, str], int] = {}
    social_platforms = [p for p in platforms if p in {"douyin", "xiaohongshu"}]
    commerce_platforms = [p for p in platforms if p in {"taobao", "jd"}]

    async def parallel(*jobs: Coroutine[Any, Any, Any]) -> list[Any]:
        # 所有子任务结束后才能释放本轮共用的 HTTP 客户端。
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(job) for job in jobs]
        return [task.result() for task in tasks]

    def warn_once(message: str) -> None:
        if message not in warnings:
            warnings.append(message)

    async def query(
        platform: str, action: str, params: dict[str, Any], label: str
    ) -> Any:
        nonlocal taobao_v1, account_error
        if taobao_v1 and platform == "taobao" and action == "search":
            action = "search_v1"
        key = (platform, action)
        for attempt in range(2):
            try:
                async with limits[platform], slots:
                    if account_error or key in unavailable:
                        return None
                    now = loop.time()
                    if now >= deadline:
                        warn_once("已到采集时限，已保留本次获取的样本，可按需补采。")
                        return None
                    async with asyncio.timeout_at(
                        min(deadline, now + JUSTONE_REQUEST_SECONDS)
                    ):
                        result = await request(platform, action, params)
                    consecutive[key] = 0
                    return result
            except Exception as exc:
                if loop.time() >= deadline:
                    warn_once("已到采集时限，已保留本次获取的样本，可按需补采。")
                    return None
                code = getattr(exc, "upstream_code", None)
                if code in {100, 101, 303, 601, 602}:
                    account_error = {
                        100: "采集密钥无效，请核对模型配置。",
                        101: "采集密钥未激活，请检查服务账户。",
                        303: "采集账户当日配额已用完。",
                        601: "采集服务账户余额不足，请补充余额后再采集。",
                        602: "采集密钥已达到消费限额，请检查账户设置。",
                    }[code]
                    return None
                if key == ("taobao", "search") and code == 301:
                    taobao_v1 = True
                    warn_once("淘宝/天猫搜索暂时不可用（301），已切换备用搜索。")
                    return await query(platform, "search_v1", params, label)
                if code in {302, 600}:
                    unavailable.add(key)
                transient = (
                    isinstance(exc, (TimeoutError, httpx.TransportError))
                    or getattr(exc, "retryable", False)
                    or code in {301, 500, 503}
                )
                if (
                    transient
                    and not attempt
                    and not account_error
                    and retries_by_endpoint.get(key, 0) < JUSTONE_RETRY_LIMIT
                    and key not in unavailable
                    and deadline - loop.time() > JUSTONE_RETRY_DELAY + 1
                ):
                    # 重试当前页（含原游标），释放并发名额后等待。各平台的搜索、
                    # 详情、评论独立计数，避免一个故障接口耗尽其他接口的额度。
                    retries_by_endpoint[key] = retries_by_endpoint.get(key, 0) + 1
                    await asyncio.sleep(JUSTONE_RETRY_DELAY)
                    continue
                if transient:
                    consecutive[key] = consecutive.get(key, 0) + 1
                    if consecutive[key] >= 2 and action in {"search", "search_v1"}:
                        unavailable.add(key)
                if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
                    message = "请求超时"
                elif code == 301:
                    message = "平台暂未返回数据"
                elif isinstance(exc, httpx.TransportError):
                    message = "采集服务连接中断"
                else:
                    message = str(exc).replace("\n", " ")[:120]
                name = label.split("「", 1)[0]
                failures[(name, message)] = failures.get((name, message), 0) + 1
                return None
        return None

    # 社交结果优先选择高互动排序，按平台独立计数，分页获取到用户设定数量。
    async def social(platform: str) -> list[dict[str, Any]]:
        label = COMPETITOR_PLATFORMS[platform]
        found: list[dict[str, Any]] = []
        seen: set[str] = set()
        for keyword in keywords:
            page = 1
            search_id = ""
            for _ in range(30):
                if platform == "douyin":
                    params: dict[str, Any] = {
                        "keyword": keyword,
                        "page": page,
                        "sortType": "_1",
                    }
                    if search_id:
                        params["searchId"] = search_id
                else:
                    params = {
                        "keyword": keyword,
                        "page": page,
                        "sort": "popularity_descending",
                    }
                data = await query(
                    platform, "search", params, f"{label}搜索「{keyword}」"
                )
                if data is None:
                    break
                batch = _records_from_api(
                    data,
                    platform=platform,
                    kind="post",
                    keyword=keyword,
                    channel=f"JustOne {label}搜索",
                    limit=100,
                )
                page_is_new = False
                before = len(found)
                for item in batch:
                    identity = (
                        item.get("ref_id")
                        or item.get("url")
                        or item.get("text", "")[:80]
                    )
                    if identity and identity not in seen:
                        seen.add(identity)
                        page_is_new = True
                        if (
                            previous_posts
                            and (platform, str(identity)) in previous_posts
                        ):
                            continue
                        if scope and not scope.matches(item):
                            continue
                        item["source_type"] = "social"
                        found.append(item)
                        if len(found) >= social_count:
                            break
                if (
                    len(found) >= social_count
                    or not page_is_new
                    or (
                        scope
                        and page >= 2
                        and len(found) == before
                        and not previous_posts
                    )
                ):
                    break
                has_more = _justone_has_more(data)
                if platform == "douyin":
                    next_search_id = _meta_value(data, ("search_id", "searchId"))
                    next_search_id = str(next_search_id or "").strip()
                    # searchId 可在同一搜索中沿用，是否重复以实际内容为准。
                    if next_search_id:
                        search_id = next_search_id
                if has_more is False:
                    break
                page += 1
            if len(found) >= social_count:
                break
        if len(found) < social_count:
            warnings.append(
                f"{label}实际采集 {len(found)} 条，目标 {social_count} 条。平台搜索结果或接口分页可能有限。"
            )
        # 补充高互动笔记/视频详情和评论，作为真实用户原话样本。
        top = sorted(
            found,
            key=lambda row: (row.get("likes") or 0, row.get("comments") or 0),
            reverse=True,
        )[:5]

        async def get_detail(parent: dict[str, Any]) -> None:
            ref_id = str(parent["ref_id"])
            id_key = "videoId" if platform == "douyin" else "noteId"
            detail = await query(
                platform,
                "detail",
                {id_key: ref_id},
                f"{label}热门内容详情",
            )
            if detail is not None:
                parent["detail_data"] = (
                    detail.get("data", detail) if isinstance(detail, dict) else detail
                )
                details = _records_from_api(
                    detail,
                    platform=platform,
                    kind="post",
                    keyword=parent.get("keyword", ""),
                    channel=f"JustOne {label}详情",
                    parent_ref=ref_id,
                    limit=3,
                )
                if details:
                    enriched = details[0]
                    for key in (
                        "title",
                        "text",
                        "author",
                        "likes",
                        "comments",
                        "shares",
                        "collects",
                        "heat",
                        "url",
                    ):
                        if (
                            key == "url"
                            and parent.get("url")
                            and "/search_result?" in (enriched.get(key) or "")
                        ):
                            continue
                        if enriched.get(key) not in (None, "", 0):
                            parent[key] = enriched[key]

        async def get_comments(parent: dict[str, Any]) -> list[dict[str, Any]]:
            ref_id = str(parent["ref_id"])
            result = []
            cursors: set[str] = set()
            params = (
                {"awemeId": ref_id, "page": 1}
                if platform == "douyin"
                else {"noteId": ref_id}
            )
            for page in range(1, 6):
                data = await query(platform, "comments", params, f"{label}评论")
                if data is None:
                    break
                before = len(result)
                comments = extract_items(
                    data,
                    platform=platform,
                    kind="comment",
                    keyword=parent.get("keyword", ""),
                    channel=f"JustOne {label}评论",
                    parent_ref=ref_id,
                    limit=20,
                    scope=scope,
                )
                result = _top_feedback(result + comments, 20)
                has_more = _justone_has_more(data)
                if (
                    len(result) >= 20
                    # 当前页可能全是无关样本，接口明确有下页时继续按原有上限取样。
                    or (len(result) == before and (comments or not has_more))
                    or page == 5
                    or has_more is False
                ):
                    break
                if platform == "xiaohongshu":
                    cursor = _meta_value(data, ("cursor",))
                    if cursor in (None, "") or str(cursor) in cursors:
                        break
                    cursors.add(str(cursor))
                    params = {"noteId": ref_id, "lastCursor": str(cursor)}
                else:
                    params = {"awemeId": ref_id, "page": page + 1}
            return result

        async def enrich_post(parent: dict[str, Any]) -> list[dict[str, Any]]:
            if not parent.get("ref_id"):
                return []
            _, comments = await parallel(get_detail(parent), get_comments(parent))
            for comment in comments:
                # 评论编号不是视频或笔记编号，来源与父内容保持一致。
                comment["url"] = parent.get("url") or comment["url"]
            return comments

        batches = await parallel(*(enrich_post(post) for post in top))
        return [row for batch in batches for row in batch] + found

    # 电商每个平台最多采集 10 个同关键词商品，并逐项补充详情、价格、销量与评论。
    async def commerce(platform: str) -> list[dict[str, Any]]:
        label = COMPETITOR_PLATFORMS[platform]
        products: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for keyword in keywords:
            seen_pages: set[frozenset[str]] = set()
            for page in range(1, 6):
                data = await query(
                    platform,
                    "search",
                    {"keyword": keyword, "page": page},
                    f"{label}搜索「{keyword}」",
                )
                if data is None:
                    break
                result = data.get("data") if isinstance(data, dict) else None
                cards = result
                if isinstance(result, dict):
                    model = result.get("model")
                    cards = result.get("itemsArray", result.get("products", result))
                    if platform == "taobao" and isinstance(
                        result.get("itemsArray"), list
                    ):
                        # V2 还会返回推荐词、店铺等卡片，它们的子节点 ID 并非商品编号。
                        cards = [
                            card
                            for card in cards
                            if isinstance(card, dict)
                            and any(
                                card.get(key)
                                for key in ("item_id", "itemId", "nid", "num_iid")
                            )
                        ]
                    if isinstance(model, dict) and "itemList" in model:
                        cards = model["itemList"]
                batch = _records_from_api(
                    cards if cards is not None else data,
                    platform=platform,
                    kind="product",
                    keyword=keyword,
                    channel=f"JustOne {label}搜索"
                    + (" V1" if platform == "taobao" and taobao_v1 else ""),
                    limit=50,
                )
                page_ids = frozenset(
                    str(row["ref_id"]) for row in batch if row.get("ref_id")
                )
                if page_ids:
                    if page_ids in seen_pages:
                        break
                    seen_pages.add(page_ids)
                before = len(products)
                for item in batch:
                    ref_id = str(item.get("ref_id") or "")
                    title = str(item.get("title") or "")
                    if not ref_id or ref_id in seen_ids:
                        continue
                    if (
                        product_name
                        and title.strip().casefold() == product_name.strip().casefold()
                    ):
                        continue
                    if scope and not scope.matches(item):
                        continue
                    seen_ids.add(ref_id)
                    item["source_type"] = "ecommerce"
                    products.append(item)
                    if len(products) >= ecommerce_count:
                        break
                if scope and page >= 2 and before == len(products):
                    break
                if len(products) >= ecommerce_count or _justone_has_more(data) is False:
                    break
                if not batch and not (
                    isinstance(result, dict) and result.get("itemsArray")
                ):
                    break
                total_pages = _parse_count(
                    _meta_value(data, ("totalPage", "totalPages"))
                )
                if total_pages and page >= total_pages:
                    break
                if (
                    not total_pages
                    and _justone_has_more(data) is None
                    and len(batch) < 10
                ):
                    break
            if len(products) >= ecommerce_count:
                break
        if len(products) < ecommerce_count:
            warnings.append(
                f"{label}实际找到 {len(products)} 个相关商品，目标 {ecommerce_count} 个。"
            )

        async def prices() -> None:
            ids = [
                str(row["ref_id"]) for row in products if str(row["ref_id"]).isdigit()
            ]
            if platform != "jd" or not ids:
                return
            result = await query(
                "jd", "price", {"itemIds": ",".join(ids)}, "京东商品价格"
            )
            if result is None:
                return
            rows = _jd_price_rows(result)
            for product in products:
                ref_id = str(product["ref_id"])
                row = rows.get(ref_id)
                if row is not None:
                    product["price_data"] = row
                elif len(ids) == 1 and ref_id == ids[0] and not rows:
                    product["price_data"] = (
                        result.get("data", result)
                        if isinstance(result, dict)
                        else result
                    )

        async def enrich(product: dict[str, Any]) -> list[dict[str, Any]]:
            ref_id = str(product["ref_id"])
            queries = [
                query(platform, "detail", {"itemId": ref_id}, f"{label}商品详情"),
                query(
                    platform,
                    "reviews",
                    {"itemId": ref_id, "page": 1},
                    f"{label}商品评论",
                ),
            ]
            if platform == "taobao":
                queries.append(
                    query(platform, "sales", {"itemId": ref_id}, "淘宝商品销量")
                )
            detail, review_data, *sales = await parallel(*queries)
            if detail is not None:
                product["detail_data"] = (
                    detail.get("data", detail) if isinstance(detail, dict) else detail
                )
                _product_detail(product, product["detail_data"])
            if sales and sales[0] is not None:
                sale = sales[0]
                product["sales_data"] = (
                    sale.get("data", sale) if isinstance(sale, dict) else sale
                )
                count = _parse_count(_meta_value(sale, _SALES_KEYS))
                if count is not None and count >= 0:
                    product["sales"] = count
            if review_data is not None:
                return extract_items(
                    review_data,
                    platform=platform,
                    kind="review",
                    keyword=product.get("keyword", ""),
                    channel=f"JustOne {label}评论",
                    parent_ref=ref_id,
                    parent_url=product.get("url") or "",
                    limit=10,
                    scope=scope,
                )
            return []

        _, *batches = await parallel(
            prices(), *(enrich(product) for product in products)
        )
        # 先处理详情与规格，再应用精确匹配的价格，结果不受请求返回顺序影响。
        if platform == "jd":
            for product in products:
                if product.get("price_data") is not None:
                    _jd_price(product, product["price_data"])
        return [row for batch in batches for row in batch] + products

    # 同平台分页依赖游标，保持顺序。平台之间及每条内容的独立请求并行执行。
    batch = getattr(commerce_api, "batch_queries", None)
    async with (
        batch() if batch else contextlib.nullcontext(commerce_api.query)
    ) as request:
        groups = await parallel(
            *(social(p) for p in social_platforms),
            *(commerce(p) for p in commerce_platforms),
        )
    items = [item for group in groups for item in group]
    if scope:
        items = scope.filter_items(items)
    for (label, message), count in failures.items():
        times = f"（{count} 次）" if count > 1 else ""
        note = (
            "，保留已获取的商品信息"
            if items and label.endswith(("商品详情", "商品评论", "商品价格"))
            else ""
        )
        warn_once(f"{label}{times}：{message}{note}")
    if account_error:
        if not items:
            raise CompetitorCollectError(account_error)
        warnings = [account_error + "本次已保留成功采集的样本。"]
    if not items:
        raise CompetitorCollectError(
            "本轮没有相关样本，已保留原数据。" + "；".join(warnings[:4])
        )
    return items, warnings


# ---------------------------------------------------------------- TikHub（深度）


def _dotenv_value(name: str) -> str:
    from astrbot.core.utils.astrbot_path import (
        get_astrbot_data_path,
        get_astrbot_root,
    )

    root = os.path.abspath(get_astrbot_root())
    deployment_root = os.path.dirname(root)
    folders = [root, get_astrbot_data_path()]
    if os.path.normcase(os.path.basename(deployment_root)) == os.path.normcase(
        os.path.basename(root)
    ):
        folders.append(deployment_root)

    for folder in dict.fromkeys(os.path.normcase(os.path.abspath(p)) for p in folders):
        path = os.path.join(folder, ".env")
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8-sig") as file:
            for line in file:
                key, sep, value = line.strip().partition("=")
                if sep and key.strip().removeprefix("export ").strip() == name:
                    return value.strip().strip("\"'").strip()
    return ""


def _tikhub_setting(*names: str) -> str:
    """按环境变量优先、其次源码根/data/嵌套部署根 .env 的顺序读取配置。"""
    for name in names:
        if value := os.environ.get(name, "").strip():
            return value
    for name in names:
        if value := _dotenv_value(name):
            return value
    return ""


def tikhub_api_key() -> str:
    return _tikhub_setting("TIKHUB_API_KEY", "TIKHUB_XHS_KEY")


def tikhub_proxy() -> str | None:
    return (
        _tikhub_setting(
            "TIKHUB_PROXY",
            "HTTPS_PROXY",
            "https_proxy",
            "ALL_PROXY",
            "all_proxy",
            "HTTP_PROXY",
            "http_proxy",
        )
        or None
    )


def tikhub_configured() -> bool:
    return bool(tikhub_api_key())


def capabilities(
    *,
    just_api_configured: bool = False,
    tik_api_configured: bool = False,
    tikhub_key_configured: bool = False,
) -> dict[str, Any]:
    return {
        "platforms": COMPETITOR_PLATFORMS,
        "modes": COMPETITOR_MODES,
        "just_api_configured": just_api_configured,
        "tik_api_configured": tik_api_configured,
        "tikhub_configured": tikhub_key_configured or tikhub_configured(),
        "opencli_available": opencli_command() is not None,
    }


OPENCLI_PACKAGE = "@jackwener/opencli@1.8.3"


def opencli_command() -> list[str] | None:
    """定位 opencli：PATH → npm 全局目录 → npx 按需拉取（与 Dockerfile 同版本）。

    后端进程的 PATH 可能不含 npm 全局目录（Windows 常见），只装了浏览器扩展
    而没有 CLI 时，用 npx 拉起 CLI，由 CLI 自动启动 daemon 与扩展连接。
    """
    executable = os.environ.get("OPENCLI_BIN") or shutil.which("opencli")
    if executable:
        return [executable]
    candidates = []
    if os.environ.get("APPDATA"):
        candidates.append(os.path.join(os.environ["APPDATA"], "npm", "opencli.cmd"))
    candidates += ["/usr/local/bin/opencli", "/usr/bin/opencli"]
    for path in candidates:
        if os.path.isfile(path):
            return [path]
    npx = shutil.which("npx")
    return [npx, "-y", OPENCLI_PACKAGE] if npx else None


_Route = tuple[str, httpx.AsyncClient, str, str | None]


async def _public_dns_resolve(client: httpx.AsyncClient, host: str) -> list[str]:
    """绕过系统 DNS 解析真实 IP。

    Clash/mihomo 的 TUN + fake-ip 模式会把系统 DNS 劫持为 198.18.x.x 假地址，
    代理软件未运行或重启时直连也会失败，此时用公共 DNS 拿到真实地址兜底。
    """
    try:
        response = await client.get(
            "https://223.5.5.5/resolve", params={"name": host, "type": 1}, timeout=6
        )
        ips = [
            a["data"] for a in response.json().get("Answer", []) if a.get("type") == 1
        ]
        if ips:
            return ips
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    try:
        response = await client.get(
            "http://119.29.29.29/d", params={"dn": host}, timeout=6
        )
        return [ip for ip in response.text.strip().split(";") if ip]
    except httpx.HTTPError:
        return []


class _TikHubClient:
    def __init__(
        self, clients: list[tuple[str, httpx.AsyncClient]], proxy: str | None
    ) -> None:
        self.proxy = proxy
        configured = (_tikhub_setting("TIKHUB_BASE_URL") or "").rstrip("/")
        self.base_urls = list(
            dict.fromkeys(
                [url for url in (configured, *TIKHUB_FALLBACK_BASE_URLS) if url]
            )
        )
        self.direct = clients[-1][1]
        # 线路 = (连接方式, 地址, SNI 主机名)；配置的代理不可用时自动回退直连，
        # 直连也失败时再用公共 DNS 解析的真实 IP 兜底；成功线路会被记住优先使用
        self.routes: list[_Route] = [
            (name, client, url, None)
            for name, client in clients
            for url in self.base_urls
        ]
        self.route = self.routes[0]
        self.dead: set[_Route] = set()
        self.slow: set[_Route] = set()
        self.semaphore = asyncio.Semaphore(4)
        self.dns_lock = asyncio.Lock()
        self.dns_resolved = False
        self.reachable = False

    async def _add_dns_routes(self) -> list[_Route]:
        async with self.dns_lock:
            if self.dns_resolved:
                return [r for r in self.routes if r[0] == "dns"]
            self.dns_resolved = True
            added: list[_Route] = []
            for url in self.base_urls:
                host = urlparse(url).hostname
                if not host:
                    continue
                for ip in (await _public_dns_resolve(self.direct, host))[:2]:
                    added.append(("dns", self.direct, f"https://{ip}", host))
            self.routes += added
            return added

    async def get(self, path: str, params: dict[str, Any]) -> Any:
        return await self._request("GET", path, params=params)

    async def post(self, path: str, body: dict[str, Any]) -> Any:
        return await self._request("POST", path, json=body)

    async def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        ordered = [self.route] + [r for r in self.routes if r != self.route]
        alive = [r for r in ordered if r not in self.dead] or ordered
        # 曾超时的线路排到最后，优先尝试响应正常的线路
        candidates = [r for r in alive if r not in self.slow] + [
            r for r in alive if r in self.slow
        ]
        deadline = time.monotonic() + TIKHUB_REQUEST_BUDGET
        timed_out = False
        proxy_down = False
        tried = 0
        index = 0
        while True:
            if index >= len(candidates):
                # 所有常规线路都失败：用公共 DNS 解析的真实 IP 再试一轮
                extra_routes = [
                    r
                    for r in await self._add_dns_routes()
                    if r not in candidates and r not in self.dead
                ]
                if not extra_routes:
                    break
                candidates += extra_routes
            route = candidates[index]
            index += 1
            remaining = deadline - time.monotonic()
            if remaining <= 3:
                break
            tried += 1
            name, client, base_url, host = route
            extra: dict[str, Any] = {}
            if host:
                extra = {
                    "headers": {"Host": host},
                    "extensions": {"sni_hostname": host},
                }
            try:
                response = await asyncio.wait_for(
                    client.request(method, f"{base_url}{path}", **kwargs, **extra),
                    timeout=min(TIKHUB_ATTEMPT_TIMEOUT, remaining),
                )
            except (TimeoutError, httpx.TimeoutException):
                timed_out = True
                self.slow.add(route)
                continue
            except httpx.ProxyError:
                proxy_down = True
                self.dead.add(route)
                continue
            except httpx.ConnectError:
                proxy_down = proxy_down or name == "proxy"
                self.dead.add(route)
                continue
            except httpx.RequestError:
                continue
            self.route = route
            self.slow.discard(route)
            self.reachable = True
            return response
        proxy_down = proxy_down or any(r[0] == "proxy" for r in self.dead)
        if timed_out and self.reachable:
            # 同批其他请求已成功，说明网络可用，是该接口上游抓取过慢
            raise CompetitorCollectError(
                "TikHub 上游接口响应超时（网络正常，同批其他请求已成功），"
                "可稍后点击「补采」重试"
            )
        if proxy_down and self.proxy:
            hint = (
                f"配置的代理 {self.proxy} 无法连接，直连及公共 DNS 兜底线路也失败"
                "（请启动代理软件或检查本机网络）"
            )
        else:
            hint = "请检查网络，或在 .env 中配置可用代理 TIKHUB_PROXY 后重试"
        reason = "响应超时" if timed_out else "无法连接"
        raise CompetitorCollectError(
            f"TikHub {reason}（已尝试 {tried} 条线路），{hint}"
        )

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        async with self.semaphore:
            response = await self._send(method, path, **kwargs)
            # TikHub 上游抓取偶发失败时返回 400/5xx（不计费），重试一次
            if response.status_code == 400 or response.status_code >= 500:
                await asyncio.sleep(1.5)
                response = await self._send(method, path, **kwargs)
        if response.status_code in {401, 403}:
            raise CompetitorCollectError(
                "TikHub 鉴权失败，请检查 TIKHUB_API_KEY 是否正确或已开通接口权限"
            )
        if response.status_code == 402:
            raise CompetitorCollectError("TikHub 账户余额不足，请充值后重试")
        if response.status_code == 429:
            raise CompetitorCollectError("TikHub 请求被限流，请稍后重试")
        if response.status_code >= 400:
            raise CompetitorCollectError(
                f"TikHub 接口返回错误（HTTP {response.status_code}）：{path}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise CompetitorCollectError(f"TikHub 返回非 JSON 数据：{path}") from exc
        if isinstance(payload, dict) and payload.get("code") not in (None, 200):
            message = str(payload.get("message_zh") or payload.get("message") or "")[
                :120
            ]
            raise CompetitorCollectError(f"TikHub 接口失败：{path} {message}")
        return payload.get("data") if isinstance(payload, dict) else payload


def _find_meta(payload: Any, keys: tuple[str, ...], depth: int = 0) -> Any:
    """在响应外层几级查找分页字段（has_more / cursor 等），不深入内容列表。"""
    if not isinstance(payload, dict) or depth > 3:
        return None
    for key in keys:
        if key in payload and not isinstance(payload[key], dict | list):
            return payload[key]
    for value in payload.values():
        if isinstance(value, dict):
            found = _find_meta(value, keys, depth + 1)
            if found is not None:
                return found
    return None


def _has_more(payload: Any) -> bool:
    is_end = _find_meta(payload, ("is_end", "isEnd"))
    if is_end is not None:
        return not bool(is_end)
    more = _find_meta(payload, ("has_more", "hasMore"))
    return True if more is None else bool(more) and more not in ("0", "false")


def _next_cursor(payload: Any, fallback: int) -> int:
    value = _parse_count(_find_meta(payload, ("cursor", "next_cursor", "offset")))
    return value if value and value > 0 else fallback


async def collect_tikhub(
    platforms: list[str],
    keywords: list[str],
    *,
    per_keyword: int = 20,
    api_key: str | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    api_key = (api_key or "").strip() or tikhub_api_key()
    if not api_key:
        raise CompetitorCollectError(
            "请在配置文件的模型配置中保存 TikHub 密钥，或配置 TIKHUB_API_KEY 环境变量",
            status_code=422,
        )
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    timeout = httpx.Timeout(TIKHUB_ATTEMPT_TIMEOUT, connect=8)
    proxy = tikhub_proxy()
    async with contextlib.AsyncExitStack() as stack:
        clients: list[tuple[str, httpx.AsyncClient]] = []
        if proxy:
            clients.append(
                (
                    "proxy",
                    await stack.enter_async_context(
                        httpx.AsyncClient(timeout=timeout, headers=headers, proxy=proxy)
                    ),
                )
            )
        # 直连客户端不读取系统代理环境变量，作为代理失效时的兜底
        clients.append(
            (
                "direct",
                await stack.enter_async_context(
                    httpx.AsyncClient(timeout=timeout, headers=headers, trust_env=False)
                ),
            )
        )
        api = _TikHubClient(clients, proxy)

        async def safe(label: str, coro: Any) -> Any:
            try:
                return await coro
            except CompetitorCollectError as exc:
                warnings.append(f"{label}：{exc}")
                return None

        def fetch_page(
            platform: str, keyword: str, page: int, cursor: int, token: dict[str, str]
        ) -> Any:
            if platform == "douyin":
                # 翻页必须带上一页返回的 search_id / backtrace，否则接口返回 400
                return api.post(
                    "/api/v1/douyin/search/fetch_video_search_v2",
                    {
                        "keyword": keyword,
                        "cursor": cursor,
                        "search_id": token.get("search_id", ""),
                        "backtrace": token.get("backtrace", ""),
                    },
                )
            if platform == "xiaohongshu":
                return api.get(
                    "/api/v1/xiaohongshu/app_v2/search_notes",
                    {"keyword": keyword, "page": page + 1},
                )
            return api.get(
                "/api/v1/zhihu/web/fetch_article_search_v3",
                {"keyword": keyword, "limit": min(per_keyword, 20), "offset": cursor},
            )

        async def search_keyword(
            platform: str, keyword: str, label: str
        ) -> list[dict[str, Any]]:
            """逐页搜索直到凑满每词条数，或平台没有更多结果。"""
            found: list[dict[str, Any]] = []
            seen: set[str] = set()
            cursor = 0
            token: dict[str, str] = {}
            failed = False
            for page in range(TIKHUB_SEARCH_MAX_PAGES):
                try:
                    data = await fetch_page(platform, keyword, page, cursor, token)
                except CompetitorCollectError as exc:
                    if found:
                        # 首页已有结果，翻页失败只影响补足条数，不作为采集错误
                        warnings.append(
                            f"{label}「{keyword}」第 {page + 1} 页翻页失败，已保留前 {len(found)} 条"
                        )
                    else:
                        warnings.append(f"{label}「{keyword}」第 {page + 1} 页：{exc}")
                    failed = True
                    break
                batch = extract_items(
                    data,
                    platform=platform,
                    kind="post",
                    keyword=keyword,
                    channel=label,
                )
                fresh = [i for i in batch if i["text"][:80] not in seen]
                for item in fresh[: per_keyword - len(found)]:
                    seen.add(item["text"][:80])
                    found.append(item)
                if len(found) >= per_keyword or not fresh or not _has_more(data):
                    break
                cursor = _next_cursor(data, cursor + len(batch))
                for key, names in (
                    ("search_id", ("search_id", "searchId", "impr_id", "logid")),
                    ("backtrace", ("backtrace",)),
                ):
                    value = _find_meta(data, names)
                    if value:
                        token[key] = str(value)
            if len(found) < per_keyword and not failed:
                warnings.append(
                    f"{label}「{keyword}」仅搜到 {len(found)} 条（每词设定 {per_keyword} 条，平台无更多结果）"
                )
            return found

        searches = [
            (platform, keyword, label)
            for keyword in keywords
            for platform, label in (
                ("douyin", "TikHub 抖音视频搜索"),
                ("xiaohongshu", "TikHub 小红书笔记搜索"),
                ("zhihu", "TikHub 知乎搜索"),
            )
            if platform in platforms
        ]
        for batch in await asyncio.gather(
            *(search_keyword(*search) for search in searches)
        ):
            items.extend(batch)

        if "douyin" in platforms:
            videos = sorted(
                (i for i in items if i["platform"] == "douyin" and i["ref_id"]),
                key=lambda i: i.get("likes") or 0,
                reverse=True,
            )[:5]
            comment_results = await asyncio.gather(
                *(
                    safe(
                        "TikHub 抖音评论",
                        api.get(
                            "/api/v1/douyin/app/v3/fetch_video_comments",
                            {"aweme_id": video["ref_id"], "cursor": 0, "count": 20},
                        ),
                    )
                    for video in videos
                )
            )
            for video, data in zip(videos, comment_results, strict=True):
                if data is not None:
                    items.extend(
                        extract_items(
                            data,
                            platform="douyin",
                            kind="comment",
                            keyword=video["keyword"],
                            channel="TikHub 抖音评论",
                            parent_ref=video["ref_id"],
                            parent_url=video["url"],
                            limit=20,
                        )
                    )
            hot = await safe(
                "TikHub 抖音热榜",
                api.get("/api/v1/douyin/web/fetch_hot_search_result", {}),
            )
            if hot is not None:
                items.extend(
                    extract_items(
                        hot,
                        platform="douyin",
                        kind="hot",
                        keyword="",
                        channel="TikHub 抖音热榜",
                        limit=30,
                    )
                )
        if "xiaohongshu" in platforms:
            notes = sorted(
                (i for i in items if i["platform"] == "xiaohongshu" and i["ref_id"]),
                key=lambda i: i.get("likes") or 0,
                reverse=True,
            )[:3]
            comment_results = await asyncio.gather(
                *(
                    safe(
                        "TikHub 小红书评论",
                        api.get(
                            "/api/v1/xiaohongshu/app_v2/get_note_comments",
                            {"note_id": note["ref_id"]},
                        ),
                    )
                    for note in notes
                )
            )
            for note, data in zip(notes, comment_results, strict=True):
                if data is not None:
                    items.extend(
                        extract_items(
                            data,
                            platform="xiaohongshu",
                            kind="comment",
                            keyword=note["keyword"],
                            channel="TikHub 小红书评论",
                            parent_ref=note["ref_id"],
                            parent_url=note["url"],
                            limit=20,
                        )
                    )
    if "ecommerce" in platforms:
        warnings.append("电商价格需用轻量档提供商品页链接采集，深度档不含电商接口")
    if not items and warnings:
        raise CompetitorCollectError("TikHub 采集全部失败：" + "；".join(warnings[:3]))
    return items, warnings


# ---------------------------------------------------------------- opencli（标准）

_OPENCLI_SITES = {"douyin": "douyin", "xiaohongshu": "xiaohongshu", "zhihu": "zhihu"}
_OPENCLI_LIMITS = {"douyin": 30}
OPENCLI_TIMEOUT = 90
_OPENCLI_HOMES = {
    "douyin": "https://www.douyin.com",
    "xiaohongshu": "https://www.xiaohongshu.com",
    "zhihu": "https://www.zhihu.com",
}


def _opencli_error_text(site: str, raw: str) -> str:
    """把 opencli 的 YAML 错误输出转成可执行的中文提示。"""
    text = (raw or "").strip()
    if "AUTH_REQUIRED" in text or "login wall" in text:
        return f"需要登录：请在装有 OpenCLI 扩展的 Chrome 中登录 {_OPENCLI_HOMES.get(site, site)} 后重试"
    if "out of memory" in text:
        return "opencli（Node）内存不足崩溃，请关闭部分程序后重试"
    if text == "timeout":
        return "执行超时，请确认 Chrome 已打开且 OpenCLI 扩展已连接"
    message = re.search(r"message:\s*(.+)", text)
    return (message.group(1) if message else text or "无输出")[:160]


def _opencli_fatal(raw: str) -> bool:
    """登录失效、扩展未连接、超时属于平台级故障，换关键词重试也无济于事。"""
    text = (raw or "").strip()
    lowered = text.lower()
    return (
        text == "timeout"
        or "AUTH_REQUIRED" in text
        or "login wall" in lowered
        or "not connected" in lowered
        or "无法启动 opencli" in text
    )


async def _run_opencli(args: list[str], timeout: int = 120) -> tuple[int, str, str]:
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        return -1, "", f"无法启动 opencli：{exc}"
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except TimeoutError:
        process.kill()
        await process.wait()
        return -1, "", "timeout"
    return (
        process.returncode or 0,
        stdout.decode("utf-8", "replace"),
        stderr.decode("utf-8", "replace"),
    )


async def collect_opencli(
    platforms: list[str],
    keywords: list[str],
    *,
    per_keyword: int = 20,
    tikhub_key: str | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    command = opencli_command()
    if not command:
        raise CompetitorCollectError(
            "未检测到 opencli 命令行（Chrome 扩展之外还需 CLI）：请执行 "
            f"npm install -g {OPENCLI_PACKAGE}，或设置 OPENCLI_BIN 指向 opencli 可执行文件",
            status_code=422,
        )
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    configured_tikhub_key = (tikhub_key or "").strip() or tikhub_api_key()
    # 平台级失败原因：登录失效 / 扩展未连接时同平台其余关键词必然同样失败，直接跳过
    failed: dict[str, str] = {}
    for platform in platforms:
        site = _OPENCLI_SITES.get(platform)
        name = COMPETITOR_PLATFORMS.get(platform, platform)
        if not site:
            warnings.append(f"opencli 不支持平台：{name}")
            continue
        limit = min(per_keyword, _OPENCLI_LIMITS.get(site, per_keyword))
        label = f"opencli {name}搜索"
        got = 0
        for keyword in keywords:
            code, output, error = await _run_opencli(
                [
                    *command,
                    site,
                    "search",
                    keyword,
                    "--limit",
                    str(limit),
                    "-f",
                    "json",
                ],
                timeout=OPENCLI_TIMEOUT,
            )
            if code != 0 or not output.strip():
                raw = error or output
                reason = _opencli_error_text(site, raw)
                if _opencli_fatal(raw):
                    failed[platform] = reason
                    break
                warnings.append(f"{label}「{keyword}」失败：{reason}")
                continue
            try:
                data = json.loads(output)
            except ValueError:
                warnings.append(f"{label}「{keyword}」输出不是 JSON")
                continue
            batch = extract_items(
                data, platform=platform, kind="post", keyword=keyword, channel=label
            )
            got += len(batch)
            items.extend(batch)
        if not got and platform not in failed and keywords:
            failed[platform] = "未采到任何内容"

    if failed and configured_tikhub_key:
        # opencli 不可用的平台自动改用 TikHub 补采，避免整次采集失败
        fallback = [p for p in failed if p in _OPENCLI_SITES]
        try:
            extra, extra_warnings = await collect_tikhub(
                fallback,
                keywords,
                per_keyword=per_keyword,
                api_key=configured_tikhub_key,
            )
        except CompetitorCollectError as exc:
            extra, extra_warnings = [], [str(exc)]
        items.extend(extra)
        warnings.extend(extra_warnings)
        recovered = {item.get("platform") for item in extra}
        for platform in fallback:
            name = COMPETITOR_PLATFORMS.get(platform, platform)
            if platform in recovered:
                warnings.append(
                    f"opencli {name}不可用（{failed.pop(platform)}），已自动改用 TikHub 深度采集"
                )
    for platform, reason in failed.items():
        warnings.append(
            f"opencli {COMPETITOR_PLATFORMS.get(platform, platform)}：{reason}"
        )

    if not items and warnings:
        hint = (
            ""
            if configured_tikhub_key
            else "；也可在 .env 配置 TIKHUB_API_KEY，opencli 不可用时将自动改用 TikHub"
        )
        raise CompetitorCollectError(
            "opencli 采集全部失败：" + "；".join(warnings[:4]) + hint
        )
    return items, warnings


# ---------------------------------------------------------------- 公开页面（轻量）

_ECOMMERCE_HOSTS = (
    "jd.com",
    "taobao.com",
    "tmall.com",
    "yangkeduo.com",
    "pinduoduo.com",
    "jd.hk",
)
_META_RE = re.compile(
    r'<meta[^>]+(?:name|property)=["\'](?:description|og:description|og:title)["\'][^>]*content=["\']([^"\']+)',
    re.IGNORECASE,
)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_SCRIPT_RE = re.compile(
    r"<(script|style|noscript)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL
)


def _platform_of_url(url: str) -> str:
    host = urlparse(url).hostname or ""
    if any(host.endswith(item) for item in _ECOMMERCE_HOSTS):
        return "ecommerce"
    for key, domain in (
        ("douyin", "douyin.com"),
        ("xiaohongshu", "xiaohongshu.com"),
        ("zhihu", "zhihu.com"),
    ):
        if host.endswith(domain):
            return key
    return "web"


def search_link_keyword(url: str) -> tuple[str, str] | None:
    """识别小红书/抖音/知乎搜索页链接，返回 (平台, 关键词)。

    这类页面由脚本渲染、需要登录，直接抓取拿不到内容，改走 opencli 搜索。
    """
    parsed = urlparse(url)
    platform = _platform_of_url(url)
    query = parse_qs(parsed.query)
    keyword = ""
    if platform == "xiaohongshu" and parsed.path.startswith("/search_result"):
        keyword = (query.get("keyword") or [""])[0]
    elif platform == "douyin" and parsed.path.startswith("/search/"):
        keyword = unquote(parsed.path[len("/search/") :].split("/")[0])
    elif platform == "zhihu" and parsed.path.startswith("/search"):
        keyword = (query.get("q") or [""])[0]
    keyword = keyword.strip()
    return (platform, keyword) if keyword else None


async def collect_light(
    urls: list[str], *, per_keyword: int = 20
) -> tuple[list[dict[str, Any]], list[str]]:
    if not urls:
        raise CompetitorCollectError(
            "请粘贴至少一个链接（商品页/笔记/文章，或按产品名生成的搜索链接）",
            status_code=422,
        )
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    searches: dict[str, list[str]] = {}
    page_urls: list[str] = []
    for url in urls:
        found = search_link_keyword(url)
        if found:
            searches.setdefault(found[0], []).append(found[1])
        else:
            page_urls.append(url)
    for platform, keywords in searches.items():
        try:
            found_items, found_warnings = await collect_opencli(
                [platform], list(dict.fromkeys(keywords)), per_keyword=per_keyword
            )
        except CompetitorCollectError as exc:
            warnings.append(f"{COMPETITOR_PLATFORMS[platform]}搜索链接：{exc}")
            continue
        items.extend(found_items)
        warnings.extend(found_warnings)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    async with httpx.AsyncClient(
        timeout=20, headers=headers, follow_redirects=True
    ) as client:
        for url in urls:
            try:
                response = await client.get(url)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                warnings.append(f"抓取失败 {url[:80]}：{type(exc).__name__}")
                continue
            page = response.text[:800000]
            title_match = _TITLE_RE.search(page)
            title = _clean_text(title_match.group(1)) if title_match else ""
            metas = [_clean_text(item) for item in _META_RE.findall(page)]
            body = _clean_text(_SCRIPT_RE.sub(" ", page))
            text = "；".join(dict.fromkeys(filter(None, [*metas, body[:400]])))
            if len(text) < 4 and not title:
                warnings.append(
                    f"页面无可读文本（可能需要登录或由脚本渲染）：{url[:80]}"
                )
                continue
            prices = [float(p) for p in _PRICE_RE.findall(page)][:20]
            platform = _platform_of_url(url)
            items.append(
                {
                    "item_id": "",
                    "platform": platform,
                    "kind": "product" if platform == "ecommerce" else "page",
                    "channel": "公开页面抓取",
                    "keyword": "",
                    "title": title[:120],
                    "text": (text or title)[:_TEXT_LIMIT],
                    "author": "",
                    "likes": None,
                    "comments": None,
                    "shares": None,
                    "collects": None,
                    "heat": None,
                    "price": min(prices) if prices else None,
                    "url": str(response.url)[:500],
                    "ref_id": "",
                    "parent_ref": "",
                    "collected_at": _now(),
                }
            )
    if not items:
        raise CompetitorCollectError("公开页面全部抓取失败：" + "；".join(warnings[:3]))
    return items, warnings


# ---------------------------------------------------------------- 汇总


def merge_items(
    existing: list[dict[str, Any]], new_items: list[dict[str, Any]], *, mode: str
) -> tuple[list[dict[str, Any]], int]:
    """合并去重并分配稳定编号 c001…；返回 (合并结果, 新增条数)。"""

    def identity(item: dict[str, Any]) -> tuple[str, str, str, str]:
        kind = item.get("kind", "")
        ref = item.get("ref_id") if kind in {"product", "post"} else None
        text = item.get("text", "")
        return (
            item["platform"],
            kind,
            item.get("parent_ref") or "",
            _feedback_key(text) if kind in _FEEDBACK_BODY else str(ref or text[:80]),
        )

    result = list(existing)
    positions = {identity(item): index for index, item in enumerate(result)}
    next_no = 1 + max(
        (
            int(item["item_id"][1:])
            for item in result
            if re.fullmatch(r"c\d+", item.get("item_id", ""))
        ),
        default=0,
    )
    added = 0
    for item in new_items:
        key = identity(item)
        if key in positions:
            index = positions[key]
            previous = result[index]
            if item.get("kind") in _FEEDBACK_BODY:
                if (item.get("likes") or 0) > (previous.get("likes") or 0):
                    result[index] = {
                        **previous,
                        **item,
                        "url": item.get("url") or previous.get("url", ""),
                        "uid": previous.get("uid", ""),
                        "item_id": previous["item_id"],
                        "source_mode": mode,
                    }
            elif item.get("kind") == "product" and item.get("ref_id"):
                updated = {
                    **previous,
                    **{
                        k: v
                        for k, v in item.items()
                        if k not in {"uid", "item_id", "source_mode"}
                        and v not in (None, "", {}, [])
                    },
                }
                # 一次详情失败时不把旧规格嫁接到同一淘宝商品的另一种报价上。
                if (
                    item.get("platform") == "taobao"
                    and not item.get("spec")
                    and (
                        item.get("price") is not None
                        and item.get("price") != previous.get("price")
                    )
                ):
                    updated["spec"] = ""
                if any(
                    previous.get(k) != updated.get(k)
                    for k in ("price", "spec", "brand", "sales", "title", "url")
                ):
                    if (
                        "price" in item
                        and item["price"] is not None
                        and not item.get("price_data")
                    ):
                        updated.pop("price_data", None)
                    result[index] = updated
            continue
        if len(result) >= COMPETITOR_ITEM_LIMIT:
            continue
        positions[key] = len(result)
        item = dict(item)
        item["item_id"] = f"c{next_no:03d}"
        item["source_mode"] = mode
        item["uid"] = uuid.uuid4().hex[:12]
        next_no += 1
        result.append(item)
        added += 1
    return result, added
