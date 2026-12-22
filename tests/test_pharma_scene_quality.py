"""Regressions for original quotes, distinct situations and usable content."""

from copy import deepcopy

import pytest

from astrbot.dashboard.services import pharma_content_support as support
from astrbot.dashboard.services.pharma_translator_service import (
    PharmaTranslatorError,
    PharmaTranslatorService,
)
from tests.pharma_fixtures import _feedback_project


def test_six_unique_original_anchors_and_distinct_content(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    scenes = service._build_scene_candidates(data)
    originals = {row["item_id"]: row.get("text") for row in data["competitor"]["items"]}
    assert 8 <= len(scenes) <= 12
    assert sum(scene["selected"] for scene in scenes) == 3
    for scene in scenes:
        assert len(scene["user_voices"]) == 6
        assert len({voice["item_id"] for voice in scene["user_voices"]}) == 6
        assert len({support.key(voice["quote"]) for voice in scene["user_voices"]}) == 6
        assert all(
            voice["quote"] == originals[voice["item_id"]]
            for voice in scene["user_voices"]
        )
        assert scene["direct_voice_count"] >= 1
        assert all(
            voice["relation"] in {"direct", "background"}
            for voice in scene["user_voices"]
        )
        assert scene["seeding_content"]["claim_ids"] == scene["translation_source"]
        assert scene["existing_channels"] == ["药店"]
        assert scene["priority_metrics"]["basis"].endswith("不代表市场规模")
    for field in (
        "title",
        "life_context",
        "core_pain",
        "inner_monologue",
        "content_hook",
    ):
        assert len({support.key(scene[field]) for scene in scenes}) == len(scenes), (
            field
        )
    assert len(
        {support.key(scene["seeding_content"]["body"]) for scene in scenes}
    ) == len(scenes)
    assert len({support.key(str(scene["talk_tracks"])) for scene in scenes}) == len(
        scenes
    )
    assert [scene["scene_id"] for scene in scenes] == [
        scene["scene_id"] for scene in service._build_scene_candidates(data)
    ]


def test_single_quote_cannot_be_repackaged_or_repeated_to_fill_count(tmp_path):
    data = _feedback_project()
    data["competitor"]["items"] = [
        {
            "item_id": "one",
            "kind": "review",
            "platform": "jd",
            "text": "夜里孩子湿疹痒醒，做父母的很焦虑",
        }
    ]
    data["user_voices_pool"] = [
        {
            "voice_id": "copy",
            "platform": "taobao",
            "text": "夜里孩子湿疹痒醒，做父母的很焦虑！",
            "source": "手工导入",
        }
    ]
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    assert len(scenes) == 1
    assert scenes[0]["voice_anchor_status"] == "insufficient_sample"
    assert len(scenes[0]["user_voices"]) == 1
    assert not scenes[0]["selected"]


def test_unverified_analysis_only_quote_cannot_claim_authenticity(tmp_path):
    data = _feedback_project()
    data["competitor"]["items"] = []
    data["competitor"]["analysis"]["user_voices"] = [
        {"item_id": "invented", "quote": "办公室湿疹困扰"}
    ]
    with pytest.raises(PharmaTranslatorError, match="真实用户评论"):
        PharmaTranslatorService(tmp_path)._build_scene_candidates(data)


def test_sleep_product_never_uses_skin_conditions_or_child_feedback(tmp_path):
    data = _feedback_project()
    data["claims"] = [
        {
            "claim_id": "sleep",
            "claim_type": "efficacy",
            "text": "虚烦不眠",
            "evidence_level": "strong",
            "accepted": True,
        },
        {
            "claim_id": "adult",
            "claim_type": "audience",
            "text": "成人",
            "evidence_level": "strong",
            "accepted": True,
        },
        {
            "claim_id": "bad",
            "claim_type": "efficacy",
            "text": "皮炎",
            "evidence_level": "none",
            "accepted": True,
        },
    ]
    data["competitor"]["items"].append(
        {
            "item_id": "adult-sleep",
            "kind": "review",
            "platform": "jd",
            "text": "半夜在床上睡不着，明天还要开会",
        }
    )
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    assert scenes
    assert all(scene["translation_source"] == ["sleep"] for scene in scenes)
    assert all(scene["target_audience"] == "成人" for scene in scenes)
    assert all(
        voice["item_id"] == "adult-sleep"
        for scene in scenes
        for voice in scene["user_voices"]
    )


def test_confirmation_verifies_current_source_text_and_claims(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    data["scenes"] = service._build_scene_candidates(data)
    selected = [scene for scene in data["scenes"] if scene["selected"]]
    selected[0]["user_voices"][0]["quote"] = "编写出来的用户原话"
    with pytest.raises(PharmaTranslatorError, match="6 条不同且可追溯"):
        service._confirm_scenes(deepcopy(data), {}, "reviewer")
    data["claims"][0]["status"] = "blocked"
    with pytest.raises(PharmaTranslatorError, match="已验证"):
        service._confirm_scenes(data, {}, "reviewer")


def test_unselected_incomplete_candidate_does_not_block_confirmation(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    data["scenes"] = service._build_scene_candidates(data)
    unselected = next(scene for scene in data["scenes"] if not scene["selected"])
    unselected["user_voices"] = []
    unselected["linked_claims"] = []
    service._confirm_scenes(data, {}, "reviewer")
    assert data["scene_confirmation"]["selected_scene_ids"]


@pytest.mark.parametrize("alteration", ["duplicate", "excerpt"])
def test_confirmation_rejects_repeated_or_edited_originals(tmp_path, alteration):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    data["scenes"] = service._build_scene_candidates(data)
    selected = next(scene for scene in data["scenes"] if scene["selected"])
    voices = selected["user_voices"]
    if alteration == "duplicate":
        voices[-1] = deepcopy(voices[0])
    else:
        voices[0]["quote"] = voices[0]["quote"][:-1]
    with pytest.raises(PharmaTranslatorError, match="6 条不同且可追溯"):
        service._confirm_scenes(data, {}, "reviewer")


def test_unrelated_content_has_no_arbitrary_scene_reference(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = {
        "scenes_confirmed_at": "2026-12-22T00:00:00Z",
        "scenes": [
            {
                "scene_id": "s1",
                "scene_no": "S01",
                "title": "办公室皮炎",
                "selected": True,
                "status": "confirmed",
            }
        ],
        "contents": [{"content_id": "c1", "title": "库存盘点", "body": "核对仓库编号"}],
    }
    service._sync_scene_content_links(data)
    assert not data["contents"][0].get("scene_refs")
    assert data["scenes"][0]["content_count"] == 0


def test_restricted_population_is_never_inferred_as_suitable(tmp_path):
    data = _feedback_project()
    data["claims"] = [
        data["claims"][0],
        {
            "claim_id": "restricted",
            "claim_type": "audience",
            "text": "儿童慎用",
            "evidence_level": "strong",
            "accepted": True,
            "source_field": "precautions",
        },
    ]
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    assert all("儿童" not in scene["target_audience"] for scene in scenes)
    assert all("n" not in scene["source_item_ids"] for scene in scenes)


def test_child_only_claim_does_not_label_unspecified_users_as_children(tmp_path):
    data = _feedback_project()
    data["claims"] = [data["claims"][0], data["claims"][2]]
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    office = next(scene for scene in scenes if "办公室" in scene["title"])
    assert office["target_audience"] == "适用人群待核对，不推断年龄或职业"
    assert not office["translation_layers"]["audience_claim_ids"]
