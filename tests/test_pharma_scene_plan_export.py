import io
import json
from copy import deepcopy

import openpyxl
import pytest

from astrbot.dashboard.services.pharma_translator_service import PharmaTranslatorService
from tests.test_pharma_workflow import _new_project


async def _saved_project(service):
    project = await _new_project(service)
    review = {
        "item_id": "w",
        "platform": "jd",
        "kind": "review",
        "parent_ref": "11",
        "text": "在办公室皮炎发痒，工作无法专注",
        "url": "https://example.com/review/w",
    }
    project["competitor"] = {
        "items": [
            review,
            {
                "item_id": "p",
                "platform": "jd",
                "kind": "product",
                "ref_id": "11",
                "text": "竞品原始商品说明",
                "url": "https://example.com/product/p",
            },
            {
                "item_id": "unrelated",
                "platform": "douyin",
                "kind": "post",
                "ref_id": "11",
            },
        ],
        "analysis": {},
    }
    plan = {
        "version": 1,
        "gap": {
            "gap_id": "G1",
            "question": "工作时如何核对使用限制",
            "scope": "当前采集样本",
            "item_ids": ["w"],
        },
        "topic_focus": [{"theme": "办公室困扰", "signal": "new", "item_ids": ["w"]}],
        "evidence_plan": [
            {
                "type": "data",
                "label": "原文数据",
                "stance": "lead",
                "item_ids": ["p"],
            },
        ],
        "excluded_anchors": [
            {
                "type": "expert",
                "label": "未核验背书",
                "stance": "avoid",
                "item_ids": ["p"],
            },
        ],
        "presentation": [
            {"platform": "jd", "strategy": "按问题清单呈现", "item_ids": ["p"]}
        ],
        "response_plan": [
            {
                "signal": "新增讨论",
                "action": "核对资料",
                "status": "confirmed",
                "item_ids": ["p"],
            },
            {
                "signal": "待核实变化",
                "action": "拟补充说明",
                "status": "pending_review",
                "item_ids": ["w"],
            },
        ],
        "allowed_claim_ids": ["E1", "A1"],
    }
    plan["topic_focus"].append(
        {
            "theme": "历史来源缺失",
            "signal": "stable",
            "note": "保留编号",
            "item_ids": ["missing"],
        }
    )
    scene = {
        "scene_id": "current",
        "scene_no": "S01",
        "name": "办公室使用困扰",
        "status": "confirmed",
        "user_voices": [
            {"voice_id": "w", "text": review["text"], "source": "京东评论 w"}
        ],
        "seed_content": "生成种草正文",
        "talk_track": "生成沟通话术",
        "content_plan": plan,
    }
    legacy = {
        "scene_id": "legacy",
        "scene_no": "S02",
        "name": "旧版场景",
        "status": "confirmed",
        "user_voices": [
            {"voice_id": "old", "text": "历史原话保留", "source": "历史来源"}
        ],
        "seed_content": "历史正文保留",
    }
    project["scenes"] = [
        scene,
        legacy,
        {**deepcopy(scene), "scene_id": "deleted", "scene_no": "S03", "deleted": True},
        {
            **deepcopy(legacy),
            "scene_id": "unknown",
            "scene_no": "S04",
            "content_plan": {"version": 999},
        },
    ]
    project["workflow"]["current_step"] = 6
    directory = service._project_dir("workflow-user", project["project_id"])
    service._write_project(directory, project)
    return project, directory


def _tables(steps):
    scene_step = next(step for step in steps if step["step_no"] == 5)
    return {table["title"]: table for table in scene_step["tables"]}


