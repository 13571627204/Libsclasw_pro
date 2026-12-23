from __future__ import annotations

import asyncio
from collections import Counter
from types import SimpleNamespace

import httpx
import pytest

from astrbot.dashboard.api.pharma_translator import get_service
from astrbot.dashboard.services import pharma_competitor
from astrbot.dashboard.services.commerce_api_service import (
    CommerceApiError,
    CommerceApiService,
)
from astrbot.dashboard.services.pharma_competitor import (
    _parse_price,
    _price_from_payload,
    collect_justone,
    merge_items,
)
from astrbot.dashboard.services.pharma_translator_service import (
    PharmaTranslatorService,
    _upgrade_competitor_products,
)


class FakeJustOne:
    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    async def query(self, platform, action, params):
        call = (platform, action, dict(params))
        self.calls.append(call)
        return self.handler(*call)


def test_pharma_api_uses_shared_commerce_credential_store():
    old_store = object()
    shared_store = object()
    pharma_service = SimpleNamespace(commerce_api=old_store)
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                services=SimpleNamespace(
                    pharma_translator=pharma_service,
                    commerce_api=shared_store,
                )
            )
        )
    )

    assert get_service(request) is pharma_service
    assert pharma_service.commerce_api is shared_store


def _post(post_id, title, likes=0):
    return {
        "aweme_id": post_id,
        "desc": title,
        "statistics": {"digg_count": likes, "comment_count": 2},
    }


def _note(note_id, title, likes=0):
    return {
        "note_id": note_id,
        "title": title,
        "desc": title + " 用户体验分享",
        "interact_info": {"liked_count": likes, "comment_count": 2},
    }


@pytest.mark.asyncio
async def test_social_recovers_search_detail_and_comment_without_duplicate_warnings(
    monkeypatch,
):
    monkeypatch.setattr(pharma_competitor, "JUSTONE_RETRY_DELAY", 0)
    counts = Counter()

    def respond(platform, action, params):
        key = (platform, action, params.get("page", 1))
        counts[key] += 1
        if action == "search" and params["page"] == 1:
            return {"data": {"aweme_list": [_post("11", "夜间睡眠分享")],
                             "has_more": 1, "search_id": "original"}}
        if action == "search":
            assert params["searchId"] == "original"
            if counts[key] == 1:
                raise httpx.ReadTimeout("private/request")
            return {"data": {"aweme_list": [_post("12", "睡眠体验分享")], "has_more": 0}}
        if counts[key] == 1:
            raise CommerceApiError("采集服务连接中断", 502, retryable=True)
        if action == "detail":
            return {"data": {"aweme_detail": _post(params["videoId"], "睡眠详情")}}
        return {"data": {"comments": [{"cid": "r" + params["awemeId"],
                                        "text": "夜里经常醒来"}], "has_more": 0}}

    rows, warnings = await collect_justone(
        FakeJustOne(respond), ["douyin"], ["睡眠"], social_count=2
    )
    assert not warnings
    assert counts["douyin", "search", 2] == 2
    assert counts["douyin", "comments", 1] == counts["douyin", "detail", 1] == 3
    assert {row["ref_id"] for row in rows if row["kind"] == "post"} == {"11", "12"}
    assert {row["parent_ref"] for row in rows if row["kind"] == "comment"} == {"11", "12"}


@pytest.mark.asyncio
async def test_social_permissions_stop_retries_but_keep_other_platform(monkeypatch):
    monkeypatch.setattr(pharma_competitor, "JUSTONE_RETRY_DELAY", 0)

    def respond(platform, action, params):
        if platform == "douyin":
            raise CommerceApiError("接口权限不足", 502, upstream_code=600, retryable=True)
        if action == "search":
            return {"data": {"items": [_note("x1", "睡眠经验")], "has_more": 0}}
        return {"data": {}}

    api = FakeJustOne(respond)
    rows, warnings = await collect_justone(
        api, ["douyin", "xiaohongshu"], ["睡眠", "夜间"], social_count=1
    )
    assert sum(p == "douyin" for p, _, _ in api.calls) == 1
    assert [row["platform"] for row in rows] == ["xiaohongshu"]
    assert any("抖音实际采集 0 条" in warning for warning in warnings)
    assert any("权限不足" in warning for warning in warnings)


