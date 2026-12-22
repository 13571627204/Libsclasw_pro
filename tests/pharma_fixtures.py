"""Static product and competitor records shared by regression tests."""


def _claim(no, kind, text):
    return {
        "claim_id": no,
        "claim_no": no,
        "claim_type": kind,
        "text": text,
        "source_text": text,
        "evidence_level": "weak",
        "citations": [
            {"source_channel": "uploaded", "excerpt": text, "source_label": "研究文献"}
        ],
    }


def _feedback_project():
    claims = [
        _claim("E", "efficacy", "皮炎，湿疹"),
        _claim("A", "audience", "成人"),
        _claim("C", "audience", "儿童"),
    ]
    for claim in claims:
        claim["medical_confirmed"] = True
    return {
        "product_type": "OTC",
        "profile_analysis": {
            "status": "completed",
            "analyzed_at": "2026-12-22T00:00:00Z",
            "source": "product_name_and_leaflet",
        },
        "pages": [{"page_no": 1, "text": "示例软膏。用于皮炎，湿疹。本品在药店有售。"}],
        "fields": [
            {"field_code": "drug_name", "value": "示例软膏"},
            {"field_code": "indications", "value": "用于皮炎，湿疹"},
        ],
        "dimensions": [
            {
                "dimension_id": "channels",
                "items": [
                    {"text": "药店", "confirmed": True},
                    {"text": "医院", "confirmed": False},
                ],
            },
        ],
        "claims": claims,
        "competitor": {
            "items": [
                {
                    "kind": "product",
                    "platform": "jd",
                    "item_id": "p",
                    "ref_id": "11",
                    "title": "竞品甲",
                },
                {
                    "kind": "post",
                    "platform": "douyin",
                    "item_id": "d",
                    "ref_id": "11",
                    "title": "竞品乙",
                },
                {
                    "kind": "review",
                    "platform": "jd",
                    "item_id": "w",
                    "parent_ref": "11",
                    "text": "在办公室皮炎发痒，工作无法专注",
                    "likes": 210,
                },
                {
                    "kind": "comment",
                    "platform": "douyin",
                    "item_id": "n",
                    "parent_ref": "11",
                    "text": "孩子湿疹夜里睡不着，做父母的真焦虑",
                    "likes": 1600,
                },
                {
                    "kind": "review",
                    "platform": "taobao",
                    "item_id": "r",
                    "text": "有湿疹，商品页没写副作用，会不会有刺激性？",
                    "likes": 7,
                },
                *[
                    {
                        "kind": "review",
                        "platform": ["jd", "taobao", "tmall"][index % 3],
                        "item_id": f"skin-{index}",
                        "text": text,
                        "likes": 100 - index,
                        "url": f"https://example.org/reviews/skin-{index}",
                    }
                    for index, text in enumerate(
                        [
                            "做家务洗碗后湿疹又痒，不知道怎么安排",
                            "换季时皮炎反复，出门总惦记着",
                            "出差在酒店湿疹发痒，影响休息和行程",
                            "备考学习时皮炎总痒，复习计划被打乱",
                            "聚会前湿疹又犯了，不想见人",
                            "跑步出汗后湿疹不舒服，运动怎么安排",
                            "早上起床皮炎还在痒，一天安排都担心",
                            "午休时湿疹发痒，总想挠",
                            "皮炎软膏拿到手怎么涂，用量没看懂",
                            "湿疹买药前想核对规格和价格",
                        ]
                    )
                ],
            ],
            "analysis": {
                "gap_map": [
                    {
                        "gap_id": "G1",
                        "scene": "生活影响",
                        "priority": "P0",
                        "selected": True,
                        "item_ids": ["w", "n", "p", "d"],
                        "opportunity": "工作与夜间照护怎么安排",
                    },
                    {
                        "gap_id": "G2",
                        "scene": "未提及副作用",
                        "selected": True,
                        "priority": "P1",
                        "item_ids": ["r"],
                    },
                ],
                "content_heatmap": [
                    {"theme": "办公室困扰", "item_ids": ["p", "w"], "signal": "new"},
                    {"theme": "睡眠问题", "item_ids": ["d", "n"], "signal": "hot"},
                ],
                "trust_anchors": [
                    {
                        "type": "ingredient",
                        "label": "配方公开",
                        "item_ids": ["p"],
                        "stance": "lead",
                    },
                    {"type": "expert", "label": "无关来源", "item_ids": ["x"]},
                ],
                "platform_strategy": [
                    {
                        "platform": "jd",
                        "strategy": "回应选购时的顾虑",
                        "item_ids": ["p"],
                    },
                ],
                "competitor_signals": [
                    {"signal_id": "W1", "signal": "竞品增加投放", "item_ids": ["p"]},
                ],
            },
            "signal_responses": [{"signal_id": "W1", "response": "避免同质化话术"}],
        },
    }
