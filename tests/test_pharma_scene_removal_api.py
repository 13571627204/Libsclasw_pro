from __future__ import annotations

import pytest
from pydantic import ValidationError

from astrbot.dashboard.api.pharma_translator import ContentBatchRequest, router
from tests.test_pharma_translator_api import LEAFLET_TEXT, _png_bytes
from tests.test_pharma_translator_api import pharma_client as _pharma_client

pharma_client = _pharma_client
PREFIX = "/api/v1/pharma-translator"


def test_content_batch_request_accepts_small_integer_counts_only():
    assert ContentBatchRequest(channels=["视频号"], total=1).total == 1
    assert ContentBatchRequest().channels is None
    for total in [0, 51, 2.5, True, "3"]:
        with pytest.raises(ValidationError):
            ContentBatchRequest(channels=["视频号"], total=total)


async def _create_project(client):
    response = await client.post(
        f"{PREFIX}/analyze",
        data={"product_name": "示例产品", "manual_text": LEAFLET_TEXT.replace("强脑安神。", "强脑安神。用于虚烦不眠、惊悸多梦。")},
        files={"file": ("leaflet.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _seed_competitor(service, project):
    directory, stored = service._read_owned_project_with_dir(
        "api-reviewer", project["project_id"]
    )
    stored["workflow"]["current_step"] = 4
    stored["workflow"]["state"] = "COMPETITOR_SCAN"
    stored["workflow"]["step_status"].update({"4": "pending", "5": "locked"})
    stored["competitor"] = {
        "items": [
            {
                "item_id": "office",
                "kind": "review",
                "platform": "jd",
                "text": "上班在办公室睡不着，担心工作没精神",
                "likes": 210,
                "url": "https://example.org/review/0",
            },
            {
                "item_id": "child",
                "kind": "review",
                "platform": "taobao",
                "text": "夜里在床上睡不着，多梦，越想越烦",
                "likes": 209,
                "url": "https://example.org/review/1",
            },
            {
                "item_id": "side-effect",
                "kind": "review",
                "platform": "douyin",
                "text": "午休在工位睡不着，下午要开会",
                "likes": 208,
                "url": "https://example.org/review/2",
            },
            {
                "item_id": "sleep-3",
                "kind": "review",
                "platform": "jd",
                "text": "出差酒店睡不着，担心赶不上飞机",
                "likes": 207,
                "url": "https://example.org/review/3",
            },
            {
                "item_id": "sleep-4",
                "kind": "review",
                "platform": "taobao",
                "text": "备考复习后睡不着，第二天还要学习",
                "likes": 206,
                "url": "https://example.org/review/4",
            },
            {
                "item_id": "sleep-5",
                "kind": "review",
                "platform": "douyin",
                "text": "聚会回家后睡不着，担心周末计划",
                "likes": 205,
                "url": "https://example.org/review/5",
            },
            {
                "item_id": "sleep-6",
                "kind": "review",
                "platform": "jd",
                "text": "早上起床还惦记昨晚睡不着",
                "likes": 204,
                "url": "https://example.org/review/6",
            },
            {
                "item_id": "sleep-7",
                "kind": "review",
                "platform": "taobao",
                "text": "跑步回来仍睡不着，不知道怎么安排",
                "likes": 203,
                "url": "https://example.org/review/7",
            },
            {
                "item_id": "sleep-8",
                "kind": "review",
                "platform": "douyin",
                "text": "换季夜里睡不着，总想明天的事",
                "likes": 202,
                "url": "https://example.org/review/8",
            },
            {
                "item_id": "sleep-9",
                "kind": "review",
                "platform": "jd",
                "text": "睡不着买药前想核对商品页规格",
                "likes": 201,
                "url": "https://example.org/review/9",
            },
            {
                "item_id": "sleep-10",
                "kind": "review",
                "platform": "taobao",
                "text": "睡不着怎么用药，说明书用量没看懂",
                "likes": 200,
                "url": "https://example.org/review/10",
            },
            {
                "item_id": "sleep-11",
                "kind": "review",
                "platform": "douyin",
                "text": "失眠用药前担心副作用，想先核对风险",
                "likes": 199,
                "url": "https://example.org/review/11",
            },
        ],
        "analysis": {
            "gap_map": [
                {
                    "gap_id": "G1",
                    "scene": "母婴适用性和夜间照护说明不足",
                    "opportunity": "补充父母最关心的适用边界与核对信息",
                    "suggested_priority": "P0",
                    "selected": False,
                    "priority": "",
                    "item_ids": ["child"],
                },
                {
                    "gap_id": "G2",
                    "scene": "副作用提及缺失",
                    "opportunity": "把注意事项与停用信号讲清楚",
                    "suggested_priority": "P1",
                    "selected": False,
                    "priority": "",
                    "item_ids": ["side-effect"],
                },
            ],
            "competitor_signals": [],
            "content_heatmap": [
                {
                    "theme": "办公室困扰",
                    "signal": "hot",
                    "engagement": 210,
                    "item_ids": ["office"],
                }
            ],
            "trust_anchors": [
                {"type": "comment", "label": "真实用户体验", "item_ids": ["office"]}
            ],
            "user_voices": [],
        },
        "analysis_stale": False,
        "confirmed_at": None,
        "confirmed_by": None,
    }
    stored["claims"] = [
        {
            "claim_id": "verified-efficacy",
            "claim_no": "F01",
            "claim_type": "efficacy",
            "text": "虚烦不眠惊悸多梦",
            "evidence_level": "strong",
            "literature_confirmed": True,
            "accepted": True,
            "status": "confirmed",
        },
        {
            "claim_id": "verified-audience",
            "claim_no": "F02",
            "claim_type": "audience",
            "text": "成年人",
            "evidence_level": "weak",
            "literature_confirmed": True,
            "accepted": True,
            "status": "confirmed",
        },
    ]
    service._write_project(directory, stored)
    return stored


def _selected_payload(project, count=3):
    return {
        "scenes": [
            {
                "scene_id": scene["scene_id"],
                "selected": index < count,
                "priority": "P0" if index < count else "P1",
                "note": "接口测试",
            }
            for index, scene in enumerate(project["scenes"])
        ]
    }


def test_scene_routes_are_registered():
    paths = {route.path for route in router.routes}
    assert "/pharma-translator/projects/{project_id}/scenes/generate" in paths
    assert "/pharma-translator/projects/{project_id}/scenes/selection" in paths
    assert "/pharma-translator/projects/{project_id}/scenes/confirm" in paths


@pytest.mark.asyncio
async def test_scene_generation_returns_unique_candidates_with_six_voice_anchors(
    pharma_client,
):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    _seed_competitor(service, created)

    response = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/generate"
    )
    assert response.status_code == 200, response.text
    project = response.json()["data"]
    scenes = project["scenes"]
    assert 8 <= len(scenes) <= 12
    assert len({scene["title"] for scene in scenes}) == len(scenes)
    assert len({scene["life_context"] for scene in scenes}) == len(scenes)
    assert all(len(scene.get("user_voices") or []) == 6 for scene in scenes)
    assert sum(bool(scene.get("selected")) for scene in scenes) == 3
    assert all(scene["priority"] in {"P0", "P1", "P2"} for scene in scenes)


@pytest.mark.asyncio
async def test_scene_generation_translates_verified_claims_into_standard_template(
    pharma_client,
):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    project = _seed_competitor(service, created)
    directory, stored = service._read_owned_project_with_dir(
        "api-reviewer", project["project_id"]
    )
    stored["claims"] = [
        {
            "claim_id": "F03",
            "claim_no": "F03",
            "claim_type": "efficacy",
            "text": "槐杞黄调节免疫",
            "evidence_level": "strong",
            "medical_confirmed": True,
        },
        {
            "claim_id": "F07",
            "claim_no": "F07",
            "claim_type": "efficacy",
            "text": "说明书主治虚烦不眠",
            "evidence_level": "weak",
            "accepted": True,
        },
        {
            "claim_id": "BAD",
            "claim_no": "BAD",
            "text": "未经验证的功效",
            "evidence_level": "none",
            "medical_confirmed": True,
        },
    ]
    service._write_project(directory, stored)

    response = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/generate"
    )
    assert response.status_code == 200, response.text
    scenes = response.json()["data"]["scenes"]
    assert 8 <= len(scenes) <= 12
    for scene in scenes:
        for key in (
            "scene_no",
            "title",
            "target_audience",
            "emotional_pain",
            "search_keywords",
            "inner_monologue",
            "content_hook",
            "trust_anchors",
            "linked_claims",
            "scene_elements",
            "user_voices",
        ):
            assert key in scene, (scene.get("scene_id"), key)
        assert set(scene["scene_elements"]) >= {"time", "location", "trigger"}
        assert len(scene["search_keywords"]) >= 1
        assert len(scene["user_voices"]) == 6
        linked_ids = {claim.get("claim_id") for claim in scene["linked_claims"]}
        assert "BAD" not in linked_ids
        assert linked_ids <= {"F03", "F07"}


@pytest.mark.asyncio
async def test_scene_confirmation_accepts_three_to_five_focus_scenes_and_keeps_notes(
    pharma_client,
):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    _seed_competitor(service, created)
    confirmed = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/workflow/actions",
        json={
            "action": "confirm_competitor",
            "data": {"gaps": [{"gap_id": "G1", "selected": True, "priority": "P0"}]},
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    generated = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/generate"
    )
    project = generated.json()["data"]
    selected = _selected_payload(project, count=5)
    selected["scenes"][0]["note"] = "强打：夜间真实痛点"
    selected["scenes"][1]["note"] = "弱打：补充人群语境"
    response = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/confirm",
        json=selected,
    )
    assert response.status_code == 200, response.text
    saved = response.json()["data"]
    assert saved["workflow"]["current_step"] == 6
    assert sum(scene.get("status") == "confirmed" for scene in saved["scenes"]) == 5
    notes = {scene["scene_id"]: scene.get("note") for scene in saved["scenes"]}
    assert notes[selected["scenes"][0]["scene_id"]] == "强打：夜间真实痛点"
    assert notes[selected["scenes"][1]["scene_id"]] == "弱打：补充人群语境"