@pytest.mark.asyncio
async def test_social_collection_uses_documented_pagination_and_separate_limits():
    def respond(platform, action, params):
        if action == "search" and platform == "douyin":
            if params["page"] == 1:
                assert params["sortType"] == "_1"
                assert "cursor" not in params and "count" not in params
                return {
                    "code": 0,
                    "data": {
                        "aweme_list": [_post("d1", "抖音睡眠调理经验分享", 100)],
                        "has_more": 1,
                        "business_config": {
                            "next_page": {"search_id": "douyin-page-two"}
                        },
                    },
                }
            assert params == {
                "keyword": "睡眠产品",
                "page": 2,
                "sortType": "_1",
                "searchId": "douyin-page-two",
            }
            return {
                "code": 0,
                "data": {
                    "aweme_list": [_post("d2", "抖音第二条睡眠内容", 50)],
                    "has_more": 0,
                },
            }
        if action == "search" and platform == "xiaohongshu":
            assert params["sort"] == "popularity_descending"
            assert "count" not in params
            title = "小红书睡眠经验一" if params["page"] == 1 else "小红书睡眠经验二"
            return {
                "code": 0,
                "data": {
                    "items": [_note(f"x{params['page']}", title, 80)],
                    "has_more": int(params["page"] == 1),
                },
            }
        if action == "detail":
            if platform == "douyin":
                assert params in ({"videoId": "d1"}, {"videoId": "d2"})
                return {
                    "code": 0,
                    "data": {
                        "aweme_detail": _post(params["videoId"], "抖音详情内容", 120)
                    },
                }
            assert params in ({"noteId": "x1"}, {"noteId": "x2"})
            return {
                "code": 0,
                "data": {"note": _note(params["noteId"], "小红书详情内容", 90)},
            }
        if action == "comments" and platform == "douyin":
            assert params == {"awemeId": params["awemeId"], "page": 1}
            return {
                "code": 0,
                "data": {
                    "comments": [{"cid": "dc1", "text": "抖音用户反馈睡眠有所改善"}],
                    "has_more": 0,
                },
            }
        if action == "comments" and platform == "xiaohongshu":
            if "lastCursor" not in params:
                assert params == {"noteId": params["noteId"]}
                return {
                    "code": 0,
                    "data": {
                        "comments": [
                            {"comment_id": "xc1", "content": "小红书用户说入睡更快了"}
                        ],
                        "cursor": "cursor/next==",
                        "has_more": 1,
                    },
                }
            assert params == {"noteId": params["noteId"], "lastCursor": "cursor/next=="}
            return {
                "code": 0,
                "data": {
                    "comments": [
                        {"comment_id": "xc2", "content": "小红书用户补充真实感受"}
                    ],
                    "cursor": "",
                    "has_more": 0,
                },
            }
        raise AssertionError(f"Unexpected JustOne call: {platform} {action} {params}")

    api = FakeJustOne(respond)
    items, warnings = await collect_justone(
        api,
        ["douyin", "xiaohongshu"],
        ["睡眠产品"],
        social_count=2,
        ecommerce_count=1,
    )

    posts = [item for item in items if item["kind"] == "post"]
    comments = [item for item in items if item["kind"] == "comment"]
    assert len([item for item in posts if item["platform"] == "douyin"]) == 2
    assert len([item for item in posts if item["platform"] == "xiaohongshu"]) == 2
    assert any(item["ref_id"] == "d1" and item.get("detail_data") for item in posts)
    assert len(comments) == 6
    assert not warnings


@pytest.mark.asyncio
async def test_ecommerce_keeps_title_and_id_only_products_and_paginates():
    def respond(platform, action, params):
        if action == "search":
            assert platform == "jd"
            return {
                "code": 0,
                "data": {
                    "items": [
                        {
                            "itemId": f"jd-{params['page']}",
                            "title": f"同功能竞品商品{params['page']}",
                        }
                    ],
                    "has_more": int(params["page"] == 1),
                },
            }
        if action in {"detail", "price", "reviews"}:
            return {"code": 0, "data": {}}
        raise AssertionError(f"Unexpected JustOne call: {platform} {action} {params}")

    api = FakeJustOne(respond)
    items, warnings = await collect_justone(
        api,
        ["jd"],
        ["睡眠产品"],
        social_count=100,
        ecommerce_count=2,
    )

    products = [item for item in items if item["kind"] == "product"]
    assert [item["ref_id"] for item in products] == ["jd-1", "jd-2"]
    assert [call[2]["page"] for call in api.calls if call[1] == "search"] == [1, 2]
    assert not warnings


