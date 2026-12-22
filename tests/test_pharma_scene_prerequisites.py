"""Every generation entry requires product/leaflet and competitor analysis."""

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from astrbot.dashboard.services.pharma_translator_service import (
    PharmaTranslatorError,
    PharmaTranslatorService,
)
from tests.pharma_fixtures import _feedback_project
from tests.test_pharma_scene_removal_api import (
    PREFIX,
    _create_project,
    _seed_competitor,
)
from tests.test_pharma_scene_removal_api import pharma_client as _pharma_client
from tests.test_pharma_workflow import (
    _attach_models,
    _competitor_analysis_output,
    _competitor_project,
    _ConcurrentCompetitorProvider,
)

pharma_client = _pharma_client


@pytest.mark.parametrize(
    "missing", ["receipt", "leaflet", "name", "indications", "channels_only"]
)
def test_product_analysis_is_required_even_with_claims_and_feedback(tmp_path, missing):
    data = _feedback_project()
    if missing in {"receipt", "channels_only"}:
        data.pop("profile_analysis")
    elif missing == "leaflet":
        data["pages"] = [{"text": "  "}]
    else:
        code = "drug_name" if missing == "name" else "indications"
        next(row for row in data["fields"] if row["field_code"] == code)["value"] = ""
    if missing == "channels_only":
        data["audit_events"] = [{"action": "analyze_channels", "time": "2026-12-22"}]
        data["channel_analysis"] = {"status": "completed"}
    before = deepcopy(data)
    service = PharmaTranslatorService(tmp_path)
    assert not service._scene_prerequisites(data)["profile_ready"]
    with pytest.raises(PharmaTranslatorError, match="品名与说明书分析"):
        service._build_scene_candidates(data)
    assert data == before


def test_historical_product_analysis_audit_remains_usable(tmp_path):
    data = _feedback_project()
    data.pop("profile_analysis")
    data["audit_events"] = [{"action": "analyze", "time": "2026-12-20T00:00:00Z"}]
    service = PharmaTranslatorService(tmp_path)
    assert service._scene_prerequisites(data)["ready"]
    assert service._build_scene_candidates(data)


@pytest.mark.parametrize("state", ["collected_only", "empty", "stale"])
def test_feedback_collection_cannot_replace_current_competitor_analysis(
    tmp_path, state
):
    data = _feedback_project()
    if state == "stale":
        data["competitor"]["analysis_stale"] = True
    else:
        data["competitor"]["analysis"] = (
            {} if state == "collected_only" else {"gap_map": [{}]}
        )
    service = PharmaTranslatorService(tmp_path)
    assert not service._scene_prerequisites(data)["competitor_ready"]
    with pytest.raises(PharmaTranslatorError, match="竞品扫描和分析"):
        service._build_scene_candidates(data)


def test_generation_refreshes_channels_from_product_evidence(tmp_path):
    data = _feedback_project()
    data["dimensions"][0]["items"] = [{"text": "京东", "confirmed": True}]
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    assert scenes and all(scene["existing_channels"] == ["药店"] for scene in scenes)
    assert all("jd" in scene["recommended_platforms"] for scene in scenes)


def test_observed_consequence_and_competitor_gap_enter_scene_and_copy(tmp_path):
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(
        _feedback_project()
    )
    office = next(scene for scene in scenes if "办公室" in scene["title"])
    assert "工作无法专注" in office["title"]
    assert "工作无法专注" in office["core_pain"]
    assert "工作与夜间照护怎么安排" in office["seeding_content"]["body"]
    assert "生活影响" in office["talk_tracks"][2]["text"]
    assert "办公室皮炎发痒" in office["talk_tracks"][1]["text"]
    assert all("我想先把" not in scene["inner_monologue"] for scene in scenes)


def test_scene_copy_handles_original_question_punctuation(tmp_path):
    data = _feedback_project()
    data["competitor"]["items"][2]["text"] = "在办公室皮炎发痒，工作无法专注？"
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    office = next(scene for scene in scenes if "办公室" in scene["title"])
    assert office["inner_monologue"].endswith("专注？")
    assert "？？" not in office["inner_monologue"]


