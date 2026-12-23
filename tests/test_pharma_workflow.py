from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from astrbot.dashboard.api.pharma_translator import WorkflowActionRequest
from astrbot.dashboard.services.pharma_translator_service import (
    CONTENT_IMAGE_SIZES,
    FINAL_APPROVAL_CHECKLIST,
    PERFORMANCE_PLATFORMS,
    PharmaTranslatorError,
    PharmaTranslatorService,
)


def _final_payload(**overrides):
    payload = {
        "signer_name": "王总监",
        "signer_title": "品牌总监",
        "checklist": list(FINAL_APPROVAL_CHECKLIST),
        "duration_minutes": 45,
        "business_goal_note": "达成首轮种草目标",
        "publish_authorization": {"authorized": True, "channels": ["小红书"]},
    }
    payload.update(overrides)
    return payload


LEAFLET_TEXT = """
OTC
【药品名称】安神补脑液
【功能主治】生精补髓，益气养血，强脑安神。用于肾精不足、气血两亏所致的头晕、乏力、健忘、失眠。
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


def test_existing_channels_are_grounded_in_confirmed_leaflet_text(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    leaflet_text = "销售渠道包括医院、药店，京东旗舰店同步销售。"
    fields = [
        {
            "field_code": "drug_name",
            "label": "药品名称",
            "value": "康华黑豆馏油软膏",
            "source_text": "康华黑豆馏油软膏",
            "source_type": "document_extracted",
            "confirmed": True,
        }
    ]
    data = {
        "filename": "康华说明书.pdf",
        "fields": fields,
        "pages": [
            {
                "page_no": 3,
                "start_offset": 0,
                "end_offset": len(leaflet_text),
                "text": leaflet_text,
            }
        ],
        "dimensions": service._build_dimensions(fields),
    }

    service._apply_channel_analysis(data)

    channels = next(
        row for row in data["dimensions"] if row["dimension_id"] == "channels"
    )
    assert [item["text"] for item in channels["items"]] == [
        "医院",
        "药店",
        "药品零售商",
    ]
    assert all(item["source_field"] == "leaflet" for item in channels["items"])
    assert all(item["source_label"] == "康华说明书.pdf" for item in channels["items"])
    assert all(item["page_no"] == 3 for item in channels["items"])


async def _new_project(
    service: PharmaTranslatorService, text: str = LEAFLET_TEXT
) -> dict:
    return await service.analyze(
        username="workflow-user",
        product_name="",
        product_type="自动识别",
        filename="leaflet.png",
        content=_png_bytes(),
        manual_text=text,
    )


def _confirm_all_fields(project: dict) -> list[dict]:
    fields = []
    for field in project["fields"]:
        fields.append({**field, "confirmed": bool(field["value"])})
    return fields


def _workflow_action(
    service: PharmaTranslatorService,
    project: dict,
    action: str,
    data: dict | None = None,
    comment: str = "",
) -> dict:
    return service.workflow_action(
        username="workflow-user",
        project_id=project["project_id"],
        action=action,
        payload=data or {},
        comment=comment,
    )


@pytest.mark.asyncio
async def test_confirm_profile_retains_leaflet_channel_dimensions(
    tmp_path: Path,
):
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(
        service,
        LEAFLET_TEXT + "\n现有销售渠道：医院、药店及京东旗舰店。",
    )
    project = _workflow_action(
        service,
        project,
        "confirm_profile",
        {"fields": _confirm_all_fields(project)},
    )

    channels = next(
        row for row in project["dimensions"] if row["dimension_id"] == "channels"
    )
    assert [item["text"] for item in channels["items"]] == [
        "医院",
        "药店",
        "药品零售商",
    ]
    assert all(item["confirmed"] for item in channels["items"])


def _compliance_payload(project: dict, decision: str = "keep") -> dict:
    """合规部签字：逐条批注所有 ⚠️谨慎/🟢替换项。"""
    reviews = {
        risk["risk_id"]: {"decision": decision, "note": "合规部已逐条复核"}
        for risk in project["compliance"]["risks"]
        if risk["level"] in {"caution", "replace"}
    }
    return {
        "signer_name": "张合规",
        "signer_title": "合规部经理",
        "citation_covered": True,
        "reviews": reviews,
    }


LITERATURE_SIGNOFF = {
    "signer_name": "李医学",
    "signer_title": "医学部经理",
    "checklist": {
        "claims_complete": True,
        "matches_valid": True,
        "levels_accurate": True,
        "redlines_complete": True,
    },
}


async def _new_evidence_project(service, text=LEAFLET_TEXT):
    # Two independent files, including a positive audience statement.
    return await service.analyze(
        username="workflow-user",
        product_name="",
        product_type="自动识别",
        filename="evidence-test.pdf",
        content=_pdf_bytes(text + "\n【适宜人群】成年人。"),
    )


async def _pass_literature(service: PharmaTranslatorService, project: dict) -> dict:
    """完成第 3 步文献验证：执行匹配并接受全部有证据的卖点。"""
    if project["filename"] == "evidence-test.pdf":
        await service.add_literature(
            username="workflow-user",
            project_id=project["project_id"],
            files=[
                (
                    "原始研究.docx",
                    _docx_bytes(
                        "研究对象为成年人。用于肾精不足、气血两亏所致的头晕、乏力、健忘、失眠。"
                    ),
                )
            ],
            doc_kind="clinical",
        )
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    claims = [
        {
            **claim,
            "accepted": not claim.get("restrictive_audience")
            and claim["evidence_level"] in {"strong", "weak"}
            and bool(claim["citations"]),
        }
        for claim in project["literature_claims"]
    ]
    return _workflow_action(
        service,
        project,
        "confirm_literature",
        {"claims": claims, "signoff": LITERATURE_SIGNOFF},
    )


COMPETITOR_SAMPLES = [
    {
        "platform": "douyin",
        "kind": "post",
        "channel": "search",
        "keyword": "失眠",
        "title": "熬夜失眠怎么办",
        "text": "天天熬夜加班，晚上躺床上两小时都睡不着，第二天头晕乏力",
        "likes": 5200,
        "comments": 310,
        "price": None,
        "url": "https://www.douyin.com/video/1",
    },
    {
        "platform": "xiaohongshu",
        "kind": "post",
        "channel": "search",
        "keyword": "补脑",
        "title": "考研党补脑好物",
        "text": "考研复习记忆力下降，配料表里有人参，成分党放心入",
        "likes": 880,
        "comments": 42,
        "price": 39.9,
        "url": "https://www.xiaohongshu.com/explore/2",
    },
    {
        "platform": "douyin",
        "kind": "comment",
        "channel": "comment",
        "keyword": "失眠",
        "title": "",
        "text": "吃了一周还是半夜醒来，健忘越来越严重了",
        "likes": 1200,
        "comments": 0,
        "price": 59.0,
        "url": "https://www.douyin.com/video/1",
    },
]


def _competitor_analysis_output() -> dict:
    return {
        "formula_templates": [
            {
                "platform": "douyin",
                "opening": "痛点提问",
                "middle": "场景共鸣",
                "ending": "引导评论",
                "item_ids": ["c001", "c999"],
            }
        ],
        "trust_anchors": [
            {
                "type": "ingredient",
                "label": "成分党背书",
                "item_ids": ["c002"],
                "suggestion": "展示批准文号与成分",
            },
            {"type": "user", "label": "无引用应丢弃", "item_ids": ["c404"]},
        ],
        "gap_map": [
            {
                "scene": "更年期睡眠",
                "opportunity": "样本中无竞品覆盖",
                "entry_angle": "更年期夜醒",
                "suggested_priority": "P0",
                "item_ids": [],
            },
            {"scene": "", "opportunity": "缺场景应丢弃"},
        ],
        "user_voices": [
            {"item_id": "c003", "pain_point": "夜醒", "quote": "半夜醒来"},
            {"item_id": "c003", "pain_point": "编造", "quote": "完全治好了失眠"},
        ],
        "platform_strategy": [
            {
                "platform": "douyin",
                "tone": "口语化",
                "strategy": "痛点短视频",
                "item_ids": ["c001"],
            }
        ],
    }


async def _pass_competitor(
    service: PharmaTranslatorService, project: dict, monkeypatch
) -> dict:
    """完成第 4 步竞品扫描并选择有来源支持的缺口。"""
    from astrbot.dashboard.services import pharma_competitor

    feedback = [
        "晚上在床上睡不着，担心明早开会",
        "午休在办公室睡不着，下午没精神",
        "出差住酒店睡不着，害怕误车",
        "备考复习后在床上睡不着，担心明天学习",
        "聚会回家睡不着，明早还要出门",
        "早上起床还惦记昨晚睡不着，怕工作分心",
        "换季时半夜醒来睡不着，第二天安排怎么办",
        "跑步回来还是睡不着，不知道如何安排休息",
        "失眠买药前想核对规格，商品页怎么写的",
        "失眠怎么用药，用量看不明白",
        "睡不着用药前担心副作用，会有刺激吗",
    ]

    async def fake_tikhub(platforms, keywords, per_keyword=20):
        return [
            *map(dict, COMPETITOR_SAMPLES),
            *[
                {**COMPETITOR_SAMPLES[-1], "text": text, "likes": 900 - index}
                for index, text in enumerate(feedback)
            ],
        ], []

    monkeypatch.setattr(pharma_competitor, "collect_tikhub", fake_tikhub)
    project = await service.scan_competitors(
        "workflow-user",
        project["project_id"],
        mode="deep",
        platforms=["douyin", "xiaohongshu"],
        keywords=["失眠"],
    )
    previous = service.core_lifecycle
    model = _competitor_analysis_output()
    model["gap_map"][0].update(
        scene="失眠对次日安排的影响",
        evidence=feedback[0],
        item_ids=["c001", "c004", "c005", "c006"],
    )
    _attach_models(service, [_JsonChatProvider(model)])
    try:
        project = await service.analyze_competitors(
            "workflow-user", project["project_id"]
        )
    finally:
        service.core_lifecycle = previous
    gaps = [
        {"gap_id": gap["gap_id"], "selected": True, "priority": "P0"}
        for gap in project["competitor"]["analysis"]["gap_map"]
    ]
    project = _workflow_action(service, project, "confirm_competitor", {"gaps": gaps})
    # 竞品确认后进入独立的第 5 步场景生成。测试工作流继续向合规步骤推进时，
    # 先生成候选并确认默认的 3 个重点场景。
    project = service.generate_scene_candidates("workflow-user", project["project_id"])
    scenes = project["scenes"]
    project = _workflow_action(
        service,
        project,
        "confirm_scenes",
        {
            "scenes": [
                {
                    "scene_id": scene["scene_id"],
                    "selected": index < 3,
                    "priority": scene.get("priority") or ("P0" if index < 3 else "P1"),
                }
                for index, scene in enumerate(scenes)
            ]
        },
    )
    return project


def _compliance_filter_payload(project: dict, decision: str = "keep") -> dict:
    """Step 6 合规部确认：逐条复核 + 存量处置执行 + 广审排期。"""
    state = project["compliance_filter"]
    return {
        "signer_name": "张合规",
        "signer_title": "合规部经理",
        "reviews": {
            risk["risk_id"]: {"decision": decision, "note": "合规部已逐条复核"}
            for risk in state["risks"]
            if risk["level"] in {"caution", "replace"}
        },
        "disposals": {
            item["disposal_id"]: {"status": "done", "note": "已联系渠道"}
            for item in state["disposals"]
        },
        "ad_review_schedule": {"apply_date": "2026-12-01"},
    }


async def _pass_compliance_filter(
    service: PharmaTranslatorService, project: dict, inventory: list | None = None
) -> dict:
    project = await service.run_compliance_filter(
        username="workflow-user",
        project_id=project["project_id"],
        ai_search=False,
        inventory=inventory,
    )
    return _workflow_action(
        service,
        project,
        "confirm_compliance_filter",
        _compliance_filter_payload(project),
    )


@pytest.mark.asyncio
async def test_seven_step_workflow_generates_traceable_approved_delivery(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _new_evidence_project(service)
    assert project["workflow"]["current_step"] == 1
    assert project["dimensions"] == []

    project = _workflow_action(
        service,
        project,
        "confirm_profile",
        {"fields": _confirm_all_fields(project)},
    )
    assert project["workflow"]["current_step"] == 3
    assert {item["dimension_id"] for item in project["dimensions"]} == {
        "ingredients",
        "efficacy",
        "audience",
        "endorsement",
        "channels",
        "brand_product",
    }
    assert {item["source_field"] for item in project["safety_constraints"]} == {
        "dosage",
        "adverse_reactions",
    }

    assert project["literature_claims"]
    assert project["scenes"] == []

    project = await _pass_literature(service, project)
    assert project["workflow"]["current_step"] == 4
    assert project["scenes"] == []
    assert project["claims"]
    assert all(
        claim["evidence_level"] in {"strong", "weak"} for claim in project["claims"]
    )

    project = await _pass_competitor(service, project, monkeypatch)
    assert project["workflow"]["current_step"] == 6
    assert 8 <= len(project["scenes"]) <= 12
    assert sum(bool(scene.get("selected")) for scene in project["scenes"]) == 3
    for scene in project["scenes"]:
        if scene["generation_mode"] == "competitor_analysis":
            assert scene["source_item_ids"] and not scene["user_voices"]
        else:
            assert len(scene["user_voices"]) == 6
    analysis = project["competitor"]["analysis"]
    assert [gap["priority"] for gap in analysis["gap_map"]] == ["P0"]
    assert analysis["formula_templates"][0]["item_ids"] == ["c001"]
    assert [anchor["label"] for anchor in analysis["trust_anchors"]] == ["成分党背书"]
    quotes = [voice["quote"] for voice in analysis["user_voices"]]
    assert "半夜醒来" in quotes and "完全治好了失眠" not in quotes
    assert analysis["price_bands"]["count"] == 0

    assert project["workflow"]["current_step"] == 6
    project = await _pass_compliance_filter(service, project)
    assert project["compliance_filter"]["status"] == "confirmed"
    assert project["compliance_filter"]["record"]["kb_version"]
    assert project["workflow"]["current_step"] == 9
    assert project["approvals"]["medical"]["operator"] == "workflow-user"

    project = _workflow_action(
        service,
        project,
        "generate_contents",
        {"platforms": ["公众号"], "count": 2, "tone": "专业克制"},
    )
    assert len(project["contents"]) == 2
    assert project["compliance"]["status"] == "clear"
    valid_claims = {
        claim["claim_id"] for claim in project["claims"] if claim["medical_confirmed"]
    }
    assert all(
        set(content["claim_ids"]) <= valid_claims for content in project["contents"]
    )

    project = _workflow_action(service, project, "market_confirm")
    project = _workflow_action(
        service, project, "compliance_confirm", _compliance_payload(project)
    )
    record = project["approvals"]["compliance"]["record"]
    assert record["kb_version"] == project["compliance"]["kb_version"]
    assert record["retrieval_date"]
    assert record["signer_name"] == "张合规"
    project = _workflow_action(service, project, "final_approve", _final_payload())
    assert project["workflow"]["status"] == "approved"
    assert project["status"] == "approved"
    assert len(project["version_history"]) == 15
    filename, delivery = service.export_delivery_json(
        "workflow-user", project["project_id"]
    )
    assert filename.endswith("_内容交付包.json")
    assert b'"contents"' in delivery
    project_dir = service._project_dir("workflow-user", project["project_id"])
    assert len(list((project_dir / "versions").glob("*.json"))) == 15


async def _reach_content_step(service, monkeypatch, text: str = LEAFLET_TEXT) -> dict:
    project = await _new_evidence_project(service, text)
    project = _workflow_action(
        service, project, "confirm_profile", {"fields": _confirm_all_fields(project)}
    )
    project = await _pass_literature(service, project)
    project = await _pass_competitor(service, project, monkeypatch)
    project = await _pass_compliance_filter(service, project)
    assert project["workflow"]["current_step"] == 9
    return project


@pytest.mark.asyncio
async def test_content_generation_ignores_historical_scenes(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _reach_content_step(service, monkeypatch)
    historical = json.loads(json.dumps(project, ensure_ascii=False))
    historical["scenes"] = [
        {
            "scene_id": "history-only",
            "scene_no": "S99",
            "name": "历史剧情不能成为内容依据",
            "selected": True,
            "status": "confirmed",
            "content_plan": {"seed_content": "历史剧情不能成为内容依据"},
        }
    ]
    historical["legacy_scenes"] = [{"name": "更早的历史剧情"}]

    inputs = service._content_batch_inputs(project, ["小红书图文"])
    historical_inputs = service._content_batch_inputs(historical, ["小红书图文"])
    assert inputs["scene_inputs"]
    assert historical_inputs["scene_inputs"] == []
    assert "scenes" not in inputs and "scene_by_no" not in inputs
    model_input = json.loads(inputs["prompt"])
    historical_model_input = json.loads(historical_inputs["prompt"])
    assert "scenes" not in model_input
    assert "selected_scenes" in model_input
    assert "selected_scenes" not in historical_model_input
    assert model_input["verified_claims"]
    assert "历史剧情" not in inputs["prompt"]

    generated = service._generate_contents(
        project, platforms=["公众号"], count=2, tone="专业克制"
    )
    from_history = service._generate_contents(
        historical, platforms=["公众号"], count=2, tone="专业克制"
    )
    selected = {row["scene_id"]: row for row in project["scenes"] if row["selected"]}
    assert all(row["scene_id"] in selected for row in generated)
    for row in generated:
        scene = selected[row["scene_id"]]
        assert scene["core_pain"] in row["body"]
        assert set(row["claim_ids"]) <= set(scene["translation_source"])
    assert all("历史剧情" not in row["body"] for row in from_history)
    assert all(
        not {"scene_id", "scene_no", "content_plan"}.intersection(row)
        for row in from_history
    )


def test_content_samples_use_topics_and_gaps_while_ignoring_historical_scene_numbers():
    rows = [
        {"content_id": "a", "topic_group": "主题甲", "scene_no": "S1"},
        {"content_id": "duplicate-topic", "topic_group": "主题甲", "scene_no": "S2"},
        {"content_id": "b", "topic_group": "主题乙", "scene_no": "S1"},
        {"content_id": "c", "gap_id": "G3", "scene_no": "S1"},
    ]
    historical = {
        "contents": [
            {"batch_role": "full", "channel": "小红书图文", **row} for row in rows
        ]
    }
    current = json.loads(json.dumps(historical, ensure_ascii=False))
    for row in current["contents"]:
        row.pop("scene_no")

    PharmaTranslatorService._mark_content_samples(historical)
    PharmaTranslatorService._mark_content_samples(current)

    def sample_ids(data):
        return [
            row["content_id"]
            for row in sorted(
                data["contents"], key=lambda item: item.get("sample_no", 99)
            )
            if row.get("sample_no")
        ]

    assert sample_ids(historical) == sample_ids(current) == ["a", "b", "c"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "platforms",
    [
        ["公众号", "小红书"],
        [
            "小红书图文",
            "小红书口播",
            "抖音短视频",
            "视频号",
            "公众号",
            "知乎",
            "医生端",
            "患者教育",
        ],
        ["自定义渠道甲", "自定义渠道乙"],
    ],
)
async def test_content_generation_covers_requested_platforms_without_duplicate_copy(
    tmp_path: Path, monkeypatch, platforms
):
    service = PharmaTranslatorService(tmp_path)
    project = await _reach_content_step(service, monkeypatch)

    contents = service._generate_contents(
        project, platforms=platforms, count=2, tone="专业克制"
    )

    assert {row["platform"] for row in contents} == set(platforms)
    assert all(row["title"] and row["body"] for row in contents)
    assert len({row["title"] for row in contents}) == len(contents)
    assert len({row["body"] for row in contents}) == len(contents)
    valid_claims = {
        row["claim_id"] for row in project["claims"] if row["medical_confirmed"]
    }
    assert all(set(row["claim_ids"]) <= valid_claims for row in contents)


def _content_batch_output(
    claim_no: str, scene_no: str, *, with_unverified: bool = True
) -> dict:
    return {
        "topic_matrix": [
            {
                "group": scene_no,
                "scene_no": scene_no,
                "group_name": "失眠场景",
                "topics": [
                    {
                        "title": f"选题{index}",
                        "channel": "小红书图文" if index % 2 else "不存在渠道",
                        "claim_nos": [claim_no, "F99"],
                        "publish_time": "周三 21:00",
                    }
                    for index in range(1, 4)
                ],
            },
            {
                "group": "缺口截流",
                "topics": [{"title": "选题4", "channel": "抖音短视频", "scene_no": scene_no, "claim_nos": [claim_no]}],
            },
        ],
        "platform_plan": [
            {
                "platform": "小红书",
                "form": "图文笔记",
                "monthly_count": "20条",
                "note": "主战场",
            }
        ],
        "comment_replies": [
            {"q": "在哪里买？", "a": "请向正规渠道核实。"},
            {"q": "什么时候用？", "a": "请核对用法用量并咨询药师。"},
            {"q": "怎么区分？", "a": "先对照产品名称和说明书。"},
            {"q": "多少钱？", "a": "请按包装规格查询实际售价。"},
            {"q": "适合我吗？", "a": "需要结合个人情况向医师确认。"},
        ],
        "items": [
            {
                "scene_no": scene_no,
                "title": "加班后睡不着的第N天",
                "title_options": ["备选1", "备选2", "备选3"],
                "body": "场景描述。效果因个体差异而不同，请仔细阅读说明书并在医师或药师指导下使用。",
                "hashtags": ["睡眠"],
                "claim_nos": [claim_no],
                "publish_time": {"slot": "周三 21:00", "reason": "睡前活跃"},
                "assets": ["图1 夜晚书桌"],
                "faq": [{"q": f"Q{index}", "a": "请咨询药师"} for index in range(3)],
                "ad_review_tips": ["避免疗效承诺"],
            },
            {"title": "无卖点", "body": "x", "claim_nos": []},
            *(
                [
                    {
                        "scene_no": scene_no,
                        "title": "风险话术",
                        "body": "根治失眠。效果因个体差异而不同，请仔细阅读说明书并在医师或药师指导下使用。",
                        "claim_nos": [claim_no],
                    },
                    {
                        "scene_no": scene_no,
                        "title": "未验证卖点",
                        "body": "据说三天见效。效果因个体差异而不同，请仔细阅读说明书并在医师或药师指导下使用。",
                        "claim_nos": ["F99"],
                    },
                ]
                if with_unverified
                else []
            ),
        ],
    }


@pytest.mark.asyncio
async def test_content_batch_uses_confirmed_scene_copy_and_rejects_excluded_scenes(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _reach_content_step(service, monkeypatch)
    state = project["compliance_filter"]
    samples = [row for row in state["samples"] if row.get("source") == "scene"]
    reviewed = samples[0]
    scene = next(row for row in project["scenes"] if row["scene_id"] == reviewed["scene_id"])
    scene["seeding_content"] = {"body": "签字后篡改的正文"}
    scene["talk_tracks"] = [{"text": "签字后篡改的话术"}]
    inputs = service._content_batch_inputs(project, ["小红书视频"])
    current = next(row for row in inputs["scene_inputs"] if row["scene_id"] == scene["scene_id"])
    assert current["seeding_content"]["body"] == reviewed["body"]
    assert current["talk_tracks"] == reviewed["talk_tracks"]
    assert "签字后篡改" not in inputs["prompt"]
    assert set(current["claim_nos"]) <= {row["claim_no"] for row in reviewed["verified_claims"]}
    for sample in samples:
        sample["label"] = "blocked"
    with pytest.raises(PharmaTranslatorError, match="没有可用的合规场景"):
        service._content_batch_inputs(project, ["小红书视频"])
    state["excluded_scene_ids"] = [row["scene_id"] for row in samples]
    with pytest.raises(PharmaTranslatorError, match="没有可用的合规场景"):
        service._content_batch_inputs(project, ["小红书视频"])


@pytest.mark.asyncio
async def test_small_batch_respects_channel_counts_and_drops_unrequested_outputs(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _reach_content_step(service, monkeypatch)
    selected = next(row for row in project["scenes"] if row.get("selected"))
    claim_no = selected["linked_claims"][0]["claim_no"]
    scene_no = selected["scene_no"]
    channels = ["小红书视频", "小红书图文", "视频号"]
    expected = {"小红书图文": 2, "小红书视频": 2, "视频号": 1}
    output = _content_batch_output(claim_no, scene_no)
    output["topic_matrix"][0]["topics"] = [
        {"title": f"{name}角度{index}", "channel": name, "claim_nos": [claim_no]}
        for name in channels for index in range(3)
    ]
    output["platform_plan"].append({"platform": "朋友圈", "form": "生活记录"})

    class ChannelProvider(_JsonChatProvider):
        async def text_chat(self, **kwargs):
            reply = await super().text_chat(**kwargs)
            for name in channels:
                if f"只生成「{name}」" in kwargs["system_prompt"]:
                    items = [
                        {
                            "title": f"{name}生活场景{index}",
                            "body": f"围绕{name}场景{index}，请先咨询药师。",
                            "scene_no": scene_no,
                            "channel": name,
                            "claim_nos": [claim_no],
                        }
                        for index in range(3)
                    ]
                    items.insert(0, {**items[0], "channel": "朋友圈", "title": "不应入选"})
                    items.insert(2, items[1])
                    # 仅改变序号的稿件不能填满配额，应继续选取真正不同的候选。
                    items.append({
                        **items[1],
                        "title": f"{name}另一选题",
                        "body": {
                            "小红书图文": "出门前要带哪一盒？先把包装上的名称和规格一起记下来。",
                            "小红书视频": "家人只发来了半张照片，看不到完整药名怎么办？",
                            "视频号": "到了药房才发现没带包装，哪些信息可以回家再核实？",
                        }[name],
                    })
                    reply.completion_text = json.dumps({"items": items}, ensure_ascii=False)
            return reply

    provider = ChannelProvider(output)
    _attach_models(service, [provider])
    args = ("workflow-user", project["project_id"])
    for invalid, total in [([], 5), (channels, 2), (channels, 51), (channels, 3.5), (["评论区预埋"], 2)]:
        with pytest.raises(PharmaTranslatorError):
            await service.generate_content_batch(*args, channels=invalid, total=total)
    assert not provider.calls

    result = await service.generate_content_batch(*args, channels=channels, total=5)
    batch = result["content_batch"]
    assert batch["total"] == batch["content_count"] == len(result["contents"]) == 5
    assert batch["channels"] == channels
    assert {row["channel"]: row["generated"] for row in batch["channel_stats"]} == expected
    assert all(row["quota"] == row["generated"] for row in batch["channel_stats"])
    assert all(row["platform"] != "朋友圈" for row in batch["platform_plan"])
    assert not batch["comment_replies"]
    assert all(
        row["title"] != "不应入选"
        and not row["title"].endswith(("生活场景1", "生活场景2"))
        and row["compliance_label"]
        for row in result["contents"]
    )
    topics = [topic["channel"] for group in batch["topic_matrix"] for topic in group["topics"]]
    assert {channel: topics.count(channel) for channel in set(topics)} == expected
    for call in provider.calls:
        sent = json.loads(call["prompt"])
        assert {row["channel"]: row["quota"] for row in sent["channels"]} == expected

    provider.output["topic_matrix"][0]["topics"][0]["channel"] = "评论区预埋"
    replies = await service.generate_content_batch(*args, channels=["评论区预埋"], total=1)
    assert [item["batch_role"] for item in replies["contents"]] == ["comment_replies"]
    assert replies["content_batch"]["topic_count"] == 1


@pytest.mark.asyncio
async def test_content_batch_generates_matrix_samples_and_dual_signoff(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _reach_content_step(service, monkeypatch)
    selected_scene = next(scene for scene in project["scenes"] if scene.get("selected"))
    claim_no = selected_scene["linked_claims"][0]["claim_no"]

    class PlatformProvider(_JsonChatProvider):
        async def text_chat(self, **kwargs):
            reply = await super().text_chat(**kwargs)
            if "只生成「抖音短视频」" in kwargs["system_prompt"]:
                channel_result = json.loads(reply.completion_text)
                for item in channel_result["items"]:
                    item["title"] = "夜班日记 · " + item["title"]
                    item["body"] = "镜头回到工位。" + item["body"]
                reply.completion_text = json.dumps(channel_result, ensure_ascii=False)
            return reply

    provider = PlatformProvider(_content_batch_output(claim_no, selected_scene["scene_no"]))
    _attach_models(service, [provider])

    project = await service.generate_content_batch(
        "workflow-user",
        project["project_id"],
        channels=["小红书图文", "抖音短视频", "评论区预埋", "无效"],
        total=31,
    )
    assert len(provider.calls) == 10  # 选题矩阵 1 + 小红书图文 5 批 + 抖音 4 批
    batch = project["content_batch"]
    assert batch["channels"] == ["小红书图文", "抖音短视频", "评论区预埋"]
    assert {row["channel"]: row["quota"] for row in batch["channel_stats"]} == {
        "小红书图文": 15,
        "抖音短视频": 15,
        "评论区预埋": 1,
    }
    topics = [topic for group in batch["topic_matrix"] for topic in group["topics"]]
    assert [topic["no"] for topic in topics] == [1, 2, 3, 4]
    assert all(topic["claim_nos"] in ([claim_no], []) for topic in topics)
    assert topics[1]["channel"] == "小红书图文"
    assert len(batch["comment_replies"]) == 5
    assert all(
        content["scene_id"] == selected_scene["scene_id"]
        for content in project["contents"] if content["batch_role"] == "full"
    )
    roles = [content["batch_role"] for content in project["contents"]]
    assert roles == ["full"] * 4 + ["comment_replies"]
    assert batch["content_count"] == 5
    assert "根治失眠" not in json.dumps(project["contents"], ensure_ascii=False)
    assert "根治失眠" not in json.dumps(batch, ensure_ascii=False)
    assert len([row for row in project["copy_filter_log"] if row["original"] == "根治失眠。"]) == 2
    first = project["contents"][0]
    assert first["channel"] == "小红书图文" and len(first["faq"]) == 3
    assert first["publish_time"]["slot"] == "周三 21:00"
    assert first["claim_nos"] == [claim_no]
    assert "配图建议不足 6 张" in first["quality_issues"]
    douyin = [c for c in project["contents"] if c["channel"] == "抖音短视频"]
    assert any("钩子" in issue for issue in douyin[0]["quality_issues"])
    unverified = [c for c in project["contents"] if c.get("unverified_claim_refs")]
    # 未知卖点引用直接淘汰，仍要拦截使用了有效编号的违规话术。
    assert not unverified
    assert all("未验证卖点" not in c["title"] for c in project["contents"])
    assert any(
        risk["rule_id"] == "rule_cure_001" for risk in project["compliance"]["risks"]
    )
    assert project["compliance"]["status"] == "blocked"
    assert all(content.get("compliance_label") for content in project["contents"])
    assert project["workflow"]["current_step"] == 9

    with pytest.raises(PharmaTranslatorError, match="批注"):
        await service.rework_content_channel(
            "workflow-user",
            project["project_id"],
            channel="抖音短视频",
            reason="unverified_claim",
            comment="",
        )
    with pytest.raises(PharmaTranslatorError, match="返工渠道"):
        await service.rework_content_channel(
            "workflow-user",
            project["project_id"],
            channel="公众号",
            reason="tone_mismatch",
            comment="x",
        )
    provider.output = _content_batch_output(
        claim_no, selected_scene["scene_no"], with_unverified=False
    )
    provider.output["items"][0]["body"] += "保证见效。"
    for channel in ("小红书图文", "抖音短视频"):
        project = await service.rework_content_channel(
            "workflow-user",
            project["project_id"],
            channel=channel,
            reason="unverified_claim",
            comment="删除违规的根治承诺",
        )
    assert [edit["original"] for edit in project["copy_filter_log"]] == ["保证见效。"] * 2
    reworks = project["content_batch"]["reworks"]
    assert [(row["channel"], row["replaced"], row["generated"]) for row in reworks] == [
        ("小红书图文", 2, 1),
        ("抖音短视频", 2, 1),
    ]
    assert [c["channel"] for c in project["contents"]] == [
        "小红书图文",
        "抖音短视频",
        "评论区预埋",
    ]
    assert not any(c.get("unverified_claim_refs") for c in project["contents"])
    assert project["compliance"]["status"] != "blocked"

    with pytest.raises(PharmaTranslatorError, match="确认清单"):
        _workflow_action(service, project, "market_confirm", {"checklist": ["tone"]})
    project = _workflow_action(
        service,
        project,
        "market_confirm",
        {"checklist": ["topics", "tone", "labels", "comment_replies", "claims"]},
    )
    assert project["approvals"]["market"]["checklist"] == [
        "topics",
        "tone",
        "labels",
        "comment_replies",
        "claims",
    ]
    project = _workflow_action(
        service, project, "compliance_confirm", _compliance_payload(project)
    )
    assert project["approvals"]["compliance"]["record"]["signer_name"] == "张合规"

    for bad, pattern in (
        (_final_payload(signer_name="李助理代签"), "代签"),
        (_final_payload(signer_title="市场专员"), "品牌总监或业务负责人"),
        (_final_payload(checklist=["completeness"]), "终审确认清单"),
        (_final_payload(publish_authorization={"authorized": False}), "授权发布"),
    ):
        with pytest.raises(PharmaTranslatorError, match=pattern):
            _workflow_action(service, project, "final_approve", bad)
    chain = project["audit_chain"]
    assert [row["step"] for row in chain] == [1, 2, 3, 4, 5, 6, 7]
    assert chain[3].get("removed") is not True
    assert chain[4].get("removed") is not True
    assert all(
        row["status"] == "confirmed" for row in chain[:6] if not row.get("removed")
    )
    assert chain[6]["status"] != "confirmed"

    project = _workflow_action(service, project, "final_approve", _final_payload())
    final = project["approvals"]["final"]["record"]
    assert final["signer_name"] == "王总监"
    assert final["publish_authorization"]["authorized"] is True
    assert final["audit_chain"][3].get("removed") is not True
    assert final["audit_chain"][4].get("removed") is not True
    assert all(
        row["status"] == "confirmed"
        for row in final["audit_chain"]
        if not row.get("removed")
    )
    assert project["audit_chain"][6]["status"] == "confirmed"

    _, delivery = service.export_delivery_json("workflow-user", project["project_id"])
    delivery_json = json.loads(delivery)
    assert "copy_filter_log" not in delivery_json
    assert "保证见效。" not in delivery.decode("utf-8")
    package = delivery_json["final_package"]
    assert set(package["contents_by_channel"]) == {
        "小红书图文",
        "抖音短视频",
        "评论区预埋",
    }
    assert len(package["checklist"]) == 5
    assert package["signatures"]["market"] and package["signatures"]["compliance"]
    assert len(package["reworks"]) == 2
    assert len(delivery_json["seven_step_audit_chain"]) == 7
    assert delivery_json["final_authorization"]["signer_name"] == "王总监"

    filename, report = service.export_approval_report_markdown(
        "workflow-user", project["project_id"]
    )
    text = report.decode("utf-8")
    assert filename.endswith("_全流程报告.md")
    for heading in ("7.1 七步确认留痕表", "7.2 导出物清单", "7.3 复用机制", "Step 7"):
        assert heading in text
    for step_no in range(1, 8):
        assert f"## Step {step_no} " in text
    assert "用户上传 / 选择 / 输入" in text and "AI 生成内容" in text

    filename, full = service.export_full_report_json(
        "workflow-user", project["project_id"]
    )
    assert filename.endswith("_全流程报告.json")
    full_json = json.loads(full)
    assert [step["step_no"] for step in full_json["steps"]] == list(range(1, 8))
    assert full_json["steps"][6]["documents"]
    assert all("publish_status" in row for row in full_json["contents"])
    assert len(full_json["audit_chain"]) == 7

    import openpyxl

    filename, workbook = service.export_approval_excel(
        "workflow-user", project["project_id"]
    )
    assert filename.endswith("_审批包.xlsx")
    sheets = openpyxl.load_workbook(io.BytesIO(workbook)).sheetnames
    assert "七步确认留痕表" in sheets and "卖点-文献三联表" in sheets
    assert {"全流程明细", "配图清单", "链接汇总"} <= set(sheets)
    filename, bitable = service.export_feishu_bitable(
        "workflow-user", project["project_id"]
    )
    assert filename.endswith("_多维表格.xlsx")
    book = openpyxl.load_workbook(io.BytesIO(bitable))
    header = [cell.value for cell in book[book.sheetnames[0]][1]]
    assert any("发布状态" in str(value) for value in header)

    reuse = service.sku_reuse_status("workflow-user", project["project_id"])
    assert reuse["available"] is True and reuse["reusable_steps"] == [1, 2, 3, 4, 5]

    content_id = project["contents"][0]["content_id"]
    with pytest.raises(PharmaTranslatorError, match="发布状态无效"):
        service.update_publish_status(
            username="workflow-user",
            project_id=project["project_id"],
            updates=[{"content_id": content_id, "publish_status": "bogus"}],
        )
    project = service.update_publish_status(
        username="workflow-user",
        project_id=project["project_id"],
        updates=[
            {
                "content_id": content_id,
                "publish_status": "published",
                "publish_url": "https://www.xiaohongshu.com/explore/1",
            }
        ],
    )
    published = next(c for c in project["contents"] if c["content_id"] == content_id)
    assert published["publish_status"] == "published" and published["published_at"]

    platform = next(iter(PERFORMANCE_PLATFORMS))
    project = service.record_performance(
        username="workflow-user",
        project_id=project["project_id"],
        platform=platform,
        records=[
            {
                "content_id": content_id,
                "impressions": 1000,
                "likes": 200,
                "collects": 100,
            }
        ],
    )
    assert project["performance"]["records"][0]["is_hit"] is True
    hits = service.list_content_hits("workflow-user")
    assert hits and hits[0]["content_id"] == content_id
    assert (
        service._top_performers(
            "workflow-user",
            service._read_owned_project("workflow-user", project["project_id"]),
        )[0]["title"]
        == published["title"]
    )

    with pytest.raises(PharmaTranslatorError, match="返工原因无效"):
        _workflow_action(
            service, project, "rework", {"target_step": 9, "reason": "x"}, "复盘"
        )
    project = _workflow_action(
        service,
        project,
        "rework",
        {"target_step": 9, "reason": "budget_overrun"},
        "预算超限复盘",
    )
    review = project["final_reviews"][-1]
    assert review["reason_text"] == "预算超限" and review["was_approved"] is True
    assert project["workflow"]["status"] != "approved"


@pytest.mark.asyncio
async def test_content_batch_topics_samples_and_matched_images(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _reach_content_step(service, monkeypatch)
    selected_scene = next(scene for scene in project["scenes"] if scene.get("selected"))
    claim_no = selected_scene["linked_claims"][0]["claim_no"]
    output = _content_batch_output(claim_no, selected_scene["scene_no"])
    output["items"][0]["assets"] = ["图1 下午3点工位犯困", "图2 成分表平铺"]
    provider = _JsonChatProvider(output)
    _attach_models(service, [provider])
    project = await service.generate_content_batch(
        "workflow-user", project["project_id"], channels=["小红书图文"], total=30
    )
    samples = sorted(
        (c for c in project["contents"] if c.get("sample_no")),
        key=lambda c: c["sample_no"],
    )
    assert [c["sample_no"] for c in samples] == [1]
    blocked = next(c for c in project["contents"] if c["compliance_label"] == "blocked")
    assert "sample_no" not in blocked
    assert blocked["body"] == blocked["body_with_footnotes"] == ""
    with pytest.raises(PharmaTranslatorError, match="已拦截"):
        await service.generate_content_images(
            "workflow-user", project["project_id"], content_id=blocked["content_id"]
        )
    assert not samples[0].get("unverified_claim_refs")

    with pytest.raises(PharmaTranslatorError, match="至少勾选"):
        service.update_content_topics(
            "workflow-user",
            project["project_id"],
            topics=[{"no": n, "selected": False} for n in range(1, 4)],
        )
    project = service.update_content_topics(
        "workflow-user",
        project["project_id"],
        topics=[
            {"no": 1, "selected": False},
            {"no": 2, "selected": True, "publish_time": "11/12 周四 15:00"},
        ],
    )
    topics = [t for g in project["content_batch"]["topic_matrix"] for t in g["topics"]]
    assert [t["selected"] for t in topics] == [False, True, True]
    assert not project["content_batch"]["comment_replies"]
    assert {c["channel"] for c in project["contents"]} == {"小红书图文"}
    assert all("comment_replies" not in call["system_prompt"] for call in provider.calls)
    assert topics[1]["publish_time"] == "11/12 周四 15:00"
    assert project["content_batch"]["selected_topic_count"] == 2

    monkeypatch.setattr(
        service,
        "_web_search_settings",
        lambda: {
            "content_image_base_url": "http://127.0.0.1:11434/v1/",
            "content_image_model": "x/z-image-turbo",
        },
    )
    prompts: list[tuple[str, str]] = []

    async def fake_image(settings, prompt, size):
        assert settings["base_url"] == "http://127.0.0.1:11434/v1"
        assert settings["api_key"] == ""
        prompts.append((prompt, size))
        buffer = io.BytesIO()
        # 每次返回不同画面，避免被配图去重（dHash）判为重复
        seed = len(prompts)
        image = Image.new("L", (9, 8))
        image.putdata(
            [((x * 7 + y * 13) * seed * 37) % 256 for y in range(8) for x in range(9)]
        )
        image.convert("RGB").save(buffer, format="PNG")
        return buffer.getvalue(), "png"

    monkeypatch.setattr(service, "_request_content_image", fake_image)
    target = next(
        c for c in project["contents"] if c["assets"][:1] == ["图1 下午3点工位犯困"]
    )
    project = await service.generate_content_images(
        "workflow-user", project["project_id"], content_id=target["content_id"]
    )
    content = next(
        c for c in project["contents"] if c["content_id"] == target["content_id"]
    )
    assert [image["index"] for image in content["images"]] == [1, 2]
    assert any("下午3点工位犯困" in prompt for prompt, _ in prompts)
    assert content["images"][0]["asset"] == "图1 下午3点工位犯困"
    assert {size for _, size in prompts} == {"1024x1536"}
    path = service.content_image_file(
        "workflow-user", project["project_id"], content["images"][0]["filename"]
    )
    assert path.is_file()
    assert content["images"][0]["size"] == "1080x1440"
    assert content["images"][0]["aspect"] == "3:4"
    assert path.suffix == ".jpg"
    with Image.open(path) as saved:
        assert saved.size == (1080, 1440)
    with pytest.raises(PharmaTranslatorError, match="配图不存在"):
        service.content_image_file(
            "workflow-user", project["project_id"], "../project.json"
        )

    old_name = content["images"][0]["filename"]
    project = await service.generate_content_images(
        "workflow-user",
        project["project_id"],
        content_id=target["content_id"],
        indexes=[1],
    )
    content = next(
        c for c in project["contents"] if c["content_id"] == target["content_id"]
    )
    assert content["images"][0]["filename"] != old_name
    assert (path.parent / old_name).exists()
    stale_name = content["images"][0]["filename"].rsplit("_", 1)[0] + "_deadbeef.jpg"
    fallback = service.content_image_file(
        "workflow-user", project["project_id"], stale_name
    )
    assert fallback.is_file()
    assert fallback.name == content["images"][0]["filename"]
    assert project["workflow"]["current_step"] == 9

    project_dir, project = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    project["compliance"]["status"] = "clear"
    project["compliance"]["risks"] = []
    service._write_project(project_dir, project)

    project = _workflow_action(
        service,
        project,
        "market_confirm",
        {"checklist": ["topics", "tone", "labels", "comment_replies", "claims"]},
    )
    project = _workflow_action(
        service, project, "compliance_confirm", _compliance_payload(project)
    )
    project = _workflow_action(service, project, "final_approve", _final_payload())
    assert project["workflow"]["status"] == "approved"
    approved_name = content["images"][0]["filename"]

    project = await service.generate_content_images(
        "workflow-user",
        project["project_id"],
        content_id=target["content_id"],
        indexes=[1],
    )
    content = next(
        c for c in project["contents"] if c["content_id"] == target["content_id"]
    )
    assert content["images"][0]["filename"] != approved_name
    assert project["workflow"]["status"] == "active"
    assert project["workflow"]["state"] == "COMPLIANCE_CONFIRMATION"
    assert project["workflow"]["step_status"]["9"] == "in_review"
    assert project["status"] == "rework"
    assert all(
        project["approvals"][role] is None for role in ("market", "compliance", "final")
    )
    assert project["final_reviews"][-1]["reason"] == "content_image_regenerated"
    assert project["final_reviews"][-1]["was_approved"] is True

    project = _workflow_action(service, project, "terminate", comment="停止配图修改")
    with pytest.raises(PharmaTranslatorError, match="已终止"):
        await service.generate_content_images(
            "workflow-user",
            project["project_id"],
            content_id=target["content_id"],
            indexes=[1],
        )


def test_content_model_json_repairs_inner_quotes():
    raw = '说明：\n```json\n{"items":[{"title":"下午3点准时"断电"的人","body":"第一行\n第二行"}]}\n```'
    parsed = PharmaTranslatorService._loads_model_json(raw)
    assert parsed["items"][0]["title"] == '下午3点准时"断电"的人'
    assert parsed["items"][0]["body"] == "第一行\n第二行"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # 元素之间漏逗号
        (
            '{"a":[{"x":1}{"x":2}],"b":"y" "c":"z"}',
            {"a": [{"x": 1}, {"x": 2}], "b": "y", "c": "z"},
        ),
        # 正文英文引号后紧跟英文逗号，导致字符串被提前截断
        ('{"t":"他说"好",然后走了","n":1}', {"t": '他说"好",然后走了', "n": 1}),
        # 尾随逗号
        ('{"a":[1,2,],"b":{"c":1,},}', {"a": [1, 2], "b": {"c": 1}}),
        # 输出被截断
        ('{"a":[{"x":"未写', {"a": [{"x": "未写"}]}),
    ],
)
def test_content_model_json_repairs_common_errors(raw, expected):
    assert PharmaTranslatorService._loads_model_json(raw) == expected


def test_content_batch_provider_prefers_local_or_fast_without_changing_general(
    tmp_path: Path,
):
    service = PharmaTranslatorService(tmp_path)
    current = FakeChatProvider(provider_id="quality-model")
    fast = FakeChatProvider(provider_id="vendor-flash")
    local = FakeChatProvider(
        provider_id="local-model", api_base="http://127.0.0.1:11434/v1"
    )
    image = FakeChatProvider(provider_id="image-turbo")
    _attach_models(service, [current, fast, local, image], current=current)

    assert service._generation_provider()[0] is current
    selected, label = service._content_batch_provider()
    assert selected is local
    assert label == "local-model（openai_chat_completion）"

    _attach_models(service, [current, fast, image], current=current)
    assert service._content_batch_provider()[0] is fast
    _attach_models(service, [current, fast, local], current=fast)
    assert service._content_batch_provider()[0] is fast


@pytest.mark.asyncio
async def test_content_groups_retry_failed_group_once(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    calls = {"n": 0}

    class FlakyProvider:
        async def text_chat(self, **_):
            calls["n"] += 1
            text = "模型开小差了" if calls["n"] == 1 else '{"items":[]}'
            return type("R", (), {"completion_text": text})()

    outcomes = await service._run_content_groups(FlakyProvider(), "p", ["s"])
    assert outcomes == [{"items": []}] and calls["n"] == 2


@pytest.mark.asyncio
async def test_content_groups_retry_only_failures_on_backups_in_order(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)

    class PrimaryProvider:
        provider_config = {"id": "primary", "type": "openai_chat_completion"}

        def __init__(self):
            self.calls: list[str] = []

        async def text_chat(self, **kwargs):
            schema = kwargs["system_prompt"].rsplit("SCHEMA:", 1)[-1]
            self.calls.append(schema)
            if schema in {"one", "three"}:
                raise asyncio.TimeoutError()
            return SimpleNamespace(completion_text=json.dumps({"group": schema}))

    class BackupProvider:
        def __init__(self, provider_id: str):
            self.provider_config = {
                "id": provider_id,
                "type": "openai_chat_completion",
            }
            self.calls: list[str] = []

        async def text_chat(self, **kwargs):
            schema = kwargs["system_prompt"].rsplit("SCHEMA:", 1)[-1]
            self.calls.append(schema)
            return SimpleNamespace(completion_text=json.dumps({"group": schema}))

    primary = PrimaryProvider()
    backup_a = BackupProvider("backup-a")
    backup_b = BackupProvider("backup-b")
    service._generation_providers = lambda: [
        (primary, "主模型"),
        (backup_a, "备用 A"),
        (backup_b, "备用 B"),
    ]

    outcomes = await service._run_content_groups(
        primary, "p", ["SCHEMA:one", "SCHEMA:two", "SCHEMA:three"]
    )

    assert outcomes == [{"group": "one"}, {"group": "two"}, {"group": "three"}]
    # 分组按序轮询分配首个模型：one→primary（失败后按序重试 backup_a）、
    # two→backup_a、three→backup_b；全部组都成功且不重复调用
    assert primary.calls == ["one"]
    assert sorted(backup_a.calls) == ["one", "two"]
    assert backup_b.calls == ["three"]


@pytest.mark.asyncio
async def test_compliance_ai_review_recovers_after_timeout(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    service._generation_providers = lambda: []
    calls = {"n": 0}

    class SlowThenOkProvider:
        async def text_chat(self, **_):
            calls["n"] += 1
            if calls["n"] == 1:
                raise asyncio.TimeoutError()
            text = (
                '```json\n{"findings":[{"content_id":"c1","level":"caution",'
                '"matched_text":"快速见效","message":"疗效承诺",}]}\n```'
            )
            return type("R", (), {"completion_text": text})()

    data = {
        "product_name": "测试药",
        "contents": [
            {"content_id": "c1", "title": "快速见效", "body": "正文"},
            {"content_id": "c2", "title": "标题", "body": "正文"},
        ],
    }
    risks = await service._ai_review_compliance(data, [], [], SlowThenOkProvider())
    assert any(r.get("matched_text") == "快速见效" for r in risks)


@pytest.mark.asyncio
async def test_compliance_ai_review_switches_to_local_backup(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)

    class DeadProvider:
        async def text_chat(self, **_):
            raise asyncio.TimeoutError()

    class LocalProvider:
        provider_config = {"id": "ollama-local"}

        async def text_chat(self, **_):
            text = (
                '{"findings":[{"content_id":"c1","level":"caution",'
                '"matched_text":"快速见效","message":"疗效承诺"}]}'
            )
            return type("R", (), {"completion_text": text})()

    backup = LocalProvider()
    service._generation_providers = lambda: [(backup, "本地模型")]
    data = {
        "product_name": "测试药",
        "contents": [{"content_id": "c1", "title": "快速见效", "body": "正文"}],
    }
    failures: list[str] = []
    risks = await service._ai_review_compliance(
        data, [], [], DeadProvider(), failures=failures
    )
    assert any(r.get("matched_text") == "快速见效" for r in risks)
    assert any("ollama-local" in item for item in failures)


def test_content_image_fit_ratios_and_reply_examples():
    buffer = io.BytesIO()
    Image.new("RGB", (1024, 1536), "white").save(buffer, format="PNG")
    for channel in ("视频号", "公众号"):
        _, aspect, output_size = CONTENT_IMAGE_SIZES[channel]
        payload, extension = PharmaTranslatorService._fit_content_image(
            buffer.getvalue(), output_size
        )
        assert extension == "jpg"
        with Image.open(io.BytesIO(payload)) as fitted:
            assert fitted.size == output_size
        assert aspect in {"6:7", "2.35:1"}
    rules = PharmaTranslatorService._content_reply_rules()
    assert "经期建议先停一停" in rules and "补血益气、健脾和胃" in rules


@pytest.mark.asyncio
async def test_content_batch_blocks_rx_public_channels_without_model(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _reach_content_step(
        service, monkeypatch, LEAFLET_TEXT.replace("OTC", "处方药")
    )
    if project["product_type"] != "RX":
        pytest.skip("样例说明书未识别为处方药")
    provider = _JsonChatProvider({})
    _attach_models(service, [provider])
    project = await service.generate_content_batch(
        "workflow-user", project["project_id"], channels=["抖音短视频"]
    )
    assert provider.calls == []
    assert project["contents"] == [] and project["content_batch"] is None
    assert project["workflow"]["step_status"]["9"] == "blocked"


@pytest.mark.asyncio
async def test_workflow_enforces_order_empty_evidence_and_terminal_state(
    tmp_path: Path,
):
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)

    with pytest.raises(PharmaTranslatorError, match="只能在第 4 步"):
        _workflow_action(service, project, "confirm_competitor", {"gaps": []})

    fields = _confirm_all_fields(project)
    fields[0]["value"] = ""
    fields[0]["confirmed"] = True
    with pytest.raises(PharmaTranslatorError, match="缺失、无来源"):
        _workflow_action(service, project, "confirm_profile", {"fields": fields})

    project = _workflow_action(
        service,
        project,
        "terminate",
        comment="资料不完整，终止项目",
    )
    assert project["workflow"]["status"] == "terminated"
    with pytest.raises(PharmaTranslatorError, match="已终止"):
        _workflow_action(
            service,
            project,
            "confirm_profile",
            {"fields": _confirm_all_fields(project)},
        )


DIMENSION_TEXT = "【主要成份】鹿茸、制何首乌，\n\n淫羊藿、干姜。\n【适宜人群】成年气血不足人群。\n【不适宜人群】孕妇、儿童。\n【禁忌】对本品过敏者禁用。"


@pytest.fixture(autouse=True)
def _no_real_dimension_search(monkeypatch):
    """多维生成默认 auto 搜索：测试中禁止真实联网采集。"""
    from astrbot.dashboard.services import pharma_competitor

    monkeypatch.setattr(
        pharma_competitor,
        "capabilities",
        lambda: {"tikhub_configured": False, "opencli_available": False},
    )


class FakeChatProvider:
    def __init__(
        self,
        output=None,
        api_base="https://api.moonshot.cn/v1",
        provider_type="openai_chat_completion",
        provider_id="kimi",
        failure=None,
    ):
        self.provider_config = {
            "id": provider_id,
            "type": provider_type,
            "api_base": api_base,
        }
        self.output = output
        self.failure = failure
        self.calls = []

    async def text_chat(self, **kwargs):
        self.calls.append(kwargs)
        if self.failure:
            raise self.failure
        evidence = json.loads(kwargs["prompt"])["evidence"]
        result = {
            code: [
                {"text": item["text"], "evidence_ids": [item["evidence_id"]]}
                for item in evidence
                if item["dimension_id"] == code
            ]
            for code in ("ingredients", "audience")
        }
        return SimpleNamespace(
            completion_text=json.dumps(self.output or result, ensure_ascii=False)
        )


def _attach_models(service, providers, current=None):
    service.core_lifecycle = SimpleNamespace(
        provider_manager=SimpleNamespace(
            provider_insts=providers,
            get_using_provider=lambda _kind: (
                current or (providers[0] if providers else None)
            ),
        )
    )


class _JsonChatProvider:
    """直接返回固定 JSON 的最小对话模型（用于文献 AI 分析测试）。"""

    def __init__(self, output):
        self.provider_config = {"id": "kimi", "type": "openai_chat_completion"}
        self.output = output
        self.calls = []

    async def text_chat(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            completion_text=json.dumps(self.output, ensure_ascii=False)
        )


class _ConcurrentCompetitorProvider(_JsonChatProvider):
    def __init__(self, output, *, provider_id="competitor", failure=None):
        super().__init__(output)
        self.provider_config.update(
            {
                "id": provider_id,
                "model": provider_id,
                "api_base": "https://models.example/v1",
            }
        )
        self.failure = failure
        self.active = 0
        self.max_active = 0

    async def text_chat(self, **kwargs):
        self.calls.append(kwargs)
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            await asyncio.sleep(0.01)
            if self.failure is not None:
                raise self.failure
            return SimpleNamespace(
                completion_text=json.dumps(self.output, ensure_ascii=False)
            )
        finally:
            self.active -= 1


async def _competitor_project(service, monkeypatch):
    from astrbot.dashboard.services import pharma_competitor

    project = await _dimension_project(service)
    project = await _pass_literature(service, project)

    async def fake_tikhub(platforms, keywords, per_keyword=20):
        return [dict(item) for item in COMPETITOR_SAMPLES], []

    monkeypatch.setattr(pharma_competitor, "collect_tikhub", fake_tikhub)
    return await service.scan_competitors(
        "workflow-user",
        project["project_id"],
        mode="deep",
        platforms=["douyin", "xiaohongshu"],
        keywords=["失眠"],
    )


async def _dimension_project(service, text=LEAFLET_TEXT + DIMENSION_TEXT):
    project = await _new_project(service, text)
    return _workflow_action(
        service, project, "confirm_profile", {"fields": _confirm_all_fields(project)}
    )


def test_generation_providers_deduplicate_logical_models(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    first = _ConcurrentCompetitorProvider(
        _competitor_analysis_output(), provider_id="same-model"
    )
    duplicate = _ConcurrentCompetitorProvider(
        _competitor_analysis_output(), provider_id="same-model"
    )
    _attach_models(service, [first, duplicate], current=first)

    assert [provider for provider, _ in service._generation_providers()] == [first]


@pytest.mark.asyncio
async def test_competitor_analysis_spreads_groups_and_shares_failures(
    tmp_path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    failed = _ConcurrentCompetitorProvider(
        _competitor_analysis_output(), provider_id="slow", failure=RuntimeError("boom")
    )
    output = _competitor_analysis_output()
    # 本测试验证模型调度，成功模型需要返回满足当前引用校验的缺口。
    output["gap_map"] = [
        {
            "scene": "夜间困扰",
            "evidence": "半夜醒来",
            "opportunity": "核对样本是否回答夜间困扰",
            "item_ids": ["c003", "c001"],
        }
    ]
    fallback = _ConcurrentCompetitorProvider(output, provider_id="fallback")
    _attach_models(service, [failed, fallback], current=failed)

    analyzed = await service.analyze_competitors("workflow-user", project["project_id"])

    # 分析组按模型轮询分发。失败模型上的已启动请求完成首轮后切换，最终全部由 fallback 完成。
    assert failed.max_active <= 2
    assert len(failed.calls) == 3
    assert fallback.max_active <= 2
    assert len(fallback.calls) == 5
    assert sorted(call["max_tokens"] for call in fallback.calls) == [
        800,
        1000,
        1000,
        1600,
        3200,
    ]
    assert all(call["request_max_retries"] == 1 for call in fallback.calls)
    assert analyzed["competitor"]["analysis"]["gap_map"]


@pytest.mark.asyncio
async def test_missing_verified_gap_preserves_stale_report_and_manual_selection(
    tmp_path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    output = _competitor_analysis_output()
    output["gap_map"] = [
        {
            "scene": "评论提及的夜间困扰",
            "evidence": "买家评价提及半夜醒来",
            "opportunity": "需要核对竞品是否回应该体验",
            "suggested_priority": "P0",
            "item_ids": ["c003", "c001"],
        }
    ]
    provider = _ConcurrentCompetitorProvider(output)
    _attach_models(service, [provider], current=provider)

    await service.analyze_competitors("workflow-user", project["project_id"])

    project_dir, original = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    stale = json.loads(json.dumps(original, ensure_ascii=False))
    stale_gap = stale["competitor"]["analysis"]["gap_map"][0]
    stale_gap.update(selected=True, priority="P0")
    stale["competitor"]["analysis_stale"] = True
    service._commit_workflow_action(
        project_dir=project_dir,
        original=original,
        data=stale,
        action="scan_competitors",
        operator="workflow-user",
        comment="测试：新增样本后待重新分析",
    )

    # 其他分组仍有返回，缺口分组却没有任何可核实引用。
    provider.output["gap_map"] = []
    retried = await service.analyze_competitors("workflow-user", project["project_id"])

    assert retried["competitor"]["analysis_preserved"]
    assert retried["competitor"]["analysis_stale"]
    assert retried["competitor"]["analysis"]["gap_map"][0]["selected"]
    assert retried["competitor"]["analysis"]["gap_map"][0]["priority"] == "P0"
    saved = service.get_project("workflow-user", project["project_id"])["competitor"]
    assert saved["analysis_stale"]
    assert saved["analysis"]["gap_map"][0]["selected"]
    assert saved["analysis"]["gap_map"][0]["priority"] == "P0"


@pytest.mark.asyncio
async def test_competitor_gap_parser_retries_with_short_prompt_and_keeps_matching_selection(
    tmp_path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    initial = _competitor_analysis_output()
    initial["gap_map"] = [
        {
            "scene": "夜间评论提及的困扰",
            "evidence": "评论提及半夜醒来",
            "opportunity": "核对竞品是否回答相关疑问",
            "suggested_priority": "P1",
            "item_ids": ["c003", "c001"],
        }
    ]
    baseline_provider = _ConcurrentCompetitorProvider(initial)
    _attach_models(service, [baseline_provider], current=baseline_provider)
    await service.analyze_competitors("workflow-user", project["project_id"])

    project_dir, original = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    stale = json.loads(json.dumps(original, ensure_ascii=False))
    stale_gap = stale["competitor"]["analysis"]["gap_map"][0]
    stale_gap.update(selected=True, priority="P0")
    stale["competitor"]["analysis_stale"] = True
    service._commit_workflow_action(
        project_dir=project_dir,
        original=original,
        data=stale,
        action="scan_competitors",
        operator="workflow-user",
        comment="测试：保留原有切口后重新分析",
    )

    retry_gap = {
        "scene": "夜间评论提及的困扰",
        "evidence": "评论提及半夜醒来",
        "opportunity": "核对竞品是否回答相关疑问",
        "suggested_priority": "P1",
        "item_ids": ["c003", "c001"],
    }

    class RecoveringProvider(_ConcurrentCompetitorProvider):
        def __init__(self, output):
            super().__init__(output)
            self.short_gap_retries = 0

        async def text_chat(self, **kwargs):
            if "找出没有充分回答的生活困扰" in kwargs["system_prompt"]:
                self.short_gap_retries += 1
                return SimpleNamespace(
                    completion_text=json.dumps(
                        {"gap_map": [retry_gap]}, ensure_ascii=False
                    )
                )
            return await super().text_chat(**kwargs)

    retry_output = _competitor_analysis_output()
    retry_output["gap_map"] = []
    provider = RecoveringProvider(retry_output)
    _attach_models(service, [provider], current=provider)
    retried = await service.analyze_competitors("workflow-user", project["project_id"])

    gap = retried["competitor"]["analysis"]["gap_map"][0]
    assert provider.short_gap_retries == 1
    assert not retried["competitor"]["analysis_stale"]
    assert gap["selected"] is True and gap["priority"] == "P0"


@pytest.mark.asyncio
async def test_failed_competitor_scan_keeps_saved_report_and_gap_selection(
    tmp_path, monkeypatch
):
    from astrbot.dashboard.services import pharma_competitor

    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    project_dir, original = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    saved = json.loads(json.dumps(original, ensure_ascii=False))
    saved["competitor"]["analysis"] = {
        "gap_map": [
            {
                "gap_id": "G1",
                "scene": "已复核缺口",
                "selected": True,
                "priority": "P0",
                "suggested_priority": "P0",
                "item_ids": ["c003"],
            }
        ],
        "user_voices": [{"item_id": "c003", "quote": "已有评论"}],
    }
    saved["competitor"]["analyzed_at"] = "2026-12-20T12:00:00Z"
    service._commit_workflow_action(
        project_dir=project_dir,
        original=original,
        data=saved,
        action="analyze_competitors",
        operator="workflow-user",
        comment="测试：已有分析报告",
    )
    before = service.get_project("workflow-user", project["project_id"])["competitor"]

    async def failed_collect(*_args, **_kwargs):
        raise pharma_competitor.CompetitorCollectError(
            "采集服务连接中断", status_code=502
        )

    monkeypatch.setattr(pharma_competitor, "collect_tikhub", failed_collect)
    with pytest.raises(PharmaTranslatorError, match="采集服务连接中断"):
        await service.scan_competitors(
            "workflow-user",
            project["project_id"],
            mode="deep",
            platforms=["taobao", "jd"],
            keywords=["产品名"],
        )

    after = service.get_project("workflow-user", project["project_id"])["competitor"]
    assert after == before


@pytest.mark.asyncio
async def test_direct_dimensions_keep_multiline_ingredients_and_positive_audience(
    tmp_path,
):
    service = PharmaTranslatorService(tmp_path)
    project = await _dimension_project(service)
    fields = {field["field_code"]: field for field in project["fields"]}
    assert (
        not fields["ingredients"]["critical"] and not fields["manufacturer"]["critical"]
    )
    dimensions = {item["dimension_id"]: item["items"] for item in project["dimensions"]}
    assert "淫羊藿" in dimensions["ingredients"][0]["text"]
    assert "成年气血不足" in dimensions["audience"][0]["text"]
    assert "孕妇" not in dimensions["audience"][0]["text"]
    assert all(
        item["confirmed"]
        for code in ("ingredients", "audience")
        for item in dimensions[code]
    )
    assert not service._field_value(
        service.extract_fields("不适宜人群：孕妇\n禁忌人群：儿童"), "audience"
    )


@pytest.mark.asyncio
async def test_notes_are_normalized_before_direct_dimension_extraction(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)
    project = _workflow_action(
        service,
        project,
        "confirm_profile",
        {
            "fields": _confirm_all_fields(project),
            "user_notes": [
                {"title": "厂家补充", "text": DIMENSION_TEXT},
                {"title": "适用人群", "text": "成年人"},
            ],
        },
    )
    dimensions = {item["dimension_id"]: item["items"] for item in project["dimensions"]}
    assert dimensions["ingredients"][0]["source_type"] == "manual_input"
    assert dimensions["ingredients"][0]["source_label"] == "厂家补充"
    assert dimensions["ingredients"][0]["page_no"] is None
    assert any(item["text"] == "成年人" for item in dimensions["audience"])


@pytest.mark.asyncio
async def test_removed_dimension_step_rejects_generation_for_visible_steps(
    tmp_path,
):
    """多维拆解已从流程移除：任何步骤调用 generate_dimensions 都只返回移除提示，
    且不触发模型调用、不改动项目数据。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _dimension_project(service)
    provider = FakeChatProvider()
    _attach_models(service, [provider])
    before = service.get_project("workflow-user", project["project_id"])

    with pytest.raises(PharmaTranslatorError, match="多维拆解步骤已从流程移除"):
        await service.generate_dimensions("workflow-user", project["project_id"])
    assert not provider.calls
    assert service.get_project("workflow-user", project["project_id"]) == before

    with pytest.raises(PharmaTranslatorError, match="无权访问"):
        await service.generate_dimensions("another-user", project["project_id"])

    assert project["workflow"]["current_step"] == 3
    assert project["workflow"]["step_status"]["2"] == "passed"
    assert project["dimensions"]


