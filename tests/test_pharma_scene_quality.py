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
    assert scenes[0]["voice_anchor_status"] == "limited"
    assert len(scenes[0]["user_voices"]) == 1
    assert scenes[0]["selected"]
    data["scenes"] = scenes
    service = PharmaTranslatorService(tmp_path)
    service._confirm_scenes(data, {}, "operator")
    assert data["scene_confirmation"]["selected_scene_ids"] == [scenes[0]["scene_id"]]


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
    data["fields"][1]["value"] = "虚烦不眠"
    data["pages"][0]["text"] = "示例产品。用于虚烦不眠。"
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


def test_review_is_scoped_before_likes_and_reuse_as_background(tmp_path):
    data = _feedback_project()
    scan = data["competitor"]
    scan["items"].extend(
        [
            {
                "platform": "xiaohongshu",
                "kind": "comment",
                "item_id": "top",
                "likes": "1.3万",
                "text": "开会时皮炎又痒，工作无法专注，心里特别着急",
            },
            {
                "platform": "tmall",
                "kind": "review",
                "item_id": "copy",
                "likes": 200,
                "text": "开会时皮炎又痒，工作无法专注，心里特别着急！",
            },
            {
                "platform": "jd",
                "kind": "review",
                "item_id": "unrelated",
                "likes": 99999,
                "text": "开会时胃痛，工作无法专注",
            },
            {
                "platform": "jd",
                "kind": "comment",
                "item_id": "fine",
                "likes": 99000,
                "text": "在办公室用过湿疹药，没有明显的不良反应",
            },
            {
                "platform": "jd",
                "kind": "post",
                "item_id": "post",
                "likes": 99000,
                "text": "办公室湿疹发痒怎么办？",
            },
            {
                "platform": "jd",
                "kind": "review",
                "item_id": "banned",
                "likes": 999999,
                "text": "办公室湿疹发痒，担心影响开会",
            },
        ]
    )
    scan["excluded_ids"] = ["banned"]
    data["user_voices_pool"] = [
        {
            "voice_id": "excerpt",
            "source": "竞品扫描·京东公开评论（banned）",
            "text": "办公室湿疹发痒",
        },
    ]
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    office = [scene for scene in scenes if "工作与专注" in scene["tags"]]
    assert len(office) == 1
    assert office[0]["user_voices"][0]["item_id"] == "top"
    assert office[0]["direct_voice_count"] == 2
    assert "着急" in office[0]["emotional_pain"]
    direct = [
        voice["item_id"]
        for scene in scenes
        for voice in scene["user_voices"]
        if voice["relation"] == "direct"
    ]
    assert len(set(direct)) == len(direct)
    for scene in scenes:
        assert set(scene["source_item_ids"]).isdisjoint(
            {"copy", "post", "unrelated", "banned", "excerpt", "fine"}
        )
        assert "评论未说明" not in scene["seeding_content"]["body"]
    for index in range(3):
        assert len(
            {support.key(scene["talk_tracks"][index]["text"]) for scene in scenes}
        ) == len(scenes)


def test_leaflet_scope_excludes_clinical_table_off_label_and_negated_adverse_effects(
    tmp_path,
):
    data = _feedback_project()
    data["fields"][1]["value"] = "补血益气，健脾和胃。适用于缺铁性贫血的辅助用"
    data["pages"][0]["text"] = data["fields"][1]["value"]
    data["claims"] = [
        dict(
            data["claims"][0],
            claim_id="F09",
            text="补血益气，健脾和胃",
            source_channel="leaflet",
        ),
        dict(data["claims"][0], claim_id="F10", text="适用于缺铁性贫血的辅助用"),
        dict(
            data["claims"][0],
            claim_id="F11",
            text="皮炎，湿疹",
            source_channel="uploaded",
        ),
        dict(data["claims"][0], claim_id="F12", text="| 临床研究 | 皮炎 | NaN"),
        dict(
            data["claims"][1],
            claim_id="F17",
            text="【方法 选取某医院收治的儿童患者共 104 例】",
        ),
    ]
    data["competitor"]["items"].extend(
        [
            {
                "kind": "review",
                "platform": "jd",
                "item_id": "risk",
                "text": "没有明显的不良反应",
            },
            {
                "kind": "review",
                "platform": "jd",
                "item_id": "miss",
                "text": "没说副作用，会不会有刺激？",
            },
            {
                "kind": "review",
                "platform": "jd",
                "item_id": "kid",
                "text": "孩子夜里补血，父母很焦虑",
            },
        ]
    )
    service = PharmaTranslatorService(tmp_path)
    assert service._build_scene_candidates(data) == []
    data["user_voices_pool"] = [
        {
            "voice_id": "label",
            "platform": "tmall",
            "source": "天猫商品甲评论",
            "text": "补血产品拿到手，怎么喝没看懂？",
        }
    ]
    (scene,) = service._build_scene_candidates(data)
    assert scene["translation_source"] == ["F09"]
    assert scene["source_item_ids"] == ["label"]
    assert not scene["existing_channels"]
    assert "临床研究" not in str(scene)
    assert "NaN" not in str(scene)