@pytest.mark.asyncio
async def test_legacy_ecommerce_platform_collects_taobao_and_jd():
    def respond(platform, action, params):
        if action == "search":
            return {
                "code": 0,
                "data": {
                    "items": [{"itemId": f"{platform}-1", "title": "同功能竞品"}],
                    "has_more": 0,
                },
            }
        if action in {"detail", "reviews", "sales", "price"}:
            return {"code": 0, "data": {}}
        raise AssertionError(f"Unexpected JustOne call: {platform} {action} {params}")

    api = FakeJustOne(respond)
    items, warnings = await collect_justone(
        api, ["ecommerce"], ["同功能"], ecommerce_count=1
    )

    assert {item["platform"] for item in items if item["kind"] == "product"} == {
        "taobao",
        "jd",
    }
    assert not warnings


@pytest.mark.asyncio
async def test_ecommerce_prices_and_specs_come_from_nested_justone_fields():
    def respond(platform, action, params):
        if action == "search":
            if platform == "taobao":
                return {
                    "data": {
                        "items": [
                            {
                                "itemId": "tb-1",
                                "title": "淘宝同功能商品",
                                "priceInfo": {"salePrice": "¥39.90"},
                                "props": [{"name": "规格", "value": "20g/支"}],
                                "brandName": "测试品牌",
                            }
                        ],
                        "has_more": 0,
                    }
                }
            return {
                "data": {
                    "items": [{"itemId": "123456", "title": "京东同功能商品"}],
                    "has_more": 0,
                }
            }
        if platform == "jd" and action == "price":
            return {
                "data": {
                    "items": [{"skuId": "123456", "priceInfo": {"price": "29.80"}}]
                }
            }
        if action == "detail":
            if platform == "jd":
                return {
                    "data": {
                        "item": {
                            "itemId": "123456",
                            "title": "京东同功能商品",
                            "specification": "15g×2支",
                            "brand": "另一个品牌",
                        }
                    }
                }
            return {"data": {}}
        if action in {"sales", "reviews"}:
            return {"data": {}}
        raise AssertionError(f"Unexpected JustOne call: {platform} {action} {params}")

    items, _ = await collect_justone(
        FakeJustOne(respond), ["taobao", "jd"], ["同功能"], ecommerce_count=1
    )
    products = {item["platform"]: item for item in items if item["kind"] == "product"}

    assert products["taobao"]["price"] == 39.9
    assert products["taobao"]["spec"] == "规格：20g/支"
    assert products["taobao"]["brand"] == "测试品牌"
    assert products["jd"]["price"] == 29.8
    assert products["jd"]["spec"] == "15g×2支"
    assert products["jd"]["brand"] == "另一个品牌"


def test_price_parser_requires_a_price_value_instead_of_any_number():
    assert _parse_price("¥39.90") == 39.9
    assert _parse_price("29.80") == 29.8
    assert _parse_price("2件装 39.90") is None
    assert (
        _price_from_payload({"meta": {"count": 5520}, "data": {"price": "55.20"}})
        == 55.2
    )
    assert _price_from_payload({"data": {"skuId": 5520, "stock": 8900}}) is None


def test_default_search_terms_include_product_indication_audience_and_literature():
    service = object.__new__(PharmaTranslatorService)
    keywords = service._default_competitor_keywords(
        {
            "product_name": "安睡片",
            "scenes": [
                {
                    "selected": True,
                    "search_keywords": ["入睡困难"],
                    "symptom_keywords": ["夜间易醒"],
                    "target_audience": "中老年人群",
                    "audience": ["睡眠质量下降者"],
                }
            ],
            "literature_claims": [
                {
                    "claim_type": "efficacy",
                    "text": "改善睡眠质量",
                    "status": "approved",
                },
                {
                    "claim_type": "audience",
                    "text": "适用于成年人",
                    "status": "approved",
                },
                {
                    "claim_type": "efficacy",
                    "text": "不可采用的表述",
                    "status": "rejected",
                },
            ],
        },
        ["竞品品牌"],
    )

    assert "安睡片" in keywords
    assert "入睡困难" not in keywords
    assert "中老年人群" not in keywords
    assert "改善睡眠质量" in keywords
    assert "适用于成年人" in keywords
    assert "不可采用的表述" not in keywords