@pytest.mark.asyncio
async def test_competitor_confirmation_enters_scene_step_and_confirm_enters_compliance(
    pharma_client,
):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    _seed_competitor(service, created)

    confirmed_competitor = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/workflow/actions",
        json={
            "action": "confirm_competitor",
            "data": {"gaps": [{"gap_id": "G1", "selected": True, "priority": "P0"}]},
        },
    )
    assert confirmed_competitor.status_code == 200, confirmed_competitor.text
    project = confirmed_competitor.json()["data"]
    assert project["workflow"]["current_step"] == 5
    assert 8 <= len(project["scenes"]) <= 12

    selected = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/selection",
        json=_selected_payload(project, count=3),
    )
    assert selected.status_code == 200, selected.text
    project = selected.json()["data"]
    assert sum(bool(scene.get("selected")) for scene in project["scenes"]) == 3

    completed = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/confirm",
        json=_selected_payload(project, count=3),
    )
    assert completed.status_code == 200, completed.text
    project = completed.json()["data"]
    assert project["workflow"]["current_step"] == 6
    assert sum(scene.get("status") == "confirmed" for scene in project["scenes"]) == 3


@pytest.mark.asyncio
async def test_scene_selection_rejects_more_than_five_scenes(pharma_client):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    _seed_competitor(service, created)
    generated = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/generate"
    )
    project = generated.json()["data"]
    response = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/selection",
        json=_selected_payload(project, count=7),
    )
    assert response.status_code == 422
    assert "最多选择 5 个" in response.text


