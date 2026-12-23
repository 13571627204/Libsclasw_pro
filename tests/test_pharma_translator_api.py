from __future__ import annotations

import io
from types import SimpleNamespace

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from PIL import Image

from astrbot.dashboard.api.auth import AuthContext
from astrbot.dashboard.api.pharma_translator import (
    require_pharma_scope,
)
from astrbot.dashboard.api.pharma_translator import (
    router as pharma_router,
)
from astrbot.dashboard.responses import ApiError
from astrbot.dashboard.services.pharma_translator_service import (
    PharmaTranslatorService,
)

LEAFLET_TEXT = """
OTC
【药品名称】通用名称：安神补脑液
【功能主治】生精补髓，益气养血，强脑安神。
【规格】每支装10毫升
【用法用量】口服。一次10毫升，一日2次。
【不良反应】尚不明确。
【批准文号】国药准字Z22000001
"""


def _png_bytes() -> bytes:
    image = Image.new("RGB", (1400, 1800), "white")
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


@pytest_asyncio.fixture
async def pharma_client(tmp_path):
    app = FastAPI()
    app.state.services = SimpleNamespace(
        pharma_translator=PharmaTranslatorService(tmp_path)
    )
    app.include_router(pharma_router, prefix="/api/v1")
    app.dependency_overrides[require_pharma_scope] = lambda: AuthContext(
        username="api-reviewer", scopes=["data"], via="test"
    )

    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"status": "error", "message": exc.message, "data": exc.data},
        )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as client:
        yield client, app


@pytest.mark.asyncio
async def test_footnote_links_read_only_the_current_owners_project(pharma_client, monkeypatch):
    client, app = pharma_client
    service = app.state.services.pharma_translator
    project_id = "00000000-0000-0000-0000-000000000001"
    uri = f"/api/v1/pharma-translator/projects/{project_id}/content-footnote-links"
    missing = await client.get(uri)
    assert missing.status_code == 422
    assert "项目不存在或无权访问" in missing.json()["message"]
    reads = []

    def read(username, project_id):
        reads.append((username, project_id))
        return {"contents": [{"footnotes": [{"text": "说明书，第1页"}]}]}

    monkeypatch.setattr(service, "_read_owned_project", read)
    response = await client.get(uri)
    assert response.status_code == 200
    assert response.json()["data"] == []
    assert reads == [("api-reviewer", project_id)]


@pytest.mark.asyncio
async def test_analyze_multipart_contract_does_not_return_framework_422(
    pharma_client,
):
    client, _app = pharma_client
    response = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={
            "product_name": "",
            "product_type": "自动识别",
            "manual_text": LEAFLET_TEXT,
        },
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )

    assert response.status_code == 200, response.text
    project = response.json()["data"]
    assert len(project["fields"]) == 12
    assert sum(field["critical"] for field in project["fields"]) == 8
    assert project["workflow"]["current_step"] == 1
    assert project["ocr_provider"] == "manual_review_text"
    assert all(
        field["source_type"] == "manual_review"
        for field in project["fields"]
        if field["source_text"]
    )


@pytest.mark.asyncio
async def test_image_upload_without_manual_text_uses_ocr_result(
    pharma_client, monkeypatch
):
    client, app = pharma_client
    service = app.state.services.pharma_translator
    polygon = [[10, 20], [900, 20], [900, 100], [10, 100]]
    monkeypatch.setattr(
        service,
        "_rapidocr_ocr",
        lambda _content: [
            {
                "page_no": 1,
                "text": LEAFLET_TEXT,
                "confidence": 0.97,
                "start_offset": 0,
                "end_offset": len(LEAFLET_TEXT),
                "blocks": [
                    {
                        "text": line,
                        "confidence": 0.98,
                        "polygon": polygon,
                    }
                    for line in LEAFLET_TEXT.splitlines()
                    if line.strip()
                ],
            }
        ],
    )

    response = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"product_type": "自动识别"},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )

    assert response.status_code == 200, response.text
    project = response.json()["data"]
    assert project["ocr_provider"] == "rapidocr_local"
    values = {field["field_code"]: field["value"] for field in project["fields"]}
    assert values["drug_name"] == "安神补脑液"
    assert values["dosage"] == "口服。一次10毫升，一日2次。"
    assert values["adverse_reactions"] == "尚不明确。"
    assert all(
        field["source_type"] == "document_extracted"
        for field in project["fields"]
        if field["value"]
    )