def test_competitor_analysis_receives_collected_sales():
    service = object.__new__(PharmaTranslatorService)
    model_input = service._competitor_analysis_input(
        {
            "product_name": "产品",
            "product_type": "OTC",
            "fields": [],
            "scenes": [],
            "competitor": {
                "our_price": "39",
                "brands": [],
                "items": [
                    {
                        "item_id": "taobao-1",
                        "platform": "taobao",
                        "kind": "product",
                        "title": "同功能竞品",
                        "sales": 1234,
                        "price": 29.9,
                    }
                ],
            },
        }
    )
    assert model_input["items"][0]["sales"] == 1234


@pytest.mark.asyncio
@pytest.mark.parametrize("supplement", [False, True])
async def test_justone_falls_back_on_taobao_301_and_maps_sku_and_sales(
    tmp_path,
    supplement,
):
    paths = []

    def handler(request):
        path = request.url.path
        paths.append(path)
        if path == "/api/taobao/search-item-list/v2":
            return httpx.Response(200, json={"code": "301"})
        if path == "/api/taobao/search-item-list/v1":
            assert request.url.params["page"] == "1"
            data = {
                "model": {
                    "itemList": [
                        {
                            "itemId": 123,
                            "itemName": "测试商品",
                            "priceZKYuanDouble": 32.8,
                        }
                    ]
                }
            }
        elif path == "/api/taobao/get-item-detail/v2":
            data = {
                "item_id": 123,
                "price_info": {"price": "15-59"},
                "skus": [
                    {"sale_price": "15", "props_names": "规格:过期包装", "stock": 0},
                    {"sale_price": "32.80", "props_names": "规格:10g×2支", "stock": 3},
                    {"sale_price": "59", "props_names": "规格:10g×4支", "stock": 3},
                ],
            }
        elif path == "/api/taobao/get-item-sale/v1":
            data = {"biz30day": 200}
        elif path == "/api/taobao/get-item-comment/v3":
            data = {"comments": [{"rateId": 132, "content": "实际买家评价"}]}
        else:
            raise AssertionError(path)
        return httpx.Response(200, json={"code": 0, "data": data})

    api = CommerceApiService(tmp_path / "mock", transport=httpx.MockTransport(handler))
    api.save({"just_api_key": "fixture"})
    items, warnings = await collect_justone(
        api, ["taobao"], ["测试"], ecommerce_count=1, supplement=supplement
    )
    assert len(paths) == 5
    assert "/api/taobao/get-social-feed/v1" not in paths
    assert len(warnings) == 1 and "301" in warnings[0]
    assert {row["kind"] for row in items} == {"product", "review"}
    assert [row["text"] for row in items if row["kind"] == "review"] == ["实际买家评价"]
    product = next(row for row in items if row["kind"] == "product")
    assert (product["price"], product["spec"], product["sales"]) == (
        32.8,
        "10g×2支",
        200,
    )


@pytest.mark.asyncio
async def test_search_cards_price_priority_jd_minor_units_and_product_identity():
    def handler(platform, action, params):
        if platform == "taobao" and action == "search":
            return {
                "data": {
                    "itemsArray": [
                        {"title": "忽略无编号卡片", "price": 1},
                        {
                            "item_id": "101",
                            "title": "同名商品",
                            "priceShow": {"price": "29.50"},
                            "price": "88",
                            "labelOrder": [
                                {
                                    "structuredUSPInfo": [
                                        {
                                            "propertyName": "规格",
                                            "propertyValueName": "100ml",
                                        }
                                    ]
                                }
                            ],
                        },
                        {"item_id": "102", "title": "同名商品", "price": "30"},
                    ]
                }
            }
        if action == "search":
            return {
                "data": {
                    "products": [{"id": "201", "title": "京东商品", "price": "55.20"}],
                    "has_more": False,
                }
            }
        if platform == "jd" and action == "detail":
            return {
                "data": {
                    "num_iid": "201",
                    "cid": "998",
                    "price": "55.20",
                    "skus": {
                        "sku": [
                            {"sku_id": "999", "properties_name": "0:0:规格:别的商品"},
                            {"sku_id": "201", "properties_name": "0:1:规格:25g/支"},
                        ]
                    },
                }
            }
        if action == "price":
            return {
                "data": {
                    "data": [
                        {"good_id": "999", "price": 100},
                        {"good_id": "201", "price": 5520},
                    ]
                }
            }
        return {"data": {}}

    items, warnings = await collect_justone(
        FakeJustOne(handler), ["taobao", "jd"], ["测试"], ecommerce_count=2
    )
    assert len(warnings) == 1 and "京东" in warnings[0]
    assert [(i["ref_id"], i["price"], i["spec"]) for i in items] == [
        ("101", 29.5, "100ml"),
        ("102", 30, ""),
        ("201", 55.2, "25g/支"),
    ]
    assert (
        _price_from_payload({"data": [{"good_id": "999", "price": 8900}]}, "201")
        is None
    )
    assert _price_from_payload({"recommendations": [{"price": 55.2}]}) is None
    merged, added = merge_items([], items, mode="justone")
    assert added == 3
    refreshed, added = merge_items(
        merged, [{**items[-1], "price": 59, "title": "新标题"}], mode="justone"
    )
    assert added == 0
    assert refreshed[-1]["price"] == 59 and merged[-1]["price"] == 55.2
    assert refreshed[-1]["item_id"] == merged[-1]["item_id"] == "c003"
    assert refreshed[-1]["uid"] == merged[-1]["uid"]


