import json
from copy import deepcopy
from types import SimpleNamespace

import httpx
import pytest

from astrbot.dashboard.services import pharma_competitor_report as report
from astrbot.dashboard.services import pharma_translator_service as translator
from astrbot.dashboard.services.pharma_translator_service import PharmaTranslatorService
from tests.pharma_fixtures import _feedback_project
from tests.test_pharma_workflow import (
    _attach_models,
    _competitor_analysis_output,
    _competitor_project,
    _ConcurrentCompetitorProvider,
)


def test_competitor_analysis_does_not_reuse_historical_scene_labels(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project = _feedback_project()
    project["scenes"] = [
        {
            "scene_no": "S01",
            "selected": True,
            "name": "过时人群模板",
            "target_audience": "过时人群模板",
            "search_keywords": ["过时人群模板"],
        }
    ]
    payload = service._competitor_analysis_input(project)
    assert "our_scenes" not in payload
    assert "过时人群模板" not in json.dumps(payload, ensure_ascii=False)
    assert "过时人群模板" not in service._default_competitor_keywords(project, [])


def test_competitor_model_retains_long_feedback_context(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project = _feedback_project()
    item = next(
        row for row in project["competitor"]["items"] if row["kind"] == "review"
    )
    ending = "晚上皮炎痒醒了，担心第二天开会没有精神"
    item["text"] = "使用前先了解产品信息。" * 22 + ending
    payload = service._competitor_analysis_input(project)
    feedback = next(
        row for row in payload["items"] if row["item_id"] == item["item_id"]
    )
    assert feedback["text"].endswith(ending)


@pytest.mark.asyncio
async def test_gap_generation_receives_completed_scan_analysis(tmp_path, monkeypatch):
    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    provider = _ConcurrentCompetitorProvider({})
    _attach_models(service, [provider], current=provider)
    output = _competitor_analysis_output()
    output.update(
        content_heatmap=[{"theme": "夜间困扰", "signal": "hot", "item_ids": ["c001"]}],
        competitor_signals=[
            {"brand": "竞品", "signal": "增加夜间内容", "item_ids": ["c001"]}
        ],
        gap_map=[
            {
                "scene": "夜间生活困扰",
                "evidence": "半夜醒来",
                "opportunity": "补充夜间困扰说明",
                "item_ids": ["c003", "c001"],
            }
        ],
    )
    calls = []

    async def response(candidate, prompt, instructions, *args, **kwargs):
        is_gap = kwargs["max_tokens"] == 3200
        payload = json.loads(prompt)
        if is_gap:
            assert len(calls) == 4
            context = payload["scan_analysis"]
            for key in (
                "content_heatmap",
                "trust_anchors",
                "platform_strategy",
                "competitor_signals",
                "user_voices",
            ):
                assert context[key]
            assert "our_scenes" not in payload
        calls.append((is_gap, deepcopy(payload)))
        return SimpleNamespace(completion_text=json.dumps(output, ensure_ascii=False))

    monkeypatch.setattr(service, "_stream_text_chat", response)
    result = await service.analyze_competitors("workflow-user", project["project_id"])
    assert len(calls) == 5 and calls[-1][0]
    assert result["competitor"]["analysis"]["gap_map"]


def _verified_output():
    output = _competitor_analysis_output()
    output["gap_map"] = [{
        "scene": "夜间困扰",
        "evidence": "半夜醒来",
        "opportunity": "核对竞品是否回复",
        "item_ids": ["c003", "c001"],
    }]
    output["competitor_signals"] = [
        {"signal": "已提及夜间困扰", "item_ids": ["c001"]}
    ]
    return output


@pytest.mark.asyncio
async def test_competitor_recovers_empty_or_interrupted_stream_and_keeps_valid_gaps(
    tmp_path, monkeypatch, caplog
):
    monkeypatch.setattr(translator, "COMPETITOR_ANALYSIS_RETRY_DELAY", 0)
    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    output = _verified_output()
    output["gap_map"].insert(0, {**output["gap_map"][0], "evidence": "编造的反馈"})
    provider = _ConcurrentCompetitorProvider(output)
    image = _ConcurrentCompetitorProvider({}, provider_id="nano-banana-pro")
    streams = []

    async def stream(**kwargs):
        streams.append(kwargs["max_tokens"])
        if kwargs["max_tokens"] == 1600:
            yield SimpleNamespace(is_chunk=True, completion_text="")
            return
        raise httpx.ReadError("private/request")

    provider.text_chat_stream = stream
    _attach_models(service, [image, provider], current=image)
    result = await service.analyze_competitors("workflow-user", project["project_id"])
    analysis = result["competitor"]["analysis"]
    assert not image.calls and len(streams) == len(provider.calls) == 5
    assert not analysis.get("incomplete_groups") and not analysis.get("local_review")
    assert [gap["evidence"] for gap in analysis["gap_map"]] == ["半夜醒来"]
    assert "private/request" not in caplog.text
    assert "scan_analysis" not in json.loads(provider.calls[-1]["prompt"])


@pytest.mark.asyncio
async def test_competitor_retries_only_missing_groups_and_saves_partial_progress(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(translator, "COMPETITOR_ANALYSIS_RETRY_DELAY", 0)
    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    provider = _ConcurrentCompetitorProvider(_verified_output())
    _attach_models(service, [provider], current=provider)
    failing = {800, 1000, 1600, 3200}
    attempts = []

    async def respond(**kwargs):
        tokens = kwargs["max_tokens"]
        attempts.append(tokens)
        if tokens in failing:
            raise httpx.ConnectError("private/provider")
        return SimpleNamespace(completion_text=json.dumps(provider.output))

    provider.text_chat = respond

    async def analyze(price=None):
        attempts.clear()
        result = await service.analyze_competitors(
            "workflow-user", project["project_id"], our_price=price
        )
        return result["competitor"]

    initial = await analyze()
    assert len(attempts) == 10
    # 这个小样本中夜间话题已高覆盖，本地也不应编造缺口。
    assert not initial["analysis"]["gap_map"]
    assert not service._scene_prerequisites(
        service._read_owned_project("workflow-user", project["project_id"])
    )["competitor_ready"]
    assert len(initial["analysis"]["group_errors"]) == 5
    assert "private/provider" not in json.dumps(initial)
    failing.clear()
    failing.update({800, 3200})
    partial = await analyze()
    assert len(attempts) == 7
    assert partial["analysis"]["incomplete_groups"] == ["缺口地图", "竞品信号"]
    assert partial["analysis"]["gap_map"] == initial["analysis"]["gap_map"]
    assert partial["analysis"]["user_voices"]
    assert (await analyze())["analysis_preserved"]
    assert attempts == [800, 800, 3200, 3200]
    failing.remove(3200)
    verified = await analyze()
    assert attempts == [800, 800, 3200]
    assert not verified["analysis"].get("local_review")
    assert verified["analysis"]["incomplete_groups"] == ["竞品信号"]
    failing.clear()
    completed = await analyze()
    assert attempts == [800]
    assert completed["analysis"]["gap_map"] == verified["analysis"]["gap_map"]
    assert not completed["analysis"].get("incomplete_groups")
    assert not completed["analysis"].get("group_errors")
    assert completed["items"] == initial["items"]
    assert completed["scans"] == initial["scans"]
    failing.add(800)
    await analyze()
    failing.clear()
    await analyze("88")
    assert len(attempts) == 5


@pytest.mark.asyncio
async def test_justone_competitor_recovers_all_five_groups_with_third_text_model(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(translator, "COMPETITOR_ANALYSIS_RETRY_DELAY", 0)
    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    project_id = project["project_id"]

    async def collect(*args, **kwargs):
        return [
            {
                "platform": "jd" if i < 20 else "taobao" if i < 28 else "xiaohongshu",
                "kind": "product" if i < 10 or 20 <= i < 28 else "review" if i < 20 else "post",
                "ref_id": str(i + 1),
                "text": f"睡眠体验分享 {i}",
                "price": 38.0 if i < 10 or 20 <= i < 28 else None,
            }
            for i in range(72)
        ], []

    monkeypatch.setattr(translator.pharma_competitor, "collect_justone", collect)
    service.commerce_api.save({"just_api_key": "fixture"})
    await service.scan_competitors(
        "workflow-user", project_id, mode="justone", platforms=["xiaohongshu", "taobao", "jd"],
        keywords=["睡眠体验"],
    )
    failures = [
        _ConcurrentCompetitorProvider(
            {}, provider_id=f"model-{code}",
            failure=httpx.HTTPStatusError(
                "temporary", request=httpx.Request("POST", "https://example.invalid"),
                response=httpx.Response(code),
            ),
        )
        for code in [429, 503]
    ]
    output = _verified_output()
    output["price_tiers"] = [{"price": "38", "item_ids": ["c004"]}]
    output["sample_assessment"] = {"sufficient": True, "note": "核对样本"}
    output["content_heatmap"] = [{"theme": "夜间困扰", "item_ids": ["c001"]}]
    fallback = _ConcurrentCompetitorProvider(output, provider_id="available")
    _attach_models(service, [*failures, fallback])
    result = await service.analyze_competitors("workflow-user", project_id)
    competitor = result["competitor"]
    assert len(competitor["items"]) == 75
    assert len(fallback.calls) == 5
    assert not competitor["analysis"].get("incomplete_groups")
    assert competitor["analysis"]["price_bands"]["count"] == 18
    assert competitor["analysis"]["gap_map"][0]["evidence"] == "半夜醒来"


@pytest.mark.asyncio
async def test_competitor_quota_error_stops_provider_and_falls_back(tmp_path, monkeypatch):
    service = PharmaTranslatorService(tmp_path)
    project = await _competitor_project(service, monkeypatch)
    quota = httpx.HTTPStatusError(
        "insufficient_quota", request=httpx.Request("POST", "https://example.invalid"),
        response=httpx.Response(429),
    )
    blocked = _ConcurrentCompetitorProvider({}, provider_id="blocked", failure=quota)
    fallback = _ConcurrentCompetitorProvider(_verified_output(), provider_id="fallback")
    _attach_models(service, [blocked, fallback], current=blocked)
    result = await service.analyze_competitors("workflow-user", project["project_id"])
    assert len(blocked.calls) == 2
    assert len(fallback.calls) == 5
    assert not result["competitor"]["analysis"].get("incomplete_groups")


def _post(item_id, platform, ref_id):
    return {
        "item_id": item_id,
        "platform": platform,
        "ref_id": ref_id,
        "kind": "product" if platform == "jd" else "post",
        "text": "产品成分资料",
    }


def _review(item_id, text, parent_ref=""):
    return {
        "item_id": item_id,
        "kind": "review",
        "platform": "jd",
        "parent_ref": parent_ref,
        "text": text,
    }


def _night_gap(items):
    distribution = report.scene_map(items)
    gaps = report.sample_gaps(items, distribution)
    return next(row for row in distribution if row["scene"] == "夜间休息"), next(
        row for row in gaps if row["scene"] == "夜间休息（待复核）"
    )


def test_missing_parents_preserve_counts_without_fabricated_comparisons():
    posts = [_post(f"p{i}", "douyin", str(i)) for i in range(20)]
    reviews = [
        _review("r1", "湿疹晚上睡不着，怕影响第二天工作", "missing"),
        _review("r2", "夜里皮炎痒醒了，感觉疲倦", "0"),
    ]
    distribution, gap = _night_gap(posts + reviews)
    assert distribution["total"] == 20
    assert distribution["coverage"] == 0
    assert distribution["feedback_count"] == 2
    assert set(gap["item_ids"]) == {"r1", "r2"}
    assert gap["suggested_priority"] == "P1"
    assert "2 条评论缺少对应原帖或商品" in gap["evidence"]


def test_verified_parents_support_gap_and_platforms_do_not_cross():
    posts = [_post("correct", "jd", "0")] + [
        _post(f"p{i}", "douyin", str(i)) for i in range(19)
    ]
    reviews = [
        _review("r1", "湿疹晚上睡不着，怕影响第二天工作", "0"),
        _review("r2", "夜里皮炎痒醒了，感觉疲倦", "0"),
    ]
    distribution, gap = _night_gap(posts + reviews)
    assert distribution["total"] == 20 and distribution["feedback_count"] == 2
    assert gap["suggested_priority"] == "P0"
    assert set(gap["item_ids"]) == {"r1", "r2", "correct"}
    assert "缺少对应原帖" not in gap["evidence"]


def test_reviews_without_content_are_retained_as_unverified_questions():
    distribution, gap = _night_gap([_review("r1", "夜里湿疹很痒，睡不着")])
    assert distribution["total"] == 0 and distribution["share"] is None
    assert gap["item_ids"] == ["r1"] and gap["suggested_priority"] == "P1"
    assert "缺少对应原帖或商品" in gap["evidence"]


@pytest.mark.parametrize("platform", [None, " jd ", "douyin"])
def test_normalized_scan_preserves_declared_platform_scope(tmp_path, platform):
    service = PharmaTranslatorService(tmp_path)
    project = _feedback_project()
    refs = ["w", "p", "n", "d"]
    marker = "明确平台的待核验内容"
    declared = {"platform": platform} if platform is not None else {}
    raw = {
        "gap_map": [
            {
                **declared,
                "scene": marker,
                "opportunity": "核对使用限制",
                "item_ids": refs,
            }
        ],
        "content_heatmap": [
            {**declared, "theme": marker, "signal": "new", "item_ids": refs}
        ],
        "trust_anchors": [
            {
                **declared,
                "type": "data",
                "label": marker,
                "stance": "lead",
                "item_ids": refs,
            }
        ],
        "competitor_signals": [{**declared, "signal": marker, "item_ids": refs}],
        "platform_strategy": [
            {
                "platform": (platform or "jd").strip(),
                "strategy": marker,
                "item_ids": refs,
            }
        ],
    }
    before = deepcopy(raw)

    analysis = service._validate_competitor_analysis(project, raw)

    assert raw == before
    for group in (
        "gap_map",
        "content_heatmap",
        "trust_anchors",
        "competitor_signals",
    ):
        row = analysis[group][0]
        if platform is None:
            assert "platform" not in row
        else:
            assert row["platform"] == platform.strip()
    assert analysis["platform_strategy"][0]["platform"] == (platform or "jd").strip()


def test_feedback_comparison_and_unique_high_likes_survive_sampling_limits(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    reviews = [
        {
            "item_id": str(i),
            "kind": "review",
            "platform": "jd",
            "parent_ref": "11",
            "likes": i,
            "text": f"在办公室工作时因为皮炎分心，第{i}次了",
        }
        for i in range(25)
    ]
    items = [
        _feedback_project()["competitor"]["items"][0],
        *reviews,
        {
            **reviews[1],
            "item_id": "top",
            "likes": 800,
            "text": reviews[1]["text"] + "！",
        },
        {**reviews[0], "item_id": "empty", "text": "系统默认好评", "likes": 900},
    ]
    distribution = report.scene_map(items)
    gaps = report.sample_gaps(items, distribution)
    assert gaps[0]["item_ids"][0] == "top"
    assert len(gaps[0]["item_ids"]) == 20 and "p" in gaps[0]["item_ids"]
    result = service._validate_competitor_analysis(
        {"competitor": {"items": items}},
        {
            "gap_map": gaps,
            "user_voices": [{"item_id": "1", "quote": reviews[1]["text"]}],
        },
    )
    assert result["user_voices"][0]["item_id"] == "top"
    assert result["sample_assessment"]["feedback_count"] == 25
