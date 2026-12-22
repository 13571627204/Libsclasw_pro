"""竞品扫描的样本统计与保守缺口建议。"""

from __future__ import annotations

import re
from typing import Any

from . import pharma_content_support

Row = dict[str, Any]
CONTENT_KINDS = {"post", "product", "page"}
TOPICS = (
    ("工作专注度", r"工位|开会|会议|办公室|分心|走神|无法专注|影响工作|上班|加班"),
    ("夜间休息", r"睡不着|睡不好|夜醒|痒醒|睡眠|入睡|半夜|夜里|睡前|凌晨"),
    ("接触清洁用品", r"洗洁精|洗衣液|洗碗|做家务|洗衣服"),
    ("特殊人群的使用疑问", r"婴幼儿|宝宝|儿童|孩子|小朋友|怀孕|孕妇|哺乳|老人"),
    ("不良反应信息", r"副作用|不良反应|灼热|刺痛|刺激性"),
    ("反复与复发", r"复发|反复|每年|再次发作|又犯了"),
    ("使用疑问", r"怎么用|能用|可不可以|能不能|用多久|怎么办|怎么吃|怎么涂|[？?]"),
    ("使用感受", r"刺激|干燥|油腻|过敏|不舒服|瘙痒|难受|干裂|不管用"),
    ("规格与价格", r"规格|太贵|便宜|多少钱|价格|一支"),
)
ANCHORS = (
    ("certificate", "证件信息", r"国药准字|批准文号|注册证|备案号|生产许可证|批号"),
    ("ingredient", "成分信息", r"成[分份]|配方|配料表|含量"),
    ("user", "用户体验", r"买家秀|用户反馈|真实评价|使用体验|亲测|回购|实测"),
    ("expert", "专业信息", r"药师|医师|医生|指南|专家"),
)


def _content(item: Row) -> str:
    return f"{item.get('title') or ''} {item.get('text') or ''}".strip()


def scene_map(items: list[Row], indications: tuple[str, ...] = ()) -> list[Row]:
    """统计内容样本中的场景提及率，明确分母并避免把样本外推成市场结论。"""
    posts = [
        item for item in items if item.get("kind") in CONTENT_KINDS and _content(item)
    ]
    feedback = pharma_content_support.ranked_feedback(items)
    rules = list(TOPICS)
    rules.extend(
        (term, re.escape(term))
        for term in indications
        if term and term not in {name for name, _ in TOPICS}
    )
    result = []
    for scene, pattern in rules:
        covered = [item for item in posts if re.search(pattern, _content(item), re.I)]
        voices = [item for item in feedback if re.search(pattern, item["text"], re.I)]
        if not covered and not voices:
            continue
        count, total = len(covered), len(posts)
        rate = round(count * 100 / total, 1) if total else None
        saturation = (
            "未检出"
            if count == 0
            else "低"
            if rate is not None and rate < 10
            else "中"
            if rate is not None and rate < 50
            else "高"
        )
        result.append(
            {
                "scene": scene,
                "coverage": count,
                "total": total,
                "share": rate,
                "saturation": saturation,
                "feedback_count": len(voices),
                "item_ids": [item["item_id"] for item in covered],
                "feedback_ids": [item["item_id"] for item in voices],
            }
        )
    return sorted(
        result, key=lambda row: (-row["coverage"], -row["feedback_count"], row["scene"])
    )


