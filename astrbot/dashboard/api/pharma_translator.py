from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from astrbot.dashboard.responses import ApiError, ok
from astrbot.dashboard.services import pharma_competitor
from astrbot.dashboard.services.pharma_translator_service import (
    MAX_LITERATURE_DOC_BYTES,
    MAX_PDF_BYTES,
    LiteratureBusyError,
    PharmaTranslatorError,
    PharmaTranslatorService,
)

from .auth import AuthContext, require_scope

router = APIRouter(prefix="/pharma-translator", tags=["Pharma Translator"])
_BACKGROUND_TASKS: set[asyncio.Future[Any]] = set()


def _finish_background_task(task: asyncio.Future[Any]) -> None:
    _BACKGROUND_TASKS.discard(task)
    if not task.cancelled():
        task.exception()  # 已断开的请求无人等待结果，取走异常避免告警


async def _run_detached(coro: Any) -> Any:
    """长耗时 AI 任务：连接被代理/浏览器中断时仍在后台完成并落盘，前端可轮询项目取回结果。"""
    task = asyncio.ensure_future(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_finish_background_task)
    return await asyncio.shield(task)


class ConfirmProjectRequest(BaseModel):
    fields: list[dict[str, Any]] = Field(default_factory=list)
    keywords: list[dict[str, Any]] = Field(default_factory=list)
    comment: str = Field(default="", max_length=500)


class WorkflowActionRequest(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    data: dict[str, Any] = Field(default_factory=dict)
    payload: dict[str, Any] | None = None
    comment: str = Field(default="", max_length=500)


class LiteratureMatchRequest(BaseModel):
    kb_ids: list[str] = Field(default_factory=list, max_length=8)
    kb_names: list[str] = Field(default_factory=list, max_length=8)
    tier: str = Field(default="light", max_length=16)


class DimensionGenerateRequest(BaseModel):
    kb_ids: list[str] = Field(default_factory=list, max_length=8)
    kb_names: list[str] = Field(default_factory=list, max_length=8)
    search_mode: str = Field(default="auto", max_length=16)
    search_platforms: list[str] = Field(default_factory=list, max_length=4)


class UserVoicesRequest(BaseModel):
    voices: list[dict[str, Any]] = Field(min_length=1, max_length=20)


class CompetitorScanRequest(BaseModel):
    mode: str = Field(min_length=1, max_length=20)
    platforms: list[str] = Field(default_factory=list, max_length=4)
    keywords: list[str] = Field(default_factory=list, max_length=8)
    brands: list[str] = Field(default_factory=list, max_length=10)
    urls: list[str] = Field(default_factory=list, max_length=20)
    per_keyword: int = Field(default=20, ge=1, le=50)
    social_count: int = Field(default=100, ge=1, le=500)
    ecommerce_count: int = Field(default=10, ge=1, le=10)
    one_click_supplement: bool = False


class CompetitorAnalyzeRequest(BaseModel):
    our_price: str | None = Field(default=None, max_length=60)


class ContentBatchRequest(BaseModel):
    channels: list[str] | None = Field(default=None, max_length=10)
    total: int = Field(default=30, ge=1, le=50, strict=True)


class ContentChannelReworkRequest(BaseModel):
    channel: str = Field(min_length=1, max_length=20)
    reason: str = Field(min_length=1, max_length=40)
    comment: str = Field(min_length=1, max_length=500)


class ContentTopicItem(BaseModel):
    no: int = Field(ge=1, le=100)
    selected: bool = True
    publish_time: str = Field(default="", max_length=60)


class ContentTopicsRequest(BaseModel):
    topics: list[ContentTopicItem] = Field(min_length=1, max_length=100)


class ContentImagesRequest(BaseModel):
    content_id: str = Field(min_length=1, max_length=64)
    indexes: list[int] = Field(default_factory=list, max_length=8)


class ComplianceReviewRequest(BaseModel):
    kb_ids: list[str] = Field(default_factory=list, max_length=8)
    kb_names: list[str] = Field(default_factory=list, max_length=8)
    ai_search: bool = True


class ComplianceFilterRequest(BaseModel):
    kb_ids: list[str] = Field(default_factory=list, max_length=8)
    kb_names: list[str] = Field(default_factory=list, max_length=8)
    ai_search: bool = True
    inventory: list[dict[str, Any]] | None = Field(default=None, max_length=100)


class ComplianceTicketRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    risk_ids: list[str] = Field(default_factory=list, max_length=20)


class ComplianceTicketAnswerRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)
    expert_name: str = Field(min_length=1, max_length=40)


class ComplianceAiAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


def get_service(request: Request) -> PharmaTranslatorService:
    services = request.app.state.services
    service = services.pharma_translator
    shared_commerce_api = getattr(services, "commerce_api", None)
    if shared_commerce_api is not None:
        # Keep capability checks and collection on the exact credential store
        # used by /commerce-api/config, even if a legacy service was built
        # before the shared dependency was wired into the application.
        service.commerce_api = shared_commerce_api
    return service


async def require_pharma_scope(request: Request) -> AuthContext:
    return await require_scope(request, "data")


def _translate_error(exc: PharmaTranslatorError) -> ApiError:
    if isinstance(exc, LiteratureBusyError):
        return ApiError(
            str(exc), status_code=409, data={"literature_operation": exc.operation}
        )
    return ApiError(str(exc), status_code=exc.status_code)


async def _read_limited(file: UploadFile, max_bytes: int = MAX_PDF_BYTES) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > max_bytes:
            raise ApiError(
                f"上传文件超过 {max_bytes // (1024 * 1024)} MB", status_code=413
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/analyze")
async def analyze_leaflet(
    product_name: str = Form(default=""),
    product_type: str = Form(default="自动识别"),
    manual_text: str = Form(default=""),
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    content = await _read_limited(file)
    try:
        result = await service.analyze(
            username=auth.username,
            product_name=product_name,
            product_type=product_type,
            filename=file.filename or "document",
            content=content,
            manual_text=manual_text,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.get("/projects")
async def list_projects(
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    return ok(await asyncio.to_thread(service.list_projects, auth.username))


@router.get("/projects/{project_id}")
async def get_project(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(service.get_project, auth.username, project_id)
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.delete("/projects/{project_id}")
async def delete_project(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        await asyncio.to_thread(service.delete_project, auth.username, project_id)
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok({"project_id": project_id})


# 废弃接口：前端已改用 /workflow/actions 统一驱动流程，仅为兼容旧客户端保留，新功能请勿对接
@router.post("/projects/{project_id}/confirm")
async def confirm_project(
    project_id: str,
    payload: ConfirmProjectRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await asyncio.to_thread(
            service.confirm_project,
            username=auth.username,
            project_id=project_id,
            fields=payload.fields,
            keywords=payload.keywords,
            comment=payload.comment,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.post("/projects/{project_id}/workflow/actions")
async def apply_workflow_action(
    project_id: str,
    request_payload: WorkflowActionRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        # 内容生成、合规扫描为同步 CPU 重活，放线程池避免卡死事件循环
        result = await asyncio.to_thread(
            service.workflow_action,
            username=auth.username,
            project_id=project_id,
            action=request_payload.action,
            payload=request_payload.data or request_payload.payload or {},
            comment=request_payload.comment,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.post("/projects/{project_id}/dimensions/generate")
async def generate_dimensions(
    project_id: str,
    payload: DimensionGenerateRequest | None = None,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    payload = payload or DimensionGenerateRequest()
    try:
        return ok(
            await _run_detached(
                service.generate_dimensions(
                    auth.username,
                    project_id,
                    kb_ids=payload.kb_ids,
                    kb_names=payload.kb_names,
                    search_mode=payload.search_mode,
                    search_platforms=payload.search_platforms,
                )
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/channels/analyze")
async def analyze_channel_material(
    project_id: str,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    """现有渠道：上传渠道资料（JPG/PNG/PDF），按原文关键词分析五类渠道。"""
    content = await _read_limited(file)
    try:
        result = await service.analyze_channels(
            username=auth.username,
            project_id=project_id,
            filename=file.filename or "channels",
            content=content,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.get("/projects/{project_id}/literature/status")
async def literature_status(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(service.literature_status, auth.username, project_id)
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/literature")
async def upload_literature(
    project_id: str,
    doc_kind: str = Form(...),
    files: list[UploadFile] = File(...),
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    if len(files) > 10:
        raise ApiError("单次最多上传 10 份文献", status_code=422)
    payloads: list[tuple[str, bytes]] = []
    failures: list[dict[str, str]] = []
    for file in files:
        filename = file.filename or "document"
        try:
            payloads.append(
                (filename, await _read_limited(file, MAX_LITERATURE_DOC_BYTES))
            )
        except ApiError as exc:
            failures.append({"filename": filename, "reason": str(exc.message)})
        finally:
            await file.close()
    try:
        result = await _run_detached(
            service.add_literature(
                username=auth.username,
                project_id=project_id,
                files=payloads,
                doc_kind=doc_kind,
                failures=failures,
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.delete("/projects/{project_id}/literature/{doc_id}")
async def delete_literature(
    project_id: str,
    doc_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await asyncio.to_thread(
            service.remove_literature,
            username=auth.username,
            project_id=project_id,
            doc_id=doc_id,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.post("/projects/{project_id}/literature/match")
async def match_literature(
    project_id: str,
    payload: LiteratureMatchRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await _run_detached(
            service.run_literature_match(
                username=auth.username,
                project_id=project_id,
                kb_ids=payload.kb_ids,
                kb_names=payload.kb_names,
                tier=payload.tier,
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.get("/projects/{project_id}/literature/triple-table.csv")
async def export_literature_triple_table(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        filename, content = await asyncio.to_thread(
            service.export_literature_triple_csv, auth.username, project_id
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"
        },
    )


@router.get("/literature/redlines")
async def list_literature_redlines(
    project_id: str | None = None,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(
                service.list_literature_redlines, auth.username, project_id
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


# 废弃接口：前端已不调用（SKU 复用状态统一走 /sku-reuse），仅测试覆盖，保留以兼容旧客户端
@router.get("/projects/{project_id}/literature/archive")
async def get_literature_archive(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(
                service.get_literature_sku_archive, auth.username, project_id
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


# 废弃接口：前端已不调用，仅测试覆盖，保留以兼容旧客户端
@router.post("/projects/{project_id}/literature/archive/reuse")
async def reuse_literature_archive(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(
                service.reuse_literature_archive, auth.username, project_id
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


# 废弃接口：用户声音导入入口已从界面移除，前端不再调用
@router.post("/projects/{project_id}/user-voices")
async def add_user_voices(
    project_id: str,
    payload: UserVoicesRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await asyncio.to_thread(
            service.add_user_voices,
            username=auth.username,
            project_id=project_id,
            voices=payload.voices,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


# 废弃接口：用户声音删除入口已从界面移除，前端不再调用
@router.delete("/projects/{project_id}/user-voices/{voice_id}")
async def remove_user_voice(
    project_id: str,
    voice_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await asyncio.to_thread(
            service.remove_user_voice,
            username=auth.username,
            project_id=project_id,
            voice_id=voice_id,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.get("/competitor/capabilities")
async def competitor_capabilities(
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    config = service.commerce_api.public_config()
    return ok(
        pharma_competitor.capabilities(
            just_api_configured=bool(config.get("just_api_key_set")),
            tik_api_configured=bool(config.get("tik_api_key_set")),
            tikhub_key_configured=bool(config.get("tikhub_api_key_set")),
        )
    )


@router.post("/projects/{project_id}/competitor/scan")
async def scan_competitors(
    project_id: str,
    payload: CompetitorScanRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await _run_detached(
            service.scan_competitors(
                auth.username,
                project_id,
                mode=payload.mode,
                platforms=payload.platforms,
                keywords=payload.keywords,
                brands=payload.brands,
                urls=payload.urls,
                per_keyword=payload.per_keyword,
                social_count=payload.social_count,
                ecommerce_count=payload.ecommerce_count,
                one_click_supplement=payload.one_click_supplement,
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.post("/projects/{project_id}/competitor/analyze")
async def analyze_competitors(
    project_id: str,
    payload: CompetitorAnalyzeRequest | None = None,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await _run_detached(
                service.analyze_competitors(
                    auth.username,
                    project_id,
                    our_price=payload.our_price if payload else None,
                )
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/scenes/generate")
async def generate_scene_candidates(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    """基于竞品扫描结果生成 8—12 个可复核场景候选。"""
    try:
        return ok(
            await asyncio.to_thread(
                service.generate_scene_candidates, auth.username, project_id
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/scenes/selection")
async def update_scene_selection(
    project_id: str,
    payload: dict[str, Any],
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(
                service.update_scene_selection,
                auth.username,
                project_id,
                payload,
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/scenes/confirm")
async def confirm_scene_candidates(
    project_id: str,
    payload: dict[str, Any] | None = None,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(
                service.workflow_action,
                username=auth.username,
                project_id=project_id,
                action="confirm_scenes",
                payload=payload or {},
                comment="",
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/content-batch/generate")
async def generate_content_batch(
    project_id: str,
    payload: ContentBatchRequest | None = None,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    payload = payload or ContentBatchRequest()
    try:
        return ok(
            await _run_detached(
                service.generate_content_batch(
                    auth.username,
                    project_id,
                    channels=payload.channels,
                    total=payload.total,
                )
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/content-batch/rework")
async def rework_content_channel(
    project_id: str,
    payload: ContentChannelReworkRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            service.start_rework(
                auth.username,
                project_id,
                channel=payload.channel,
                reason=payload.reason,
                comment=payload.comment,
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.get("/projects/{project_id}/content-batch/rework")
async def rework_status(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(service.rework_status, auth.username, project_id)
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/content-batch/auto-fix")
async def auto_fix_content(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(service.start_auto_fix(auth.username, project_id))
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.get("/projects/{project_id}/content-batch/auto-fix")
async def auto_fix_status(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(service.auto_fix_status, auth.username, project_id)
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/content-batch/topics")
async def update_content_topics(
    project_id: str,
    payload: ContentTopicsRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(
                service.update_content_topics,
                auth.username,
                project_id,
                topics=[topic.model_dump() for topic in payload.topics],
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/content-batch/images")
async def generate_content_images(
    project_id: str,
    payload: ContentImagesRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await _run_detached(
                service.generate_content_images(
                    auth.username,
                    project_id,
                    content_id=payload.content_id,
                    indexes=payload.indexes or None,
                )
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/content-batch/images-all")
async def generate_all_content_images(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    """启动全项目批量配图后台任务（全部内容的全局并发池），立即返回任务状态。"""
    try:
        return ok(service.start_all_content_images(auth.username, project_id))
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.get("/projects/{project_id}/content-batch/images-all")
async def all_content_images_status(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(
            await asyncio.to_thread(
                service.all_content_images_status, auth.username, project_id
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.get("/projects/{project_id}/content-images/{filename}")
async def get_content_image(
    project_id: str,
    filename: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        path = service.content_image_file(auth.username, project_id, filename)
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return FileResponse(path)


@router.get("/compliance/knowledge-base")
async def compliance_knowledge_base(
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    return ok(service.get_compliance_knowledge_base())


@router.post("/projects/{project_id}/compliance-filter/run")
async def run_compliance_filter(
    project_id: str,
    payload: ComplianceFilterRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await _run_detached(
            service.run_compliance_filter(
                username=auth.username,
                project_id=project_id,
                kb_ids=payload.kb_ids,
                kb_names=payload.kb_names,
                ai_search=payload.ai_search,
                inventory=payload.inventory,
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.get("/projects/{project_id}/content-footnote-links")
async def content_footnote_links(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        return ok(await service.content_footnote_links(auth.username, project_id))
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.get("/projects/{project_id}/scene-content-links")
async def scene_content_links(
    project_id: str,
    scene_id: str = "",
    content_id: str = "",
    q: str = "",
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    """双向检索场景与内容，支持从场景找内容、从内容回溯场景和关键词搜索。"""
    try:
        return ok(
            await asyncio.to_thread(
                service.find_scene_content_links,
                auth.username,
                project_id,
                scene_id=scene_id,
                content_id=content_id,
                query=q,
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc


@router.post("/projects/{project_id}/compliance/review")
async def run_compliance_review(
    project_id: str,
    payload: ComplianceReviewRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await _run_detached(
            service.run_compliance_review(
                username=auth.username,
                project_id=project_id,
                kb_ids=payload.kb_ids,
                kb_names=payload.kb_names,
                ai_search=payload.ai_search,
            )
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.get("/projects/{project_id}/compliance/review/progress")
async def compliance_review_progress(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    return ok(
        service.compliance_review_progress(
            username=auth.username, project_id=project_id
        )
    )


# 废弃接口：专家问询单创建入口已从界面移除，前端不再调用（answer 答复接口仍使用中）
@router.post("/projects/{project_id}/compliance/expert-tickets")
async def create_compliance_expert_ticket(
    project_id: str,
    payload: ComplianceTicketRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await service.create_compliance_expert_ticket(
            username=auth.username,
            project_id=project_id,
            question=payload.question,
            risk_ids=payload.risk_ids,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.post("/projects/{project_id}/compliance/expert-tickets/{ticket_id}/answer")
async def answer_compliance_expert_ticket(
    project_id: str,
    ticket_id: str,
    payload: ComplianceTicketAnswerRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await service.answer_compliance_expert_ticket(
            username=auth.username,
            project_id=project_id,
            ticket_id=ticket_id,
            answer=payload.answer,
            expert_name=payload.expert_name,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


# 废弃接口：合规 AI 问答入口已从界面移除，前端不再调用
@router.post("/projects/{project_id}/compliance/ai-ask")
async def ask_compliance_ai(
    project_id: str,
    payload: ComplianceAiAskRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await service.ask_compliance_ai(
            username=auth.username,
            project_id=project_id,
            question=payload.question,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.get("/projects/{project_id}/source")
async def get_source_file(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        path, filename = service.source_file(auth.username, project_id)
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return FileResponse(path, filename=filename)


@router.get("/projects/{project_id}/keywords.csv")
async def export_keywords(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        filename, content = await asyncio.to_thread(
            service.export_csv, auth.username, project_id
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"
        },
    )


@router.get("/projects/{project_id}/delivery.json")
async def export_delivery(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        filename, content = await asyncio.to_thread(
            service.export_delivery_json, auth.username, project_id
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return Response(
        content=content,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"
        },
    )


_XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_APPROVAL_EXPORTS = {
    "approval-report.md": (
        "export_approval_report_markdown",
        "text/markdown; charset=utf-8",
    ),
    "approval.xlsx": ("export_approval_excel", _XLSX_MEDIA),
    "feishu-bitable.xlsx": ("export_feishu_bitable", _XLSX_MEDIA),
    "full-report.json": ("export_full_report_json", "application/json; charset=utf-8"),
}


@router.get("/projects/{project_id}/exports/{kind}")
async def export_approval_file(
    project_id: str,
    kind: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    spec = _APPROVAL_EXPORTS.get(kind)
    if spec is None:
        raise ApiError("不支持的导出类型", status_code=404)
    try:
        filename, content = await asyncio.to_thread(
            getattr(service, spec[0]), auth.username, project_id
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return Response(
        content=content,
        media_type=spec[1],
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"
        },
    )


class PublishStatusRequest(BaseModel):
    updates: list[dict[str, Any]] = Field(min_length=1, max_length=100)
    comment: str = Field(default="", max_length=500)


class PerformanceRequest(BaseModel):
    platform: str = Field(min_length=1, max_length=20)
    records: list[dict[str, Any]] = Field(min_length=1, max_length=100)
    comment: str = Field(default="", max_length=500)


# 废弃接口：发布状态回写入口已从界面移除，前端不再调用
@router.post("/projects/{project_id}/contents/publish-status")
async def update_publish_status(
    project_id: str,
    body: PublishStatusRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await asyncio.to_thread(
            service.update_publish_status,
            username=auth.username,
            project_id=project_id,
            updates=body.updates,
            comment=body.comment,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


# 废弃接口：效果数据回传入口已从界面移除，前端不再调用
@router.post("/projects/{project_id}/performance")
async def record_performance(
    project_id: str,
    body: PerformanceRequest,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await asyncio.to_thread(
            service.record_performance,
            username=auth.username,
            project_id=project_id,
            platform=body.platform,
            records=body.records,
            comment=body.comment,
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


@router.get("/projects/{project_id}/sku-reuse")
async def sku_reuse_status(
    project_id: str,
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    try:
        result = await asyncio.to_thread(
            service.sku_reuse_status, auth.username, project_id
        )
    except PharmaTranslatorError as exc:
        raise _translate_error(exc) from exc
    return ok(result)


# 废弃接口：爆款内容库查询入口已从界面移除，前端不再调用
@router.get("/content-hits")
async def list_content_hits(
    auth: AuthContext = Depends(require_pharma_scope),
    service: PharmaTranslatorService = Depends(get_service),
):
    return ok(
        {"items": await asyncio.to_thread(service.list_content_hits, auth.username)}
    )