def test_legacy_jd_replay_corrects_price_once_and_preserves_references():
    state = {
        "items": [
            {
                "item_id": "c001",
                "platform": "jd",
                "kind": "product",
                "source_mode": "justone",
                "ref_id": "65",
                "price": 5520,
                "detail_data": {
                    "num_iid": "321",
                    "cid": "65",
                    "price": "55.20",
                    "props": [{"name": "产品规格", "value": "15克"}],
                },
                "price_data": {"data": [{"good_id": "321", "price": 5520}]},
            },
            {
                "item_id": "c002",
                "platform": "jd",
                "kind": "product",
                "source_mode": "justone",
                "ref_id": "88",
                "price": 8900,
                "price_data": {"data": [{"good_id": "88", "price": 8900}]},
            },
        ],
        "analyzed_at": "earlier",
        "analysis": {"price_tiers": [], "sample_assessment": {}},
    }
    _upgrade_competitor_products(state)
    _upgrade_competitor_products(state)
    assert [i["price"] for i in state["ecommerce_items"]] == [55.2, 89]
    assert state["items"][0]["ref_id"] == "321"
    assert state["analysis"]["price_tiers"][0]["item_ids"] == ["c001"]
    assert state["analysis"]["price_bands"]["median"] == 72.1
    assert state["analysis"]["price_tiers"][1]["spec"] == ""


def test_legacy_store_questions_are_archived_without_breaking_references():
    product = {
        "platform": "taobao",
        "kind": "product",
        "item_id": "c001",
        "title": "测试商品",
        "price": 25,
        "price_source": "detail",
    }
    question = {
        "platform": "taobao",
        "kind": "question",
        "item_id": "c002",
        "text": "旧问答",
    }
    review = {
        "platform": "taobao",
        "kind": "review",
        "item_id": "c003",
        "text": "买家评价",
    }
    post = {"platform": "zhihu", "kind": "post", "item_id": "c004", "text": "知乎回答"}
    state = {
        "items": [product, question, review, post],
        "ecommerce_items": [product, question, review],
        "social_items": [post],
    }
    _upgrade_competitor_products(state)
    assert state["items"][1] == question
    assert state["ecommerce_items"] == [product, review]
    assert state["social_items"] == [post]
    service = object.__new__(PharmaTranslatorService)
    payload = service._competitor_analysis_input({"competitor": state})
    assert {row["item_id"] for row in payload["items"]} == {"c001", "c003", "c004"}
    assert sum(row["count"] for row in payload["sample_counts"]) == 3


