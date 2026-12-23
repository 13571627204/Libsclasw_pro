import json

from astrbot.dashboard.services.pharma_translator_service import PharmaTranslatorService
from tests.pharma_fixtures import _feedback_project


def _confirmed_scene(scene_id="scene-1", scene_no="S01"):
    return {
        "scene_id": scene_id,
        "scene_no": scene_no,
        "title": "办公室里的真实困扰",
        "name": "办公室里的真实困扰",
        "status": "confirmed",
        "confirmed_at": "2026-12-22T00:00:00Z",
        "selected": True,
        "life_context": "办公室 · 工作时 · 症状出现",
        "core_pain": "工作无法专注",
        "competitor_gap": "竞品未回答办公室场景",
        "gap_id": "G1",
        "linked_claims": [{"claim_id": "E", "claim_no": "E"}],
        "search_keywords": ["办公室", "工作无法专注"],
    }


def test_scene_content_links_are_built_in_both_directions(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = {
        "scenes_confirmed_at": "2026-12-22T00:00:00Z",
        "scenes": [_confirmed_scene()],
        "contents": [
            {
                "content_id": "c1",
                "title": "办公室工作无法专注怎么办",
                "body": "办公室里总是分心，先核对说明书。",
                "channel": "小红书图文",
                "gap_id": "G1",
            }
        ],
    }
    service._sync_scene_content_links(data)
    content = data["contents"][0]
    scene = data["scenes"][0]
    assert content["scene_refs"] == ["scene-1"]
    assert content["scene_ref_details"][0]["scene_no"] == "S01"
    assert scene["generated_content_ids"] == ["c1"]
    assert scene["content_count"] == 1


def test_reverse_lookup_supports_scene_content_and_keyword(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    data["project_id"] = "11111111-1111-4111-8111-111111111111"
    data["scenes_confirmed_at"] = "2026-12-22T00:00:00Z"
    data["scenes"] = [_confirmed_scene()]
    data["contents"] = [
        {
            "content_id": "c1",
            "title": "办公室工作无法专注怎么办",
            "body": "先核对说明书。",
            "channel": "小红书图文",
            "gap_id": "G1",
        }
    ]
    project_dir = service._project_dir("u", data["project_id"])
    project_dir.mkdir(parents=True, exist_ok=True)
    service._write_project(project_dir, data)
    by_scene = service.find_scene_content_links("u", data["project_id"], scene_id="S01")
    assert [row["content_id"] for row in by_scene["contents"]] == ["c1"]
    by_content = service.find_scene_content_links(
        "u", data["project_id"], content_id="c1"
    )
    assert by_content["scenes"][0]["scene_no"] == "S01"
    by_query = service.find_scene_content_links("u", data["project_id"], query="办公室")
    assert by_query["scenes"][0]["scene_id"] == "scene-1"


def test_selected_confirmed_scenes_are_dynamic_content_inputs(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    data["scenes_confirmed_at"] = "2026-12-22T00:00:00Z"
    data["scenes"] = [_confirmed_scene()]
    result = service._content_batch_inputs(data, ["小红书图文"])
    assert result["scene_inputs"][0]["scene_no"] == "S01"
    assert '"selected_scenes"' in result["prompt"]
    assert "办公室里的真实困扰" in result["prompt"]


def test_dynamic_scene_generation_is_unique_and_uses_competitor_topics(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    candidates = service._build_scene_candidates(data)
    assert 8 <= len(candidates) <= 12
    assert len({row["scene_id"] for row in candidates}) == len(candidates)
    assert len({row["scene_fingerprint"] for row in candidates}) == len(candidates)
    assert any("办公室困扰" in row.get("heatmap_theme", "") for row in candidates)


def test_batch_binds_claims_and_platform_copy_to_selected_scenes(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = _feedback_project()
    data["claims"].append(
        dict(
            data["claims"][0],
            claim_id="F42",
            claim_no="F42",
            text="| 研究表格 | 临床研究 |",
        )
    )
    data["scenes"] = service._build_scene_candidates(data)
    service._confirm_scenes(data, {}, "operator")
    channel = "小红书图文"
    inputs = service._content_batch_inputs(data, [channel])
    prompt = json.loads(inputs["prompt"])
    assert [row["claim_no"] for row in prompt["verified_claims"]] == ["E"]
    assert "研究表格" not in inputs["prompt"]
    assert all(
        scene["direct_feedback"] and scene["core_pain"]
        for scene in prompt["selected_scenes"]
    )
    first, second = prompt["selected_scenes"][:2]
    row = {
        "claim_nos": ["E"],
        "title": "孩子夜里又醒，家长最担心什么",
        "body": "湿疹影响休息，咨询前可以先整理这些问题。",
    }
    results = service._validate_channel_contents(
        data,
        channel,
        [
            row,
            dict(row, scene_id="fake"),
            dict(row, scene_id=first["scene_id"], scene_no=second["scene_no"]),
            dict(row, scene_no=first["scene_no"], claim_nos=["F42"]),
            dict(row, scene_no=first["scene_no"]),
            dict(row, title="换个标题", scene_no=second["scene_no"]),
        ],
        quota=5,
        claims_by_no=inputs["claims_by_no"],
    )
    assert len(results) == 1
    assert results[0]["scene_id"] == first["scene_id"]
    data["contents"] = results
    service._sync_scene_content_links(data)
    assert results[0]["scene_refs"] == [first["scene_id"]]
    assert sum(scene["content_count"] for scene in data["scenes"]) == 1
