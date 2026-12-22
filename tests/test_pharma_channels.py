from __future__ import annotations

import io

import pytest
from PIL import Image

from astrbot.dashboard.services.pharma_translator_service import (
    PharmaTranslatorError,
    PharmaTranslatorService,
)

_PROFILE = """OTC
【功能主治】用于皮肤瘙痒。
【规格】每支10克
【用法用量】外用。
【不良反应】尚不明确。
【批准文号】国药准字Z22000001
"""


async def _analyze(service, extra, name="示例软膏"):
    image = io.BytesIO()
    Image.new("RGB", (1400, 1800), "white").save(image, format="PNG")
    return await service.analyze(
        username="channel-profile",
        product_name=name,
        product_type="自动识别",
        filename="说明书.png",
        content=image.getvalue(),
        manual_text=_PROFILE + extra,
    )


def _channels(project):
    return next(
        row for row in project["dimensions"] if row["dimension_id"] == "channels"
    )


def _confirm(service, project, name=None):
    fields = [{**row, "confirmed": bool(row["value"])} for row in project["fields"]]
    if name is not None:
        next(row for row in fields if row["field_code"] == "drug_name")["value"] = name
    return service.workflow_action(
        username="channel-profile",
        project_id=project["project_id"],
        action="confirm_profile",
        payload={"fields": fields},
    )


@pytest.mark.asyncio
async def test_immediate_channel_preview_and_profile_confirmation(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project = await _analyze(
        service,
        "【注意事项】症状不缓解时请去医院就诊。\f【销售渠道】\n医院、药店及京东大药房。",
    )
    preview = _channels(project)
    assert preview["status"] == "pending_confirmation"
    assert [row["text"] for row in preview["items"]] == ["医院", "药店", "药品零售商"]
    assert all(
        row["source_label"] == "说明书.png"
        and row["source_type"] == "manual_review"
        and row["page_no"] == 2
        and "销售渠道" in row["source_text"]
        and not row["confirmed"]
        for row in preview["items"]
    )
    assert (
        _channels(service.get_project("channel-profile", project["project_id"]))
        == preview
    )
    confirmed = _confirm(service, project)
    assert _channels(confirmed)["status"] == "confirmed"
    assert service._product_context(confirmed)["channels"] == [
        "医院",
        "药店",
        "药品零售商",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "dimensions",
    [[], [{"dimension_id": "channels", "status": "empty", "items": []}]],
)
async def test_legacy_pending_project_previews_channels_without_writing(
    tmp_path, dimensions
):
    service = PharmaTranslatorService(tmp_path)
    project = await _analyze(service, "本品可在医院药房购买。")
    project_dir, legacy = service._read_owned_project_with_dir(
        "channel-profile", project["project_id"]
    )
    legacy["dimensions"] = dimensions
    service._write_project(project_dir, legacy)
    before = (project_dir / "project.json").read_bytes()

    reopened = service.get_project("channel-profile", project["project_id"])

    assert (project_dir / "project.json").read_bytes() == before
    preview = _channels(reopened)
    assert preview["status"] == "pending_confirmation"
    assert [item["text"] for item in preview["items"]] == ["医院"]
    assert not preview["items"][0]["confirmed"]
    assert _channels(_confirm(service, reopened))["status"] == "confirmed"


@pytest.mark.asyncio
@pytest.mark.parametrize("rework", [False, True], ids=["initial", "rework"])
async def test_legacy_nonempty_channel_preview_is_refreshed_without_writing(
    tmp_path, rework
):
    service = PharmaTranslatorService(tmp_path)
    project = await _analyze(service, "本品可在医院药房购买。")
    if rework:
        project = _confirm(service, project)
    project_dir, legacy = service._read_owned_project_with_dir(
        "channel-profile", project["project_id"]
    )
    if rework:
        service._apply_rework(legacy, 1)
    legacy["dimensions"] = [
        {
            "dimension_id": "channels",
            "status": "confirmed",
            "items": [{"text": "药品批发商", "confirmed": True}],
        }
    ]
    service._write_project(project_dir, legacy)
    before = (project_dir / "project.json").read_bytes()

    reopened = service.get_project("channel-profile", project["project_id"])
    preview = _channels(reopened)

    assert (project_dir / "project.json").read_bytes() == before
    assert preview["status"] == "pending_confirmation"
    assert [item["text"] for item in preview["items"]] == ["医院"]
    assert not preview["items"][0]["confirmed"]
    assert service._product_context(reopened)["channels"] == []
    assert (
        _channels(service.get_project("channel-profile", project["project_id"]))
        == preview
    )
    assert (project_dir / "project.json").read_bytes() == before
    assert _channels(_confirm(service, reopened))["status"] == "confirmed"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("step", "status"), [(3, "active"), (1, "approved"), (1, "terminated")]
)
async def test_channel_preview_preserves_confirmed_or_readonly_history(
    tmp_path, step, status
):
    service = PharmaTranslatorService(tmp_path)
    project = await _analyze(service, "本品可在医院药房购买。")
    project = _confirm(service, project)
    project_dir, history = service._read_owned_project_with_dir(
        "channel-profile", project["project_id"]
    )
    history["workflow"].update(current_step=step, status=status)
    history["dimensions"] = [
        {
            "dimension_id": "channels",
            "status": "confirmed",
            "items": [{"text": "药品批发商", "confirmed": True}],
        }
    ]
    service._write_project(project_dir, history)
    before = (project_dir / "project.json").read_bytes()

    reopened = service.get_project("channel-profile", project["project_id"])

    assert _channels(reopened) == _channels(history)
    assert (project_dir / "project.json").read_bytes() == before