@pytest.mark.asyncio
async def test_rx_public_content_is_persisted_as_compliance_block(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    rx_text = LEAFLET_TEXT.replace("OTC", "处方药")
    project = await _new_project(service, rx_text)
    project = _workflow_action(
        service,
        project,
        "confirm_profile",
        {"fields": _confirm_all_fields(project)},
    )
    project = await _pass_literature(service, project)
    project = await _pass_competitor(service, project, monkeypatch)
    project = await _pass_compliance_filter(service, project)

    project = _workflow_action(
        service,
        project,
        "generate_contents",
        {"platforms": ["小红书"]},
    )
    assert project["contents"] == []
    assert project["compliance"]["status"] == "blocked"
    assert project["compliance"]["risks"][0]["rule_id"] == "rule_rx_public_001"
    with pytest.raises(PharmaTranslatorError, match="先生成内容"):
        _workflow_action(service, project, "market_confirm")


def test_manual_review_source_and_ocr_polygon_are_preserved(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    manual_fields = service.extract_fields(
        LEAFLET_TEXT,
        pages=service._pages_from_text(LEAFLET_TEXT),
        source_mode="manual_review",
    )
    assert all(
        field["source_type"] == "manual_review"
        for field in manual_fields
        if field["value"]
    )

    text = "【规格】每支装10毫升"
    fields = service.extract_fields(
        text,
        pages=[
            {
                "page_no": 1,
                "text": text,
                "confidence": 0.91,
                "start_offset": 0,
                "end_offset": len(text),
                "blocks": [
                    {
                        "text": "每支装10毫升",
                        "confidence": 0.96,
                        "polygon": [[1, 2], [10, 2], [10, 8], [1, 8]],
                    }
                ],
            }
        ],
    )
    specification = next(
        field for field in fields if field["field_code"] == "specification"
    )
    assert specification["polygon"] == [[1, 2], [10, 2], [10, 8], [1, 8]]
    assert specification["confidence"] > 0.9


def test_workflow_action_request_accepts_data_and_legacy_payload():
    request = WorkflowActionRequest.model_validate(
        {"action": "confirm_profile", "data": {"fields": []}}
    )
    assert request.data == {"fields": []}
    legacy = WorkflowActionRequest.model_validate(
        {"action": "confirm_profile", "payload": {"fields": []}}
    )
    assert legacy.payload == {"fields": []}


@pytest.mark.asyncio
async def test_invalid_numeric_workflow_payloads_return_business_errors(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _new_evidence_project(service)

    with pytest.raises(PharmaTranslatorError, match="返工目标步骤必须为整数"):
        _workflow_action(
            service,
            project,
            "rework",
            {"target_step": "not-a-number"},
            "退回重做",
        )

    project = _workflow_action(
        service,
        project,
        "confirm_profile",
        {"fields": _confirm_all_fields(project)},
    )
    project = await _pass_literature(service, project)
    project = await _pass_competitor(service, project, monkeypatch)
    project = await _pass_compliance_filter(service, project)
    with pytest.raises(PharmaTranslatorError, match="内容数量必须为整数"):
        _workflow_action(
            service,
            project,
            "generate_contents",
            {"platforms": ["公众号"], "count": {"invalid": True}},
        )


@pytest.mark.asyncio
async def test_project_summary_exposes_workflow_progress(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)
    project = _workflow_action(
        service,
        project,
        "confirm_profile",
        {"fields": _confirm_all_fields(project)},
    )

    summary = service.list_projects("workflow-user")[0]
    assert summary["project_id"] == project["project_id"]
    assert summary["workflow_step"] == 3
    assert summary["workflow_status"] == "active"


@pytest.mark.asyncio
async def test_confirm_profile_allows_empty_approval_fields(tmp_path: Path):
    """批文字段未识别时允许留空跳过。"""
    text_without_approval = """
【药品名称】安神补脑液
【功能主治】生精补髓，益气养血，强脑安神。
【规格】每支装10毫升
【用法用量】口服。一次10毫升，一日2次。
【不良反应】尚不明确。
"""
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service, text_without_approval)
    fields = _confirm_all_fields(project)
    for field in fields:
        if field["field_code"] in {"approval_number", "approval_type"}:
            field["value"] = ""
            field["source_text"] = ""
            field["confirmed"] = False
        elif field["field_code"] == "product_type" and not field["value"].strip():
            field["value"] = "保健食品"
            field["source_type"] = "manual_input"
            field["confirmed"] = True

    project = _workflow_action(service, project, "confirm_profile", {"fields": fields})
    assert project["workflow"]["current_step"] == 3


@pytest.mark.asyncio
async def test_confirm_profile_accepts_manual_input_without_source(tmp_path: Path):
    """用户手动补充批文字段时，仅需 confirmed 不要求原文证据。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service, LEAFLET_TEXT.replace("国药准字Z22000001", ""))
    fields = _confirm_all_fields(project)
    for field in fields:
        if field["field_code"] == "approval_number":
            field["value"] = "国药准字Z99999999"
            field["source_text"] = ""
            field["source_type"] = "manual_input"
            field["confirmed"] = True

    project = _workflow_action(service, project, "confirm_profile", {"fields": fields})
    assert project["workflow"]["current_step"] == 3
    approval = next(
        item for item in project["fields"] if item["field_code"] == "approval_number"
    )
    assert approval["value"] == "国药准字Z99999999"
    assert approval["source_type"] == "manual_input"


@pytest.mark.asyncio
async def test_confirm_profile_persists_user_notes(tmp_path: Path):
    """确认档案时提交的 user_notes 应被持久化。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)
    fields = _confirm_all_fields(project)
    project = _workflow_action(
        service,
        project,
        "confirm_profile",
        {
            "fields": fields,
            "user_notes": [
                {"title": "厂家补充", "text": "该药品近期更换了外包装。"},
                {"text": ""},
            ],
        },
    )
    assert len(project["user_notes"]) == 1
    note = project["user_notes"][0]
    assert note["title"] == "厂家补充"
    assert note["text"].startswith("该药品近期")
    assert note["created_by"] == "workflow-user"


@pytest.mark.asyncio
async def test_confirm_profile_still_blocks_other_critical_missing(tmp_path: Path):
    """非批文的关键字段缺失仍然阻断，防止误放行。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)
    fields = _confirm_all_fields(project)
    for field in fields:
        if field["field_code"] == "drug_name":
            field["value"] = ""
            field["source_text"] = ""
            field["confirmed"] = False
    with pytest.raises(PharmaTranslatorError, match="缺失、无来源"):
        _workflow_action(service, project, "confirm_profile", {"fields": fields})


# ---- 第 3 步：企业商品文献验证 ----


async def _literature_ready_project(
    service: PharmaTranslatorService, text: str = LEAFLET_TEXT
) -> dict:
    """推进到第 3 步（文献验证）的项目。"""
    project = await _new_project(service, text)
    project = _workflow_action(
        service, project, "confirm_profile", {"fields": _confirm_all_fields(project)}
    )
    return project


def _pdf_bytes(text: str) -> bytes:
    """生成带文本层的单页 PDF（UniGB-UCS2-H 编码，供 extract_text 还原中文）。"""
    from pypdf import PdfWriter
    from pypdf.generic import (
        ArrayObject,
        DecodedStreamObject,
        DictionaryObject,
        NameObject,
        NumberObject,
        TextStringObject,
    )

    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    hex_text = text.encode("utf-16-be").hex().upper()
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 50 800 Td <{hex_text}> Tj ET".encode("ascii"))
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type0"),
            NameObject("/BaseFont"): NameObject("/STSong-Light"),
            NameObject("/Encoding"): NameObject("/UniGB-UCS2-H"),
            NameObject("/DescendantFonts"): ArrayObject(
                [
                    DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Font"),
                            NameObject("/Subtype"): NameObject("/CIDFontType0"),
                            NameObject("/BaseFont"): NameObject("/STSong-Light"),
                            NameObject("/CIDSystemInfo"): DictionaryObject(
                                {
                                    NameObject("/Registry"): TextStringObject("Adobe"),
                                    NameObject("/Ordering"): TextStringObject("GB1"),
                                    NameObject("/Supplement"): NumberObject(5),
                                }
                            ),
                        }
                    )
                ]
            ),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    page[NameObject("/Contents")] = stream
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _docx_bytes(text: str) -> bytes:
    """生成最小 DOCX（仅测试用）。"""
    import zipfile
    from xml.sax.saxutils import escape

    paragraphs = "".join(
        f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>"
        for line in text.split("\n")
        if line.strip()
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraphs}</w:body></w:document>"
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", document)
    return output.getvalue()


@pytest.mark.asyncio
async def test_literature_claims_extracted_from_confirmed_dimensions(tmp_path: Path):
    """第一层：卖点清单按成分/功效/人群/背书从已确认多维卡片抽取并编号。"""
    service = PharmaTranslatorService(tmp_path)
    text = LEAFLET_TEXT + "\n【主要成份】鹿茸、干姜。\n【适宜人群】成年气血不足人群。"
    project = await _literature_ready_project(service, text)

    claims = project["literature_claims"]
    assert project["workflow"]["current_step"] == 3
    assert project["scenes"] == []
    by_type: dict[str, list[dict]] = {}
    for claim in claims:
        by_type.setdefault(claim["claim_type"], []).append(claim)
    assert {item["text"] for item in by_type["ingredients"]} == {"鹿茸", "干姜"}
    assert all(
        item["product_name"] == "安神补脑液"
        and item["triple_card"]["compliant_copy"]
        == f"安神补脑液含{item['text']}（详见说明书【成分】项）"
        for item in by_type["ingredients"]
    )
    assert any(item["text"].startswith("生精补髓") for item in by_type["efficacy"])
    assert by_type["audience"][0]["text"] == "成年气血不足人群"
    assert any("国药准字" in item["text"] for item in by_type["endorsement"])
    assert [claim["claim_no"] for claim in claims] == [
        f"F{index:02d}" for index in range(1, len(claims) + 1)
    ]
    assert all(claim["match_status"] == "pending" for claim in claims)
    assert all(claim["triple_card"]["compliant_copy"] for claim in claims)
    assert all(claim["triple_card"]["disclaimer"] for claim in claims)


@pytest.mark.asyncio
async def test_literature_ingredients_keep_all_main_and_auxiliary_items(tmp_path: Path):
    """成分卖点完整保留主成分与辅料，不受分类或全局条数上限截断。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)
    project = _workflow_action(
        service, project, "confirm_profile", {"fields": _confirm_all_fields(project)}
    )
    dimensions = project["dimensions"]
    seed = next(item for dimension in dimensions for item in dimension["items"])
    ingredient_text = (
        "【成份】皂矾、沙棘、鹿茸、干姜、甘草、大枣、丹参、当归、黄芪、党参、"
        "熟地黄、枸杞子。辅料：蔗糖、维生素C。\n【性状】本品为棕色液体。"
    )
    for dimension in dimensions:
        if dimension["dimension_id"] == "ingredients":
            dimension["items"] = [
                {**seed, "text": ingredient_text, "source_text": ingredient_text},
                {
                    **seed,
                    "item_id": "ingredient-auxiliary-separate",
                    "text": "辅料：淀粉。",
                    "source_label": "辅料",
                    "source_text": "辅料：淀粉。",
                },
            ]
        elif dimension["dimension_id"] in {"efficacy", "audience", "endorsement"}:
            limit = {"efficacy": 6, "audience": 4, "endorsement": 4}[
                dimension["dimension_id"]
            ]
            dimension["items"] = [
                {
                    **seed,
                    "item_id": f"{dimension['dimension_id']}-limit-{index}",
                    "text": f"{dimension['dimension_id']}卖点{index}",
                    "source_text": f"{dimension['dimension_id']}卖点{index}",
                }
                for index in range(1, limit + 1)
            ]
    project["dimensions"] = dimensions
    claims = service._build_literature_claims(project)
    ingredient_claims = [
        claim for claim in claims if claim["claim_type"] == "ingredients"
    ]
    assert len(ingredient_claims) == 15
    assert len(claims) == 29
    assert [claim["claim_type"] for claim in claims[:15]] == ["ingredients"] * 15
    ingredient_texts = {claim["text"] for claim in ingredient_claims}
    assert {"辅料：蔗糖", "辅料：维生素C", "辅料：淀粉"} <= ingredient_texts
    assert not any("性状" in text or "棕色液体" in text for text in ingredient_texts)
    assert all(claim["product_name"] == "安神补脑液" for claim in ingredient_claims)


