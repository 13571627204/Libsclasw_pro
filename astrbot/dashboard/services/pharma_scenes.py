"""Evidence-bound scenes derived from observed feedback and competitor analysis."""

from __future__ import annotations

import copy
import hashlib
import re
from collections.abc import Callable
from typing import Any

from . import pharma_content_support as support

VOICE_TARGET = 6

# Each expression describes an observed situation. A rule cannot create a scene
# unless a real comment contains it and an approved efficacy claim supports it.
SITUATIONS = (
    (
        "office",
        r"办公室|工位|开会|上班|工作|专注|分心|加班",
        "工作被不适打断",
        "事情还没做完，注意力却一直被不适拉走",
        "工作与专注",
    ),
    (
        "night",
        r"痒醒|夜醒|半夜|夜间|夜里|凌晨|入睡|睡前|床上",
        "夜间休息被打断",
        "想好好休息，却被不适打断，担心明天的安排",
        "夜间休息",
    ),
    (
        "care",
        r"孩子|儿童|宝宝|婴儿|父母|家长|带娃",
        "照护孩子时拿不准怎么办",
        "看到孩子难受，心疼又担心适用信息没有核对清楚",
        "儿童照护",
    ),
    (
        "cleaning",
        r"洗碗|洗衣|清洁用品|洗洁精|洗衣液|做家务",
        "家务做到一半又不舒服",
        "家务还得做，又怕接触后不适反复，生活安排被打乱",
        "家务接触",
    ),
    (
        "season",
        r"换季|夏天|冬天|秋天|春天|晒后|日晒|天热|天气",
        "天气变化时又开始担心",
        "天气一变就惦记会不会再不舒服，出门安排也变得犹豫",
        "天气变化",
    ),
    (
        "travel",
        r"出差|酒店|旅馆|火车|飞机|旅行|旅途",
        "出门在外遇到不适",
        "人在外面还要赶行程，不适出现时担心手边的信息不够清楚",
        "出行安排",
    ),
    (
        "study",
        r"上课|考试|考研|备考|学习|教室|复习",
        "学习计划被不适打乱",
        "眼前的任务堆着，不舒服又让人难以把注意力放回去",
        "学习安排",
    ),
    (
        "social",
        r"见人|社交|约会|聚会|见客户|穿衣",
        "见人前为不适犯愁",
        "本来约好了见面，却因为不适犹豫要不要出门",
        "社交出门",
    ),
    (
        "exercise",
        r"运动|跑步|健身|出汗|锻炼",
        "运动途中被不适牵制",
        "原本想坚持运动，身体的不适让人担心要怎么调整安排",
        "运动安排",
    ),
    (
        "morning",
        r"早上|清晨|起床|早晨",
        "早晨起来仍被不适困扰",
        "一天刚开始就不舒服，担心接下来的事情都受影响",
        "晨间安排",
    ),
    (
        "noon",
        r"中午|午休|午睡|午间",
        "午间想缓一缓却不舒服",
        "好不容易有空休息一下，却一直惦记眼前的不适",
        "午间休息",
    ),
    (
        "risk",
        r"副作用|不良反应|刺激|刺痛|灼热|安全",
        "使用前想先弄清风险",
        "准备使用时看到不同说法，担心风险信息没有讲清楚",
        "风险核对",
    ),
    (
        "usage",
        r"怎么用|怎么涂|用多久|用量|频次|涂多少",
        "拿到产品仍拿不准怎么用",
        "东西拿在手里，具体怎么用仍没底，怕自己理解错",
        "用法核对",
    ),
    (
        "choice",
        r"买药|选药|下单|价格|贵|便宜|规格|商品页|详情页|真假",
        "下单前反复核对信息",
        "几个页面来回看，仍担心买到的规格和自己需要的不一致",
        "选购核对",
    ),
    (
        "recurrence",
        r"复发|反复|又犯|每年|经常",
        "症状反复时又开始发愁",
        "好不容易安排好的日常又被打断，不知道这次该核对什么",
        "反复困扰",
    ),
)