def test_mixed_platform_analysis_uses_all_prices_and_balances_samples():
    service = object.__new__(PharmaTranslatorService)
    items = [
        {
            "platform": "douyin",
            "kind": "post",
            "item_id": f"d{i}",
            "likes": 999,
            "price": 1200,
            "text": "高赞内容" * 30,
        }
        for i in range(150)
    ]
    items.extend(
        [
            {
                "platform": "xiaohongshu",
                "kind": "comment",
                "item_id": "x",
                "text": "评论内容",
            },
            {
                "platform": "taobao",
                "kind": "product",
                "item_id": "t",
                "title": "淘宝商品",
                "price": 20,
                "spec": "20g",
            },
            {
                "platform": "jd",
                "kind": "product",
                "item_id": "j",
                "title": "京东商品",
                "price": 40,
            },
            {
                "platform": "jd",
                "kind": "review",
                "item_id": "r",
                "text": "评价",
                "price": 1234,
            },
        ]
    )
    data = {
        "competitor": {
            "items": items,
            "scans": [{"one_click_supplement": True, "added": 1}],
        }
    }
    compact = service._competitor_analysis_input(data)
    assert len(compact["items"]) <= 45
    assert {i["platform"] for i in compact["items"]} == {
        "douyin",
        "xiaohongshu",
        "taobao",
        "jd",
    }
    result = {
        "gap_map": [{"scene": "场景", "evidence": "测试", "item_ids": ["d1"]}],
        "sample_assessment": {
            "sufficient": False,
            "suggested_platforms": ["ecommerce"],
        },
        "price_tiers": [{"price": "¥1000", "spec": "虚构规格", "item_ids": ["j"]}],
        "formula_templates": [
            {"platform": "jd", "opening": "商品", "item_ids": ["t", "j"]}
        ],
        "platform_strategy": [
            {"platform": "taobao", "strategy": "错误引用", "item_ids": ["d1"]}
        ],
    }
    report = service._validate_competitor_analysis(data, result)
    assert report["price_bands"]["count"] == 2 and report["price_bands"]["median"] == 30
    assert [i["price"] for i in report["price_tiers"]] == ["¥20.00", "¥40.00"]
    assert [i["spec"] for i in report["price_tiers"]] == ["20g", ""]
    assert report["sample_assessment"]["supplement_completed"]
    assert report["sample_assessment"]["suggested_platforms"] == ["taobao", "jd"]
    assert report["formula_templates"][0]["item_ids"] == ["j"]
    for key in ["formula_templates", "platform_strategy"]:
        assert {row["platform"] for row in report[key]} == {"taobao", "jd", "douyin"}
        assert all(row.get("strategy") != "错误引用" for row in report[key])
    data["competitor"]["scans"][-1]["added"] = 0
    data["product_type"] = "RX"
    report = service._validate_competitor_analysis(data, result)
    assert not report["sample_assessment"]["supplement_completed"]
    assert not report["platform_strategy"]


@pytest.mark.asyncio
async def test_jd_primary_review_is_not_confused_with_merchant_or_follow_up_replies():
    def respond(platform, action, params):
        if action == "search":
            return {
                "data": {
                    "products": [{"id": "222", "title": "测试产品", "price": "32.8"}]
                }
            }
        if action == "reviews":
            return {
                "data": {
                    "data": [
                        {
                            "commentId": "1",
                            "commentData": "买家说包装完整",
                            "praiseCnt": 26,
                            "replyList": [{"content": "商家回复"}],
                        },
                        {
                            "commentId": "2",
                            "commentData": "",
                            "replyList": [{"content": "仅有回复"}],
                        },
                    ]
                }
            }
        if action == "price":
            return {"data": {"data": [{"good_id": "999", "price": 9999}]}}
        return {"data": {}}

    items, warnings = await collect_justone(
        FakeJustOne(respond), ["jd"], ["测试"], ecommerce_count=1
    )
    assert not warnings
    assert [
        (row["text"], row["likes"]) for row in items if row["kind"] == "review"
    ] == [("买家说包装完整", 26)]
    assert next(row for row in items if row["kind"] == "product")["price"] == 32.8


@pytest.mark.asyncio
async def test_supplement_skips_existing_posts_when_counting_toward_target():
    def respond(platform, action, params):
        if action == "search":
            return {
                "data": {
                    "aweme_list": [
                        _post("old", "重复视频内容"),
                        _post("new", "新采视频内容"),
                    ],
                    "has_more": 0,
                }
            }
        return {"data": {}}

    items, warnings = await collect_justone(
        FakeJustOne(respond),
        ["douyin"],
        ["测试"],
        social_count=1,
        supplement=True,
        previous_posts={("douyin", "old")},
    )
    assert [item["ref_id"] for item in items] == ["new"]
    assert not warnings