@pytest.mark.asyncio
async def test_scene_translation_uses_only_validated_claims_and_records_layers(
    pharma_client,
):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    seeded = _seed_competitor(service, created)
    directory, stored = service._read_owned_project_with_dir(
        "api-reviewer", seeded["project_id"]
    )
    stored["claims"] = [
        {
            "claim_id": "F03",
            "claim_no": "F03",
            "claim_type": "efficacy",
            "text": "虚烦不眠惊悸多梦",
            "evidence_level": "strong",
            "literature_confirmed": True,
            "status": "confirmed",
        },
        {
            "claim_id": "F07",
            "claim_no": "F07",
            "claim_type": "efficacy",
            "text": "未经验证的疗效词",
            "evidence_level": "none",
            "literature_confirmed": False,
            "status": "blocked",
        },
        {
            "claim_id": "F08",
            "claim_no": "F08",
            "claim_type": "audience",
            "text": "成年人",
            "evidence_level": "weak",
            "literature_confirmed": True,
            "status": "confirmed",
        },
    ]
    service._write_project(directory, stored)

    response = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/generate"
    )
    assert response.status_code == 200, response.text
    scenes = response.json()["data"]["scenes"]
    assert all(
        "F07" not in {claim.get("claim_id") for claim in scene.get("linked_claims", [])}
        for scene in scenes
    )
    assert any("睡不着" in scene.get("symptom_keywords", []) for scene in scenes)
    assert any("多梦" in scene.get("symptom_keywords", []) for scene in scenes)
    assert all(
        scene.get("translation_layers", {}).get("evidence_guard") for scene in scenes
    )
    assert all(scene.get("audience_profile") == "成年人" for scene in scenes)


