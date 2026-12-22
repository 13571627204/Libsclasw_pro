import json
from copy import deepcopy

import pytest

from astrbot.dashboard.services.pharma_translator_service import PharmaTranslatorService


@pytest.mark.parametrize(
    ("step", "workflow_status", "step_status", "scene_status"),
    [
        *[(step, "active", "pending", "pending") for step in (1, 4, 5, 6, 9)],
        *[
            (5, status, "pending", "pending")
            for status in ("approved", "terminated", "completed")
        ],
        *[
            (5, "active", status, "pending")
            for status in ("passed", "completed", "approved", "confirmed")
        ],
        *[
            (5, "active", "pending", status)
            for status in ("confirmed", "approved", "rejected", "deleted")
        ],
    ],
)
@pytest.mark.parametrize("product_type", ["OTC", "RX"])
def test_project_reads_preserve_saved_scene_history(
    tmp_path,
    monkeypatch,
    step,
    workflow_status,
    step_status,
    scene_status,
    product_type,
):
    service = PharmaTranslatorService(tmp_path)
    scene = {
        "scene_id": "saved-history",
        "scene_no": "S01",
        "name": "历史生活情境",
        "generation_mode": "feedback",
        "generation_version": 1,
        "status": scene_status,
        "selected": True,
        "deleted": scene_status == "deleted",
        "note": "保留人工批注",
        "user_voices": [{"voice_id": "original", "text": "保留历史原话"}],
        "seed_content": "保留原有正文",
        "talk_track": "保留原有话术",
        "content_plan": {"version": 1, "allowed_claim_ids": ["E1"]},
    }
    project = {
        "product_type": product_type,
        "fields": [],
        "workflow": {
            "current_step": step,
            "status": workflow_status,
            "step_order": "competitor_first",
            "step_status": {"5": step_status},
        },
        "scenes": [scene],
        "legacy_scenes": [{**deepcopy(scene), "scene_id": "archived-history"}],
    }
    username = "history-test"
    project_id = "00000000-0000-0000-0000-000000000005"
    directory = service._project_dir(username, project_id)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "project.json"
    saved_bytes = json.dumps(project, ensure_ascii=False).encode("utf-8")
    path.write_bytes(saved_bytes)
    saved_mtime = path.stat().st_mtime_ns

    def fail_generation(*args, **kwargs):
        pytest.fail("Reading saved history must not invoke scene generation")

    monkeypatch.setattr(service, "_generate_scenes", fail_generation, raising=False)
    _, internal_view = service._read_owned_project_with_dir(username, project_id)
    public_view = service.get_project(username, project_id)

    for view in (internal_view, public_view):
        assert view["scenes"] == project["scenes"]
        assert view["legacy_scenes"] == project["legacy_scenes"]
    assert path.read_bytes() == saved_bytes
    assert path.stat().st_mtime_ns == saved_mtime


@pytest.mark.asyncio
@pytest.mark.parametrize("product_type", ["OTC", "RX"])
async def test_history_endorsement_words_survive_reads_and_authorized_writes(
    tmp_path, product_type
):
    from tests.test_pharma_workflow import _new_project

    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)
    project["product_type"] = product_type
    project["workflow"].update(
        current_step=4,
        status="active",
        step_order="competitor_first",
        step_status={"4": "pending", "5": "skipped"},
    )
    scene = {
        "scene_id": "saved-history",
        "name": "保留医师背书原文的历史记录",
        "quote": "原评论询问信任背书是否可靠",
        "note": "审核批注保留形象背书和疗效背书原词",
        "seed_content": "保存当时关于背书卖点的完整正文",
        "talk_track": "保存签字背书的原始话术",
        "user_voices": [{"voice_id": "original", "text": "原话包含医师背书和信任背书"}],
        "content_plan": {"note": "保留批注中的背书可用表述"},
    }
    project["scenes"] = [deepcopy(scene)]
    project["legacy_scenes"] = [{**deepcopy(scene), "scene_id": "older-history"}]
    expected = {key: deepcopy(project[key]) for key in ("scenes", "legacy_scenes")}
    directory = service._project_dir("workflow-user", project["project_id"])
    service._write_project(directory, project)
    before = (directory / "project.json").read_bytes()

    viewed = service.get_project("workflow-user", project["project_id"])
    assert {key: viewed[key] for key in expected} == expected
    assert (directory / "project.json").read_bytes() == before

    imported = service.add_user_voices(
        username="workflow-user",
        project_id=project["project_id"],
        voices=[{"text": "新导入的正常产品问题", "source": "已授权评论采样"}],
    )
    assert {key: imported[key] for key in expected} == expected
    removed = service.remove_user_voice(
        username="workflow-user",
        project_id=project["project_id"],
        voice_id=imported["user_voices_pool"][-1]["voice_id"],
    )
    assert {key: removed[key] for key in expected} == expected
    saved = json.loads((directory / "project.json").read_text())
    assert {key: saved[key] for key in expected} == expected
