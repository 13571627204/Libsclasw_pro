import pytest

from astrbot.dashboard.services import pharma_content_support as support
from astrbot.dashboard.services.pharma_translator_service import PharmaTranslatorService
from tests.pharma_fixtures import _feedback_project


def test_known_shared_passages_do_not_merge_distinct_situations():
    shared = "已确认的说明书资料与必要使用提示。" * 40
    morning = "明早有会议，晚上躺在床上还睡不着，担心汇报时走神。"
    afternoon = "午休在办公室睡不着，下午处理工作时没有精神，怕核对资料出错。"
    unique = support.UniqueCopy()
    assert unique.accept("早会前的困扰", morning + shared, common_passages=[shared])
    assert unique.accept("午休后的困扰", afternoon + shared, common_passages=[shared])
    assert not unique.accept("早会前的困扰", afternoon, common_passages=[shared])
    assert not unique.accept(
        "重新起一个标题", morning + shared, common_passages=[shared]
    )


def test_common_passages_still_reject_long_copy_with_only_a_new_opening():
    shared = "已确认的说明书资料与必要使用提示。" * 40
    story = (
        "周一早晨要参加会议，晚上躺在床上反复惦记发言内容。"
        "因为迟迟睡不着，担心第二天无法集中注意力完成工作，"
        "想把当前困扰和需要核实的问题整理清楚。"
    )
    unique = support.UniqueCopy()
    assert unique.accept("会议前一晚", story + shared, common_passages=[shared])
    assert not unique.accept(
        "换一个标题", "新的开场。" + story + shared, common_passages=[shared]
    )


def test_channel_batch_filters_duplicate_copy_before_filling_quota(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    project = _feedback_project()
    inputs = service._content_batch_inputs(project, ["小红书图文", "抖音短视频"])
    common = {"group_name": "使用信息", "claim_nos": ["E"]}
    seed = (
        "先了解产品说明书中的使用信息，再整理需要向药师核对的问题。"
        "将完整的产品名称、使用方法和注意事项写下来，核对信息出处，"
        "并保留尚未获得明确答复的问题，方便之后进一步确认。"
    )
    pool = support.UniqueCopy()

    def build(channel, candidates):
        return service._validate_channel_contents(
            project,
            channel,
            [{**common, "title": title, "body": body} for title, body in candidates],
            quota=1,
            unique=pool,
            claims_by_no=inputs["claims_by_no"],
        )

    assert len(build("小红书图文", [("夜间陪伴", seed)])) == 1
    fresh = build(
        "抖音短视频",
        [
            ("夜间 陪伴！", "另外一条内容"),
            ("换标题", seed + "。"),
            ("只换开头", "夜里。" + seed),
            ("新的选题", "从第二天的安排说起，哪些事情让人挂心？"),
        ],
    )
    assert [row["title"] for row in fresh] == ["新的选题"]
    assert all("scene_id" not in row and "scene_no" not in row for row in fresh)


def test_normalized_copy_keys_ignore_width_case_and_punctuation():
    assert support.key("ＡＢＣ 使用说明！") == support.key("abc-使用说明")


def test_feedback_ranking_preserves_highest_likes_source_and_unique_text():
    items = [
        {
            "item_id": "old",
            "kind": "review",
            "platform": "jd",
            "text": "使用时有刺痛感",
            "likes": 4,
        },
        {
            "item_id": "top",
            "kind": "comment",
            "platform": "douyin",
            "text": "使用时有刺痛感！",
            "likes": 90,
        },
        {
            "item_id": "other",
            "kind": "review",
            "platform": "taobao",
            "text": "包装打开后难以保存",
            "likes": 20,
        },
        {"item_id": "empty", "kind": "review", "text": "系统默认好评", "likes": 100},
        {
            "item_id": "product",
            "kind": "product",
            "text": "使用时有刺痛感",
            "likes": 100,
        },
    ]
    ranked = support.ranked_feedback(items)
    assert [row["item_id"] for row in ranked] == ["top", "other"]
    assert ranked[0] is items[1]
    assert ranked[0]["platform"] == "douyin"


def test_parent_references_are_scoped_to_each_platform():
    items = [
        {"item_id": "jd-product", "kind": "product", "platform": "jd", "ref_id": "11"},
        {
            "item_id": "douyin-post",
            "kind": "post",
            "platform": "douyin",
            "ref_id": "11",
        },
        {"item_id": "review", "kind": "review", "platform": "jd", "ref_id": "11"},
        {"item_id": "unknown", "kind": "product", "ref_id": "11"},
    ]
    assert support.parent_index(items) == {
        ("jd", "11"): "jd-product",
        ("douyin", "11"): "douyin-post",
    }


@pytest.mark.parametrize(
    "change",
    [
        {"context_only": True},
        {"indirect": True},
        {"source_type": "manual_input"},
        {"source_type": "manual_review"},
        {"source_kind": "leaflet"},
        {"excerpt": "尚未证实可用于皮炎"},
    ],
)
def test_supporting_sources_exclude_unverified_or_contradictory_records(change):
    citation = {"source_channel": "uploaded", "excerpt": "用于皮炎", **change}
    claim = {"text": "用于皮炎", "source_channel": "uploaded", "citations": [citation]}
    assert support.supporting_sources(claim) == {}


def test_supporting_sources_keep_primary_study_cross_references():
    uploaded = {
        "source_channel": "uploaded",
        "source_kind": "clinical",
        "source_label": "上传研究",
        "excerpt": "止痒",
        "reference_id": "PMID:12345678",
    }
    public = {
        "source_channel": "pubmed",
        "source_kind": "clinical",
        "source_label": "PubMed",
        "excerpt": "Adults in a trial of itch relief.",
        "reference_id": "PMID:12345678",
        "matched_terms": ["itch"],
        "score": 1,
    }
    claim = {
        "text": "止痒",
        "source_channel": "uploaded",
        "citations": [uploaded, public],
    }
    sources = support.supporting_sources(claim)
    assert sources == {"uploaded": uploaded, "pubmed": public}