@pytest.mark.asyncio
async def test_scene_confirmation_requires_three_to_five_and_stores_review_receipt(
    pharma_client,
):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    _seed_competitor(service, created)
    confirmed = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/workflow/actions",
        json={
            "action": "confirm_competitor",
            "data": {"gaps": [{"gap_id": "G1", "selected": True, "priority": "P0"}]},
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    generated = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/generate"
    )
    project = generated.json()["data"]
    too_few = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/confirm",
        json={"scenes": _selected_payload(project, count=2)},
    )
    assert too_few.status_code == 422
    assert "至少选择 3 个" in too_few.text

    payload = _selected_payload(project, count=3)
    payload.update(
        {
            "reviewer_name": "林经理",
            "reviewer_role": "品牌经理",
            "review_comment": "S01 强打，S02 弱打，其他场景删除",
            "review_checks": {
                "贴近真实用户语境": True,
                "人群画像准确": True,
                "内心独白命中痛点": True,
                "已验证卖点关联合理": True,
            },
        }
    )
    payload["scenes"][0]["review_status"] = "strong"
    payload["scenes"][1]["review_status"] = "weak"
    payload["scenes"][2]["review_status"] = "delete"
    completed = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/confirm",
        json=payload,
    )
    assert completed.status_code == 200, completed.text
    receipt = completed.json()["data"]["scene_confirmation"]
    assert receipt["reviewer_name"] == "林经理"
    assert receipt["reviewer_role"] == "品牌经理"
    assert receipt["review_checks"]["贴近真实用户语境"] is True
    assert {row["decision"] for row in receipt["decisions"]} == {
        "strong",
        "weak",
        "delete",
    }