# The translation vocabulary is deliberately conservative. Extra symptoms in a
# comment never become an approved product efficacy.
TOPICS = (
    (
        r"不眠|失眠|睡眠|虚烦",
        r"睡不着|失眠|不眠|睡不好|夜醒|半夜醒|入睡|浅睡|易醒",
        ["睡不着"],
        "睡眠困扰",
    ),
    (r"惊悸|心悸|心慌", r"心悸|心慌|惊醒|惊悸", ["心里发慌"], "心慌"),
    (r"多梦|梦多", r"多梦|梦多|做梦", ["多梦"], "多梦"),
    (
        r"皮炎|湿疹|皮疹|瘙痒|止痒",
        r"皮炎|湿疹|皮疹|瘙痒|发痒|痒|红疹",
        ["皮肤发痒"],
        "皮肤不适",
    ),
    (r"疼痛|止痛|关节痛|头痛", r"疼|痛", ["疼得难受"], "疼痛"),
    (r"乏力|疲倦|疲劳", r"乏力|疲倦|疲劳|没精神|容易累", ["容易累"], "疲惫"),
    (r"眩晕|头晕", r"头晕|眩晕|发晕", ["头晕"], "头晕"),
    (r"咳嗽|止咳", r"咳嗽|咳", ["总想咳嗽"], "咳嗽"),
    (r"鼻炎|鼻塞", r"鼻炎|鼻塞|鼻子不通", ["鼻子不通气"], "鼻部不适"),
)
CHILD = re.compile(r"孩子|儿童|宝宝|婴儿|幼儿|带娃")