def test_taobao_refresh_never_reuses_old_variant_for_unmatched_new_price():
    old = {
        "platform": "taobao",
        "kind": "product",
        "ref_id": "101",
        "item_id": "c003",
        "price": 29.9,
        "spec": "3盒",
        "title": "测试商品",
    }
    rows, added = merge_items([old], [{**old, "price": 59, "spec": ""}], mode="justone")
    assert not added and rows[0]["price"] == 59 and not rows[0]["spec"]
    assert old["spec"] == "3盒"
    assert (
        _price_from_payload({"data": {"data": [{"good_id": "123", "price": 5520}]}})
        == 55.2
    )


@pytest.mark.asyncio
async def test_scan_concurrency_limits_and_parent_links():
    active = Counter()
    peak = Counter()
    total = 0
    platform_count = 0

    async def query(platform, action, params):
        nonlocal total, platform_count
        active[platform] += 1
        peak[platform] = max(active[platform], peak[platform])
        total = max(total, sum(active.values()))
        platform_count = max(platform_count, sum(n > 0 for n in active.values()))
        try:
            await asyncio.sleep(0.005)
            if action == "search":
                if platform == "douyin":
                    rows = [_post(str(i), f"测试内容{i}") for i in range(1, 6)]
                elif platform == "xiaohongshu":
                    rows = [
                        dict(_note(str(i), f"笔记内容{i}"), xsec_token="demo")
                        for i in range(1, 6)
                    ]
                else:
                    rows = [
                        {"itemId": str(i), "title": f"竞品{i}"} for i in range(1, 6)
                    ]
                return {"data": {"items": rows, "has_more": False}}
            if action == "comments":
                return {
                    "data": {
                        "comments": [{"cid": "789", "text": "用户评论测试"}],
                        "has_more": False,
                    }
                }
            return {"data": {}}
        finally:
            active[platform] -= 1

    rows, warnings = await collect_justone(
        SimpleNamespace(query=query),
        ["douyin", "xiaohongshu", "jd", "taobao"],
        ["测试"],
        social_count=5,
        ecommerce_count=5,
    )
    assert not warnings
    assert platform_count == 4
    assert 4 < total <= pharma_competitor.JUSTONE_CONCURRENCY
    assert 1 < max(peak.values()) <= pharma_competitor.JUSTONE_PLATFORM_CONCURRENCY
    assert not any(active.values())
    parents = {(r["platform"], r["ref_id"]): r for r in rows if r["kind"] == "post"}
    comments = [r for r in rows if r["kind"] == "comment"]
    assert len(parents) == len(comments) == 10
    for row in comments:
        assert row["url"] == parents[row["platform"], row["parent_ref"]]["url"]
        assert row["url"] and "789" not in row["url"]


@pytest.mark.asyncio
async def test_jd_batch_price_matches_ids_preserves_unmatched_prices_and_stops_repeated_pages():
    def respond(platform, action, params):
        if action == "search":
            rows = [
                {"itemId": str(i), "title": f"商品{i}", "price": "35"}
                for i in range(1, 4)
            ]
            return {"data": {"items": rows, "has_more": True}}
        if action == "price":
            return {
                "data": {
                    "id": "3",
                    "data": [
                        {"good_id": "2", "price": 2100},
                        {"price": 1200},
                        {"good_id": "1", "price": 3300},
                        {"good_id": "999", "price": 1900},
                    ],
                }
            }
        if action == "detail":
            return {"data": {"num_iid": params["itemId"], "price": "25"}}
        return {"data": {}}

    api = FakeJustOne(respond)
    rows, warnings = await collect_justone(api, ["jd"], ["测试"])
    assert [params for _, action, params in api.calls if action == "price"] == [
        {"itemIds": "1,2,3"}
    ]
    assert [
        params["page"] for _, action, params in api.calls if action == "search"
    ] == [1, 2]
    assert [(r["ref_id"], r["price"]) for r in rows] == [
        ("1", 33),
        ("2", 21),
        ("3", 25),
    ]
    assert rows[2]["price_source"] == "商品详情"
    assert "price_data" not in rows[2]
    assert len(warnings) == 1


@pytest.mark.asyncio
async def test_comments_stop_on_repeated_cursor_and_page_limit():
    def respond(platform, action, params):
        if action == "search":
            row = (
                _post("12", "抖音热门内容")
                if platform == "douyin"
                else _note("13", "小红书热门笔记")
            )
            return {"data": {"items": [row], "has_more": False}}
        if action == "comments":
            page = params.get("page") or (2 if "lastCursor" in params else 1)
            return {
                "data": {
                    "comments": [{"cid": str(page), "text": f"评论内容{page}"}],
                    "has_more": True,
                    "cursor": "same",
                }
            }
        return {"data": {}}

    api = FakeJustOne(respond)
    rows, warnings = await collect_justone(
        api, ["douyin", "xiaohongshu"], ["测试"], social_count=1
    )
    assert not warnings
    assert Counter(p for p, a, _ in api.calls if a == "comments") == {
        "douyin": 5,
        "xiaohongshu": 2,
    }
    assert len(rows) == 9