def sample_gaps(
    items: list[Row], distribution: list[Row], *, conservative: bool = False
) -> list[Row]:
    """根据评论和可对照内容生成待复核切口，绝不宣称全市场空白。"""
    by_id = {item["item_id"]: item for item in items}
    posts = [
        item for item in items if item.get("kind") in CONTENT_KINDS and _content(item)
    ]
    by_scene = {row["scene"]: row for row in distribution}
    parents = {
        (item.get("platform"), item.get("ref_id")): item
        for item in posts
        if item.get("ref_id")
    }
    used_feedback: set[str] = set()
    gaps = []
    for topic, _ in TOPICS:
        row = by_scene.get(topic)
        if not row or row["saturation"] == "高":
            continue
        voices = [ref for ref in row["feedback_ids"] if ref not in used_feedback]
        if not voices:
            continue
        used_feedback.update(voices)
        lead = by_id[voices[0]]
        compare_ids = []
        linked_voices = []
        for ref in voices:
            review = by_id[ref]
            parent = parents.get((review.get("platform"), review.get("parent_ref")))
            if parent:
                compare_ids.append(parent["item_id"])
                linked_voices.append(ref)
        # 在 20 个引用的上限内为对照商品或帖子保留位置。
        comparison = list(dict.fromkeys(compare_ids))[:5]
        refs = [*voices[: 20 - len(comparison)], *comparison]
        coverage = row["coverage"]
        denominator = row["total"]
        rate = row["share"]
        # 仅在非保守分析且样本量、评论量均满足门槛时建议 P0。
        priority = (
            "P0"
            if not conservative
            and denominator >= 20
            and len(linked_voices) >= 2
            and (coverage == 0 or (rate is not None and rate < 10))
            else "P1"
        )
        note = (
            f"本批 {denominator} 条帖子或商品中 {coverage} 条检出相关提及"
            if coverage
            else f"本批 {denominator} 条帖子或商品中未检出相关提及"
        )
        if len(linked_voices) < len(voices):
            note += (
                f"。其中 {len(voices) - len(linked_voices)} 条评论缺少对应原帖或商品，"
                "其竞品说明尚待核实"
            )
        gaps.append(
            {
                "scene": topic + "（待复核）",
                "evidence": f"{len(voices)} 条不同评论提及。{note}。用户原话「{lead['text'][:70]}」",
                "opportunity": f"{note}。需核实这些内容是否解答了「{topic}」相关的疑问。",
                "action": "对照评论、竞品原文和说明书，由市场部与运营复核后决定是否进入场景。",
                "suggested_priority": priority,
                "item_ids": refs,
            }
        )
    return gaps


def sample_trust_anchors(items: list[Row], existing: list[Row]) -> list[Row]:
    posts = [item for item in items if item.get("kind") in CONTENT_KINDS]
    result = list(existing)
    used = {row.get("type") for row in result}
    for kind, label, pattern in ANCHORS:
        if kind in used:
            continue
        refs = [item["item_id"] for item in posts if re.search(pattern, _content(item))]
        if refs:
            result.append(
                {
                    "type": kind,
                    "label": label,
                    "usage_count": len(refs),
                    "usage_status": f"本批 {len(refs)} 条内容提及，仅供样本复核",
                    "stance": "",
                    "item_ids": refs[:20],
                    "suggestion": "先核对本品可公开展示的真实资料和审批边界。",
                    "reference_only": True,
                }
            )
    return result[:6]


def sample_heatmap(distribution: list[Row], items: dict[str, Row]) -> list[Row]:
    result = []
    for row in distribution:
        refs = row["item_ids"]
        if not refs:
            continue
        ordered = sorted(
            refs,
            key=lambda ref: sum(
                int(items[ref].get(key) or 0)
                for key in ("likes", "comments", "collects")
            ),
            reverse=True,
        )
        result.append(
            {
                "theme": row["scene"],
                "signal": "stable",
                "engagement": sum(
                    sum(
                        int(items[ref].get(key) or 0)
                        for key in ("likes", "comments", "collects")
                    )
                    for ref in refs
                ),
                "item_ids": ordered[:5],
                "commercial_item_ids": [],
                "note": f"本批 {row['total']} 条内容中 {row['coverage']} 条提及该主题",
                "reference_only": True,
            }
        )
    return sorted(result, key=lambda row: -row["engagement"])[:5]


def pricing_advice(bands: Row) -> str:
    if not bands.get("count"):
        return "暂无可核实的 SKU 报价，补采商品价格和规格后再比较。"
    if bands["count"] == 1:
        return f"仅有 1 件商品报价 ¥{bands['median']:.2f}，不足以判断价格带。"
    return (
        f"{bands['count']} 件商品报价 ¥{bands['min']:.2f}–¥{bands['max']:.2f}，"
        f"中位价 ¥{bands['median']:.2f}。定价前请按同平台、同规格核对，避免把包装差异当作溢价。"
    )