def test_gap_without_report_row_is_a_sourced_question_not_a_competitor_fact(tmp_path):
    data = _feedback_project()
    data["competitor"]["analysis"]["gap_map"] = [
        {"gap_id": "unrelated", "scene": "商品页没写副作用", "item_ids": ["unrelated"]}
    ]
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    risk = next(scene for scene in scenes if "风险核对" in scene["tags"])
    assert risk["source_gap_item_ids"] == ["r"]
    assert "不良反应" in risk["competitor_gap"] and "待核实" in risk["competitor_gap"]
    assert not risk["gap_id"]
    night = next(scene for scene in scenes if "夜间照护" in scene["tags"])
    assert "焦虑" in night["emotional_pain"] and "睡不着" in night["core_pain"]
    assert not night["competitor_analysis_context"]["trust_anchor_types"]
    office = next(scene for scene in scenes if "工作与专注" in scene["tags"])
    assert office["competitor_analysis_context"]["trust_anchor_types"][0][
        "item_ids"
    ] == ["p"]


def test_scene_selection_without_signer_has_no_assumed_department(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    data["scenes"] = service._build_scene_candidates(data)
    receipt = service._confirm_scenes(data, {}, "operator")
    assert "品牌经理" not in receipt and "市场部" not in receipt
    assert data["scene_confirmation"]["reviewer_role"] == ""
    assert data["scene_confirmation"]["review_checks"] == {}
    assert data["scenes_confirmed_by"] == "operator"
    assert len(data["scene_confirmation"]["selected_scene_ids"]) == 3


def test_short_question_needs_an_indication_from_its_own_parent(tmp_path):
    data = _feedback_project()
    scan = data["competitor"]
    scan["items"] = [
        {
            "kind": "product",
            "platform": "jd",
            "ref_id": "11",
            "item_id": "p",
            "title": "湿疹软膏",
        },
        {
            "kind": "post",
            "platform": "douyin",
            "ref_id": "11",
            "item_id": "d",
            "title": "商品开箱",
        },
        {
            "kind": "review",
            "platform": "jd",
            "parent_ref": "11",
            "item_id": "jd-q",
            "text": "商品页没提副作用，会刺激吗？",
        },
        {
            "kind": "comment",
            "platform": "douyin",
            "parent_ref": "11",
            "item_id": "d-q",
            "text": "商品页没提副作用，该怎么用？",
        },
    ]
    (scene,) = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    assert scene["source_item_ids"] == ["jd-q"]
    assert scene["user_voices"][0]["parent_item_id"] == "p"
    assert scene["source_gap_item_ids"] == ["jd-q"]


def test_comment_replies_cannot_repeat_answers_under_different_questions():
    replies = PharmaTranslatorService._parse_comment_replies(
        {
            "comment_replies": [
                {"q": "规格？", "a": "请核对外包装。"},
                {"q": "购买？", "a": "请核对 外包装！"},
                {"q": "规格！", "a": "不同回答"},
                {"q": "哪里看用量？", "a": "见说明书用法用量。"},
            ]
        }
    )
    assert [row["q"] for row in replies] == ["规格？", "哪里看用量？"]


def _analysis_only_project():
    data = _feedback_project()
    data["product_name"] = "示例软膏"
    data["competitor"] = {
        "confirmed_at": "2026-12-22",
        "items": [
            {
                "item_id": "p",
                "kind": "product",
                "platform": "jd",
                "title": "皮炎软膏 10g 两盒",
            },
            {
                "item_id": "u",
                "kind": "post",
                "platform": "xiaohongshu",
                "title": "湿疹软膏怎么涂",
            },
            {
                "item_id": "r",
                "kind": "product",
                "platform": "tmall",
                "title": "皮炎软膏 说明书注意事项",
            },
            {
                "item_id": "a",
                "kind": "post",
                "platform": "douyin",
                "title": "在办公室皮炎痒得无法专注",
            },
            {
                "item_id": "copy",
                "kind": "post",
                "platform": "douyin",
                "title": "在办公室皮炎痒得无法专注！",
            },
            {
                "item_id": "bad",
                "kind": "product",
                "platform": "jd",
                "title": "胃痛胶囊",
            },
            {
                "item_id": "other",
                "kind": "review",
                "platform": "jd",
                "text": "好评，快递很快",
            },
        ],
        "analysis": {
            "gap_map": [
                {
                    "gap_id": "g",
                    "selected": True,
                    "scene": "不良反应信息",
                    "item_ids": ["r", "bad", "unknown"],
                },
                {
                    "gap_id": "x",
                    "selected": False,
                    "scene": "母婴适用性",
                    "item_ids": ["a"],
                },
            ],
            "content_heatmap": [
                {"theme": "工作专注度", "item_ids": ["a", "copy"]},
                {"theme": "使用疑问", "item_ids": ["u"]},
            ],
            "scene_saturation": [{"scene": "规格与价格", "item_ids": ["p"]}],
        },
    }
    return data


def test_scan_analysis_yields_distinct_drafts_and_only_selected_content_inputs(
    tmp_path,
):
    service = PharmaTranslatorService(tmp_path)
    data = _analysis_only_project()
    scenes = service._replace_scene_candidates(data)
    assert len(scenes) == 4
    assert sum(row["selected"] for row in scenes) == 3
    assert {ref for row in scenes for ref in row["source_item_ids"]} == {
        "a",
        "u",
        "r",
        "p",
    }
    assert scenes[0]["gap_id"] == "g"
    assert len({s["title"] for s in scenes}) == len(scenes)
    assert len({s["seeding_content"]["body"] for s in scenes}) == len(scenes)
    assert all(
        s["generation_mode"] == "competitor_analysis" and s["analysis_basis"]
        for s in scenes
    )
    assert all(not s["user_voices"] and not s["inner_monologue"] for s in scenes)
    assert all("用户反馈" not in s["seeding_content"]["body"] for s in scenes)
    selected = [s["scene_id"] for s in scenes[1:]]
    service._confirm_scenes(data, {"selected_scene_ids": selected}, "operator")
    inputs = service._content_batch_inputs(data, ["公众号"])["scene_inputs"]
    assert [row["scene_id"] for row in inputs] == selected
    assert all(
        not row["direct_feedback"] and row["source_item_ids"] and row["analysis_basis"]
        for row in inputs
    )


@pytest.mark.parametrize("change", ["excluded", "stale", "edited", "invalid", "claim"])
def test_scan_analysis_must_remain_traceable_on_confirmation(tmp_path, change):
    service = PharmaTranslatorService(tmp_path)
    data = _analysis_only_project()
    scenes = service._replace_scene_candidates(data)
    if change == "excluded":
        data["competitor"]["excluded_ids"] = ["r"]
    elif change == "stale":
        data["competitor"]["analysis_stale"] = True
    elif change == "edited":
        scenes[0]["source_item_ids"] = ["other"]
    elif change == "invalid":
        data["competitor"]["analysis"]["gap_map"][0]["selected"] = False
    else:
        data["claims"][0]["status"] = "blocked"
    with pytest.raises(PharmaTranslatorError, match="竞品|已验证"):
        service._confirm_scenes(data, {}, "operator")


def test_product_name_overlap_never_imports_other_products_sleep_claim(tmp_path):
    data = _feedback_project()
    data["product_name"] = "示例养血口服液"
    data["fields"][1]["value"] = "补血益气，健脾和胃"
    data["claims"][0]["text"] = "补血益气，健脾和胃"
    data["competitor"] = {
        "items": [
            {
                "item_id": "a",
                "kind": "post",
                "platform": "douyin",
                "title": "其他安神养血口服液",
                "text": "晚上失眠睡不着，焦虑",
            }
        ],
        "analysis": {"scene_saturation": [{"scene": "夜间休息", "item_ids": ["a"]}]},
    }
    scenes = PharmaTranslatorService(tmp_path)._build_scene_candidates(data)
    assert all(
        "失眠" not in s["title"] + s["seeding_content"]["body"] and not s["user_voices"]
        for s in scenes
    )