@pytest.mark.asyncio
async def test_scan_keeps_other_platform_when_rate_limited_and_stops_at_deadline(
    monkeypatch,
):
    monkeypatch.setattr(pharma_competitor, "JUSTONE_SCAN_SECONDS", 0.1)
    calls = []
    active = 0

    async def query(platform, action, params):
        nonlocal active
        calls.append((platform, action))
        if platform == "taobao":
            raise CommerceApiError("请求频率超限", 502, upstream_code=302)
        if action == "search":
            return {"data": {"items": [_post(str(i), f"新帖子{i}") for i in range(5)]}}
        active += 1
        try:
            await asyncio.sleep(5)
        finally:
            active -= 1

    rows, warnings = await collect_justone(
        SimpleNamespace(query=query),
        ["taobao", "douyin"],
        ["词一", "词二", "词三"],
        social_count=5,
    )
    assert len(rows) == 5 and all(row["platform"] == "douyin" for row in rows)
    assert [action for p, action in calls if p == "taobao"] == ["search"]
    assert len(calls) <= 2 + pharma_competitor.JUSTONE_PLATFORM_CONCURRENCY
    assert active == 0
    assert sum("已到采集时限" in w for w in warnings) == 1
    assert any("频率超限" in w for w in warnings)


@pytest.mark.asyncio
async def test_taobao_search_failures_do_not_consume_jd_detail_retry_budget(
    monkeypatch,
):
    monkeypatch.setattr(pharma_competitor, "JUSTONE_CONCURRENCY", 6)
    monkeypatch.setattr(pharma_competitor, "JUSTONE_PLATFORM_CONCURRENCY", 4)
    monkeypatch.setattr(pharma_competitor, "JUSTONE_RETRY_DELAY", 0)
    taobao_calls = Counter()
    jd_detail_calls = 0
    taobao_finished = asyncio.Event()

    async def query(platform, action, params):
        nonlocal jd_detail_calls
        if platform == "taobao" and action == "search":
            taobao_calls[action] += 1
            if taobao_calls[action] == 1:
                return {
                    "data": {
                        "items": [
                            {"itemId": "201", "title": "淘宝竞品一"},
                            {"itemId": "202", "title": "淘宝竞品二"},
                        ],
                        "has_more": False,
                    }
                }
            if sum(taobao_calls.values()) >= 17:
                taobao_finished.set()
            raise CommerceApiError("平台暂未返回数据", 502, retryable=True)
        if platform == "taobao" and action in {"detail", "reviews", "sales"}:
            taobao_calls[action] += 1
            if sum(taobao_calls.values()) >= 17:
                taobao_finished.set()
            raise CommerceApiError("采集服务连接中断", 502, retryable=True)
        if platform == "jd" and action == "search":
            await asyncio.wait_for(taobao_finished.wait(), timeout=2)
            return {
                "data": {
                    "items": [{"itemId": "101", "title": "京东竞品"}],
                    "has_more": False,
                }
            }
        if platform == "jd" and action == "detail":
            jd_detail_calls += 1
            if jd_detail_calls == 1:
                raise CommerceApiError("采集服务连接中断", 502, retryable=True)
            return {"data": {"num_iid": "101", "title": "京东竞品"}}
        if platform == "jd" and action == "reviews":
            return {"data": {"data": []}}
        if platform == "jd" and action == "price":
            return {"data": {}}
        raise AssertionError((platform, action, params))

    rows, warnings = await collect_justone(
        SimpleNamespace(query=query),
        ["taobao", "jd"],
        [f"关键词{i}" for i in range(8)],
        ecommerce_count=3,
    )

    assert taobao_calls == Counter({"search": 5, "detail": 4, "reviews": 4, "sales": 4})
    assert jd_detail_calls == 2
    assert any(row["platform"] == "jd" and row["kind"] == "product" for row in rows)
    assert any("淘宝/天猫搜索" in warning for warning in warnings)