@pytest.mark.asyncio
async def test_literature_upload_pdf_docx_and_validation(tmp_path: Path):
    """文献上传：PDF/DOCX 提取切片，格式与步骤门禁校验。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)

    with pytest.raises(PharmaTranslatorError, match="只能在第 3 步"):
        await service.add_literature(
            username="workflow-user",
            project_id=project["project_id"],
            files=[("a.pdf", _pdf_bytes("任意内容"))],
            doc_kind="clinical",
        )

    project = await _literature_ready_project(service)
    with pytest.raises(PharmaTranslatorError, match="文献仅支持 .txt"):
        await service.add_literature(
            username="workflow-user",
            project_id=project["project_id"],
            files=[("a.png", b"\x89PNG\r\n\x1a\nxxxx")],
            doc_kind="clinical",
        )
    with pytest.raises(PharmaTranslatorError, match="文献类型无效"):
        await service.add_literature(
            username="workflow-user",
            project_id=project["project_id"],
            files=[("a.pdf", _pdf_bytes("任意内容"))],
            doc_kind="unknown",
        )

    project = await service.add_literature(
        username="workflow-user",
        project_id=project["project_id"],
        files=[
            ("临床研究报告.pdf", _pdf_bytes("安神补脑液用于头晕乏力的随机对照试验。")),
            ("药典标准.docx", _docx_bytes("鹿茸\n补肾壮阳，益精血。")),
        ],
        doc_kind="clinical",
    )
    documents = project["literature"]["documents"]
    assert len(documents) == 2
    assert documents[0]["doc_kind"] == "clinical"
    assert documents[0]["chunk_count"] >= 1
    assert all("stored_filename" not in doc for doc in documents)
    assert project["literature"]["matched_at"] is None

    project = service.remove_literature(
        username="workflow-user",
        project_id=project["project_id"],
        doc_id=documents[1]["doc_id"],
    )
    assert len(project["literature"]["documents"]) == 1


@pytest.mark.asyncio
async def test_literature_match_three_color_labels(tmp_path: Path):
    """仅有说明书时为弱证据，新增独立文献后按合计数量重新分级。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)

    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    claims = {claim["claim_no"]: claim for claim in project["literature_claims"]}
    assert project["literature"]["matched_at"]
    efficacy = next(
        claim for claim in claims.values() if claim["claim_type"] == "efficacy"
    )
    # 说明书为人工校对来源：即使有直接命中也只能是弱证据
    assert efficacy["evidence_level"] == "weak"
    assert efficacy["citations"][0]["source_channel"] == "leaflet"
    # “药品批准文号”为说明书字段、无文献支撑 → 🟡 弱证据（可用需弱化表述）
    approval_type_claim = next(
        claim for claim in claims.values() if claim["text"] == "药品批准文号"
    )
    assert approval_type_claim["evidence_level"] == "weak"
    assert approval_type_claim["citations"] == []

    # 构造含夸大宣称的独立项目，验证多份文献与禁用规则。
    project = await _new_project(service)
    fields = _confirm_all_fields(project)
    for field in fields:
        if field["field_code"] == "approval_type":
            field["value"] = "国家批准的特效药"
            field["confirmed"] = True
    project = _workflow_action(service, project, "confirm_profile", {"fields": fields})
    await service.add_literature(
        username="workflow-user",
        project_id=project["project_id"],
        files=[
            (
                "RCT研究.pdf",
                _pdf_bytes(
                    "随机双盲对照试验证实：安神补脑液生精补髓，益气养血，强脑安神。 PMID:12345678"
                ),
            ),
            (
                "独立临床研究.txt",
                "临床试验结论：生精补髓，益气养血，强脑安神。DOI:10.1234/test.2".encode(),
            ),
        ],
        doc_kind="clinical",
    )
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    efficacy = next(
        claim
        for claim in project["literature_claims"]
        if claim["claim_type"] == "efficacy" and claim["text"].startswith("生精补髓")
    )
    assert efficacy["evidence_level"] == "strong"
    assert efficacy["evidence_summary"]["verified_primary"] == 2
    assert any(
        citation["source_kind"] == "clinical" for citation in efficacy["citations"]
    )

    # 输出按 🟢强 → 🟡弱 → 🔴无 排序；三联卡带文献来源汇总行
    levels = [claim["evidence_level"] for claim in project["literature_claims"]]
    order = {"strong": 0, "weak": 1, "none": 2}
    assert levels == sorted(levels, key=lambda level: order[level])
    assert levels[0] == "strong" and levels[-1] == "none"
    assert efficacy["triple_card"]["citation_summary"]
    assert "RCT研究.pdf" in efficacy["triple_card"]["citation_summary"]
    # 三联卡文献来源按标准通道列出：产品说明书 / 企业商品文献 / 本地知识库
    source_keys = [s["key"] for s in efficacy["triple_card"]["citation_sources"]]
    assert source_keys[:3] == ["leaflet", "uploaded", "knowledge_base"]
    uploaded = efficacy["triple_card"]["citation_sources"][1]
    assert any("RCT研究.pdf" in label for label in uploaded["labels"])
    red = project["literature_claims"][-1]
    red_sources = {s["key"]: s for s in red["triple_card"]["citation_sources"]}
    assert red_sources["uploaded"]["labels"] == []
    assert red_sources["knowledge_base"]["labels"] == []
    assert "企业商品文献：未命中" in red["triple_card"]["citation_summary"]


