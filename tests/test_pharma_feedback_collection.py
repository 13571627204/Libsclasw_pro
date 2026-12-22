from types import SimpleNamespace

import pytest

from astrbot.dashboard.services import pharma_competitor as collector
from astrbot.dashboard.services.pharma_competitor_scope import ProductScope


@pytest.mark.asyncio
@pytest.mark.parametrize("platform", ["douyin", "xiaohongshu"])
async def test_rank_actual_comments_before_sampling_and_keep_source(platform):
    source = "https://example.org/post/10"
    parent_key = "aweme_id" if platform == "douyin" else "note_id"
    reply_key = "cid" if platform == "douyin" else "comment_id"
    likes_key = "digg_count" if platform == "douyin" else "like_count"
    quote = "开会时皮炎发痒，无法集中注意力"
    post = {parent_key: "10", "desc": "皮炎的困扰", "likes": 98765, "url": source}

    async def query(_platform, action, _params):
        if action == "search":
            return {"data": {"items": [post]}}
        if action == "comments":
            rows = [
                {"text": "该用户未填写评价", likes_key: 99999},
                {"name": "用户名字", "user": {"text": "用户签名"}},
                {"title": "关于皮炎的营销标题", "desc": "视频描述"},
                {"text": quote, likes_key: 7},
                *[{"text": f"皮炎的反馈{i}", likes_key: i} for i in range(20)],
                {
                    parent_key: "10",
                    reply_key: "42",
                    "text": quote + "。",
                    likes_key: "1.2万",
                },
                {"text": "与本品无关的开箱分享", likes_key: 99999},
            ]
            return {"data": {"title": "热度标题", "comments": rows, "has_more": False}}
        return {"data": {}}

    scope = ProductScope.from_project(
        {"fields": [{"field_code": "indications", "value": "用于皮炎"}]}
    )
    rows, warnings = await collector.collect_justone(
        SimpleNamespace(query=query), [platform], ["皮炎"], social_count=1, scope=scope
    )
    assert not warnings
    comments = [row for row in rows if row["kind"] == "comment"]
    assert len(comments) == 20
    top = comments[0]
    assert top["text"] == quote + "。" and top["likes"] == 12000
    assert top["ref_id"] == "42" and top["parent_ref"] == "10"
    assert top["url"] == source
    assert [row["likes"] for row in comments[1:]] == list(range(19, 0, -1))


@pytest.mark.asyncio
async def test_ecommerce_uses_only_original_buyer_reviews_and_keeps_tmall_source():
    sources = {
        "taobao": "https://detail.tmall.com/item.htm?id=21",
        "jd": "https://item.jd.com/21.html",
    }
    calls = []

    async def query(platform, action, _params):
        if action == "search":
            calls.append(platform)
            product = {"itemId": "21", "title": "测试商品", "url": sources[platform]}
            return {"data": {"items": [product]}}
        if action == "reviews":
            valid = (
                {"rateId": "31", "rateContent": "夜里总是痒醒"}
                if platform == "taobao"
                else {"commentId": "32", "commentData": "使用时有刺痛感"}
            )
            rows = [
                {"title": "商品介绍", "replyList": [{"text": "商家回复"}]},
                {"content": "", "append": {"content": "补充说明"}},
                {"content": "此用户没有填写评价"},
                {"content": "该用户觉得商品不错，给出了5星好评。"},
                {"user": {"name": "商家名称", "text": "作者介绍"}},
                {"itemId": "21", "comments": [{"text": "商家回复"}], **valid},
            ]
            return {"data": {"result": {"comments": rows}}}
        return {"data": {}}

    rows, warnings = await collector.collect_justone(
        SimpleNamespace(query=query), ["tmall", "jd"], ["测试商品"], ecommerce_count=1
    )
    assert not warnings and sorted(calls) == ["jd", "taobao"]
    feedback = [row for row in rows if row["kind"] == "review"]
    assert sorted((row["ref_id"], row["text"]) for row in feedback) == [
        ("31", "夜里总是痒醒"),
        ("32", "使用时有刺痛感"),
    ]
    for row in feedback:
        assert row["parent_ref"] == "21" and row["url"] == sources[row["platform"]]


@pytest.mark.asyncio
async def test_unrelated_page_does_not_hide_feedback_on_next_page():
    async def query(_platform, action, params):
        if action == "search":
            return {"data": [{"aweme_id": "15", "desc": "湿疹的困扰"}]}
        if action == "comments":
            first = params["page"] == 1
            return {
                "comments": [{"text": "看完了谢谢" if first else "孩子夜里睡不好"}],
                "has_more": first,
            }
        return {}

    rows, _ = await collector.collect_justone(
        SimpleNamespace(query=query),
        ["douyin"],
        ["湿疹"],
        social_count=1,
        scope=ProductScope.from_project({"product_name": "湿疹的困扰"}),
    )
    assert [row["text"] for row in rows if row["kind"] == "comment"] == [
        "孩子夜里睡不好"
    ]


def test_rescan_keeps_distinct_endings_and_stable_ids_for_duplicate_feedback():
    prefix = "同样一段很长的经历" * 15
    first = {
        "kind": "comment",
        "platform": "douyin",
        "parent_ref": "10",
        "text": prefix + "半夜痒醒",
        "likes": 2,
    }
    saved, _ = collector.merge_items([], [first], mode="justone")
    merged, added = collector.merge_items(
        saved,
        [
            {**first, "text": first["text"] + "。", "likes": 50},
            {**first, "text": prefix + "开会走神"},
            {**first, "parent_ref": "20"},
        ],
        mode="justone",
    )
    assert len(merged) == 3 and added == 2
    assert merged[0]["likes"] == 50 and saved[0]["likes"] == 2
    assert merged[0]["uid"] == saved[0]["uid"]
    assert merged[0]["item_id"] == saved[0]["item_id"]


@pytest.mark.asyncio
async def test_tikhub_comment_links_to_parent_instead_of_fabricated_video(monkeypatch):
    async def post(_path, _params):
        return {"data": [{"aweme_id": "10", "desc": "视频正文", "digg_count": 500}]}

    async def get(path, _params):
        if "comments" in path:
            return {
                "comments": [{"aweme_id": "10", "cid": "20", "text": "孩子夜里痒醒"}]
            }
        return {}

    monkeypatch.setattr(collector, "tikhub_proxy", lambda: None)
    monkeypatch.setattr(
        collector, "_TikHubClient", lambda *_: SimpleNamespace(post=post, get=get)
    )
    rows, warnings = await collector.collect_tikhub(
        ["douyin"], ["皮炎"], per_keyword=1, api_key="mock"
    )
    assert not warnings
    parent, comment = rows
    assert comment["ref_id"] == "20" and comment["parent_ref"] == "10"
    assert comment["url"] == parent["url"] == "https://www.douyin.com/video/10"
    assert comment["likes"] is None