@pytest.mark.asyncio
async def test_scene_plan_exports_readable_rows_and_deduplicated_sources(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project, directory = await _saved_project(service)
    scenes_before = deepcopy(project["scenes"])
    tables = _tables(service._full_report_sections(project))
    planning = tables["场景内容规划"]
    rows = [dict(zip(planning["headers"], row)) for row in planning["rows"]]

    assert {row["规划类别"] for row in rows} == {
        "缺口问题",
        "内容热度",
        "信任依据",
        "排除信任锚",
        "平台呈现",
        "信号应对",
        "可用卖点",
    }
    assert {row["场景编号"] for row in rows} == {"S01"}
    excluded = next(row for row in rows if row["规划类别"] == "排除信任锚")
    assert excluded["关注内容"] == "未核验背书" and excluded["状态或原则"] == "排除"
    assert all(
        row["关注内容"] != "未核验背书" for row in rows if row["规划类别"] == "信任依据"
    )
    responses = {row["关注内容"]: row for row in rows if row["规划类别"] == "信号应对"}
    assert responses["新增讨论"]["状态或原则"] == "应对方案已确认"
    assert responses["待核实变化"]["状态或原则"] == "建议待审核"
    assert "item_ids" not in str(planning) and "suggested_response" not in str(planning)

    sources = tables["场景规划来源"]
    source_rows = [dict(zip(sources["headers"], row)) for row in sources["rows"]]
    assert {row["来源编号"] for row in source_rows} == {"w", "p", "missing"}
    assert len(source_rows) == 3
    by_id = {row["来源编号"]: row for row in source_rows}
    assert by_id["w"]["原文"] == "在办公室皮炎发痒，工作无法专注"
    assert by_id["w"]["样本类型"] == "买家评价"
    assert by_id["p"]["样本类型"] == "商品"
    assert by_id["missing"]["记录状态"] == "未找到原始样本"
    assert all(
        row["平台"] == "京东" for row in source_rows if row["来源编号"] != "missing"
    )
    template = str(tables["场景模板"])
    assert all(
        value in template
        for value in ("生成种草正文", "生成沟通话术", "历史原话保留", "历史正文保留")
    )
    assert project["scenes"] == scenes_before
    assert (
        json.loads((directory / "project.json").read_text())["scenes"] == scenes_before
    )


@pytest.mark.asyncio
async def test_scene_plan_is_shared_by_json_markdown_excel_and_bitable(
    tmp_path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project, directory = await _saved_project(service)
    before = (directory / "project.json").read_bytes()

    def fail_generation(*args, **kwargs):
        pytest.fail("Historical exports must not invoke scene generation")

    monkeypatch.setattr(service, "_generate_scenes", fail_generation, raising=False)
    _, exported = service.export_full_report_json(
        "workflow-user", project["project_id"]
    )
    assert "场景内容规划" in _tables(json.loads(exported)["steps"])
    _, markdown = service.export_approval_report_markdown(
        "workflow-user", project["project_id"]
    )
    text = markdown.decode()
    assert "场景规划来源" in text and "应对状态沿用历史审核记录，未表示已执行" in text
    assert "撰写提示" not in text and "固定核对要求" not in text
    assert "https://example.com/review/w" in text
    assert "建议待审核" in text and "历史正文保留" in text
    for exporter in (service.export_approval_excel, service.export_feishu_bitable):
        _, content = exporter("workflow-user", project["project_id"])
        book = openpyxl.load_workbook(io.BytesIO(content))
        values = str(list(book["全流程明细"].values))
        assert "场景内容规划" in values and "场景规划来源" in values
        assert "办公室困扰" in values and "未找到原始样本" in values
    assert (directory / "project.json").read_bytes() == before


@pytest.mark.asyncio
async def test_legacy_scene_export_does_not_invent_a_plan(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project, _ = await _saved_project(service)
    project["scenes"] = [project["scenes"][1]]
    tables = _tables(service._full_report_sections(project))
    assert "历史正文保留" in str(tables["场景模板"])
    assert "场景内容规划" not in tables and "场景规划来源" not in tables


@pytest.mark.asyncio
async def test_incomplete_plan_preserves_existing_copy_and_readable_export(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project, _ = await _saved_project(service)
    scene = project["scenes"][0]
    scene["content_plan"]["topic_focus"][0]["signal"] = {"invalid": "value"}
    before = deepcopy(scene)

    tables = _tables(service._full_report_sections(project))

    assert "生成种草正文" in str(tables["场景模板"])
    assert "撰写提示" not in str(tables["场景内容规划"])
    assert scene == before
    assert all(
        isinstance(cell, str)
        for table in tables.values()
        for row in table["rows"]
        for cell in row
    )