@pytest.mark.asyncio
async def test_workflow_action_accepts_data_and_advances_profile(pharma_client):
    client, _app = pharma_client
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"product_type": "自动识别", "manual_text": LEAFLET_TEXT},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project = created.json()["data"]
    for field in project["fields"]:
        field["confirmed"] = True

    response = await client.post(
        f"/api/v1/pharma-translator/projects/{project['project_id']}/workflow/actions",
        json={
            "action": "confirm_profile",
            "data": {"fields": project["fields"]},
            "comment": "逐项对照原文",
        },
    )

    assert response.status_code == 200, response.text
    advanced = response.json()["data"]
    assert advanced["workflow"]["current_step"] == 3
    assert advanced["workflow"]["step_status"]["1"] == "passed"
    assert advanced["workflow"]["step_status"]["2"] == "passed"
    assert advanced["dimensions"]
    assert advanced["safety_constraints"]
    assert advanced["claims"]


@pytest.mark.asyncio
async def test_delete_project_removes_owned_files_and_history(pharma_client):
    client, app = pharma_client
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"manual_text": LEAFLET_TEXT},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project_id = created.json()["data"]["project_id"]
    service = app.state.services.pharma_translator
    project_dir = service._project_dir("api-reviewer", project_id)
    assert project_dir.exists()

    deleted = await client.delete(f"/api/v1/pharma-translator/projects/{project_id}")
    assert deleted.status_code == 200
    assert not project_dir.exists()
    assert all(
        item["project_id"] != project_id
        for item in (await client.get("/api/v1/pharma-translator/projects")).json()[
            "data"
        ]
    )
    assert (
        await client.get(f"/api/v1/pharma-translator/projects/{project_id}")
    ).status_code == 422
    assert (
        await client.delete(f"/api/v1/pharma-translator/projects/{project_id}")
    ).status_code == 422


@pytest.mark.asyncio
async def test_delete_project_cannot_remove_another_users_project(pharma_client):
    client, app = pharma_client
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"manual_text": LEAFLET_TEXT},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project_id = created.json()["data"]["project_id"]
    service = app.state.services.pharma_translator
    with pytest.raises(Exception, match="项目不存在或无权访问"):
        service.delete_project("another-user", project_id)
    assert service._project_dir("api-reviewer", project_id).exists()


@pytest.mark.asyncio
async def test_missing_file_is_the_only_framework_validation_error(pharma_client):
    client, _app = pharma_client
    response = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"manual_text": LEAFLET_TEXT},
    )
    assert response.status_code == 422
    assert response.json()["detail"]


@pytest.mark.asyncio
async def test_delivery_export_is_blocked_before_final_approval(pharma_client):
    client, _app = pharma_client
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"manual_text": LEAFLET_TEXT},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project_id = created.json()["data"]["project_id"]
    response = await client.get(
        f"/api/v1/pharma-translator/projects/{project_id}/delivery.json"
    )
    assert response.status_code == 422
    assert "终审" in response.json()["message"]


@pytest.mark.asyncio
async def test_invalid_rework_target_returns_readable_422(pharma_client):
    client, _app = pharma_client
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"manual_text": LEAFLET_TEXT},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project_id = created.json()["data"]["project_id"]

    response = await client.post(
        f"/api/v1/pharma-translator/projects/{project_id}/workflow/actions",
        json={
            "action": "rework",
            "data": {"target_step": "not-a-number"},
            "comment": "退回重新核对",
        },
    )

    assert response.status_code == 422
    assert response.json()["message"] == "返工目标步骤必须为整数"