def feedback_rows(
    data: dict[str, Any], items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Only original collected records and explicit manual imports are anchors."""
    rows = [dict(row, source_verified=True) for row in support.ranked_feedback(items)]
    known = {support.key(str(row.get("text") or "")) for row in rows}
    for voice in data.get("user_voices_pool") or []:
        text = str(voice.get("text") or "").strip()
        ref = str(voice.get("voice_id") or "").strip()
        if not ref or len(support.key(text)) < 4 or support.key(text) in known:
            continue
        rows.append(
            {
                "item_id": ref,
                "text": text,
                "platform": voice.get("platform") or "user_import",
                "source": voice.get("source") or "人工导入",
                "url": voice.get("url") or "",
                "likes": None,
                "kind": "comment",
                "source_verified": True,
            }
        )
        known.add(support.key(text))
    return rows


def _ids(row: dict[str, Any]) -> set[str]:
    return {str(value) for value in row.get("item_ids") or []}


def _related(
    rows: list[dict[str, Any]], source_ids: set[str], text: str
) -> list[dict[str, Any]]:
    tokens = {text[i : i + 2] for i in range(len(text) - 1)}
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        label = str(row.get("scene") or row.get("theme") or "")
        if _ids(row) & source_ids or (
            label
            and len(tokens & {label[i : i + 2] for i in range(len(label) - 1)}) >= 2
        ):
            result.append(row)
    return result


def _claim_topics(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    topics = []
    for claim in claims:
        expression = str(claim.get("allowed_expression") or claim.get("text") or "")
        for source, match, terms, label in TOPICS:
            if re.search(source, expression):
                if label == "皮肤不适" and not re.search(r"瘙痒|止痒", expression):
                    terms = [
                        "皮炎困扰"
                        if "皮炎" in expression
                        else "湿疹困扰"
                        if "湿疹" in expression
                        else "皮疹困扰"
                    ]
                topics.append(
                    {"claim": claim, "pattern": match, "terms": terms, "label": label}
                )
        if not any(topic["claim"] is claim for topic in topics):
            terms = [
                part.strip()
                for part in re.split(r"[，,、。；;]", expression)
                if len(part.strip()) >= 2
            ]
            if terms:
                topics.append(
                    {
                        "claim": claim,
                        "pattern": "|".join(re.escape(term) for term in terms),
                        "terms": terms[:2],
                        "label": terms[0],
                    }
                )
    return topics


def _observed_copy(
    quote: str, situation_pattern: str, fallback_pain: str
) -> tuple[str, str, str]:
    """Keep the observed event and its consequence in the planning language."""
    clauses = [
        part.strip() for part in re.split(r"[，,。！？!?；;\n]", quote) if part.strip()
    ]
    if not clauses:
        return quote, fallback_pain, quote
    event = next(
        (part for part in clauses if re.search(situation_pattern, part)), clauses[0]
    )
    consequence = next(
        (
            part
            for part in clauses
            if part != event
            and re.search(
                r"无法|不能|影响|打断|打乱|焦虑|担心|心疼|不想|怕|没看懂|不知道|拿不准|总想|没精神|会不会",
                part,
            )
        ),
        "",
    )
    title = f"{event}，{consequence}" if consequence else event
    if len(title) > 42:
        title = event[:38] + "…"
    pain = f"{event} → {consequence or fallback_pain}"
    monologue = quote.rstrip("。！？!?") + (
        "？" if quote.endswith(("？", "?")) else "。"
    )
    return title, pain, monologue


def generate(
    data: dict[str, Any],
    feedback: list[dict[str, Any]],
    context_for: Callable[[str], dict[str, str]],
    product: dict[str, list[str]],
) -> list[dict[str, Any]]:
    approved = [
        claim
        for claim in data.get("claims") or []
        if isinstance(claim, dict)
        and claim.get("claim_id")
        and claim.get("evidence_level") in {"strong", "weak"}
        and any(
            claim.get(key) is True
            for key in ("accepted", "literature_confirmed", "medical_confirmed")
        )
        and claim.get("status") not in {"rejected", "blocked"}
        and not support.restrictive_audience(claim)
    ]
    efficacy = [claim for claim in approved if claim.get("claim_type") == "efficacy"]
    audiences = [claim for claim in approved if claim.get("claim_type") == "audience"]
    topics = _claim_topics(efficacy)
    analysis = (data.get("competitor") or {}).get("analysis") or {}
    gaps = [row for row in analysis.get("gap_map") or [] if isinstance(row, dict)]
    heats = [
        row for row in analysis.get("content_heatmap") or [] if isinstance(row, dict)
    ]
    audience_text = "、".join(str(claim.get("text") or "") for claim in audiences)
    child_allowed = bool(re.search(r"儿童|婴儿|幼儿|小儿|宝宝", audience_text))
    # A skin complaint affecting sleep must never become evidence for a sleep
    # product. The complaint itself must fall within an approved indication.
    approved_patterns = [topic["pattern"] for topic in topics]
    valid_feedback = []
    for row in feedback:
        text = str(row.get("text") or "")
        if CHILD.search(text) and not child_allowed:
            continue
        incompatible = any(
            re.search(explicit, text) and pattern not in approved_patterns
            for explicit, pattern in (
                (r"皮炎|湿疹|皮疹", TOPICS[3][1]),
                (r"鼻炎", TOPICS[8][1]),
                (r"咳嗽", TOPICS[7][1]),
                (r"关节痛|头痛", TOPICS[4][1]),
            )
        )
        if incompatible:
            continue
        valid_feedback.append(row)
    candidates = []
    semantic_keys: set[str] = set()
    observed_sets: set[frozenset[str]] = set()
    specifications = list(SITUATIONS)
    # Unrecognized situations can still enter through explicit context in the
    # scan. Use exact observed time/location rather than inventing a category.
    recognized = "|".join(row[1] for row in SITUATIONS)
    for row in valid_feedback:
        quote = str(row.get("text") or "")
        if re.search(recognized, quote):
            continue
        context = context_for(quote)
        if "评论未说明" in context["time"] and "评论未说明" in context["location"]:
            continue
        focus = (
            context["location"]
            if "评论未说明" not in context["location"]
            else context["time"]
        )
        specifications.append(
            (
                f"observed-{support.key(focus)}",
                re.escape(quote),
                f"{focus}里遇到不适",
                quote,
                focus,
            )
        )
    for code, situation_pattern, label, pain, focus in specifications:
        direct = [
            row
            for row in valid_feedback
            if re.search(situation_pattern, str(row.get("text") or ""))
        ]
        if not direct:
            continue
        observed_ids = frozenset(str(row.get("item_id") or "") for row in direct)
        if observed_ids in observed_sets:
            continue
        if code == "recurrence":
            # A broad recurrence label cannot repackage comments already
            # explained by a more specific observed situation.
            direct = [
                row
                for row in direct
                if not any(
                    str(row.get("item_id") or "") in ids for ids in observed_sets
                )
            ]
            if not direct:
                continue
            observed_ids = frozenset(str(row.get("item_id") or "") for row in direct)
        # A topic must be observed in this situation, or the source must be a
        # specific product-use question already scoped by the competitor scan.
        source_text = " ".join(str(row.get("text") or "") for row in direct)
        topic_rows = [
            topic for topic in topics if re.search(topic["pattern"], source_text)
        ]
        if not topic_rows and code in {"risk", "usage", "choice"}:
            topic_rows = topics
        if not topic_rows:
            continue
        claim_rows = list(
            {
                str(topic["claim"]["claim_id"]): topic["claim"] for topic in topic_rows
            }.values()
        )
        symptom_terms = list(
            dict.fromkeys(term for topic in topic_rows for term in topic["terms"])
        )
        source_ids = {str(row.get("item_id") or "") for row in direct}
        related_gaps = _related(gaps, source_ids, source_text)
        related_heats = _related(heats, source_ids, source_text)
        # Prefer a concrete location/time over a generic question when a single
        # quote is recognized by both. Information needs remain separate only
        # when the quote explicitly asks the corresponding question.
        context = context_for(str(direct[0].get("text") or ""))
        signature = support.key(
            f"{code}|{context['time']}|{context['location']}|{context['trigger']}|{'|'.join(sorted(str(c['claim_id']) for c in claim_rows))}"
        )
        if signature in semantic_keys:
            continue
        semantic_keys.add(signature)
        observed_sets.add(observed_ids)
        topic_label = topic_rows[0]["label"]
        question = str(direct[0].get("text") or "").strip()
        title, core_pain, monologue = _observed_copy(question, situation_pattern, pain)
        # Related condition comments are background anchors, never counted as
        # independent observations of the exact situation.
        related = [
            row
            for row in valid_feedback
            if row not in direct
            and any(
                re.search(topic["pattern"], str(row.get("text") or ""))
                for topic in topic_rows
            )
        ]
        ordered = direct + related
        voices = []
        seen_ids: set[str] = set()
        seen_texts: set[str] = set()
        for row in ordered:
            ref = str(row.get("item_id") or "").strip()
            quote = str(row.get("text") or "").strip()
            identity = support.key(quote)
            if not ref or ref in seen_ids or not identity or identity in seen_texts:
                continue
            seen_ids.add(ref)
            seen_texts.add(identity)
            voices.append(
                {
                    "item_id": ref,
                    "platform": row.get("platform") or "unknown",
                    "quote": quote,
                    "text": quote,
                    "likes": row.get("likes"),
                    "url": row.get("url") or "",
                    "source": row.get("source") or "竞品扫描原始评论",
                    "relation": "direct" if row in direct else "background",
                }
            )
            if len(voices) == VOICE_TARGET:
                break
        anchor_status = (
            "verified" if len(voices) >= VOICE_TARGET else "insufficient_sample"
        )
        is_child_scene = bool(CHILD.search(str(direct[0].get("text") or "")))
        audience_rows = [
            claim
            for claim in audiences
            if bool(
                re.search(r"儿童|婴儿|幼儿|小儿|宝宝", str(claim.get("text") or ""))
            )
            == is_child_scene
        ]
        audience = (
            "、".join(str(claim.get("text") or "") for claim in audience_rows)
            or "适用人群待核对，不推断年龄或职业"
        )
        gap = related_gaps[0] if related_gaps else {}
        hook = f"{title.rstrip('。！？!?')}，这份{focus}问题清单先收好"
        gap_name = str(gap.get("scene") or "").strip()
        gap_opportunity = str(gap.get("opportunity") or "").strip()
        gap_copy = (
            f"本轮竞品样本关联的信息缺口为「{gap_name}」。"
            + (
                f"本篇策划拟回应「{gap_opportunity}」，具体回答仍须核对本品资料。"
                if gap_opportunity
                else "可围绕这一疑问整理本品资料，缺失的信息保留待核对。"
            )
            if gap_name
            else f"本篇围绕{focus}的具体困扰整理信息，当前样本尚未形成可核实的竞品缺口。"
        )
        trust_rows = [
            row
            for row in analysis.get("trust_anchors") or []
            if isinstance(row, dict)
            and row.get("stance") != "avoid"
            and _ids(row) & source_ids
        ]
        trust = ["真实用户问题", "说明书原文"]
        if any(claim.get("claim_type") == "ingredients" for claim in approved):
            trust.append("已验证成分")
        if any(
            field.get("field_code") == "approval_number" and field.get("value")
            for field in data.get("fields") or []
        ):
            trust.append("批准文号")
        expression = "、".join(
            str(claim.get("allowed_expression") or claim.get("text") or "")
            for claim in claim_rows
        )
        brand = "、".join(product.get("brand_product") or []) or str(
            data.get("product_name") or "当前产品"
        )
        # This is clearly marked planning copy. It uses a third-person observed
        # need, so competitor comments cannot become product testimonials.
        body = f"{hook}\n评论里有人提到「{question}」。\n{core_pain}。{pain}。整理问题时，可以先记录{context['time']}、{context['location']}及{context['trigger']}。\n{gap_copy}\n核对{brand}时，已验证说明书表述为「{expression}」。先确认适用人群、用法与注意事项，再向医师或药师咨询与自己有关的问题。\n竞品评论仅用于识别需求，不代表本品使用效果。"
        scripts = [
            {"label": "开场共鸣", "text": hook},
            {
                "label": "问题承接",
                "text": f"你提到「{question}」，{focus}中最影响你的是什么？我们先把「{context['trigger']}」和困扰经过记清楚。",
            },
            {
                "label": "信息核对",
                "text": f"{gap_copy}针对{title}，已验证表述是「{expression}」。请结合说明书确认适用信息，具体情况咨询医师或药师。",
            },
        ]
        claimed = [
            {
                key: claim.get(key)
                for key in (
                    "claim_id",
                    "claim_no",
                    "text",
                    "claim_type",
                    "evidence_level",
                )
            }
            for claim in claim_rows
        ]
        strategies = [
            row
            for row in analysis.get("platform_strategy") or []
            if isinstance(row, dict)
            and (
                _ids(row) & source_ids
                or row.get("platform") in {voice["platform"] for voice in voices}
            )
        ]
        signals = [
            row
            for row in analysis.get("competitor_signals") or []
            if isinstance(row, dict) and _ids(row) & source_ids
        ]
        platforms = list(
            dict.fromkeys(
                str(row.get("platform")) for row in strategies if row.get("platform")
            )
        ) or list(
            dict.fromkeys(
                voice["platform"]
                for voice in voices
                if voice["platform"]
                in {"jd", "taobao", "tmall", "douyin", "xiaohongshu"}
            )
        )
        candidates.append(
            {
                "scene_id": "",
                "scene_no": "",
                "title": title,
                "name": title,
                "scene_name": title,
                "semantic_key": signature,
                "target_audience": audience,
                "audience_profile": audience,
                "life_context": f"{context['time']} · {context['location']} · {context['trigger']} · {focus}",
                "emotional_pain": pain,
                "core_pain": core_pain,
                "opportunity": str(
                    gap.get("opportunity") or f"从{focus}中的真实疑问反推需要补充的信息"
                ),
                "competitor_gap": str(
                    gap.get("scene") or "当前样本未形成可核实缺口，待人工复核"
                ),
                "gap_id": str(gap.get("gap_id") or ""),
                "competitor_gap_id": str(gap.get("gap_id") or ""),
                "source_gap_item_ids": list(gap.get("item_ids") or []),
                "heatmap_theme": "、".join(
                    str(row.get("theme") or "") for row in related_heats
                ),
                "content_hook": hook,
                "recommended_platforms": platforms,
                "evidence_coverage": round(
                    len(direct) / max(1, len(valid_feedback)), 3
                ),
                "evidence_gate": "strong"
                if any(claim.get("evidence_level") == "strong" for claim in claim_rows)
                else "weak",
                "confidence": round(
                    min(0.95, 0.4 + 0.05 * len(direct) + (0.15 if gap else 0)), 2
                ),
                "selected": False,
                "priority": "P2",
                "user_voices": voices,
                "platform_real_quotes": copy.deepcopy(voices),
                "voice_anchor_status": anchor_status,
                "voice_anchor_distinct_count": len(voices),
                "voice_anchor_required_count": VOICE_TARGET,
                "direct_voice_count": len(direct),
                "source_item_ids": [voice["item_id"] for voice in voices],
                "tags": [focus, topic_label],
                "scene_elements": context,
                "time_of_day": context["time"],
                "location": context["location"],
                "trigger_event": context["trigger"],
                "inner_monologue": monologue,
                "user_inner_monologue": monologue,
                "search_keywords": list(
                    dict.fromkeys(symptom_terms + [focus, context["trigger"]])
                ),
                "symptom_keywords": symptom_terms,
                "language_translation": f"{expression} → {' / '.join(symptom_terms)}",
                "translation_source": [claim["claim_id"] for claim in claim_rows],
                "translation_layers": {
                    "symptom_keywords": symptom_terms,
                    "audience_profile": audience,
                    "scene_elements": context,
                    "language_translation": monologue,
                    "source_claim_ids": [claim["claim_id"] for claim in claim_rows],
                    "audience_claim_ids": [
                        claim["claim_id"] for claim in audience_rows
                    ],
                    "evidence_guard": "仅使用🟢强证据/🟡弱证据卖点，无证据卖点已排除",
                },
                "trust_anchors": trust,
                "linked_claims": claimed,
                "associated_verified_claims": copy.deepcopy(claimed),
                "verified_claims": copy.deepcopy(claimed),
                "blocked_topics": [
                    "疗效承诺",
                    "超说明书适用范围",
                    "将竞品评论当作本品证言",
                ],
                "status": "pending_confirmation",
                "generation_mode": "competitor_feedback",
                "generation_version": 4,
                "brand_product": product.get("brand_product") or [],
                "existing_channels": product.get("channels") or [],
                "seeding_content": {
                    "title": hook,
                    "body": body,
                    "status": "draft",
                    "claim_ids": [claim["claim_id"] for claim in claim_rows],
                    "source_item_ids": [voice["item_id"] for voice in voices],
                },
                "talk_tracks": scripts,
                "priority_metrics": {
                    "basis": "仅按本轮评论样本估算，不代表市场规模",
                    "sample_count": len(direct),
                    "sample_share": round(len(direct) / max(1, len(valid_feedback)), 3),
                    "content_readiness": "high"
                    if anchor_status == "verified" and gap
                    else "medium"
                    if anchor_status == "verified"
                    else "low",
                },
                "competitor_analysis_context": {
                    "content_heatmap": copy.deepcopy(related_heats),
                    "gap_map": copy.deepcopy(related_gaps),
                    "trust_anchor_types": copy.deepcopy(trust_rows),
                    "content_strategy": copy.deepcopy(strategies),
                    "competitor_entry_signals": copy.deepcopy(signals),
                },
                "note": "来自竞品扫描原始评论，内心独白及内容为待审核策划表达。"
                + ("尚缺真实评论，请补充采集。" if anchor_status != "verified" else ""),
            }
        )
    # Ranking uses observed sample support and analysis linkage. It makes no
    # assertion about market size or verified sales channels.
    candidates.sort(
        key=lambda row: (
            row["voice_anchor_status"] == "verified",
            bool(row["gap_id"]),
            row["direct_voice_count"],
            row["confidence"],
        ),
        reverse=True,
    )
    unique = support.UniqueCopy()
    result = []
    for row in candidates:
        common = [str(claim.get("text") or "") for claim in row["linked_claims"]]
        if not unique.accept(
            row["title"], row["seeding_content"]["body"], common_passages=common
        ):
            continue
        index = len(result)
        row["scene_no"] = f"S{index + 1:02d}"
        row["scene_fingerprint"] = hashlib.sha1(
            row["semantic_key"].encode()
        ).hexdigest()[:16]
        row["scene_id"] = f"scene-{row['scene_fingerprint'][:10]}"
        row["dedupe_key"] = row["semantic_key"]
        row["priority"] = "P0" if index < 3 else "P1" if index < 7 else "P2"
        row["selected"] = index < 3 and row["voice_anchor_status"] == "verified"
        result.append(row)
        if len(result) == 12:
            break
    return result