@pytest.mark.asyncio
async def test_literature_matching_never_preselects_restrictions(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(
        service, LEAFLET_TEXT + "\n【适宜人群】成年人。\n【禁忌】孕妇禁用。"
    )
    project_id = project["project_id"]
    directory, data = service._read_owned_project_with_dir("workflow-user", project_id)
    # 旧档案曾将禁忌人群当成弱证据卖点接受，重新匹配时不能沿用。
    data["literature"]["reuse_reviews"] = {
        "禁忌孕妇禁用": {"accepted": True, "evidence_level": "weak"}
    }
    service._write_project(directory, data)
    matched = await service.run_literature_match(
        username="workflow-user", project_id=project_id
    )
    saved = json.loads((directory / "project.json").read_text(encoding="utf-8"))
    restrictions = [
        row for row in saved["literature_claims"] if row.get("restrictive_audience")
    ]
    assert restrictions and any(row.get("prior_review") for row in restrictions)
    assert all(
        row["citations"] and row["evidence_level"] == "weak" for row in restrictions
    )
    assert not any(row["accepted"] for row in restrictions)
    assert not any(row["triple_card"]["compliant_copy"] for row in restrictions)
    assert await service._ai_write_triple_copies(saved, restrictions, None) == 0
    assert "已按同 SKU" not in matched["literature"]["tier_notice"]
    assert any(
        row["claim_type"] == "audience" and row["accepted"]
        for row in matched["literature_claims"]
    )

    # 模拟仍保存了错误勾选的旧项目。读取不能改写原始文件，导出也不能标为可用。
    for row in restrictions:
        row["accepted"] = True
        row["triple_card"]["compliant_copy"] = "旧的可用话术"
    service._write_project(directory, saved)
    before = (directory / "project.json").read_bytes()
    reopened = service.get_project("workflow-user", project_id)
    _, csv_data = service.export_literature_triple_csv("workflow-user", project_id)
    assert "旧的可用话术" not in csv_data.decode("utf-8-sig")
    assert (directory / "project.json").read_bytes() == before
    signed = _workflow_action(
        service,
        reopened,
        "confirm_literature",
        {"claims": reopened["literature_claims"], "signoff": LITERATURE_SIGNOFF},
    )
    restricted_ids = {row["claim_id"] for row in restrictions}
    assert signed["workflow"]["current_step"] == 4
    assert restricted_ids.isdisjoint(row["claim_id"] for row in signed["claims"])
    assert restricted_ids <= {row["claim_id"] for row in signed["unusable_claims"]}


@pytest.mark.asyncio
async def test_confirm_literature_gates_and_unusable_library(tmp_path: Path):
    """第三层：确认门禁、红线清单、场景仅引用通过验证的卖点。"""
    service = PharmaTranslatorService(tmp_path)
    # 把批文包装成「国家批准的特效药」：命中绝对化宣称且匹配不到任何文献 → 🔴 无证据
    project = await _new_project(service)
    fields = _confirm_all_fields(project)
    for field in fields:
        if field["field_code"] == "approval_type":
            field["value"] = "国家批准的特效药"
            field["confirmed"] = True
    project = _workflow_action(service, project, "confirm_profile", {"fields": fields})

    # 未执行匹配直接确认 → 阻断
    with pytest.raises(PharmaTranslatorError, match="请先执行文献匹配"):
        _workflow_action(service, project, "confirm_literature", {"claims": []})

    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    red_claim = next(
        claim
        for claim in project["literature_claims"]
        if claim["evidence_level"] == "none"
    )
    assert red_claim["text"] == "国家批准的特效药"
    assert red_claim["disposal"] == "进入不可用卖点库，永久禁用"
    # 接受无证据卖点 → 阻断
    with pytest.raises(PharmaTranslatorError, match="无证据卖点，不能标记为可用"):
        _workflow_action(
            service,
            project,
            "confirm_literature",
            {
                "claims": [{**red_claim, "accepted": True}],
                "signoff": LITERATURE_SIGNOFF,
            },
        )
    # 全部不接受 → 阻断
    with pytest.raises(PharmaTranslatorError, match="至少需要一条有证据"):
        _workflow_action(
            service,
            project,
            "confirm_literature",
            {
                "claims": [
                    {**claim, "accepted": False}
                    for claim in project["literature_claims"]
                ],
                "signoff": LITERATURE_SIGNOFF,
            },
        )

    claims = [
        {
            **claim,
            "accepted": not claim.get("restrictive_audience")
            and claim["evidence_level"] in {"strong", "weak"},
        }
        for claim in project["literature_claims"]
    ]
    # 未签字 → 阻断（确认节点必须有签字人）
    with pytest.raises(PharmaTranslatorError, match="签字人姓名与职务"):
        _workflow_action(service, project, "confirm_literature", {"claims": claims})
    # 非医学部/学术部 → 阻断
    with pytest.raises(PharmaTranslatorError, match="医学部/学术部"):
        _workflow_action(
            service,
            project,
            "confirm_literature",
            {
                "claims": claims,
                "signoff": {**LITERATURE_SIGNOFF, "signer_title": "市场部经理"},
            },
        )
    # 代签 → 阻断
    with pytest.raises(PharmaTranslatorError, match="不可代签"):
        _workflow_action(
            service,
            project,
            "confirm_literature",
            {
                "claims": claims,
                "signoff": {**LITERATURE_SIGNOFF, "signer_name": "王五代签"},
            },
        )
    # 确认清单未逐项勾选 → 阻断
    with pytest.raises(PharmaTranslatorError, match="三色标签准确"):
        _workflow_action(
            service,
            project,
            "confirm_literature",
            {
                "claims": claims,
                "signoff": {
                    **LITERATURE_SIGNOFF,
                    "checklist": {
                        **LITERATURE_SIGNOFF["checklist"],
                        "levels_accurate": False,
                    },
                },
            },
        )
    project = _workflow_action(
        service,
        project,
        "confirm_literature",
        {"claims": claims, "signoff": LITERATURE_SIGNOFF},
    )
    assert project["workflow"]["current_step"] == 4
    assert project["scenes"] == []
    assert project["unusable_claims"]
    assert all(
        item["evidence_level"] == "none"
        or item["reason"] in {"人工排除，不进入内容生成", "弱证据且未确认，禁止使用"}
        for item in project["unusable_claims"]
    )
    # 不可用卖点库携带处置建议（对齐企业红线清单 2.4 表）
    assert all(item["disposal"] for item in project["unusable_claims"])
    signoff = project["literature_signoff"]
    assert signoff["signer_name"] == "李医学"
    assert signoff["signer_qualified"] is True
    assert signoff["accepted_count"] == len(project["claims"])
    assert len(signoff["triple_table"]) == len(project["literature_claims"])
    valid_ids = {claim["claim_id"] for claim in project["claims"]}
    assert red_claim["claim_id"] not in valid_ids


async def _signed_literature_project(service: PharmaTranslatorService) -> dict:
    project = await _literature_ready_project(service)
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    claims = [
        {
            **claim,
            "accepted": not claim.get("restrictive_audience")
            and claim["evidence_level"] in {"strong", "weak"}
            and bool(claim["citations"]),
        }
        for claim in project["literature_claims"]
    ]
    return _workflow_action(
        service,
        project,
        "confirm_literature",
        {"claims": claims, "signoff": LITERATURE_SIGNOFF},
    )


@pytest.mark.asyncio
async def test_literature_redlines_archive_and_sku_reuse(tmp_path: Path):
    """红线清单归档；同 SKU 复投载入历史复核结论预填，仍需重新签字。"""
    service = PharmaTranslatorService(tmp_path)
    signed = await _signed_literature_project(service)

    redlines = service.list_literature_redlines(
        "workflow-user", project_id=signed["project_id"]
    )
    assert redlines["total"] == len(redlines["items"]) > 0
    assert all(
        item["verdict"] in {"人工排除", "弱化后可用", "禁用"}
        for item in redlines["items"]
    )
    assert all(item["signer"] for item in redlines["items"])

    record = service.get_literature_sku_archive("workflow-user", signed["project_id"])
    assert record["signoff"]["signer_name"] == "李医学"
    assert record["triple_table"]
    assert record["reviews"]

    # 新建同 SKU 项目：归档可复用
    project = await _literature_ready_project(service)
    project = service.reuse_literature_archive("workflow-user", project["project_id"])
    assert project["literature"]["reused_from"]["project_id"] == signed["project_id"]
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    assert "仍需重新签字" in project["literature"]["tier_notice"]
    reused = [
        claim for claim in project["literature_claims"] if claim.get("prior_review")
    ]
    assert reused
    assert any(claim["accepted"] for claim in reused)
    assert not any(
        claim["accepted"]
        for claim in project["literature_claims"]
        if claim["evidence_level"] == "none"
    )


@pytest.mark.asyncio
async def test_literature_reuse_requires_archive(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    with pytest.raises(PharmaTranslatorError, match="暂无已签字"):
        service.reuse_literature_archive("workflow-user", project["project_id"])


@pytest.mark.asyncio
async def test_literature_triple_csv_export(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    filename, content = service.export_literature_triple_csv(
        "workflow-user", project["project_id"]
    )
    text = content.decode("utf-8-sig")
    assert filename.endswith("卖点文献话术三联表.csv")
    assert "证据等级" in text and "合规话术示范" in text
    assert "未签字" in text

    signed = await _signed_literature_project(service)
    _, content = service.export_literature_triple_csv(
        "workflow-user", signed["project_id"]
    )
    text = content.decode("utf-8-sig")
    assert "确认签字" in text and "李医学" in text


def test_content_footnotes_dedupe_and_url():
    claims = [
        {
            "claim_id": "c1",
            "claim_no": "F01",
            "citations": [
                {"source_label": "RCT研究.pdf", "page_no": 2, "url": ""},
                {
                    "source_label": "PubMed PMID 123",
                    "page_no": None,
                    "url": "https://pubmed.ncbi.nlm.nih.gov/123/",
                },
            ],
        },
        {
            "claim_id": "c2",
            "claim_no": "F02",
            "citations": [{"source_label": "RCT研究.pdf", "page_no": 2, "url": ""}],
        },
        {
            "claim_id": "c3",
            "claim_no": "F03",
            "source_label": "说明书",
            "source_text": "说明书原文",
            "page_no": 1,
        },
    ]
    footnotes = PharmaTranslatorService._content_footnotes(claims)
    assert [item["index"] for item in footnotes] == [1, 2, 3]
    assert footnotes[0]["text"] == "RCT研究.pdf，第2页"
    assert footnotes[1]["text"].endswith("https://pubmed.ncbi.nlm.nih.gov/123/")
    assert footnotes[2]["claim_no"] == "F03"


@pytest.mark.asyncio
async def test_literature_match_tiers(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    with pytest.raises(PharmaTranslatorError, match="档位无效"):
        await service.run_literature_match(
            username="workflow-user", project_id=project["project_id"], tier="bad"
        )
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"], tier="standard"
    )
    notice = project["literature"]["tier_notice"]
    assert "PubMed 补证未执行" in notice
    assert "CNKI" not in notice
    assert project["literature"]["tier"] == "standard"


@pytest.mark.asyncio
async def test_literature_match_uses_local_knowledge_base(tmp_path: Path):
    """知识库证据：检索命中作为引用，按命名推断文献类型参与优先级。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)

    async def fake_retrieve(query, kb_ids, kb_names, top_m_final, **_kwargs):
        assert query
        return {
            "results": [
                {
                    "chunk_id": "c1",
                    "doc_id": "d1",
                    "kb_id": kb_ids[0],
                    "kb_name": "企业药典库",
                    "doc_name": "安神补脑液质量标准研究",
                    "content": "安神补脑液：生精补髓，益气养血，强脑安神。",
                    "score": 0.91,
                    "metadata": {},
                }
            ]
        }

    service.core_lifecycle = SimpleNamespace(
        kb_manager=SimpleNamespace(retrieve=fake_retrieve)
    )
    project = await service.run_literature_match(
        username="workflow-user",
        project_id=project["project_id"],
        kb_ids=["kb-1"],
    )
    assert project["literature"]["kb_ids"] == ["kb-1"]
    efficacy = next(
        claim
        for claim in project["literature_claims"]
        if claim["claim_type"] == "efficacy"
    )
    kb_citations = [
        citation
        for citation in efficacy["citations"]
        if citation["source_channel"] == "knowledge_base"
    ]
    # 药典库与说明书各自支持同一卖点，合计两条。
    assert kb_citations
    assert kb_citations[0]["source_kind"] == "pharmacopoeia"
    assert "企业药典库" in kb_citations[0]["source_label"]
    assert efficacy["evidence_level"] == "strong"
    assert efficacy["evidence_summary"]["documents"] == 2


@pytest.mark.asyncio
async def test_rework_to_literature_step_resets_validation(tmp_path: Path):
    """返工到第 3 步：清空下游卖点与红线清单，保留文献文件，可重新验证。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    project = await _pass_literature(service, project)
    assert project["claims"]

    project = _workflow_action(
        service, project, "rework", {"target_step": 3}, "医学部要求补充文献"
    )
    assert project["workflow"]["current_step"] == 3
    assert project["claims"] == []
    assert project["unusable_claims"] == []
    assert all(not claim["accepted"] for claim in project["literature_claims"])
    project = await _pass_literature(service, project)
    assert project["workflow"]["current_step"] == 4


@pytest.mark.asyncio
async def test_literature_match_ai_analysis_applies_guardrails(tmp_path: Path):
    """本地 AI 分析：只依据召回引用给出建议；上调封顶、下调可至 none、伪造引用被忽略。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)

    # 先跑一遍确定性匹配拿到 claim_no 与 citation_id
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    claims = project["literature_claims"]
    efficacy = next(c for c in claims if c["claim_type"] == "efficacy")
    otc = next(c for c in claims if c["text"] == "OTC")
    approval = next(c for c in claims if "国药准字" in c["text"])
    efficacy_cite = efficacy["citations"][0]["citation_id"]

    ai_output = {
        "claims": [
            {
                "claim_no": efficacy["claim_no"],
                "level": "strong",
                "citation_ids": [efficacy_cite],
                "reason": "说明书直接支撑该功效表述",
                "verdict_note": "说明书原文直接引用",
                "expression_rule": "仅按说明书功效表述，禁延伸具体病症",
            },
            {
                "claim_no": otc["claim_no"],
                "level": "none",
                "citation_ids": [],
                "reason": "引用仅为产品分类信息，不构成卖点证据",
                "verdict_note": "所给引用均不支撑该卖点",
                "disposal": "永久禁用",
            },
            {
                "claim_no": approval["claim_no"],
                "level": "strong",
                "citation_ids": ["claim-bogus-cite-99"],
                "reason": "引用不存在，应被忽略",
            },
        ]
    }
    _attach_models(service, [_JsonChatProvider(ai_output)])
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    claims = {c["claim_no"]: c for c in project["literature_claims"]}

    efficacy_after = claims[efficacy["claim_no"]]
    # 说明书为人工校对来源，确定性等级为 weak；AI 建议 strong 不得上调
    assert efficacy_after["evidence_level"] == "weak"
    assert not efficacy_after.get("ai_adjusted")
    assert efficacy_after["ai_analysis"]["suggested_level"] == "strong"
    assert "kimi" in efficacy_after["ai_analysis"]["model_provider"]
    # 模型建议未被采纳时，判定说明和话术须跟随最终等级
    assert "弱化表述" in efficacy_after["verdict_note"]
    assert (
        efficacy_after["triple_card"]["verdict_note"] == efficacy_after["verdict_note"]
    )

    otc_after = claims[otc["claim_no"]]
    # 说明书载明的卖点：AI 判 none 也只能下调到 🟡 弱证据
    assert otc_after["evidence_level"] == "weak"
    assert otc_after["ai_analysis"]["suggested_level"] == "none"
    assert not otc_after["disposal"].endswith("永久禁用")

    approval_after = claims[approval["claim_no"]]
    # 模型引用了不存在的 citation_id → 建议整体忽略
    assert "ai_analysis" not in approval_after
    assert approval_after["evidence_level"] == "weak"
    # 未获模型建议的卖点回退为确定性判定说明
    assert approval_after["verdict_note"] == "仅有 1 条独立证据，须弱化表述"
    # 每条卖点匹配后都有判定说明与表述边界（对齐三色标签表）
    assert all(c["verdict_note"] and c["expression_rule"] for c in claims.values())

    assert "kimi" in project["literature"]["ai_notice"]

    # 说明书卖点为 🟡，可直接确认进入下一步
    restored = _workflow_action(
        service,
        project,
        "confirm_literature",
        {
            "claims": [
                (
                    {**c, "accepted": True}
                    if c["claim_no"] == otc["claim_no"]
                    else {
                        **c,
                        "accepted": c["evidence_level"] in {"strong", "weak"}
                        and bool(c["citations"]),
                    }
                )
                for c in project["literature_claims"]
            ],
            "signoff": LITERATURE_SIGNOFF,
        },
    )
    assert restored["workflow"]["current_step"] == 4
    otc_final = next(c for c in restored["claims"] if c["claim_id"] == otc["claim_id"])
    assert otc_final["evidence_level"] == "weak"
    # 人工恢复为弱证据后：判定说明按新等级确定性重算，处置清空
    otc_lit = next(
        c for c in restored["literature_claims"] if c["claim_id"] == otc["claim_id"]
    )
    assert otc_lit["verdict_note"] == "仅有 1 条独立证据，须弱化表述"
    assert otc_lit["disposal"] == ""
    assert "disposal" not in otc_final["triple_card"]


@pytest.mark.asyncio
async def test_literature_match_ai_failure_keeps_deterministic_results(tmp_path: Path):
    """模型调用失败：保留确定性匹配结果并如实提示，不伪装 AI 结论。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    _attach_models(service, [FakeChatProvider(failure=TimeoutError("timeout"))])
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    assert "模型分析未完成" in project["literature"]["ai_notice"]
    assert project["literature"]["matched_at"]
    efficacy = next(
        c for c in project["literature_claims"] if c["claim_type"] == "efficacy"
    )
    assert efficacy["evidence_level"] == "weak"
    assert "ai_analysis" not in efficacy
    # 模型不可用时仍输出确定性判定说明/表述边界
    assert efficacy["verdict_note"] == "仅有 1 条独立证据，须弱化表述"
    assert efficacy["expression_rule"]


@pytest.mark.asyncio
async def test_literature_match_ai_writes_triple_card_copies(tmp_path: Path):
    """本地模型生成三联卡话术：合规话术过红线词护栏，🔴 卖点不生成话术。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    claims = {c["claim_no"]: c for c in project["literature_claims"]}
    efficacy = next(c for c in claims.values() if c["claim_type"] == "efficacy")
    approval = next(c for c in claims.values() if "国药准字" in c["text"])
    assert efficacy["triple_card"]["copy_source"] == "template"

    copy_output = {
        "cards": [
            {
                "claim_no": efficacy["claim_no"],
                "compliant_copy": "批准功效写得明明白白，状态调理看这里 ✅",
                "violation_copy": "喝了三天头不晕了/贫血喝它 ❌",
            },
            {
                "claim_no": approval["claim_no"],
                "compliant_copy": "治疗失眠效果显著，见效快",  # 红线词 → 回退模板
                "violation_copy": "国家批准的特效药 ❌",
            },
        ]
    }
    provider = _SeqChatProvider([{"claims": []}, copy_output])
    _attach_models(service, [provider])
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    claims = {c["claim_no"]: c for c in project["literature_claims"]}

    efficacy_after = claims[efficacy["claim_no"]]
    assert efficacy_after["triple_card"]["compliant_copy"] == (
        "批准功效写得明明白白，状态调理看这里 ✅"
    )
    assert efficacy_after["triple_card"]["violation_copy"] == (
        "喝了三天头不晕了/贫血喝它 ❌"
    )
    assert efficacy_after["triple_card"]["copy_source"] == "ai"

    approval_after = claims[approval["claim_no"]]
    # 合规话术命中红线词 → 保留确定性模板；违规警示仍可采用
    assert approval_after["triple_card"]["compliant_copy"].startswith("国药准字")
    assert approval_after["triple_card"]["copy_source"] == "template"
    assert approval_after["triple_card"]["violation_copy"] == "国家批准的特效药 ❌"
    assert "三联卡话术 1 条由本地模型生成" in project["literature"]["ai_notice"]


@pytest.mark.asyncio
async def test_kb_retrieval_query_includes_recognized_product_name(tmp_path: Path):
    """知识库检索必须带入第 1 步图片识别出的药品名。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    queries: list[str] = []

    async def fake_retrieve(query, kb_ids, kb_names, top_m_final, **_kwargs):
        queries.append(query)
        return {"results": []}

    service.core_lifecycle = SimpleNamespace(
        kb_manager=SimpleNamespace(retrieve=fake_retrieve)
    )
    project = await service.run_literature_match(
        username="workflow-user",
        project_id=project["project_id"],
        kb_ids=["kb-1"],
    )
    assert queries
    assert all("安神补脑液" in query for query in queries)
    # 未配置生成模型时如实降级提示
    assert "未配置可用的生成模型" in project["literature"]["ai_notice"]


@pytest.mark.asyncio
async def test_confirm_profile_drops_manually_filled_unsourced_items(
    tmp_path: Path,
):
    """手工补录的字段没有原文来源：确认档案后自动过滤这些条目并全部确认，
    多维拆解步骤已移除，不得再要求前端提交 confirm_dimensions。"""
    service = PharmaTranslatorService(tmp_path)
    # 说明书缺批准文号、批文类型与适用人群
    text = """
OTC
【药品名称】安神补脑液
【功能主治】生精补髓，益气养血，强脑安神。用于肾精不足、气血两亏所致的头晕、乏力、健忘、失眠。
【规格】每支装10毫升
【用法用量】口服。一次10毫升，一日2次。
【不良反应】尚不明确。
"""
    project = await _new_project(service, text)
    fields = _confirm_all_fields(project)
    manual_values = {
        "approval_number": "国药准字Z22000001",
        "approval_type": "药品批准文号",
        "audience": "成年气血不足人群",
    }
    for field in fields:
        if field["field_code"] in manual_values:
            field["value"] = manual_values[field["field_code"]]
            field["confirmed"] = True
            field["source_type"] = "manual_input"
            field["source_text"] = ""
    project = _workflow_action(service, project, "confirm_profile", {"fields": fields})
    assert project["workflow"]["current_step"] == 3
    # 无来源条目已自动移出多维卡片，不再阻塞也不会进入卖点候选
    remaining_labels = {
        item["label"]
        for dimension in project["dimensions"]
        for item in dimension["items"]
    }
    assert "适用人群" not in remaining_labels
    assert "批准文号" not in remaining_labels
    assert all(
        str(item.get("source_text") or "").strip()
        for dimension in project["dimensions"]
        for item in dimension["items"]
    )
    assert all(
        item["confirmed"]
        for dimension in project["dimensions"]
        for item in dimension["items"]
    )
    assert all(constraint["confirmed"] for constraint in project["safety_constraints"])
    assert project["literature_claims"]


async def _drive_to_step3(service: PharmaTranslatorService) -> dict:
    project = await _new_evidence_project(service)
    return _workflow_action(
        service,
        project,
        "confirm_profile",
        {"fields": _confirm_all_fields(project)},
    )


@pytest.mark.asyncio
async def test_competitor_confirmation_preserves_restriction_wording_without_inference(
    tmp_path: Path,
):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    efficacy = {
        "claim_id": "claim-efficacy-positive",
        "claim_no": "F01",
        "claim_type": "efficacy",
        "text": "消炎止痒",
        "source_field": "indications",
        "source_text": "功能主治：消炎止痒。",
        "source_channel": "leaflet",
        "literature_confirmed": True,
        "accepted": True,
        "evidence_level": "strong",
        "citations": [
            {
                "source_channel": "leaflet",
                "document_key": "leaflet-document",
                "excerpt": "功能主治：消炎止痒。",
            },
            {
                "source_channel": "uploaded",
                "document_key": "clinical-document",
                "excerpt": "临床研究观察消炎止痒。",
            },
        ],
    }
    restriction = {
        "claim_id": "claim-audience-restriction",
        "claim_no": "F02",
        "claim_type": "audience",
        "text": "【禁忌】孕妇禁用；【注意事项】过敏体质者慎用",
        "source_field": "audience",
        "source_channel": "leaflet",
        "literature_confirmed": True,
        "accepted": True,
        "evidence_level": "strong",
        "citations": [
            {
                "source_channel": "leaflet",
                "document_key": "leaflet-document",
                "excerpt": "【禁忌】孕妇禁用；【注意事项】过敏体质者慎用",
            },
            {
                "source_channel": "uploaded",
                "document_key": "clinical-document",
                "excerpt": "【禁忌】孕妇禁用；【注意事项】过敏体质者慎用",
            },
        ],
    }
    project["claims"] = [efficacy, restriction]
    project["literature_claims"] = [efficacy, restriction]
    project["literature"]["matched_at"] = "2026-12-21T00:00:00Z"
    project["workflow"]["current_step"] = 4
    project["competitor"] = {
        "items": [
            {
                "item_id": "review-1",
                "kind": "review",
                "platform": "jd",
                "text": "半夜皮肤不舒服醒来，第二天上班担心没精神",
                "likes": 200,
            },
            {
                "item_id": "product-1",
                "kind": "product",
                "platform": "jd",
                "title": "同类商品详情",
                "text": "商品信息与使用说明",
            },
        ],
        "analysis": {
            "gap_map": [
                {
                    "gap_id": "G01",
                    "scene": "夜间困扰",
                    "opportunity": "待核对竞品是否回应夜间体验",
                    "suggested_priority": "P0",
                    "priority": "",
                    "selected": False,
                    "item_ids": ["review-1", "product-1"],
                }
            ],
            "competitor_signals": [],
        },
        "analysis_stale": False,
    }
    service._write_project(
        service._project_dir("workflow-user", project["project_id"]), project
    )

    saved = _workflow_action(
        service,
        project,
        "confirm_competitor",
        {"gaps": [{"gap_id": "G01", "selected": True, "priority": "P0"}]},
    )
    assert saved["workflow"]["current_step"] == 5
    assert saved["competitor"]["confirmed_at"]
    assert len(saved["scenes"]) < 8
    assert all(len(scene.get("user_voices") or []) < 6 for scene in saved["scenes"])
    audience = next(
        claim for claim in saved["claims"] if claim["claim_type"] == "audience"
    )
    original = next(
        claim for claim in project["claims"] if claim["claim_type"] == "audience"
    )
    assert audience["text"] == original["text"]
    assert audience["source_field"] == original["source_field"]
    assert not audience.get("medical_confirmed")


@pytest.mark.asyncio
async def test_competitor_confirmation_preserves_restriction_fields_without_inference(
    tmp_path: Path,
):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    positive_efficacy = {
        "claim_id": "claim-efficacy-positive",
        "claim_no": "F01",
        "claim_type": "efficacy",
        "text": "消炎止痒",
        "source_field": "indications",
        "source_text": "功能主治：消炎止痒。",
        "source_channel": "leaflet",
        "literature_confirmed": True,
        "accepted": True,
        "evidence_level": "strong",
        "citations": [
            {
                "source_channel": "leaflet",
                "document_key": "leaflet-document",
                "excerpt": "功能主治：消炎止痒。",
            },
            {
                "source_channel": "uploaded",
                "document_key": "clinical-document",
                "excerpt": "临床研究观察消炎止痒。",
            },
        ],
    }
    restrictive_audience = {
        "claim_id": "claim-audience-restriction",
        "claim_no": "F02",
        "claim_type": "audience",
        "text": "孕妇",
        "source_field": "contraindications",
        "source_channel": "leaflet",
        "literature_confirmed": True,
        "accepted": True,
        "evidence_level": "strong",
        "citations": [
            {
                "source_channel": "leaflet",
                "document_key": "leaflet-document",
                "excerpt": "【禁忌】孕妇禁用；【注意事项】过敏体质者慎用",
            },
            {
                "source_channel": "uploaded",
                "document_key": "clinical-document",
                "excerpt": "【禁忌】孕妇禁用；【注意事项】过敏体质者慎用",
            },
        ],
    }
    project["claims"] = [positive_efficacy, restrictive_audience]
    project["literature_claims"] = [positive_efficacy, restrictive_audience]
    project["literature"]["matched_at"] = "2026-12-21T00:00:00Z"
    project["workflow"]["current_step"] = 4
    project["competitor"] = {
        "items": [
            {
                "item_id": "review-1",
                "kind": "review",
                "platform": "jd",
                "text": "半夜皮肤不舒服醒来，第二天上班担心没精神",
                "likes": 200,
            },
            {
                "item_id": "product-1",
                "kind": "product",
                "platform": "jd",
                "title": "同类商品详情",
                "text": "商品信息与使用说明",
            },
        ],
        "analysis": {
            "gap_map": [
                {
                    "gap_id": "G01",
                    "scene": "夜间困扰",
                    "opportunity": "待核对竞品是否回应夜间体验",
                    "suggested_priority": "P0",
                    "priority": "",
                    "selected": False,
                    "item_ids": ["review-1", "product-1"],
                }
            ],
            "competitor_signals": [],
        },
        "analysis_stale": False,
    }
    service._write_project(
        service._project_dir("workflow-user", project["project_id"]), project
    )

    saved = _workflow_action(
        service,
        project,
        "confirm_competitor",
        {"gaps": [{"gap_id": "G01", "selected": True, "priority": "P0"}]},
    )
    assert saved["workflow"]["current_step"] == 5
    assert saved["competitor"]["confirmed_at"]
    assert len(saved["scenes"]) < 8
    assert all(len(scene.get("user_voices") or []) < 6 for scene in saved["scenes"])
    audience = next(
        claim for claim in saved["claims"] if claim["claim_type"] == "audience"
    )
    original = next(
        claim for claim in project["claims"] if claim["claim_type"] == "audience"
    )
    assert audience["text"] == original["text"]
    assert audience["source_field"] == original["source_field"]
    assert not audience.get("medical_confirmed")


@pytest.mark.asyncio
async def test_user_voices_import_validation_deduplication_and_terminal_gate(
    tmp_path: Path, monkeypatch
):
    """用户原话带来源声明导入，保留校验、去重和终止状态限制。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)
    with pytest.raises(PharmaTranslatorError, match="请先完成产品档案确认"):
        service.add_user_voices(
            username="workflow-user",
            project_id=project["project_id"],
            voices=[
                {"text": "又到3点了还睡不着", "source": "小红书评论抽样（已获授权）"}
            ],
        )

    project = await _drive_to_step3(service)
    with pytest.raises(PharmaTranslatorError, match="来源声明"):
        service.add_user_voices(
            username="workflow-user",
            project_id=project["project_id"],
            voices=[{"text": "又到3点了还睡不着", "source": ""}],
        )
    project = service.add_user_voices(
        username="workflow-user",
        project_id=project["project_id"],
        voices=[
            {
                "text": "又到3点了还睡不着，脑子停不下来",
                "source": "小红书评论抽样（已获授权）",
            },
            {"text": "一换季办公室感冒就有我", "source": "小红书评论抽样（已获授权）"},
            {"text": "站起来头晕要扶桌子", "source": "电商评论导出（已授权）"},
        ],
    )
    assert len(project["user_voices_pool"]) == 3
    with pytest.raises(PharmaTranslatorError, match="没有新增用户原话"):
        service.add_user_voices(
            username="workflow-user",
            project_id=project["project_id"],
            voices=[
                {
                    "text": "又到3点了还睡不着，脑子停不下来",
                    "source": "小红书评论抽样（已获授权）",
                }
            ],
        )

    project = await _pass_literature(service, project)
    project = await _pass_competitor(service, project, monkeypatch)
    assert project["workflow"]["current_step"] == 6
    assert 8 <= len(project["scenes"]) <= 12
    voice_id = project["user_voices_pool"][0]["voice_id"]
    project = service.remove_user_voice(
        username="workflow-user",
        project_id=project["project_id"],
        voice_id=voice_id,
    )
    assert len(project["user_voices_pool"]) == 2
    assert 8 <= len(project["scenes"]) <= 12
    project = service.add_user_voices(
        username="workflow-user",
        project_id=project["project_id"],
        voices=[{"text": "补充导入另一条原评论", "source": "知乎回答抽样（已授权）"}],
    )
    assert len(project["user_voices_pool"]) == 3
    project["workflow"]["status"] = "terminated"
    service._write_project(
        service._project_dir("workflow-user", project["project_id"]), project
    )
    with pytest.raises(PharmaTranslatorError, match="已终止"):
        service.add_user_voices(
            username="workflow-user",
            project_id=project["project_id"],
            voices=[{"text": "不应写入终止项目", "source": "知乎回答抽样（已授权）"}],
        )


# ---------------- 合规过滤引擎（中睿知识库 + 三层规则 + 合规部签字） ----------------

SAFE_TAIL = "效果因个体差异而不同；使用前请阅读完整说明书，如有疑问请咨询医师或药师。"


def _content(body: str, platform: str = "公众号", content_id: str = "c-1") -> dict:
    return {
        "content_id": content_id,
        "platform": platform,
        "title": "健康信息卡",
        "body": body,
        "fact_sentences": [{"claim_id": "claim-1", "text": "说明书事实"}],
        "claim_ids": ["claim-1"],
    }


def _scan(service, body, *, product_type="OTC", platform="公众号"):
    return service._scan_content_compliance(
        _content(body, platform),
        product_type=product_type,
        valid_claim_ids={"claim-1"},
    )


def _levels(risks: list[dict]) -> dict[str, str]:
    return {risk["rule_id"]: risk["level"] for risk in risks}


def test_compliance_three_tier_rules_and_labels(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    # ✅ 合规：带免责声明与个体差异
    assert _scan(service, "有助于睡眠。" + SAFE_TAIL) == []

    # 🔴 一级红线：OTC 绝对化疗效
    risks = _scan(service, "药到病除，立竿见影。" + SAFE_TAIL)
    assert _levels(risks)["rule_cure_001"] == "block"
    assert {r["matched_text"] for r in risks if r["rule_id"] == "rule_cure_001"} >= {
        "药到病除",
        "立竿见影",
    }
    # 保健品禁用治疗/预防疾病，OTC 不适用该条
    assert (
        _levels(_scan(service, "可治疗失眠" + SAFE_TAIL, product_type="保健食品"))[
            "rule_health_food_001"
        ]
        == "block"
    )
    assert "rule_health_food_001" not in _levels(
        _scan(service, "可治疗失眠" + SAFE_TAIL)
    )
    assert "rule_device_001" in _levels(
        _scan(service, "保证永不复发" + SAFE_TAIL, product_type="医疗器械")
    )
    assert "rule_non_medical_001" in _levels(
        _scan(service, "专业消炎" + SAFE_TAIL, product_type="消字号")
    )

    # 🟡 二级谨慎：缺免责声明 / 个体差异 / 疑问句 / 医师出镜
    levels = _levels(_scan(service, "专治失眠，医生推荐。"))
    assert levels["caution_disclaimer_001"] == "caution"
    assert levels["caution_individual_001"] == "caution"
    assert levels["caution_question_001"] == "caution"
    assert levels["caution_doctor_001"] == "caution"

    # 平台规则分平台维护：小红书禁止站外导流，公众号不命中该条
    assert "platform_xhs_001" in _levels(
        _scan(service, "私信我" + SAFE_TAIL, platform="小红书")
    )
    assert "platform_xhs_001" not in _levels(_scan(service, "私信我" + SAFE_TAIL))

    # 🟢 三级替换不影响三色标签
    risks = _scan(service, "对睡眠有效。" + SAFE_TAIL)
    assert [(r["level"], r["replacement"]) for r in risks] == [
        ("replace", "可能有帮助")
    ]
    contents = [_content("x", content_id="c-1"), _content("y", content_id="c-2")]
    summary = service._apply_compliance_labels(
        contents,
        risks + [{**risks[0], "content_id": "c-2", "level": "block", "risk_id": "r2"}],
    )
    assert summary == {"pass": 1, "caution": 0, "blocked": 1}
    assert contents[0]["compliance_label_text"].startswith("✅")
    assert contents[1]["status"] == "blocked"

    # RX 大众平台直接拦截，只走患者管理路径
    report = service._rx_block_report(["小红书"])
    assert report["status"] == "blocked"
    assert report["patient_management_only"] is True


def _review_data(service, body: str) -> dict:
    content = _content(body)
    data = {
        "product_type": "OTC",
        "claims": [{"claim_id": "claim-1", "medical_confirmed": True}],
        "contents": [content],
    }
    data["compliance"] = service._scan_compliance(data)
    return data


def _review_payload(data: dict, decision: str = "keep", **extra) -> dict:
    return {
        "signer_name": "张合规",
        "signer_title": "合规部经理",
        "citation_covered": True,
        "reviews": {
            risk["risk_id"]: {"decision": decision, "note": "已逐条复核"}
            for risk in data["compliance"]["risks"]
        },
        **extra,
    }


def test_compliance_confirmation_gates_and_signed_record(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)

    def confirm(data, payload):
        return service._confirm_compliance_review(
            data, username="u", payload=payload, comment=""
        )

    # 违规拦截不能绕过
    blocked = _review_data(service, "根治失眠。" + SAFE_TAIL)
    with pytest.raises(PharmaTranslatorError, match="不能绕过"):
        confirm(blocked, _review_payload(blocked))

    data = _review_data(service, "对睡眠有效，治失眠。" + SAFE_TAIL)
    assert data["compliance"]["status"] == "caution"
    with pytest.raises(PharmaTranslatorError, match="不可代签"):
        confirm(data, _review_payload(data, on_behalf=True))
    with pytest.raises(PharmaTranslatorError, match="合规部"):
        confirm(data, {**_review_payload(data), "signer_title": "市场部"})
    with pytest.raises(PharmaTranslatorError, match="文献引证"):
        confirm(data, {**_review_payload(data), "citation_covered": False})
    with pytest.raises(PharmaTranslatorError, match="未逐条处理"):
        confirm(data, {**_review_payload(data), "reviews": {}})
    caution_without_note = _review_payload(data)
    for review in caution_without_note["reviews"].values():
        review["note"] = ""
    with pytest.raises(PharmaTranslatorError, match="未逐条处理"):
        confirm(data, caution_without_note)
    stale = json.loads(json.dumps(data))
    stale["compliance"]["kb_version"] = "zr-compliance-kb-2020.01"
    with pytest.raises(PharmaTranslatorError, match="未同步"):
        confirm(stale, _review_payload(stale))

    approval = confirm(data, _review_payload(data, decision="adopt"))
    record = approval["record"]
    assert record["record_id"].startswith("ZR-CR-")
    assert record["kb_version"] == data["compliance"]["kb_version"]
    assert record["retrieval_date"] == data["compliance"]["scanned_at"]
    assert record["signer_name"] == "张合规"
    assert record["replace_adopted"] == 1
    assert record["caution_reviewed"] == 1
    assert "中睿" in record["kb_builder"]
    # 采纳的替换建议已写回正文
    assert "可能有帮助" in data["contents"][0]["body"]


async def _content_ready_project(service, body: str, product_type="OTC") -> dict:
    project = await _new_project(service)
    project_dir, data = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    data["product_type"] = product_type
    data["workflow"]["current_step"] = 9
    data["workflow"]["state"] = "COMPLIANCE_CONFIRMATION"
    data["claims"] = [{"claim_id": "claim-1", "medical_confirmed": True}]
    data["contents"] = [_content(body)]
    data["compliance"] = service._scan_compliance(data)
    service._write_project(project_dir, data)
    return service.get_project("workflow-user", project["project_id"])


@pytest.mark.asyncio
async def test_compliance_review_with_kb_and_model_only_adds_risks(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _content_ready_project(service, "对睡眠有帮助。" + SAFE_TAIL)
    assert project["compliance"]["status"] == "clear"

    queries = []

    async def fake_retrieve(query, kb_ids, kb_names, top_m_final, **_kwargs):
        queries.append(query)
        return {
            "results": [
                {
                    "kb_name": "企业合规库",
                    "doc_name": "OTC 广告禁用语清单",
                    "content": "OTC 广告不得暗示对睡眠有帮助以外的功效。",
                    "score": 0.8,
                }
            ]
        }

    provider = _JsonChatProvider(
        {
            "findings": [
                {
                    "content_id": "c-1",
                    "level": "caution",
                    "matched_text": "对睡眠有帮助",
                    "message": "功效暗示需人工复核",
                    "legal_basis": "《药品广告审查发布标准》",
                    "suggestion": "改为说明书原文",
                    "kb_refs": ["kb-1", "kb-404"],
                },
                {
                    "content_id": "c-1",
                    "level": "block",
                    "matched_text": "原文中不存在的片段",
                },
                {"content_id": "c-404", "level": "block", "matched_text": "对睡眠"},
                {"content_id": "c-1", "level": "pass", "matched_text": "对睡眠"},
            ]
        }
    )
    _attach_models(service, [provider])
    service.core_lifecycle.kb_manager = SimpleNamespace(retrieve=fake_retrieve)
    project = await service.run_compliance_review(
        username="workflow-user",
        project_id=project["project_id"],
        kb_ids=["kb-a"],
    )
    assert queries
    prompt = json.loads(provider.calls[0]["prompt"])
    assert prompt["knowledge_base"][0]["kb_ref"] == "kb-1"
    compliance = project["compliance"]
    assert compliance["status"] == "caution"
    ai_risks = [r for r in compliance["risks"] if r["source"] == "ai"]
    assert len(ai_risks) == 1
    assert "企业合规库/OTC 广告禁用语清单" in ai_risks[0]["legal_basis"]
    assert compliance["ai_review"]["kb_hits"][0]["kb_name"] == "企业合规库"
    assert compliance["ai_review"]["finding_count"] == 1
    assert project["contents"][0]["compliance_label"] == "caution"

    # 签字凭证的检索日期取自本次知识库检索
    project = _workflow_action(service, project, "market_confirm")
    project = _workflow_action(
        service, project, "compliance_confirm", _compliance_payload(project)
    )
    record = project["approvals"]["compliance"]["record"]
    assert record["retrieval_date"] == compliance["ai_review"]["retrieved_at"]


@pytest.mark.asyncio
async def test_compliance_review_keeps_rule_hits_when_model_missing(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _content_ready_project(service, "根治失眠")
    _attach_models(service, [])
    project = await service.run_compliance_review(
        username="workflow-user", project_id=project["project_id"]
    )
    assert project["compliance"]["status"] == "blocked"
    assert "未配置" in project["compliance"]["ai_review"]["notice"]
    assert project["workflow"]["step_status"]["9"] == "blocked"
    cross = project["compliance"]["cross_validation"]
    assert "中睿" in cross["baseline"]
    assert cross["engine"] == ""
    assert "未配置可用的 AI 搜索" in cross["notice"]
    assert cross["summary"]["rule_only"] >= 1
    assert cross["conclusion"] == "AI 搜索未完成，结果以中睿合规底座为准"


@pytest.mark.asyncio
async def test_compliance_review_auto_kb_and_rule_fallback(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _content_ready_project(service, "根治失眠")
    used_ids: list = []

    async def fake_retrieve(**kwargs):
        used_ids.append(kwargs.get("kb_ids"))
        return {
            "results": [
                {
                    "content": "广告禁用语：根治、治愈",
                    "kb_name": "企业合规库",
                    "doc_name": "禁用语清单",
                    "score": 0.9,
                }
            ]
        }

    class DeadProvider:
        provider_config = {"id": "dead", "type": "openai"}

        async def text_chat(self, **_):
            raise asyncio.TimeoutError()

    _attach_models(service, [DeadProvider()])
    service.core_lifecycle.kb_manager = SimpleNamespace(
        retrieve=fake_retrieve, kb_insts={"kb-auto": SimpleNamespace(init_error=None)}
    )
    project = await service.run_compliance_review(
        username="workflow-user", project_id=project["project_id"], ai_search=False
    )
    review = project["compliance"]["ai_review"]
    assert used_ids and used_ids[0] == ["kb-auto"]
    assert review["kb_auto"] is True
    assert "结合规则引擎重新生成" in review["notice"]
    assert any(
        "企业合规库/禁用语清单" in r["legal_basis"]
        for r in project["compliance"]["risks"]
    )


class _SeqChatProvider(_JsonChatProvider):
    """按调用顺序返回不同 JSON。"""

    def __init__(self, outputs):
        super().__init__(outputs[0])
        self.outputs = list(outputs)

    async def text_chat(self, **kwargs):
        self.calls.append(kwargs)
        output = self.outputs[min(len(self.calls), len(self.outputs)) - 1]
        return SimpleNamespace(completion_text=json.dumps(output, ensure_ascii=False))


_SEARCH_ROWS = [
    {
        "title": "广告法第十六条",
        "url": "https://www.samr.gov.cn/ad16",
        "snippet": "药品广告不得含有表示功效、安全性的断言或者保证，不得使用根治等用语",
        "query": "q1",
    },
    {
        "title": "药品广告审查发布标准",
        "url": "https://www.nmpa.gov.cn/std",
        "snippet": "不得含有暗示功效的表述",
        "query": "q2",
    },
    {
        "title": "重复",
        "url": "https://www.samr.gov.cn/ad16",
        "snippet": "",
        "query": "q3",
    },
    {"title": "无效链接", "url": "javascript:alert(1)", "snippet": "", "query": "q4"},
]


@pytest.mark.asyncio
async def test_compliance_cross_validation_with_ai_search(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _content_ready_project(
        service, "根治失眠。对睡眠有帮助。" + SAFE_TAIL
    )
    rule_risk = next(
        r for r in project["compliance"]["risks"] if r["matched_text"] == "根治"
    )
    provider = _SeqChatProvider(
        [
            {"findings": []},
            {
                "confirmations": [
                    {
                        "risk_id": rule_risk["risk_id"],
                        "refs": ["web-1", "web-99"],
                        "note": "广告法佐证",
                    },
                    {"risk_id": "unknown", "refs": ["web-1"]},
                ],
                "new_findings": [
                    {
                        "content_id": "c-1",
                        "level": "caution",
                        "matched_text": "对睡眠有帮助",
                        "message": "功效暗示",
                        "legal_basis": "《药品广告审查发布标准》",
                        "suggestion": "改为说明书原文",
                        "refs": ["web-2"],
                    },
                    {
                        "content_id": "c-1",
                        "level": "block",
                        "matched_text": "对睡眠有帮助",
                    },
                    {
                        "content_id": "c-1",
                        "level": "block",
                        "matched_text": "不存在",
                        "refs": ["web-1"],
                    },
                ],
            },
        ]
    )
    _attach_models(service, [provider])
    searched = []

    async def fake_search(queries):
        searched.extend(queries)
        return list(_SEARCH_ROWS), "Tavily", ""

    service._run_configured_web_search = fake_search
    project = await service.run_compliance_review(
        username="workflow-user", project_id=project["project_id"]
    )
    assert searched and len(searched) <= 5
    cross = project["compliance"]["cross_validation"]
    assert cross["engine"] == "Tavily" and cross["engine_type"] == "web_search"
    assert [s["ref"] for s in cross["sources"]] == ["web-1", "web-2"]
    by_risk = {item["risk_id"]: item for item in cross["items"]}
    assert by_risk[rule_risk["risk_id"]]["verdict"] == "consistent"
    assert by_risk[rule_risk["risk_id"]]["search_refs"] == ["web-1"]
    ai_only = [i for i in cross["items"] if i["verdict"] == "ai_only"]
    assert len(ai_only) == 1 and ai_only[0]["matched_text"] == "对睡眠有帮助"
    search_risks = [
        r for r in project["compliance"]["risks"] if r["source"] == "ai_search"
    ]
    assert len(search_risks) == 1
    assert "AI搜索·药品广告审查发布标准" in search_risks[0]["legal_basis"]
    # 中睿底座的红线不被撤销
    assert project["compliance"]["status"] == "blocked"
    assert "双方一致 1 项" in cross["conclusion"]


@pytest.mark.asyncio
async def test_compliance_cross_validation_keyword_fallback_and_switch_off(
    tmp_path: Path,
):
    service = PharmaTranslatorService(tmp_path)
    project = await _content_ready_project(service, "根治失眠。" + SAFE_TAIL)
    _attach_models(service, [])

    async def fake_search(_queries):
        return list(_SEARCH_ROWS), "博查 AI 搜索", ""

    service._run_configured_web_search = fake_search
    result = await service.run_compliance_review(
        username="workflow-user", project_id=project["project_id"]
    )
    cross = result["compliance"]["cross_validation"]
    item = next(i for i in cross["items"] if i["matched_text"] == "根治")
    assert item["verdict"] == "consistent"
    assert item["note"] == "关键词比对佐证"

    result = await service.run_compliance_review(
        username="workflow-user", project_id=project["project_id"], ai_search=False
    )
    assert result["compliance"]["cross_validation"] is None


@pytest.mark.asyncio
async def test_compliance_expert_ticket_sla_and_answer(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _content_ready_project(service, "治失眠。" + SAFE_TAIL)
    risk_id = project["compliance"]["risks"][0]["risk_id"]
    with pytest.raises(PharmaTranslatorError, match="请填写"):
        await service.create_compliance_expert_ticket(
            username="workflow-user", project_id=project["project_id"], question=""
        )
    project = await service.create_compliance_expert_ticket(
        username="workflow-user",
        project_id=project["project_id"],
        question="“治失眠”改疑问句是否足够？",
        risk_ids=[risk_id, "unknown"],
    )
    ticket = project["compliance_tickets"][0]
    assert ticket["status"] == "open"
    assert ticket["risk_ids"] == [risk_id]
    from datetime import datetime

    created = datetime.fromisoformat(ticket["created_at"])
    due = datetime.fromisoformat(ticket["due_at"])
    assert (due - created).total_seconds() == 24 * 3600

    with pytest.raises(PharmaTranslatorError, match="不存在"):
        await service.answer_compliance_expert_ticket(
            username="workflow-user",
            project_id=project["project_id"],
            ticket_id="ZR-Q-NONE",
            answer="x",
            expert_name="y",
        )
    project = await service.answer_compliance_expert_ticket(
        username="workflow-user",
        project_id=project["project_id"],
        ticket_id=ticket["ticket_id"],
        answer="建议改为“失眠能用吗？”并补充说明书指引",
        expert_name="中睿王专家",
    )
    assert project["compliance_tickets"][0]["status"] == "answered"

    project = _workflow_action(service, project, "market_confirm")
    project = _workflow_action(
        service, project, "compliance_confirm", _compliance_payload(project)
    )
    record = project["approvals"]["compliance"]["record"]
    assert record["expert_ticket_ids"] == [ticket["ticket_id"]]


def test_compliance_knowledge_base_catalog(tmp_path: Path):
    catalog = PharmaTranslatorService(tmp_path).get_compliance_knowledge_base()
    assert "中睿" in catalog["builder"]
    assert len(catalog["layers"]) >= 5
    assert catalog["expert_sla_hours"] == 24
    assert {"original": "根治", "replacement": "改善"} in catalog["replacements"]
    assert "小红书" in catalog["platforms"]
    assert catalog["filter_rule_version"] == "zr-otc-filter-1.0"
    assert "广告法" in catalog["filter_basis"]
    assert {r["category"] for r in catalog["filter_redline_rules"]} >= {
        "off_label",
        "disparage",
        "silver_fear",
        "fake_data",
    }
    assert {"original": "提高血氧", "replacement": ""} in catalog["filter_replacements"]
    assert catalog["filter_notice"] == "请按药品说明书或者在药师指导下购买和使用"
    assert catalog["disposal_actions"]["takedown"] == "联系渠道下架"


# ---------------- Step 6 合规过滤引擎（竞品样本 + 品牌存量内容） ----------------

FILTER_NOTICE = "请按药品说明书或者在药师指导下购买和使用。OTC 国药准字Z22000001"
FILTER_INVENTORY = [
    {
        "inventory_id": "inv-00000000a1",
        "platform": "腾讯新闻",
        "channel": "腾讯新闻、抖音好物",
        "date": "2026-04-12",
        "title": "软文",
        "body": "每天一支，提高血氧，改善认知。",
    },
    {
        "inventory_id": "inv-00000000a2",
        "platform": "小红书",
        "date": "2026-09-02",
        "title": "素人帖",
        "body": "妈妈最近健忘，认不出人了。" + FILTER_NOTICE,
    },
    {
        "inventory_id": "inv-00000000a3",
        "platform": "抖音",
        "title": "大药房账号",
        "body": "口感酸甜。" + FILTER_NOTICE,
        "is_brand_matrix": True,
    },
    {
        "inventory_id": "inv-00000000a4",
        "platform": "小红书",
        "title": "KOC 分享",
        "body": "日常调理分享。" + FILTER_NOTICE,
        "is_koc": True,
    },
]


async def _filter_ready_project(service) -> dict:
    project = await _new_project(service)
    project_dir, data = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    data["product_type"] = "OTC"
    data["workflow"]["current_step"] = 6
    data["workflow"]["state"] = "COMPLIANCE_FILTER"
    service._write_project(project_dir, data)
    return service.get_project("workflow-user", project["project_id"])


async def _run_filter(service, project, inventory=FILTER_INVENTORY) -> dict:
    _attach_models(service, [])
    return await service.run_compliance_filter(
        username="workflow-user",
        project_id=project["project_id"],
        ai_search=False,
        inventory=[dict(item) for item in inventory],
    )


@pytest.mark.asyncio
async def test_compliance_filter_three_tier_disposal_and_mandatory(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _filter_ready_project(service)
    with pytest.raises(PharmaTranslatorError, match="没有可过滤"):
        await _run_filter(service, project, inventory=[])

    project = await _run_filter(service, project)
    state = project["compliance_filter"]
    assert state["status"] == "blocked"
    assert state["filter_rule_version"] == "zr-otc-filter-1.0"
    assert project["workflow"]["step_status"]["6"] == "blocked"
    risks = state["risks"]
    by_item = {}
    for risk in risks:
        by_item.setdefault(risk["content_id"], []).append(risk)

    # 🔴 超说明书功效 + 🟢 删除型替换
    soft = by_item["inv-00000000a1"]
    assert {"提高血氧", "改善认知"} <= {
        r["matched_text"] for r in soft if r["category"] == "off_label"
    }
    assert any(r["level"] == "replace" and r["delete_only"] for r in soft)
    # 🔴 银发恐惧营销
    assert any(r["category"] == "silver_fear" for r in by_item["inv-00000000a2"])

    # 5.2 存量处置清单
    actions = {d["inventory_id"]: d["action"] for d in state["disposals"]}
    assert actions == {
        "inv-00000000a1": "takedown",
        "inv-00000000a2": "stop_promotion",
        "inv-00000000a3": "full_review",
        "inv-00000000a4": "revise",
    }
    takedown = next(d for d in state["disposals"] if d["action"] == "takedown")
    assert takedown["location"] == "腾讯新闻、抖音好物（2026-04-12）"

    # 5.3 每篇强制要素
    mandatory = {m["inventory_id"]: m for m in state["mandatory_elements"]}
    assert mandatory["inv-00000000a1"]["passed"] is False
    assert mandatory["inv-00000000a3"]["passed"] is True
    koc = {c["code"]: c["passed"] for c in mandatory["inv-00000000a4"]["checks"]}
    assert koc["koc_real"] is False and koc["notice"] is True
    assert state["category_summary"]["off_label"]["block"] >= 2
    assert state["category_summary"]["mandatory"]["block"] >= 2
    labels = {i["inventory_id"]: i["label"] for i in state["inventory"]}
    assert labels["inv-00000000a1"] == "blocked"
    assert labels["inv-00000000a3"] == "pass"


@pytest.mark.asyncio
async def test_compliance_filter_off_label_exempts_leaflet_indications(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project = await _filter_ready_project(service)
    project = await _run_filter(
        service,
        project,
        inventory=[{"title": "说明书内", "body": "治失眠。" + FILTER_NOTICE}],
    )
    assert not [
        r for r in project["compliance_filter"]["risks"] if r["category"] == "off_label"
    ]


@pytest.mark.asyncio
async def test_compliance_filter_confirmation_gates_and_receipt(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _filter_ready_project(service)
    project = await _run_filter(service, project)

    def confirm(payload):
        return _workflow_action(service, project, "confirm_compliance_filter", payload)

    good = _compliance_filter_payload(project, decision="adopt")
    with pytest.raises(PharmaTranslatorError, match="不可代签"):
        confirm({**good, "on_behalf": True})
    with pytest.raises(PharmaTranslatorError, match="合规部"):
        confirm({**good, "signer_title": "市场部"})
    with pytest.raises(PharmaTranslatorError, match="未逐条处理"):
        confirm({**good, "reviews": {}})
    with pytest.raises(PharmaTranslatorError, match="广审"):
        confirm({**good, "ad_review_schedule": {"apply_date": "2026/12/01"}})

    # 存量被修改 / 规则版本未同步 → 强制返工
    project_dir, data = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    snapshot = json.loads(json.dumps(data))
    data["compliance_filter"]["inventory"][0]["body"] += "改过"
    service._write_project(project_dir, data)
    project = service.get_project("workflow-user", project["project_id"])
    with pytest.raises(PharmaTranslatorError, match="被修改"):
        confirm(good)
    data = json.loads(json.dumps(snapshot))
    data["compliance_filter"]["filter_rule_version"] = "zr-otc-filter-0.1"
    service._write_project(project_dir, data)
    project = service.get_project("workflow-user", project["project_id"])
    with pytest.raises(PharmaTranslatorError, match="未同步"):
        confirm(good)
    service._write_project(project_dir, snapshot)
    project = service.get_project("workflow-user", project["project_id"])

    # 疑难表述发起中睿专家答疑（Step 6 范围）
    risk_id = project["compliance_filter"]["risks"][0]["risk_id"]
    project = await service.create_compliance_expert_ticket(
        username="workflow-user",
        project_id=project["project_id"],
        question="“改善认知”删除后能否保留成分描述？",
        risk_ids=[risk_id],
    )
    ticket = project["compliance_tickets"][0]
    assert ticket["scope"] == "compliance_filter"

    project = confirm(good)
    assert project["workflow"]["current_step"] == 9
    state = project["compliance_filter"]
    assert state["status"] == "confirmed"
    record = state["record"]
    assert record["record_id"].startswith("ZR-CF-")
    assert record["kb_version"] and record["retrieval_date"]
    assert "中睿" in record["kb_builder"]
    assert record["ad_review_schedule"]["apply_date"] == "2026-12-01"
    assert record["disposal_count"] == 4
    assert record["expert_ticket_ids"] == [ticket["ticket_id"]]
    assert record["replace_adopted"] >= 1
    # 采纳的删除型替换写回存量内容
    soft = next(i for i in state["inventory"] if i["inventory_id"] == "inv-00000000a1")
    assert "提高血氧" not in soft["body"]
    assert soft["disposal_status"] == "done"
    assert all(d["status"] == "done" for d in state["disposals"])


@pytest.mark.asyncio
async def test_compliance_filter_local_model_and_kb_only_add_risks(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _filter_ready_project(service)
    provider = _JsonChatProvider(
        {
            "findings": [
                {
                    "content_id": "inv-00000000a3",
                    "level": "caution",
                    "matched_text": "口感酸甜",
                    "message": "口感描述需避免暗示功效",
                    "legal_basis": "《药品广告审查发布标准》",
                    "suggestion": "保持体验描述",
                    "kb_refs": ["kb-1"],
                },
                {
                    "content_id": "inv-00000000a3",
                    "level": "block",
                    "matched_text": "原文不存在",
                },
            ]
        }
    )
    _attach_models(service, [provider])

    async def fake_retrieve(query, kb_ids, kb_names, top_m_final, **_kwargs):
        return {
            "results": [
                {
                    "kb_name": "中睿合规库",
                    "doc_name": "OTC 平台规则",
                    "content": "OTC 内容须展示批准文号",
                    "score": 0.9,
                }
            ]
        }

    service.core_lifecycle.kb_manager = SimpleNamespace(retrieve=fake_retrieve)
    project = await service.run_compliance_filter(
        username="workflow-user",
        project_id=project["project_id"],
        kb_ids=["kb-a"],
        ai_search=False,
        inventory=[dict(item) for item in FILTER_INVENTORY],
    )
    state = project["compliance_filter"]
    ai_risks = [r for r in state["risks"] if r["source"] == "ai"]
    assert len(ai_risks) == 1 and ai_risks[0]["category"] == "ai"
    assert state["ai_review"]["finding_count"] == 1
    assert state["kb_hits"][0]["kb_name"] == "中睿合规库"
    # 模型不能撤销规则命中
    assert any(r["category"] == "off_label" for r in state["risks"])
    assert state["status"] == "blocked"


def test_scene_filter_checks_ranking_and_fear_outside_verified_indications(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    fact = "用于头晕、健忘、失眠"
    scene = {
        "content_id": "scene:s1",
        "source": "scene",
        "title": "第一次使用前",
        "body": f"已核实的表述为「{fact}」。",
        "verified_claims": [{"text": fact}],
    }
    assert not service._scan_filter_content(scene, product_type="OTC", indications=fact)
    scene["body"] += "担心妈妈健忘？销量第一"
    risks = service._scan_filter_content(scene, product_type="OTC", indications=fact)
    assert {"健忘", "第一"} <= {risk["matched_text"] for risk in risks}


async def _scene_filter_project(service):
    project = await _filter_ready_project(service)
    path, data = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    data["scenes_confirmed_at"] = "2026-12-01"
    data["scene_confirmation"] = {"selected_scene_ids": ["s1", "s2", "s3"]}
    data["scenes"] = [
        {
            "scene_id": f"s{i}",
            "scene_no": f"S0{i}",
            "title": f"第一次使用前的用药咨询场景{i}",
            "selected": True,
            "status": "confirmed",
            "user_voices": [{"quote": "竞品反馈不得写入本品文案"}],
            "seeding_content": {
                "title": "查看说明书",
                "body": f"查看说明书\n核对包装{i}",
            },
            "talk_tracks": [
                {"label": "回应", "text": "提高血氧" if i == 2 else f"核对成分{i}"}
            ],
        }
        for i in range(1, 5)
    ]
    service._write_project(path, data)
    return service.get_project("workflow-user", project["project_id"])


@pytest.mark.asyncio
async def test_scene_filter_scans_selected_copy_and_tracks_separately_from_samples(
    tmp_path,
):
    service = PharmaTranslatorService(tmp_path)
    project = await _scene_filter_project(service)
    assert project["compliance_filter"]["scene_scan_required"]
    provider = _JsonChatProvider(
        {
            "findings": [
                {
                    "content_id": "scene:s3",
                    "level": "caution",
                    "matched_text": "核对成分3",
                    "message": "请核对",
                    "kb_refs": ["kb-1"],
                }
            ]
        }
    )
    _attach_models(service, [provider])
    queries = []

    async def retrieve(query, **kwargs):
        queries.append(query)
        return {
            "results": [
                {"kb_name": "药企", "doc_name": "说明书", "content": "咨询用语规范"}
            ]
        }

    service.core_lifecycle.kb_manager = SimpleNamespace(retrieve=retrieve)
    project = await service.run_compliance_filter(
        username="workflow-user",
        project_id=project["project_id"],
        kb_ids=["kb-a"],
        ai_search=False,
        inventory=[{"title": f"存量{i}", "body": FILTER_NOTICE} for i in range(22)],
    )
    state = project["compliance_filter"]
    assert not state["scene_scan_required"]
    rows = [row for row in state["samples"] if row["source"] == "scene"]
    assert [row["scene_id"] for row in rows] == ["s1", "s2", "s3"]
    assert [row["label"] for row in rows] == ["pass", "blocked", "caution"]
    assert all(row["kb_refs"] == ["kb-1"] and row["model_reviewed"] for row in rows)
    assert rows[0]["body"].startswith("核对包装1")
    assert "药师指导" in rows[0]["body"]
    assert any("用药咨询场景3" in q for q in queries)
    assert len(state["mandatory_elements"]) == 22
    assert any(
        r["source"] == "ai" and r["sample_source"] == "scene" for r in state["risks"]
    )
    prompts = [json.loads(call["prompt"]) for call in provider.calls]
    batch = next(p for p in prompts if p["contents"][0].get("source") == "scene")
    assert len(batch["contents"]) == 3
    assert "竞品反馈" not in str(batch) and "核对成分4" not in str(batch)
    assert "提高血氧" in str(batch["rule_hits"])
    assert batch["knowledge_base"][0]["excerpt"] == "咨询用语规范"
    assert sum(len(p["contents"]) for p in prompts) == 23
    service._confirm_compliance_filter(
        project,
        username="workflow-user",
        payload=_compliance_filter_payload(project),
        comment="",
    )
    assert "s2" not in {
        s["scene_id"] for s in service._selected_content_scenes(project)
    }
    assert project["scenes"][1]["talk_tracks"][0]["text"] == "提高血氧"


@pytest.mark.asyncio
async def test_scene_filter_never_passes_missing_kb_or_model_or_stale_scene(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project = await _scene_filter_project(service)
    project = await _run_filter(service, project, inventory=[])
    state = project["compliance_filter"]
    assert state["samples"][0]["label"] == "caution"
    assert not state["samples"][0]["model_reviewed"]
    assert state["ai_review"]["kb_warning"]
    _attach_models(service, [_JsonChatProvider({"findings": []})])
    project = await service.run_compliance_filter(
        username="workflow-user",
        project_id=project["project_id"],
        kb_ids=["missing"],
        ai_search=False,
    )
    row = project["compliance_filter"]["samples"][0]
    assert row["model_reviewed"] and not row["kb_refs"] and row["label"] == "caution"
    project["scenes"][0]["talk_tracks"][0]["text"] = "提高血氧"
    assert service._public_project(project)["compliance_filter"]["scene_scan_required"]
    with pytest.raises(PharmaTranslatorError, match="场景内容"):
        service._confirm_compliance_filter(
            project,
            username="workflow-user",
            payload=_compliance_filter_payload(project),
            comment="",
        )


@pytest.mark.asyncio
async def test_compliance_filter_requires_step_six(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _new_project(service)
    with pytest.raises(PharmaTranslatorError, match="第 6 步"):
        await _run_filter(service, project)


@pytest.mark.asyncio
async def test_leaflet_claims_weak_and_triple_cards_distinct(tmp_path: Path):
    """说明书载明但无文献 → 🟡；三联卡话术与来源标签不重复。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    claims = project["literature_claims"]
    for claim in claims:
        if not claim["citations"] and (
            claim.get("source_text")
            or claim.get("source_label")
            or claim.get("page_no")
        ):
            assert claim["evidence_level"] == "weak"
    cards = [c["triple_card"] for c in claims if c.get("triple_card")]
    violations = [
        card["violation_copy"] for card in cards if card.get("violation_copy")
    ]
    assert len(violations) == len(set(violations))
    for card in cards:
        for source in card.get("citation_sources") or []:
            bases = [label.rsplit(" P", 1)[0] for label in source["labels"]]
            assert len(bases) == len(set(bases))


@pytest.mark.asyncio
async def test_stale_none_leaflet_claim_upgraded_and_confirmable(tmp_path: Path):
    """旧匹配结果里说明书卖点被存成 🔴：读取时改判 🟡，页面提交旧 none 也可确认进入下一步。"""
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    target = next(c for c in project["literature_claims"] if c.get("source_label"))
    path = service._project_dir("workflow-user", project["project_id"]) / "project.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["literature"].pop("evidence_version", None)
    for claim in data["literature_claims"]:
        if claim["claim_id"] == target["claim_id"]:
            claim["evidence_level"] = "none"
            claim["citations"] = []
            claim["status"] = "blocked"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    reloaded = service.get_project("workflow-user", project["project_id"])
    upgraded = next(
        c for c in reloaded["literature_claims"] if c["claim_id"] == target["claim_id"]
    )
    assert upgraded["evidence_level"] == "weak"

    stale = [
        {**c, "evidence_level": "none", "citations": [], "accepted": True}
        if c["claim_id"] == target["claim_id"]
        else {**c, "accepted": c["evidence_level"] in {"strong", "weak"}}
        for c in project["literature_claims"]
    ]
    result = _workflow_action(
        service,
        reloaded,
        "confirm_literature",
        {"claims": stale, "signoff": LITERATURE_SIGNOFF},
    )
    assert result["workflow"]["current_step"] == 4
    assert any(c["claim_id"] == target["claim_id"] for c in result["claims"])


@pytest.mark.asyncio
async def test_literature_discovers_four_categories_from_uploaded_enterprise_sources(
    tmp_path: Path,
):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    text = (
        "【核心成分】每片含甲成分5mg，采用低温提取工艺。\n"
        "【临床试验结论】仅纳入成年志愿者，试验组与对照组未见显著差异。\n"
        "【不适用人群】孕妇及哺乳期妇女。\n"
        "【专利】发明专利ZL202010000001.1，不代表疗效保证。"
    )
    await service.add_literature(
        username="workflow-user",
        project_id=project["project_id"],
        files=[("企业产品资料.txt", text.encode())],
        doc_kind="other",
    )
    project = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    discovered = [
        claim
        for claim in project["literature_claims"]
        if claim.get("source_channel") == "uploaded"
    ]
    assert {claim["claim_type"] for claim in discovered} == {
        "ingredients",
        "efficacy",
        "audience",
        "endorsement",
    }
    for claim in discovered:
        assert claim["product_name"] == "安神补脑液"
        assert any(
            cite["source_id"] == claim["source_id"]
            and cite["doc_id"]
            and cite["chunk_id"]
            and cite["page_no"] == 1
            for cite in claim["citations"]
        )
        assert claim["triple_card"]["citation_sources"][0]["labels"] == []
    audience = next(claim for claim in discovered if claim["claim_type"] == "audience")
    assert "不适用人群" in audience["text"]
    efficacy = next(claim for claim in discovered if claim["claim_type"] == "efficacy")
    assert "未见显著差异" in efficacy["text"]
    assert project["literature"]["source_summary"]["uploaded_documents"] == 1
    initial = {
        (claim["claim_id"], claim["text"]) for claim in project["literature_claims"]
    }
    repeated = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    assert {
        (claim["claim_id"], claim["text"]) for claim in repeated["literature_claims"]
    } == initial


@pytest.mark.asyncio
async def test_literature_category_kb_discovery_works_without_seed_claims(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    directory, saved = service._read_owned_project_with_dir(
        "workflow-user", project["project_id"]
    )
    saved["literature_claims"] = []
    monkeypatch.setattr(
        service, "_read_owned_project_with_dir", lambda *_: (directory, saved)
    )
    monkeypatch.setattr(service, "_build_literature_claims", lambda *_: [])
    queries = []

    async def retrieve(**kwargs):
        queries.append(kwargs["query"])
        return {
            "results": [
                {
                    "chunk_id": "kb-special",
                    "doc_id": "enterprise-patent",
                    "kb_id": "kb-1",
                    "kb_name": "企业文献库",
                    "doc_name": "专利证书",
                    "score": 0.9,
                    "content": "【专利】本产品工艺专利号ZL202010000009.9。",
                    "metadata": {"page_no": 8},
                }
            ]
        }

    service.core_lifecycle = SimpleNamespace(
        kb_manager=SimpleNamespace(retrieve=retrieve)
    )
    result = await service.run_literature_match(
        username="workflow-user",
        project_id=project["project_id"],
        kb_ids=["kb-1"],
    )
    assert len(queries) == 4
    assert all(query.startswith("安神补脑液 ") for query in queries)
    assert any("不适用人群" in query for query in queries)
    assert any("专利" in query for query in queries)
    claims = [
        claim
        for claim in result["literature_claims"]
        if claim.get("source_channel") == "knowledge_base"
    ]
    assert len(claims) == 1
    citation = next(
        cite
        for cite in claims[0]["citations"]
        if cite["source_channel"] == "knowledge_base"
    )
    assert citation["doc_id"] == "enterprise-patent"
    assert citation["chunk_id"] == "kb-special"
    assert citation["page_no"] == 8
    assert result["literature"]["source_summary"]["knowledge_base_chunks"] == 1


@pytest.mark.asyncio
async def test_literature_kb_failure_keeps_sources_and_exposes_warning(tmp_path: Path):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    result = await service.run_literature_match(
        username="workflow-user",
        project_id=project["project_id"],
        kb_ids=["missing"],
    )
    assert result["literature_claims"]
    assert "不可用" in result["literature"]["kb_warning"]
    assert "未配置生成模型" in result["literature"]["extraction_notice"]


@pytest.mark.asyncio
async def test_literature_reports_pages_with_no_extractable_text(
    tmp_path: Path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(service)
    monkeypatch.setattr(
        service,
        "_extract_pdf_text",
        lambda _: [
            {"page_no": 1, "text": "【工艺】低温提取。"},
            {"page_no": 2, "text": ""},
        ],
    )
    uploaded = await service.add_literature(
        username="workflow-user",
        project_id=project["project_id"],
        files=[("部分扫描文献.pdf", _pdf_bytes("文本页"))],
        doc_kind="other",
    )
    assert uploaded["literature"]["documents"][0]["unreadable_pages"] == [2]
    matched = await service.run_literature_match(
        username="workflow-user", project_id=project["project_id"]
    )
    assert "2 页未识别到文字" in matched["literature"]["extraction_notice"]


@pytest.mark.asyncio
async def test_one_click_supplement_stores_both_groups_and_reanalysis_survives_reload(
    tmp_path, monkeypatch
):
    from astrbot.dashboard.services import pharma_competitor

    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    project_id = project["project_id"]
    analysis_output = _competitor_analysis_output()
    analysis_output.update(
        gap_map=[
            {
                "scene": "夜间评价中的困扰",
                "evidence": "评论提及半夜醒来",
                "opportunity": "核对竞品是否回答相关疑问",
                "suggested_priority": "P0",
                "item_ids": ["c003", "c001"],
            }
        ],
        sample_assessment={"sufficient": True, "note": "样本可供复核"},
        content_heatmap=[
            {"theme": "用户体验", "signal": "stable", "item_ids": ["c001"]}
        ],
        price_tiers=[
            {
                "tier": "C1",
                "brand": "京东竞品",
                "spec": "10g",
                "price": "32.8",
                "item_ids": ["c004"],
            }
        ],
        our_position={"note": "按当前样本复核"},
        competitor_signals=[],
        radar_brands=[],
    )
    provider = _ConcurrentCompetitorProvider(analysis_output)
    _attach_models(service, [provider], current=provider)
    await service.analyze_competitors("workflow-user", project_id)
    price = 32.8

    async def collect(api, platforms, keywords, **options):
        assert platforms == ["jd", "douyin"]
        assert keywords == ["自选词"]
        assert options["social_count"] == 5 and options["ecommerce_count"] == 1
        assert options["supplement"]
        return [
            {
                "platform": "jd",
                "kind": "product",
                "ref_id": "38",
                "text": "京东商品",
                "price": price,
                "price_source": "商品详情",
                "spec": "10g",
            },
            {
                "platform": "douyin",
                "kind": "post",
                "ref_id": "61",
                "text": "新增社交样本",
            },
        ], []

    monkeypatch.setattr(pharma_competitor, "collect_justone", collect)
    service.commerce_api.save({"just_api_key": "mock"})

    async def supplement():
        return (
            await service.scan_competitors(
                "workflow-user",
                project_id,
                mode="justone",
                platforms=["jd", "douyin"],
                keywords=["自选词"],
                social_count=5,
                ecommerce_count=1,
                one_click_supplement=True,
            )
        )["competitor"]

    c = await supplement()
    assert c["analysis_stale"]
    assert len(c["social_items"]) == 4 and len(c["ecommerce_items"]) == 1
    assert not c["analysis"]["sample_assessment"]["supplement_completed"]
    await service.analyze_competitors("workflow-user", project_id)
    saved = service.get_project("workflow-user", project_id)["competitor"]
    assert saved["analysis"]["sample_assessment"]["supplement_completed"]
    assert not saved["analysis_stale"]
    price = 42
    updated = await supplement()
    assert updated["scans"][-1]["added"] == 0 and updated["scans"][-1]["updated"] == 1
    assert updated["analysis_stale"]
    assert (
        updated["ecommerce_items"][0]["item_id"] == c["ecommerce_items"][0]["item_id"]
    )
    assert updated["ecommerce_items"][0]["price"] == 42


@pytest.mark.asyncio
async def test_literature_append_invalidates_only_on_success_and_retains_earlier_files(
    tmp_path: Path,
):
    svc = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(svc)
    args = {"username": "workflow-user", "project_id": project["project_id"]}
    source = "【工艺】采用低温提取工艺。".encode()
    uploaded = await svc.add_literature(
        **args, files=[("企业资料.txt", source)], doc_kind="other"
    )
    previous = uploaded["literature"]["documents"][0]["doc_id"]
    first = await svc.run_literature_match(**args, tier="standard")
    assert first["literature"]["matched_at"]
    assert first["literature"]["tier"] == "standard"
    directory = svc._project_dir(args["username"], args["project_id"])
    for filename, content in [("同文献副本.txt", source), ("空文件.txt", b"")]:
        with pytest.raises(PharmaTranslatorError):
            await svc.add_literature(
                **args, files=[(filename, content)], doc_kind="other"
            )
        assert svc.get_project(**args)["literature"] == first["literature"]
    assert len(list((directory / "literature").iterdir())) == 1
    second = await svc.add_literature(
        **args,
        files=[
            ("企业资料.txt", "【含量】每支含成分甲5mg。".encode()),
            ("重复.txt", source),
        ],
        doc_kind="testing",
    )
    lit = second["literature"]
    assert [d["doc_kind"] for d in lit["documents"]] == ["other", "testing"]
    assert lit["documents"][0]["doc_id"] == previous
    assert len(list((directory / "literature").iterdir())) == 2
    assert len(second["literature_upload_failures"]) == 1
    assert lit["matched_at"] is None and lit["sources_changed"]
    assert not lit.get("source_summary")
    assert not lit.get("tier_notice") and not lit.get("extraction_notice")
    assert all(not c["citations"] for c in second["literature_claims"])
    with pytest.raises(PharmaTranslatorError, match="请先执行文献匹配"):
        _workflow_action(
            svc,
            second,
            "confirm_literature",
            {"signoff": LITERATURE_SIGNOFF, "claims": first["literature_claims"]},
        )
    refreshed = await svc.run_literature_match(**args)
    assert not refreshed["literature"].get("sources_changed")
    assert refreshed["literature"]["source_summary"]["uploaded_documents"] == 2
    facts = {c["text"] for c in refreshed["literature_claims"]}
    assert {"采用低温提取工艺", "每支含成分甲5mg"} <= facts
    assert not svc._literature_running


@pytest.mark.asyncio
async def test_optional_literature_kb_clearing_removes_old_claims_and_never_scans_all(
    tmp_path: Path, monkeypatch
):
    svc = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(svc)
    args = {"username": "workflow-user", "project_id": project["project_id"]}
    calls = []

    async def retrieve(**kwargs):
        calls.append(kwargs["kb_ids"])
        return {
            "results": [
                {
                    "doc_name": "工艺记录",
                    "kb_id": "one",
                    "kb_name": "文献库",
                    "doc_id": "method",
                    "chunk_id": "c1",
                    "content": "【工艺】采用专属低温提取工艺。",
                    "metadata": {},
                }
            ]
        }

    svc.core_lifecycle = SimpleNamespace(kb_manager=SimpleNamespace(retrieve=retrieve))
    monkeypatch.setattr(
        svc, "_available_kb_ids", lambda: pytest.fail("不得自动查询全部知识库")
    )
    initial = await svc.run_literature_match(**args)
    assert not calls and initial["literature"]["kb_ids"] == []
    selected = await svc.run_literature_match(**args, kb_ids=["one", "one"])
    assert calls and all(ids == ["one"] for ids in calls)
    assert any("专属低温" in c["text"] for c in selected["literature_claims"])
    calls.clear()
    cleared = await svc.run_literature_match(**args, kb_ids=[], kb_names=[])
    assert not calls and not cleared["literature"]["kb_auto"]
    assert cleared["literature"]["source_summary"]["knowledge_base_chunks"] == 0
    assert all("专属低温" not in c["text"] for c in cleared["literature_claims"])
    assert all(
        ref["source_channel"] != "knowledge_base"
        for c in cleared["literature_claims"]
        for ref in c["citations"]
    )


@pytest.mark.asyncio
async def test_literature_match_reconnects_without_duplicate_work(tmp_path, monkeypatch):
    svc = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(svc)
    args = {"username": "workflow-user", "project_id": project["project_id"]}
    started, finish = asyncio.Event(), asyncio.Event()
    calls = []

    async def extract(*_args):
        calls.append(1)
        started.set()
        await finish.wait()
        return ""

    monkeypatch.setattr(svc, "_extract_literature_candidates", extract)
    first = asyncio.create_task(svc.run_literature_match(**args))
    await asyncio.wait_for(started.wait(), timeout=5)
    active = svc.get_project(**args)["literature_operation"]
    assert active["kind"] == "match" and active["stage"] == "从文献中提取卖点"
    assert svc.literature_status(**args)["operation"] == active
    assert "literature_operation" not in svc._read_owned_project(**args)
    with pytest.raises(PharmaTranslatorError, match="正在匹配"):
        await svc.run_literature_match(**args, kb_ids=["different"])
    with pytest.raises(PharmaTranslatorError, match="正在匹配"):
        svc.remove_literature(**args, doc_id="doc")
    with pytest.raises(PharmaTranslatorError, match="正在匹配"):
        _workflow_action(svc, project, "confirm_literature")
    with pytest.raises(PharmaTranslatorError, match="返工必须填写批注"):
        _workflow_action(svc, project, "rework")
    disconnected = asyncio.create_task(svc.run_literature_match(**args))
    await asyncio.sleep(0)
    disconnected.cancel()
    with pytest.raises(asyncio.CancelledError):
        await disconnected
    assert svc.literature_status(**args)["operation"] == active
    other = asyncio.create_task(svc.run_literature_match(**args, tier="LIGHT"))
    await asyncio.sleep(0)
    finish.set()
    a, b = await asyncio.gather(first, other)
    assert calls == [1]
    assert a["literature"]["matched_at"] == b["literature"]["matched_at"]
    assert a["workflow"]["version"] == project["workflow"]["version"] + 1
    assert svc.literature_status(**args)["operation"] is None
    assert "literature_operation" not in svc.get_project(**args)


@pytest.mark.asyncio
async def test_literature_cancelled_or_failed_match_can_restart(tmp_path, monkeypatch):
    svc = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(svc)
    args = {"username": "workflow-user", "project_id": project["project_id"]}
    started = asyncio.Event()

    async def extract(*_args):
        if started.is_set():
            raise PharmaTranslatorError("测试匹配失败")
        started.set()
        await asyncio.Event().wait()

    with monkeypatch.context() as patch:
        patch.setattr(svc, "_extract_literature_candidates", extract)
        first = asyncio.create_task(svc.run_literature_match(**args))
        await asyncio.wait_for(started.wait(), timeout=5)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert svc.literature_status(**args)["operation"] is None
        with pytest.raises(PharmaTranslatorError, match="测试匹配失败"):
            await svc.run_literature_match(**args)
        assert svc.literature_status(**args)["operation"] is None
    result = await svc.run_literature_match(**args)
    assert result["workflow"]["version"] == project["workflow"]["version"] + 1


@pytest.mark.asyncio
async def test_literature_rework_stops_old_match_and_preserves_new_lock(tmp_path, monkeypatch):
    svc = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(svc)
    args = {"username": "workflow-user", "project_id": project["project_id"]}
    project = await svc.add_literature(
        **args, files=[("文献.txt", "每支含成分甲5mg。".encode())], doc_kind="other"
    )
    started, stopped = asyncio.Event(), asyncio.Event()
    restarted, finish = asyncio.Event(), asyncio.Event()

    async def extract(*_args):
        if not started.is_set():
            started.set()
            try:
                await finish.wait()
            except asyncio.CancelledError:
                stopped.set()
                await restarted.wait()
                raise
        else:
            restarted.set()
            await finish.wait()
        return ""

    monkeypatch.setattr(svc, "_extract_literature_candidates", extract)
    first = asyncio.create_task(svc.run_literature_match(**args))
    await asyncio.wait_for(started.wait(), timeout=5)
    reworked = await asyncio.to_thread(
        _workflow_action, svc, project, "rework", {"target_step": 1}, "更新档案"
    )
    await asyncio.wait_for(stopped.wait(), timeout=5)
    _workflow_action(
        svc, reworked, "confirm_profile", {"fields": _confirm_all_fields(reworked)}
    )
    second = asyncio.create_task(svc.run_literature_match(**args))
    await asyncio.wait_for(restarted.wait(), timeout=5)
    with pytest.raises(PharmaTranslatorError, match="已停止旧版文献匹配"):
        await first
    assert svc.literature_status(**args)["operation"]["kind"] == "match"
    finish.set()
    result = await second
    assert len(result["literature"]["documents"]) == 1
    assert sum(e["action"] == "run_literature_match" for e in result["audit_events"]) == 1
    assert not svc._literature_running


@pytest.mark.asyncio
async def test_literature_upload_excludes_match_and_rework_and_releases_on_error(
    tmp_path, monkeypatch
):
    svc = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(svc)
    args = {"username": "workflow-user", "project_id": project["project_id"]}
    started, finish = asyncio.Event(), asyncio.Event()

    async def parse(*_args):
        started.set()
        await finish.wait()
        raise PharmaTranslatorError("无法解析测试资料")

    monkeypatch.setattr(svc, "_literature_document_pages", parse)
    upload = asyncio.create_task(
        svc.add_literature(**args, files=[("文献.txt", b"hello")], doc_kind="other")
    )
    await asyncio.wait_for(started.wait(), timeout=5)
    assert svc.literature_status(**args)["operation"]["kind"] == "upload"
    with pytest.raises(PharmaTranslatorError, match="上传"):
        await svc.run_literature_match(**args)
    with pytest.raises(PharmaTranslatorError, match="上传"):
        _workflow_action(svc, project, "rework", {"target_step": 1}, "修改")
    finish.set()
    with pytest.raises(PharmaTranslatorError, match="无法解析测试资料"):
        await upload
    assert not svc._literature_running
    assert (await svc.run_literature_match(**args))["literature"]["matched_at"]


@pytest.mark.asyncio
async def test_literature_source_edit_rejects_active_match_and_signed_project(
    tmp_path: Path,
):
    svc = PharmaTranslatorService(tmp_path)
    project = await _literature_ready_project(svc)
    args = {"username": "workflow-user", "project_id": project["project_id"]}
    with svc._literature_operation(**args):
        with pytest.raises(PharmaTranslatorError, match="正在匹配"):
            await svc.add_literature(
                **args, files=[("文献.txt", b"test")], doc_kind="other"
            )
    signed = await _pass_literature(svc, project)
    with pytest.raises(PharmaTranslatorError, match="第 3 步"):
        await svc.add_literature(
            **args, files=[("文献.txt", b"test")], doc_kind="other"
        )
    assert svc.get_project(**args)["literature_signoff"] == signed["literature_signoff"]
    assert not svc._literature_running


@pytest.mark.asyncio
async def test_competitor_rework_preserves_collected_feedback(tmp_path, monkeypatch):
    service = PharmaTranslatorService(tmp_path)
    project = await _pass_literature(service, await _drive_to_step3(service))
    project = await _pass_competitor(service, project, monkeypatch)
    assert project["workflow"]["current_step"] == 6
    saved = project["competitor"]["items"]
    project = _workflow_action(
        service, project, "rework", {"target_step": 3}, "补充核验来源"
    )
    assert project["competitor"]["items"] == saved
    assert project["competitor"]["analysis_stale"]
    assert not project["competitor"]["analysis"]["gap_map"]


@pytest.mark.asyncio
async def test_competitor_retries_release_slots_and_log_validation(
    tmp_path, monkeypatch, caplog
):
    from astrbot.dashboard.services import pharma_translator_service as module

    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    provider = _ConcurrentCompetitorProvider({})
    _attach_models(service, [provider], current=provider)
    calls = []
    attempts = {}
    output = _competitor_analysis_output()
    output["gap_map"] = [
        {
            "scene": "夜间困扰",
            "evidence": "半夜醒来",
            "opportunity": "核对样本是否回答夜间困扰",
            "item_ids": ["c003", "c001"],
        }
    ]

    async def fake_stream(
        candidate, prompt, instructions, remaining, fallback_timeout, **kwargs
    ):
        group = 1001 if "sample_assessment" in instructions else kwargs["max_tokens"]
        calls.append((group, remaining, kwargs["first_chunk_timeout"]))
        attempts[group] = attempts.get(group, 0) + 1
        await asyncio.sleep(0.001)
        if attempts[group] == 1:
            if group == 1600:
                return SimpleNamespace(completion_text="invalid-json")
            raise TimeoutError("sensitive-provider-error")
        return SimpleNamespace(completion_text=json.dumps(output, ensure_ascii=False))

    monkeypatch.setattr(service, "_stream_text_chat", fake_stream)
    analyzed = await service.analyze_competitors("workflow-user", project["project_id"])

    # 扫描分析的四组先完成首轮，缺口随后消费完整结果。
    assert len({group for group, _, _ in calls[:4]}) == 4
    assert all(group != 3200 for group, _, _ in calls[:8])
    assert [group for group, _, _ in calls[8:]] == [3200, 3200]
    assert len(calls) == 10
    for group in {group for group, _, _ in calls}:
        group_calls = [call for call in calls if call[0] == group]
        assert group_calls[0][1] == module.COMPETITOR_ANALYSIS_ATTEMPT_TIMEOUT
        assert group_calls[1][1] == module.COMPETITOR_ANALYSIS_RETRY_TIMEOUT
    assert calls[0][2] == module.COMPETITOR_FIRST_TOKEN_SECONDS
    assert module.COMPETITOR_ANALYSIS_BUDGET < 330
    assert "缺少 JSON 对象" in caplog.text
    assert "阶段=模型请求" in caplog.text
    assert "sensitive-provider-error" not in caplog.text
    assert analyzed["competitor"]["analysis"]["gap_map"]


@pytest.mark.asyncio
async def test_competitor_invalid_gap_uses_report_fallback(tmp_path, monkeypatch):
    from astrbot.dashboard.services import pharma_competitor_report as report

    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    provider = _ConcurrentCompetitorProvider(_competitor_analysis_output())
    _attach_models(service, [provider], current=provider)
    fallback_calls = []

    def sample_gaps(items, distribution, *, conservative=False):
        fallback_calls.append((items, distribution, conservative))
        return [
            {
                "scene": "待核对夜间困扰",
                "evidence": "半夜醒来",
                "opportunity": "待核对",
                "item_ids": ["c003", "c001"],
            }
        ]

    monkeypatch.setattr(report, "sample_gaps", sample_gaps)
    analyzed = await service.analyze_competitors("workflow-user", project["project_id"])
    assert len(fallback_calls) == 1
    assert fallback_calls[0][0] and isinstance(fallback_calls[0][1], list)
    assert fallback_calls[0][2] is True
    assert analyzed["competitor"]["analysis"]["local_review"] is True
    assert "缺口地图" in analyzed["competitor"]["analysis"]["incomplete_groups"]
