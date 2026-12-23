import json

import pytest

from astrbot.dashboard.services.pharma_content_support import UniqueCopy
from astrbot.dashboard.services.pharma_copy_filter import CopyFilter
from astrbot.dashboard.services.pharma_translator_service import (
    CONTENT_DISCLAIMER,
    PharmaTranslatorService,
)


def draft(**fields):
    return {
        "content_id": "c1",
        "platform": "小红书",
        "title": "核对清单",
        "body": "核对说明书。",
        **fields,
    }


def test_copy_filter_cleans_all_versions_and_keeps_sources(tmp_path):
    svc = PharmaTranslatorService(tmp_path)
    row = draft(
        title="最佳产品",
        title_options=["根治", "使用前核对清单", "有效期"],
        body="核对有效期和有效成分。１００％安全。根\u200b 治失眠！可以降血压。私信我。",
        hashtags=["#无副作用", "#说明书"],
        assets=["顶级推荐", "阅读包装"],
        segments=[
            {"text": "核对包装。提高血氧。", "label": "绝对安全", "note": "请看有效期"}
        ],
        faq=[
            {"q": "怎么用？", "a": "无副作用。"},
            {"q": "有什么疑问？", "a": "询问药师。"},
        ],
        footnotes=[{"index": 1, "text": "资料原文"}],
        body_with_footnotes="旧原文",
    )
    data = {"product_type": "OTC", "contents": [row]}
    svc._filter_generated_copy(data, [row])
    assert row["title"] == "使用前核对清单" and row["title_options"] == ["有效期"]
    assert (
        row["body"]
        == "核对有效期和有效成分。如有血压管理方面的疑问，请咨询医师或药师。\n\n"
        + CONTENT_DISCLAIMER
    )
    assert row["hashtags"] == ["#说明书"] and row["assets"] == ["阅读包装"]
    assert row["segments"] == [
        {"text": "核对包装。", "label": "", "note": "请看有效期"}
    ]
    assert len(row["faq"]) == 1 and row["faq"][0]["a"] == "询问药师。"
    assert row["body_with_footnotes"] == row["body"] + "\n\n参考文献：\n[1] 资料原文"
    assert any(
        r["original"] == "可以降血压。" and r["replacement"]
        for r in data["copy_filter_log"]
    )
    assert svc._scan_compliance(data)["status"] == "clear"
    before = json.dumps(data)
    svc._filter_generated_copy(data, [row])
    assert before == json.dumps(data)


def test_recheck_rejects_unsafe_substitution():
    def scan(text):
        if "降血压" in text:
            return [
                {
                    "level": "replace",
                    "matched_text": "降血压",
                    "rule_id": "test",
                    "message": "需替换",
                }
            ]
        if "血压管理" in text:
            return [
                {
                    "level": "block",
                    "matched_text": "血压管理",
                    "rule_id": "test2",
                    "message": "需删除",
                }
            ]
        return []

    log = []
    assert CopyFilter(scan, log, "c").text("降血压。保留这句。", "正文") == "保留这句。"
    assert log[0]["replacement"] == ""


@pytest.mark.parametrize(
    "body", ["根治。", "无副作用。" + CONTENT_DISCLAIMER, CONTENT_DISCLAIMER]
)
def test_empty_or_disclaimer_only_stays_blocked(tmp_path, body):
    svc = PharmaTranslatorService(tmp_path)
    row = draft(body=body)
    data = {"contents": [row]}
    for _ in range(2):
        svc._filter_generated_copy(data, [row])
        assert row["body"] == row["body_with_footnotes"] == ""
        assert svc._scan_compliance(data)["status"] == "blocked"


def test_replies_and_topics_do_not_keep_risky_copies(tmp_path):
    svc = PharmaTranslatorService(tmp_path)
    data = {}
    batch = svc._validate_content_batch(
        data,
        {
            "topic_matrix": [
                {
                    "group": "最好的产品",
                    "topics": [{"title": "绝对安全"}, {"title": "说明书怎么读"}],
                },
            ]
        },
        channels=["小红书图文"],
        claims_by_no={},
    )
    assert batch["topic_count"] == 1 and "最好" not in str(batch)
    replies = [
        {"q": "产品怎么样？", "a": "根治失眠。"},
        {"q": "使用前？", "a": "请咨询医师。"},
    ]
    row = svc._comment_replies_content(data, replies)
    data.update(contents=[row], content_batch=batch)
    svc._finalize_batch_copy(data, [row])
    assert row["faq"] == batch["comment_replies"] == replies[1:]
    assert "1条" in row["title"] and "根治" not in str([row, batch])
    assert "根治" in str(data["copy_filter_log"])


def test_dedup_after_removal_and_keep_other_channel_findings(tmp_path):
    svc = PharmaTranslatorService(tmp_path)
    first = draft(body="核对包装。根治失眠。")
    second = draft(content_id="c2", title="出门前", body="核对包装。无副作用。")
    data = {"contents": [first], "workflow": {"step_status": {}}}
    pool = UniqueCopy()
    assert svc._accept_generated_copy(data, first, pool)
    assert not svc._accept_generated_copy(data, second, pool)
    assert all(r["content_id"] == "c1" for r in data["copy_filter_log"])
    risk = {"content_id": "c1", "level": "block", "source": "ai", "risk_id": "ai_1"}
    data["compliance"] = {"risks": [risk, {**risk, "content_id": "old"}]}
    svc._rescan_content_batch(data)
    assert data["compliance"]["risks"] == [risk] and first["status"] == "blocked"
