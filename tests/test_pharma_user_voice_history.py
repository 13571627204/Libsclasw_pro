from copy import deepcopy

import pytest

from astrbot.dashboard.services.pharma_translator_service import PharmaTranslatorService
from tests.test_pharma_workflow import _new_project


@pytest.mark.asyncio
@pytest.mark.parametrize("product_type", ["OTC", "RX"])
@pytest.mark.parametrize(
    ("mode", "version"),
    [
        ("feedback", 4),
        ("feedback", 1),
        ("deterministic_rules", 1),
        (None, None),
    ],
)
async def test_pool_import_and_removal_preserve_all_historical_scene_modes(
    tmp_path, product_type, mode, version
):
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)
    project["product_type"] = product_type
    project["workflow"].update(
        current_step=5,
        status="active",
        step_order="competitor_first",
        step_status={"5": "pending"},
    )
    historical = {
        "scene_id": "saved-history",
        "name": "已核验历史情境",
        "generation_mode": mode,
        "generation_version": version,
        "status": "confirmed",
        "selected": True,
        "note": "保留当时审核批注",
        "user_voices": [
            {"voice_id": "original", "text": "原始评论不能替换", "source": "原采集记录"}
        ],
        "user_voices_notice": "当时的原话说明",
    }
    project["scenes"] = [deepcopy(historical)]
    project["legacy_scenes"] = [{**deepcopy(historical), "scene_id": "older-history"}]
    project["user_voices_pool"] = [
        {
            "voice_id": "original",
            "text": "原始评论不能替换",
            "source": "原采集记录",
        }
    ]
    directory = service._project_dir("workflow-user", project["project_id"])
    service._write_project(directory, project)
    original_scenes = deepcopy(project["scenes"])
    original_archive = deepcopy(project["legacy_scenes"])

    imported = service.add_user_voices(
        username="workflow-user",
        project_id=project["project_id"],
        voices=[{"text": "后续导入的无关评论", "source": "后续采集来源"}],
    )
    assert len(imported["user_voices_pool"]) == 2
    assert imported["scenes"] == original_scenes
    assert imported["legacy_scenes"] == original_archive

    removed = service.remove_user_voice(
        username="workflow-user",
        project_id=project["project_id"],
        voice_id="original",
    )
    assert [voice["text"] for voice in removed["user_voices_pool"]] == [
        "后续导入的无关评论"
    ]
    assert removed["scenes"] == original_scenes
    assert removed["legacy_scenes"] == original_archive
    saved = service.get_project("workflow-user", project["project_id"])
    assert saved["scenes"] == original_scenes
    assert saved["legacy_scenes"] == original_archive