@pytest.mark.asyncio
async def test_scene_rework_keeps_feedback_and_resets_scene_confirmation(pharma_client):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    _seed_competitor(service, created)
    confirmed = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/workflow/actions",
        json={
            "action": "confirm_competitor",
            "data": {"gaps": [{"gap_id": "G1", "selected": True, "priority": "P0"}]},
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    generated = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/scenes/generate"
    )
    project = generated.json()["data"]
    response = await client.post(
        f"{PREFIX}/projects/{created['project_id']}/workflow/actions",
        json={
            "action": "request_scene_rework",
            "comment": "场景表达过于书面化，请重新翻译成用户正在经历的生活语言",
            "data": {
                "reason": "场景过于书面化",
                "reviewer_name": "林经理",
                "reviewer_role": "品牌经理",
                "scenes": _selected_payload(project, count=3)["scenes"],
            },
        },
    )
    assert response.status_code == 200, response.text
    saved = response.json()["data"]
    assert saved["workflow"]["current_step"] == 5
    assert saved["scene_confirmation"] is None
    assert saved["scene_generation"] is None
    assert all(not scene.get("selected") for scene in saved["scenes"])
    assert saved["competitor"]["items"]
    assert saved["scene_rework_history"][-1]["reason"] == "scene_too_formal"


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["route", "generate_scenes", "rebuild_scenes"])
async def test_scene_regeneration_keeps_editorial_choices_and_clears_receipt(
    pharma_client, entry
):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    seeded = _seed_competitor(service, created)
    generated = await client.post(
        f"{PREFIX}/projects/{seeded['project_id']}/scenes/generate"
    )
    assert generated.status_code == 200, generated.text
    directory, stored = service._read_owned_project_with_dir(
        "api-reviewer", seeded["project_id"]
    )
    first = stored["scenes"][0]
    first.update(selected=False, priority="P2", note="保留人工批注", status="confirmed")
    stored["scene_confirmation"] = {"reviewer": "旧审核人"}
    stored["scenes_confirmed_at"] = "2026-12-22T00:00:00Z"
    stored["scenes_confirmed_by"] = "旧审核人"
    service._write_project(directory, stored)
    if entry == "route":
        response = await client.post(
            f"{PREFIX}/projects/{seeded['project_id']}/scenes/generate"
        )
    else:
        response = await client.post(
            f"{PREFIX}/projects/{seeded['project_id']}/workflow/actions",
            json={"action": entry},
        )
    assert response.status_code == 200, response.text
    saved = response.json()["data"]
    rebuilt = next(
        scene for scene in saved["scenes"] if scene["title"] == first["title"]
    )
    assert not rebuilt["selected"]
    assert rebuilt["priority"] == "P2"
    assert rebuilt["note"] == "保留人工批注"
    assert rebuilt["status"] == "pending_confirmation"
    assert saved["scene_confirmation"] is None
    assert saved["scenes_confirmed_at"] is None
    assert saved["scenes_confirmed_by"] is None


@pytest.mark.asyncio
async def test_analysis_without_comments_auto_generates_and_advances_to_compliance(pharma_client):
    client, app = pharma_client
    created = await _create_project(client)
    service = app.state.services.pharma_translator
    _seed_competitor(service, created)
    directory, stored = service._read_owned_project_with_dir("api-reviewer", created["project_id"])
    stored["competitor"]["items"] = [
        {"item_id": "p", "kind": "product", "title": "虚烦不眠 用药限制", "platform": "jd"},
        {"item_id": "q", "kind": "post", "title": "惊悸多梦的产品怎么用", "platform": "xiaohongshu"},
    ]
    stored["competitor"]["analysis"] = {
        "gap_map": [{"gap_id": "G1", "scene": "特殊人群使用疑问", "item_ids": ["p"]}],
        "content_heatmap": [{"theme": "用法用量", "item_ids": ["q"]}],
    }
    service._write_project(directory, stored)
    base = f"{PREFIX}/projects/{created['project_id']}"
    result = await client.post(
        f"{base}/workflow/actions",
        json={"action": "confirm_competitor", "data": {"gaps": [{"gap_id": "G1", "selected": True, "priority": "P0"}]}},
    )
    assert result.status_code == 200, result.text
    project = result.json()["data"]
    assert project["workflow"]["current_step"] == 5
    assert project["scene_generation"]["analysis_count"] == len(project["scenes"]) == 2
    assert all(s["selected"] and not s["user_voices"] for s in project["scenes"])
    result = await client.post(f"{base}/scenes/confirm", json=_selected_payload(project, 2))
    assert result.status_code == 200, result.text
    confirmed = result.json()["data"]
    assert confirmed["workflow"]["current_step"] == 6
    assert len(confirmed["scene_confirmation"]["selected_scene_ids"]) == 2
