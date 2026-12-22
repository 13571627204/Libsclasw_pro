from __future__ import annotations

import json
import stat
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from astrbot.dashboard.api.commerce_api import ConfigPayload, router
from astrbot.dashboard.responses import ApiError
from astrbot.dashboard.services.commerce_api_service import (
    CommerceApiError,
    CommerceApiService,
)
from astrbot.dashboard.services.pharma_translator_service import PharmaTranslatorService


@pytest.fixture
def service(tmp_path):
    return CommerceApiService(root=tmp_path / "commerce_api")


def test_credentials_encrypted_preserved_and_cleared(service):
    saved = service.save(
        {
            "just_api_key": "just-secret-key",
            "tik_api_key": "tik-secret-key",
            "tikhub_api_key": "tikhub-secret-key",
        }
    )
    assert saved == {
        "just_api_key_set": True,
        "tik_api_key_set": True,
        "tikhub_api_key_set": True,
    }
    raw = service.config_path.read_text()
    assert all(
        secret not in raw
        for secret in ("just-secret-key", "tik-secret-key", "tikhub-secret-key")
    )
    assert stat.S_IMODE(service.key_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(service.config_path.stat().st_mode) == 0o600
    reloaded = CommerceApiService(root=service.root)
    assert reloaded._read()["just_api_key"] == "just-secret-key"
    assert reloaded.get_secret("tikhub_api_key") == "tikhub-secret-key"
    reloaded.save({"tik_api_key": "replacement"})
    assert reloaded._read()["just_api_key"] == "just-secret-key"
    assert reloaded.save({"just_api_key": ""})["just_api_key_set"] is False
    assert reloaded.public_config()["tik_api_key_set"] is True
    assert reloaded.public_config()["tikhub_api_key_set"] is True


def test_pydantic_alias_and_schema():
    body = ConfigPayload.model_validate({"model_config": {"model": "example"}})
    assert body.model_dump(exclude_unset=True, by_alias=True) == {
        "model_config": {"model": "example"}
    }
    assert "model_config" in ConfigPayload.model_json_schema()["properties"]
    assert ConfigPayload().model_dump(exclude_unset=True, by_alias=True) == {}


def test_corruption_does_not_overwrite_existing_credentials(service):
    service.save({"just_api_key": "original"})
    original = service.config_path.read_bytes()
    service.key_path.write_bytes(b"invalid-key")
    with pytest.raises(CommerceApiError):
        service.save({"just_api_key": "replacement"})
    assert service.config_path.read_bytes() == original


def test_missing_encryption_key_is_reported(service):
    service.save({"just_api_key": "original"})
    service.key_path.unlink()
    with pytest.raises(CommerceApiError, match="丢失"):
        service.public_config()
    assert not service.key_path.exists()


def test_pharma_service_uses_the_same_encrypted_credential_store(tmp_path):
    commerce_api = CommerceApiService(root=tmp_path / "commerce_api")
    pharma = PharmaTranslatorService(tmp_path, commerce_api=commerce_api)
    commerce_api.save(
        {"just_api_key": "just-key", "tikhub_api_key": "tikhub-key"}
    )

    assert pharma.commerce_api is commerce_api
    assert pharma.commerce_api.public_config() == {
        "just_api_key_set": True,
        "tik_api_key_set": False,
        "tikhub_api_key_set": True,
    }


# Expectations independently transcribed from official endpoint documentation.
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "platform,action,params,path,expected",
    [
        (
            "taobao",
            "search",
            {"keyword": "手机", "page": 2},
            "/api/taobao/search-item-list/v2",
            {"keyword": "手机", "page": "2"},
        ),
        (
            "tmall",
            "detail",
            {"itemId": "123"},
            "/api/taobao/get-item-detail/v2",
            {"itemId": "123"},
        ),
        (
            "taobao",
            "detail",
            {"item_id": "123"},
            "/api/taobao/get-item-detail/v2",
            {"itemId": "123"},
        ),
        (
            "taobao",
            "reviews",
            {"itemId": "123", "page": 2, "orderType": "general"},
            "/api/taobao/get-item-comment/v3",
            {"itemId": "123", "page": "2", "orderType": "general"},
        ),
        (
            "taobao",
            "questions",
            {"itemId": "123", "page": 1},
            "/api/taobao/get-social-feed/v1",
            {"itemId": "123", "page": "1"},
        ),
        (
            "taobao",
            "sales",
            {"itemId": "123"},
            "/api/taobao/get-item-sale/v1",
            {"itemId": "123"},
        ),
        (
            "jd",
            "search",
            {"keyword": "手机"},
            "/api/jd/search-item-list/v1",
            {"keyword": "手机"},
        ),
        (
            "jd",
            "detail",
            {"itemId": "123"},
            "/api/jd/get-item-detail/v3",
            {"itemId": "123"},
        ),
        (
            "jd",
            "price",
            {"itemIds": "123,456"},
            "/api/jd/get-item-price/v2",
            {"itemIds": "123,456"},
        ),
        (
            "jd",
            "reviews",
            {"itemId": "123", "page": 2},
            "/api/jd/get-item-comments/v1",
            {"itemId": "123", "page": "2"},
        ),
        (
            "douyin",
            "search",
            {"keyword": "睡眠", "page": 2, "searchId": "next-search", "sortType": "_1"},
            "/api/douyin/search-video/v4",
            {
                "keyword": "睡眠",
                "page": "2",
                "searchId": "next-search",
                "sortType": "_1",
            },
        ),
        (
            "douyin",
            "detail",
            {"videoId": "123456"},
            "/api/douyin/get-video-detail/v2",
            {"videoId": "123456"},
        ),
        (
            "douyin",
            "comments",
            {"awemeId": "123456", "page": 2},
            "/api/douyin/get-video-comment/v1",
            {"awemeId": "123456", "page": "2"},
        ),
        (
            "xiaohongshu",
            "search",
            {"keyword": "睡眠", "page": 2, "sort": "popularity_descending"},
            "/api/xiaohongshu/search-note/v2",
            {"keyword": "睡眠", "page": "2", "sort": "popularity_descending"},
        ),
        (
            "xiaohongshu",
            "detail",
            {"noteId": "abc123"},
            "/api/xiaohongshu/get-note-detail/v1",
            {"noteId": "abc123"},
        ),
        (
            "xiaohongshu",
            "comments",
            {"noteId": "abc123", "lastCursor": "cursor/next=="},
            "/api/xiaohongshu/get-note-comment/v2",
            {"noteId": "abc123", "lastCursor": "cursor/next=="},
        ),
    ],
)
async def test_official_endpoints(tmp_path, platform, action, params, path, expected):
    calls = []

    def handle(request):
        calls.append(request)
        assert request.url.host == "api.justoneapi.com"
        assert request.url.path == path
        assert dict(request.url.params) == {**expected, "token": "just-secret-key"}
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {"title": "商品"},
                "requestParams": {"query": {"token": "just-secret-key"}},
            },
        )

    service = CommerceApiService(tmp_path, httpx.MockTransport(handle))
    service.save({"just_api_key": "just-secret-key"})
    result = await service.query(platform, action, params)
    assert result["data"]["title"] == "商品"
    assert "just-secret-key" not in json.dumps(result)
    assert len(calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "params",
    [
        {},
        {"itemId": "abc"},
        {"itemId": "123", "token": "override"},
        {"itemId": "123", "page": 0},
        {"itemId": "123", "page": 1.5},
        {"itemId": "123", "orderType": "bad"},
    ],
)
async def test_invalid_parameters(service, params):
    with pytest.raises(CommerceApiError):
        await service.query("taobao", "reviews", params)