def test_regeneration_retains_decisions_when_observed_title_changes(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    data["scenes"] = service._build_scene_candidates(data)
    previous = data["scenes"][0]
    previous.update(title="上轮旧标题", selected=False, priority="P2", note="保留选择和批注")
    rebuilt = service._replace_scene_candidates(data)
    current = next(scene for scene in rebuilt if scene["scene_id"] == previous["scene_id"])
    assert current["title"] != "上轮旧标题"
    assert not current["selected"] and current["priority"] == "P2"
    assert current["note"] == "保留选择和批注"


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["route", "generate_scenes", "rebuild_scenes"])
async def test_all_manual_entries_reject_missing_product_analysis_without_writes(
    pharma_client, entry
):
    client, app = pharma_client
    created = await _create_project(client)
    assert created["profile_analysis"]["status"] == "completed"
    service = app.state.services.pharma_translator
    _seed_competitor(service, created)
    directory, stored = service._read_owned_project_with_dir(
        "api-reviewer", created["project_id"]
    )
    stored.pop("profile_analysis")
    stored["audit_events"] = [
        event for event in stored["audit_events"] if event["action"] != "analyze"
    ]
    stored["scenes"] = [
        {"scene_id": "history", "title": "保留历史", "note": "人工批注"}
    ]
    stored["scene_generation"] = {"generated_at": "历史凭证"}
    service._write_project(directory, stored)
    before = service._read_owned_project("api-reviewer", created["project_id"])
    suffix = "scenes/generate" if entry == "route" else "workflow/actions"
    response = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/{suffix}",
        **({} if entry == "route" else {"json": {"action": entry}}),
    )
    assert response.status_code == 422, response.text
    assert "品名与说明书分析" in response.text
    assert service._read_owned_project("api-reviewer", created["project_id"]) == before
    view = await client.get(f"{PREFIX}/projects/{created['project_id']}")
    assert not view.json()["data"]["scene_prerequisites"]["ready"]
    assert view.json()["data"]["scenes"] == stored["scenes"]


@pytest.mark.asyncio
async def test_competitor_confirmation_cannot_auto_generate_without_profile(
    pharma_client, monkeypatch
):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    _seed_competitor(service, created)
    directory, stored = service._read_owned_project_with_dir(
        "api-reviewer", created["project_id"]
    )
    stored.pop("profile_analysis")
    stored["audit_events"] = []
    stored["scene_generation"] = {"generated_at": "过期凭证"}
    service._write_project(directory, stored)

    def unexpected_generate(*args):
        pytest.fail("translation must not run without profile analysis")

    monkeypatch.setattr(
        "astrbot.dashboard.services.pharma_scenes.generate", unexpected_generate
    )
    response = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/workflow/actions",
        json={
            "action": "confirm_competitor",
            "payload": {"gaps": [{"gap_id": "G1", "selected": True, "priority": "P0"}]},
        },
    )
    assert response.status_code == 200, response.text
    project = response.json()["data"]
    assert project["workflow"]["current_step"] == 5
    assert not project["scene_prerequisites"]["ready"]
    assert not project["scenes"] and project["scene_generation"] is None


@pytest.mark.asyncio
async def test_competitor_analysis_preserves_scenes_when_profile_is_missing(
    tmp_path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    directory, data = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    data.pop("profile_analysis", None)
    data["audit_events"] = []
    historical = [
        {
            "scene_id": "history",
            "title": "保留历史候选",
            "note": "人工批注",
            "status": "pending_confirmation",
        }
    ]
    data["scenes"] = historical
    service._write_project(directory, data)
    provider = _ConcurrentCompetitorProvider({})
    _attach_models(service, [provider], current=provider)
    output = _competitor_analysis_output()
    output["gap_map"] = [
        {
            "scene": "夜间生活困扰",
            "evidence": "半夜醒来",
            "opportunity": "补充夜间困扰说明",
            "item_ids": ["c003", "c001"],
        }
    ]

    async def response(*args, **kwargs):
        return SimpleNamespace(completion_text=json.dumps(output, ensure_ascii=False))

    def unexpected_generate(*args):
        pytest.fail("translation must not run without profile analysis")

    monkeypatch.setattr(service, "_stream_text_chat", response)
    monkeypatch.setattr(
        "astrbot.dashboard.services.pharma_scenes.generate", unexpected_generate
    )
    result = await service.analyze_competitors("workflow-user", project["project_id"])
    assert result["competitor"]["analysis"]["gap_map"]
    assert not result["scene_prerequisites"]["profile_ready"]
    assert result["scenes"] == historical