@pytest.mark.asyncio
async def test_dimension_generation_route_is_retired_and_returns_visible_error(
    pharma_client,
):
    """多维拆解步骤已从流程移除：路由保留但只返回可读的移除提示。"""
    client, _app = pharma_client
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={
            "manual_text": LEAFLET_TEXT + "\n【成分】鹿茸、干姜。\n【适用人群】成年人。"
        },
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project = created.json()["data"]
    url = f"/api/v1/pharma-translator/projects/{project['project_id']}/dimensions/generate"
    blocked = await client.post(url)
    assert blocked.status_code == 422
    assert "多维拆解步骤已从流程移除" in blocked.json()["message"]
    service = _app.state.services.pharma_translator
    for field in project["fields"]:
        field["confirmed"] = True
    advanced = service.workflow_action(
        username="api-reviewer",
        project_id=project["project_id"],
        action="confirm_profile",
        payload={"fields": project["fields"]},
    )
    assert advanced["workflow"]["current_step"] == 3
    retired = await client.post(url)
    assert retired.status_code == 422
    assert "多维拆解步骤已从流程移除" in retired.json()["message"]


def test_openapi_contains_workflow_and_delivery_routes(pharma_client):
    _client, app = pharma_client
    paths = app.openapi()["paths"]
    assert "/api/v1/pharma-translator/analyze" in paths
    assert "/api/v1/pharma-translator/projects/{project_id}/workflow/actions" in paths
    assert (
        "/api/v1/pharma-translator/projects/{project_id}/dimensions/generate" in paths
    )
    assert "/api/v1/pharma-translator/projects/{project_id}/literature" in paths
    assert (
        "/api/v1/pharma-translator/projects/{project_id}/literature/{doc_id}" in paths
    )
    assert "/api/v1/pharma-translator/projects/{project_id}/literature/match" in paths
    assert "/api/v1/pharma-translator/projects/{project_id}/user-voices" in paths
    assert (
        "/api/v1/pharma-translator/projects/{project_id}/user-voices/{voice_id}"
        in paths
    )
    assert "/api/v1/pharma-translator/projects/{project_id}/delivery.json" in paths
    prefix = "/api/v1/pharma-translator"
    assert f"{prefix}/compliance/knowledge-base" in paths
    assert f"{prefix}/projects/{{project_id}}/compliance/review" in paths
    assert f"{prefix}/projects/{{project_id}}/compliance/expert-tickets" in paths
    assert (
        f"{prefix}/projects/{{project_id}}/compliance/expert-tickets/{{ticket_id}}/answer"
        in paths
    )


@pytest.mark.asyncio
async def test_compliance_knowledge_base_route(pharma_client):
    client, _app = pharma_client
    response = await client.get("/api/v1/pharma-translator/compliance/knowledge-base")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["builder"].startswith("中睿医药商学院")
    assert data["expert_sla_hours"] == 24
    assert len(data["replacements"]) == 7


@pytest.mark.asyncio
async def test_literature_operation_routes_only_report_current_project(pharma_client):
    client, app = pharma_client
    service = app.state.services.pharma_translator
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"manual_text": LEAFLET_TEXT},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project_id = created.json()["data"]["project_id"]
    path = f"/api/v1/pharma-translator/projects/{project_id}"
    status = path + "/literature/status"
    with service._literature_operation("api-reviewer", project_id, "upload"):
        expected = (await client.get(path)).json()["data"]["literature_operation"]
        assert expected["kind"] == "upload"
        assert (await client.get(status)).json()["data"] == {"operation": expected}
        busy = await client.post(path + "/literature/match", json={})
        assert busy.status_code == 409
        assert busy.json()["data"]["literature_operation"] == expected
    with service._literature_operation("another-user", project_id):
        assert (await client.get(status)).json()["data"] == {"operation": None}
        assert "literature_operation" not in (await client.get(path)).json()["data"]
    assert (await client.get(status.replace(project_id, "0" * 36))).status_code == 422