@pytest.mark.asyncio
async def test_tik_key_never_sent_to_justone(service):
    service.save({"tik_api_key": "tik-only-secret"})
    with pytest.raises(CommerceApiError, match="JustOneAPI"):
        await service.query("jd", "detail", {"itemId": "123"})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"code": 601, "message": "secret-key"}),
        httpx.Response(403, text="secret-key"),
        httpx.Response(200, text="not-json secret-key"),
        httpx.Response(200, json={"data": {}}),
    ],
)
async def test_upstream_errors_are_safe(tmp_path, response):
    service = CommerceApiService(tmp_path, httpx.MockTransport(lambda _: response))
    service.save({"just_api_key": "secret-key"})
    with pytest.raises(CommerceApiError) as error:
        await service.query("jd", "detail", {"itemId": "123"})
    assert "secret-key" not in str(error.value)
    assert error.value.status_code == 502


@pytest.mark.asyncio
async def test_timeout_no_retry(tmp_path):
    calls = []

    def handle(request):
        calls.append(request)
        raise httpx.ReadTimeout("URL contains secret-key", request=request)

    service = CommerceApiService(tmp_path, httpx.MockTransport(handle))
    service.save({"just_api_key": "secret-key"})
    with pytest.raises(CommerceApiError) as error:
        await service.query("jd", "detail", {"itemId": "123"})
    assert error.value.status_code == 504
    assert len(calls) == 1 and "secret-key" not in str(error.value)


@pytest.mark.asyncio
async def test_api_authentication_and_config_roundtrip(service):
    app = FastAPI()
    app.state.jwt_secret = "test-secret-for-signing-only-at-least-32-bytes"
    app.state.services = SimpleNamespace(commerce_api=service)
    app.include_router(router, prefix="/api/v1")

    @app.exception_handler(ApiError)
    async def handler(request: Request, exc: ApiError):
        return JSONResponse({"message": exc.message}, status_code=exc.status_code)

    import jwt

    token = jwt.encode({"username": "admin"}, app.state.jwt_secret, algorithm="HS256")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://test"
    ) as client:
        assert (await client.get("/api/v1/commerce-api/config")).status_code == 401
        assert (
            await client.put("/api/v1/commerce-api/config", json={"just_api_key": "x"})
        ).status_code == 401
        client.headers["Authorization"] = f"Bearer {token}"
        response = await client.put(
            "/api/v1/commerce-api/config",
            json={"just_api_key": "secret-value", "tikhub_api_key": "tikhub-secret"},
        )
        assert response.status_code == 200
        assert response.json()["data"]["just_api_key_set"] is True
        assert response.json()["data"]["tikhub_api_key_set"] is True
        assert "secret-value" not in response.text
        assert "tikhub-secret" not in response.text
        response = await client.get("/api/v1/commerce-api/config")
        assert response.status_code == 200 and "secret-value" not in response.text
