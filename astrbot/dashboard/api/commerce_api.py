from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from astrbot.dashboard.responses import ApiError, ok
from astrbot.dashboard.services.commerce_api_service import CommerceApiError

from .auth import require_dashboard_user, require_scope

router = APIRouter(prefix="/commerce-api", tags=["Commerce API"])


class ConfigPayload(BaseModel):
    just_api_key: str | None = Field(default=None, max_length=500)
    tik_api_key: str | None = Field(default=None, max_length=500)
    tikhub_api_key: str | None = Field(default=None, max_length=500)
    model_settings: dict[str, Any] | None = Field(default=None, alias="model_config")
    image_prompt: str | None = Field(default=None, max_length=10000)


class QueryPayload(BaseModel):
    platform: str = Field(pattern="^(taobao|tmall|jd)$")
    action: str = Field(min_length=1, max_length=30)
    params: dict[str, Any] = Field(default_factory=dict)


@router.get("/config")
async def get_config(request: Request):
    await require_dashboard_user(request)
    try:
        return ok(request.app.state.services.commerce_api.public_config())
    except CommerceApiError as exc:
        raise ApiError(str(exc), status_code=exc.status_code) from None


@router.put("/config")
async def save_config(payload: ConfigPayload, request: Request):
    await require_dashboard_user(request)
    try:
        return ok(
            request.app.state.services.commerce_api.save(
                payload.model_dump(exclude_unset=True, by_alias=True)
            )
        )
    except CommerceApiError as exc:
        raise ApiError(str(exc), status_code=exc.status_code) from None


@router.post("/query")
async def query(payload: QueryPayload, request: Request):
    await require_scope(request, "data")
    try:
        result = await request.app.state.services.commerce_api.query(
            payload.platform, payload.action, payload.params
        )
        return ok(result)
    except CommerceApiError as exc:
        raise ApiError(str(exc), status_code=exc.status_code) from None