@pytest.mark.asyncio
@pytest.mark.parametrize("rework", [False, True], ids=["initial", "rework"])
async def test_channel_ocr_does_not_roll_back_concurrent_confirmation(
    tmp_path, monkeypatch, rework
):
    service = PharmaTranslatorService(tmp_path)
    project = await _analyze(service, "本品在药店有售。")
    if rework:
        project = _confirm(service, project)
    project_dir, legacy = service._read_owned_project_with_dir(
        "channel-profile", project["project_id"]
    )
    if rework:
        service._apply_rework(legacy, 1)
    legacy["dimensions"] = [
        {
            "dimension_id": "channels",
            "status": "confirmed",
            "items": [{"text": "药品批发商", "confirmed": True}],
        }
    ]
    service._write_project(project_dir, legacy)
    project = service.get_project("channel-profile", project["project_id"])
    extract = service._extract_pages

    async def confirm_during_ocr(**kwargs):
        _confirm(service, project, "已核对的示例软膏")
        return await extract(**kwargs)

    monkeypatch.setattr(service, "_extract_pages", confirm_during_ocr)
    with pytest.raises(PharmaTranslatorError, match="渠道识别期间项目已变更") as exc:
        await service.analyze_channels(
            username="channel-profile",
            project_id=project["project_id"],
            filename="暂存清单.png",
            content=b"fixture",
            manual_text="医院、诊所",
        )

    assert exc.value.status_code == 409
    saved = service.get_project("channel-profile", project["project_id"])
    assert saved["workflow"]["current_step"] == 3
    assert saved["product_name"] == "已核对的示例软膏"
    assert not saved.get("channel_analysis")
    assert [item["text"] for item in _channels(saved)["items"]] == ["药店"]
    assert saved["audit_events"][-1]["action"] == "confirm_profile"


@pytest.mark.asyncio
async def test_profile_does_not_infer_channels_from_advice_brand_or_plans(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project = await _analyze(
        service,
        "请及时到医院就诊。请咨询药店执业药师。未在诊所销售。"
        "计划入驻天猫旗舰店。批发商尚未供货。网上药店禁止销售。",
        name="示例医院制剂",
    )
    assert project["dimensions"] == []
    assert _channels(_confirm(service, project))["items"] == []


@pytest.mark.asyncio
async def test_product_name_edits_replace_old_channel_and_retain_upload(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project = await _analyze(
        service, "连锁药店有售。", name="示例软膏（淘宝旗舰店在售）"
    )
    preview = {item["text"]: item for item in _channels(project)["items"]}
    assert preview["药品零售商"]["source_field"] == "drug_name"
    assert preview["药品零售商"]["source_type"] == "manual_input"
    assert preview["药品零售商"]["page_no"] is None
    project = await service.analyze_channels(
        username="channel-profile",
        project_id=project["project_id"],
        filename="清单.png",
        content=b"fixture",
        manual_text="药店、药品批发商",
    )
    assert _channels(project)["status"] == "pending_confirmation"
    assert not next(
        row for row in _channels(project)["items"] if row["text"] == "药品零售商"
    )["confirmed"]
    confirmed = _confirm(service, project, "示例软膏（诊所有售）")
    channels = _channels(confirmed)["items"]
    by_name = {item["text"]: item for item in channels}
    assert len(channels) == 3
    assert set(by_name) == {"药店", "诊所", "药品批发商"}
    assert by_name["药品批发商"]["source_label"] == "清单.png"
    assert by_name["诊所"]["source_type"] == "manual_input"
    assert by_name["诊所"]["page_no"] is None


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("医院药房有售。", "医院"),
        ("京东大药房有售。", "药品零售商"),
        ("在网上药店购买。", "药品零售商"),
        ("若不适请到医院，连锁药店有售。", "药店"),
    ],
)
def test_single_sales_mention_is_not_double_counted(tmp_path, source, expected):
    service = PharmaTranslatorService(tmp_path)
    hits = service._scan_channel_categories(source, [], profile=True)
    assert [item["category"] for item in hits] == [expected]


def test_channel_list_keeps_its_header_without_absorbing_advice(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    source = "销售渠道：药店，诊所，药品零售商，如有不适应到医院就诊。"
    hits = service._scan_channel_categories(source, [], profile=True)
    assert [item["category"] for item in hits] == ["药店", "诊所", "药品零售商"]
    assert all(
        item["source_text"] == "销售渠道：药店，诊所，药品零售商" for item in hits
    )


@pytest.mark.parametrize("separator", ["、", "，", ",", "\n"])
def test_channel_list_aliases_keep_sales_context_across_separators(tmp_path, separator):
    service = PharmaTranslatorService(tmp_path)
    source = "【销售渠道】\n" + separator.join(
        ["医院", "连锁药店", "社区卫生服务中心", "淘宝旗舰店", "医药商业"]
    )
    pages = [{"page_no": 2, "start_offset": 0, "end_offset": len(source)}]
    hits = service._scan_channel_categories(source, pages, profile=True)
    assert [hit["category"] for hit in hits] == [
        "医院",
        "药店",
        "诊所",
        "药品零售商",
        "药品批发商",
    ]
    assert all(hit["page_no"] == 2 for hit in hits)
    assert all("销售渠道" in hit["source_text"] for hit in hits)


@pytest.mark.parametrize(
    "separator", ["。", "；", "\n【注意事项】\n", "\n请遵医嘱\n", "，计划入驻"]
)
def test_channel_list_context_stops_at_new_sentence_or_other_section(
    tmp_path, separator
):
    service = PharmaTranslatorService(tmp_path)
    source = f"销售渠道：医院{separator}连锁药店。"
    hits = service._scan_channel_categories(source, [], profile=True)
    assert [hit["category"] for hit in hits] == ["医院"]