@pytest.mark.asyncio
async def test_literature_routes_upload_match_and_delete(pharma_client):
    """文献验证 API：上传 → 匹配 → 确认 → 删除的全链路契约。"""
    client, _app = pharma_client
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"manual_text": LEAFLET_TEXT},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project = created.json()["data"]
    project_id = project["project_id"]
    for field in project["fields"]:
        field["confirmed"] = True

    # 第 1 步就上传文献 → 422
    premature = await client.post(
        f"/api/v1/pharma-translator/projects/{project_id}/literature",
        data={"doc_kind": "clinical"},
        files={"files": ("研究.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert premature.status_code == 422

    accepted = await client.post(
        f"/api/v1/pharma-translator/projects/{project_id}/workflow/actions",
        json={"action": "confirm_profile", "data": {"fields": project["fields"]}},
    )
    # 通过产品档案即自动进入第 3 步（多维拆解步骤已移除）
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["data"]["workflow"]["current_step"] == 3

    matched = await client.post(
        f"/api/v1/pharma-translator/projects/{project_id}/literature/match",
        json={"kb_ids": [], "kb_names": []},
    )
    assert matched.status_code == 200, matched.text
    result = matched.json()["data"]
    assert result["literature"]["matched_at"]
    assert result["literature_claims"]

    claims = [
        {
            "claim_id": claim["claim_id"],
            "accepted": claim["evidence_level"] in {"strong", "weak"}
            and bool(claim["citations"]),
        }
        for claim in result["literature_claims"]
    ]
    confirmed = await client.post(
        f"/api/v1/pharma-translator/projects/{project_id}/workflow/actions",
        json={"action": "confirm_literature", "data": {"claims": claims}},
    )
    assert confirmed.status_code == 422
    assert "签字" in confirmed.text

    confirmed = await client.post(
        f"/api/v1/pharma-translator/projects/{project_id}/workflow/actions",
        json={
            "action": "confirm_literature",
            "data": {
                "claims": claims,
                "signoff": {
                    "signer_name": "李医学",
                    "signer_title": "医学部经理",
                    "checklist": {
                        "claims_complete": True,
                        "matches_valid": True,
                        "levels_accurate": True,
                        "redlines_complete": True,
                    },
                },
            },
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    advanced = confirmed.json()["data"]
    assert advanced["workflow"]["current_step"] == 4
    assert advanced["workflow"]["state"] == "COMPETITOR_SCAN"
    assert advanced["scenes"] == []
    assert advanced["unusable_claims"]
    assert advanced["literature_signoff"]["signer_name"] == "李医学"

    csv_resp = await client.get(
        f"/api/v1/pharma-translator/projects/{project_id}/literature/triple-table.csv"
    )
    assert csv_resp.status_code == 200, csv_resp.text
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "证据等级" in csv_resp.content.decode("utf-8-sig")

    redlines = await client.get(
        "/api/v1/pharma-translator/literature/redlines",
        params={"project_id": project_id},
    )
    assert redlines.status_code == 200, redlines.text
    assert redlines.json()["data"]["items"]

    archive = await client.get(
        f"/api/v1/pharma-translator/projects/{project_id}/literature/archive"
    )
    assert archive.status_code == 200, archive.text
    record = archive.json()["data"]
    assert record["signoff"]["signer_name"] == "李医学"
    assert record["triple_table"]


@pytest.mark.asyncio
async def test_user_voice_routes_import_and_delete(pharma_client):
    """用户原话 API：步骤门禁、来源声明校验、导入/删除契约。"""
    client, _app = pharma_client
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"manual_text": LEAFLET_TEXT},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project = created.json()["data"]
    project_id = project["project_id"]
    voices_url = f"/api/v1/pharma-translator/projects/{project_id}/user-voices"

    # 第 1 步导入 → 422
    premature = await client.post(
        voices_url,
        json={
            "voices": [
                {"text": "又到3点了还睡不着", "source": "小红书评论抽样（已获授权）"}
            ]
        },
    )
    assert premature.status_code == 422

    for field in project["fields"]:
        field["confirmed"] = True
    accepted = await client.post(
        f"/api/v1/pharma-translator/projects/{project_id}/workflow/actions",
        json={"action": "confirm_profile", "data": {"fields": project["fields"]}},
    )
    # 产品档案确认后自动进入第 3 步（文献验证），用户原话才可导入
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["data"]["workflow"]["current_step"] == 3

    # 缺少来源声明 → 422
    missing_source = await client.post(
        voices_url, json={"voices": [{"text": "又到3点了还睡不着", "source": ""}]}
    )
    assert missing_source.status_code == 422
    assert "来源声明" in missing_source.json()["message"]

    imported = await client.post(
        voices_url,
        json={
            "voices": [
                {
                    "text": "又到3点了还睡不着，脑子停不下来",
                    "source": "小红书评论抽样（已获授权）",
                },
                {"text": "一到下午就没精神", "source": "电商评论导出（已授权）"},
            ]
        },
    )
    assert imported.status_code == 200, imported.text
    pool = imported.json()["data"]["user_voices_pool"]
    assert len(pool) == 2
    assert all(voice["source"] and voice["voice_id"] for voice in pool)

    removed = await client.delete(f"{voices_url}/{pool[0]['voice_id']}")
    assert removed.status_code == 200, removed.text
    remaining = removed.json()["data"]["user_voices_pool"]
    assert [voice["voice_id"] for voice in remaining] == [pool[1]["voice_id"]]

    missing = await client.delete(f"{voices_url}/not-exists")
    assert missing.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("tier", ["light", "standard", "deep"])
async def test_literature_tiers_preserve_pubmed_without_graph(
    pharma_client, monkeypatch, tier
):
    client, app = pharma_client
    svc = app.state.services.pharma_translator
    created = await client.post(
        "/api/v1/pharma-translator/analyze",
        data={"manual_text": LEAFLET_TEXT},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    project = created.json()["data"]
    path = "/api/v1/pharma-translator/projects/" + project["project_id"]
    for field in project["fields"]:
        field["confirmed"] = True
    approved = await client.post(
        path + "/workflow/actions",
        json={"action": "confirm_profile", "data": {"fields": project["fields"]}},
    )
    assert approved.status_code == 200
    calls = []
    stats = "PubMed 补证检索 8 条卖点，获得 14 篇摘要"

    async def pubmed(data, claims, provider):
        calls.append(data["project_id"])
        return [], stats

    monkeypatch.setattr(svc, "_pubmed_corpus", pubmed)
    match = await client.post(path + "/literature/match", json={"tier": tier})
    assert match.status_code == 200, match.text
    initial = match.json()["data"]
    state = initial["literature"]
    assert initial["workflow"]["current_step"] == 3
    assert initial["literature_claims"] and state["matched_at"]
    assert state["tier"] == ("light" if tier == "light" else "standard")
    assert calls == ([] if tier == "light" else [project["project_id"]])
    assert state["tier_notice"] == ("" if tier == "light" else stats)
    assert {"knowledge_graph", "triple_progress", "can_retry_triples"}.isdisjoint(state)
    assert not hasattr(svc, "_infer_knowledge_triples")
    response = await client.post(
        path + "/literature/retry-triples", json={"matched_at": state["matched_at"]}
    )
    assert response.status_code in {404, 405}
    assert not any(url.endswith("/retry-triples") for url in app.openapi()["paths"])
