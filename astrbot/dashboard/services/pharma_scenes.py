"""Evidence-bound scenes derived from observed feedback and competitor analysis."""

from __future__ import annotations

import copy
import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import pharma_content_support as support

VOICE_TARGET = 6

GENERATION_VERSION = 6

# Only the matched review supplies the event, consequence and emotion. These
# prompts are editorial questions and actions, never attributed to a user.
SITUATIONS = (
    (
        "cleaning",
        r"洗碗|洗衣|清洁用品|洗洁精|洗衣液|做家务",
        "家务接触",
        "哪一步家务最容易被打断？",
        "把接触的物品、出现不适的时间和持续多久分开记录。",
    ),
    (
        "travel",
        r"出差|酒店|旅馆|火车|飞机|旅行|旅途",
        "出行安排",
        "在外遇到不适，怎么讲清行程受到的影响？",
        "按出发、途中和抵达整理经过，标出原计划需要调整的地方。",
    ),
    (
        "study",
        r"上课|考试|考研|备考|学习|教室|复习",
        "学习安排",
        "复习计划卡在哪一步？",
        "对照学习计划，记下哪一段被打断、当时有什么感觉。",
    ),
    (
        "social",
        r"见人|社交|约会|聚会|见客户|穿衣",
        "社交出门",
        "约好的见面，最让人犹豫的是什么？",
        "把见面前后的不适和对出门安排的顾虑分别写下来。",
    ),
    (
        "exercise",
        r"运动|跑步|健身|出汗|锻炼",
        "运动安排",
        "不舒服出现在运动中还是结束后？",
        "按运动前后列出不适的时间和变化，避免仅凭先后顺序判断病因。",
    ),
    (
        "season",
        r"换季|夏天|冬天|秋天|春天|晒后|日晒|天热|天气",
        "天气变化",
        "天气变化时，哪些困扰又出现了？",
        "在日历上圈出不适的日期，同时记录生活安排的变化。",
    ),
    (
        "morning",
        r"早上|清晨|起床|早晨",
        "晨间安排",
        "起床后，最先受影响的是哪件事？",
        "从醒来到出门按顺序记录，区分昨晚的情况和今天的感受。",
    ),
    (
        "noon",
        r"中午|午休|午睡|午间",
        "午间休息",
        "短短的午休，什么让人放松不下来？",
        "对照午休前后的状态，把困扰和下午要做的事写在一起。",
    ),
    (
        "night",
        r"痒醒|夜醒|半夜|夜间|夜里|夜晚|晚上|凌晨|入睡|睡前|床上",
        "夜间休息",
        "是入睡困难，还是睡着后又醒了？",
        "按睡前、夜里和次日分开记录，咨询时更容易说清休息受到的影响。",
    ),
    (
        "office",
        r"办公室|工位|开会|上班|工作|专注|分心|加班|夜班",
        "工作与专注",
        "手头的事做到哪一步，注意力被拉走了？",
        "记下当时在处理什么任务、不适持续多久，以及哪件事最难继续。",
    ),
    (
        "risk",
        r"副作用|不良反应|刺激|刺痛|灼热|安全|风险",
        "风险核对",
        "页面没讲清的风险，去哪里查？",
        "翻到说明书的不良反应、禁忌和注意事项，页面没有提到不代表风险不存在。",
    ),
    (
        "usage",
        r"怎么用|怎么涂|用多久|用量|频次|涂多少|怎么吃|怎么喝",
        "用法核对",
        "看过说明书，哪一步还拿不准？",
        "带上具体品名和规格，逐项向药师核对用法、用量与使用限制。",
    ),
    (
        "choice",
        r"买药|选药|下单|价格|贵|便宜|规格|商品页|详情页|真假",
        "选购核对",
        "下单前，两个页面写的是同一规格吗？",
        "先对照通用名、剂型和规格，再核实页面信息与手中说明书是否一致。",
    ),
    (
        "recurrence",
        r"复发|反复|又犯|每年|经常",
        "反复困扰",
        "这一次和上一次有什么不同？",
        "列出每次出现的时间、持续多久和受影响的日常活动，方便对照。",
    ),
    (
        "care",
        r"照护|照顾|带娃|哄睡|喂奶|能不能用|可以用吗|适不适合",
        "照护疑问",
        "照护时有哪些使用限制需要先核对？",
        "把年龄、具体困扰和说明书中的人群限制一并交给医师或药师核对。",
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
    (r"贫血|补血|养血", r"缺铁性贫血|贫血|补血|养血", ["补血"], "补血疑问"),
    (r"健脾|和胃", r"健脾|和胃", ["健脾和胃"], "脾胃调理"),
    (r"鼻炎|鼻塞", r"鼻炎|鼻塞|鼻子不通", ["鼻子不通气"], "鼻部不适"),
)
CHILD = re.compile(r"孩子|儿童|宝宝|婴儿|幼儿|带娃|小儿|小孩")
MATERNAL = re.compile(r"孕妇|孕期|怀孕|哺乳|母乳|喂奶|母婴")
NOISE = re.compile(
    r"[|｜]|【?(?:研究方法|方法[】 ]|选取.{0,15}医院|临床研究|参考文献)|\b(?:nan|null|undefined)\b",
    re.I,
)
EMOTION = re.compile(
    r"焦虑|着急|担心|无奈|害怕|怕|心疼|烦躁|烦恼|好烦|惦记|难过|尴尬|发愁|崩溃|紧张|不安|没底|纠结"
)
NEED = re.compile(
    r"无法|不能|影响|打断|打乱|不想|没看懂|不明白|不知道|拿不准|总想|没精神|会不会|没写|没提|没说|没讲|不清楚"
    r"|不适|不舒服|难受|困扰|不便|又犯|反复|复发|睡不着|睡不好|失眠|不眠|痒|疼|头晕|乏力|心慌|咳嗽|鼻塞|多梦"
    r"|怎么|如何|想核对|想确认|能否|能不能|可以.{0,5}吗|[？?]"
)
NO_PROBLEM = re.compile(
    r"(?:没(?:有)?|未见|无|并无|没有出现)(?:明显的?|任何|什么)?(?:副作用|不良反应|刺激|不适|影响)"
    r"|(?:不|没|再也不)(?:痒|疼|咳嗽|失眠)了?|已经好了|没有再复发"
)
MISSING = re.compile(
    r"没(?:有)?(?:写|提|说|讲|看到|标)|未(?:写|提|说明|标)|找不到|不清楚|没看懂"
)
QUESTION = re.compile(
    r"怎么|多久|多少|能否|会不会|能不能|想核对|想确认|担心|咨询|[？?]"
)


def feedback_rows(
    data: dict[str, Any], items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Only original collected records and explicit manual imports are anchors."""
    parents = support.parent_index(items)
    titles = {
        item["item_id"]: str(item.get("title") or "")
        for item in items
        if item.get("item_id")
    }
    rows = [
        dict(
            row,
            source_verified=True,
            parent_item_id=parents.get((row.get("platform"), row.get("parent_ref"))),
        )
        for row in support.ranked_feedback(
            [item for item in items if str(item.get("item_id") or "").strip()]
        )
    ]
    for row in rows:
        row["parent_title"] = titles.get(row["parent_item_id"], "")
    known = {support.key(str(row.get("text") or "")) for row in rows}
    for voice in data.get("user_voices_pool") or []:
        text = str(voice.get("text") or "").strip()
        ref = str(voice.get("voice_id") or "").strip()
        # Saved scan excerpts must not re-enter as new, independent imports,
        # including when an original was excluded after an earlier scan.
        source = str(voice.get("source") or "").strip()
        if (
            not ref
            or not source
            or source.startswith("竞品扫描·")
            or not support.is_feedback({"kind": "comment", "text": text})
            or support.key(text) in known
        ):
            continue
        rows.append(
            {
                "item_id": ref,
                "text": text,
                "platform": voice.get("platform") or "user_import",
                "source": source,
                "url": voice.get("url") or "",
                "likes": None,
                "kind": "comment",
                "source_verified": True,
            }
        )
        known.add(support.key(text))
    seen_ids = set()
    unique = []
    for row in rows:
        ref = str(row["item_id"]).strip()
        if ref not in seen_ids:
            seen_ids.add(ref)
            unique.append(row)
    return unique


def _ids(row: dict[str, Any]) -> set[str]:
    return {str(value) for value in row.get("item_ids") or []}


def indications(data: dict[str, Any]) -> str:
    value = next(
        (
            field.get("value")
            for field in data.get("fields") or []
            if isinstance(field, dict) and field.get("field_code") == "indications"
        ),
        "",
    )
    return NOISE.split(str(value or ""), maxsplit=1)[0].strip()


def approved_claims(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Literature can support an indication, but cannot add one to the leaflet."""
    leaflet = support.key(indications(data))
    approved = []
    for claim in data.get("claims") or []:
        if not isinstance(claim, dict) or not claim.get("claim_id"):
            continue
        if (
            claim.get("evidence_level") not in {"strong", "weak"}
            or claim.get("status") in {"rejected", "blocked"}
            or not any(
                claim.get(k) is True
                for k in ("accepted", "literature_confirmed", "medical_confirmed")
            )
            or support.restrictive_audience(claim)
        ):
            continue
        text = str(claim.get("text") or "").strip()
        expression = str(claim.get("allowed_expression") or text)
        if not text or NOISE.search(text) or NOISE.search(expression):
            continue
        if claim.get("claim_type") in {"efficacy", "audience"}:
            if claim.get("source_channel") not in (None, "", "leaflet"):
                continue
            if claim.get("source_field") in {
                "contraindications",
                "precautions",
                "adverse_reactions",
            }:
                continue
            if support.RESTRICTION.search(text) or support.RESTRICTION.search(
                expression
            ):
                continue
        if claim.get("claim_type") == "audience" and (
            re.search(r"收治|对照组|试验组|研究对象|纳入|患者共|\d+\s*例", text)
            or len(text) > 60
        ):
            continue
        if claim.get("claim_type") == "efficacy":
            fact = re.sub(
                r"^(?:说明书)?(?:功能主治|主治|用于|适用于)", "", support.key(text)
            )
            if len(fact) < 2 or fact not in leaflet or fact.endswith("辅助用"):
                continue
        approved.append(claim)
    return approved


def _claim_topics(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    topics = []
    for claim in claims:
        expression = str(claim.get("text") or "")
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


def _situation(text: str, context: dict[str, str]) -> tuple[str, ...] | None:
    if CHILD.search(text) and re.search(r"夜里|夜间|睡不着|半夜|痒醒|夜醒|哄睡", text):
        return (
            "night-care",
            r"夜里|夜间|睡不着|半夜|痒醒|夜醒|哄睡",
            "夜间照护",
            "孩子夜里难受，照护的人最担心什么？",
            "分开记下孩子入睡、醒来的情况和照护者的疑问，带上年龄信息向医师核对。",
        )
    for spec in SITUATIONS:
        code, pattern = spec[:2]
        if not re.search(pattern, text):
            continue
        if code in {"choice", "usage", "risk", "care"} and not (
            QUESTION.search(text)
            or MISSING.search(text)
            or re.search(r"刺痛|灼热|过敏|难受|照护|照顾", text)
        ):
            continue
        return spec
    for focus in (context["location"], context["time"]):
        if focus and "评论未说明" not in focus and focus in text:
            return (
                f"observed-{support.key(focus)}",
                re.escape(focus),
                focus,
                f"在{focus}遇到困扰时，哪件事受到了影响？",
                f"以{focus}为线索，写下不适出现的经过和需要核实的问题。",
            )
    return None


def _matches(
    text: str, topics: list[dict[str, Any]], audience: str, parent_title: str = ""
) -> list[dict[str, Any]]:
    if NOISE.search(text) or (CHILD.search(text) and not CHILD.search(audience)):
        return []
    if MATERNAL.search(text) and not MATERNAL.search(audience):
        return []
    observed = NO_PROBLEM.sub("", text)
    if not (
        NEED.search(observed) or EMOTION.search(observed) or MISSING.search(observed)
    ):
        return []
    if NO_PROBLEM.search(text) and not (
        QUESTION.search(observed)
        or MISSING.search(observed)
        or EMOTION.search(observed)
    ):
        return []
    matches = [topic for topic in topics if re.search(topic["pattern"], observed)]
    # A short question can omit the condition. Only a scoped parent with an
    # explicit, matching indication can supply it, never the search keyword.
    if (
        not matches
        and parent_title
        and (QUESTION.search(observed) or MISSING.search(observed))
    ):
        if re.search(
            r"副作用|不良反应|用量|用法|怎么涂|怎么用|刺激|适不适合|能不能用", observed
        ):
            matches = [
                topic
                for topic in topics
                if any(
                    len(match.group()) >= 2 and match.group() in topic["claim"]["text"]
                    for match in re.finditer(topic["pattern"], parent_title)
                )
            ]
    # An effect on sleep or concentration is not the condition being treated.
    conditions = re.findall(
        r"皮炎|湿疹|皮疹|鼻炎|关节痛|头痛|胃痛|咳嗽|缺铁性贫血|贫血|失眠", observed
    )
    specific = []
    for condition in conditions:
        scoped = [
            topic
            for topic in matches
            if (
                condition in topic["claim"]["text"]
                or (condition == "失眠" and topic["label"] == "睡眠困扰")
            )
            and re.search(topic["pattern"], condition)
        ]
        if not scoped:
            return []
        specific.extend(scoped)
    return specific or matches


def _observed_copy(quote: str, pattern: str) -> tuple[str, str, str]:
    clauses = [
        part.strip() for part in re.split(r"[，,。！？!?；;\n]", quote) if part.strip()
    ]
    event = next((part for part in clauses if re.search(pattern, part)), clauses[0])
    effect = next(
        (
            part
            for part in clauses
            if part != event and (NEED.search(part) or EMOTION.search(part))
        ),
        "",
    )
    emotion = next((part for part in clauses if EMOTION.search(part)), "")
    title = f"{event}，{effect}" if effect else event
    pain = f"{event} → {effect}" if effect else event
    if len(title) > 48:
        title = title[:47] + "…"
    return title, pain, emotion


def _feedback_gap(direct: list[dict[str, Any]]) -> dict[str, Any]:
    for row in direct:
        text = str(row["text"])
        if not (QUESTION.search(text) or MISSING.search(text)):
            continue
        for pattern, subject, action in (
            (
                r"副作用|不良反应|刺激|刺痛|灼热",
                "不良反应",
                "对照说明书核对风险与注意事项",
            ),
            (
                r"母婴|宝宝|孩子|儿童|哺乳|孕妇|婴儿",
                "特殊人群适用性",
                "向医师核对年龄和使用限制",
            ),
            (r"用法|用量|怎么用|怎么涂|频次", "用法用量", "按具体剂型核对使用说明"),
            (r"规格|价格", "规格与价格", "区分包装规格和实际标价"),
        ):
            if re.search(pattern, text):
                label = "反馈未找到" if MISSING.search(text) else "询问"
                return {
                    "scene": f"用户{label}{subject}信息（待核实）",
                    "item_ids": [row["item_id"]],
                    "opportunity": action,
                    "source": "comment",
                    "missing_info": bool(MISSING.search(text)),
                }
    return {}


@dataclass(frozen=True)
class _Angle:
    code: str
    pattern: str
    title: str
    time: str
    location: str
    trigger: str
    pain: str
    question: str
    action: str
    keyword: str


# An angle describes a possible decision, never an observed symptom or testimonial.
_ANGLES = (
    _Angle(
        "care",
        r"特殊人群|儿童|母婴|老人|孕妇|哺乳|家人|宝宝|小儿|人群限制",
        "替家人买药，担心忽略使用限制",
        "代购前",
        "家庭群聊",
        "收到家人转发的商品链接",
        "怕把别人的使用经验套在家人身上",
        "家人发来一张截图，先问清哪几件事？",
        "记下实际使用者的年龄、正在使用的药物和具体疑问，带着完整说明书向医师或药师核对禁忌与注意事项。",
        "使用限制",
    ),
    _Angle(
        "risk",
        r"副作用|不良反应|安全性|风险提示|禁忌",
        "第一次使用前，想查清不良反应",
        "首次使用前",
        "家中",
        "看完体验分享后拆开药盒",
        "担心只看到正面评价，漏看风险提示",
        "一条体验分享能回答你的安全疑问吗？",
        "找到随盒说明书中的不良反应、禁忌和注意事项。个人感受无法排除风险，读不懂的地方请向药师确认。",
        "不良反应",
    ),
    _Angle(
        "choice",
        r"规格|价格|报价|比价|多盒|单盒|包装差异",
        "下单比价，怕把不同包装当成同款",
        "结算前",
        "购物车",
        "在单盒和组合装之间切换",
        "标价差得多，拿不准两份报价能否直接比较",
        "同样写着一盒，里面装的一样多吗？",
        "把两页商品的通用名、剂型、每件规格和包装数量并排列出。信息一致后再核对实付价格。",
        "包装规格",
    ),
    _Angle(
        "office",
        r"办公室|工位|上班|工作专注|开会|同事",
        "上班时同事推荐，临时拿不准怎么判断",
        "工作间隙",
        "办公室",
        "同事提到一款相似产品",
        "赶着回去工作，又怕凭一句推荐弄错产品",
        "手头正忙，收到推荐先记下什么？",
        "留好包装上的完整品名和剂型，等有时间再逐项查阅功能主治，避免把同事的个人经验当作用药依据。",
        "产品名称核对",
    ),
    _Angle(
        "night",
        r"夜间|夜里|睡前|晚上|半夜",
        "睡前翻到用药笔记，纠结能否照着安排",
        "临睡前",
        "卧室",
        "刷到别人分享的使用时间",
        "怕照搬别人的时间表，也担心自己读漏要求",
        "别人睡前用，自己的说明书怎样写？",
        "查找用法用量中有关使用时间的原文。没有写明的时段先记下来问药师，别从发帖人的作息推算。",
        "使用时间",
    ),
    _Angle(
        "usage",
        r"使用疑问|用法|用量|怎么用|怎么喝|怎么涂|频次|剂量",
        "拿到产品后，看不懂每次用量和频次",
        "拆盒后",
        "家中",
        "在说明书和网上的用法之间来回对照",
        "担心把一次用量看成一天的量",
        "用量、频次和单位，最容易看混的是哪一项？",
        "对照实物规格，分别圈出每次用量、单位与使用频次。遇到不同说法时，把药盒和说明书一起带去咨询药师。",
        "用法用量",
    ),
    _Angle(
        "ingredient",
        r"成分|配方|辅料",
        "整理家庭药箱，担心不同产品成分重叠",
        "整理药箱时",
        "家中",
        "发现药盒上的成分名称相似",
        "几个名字看起来很像，担心漏掉重复成分",
        "药盒排在一起，成分表从哪一栏看起？",
        "把各自的完整品名、成分和辅料按包装分开记录，交给药师核对，勿自行判断能否合用。",
        "成分表",
    ),
    _Angle(
        "identity",
        r"批准文号|证件信息|资质|真假|正品|品牌混淆|同名",
        "快递到手，担心收到的和页面展示不一致",
        "签收时",
        "快递取件处",
        "对照商品图和实物包装",
        "包装看起来有差别，怕认错了产品",
        "只看包装颜色，能认出同一款产品吗？",
        "保留订单信息，逐项对照实物和页面中的通用名、生产企业及批准文号。有出入时向购入渠道核实。",
        "批准文号",
    ),
    _Angle(
        "scope",
        r"功能主治|适应症|适应证|功效|作用范围",
        "搜到多款相似产品，分不清各自主治",
        "选购时",
        "搜索结果页",
        "多个标题出现相似功效词",
        "担心把另一款产品的用途记到了本品名下",
        "搜索结果写法相似，说明书也一样吗？",
        "打开对应产品的完整说明书，把功能主治原文和商品标题分开看。其他产品写到的用途不能直接套用。",
        "功能主治",
    ),
)


def _analysis_scenes(
    data: dict[str, Any],
    items: list[dict[str, Any]],
    topics: list[dict[str, Any]],
    audience: str,
    occupied: set[str],
    context_for: Callable[[str], dict[str, str]],
) -> list[dict[str, Any]]:
    """Use only report rows traceable to in-scope scan items, never generated quotes."""
    competitor = data.get("competitor") or {}
    analysis = competitor.get("analysis") or {}
    originals = {
        str(row["item_id"]): row
        for row in items
        if row.get("item_id")
        and row.get("kind") in {"post", "product", "page", "review", "comment"}
    }
    product_name = str(
        data.get("product_name")
        or next(
            (
                f.get("value")
                for f in data.get("fields") or []
                if f.get("field_code") == "drug_name"
            ),
            "本品",
        )
    )
    groups: dict[str, dict[str, Any]] = {}
    used: set[str] = set()
    used_text: set[str] = set()
    for section, field in (
        ("gap_map", "scene"),
        ("content_heatmap", "theme"),
        ("scene_saturation", "scene"),
        ("trust_anchors", "label"),
        ("price_tiers", "tier_label"),
        ("competitor_signals", "signal"),
        ("platform_strategy", "strategy"),
    ):
        rows = [r for r in analysis.get(section) or [] if isinstance(r, dict)]
        if section == "gap_map":
            rows.sort(key=lambda r: (not r.get("selected"), r.get("priority") != "P0"))
        for row in rows:
            if (
                section == "gap_map"
                and competitor.get("confirmed_at")
                and not row.get("selected")
            ):
                continue
            label = (
                "规格与价格"
                if section == "price_tiers"
                else str(row.get(field) or "").strip()
            )
            if not label or NOISE.search(label) or row.get("stance") == "avoid":
                continue
            for ref in sorted((_ids(row) & originals.keys()) - used):
                item = originals[ref]
                raw = " ".join(
                    str(item.get(k) or "") for k in ("title", "text")
                ).strip()
                identity = support.key(raw)
                if not identity or identity in used_text or NOISE.search(raw):
                    continue
                # The analysis category alone cannot establish a match to this product.
                topic = next(
                    (
                        t
                        for t in topics
                        if any(
                            len(m.group()) >= 2
                            and (
                                m.group() in t["claim"]["text"]
                                or m.group() in product_name
                            )
                            for m in re.finditer(t["pattern"], raw)
                        )
                    ),
                    None,
                )
                if not topic:
                    continue
                angle = next((a for a in _ANGLES if re.search(a.pattern, label)), None)
                if not angle and section in {
                    "content_heatmap",
                    "scene_saturation",
                    "gap_map",
                }:
                    if re.search(topic["pattern"], label):
                        angle = _ANGLES[-1]
                if item.get("kind") in {"comment", "review"} and section != "gap_map":
                    continue
                # A post may describe an actual life constraint. Its author is
                # never counted as a buyer review or quoted as a patient.
                if (
                    item.get("kind") == "post"
                    and re.search(
                        r"无法专注|影响|打断|打乱|困扰|痒醒|反复|焦虑|分心", raw
                    )
                    and not re.search(
                        r"治愈|根治|无副作用|推荐|最好|良药|有效|神药|绝对|保证|广告|首选",
                        raw,
                    )
                    and re.search(
                        r"皮炎|湿疹|皮疹|鼻炎|关节痛|头痛|咳嗽|失眠|贫血", raw
                    )
                    and _matches(raw, [topic], audience)
                ):
                    spec = _situation(NO_PROBLEM.sub("", raw), context_for(raw))
                    if spec and spec[0] not in {"choice", "usage", "care", "risk"}:
                        code, pattern, focus, opening, action = spec
                        # Keep third-party brand names, efficacy anecdotes and hashtags
                        # out of the generated title and conversation prompts.
                        title = f"{focus}时遇到{topic['label']}，该怎么说清困扰？"
                        pain = f"担心{topic['label']}影响{focus}"
                        emotion = next(iter(EMOTION.findall(raw)), "")
                        ctx = context_for(raw)
                        angle = _Angle(
                            code,
                            pattern,
                            title,
                            ctx["time"],
                            ctx["location"],
                            focus,
                            f"{pain}，感到{emotion}" if emotion else pain,
                            opening,
                            action,
                            focus,
                        )
                if not angle or angle.code in occupied:
                    continue
                if (
                    angle.code in {"office", "night"} or section == "trust_anchors"
                ) and not re.search(angle.pattern, raw):
                    continue
                group = groups.setdefault(
                    angle.code,
                    {
                        "angle": angle,
                        "topic": topic,
                        "items": [],
                        "label": label,
                        "gap_id": row.get("gap_id") or ""
                        if section == "gap_map"
                        else "",
                        "section": section,
                    },
                )
                if (
                    group["topic"]["claim"]["claim_id"] != topic["claim"]["claim_id"]
                    or group["label"] != label
                ):
                    continue
                group["items"].append(item)
                used.add(ref)
                used_text.add(identity)

    scenes = []
    for group in groups.values():
        angle = group["angle"]
        topic = group["topic"]
        claim = topic["claim"]
        label = group["label"]
        sources = sorted(group["items"], key=support.like_count, reverse=True)
        refs = [item["item_id"] for item in sources]
        elements = {
            "time": angle.time,
            "location": angle.location,
            "trigger": angle.trigger,
        }
        share = round(len(sources) / len(originals), 3)
        basis = f"本轮扫描中有 {len(refs)} 条相关记录，分析主题为「{label}」"
        gap = f"待核对同类内容是否讲清{angle.keyword}"
        hook = angle.question
        brand = product_name
        scope = (
            "仅供患者服务或专业医学教育。" if data.get("product_type") == "RX" else ""
        )
        expression = claim.get("allowed_expression") or claim["text"]
        body = (
            f"{scope}{hook}\n{angle.action}\n"
            f"{brand}说明书已核实的功能主治为「{expression}」。"
        )
        scenes.append(
            {
                "generation_mode": "competitor_analysis",
                "semantic_key": f"analysis|{angle.code}|{claim['claim_id']}",
                "title": angle.title,
                "life_context": " · ".join(
                    dict.fromkeys(
                        value
                        for value in elements.values()
                        if value and "评论未说明" not in value
                    )
                ),
                "emotional_pain": angle.pain,
                "core_pain": angle.trigger,
                "opportunity": angle.action,
                "competitor_gap": gap,
                "gap_id": group["gap_id"],
                "competitor_gap_id": group["gap_id"],
                "source_gap_item_ids": refs if group["gap_id"] else [],
                "analysis_basis": basis,
                "analysis_theme": label,
                "analysis_section": group["section"],
                "analysis_sources": [
                    {k: item.get(k) for k in ("item_id", "platform", "kind", "url")}
                    for item in sources
                ],
                "content_hook": hook,
                "recommended_platforms": list(
                    dict.fromkeys(
                        item["platform"] for item in sources if item.get("platform")
                    )
                ),
                "evidence_coverage": share,
                "user_voices": [],
                "platform_real_quotes": [],
                "voice_anchor_status": "not_applicable",
                "voice_anchor_distinct_count": 0,
                "voice_anchor_required_count": 0,
                "direct_voice_count": 0,
                "source_item_ids": refs,
                "tags": [angle.keyword, topic["label"]],
                "scene_elements": elements,
                "time_of_day": angle.time,
                "location": angle.location,
                "trigger_event": angle.trigger,
                "search_keywords": [brand, angle.keyword],
                "symptom_keywords": topic["terms"],
                "inner_monologue": "",
                "user_inner_monologue": "",
                "audience_profile": "",
                "target_audience": "",
                "translation_layers": {
                    "source_claim_ids": [claim["claim_id"]],
                    "scene_elements": elements,
                    "evidence_guard": "竞品分析仅用于推导问题，功效限于已验证的说明书原文",
                },
                "trust_anchors": ["说明书原文", "竞品扫描记录"],
                "competitor_analysis_context": {
                    key: [
                        dict(copy.deepcopy(row), item_ids=sorted(_ids(row) & set(refs)))
                        for row in analysis.get(section) or []
                        if isinstance(row, dict)
                        and _ids(row) & set(refs)
                        and row.get("stance") != "avoid"
                        and (
                            section != "gap_map" or row.get("gap_id") == group["gap_id"]
                        )
                    ]
                    for section, key in (
                        ("content_heatmap", "content_heatmap"),
                        ("gap_map", "gap_map"),
                        ("trust_anchors", "trust_anchor_types"),
                        ("platform_strategy", "content_strategy"),
                        ("competitor_signals", "competitor_entry_signals"),
                    )
                },
                "seeding_content": {"title": hook, "body": body},
                "talk_tracks": [
                    {"label": "场景提问", "text": hook},
                    {
                        "label": "回应顾虑",
                        "text": f"{angle.pain}？我们先一起看看「{angle.keyword}」。",
                    },
                    {"label": "核对建议", "text": angle.action},
                ],
                "priority_metrics": {
                    "basis": "按本轮去重的相关扫描记录统计，不代表市场规模",
                    "sample_count": len(refs),
                    "top_likes": support.like_count(sources[0]),
                    "sample_share": share,
                    "content_readiness": "medium"
                    if group["gap_id"] or len(refs) > 1
                    else "low",
                },
                "translation_source": [claim["claim_id"]],
            }
        )
    return scenes


def generate(
    data: dict[str, Any],
    feedback: list[dict[str, Any]],
    context_for: Callable[[str], dict[str, str]],
    product: dict[str, list[str]],
    items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    approved = approved_claims(data)
    topics = _claim_topics(
        [claim for claim in approved if claim.get("claim_type") == "efficacy"]
    )
    audiences = [claim for claim in approved if claim.get("claim_type") == "audience"]
    audience_text = "、".join(str(claim["text"]) for claim in audiences)
    analysis = (data.get("competitor") or {}).get("analysis") or {}
    gaps = [row for row in analysis.get("gap_map") or [] if isinstance(row, dict)]
    heats = [
        row for row in analysis.get("content_heatmap") or [] if isinstance(row, dict)
    ]
    if (data.get("competitor") or {}).get("confirmed_at"):
        gaps = [row for row in gaps if row.get("selected")]
    groups: dict[tuple[str, str, bool], list[dict[str, Any]]] = {}
    valid_feedback = []
    for row in sorted(feedback, key=support.like_count, reverse=True):
        quote = str(row.get("text") or "").strip()
        matched = _matches(quote, topics, audience_text, row.get("parent_title") or "")
        if not matched:
            continue
        context = context_for(quote)
        spec = _situation(NO_PROBLEM.sub("", quote), context)
        observed = dict(row, topics=matched, context=context, spec=spec)
        valid_feedback.append(observed)
        if spec:
            key = (spec[0], matched[0]["label"], bool(CHILD.search(quote)))
            groups.setdefault(key, []).append(observed)

    candidates = []
    for (code, topic_label, is_child_scene), direct in groups.items():
        lead = direct[0]
        _, situation_pattern, focus, opening, action = lead["spec"]
        question = str(lead["text"]).strip()
        context = lead["context"]
        topic_rows = lead["topics"]
        claim_rows = list(
            {
                topic["claim"]["claim_id"]: topic["claim"] for topic in topic_rows
            }.values()
        )
        symptom_terms = list(
            dict.fromkeys(term for topic in topic_rows for term in topic["terms"])
        )
        signature = f"{code}|{topic_label}|{int(is_child_scene)}"
        source_ids = {str(row["item_id"]) for row in direct}
        parent_ids = {
            str(row["parent_item_id"]) for row in direct if row.get("parent_item_id")
        }
        analysis_ids = source_ids | parent_ids
        related_gaps = [
            row
            for row in gaps
            if _ids(row) & source_ids
            and row.get("scene")
            and not NOISE.search(str(row["scene"]) + str(row.get("opportunity") or ""))
        ]
        related_gaps.sort(
            key=lambda row: (
                str(lead["item_id"]) in _ids(row),
                bool(row.get("selected")),
            ),
            reverse=True,
        )
        if not related_gaps:
            inferred = _feedback_gap(direct)
            if inferred:
                related_gaps = [inferred]
        related_heats = [row for row in heats if _ids(row) & analysis_ids]
        title, core_pain, emotion = _observed_copy(question, situation_pattern)
        if code == "risk" and MISSING.search(question):
            action = "先找到完整说明书的不良反应章节，再核对禁忌和注意事项。商品页上找不到的信息需要另行核实。"
        if not emotion:
            emotion = next(
                (
                    part
                    for part in re.split(r"[，。！；,]", question)
                    if re.search(
                        r"没看懂|拿不准|不想|分心|无法专注|不知道|看不明白|总想", part
                    )
                ),
                "",
            )
        # An observation can lead a single scene. Other situations with the
        # same approved topic are clearly marked as background only.
        related = [
            row
            for row in valid_feedback
            if str(row["item_id"]) not in source_ids
            and any(topic["label"] == topic_label for topic in row["topics"])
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
                    "likes": support.like_count(row)
                    if row.get("likes") is not None
                    else None,
                    "parent_item_id": row.get("parent_item_id"),
                    "url": row.get("url") or "",
                    "source": row.get("source") or "竞品扫描原始评论",
                    "relation": "direct" if ref in source_ids else "background",
                }
            )
            if len(voices) == VOICE_TARGET:
                break
        anchor_status = "verified" if len(voices) >= VOICE_TARGET else "limited"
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
        if code == "risk" and not MISSING.search(question):
            opening = "使用之前，最想了解哪一种风险？"
        if code == "office" and re.search(r"专注|注意力|分心|集中", question):
            opening = "想把手里的事做完，为什么总是分心？"
        hook = f"{topic_label} · {opening}"
        gap_name = str(gap.get("scene") or "").strip()
        gap_opportunity = str(gap.get("opportunity") or "").strip()
        gap_copy = (
            f"围绕「{gap_name}」核对资料"
            if gap_name
            else f"核对{focus}中还没弄清的问题"
        )
        if gap_opportunity:
            gap_copy += f"，重点是「{gap_opportunity}」"
        trust_rows = [
            row
            for row in analysis.get("trust_anchors") or []
            if isinstance(row, dict)
            and row.get("stance") != "avoid"
            and _ids(row) & analysis_ids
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
            dict.fromkeys(
                str(claim.get("allowed_expression") or claim["text"])
                for claim in claim_rows
            )
        )
        brand = "、".join(product.get("brand_product") or []) or str(
            data.get("product_name") or "当前产品"
        )
        channels = product.get("channels") or []
        channel_note = (
            f"向已核实的渠道（{'、'.join(channels)}）核对具体产品资料。"
            if channels and code == "choice"
            else ""
        )
        scope = (
            "仅供患者服务或专业医学教育。" if data.get("product_type") == "RX" else ""
        )
        body = (
            f"{scope}有用户反馈「{question}」。\n{action}\n"
            + (f"{gap_copy}。\n" if gap_name else "")
            + f"{channel_note}{brand}已核实的表述为「{expression}」。具体使用限制请查阅完整说明书并咨询医师或药师。"
        )
        scripts = [
            {"label": "开场共鸣", "text": f"遇到{topic_label}，{opening}"},
            {"label": "问题承接", "text": f"提到「{title}」时，你最希望先解决哪件事？"},
            {
                "label": "信息核对",
                "text": f"说到{focus}里的{topic_label}，可以先{gap_copy}。{action}",
            },
        ]
        strategies = [
            row
            for row in analysis.get("platform_strategy") or []
            if isinstance(row, dict)
            and (
                _ids(row) & analysis_ids
                or (not _ids(row) and row.get("platform") == lead.get("platform"))
            )
        ]
        signals = [
            row
            for row in analysis.get("competitor_signals") or []
            if isinstance(row, dict) and _ids(row) & analysis_ids
        ]
        platforms = list(
            dict.fromkeys(
                str(row.get("platform")) for row in strategies if row.get("platform")
            )
        ) + list(
            dict.fromkeys(
                voice["platform"]
                for voice in voices
                if voice["platform"]
                in {"jd", "taobao", "tmall", "douyin", "xiaohongshu"}
            )
        )
        candidates.append(
            {
                "title": title,
                "semantic_key": signature,
                "target_audience": audience,
                "audience_profile": audience,
                "life_context": " · ".join(
                    dict.fromkeys(
                        [focus]
                        + [
                            value
                            for value in context.values()
                            if "评论未说明" not in value
                        ]
                    )
                ),
                "emotional_pain": emotion or "原话未明确表达情绪",
                "core_pain": core_pain,
                "opportunity": gap_opportunity or action,
                "competitor_gap": str(
                    gap.get("scene") or "当前样本未形成可核实缺口，待人工复核"
                ),
                "gap_id": str(gap.get("gap_id") or ""),
                "competitor_gap_id": str(gap.get("gap_id") or ""),
                "source_gap_item_ids": list(gap.get("item_ids") or []),
                "reported_missing_info": bool(gap.get("missing_info")),
                "heatmap_theme": "、".join(
                    str(row.get("theme") or "") for row in related_heats
                ),
                "content_hook": hook,
                "recommended_platforms": list(dict.fromkeys(platforms)),
                "evidence_coverage": round(
                    len(direct) / max(1, len(valid_feedback)), 3
                ),
                "confidence": round(
                    min(0.95, 0.4 + 0.05 * len(direct) + (0.15 if gap else 0)), 2
                ),
                "user_voices": voices,
                "platform_real_quotes": copy.deepcopy(voices),
                "voice_anchor_status": anchor_status,
                "voice_anchor_distinct_count": len(voices),
                "voice_anchor_required_count": len(voices),
                "direct_voice_count": len(direct),
                "source_item_ids": [voice["item_id"] for voice in voices],
                "tags": [focus, topic_label],
                "scene_elements": context,
                "time_of_day": context["time"],
                "location": context["location"],
                "trigger_event": context["trigger"],
                "inner_monologue": question,
                "user_inner_monologue": question,
                "search_keywords": list(
                    dict.fromkeys(
                        term
                        for term in symptom_terms + [focus, context["trigger"]]
                        if "评论未说明" not in term
                    )
                ),
                "symptom_keywords": symptom_terms,
                "language_translation": f"{expression} → {' / '.join(symptom_terms)}",
                "translation_source": [claim["claim_id"] for claim in claim_rows],
                "translation_layers": {
                    "symptom_keywords": symptom_terms,
                    "audience_profile": audience,
                    "scene_elements": context,
                    "language_translation": question,
                    "source_claim_ids": [claim["claim_id"] for claim in claim_rows],
                    "audience_claim_ids": [
                        claim["claim_id"] for claim in audience_rows
                    ],
                    "evidence_guard": "仅使用🟢强证据/🟡弱证据卖点，无证据卖点已排除",
                },
                "trust_anchors": trust,
                "generation_mode": "competitor_feedback",
                "seeding_content": {
                    "title": hook,
                    "body": body,
                },
                "talk_tracks": scripts,
                "priority_metrics": {
                    "basis": "仅按本轮评论样本估算，不代表市场规模",
                    "sample_count": len(direct),
                    "top_likes": support.like_count(lead),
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
            }
        )
    candidates.extend(
        _analysis_scenes(
            data, items, topics, audience_text, {key[0] for key in groups}, context_for
        )
    )
    by_id = {claim["claim_id"]: claim for claim in approved}
    for scene in candidates:
        linked = [
            {
                key: by_id[ref].get(key)
                for key in (
                    "claim_id",
                    "claim_no",
                    "text",
                    "claim_type",
                    "evidence_level",
                )
            }
            for ref in scene["translation_source"]
        ]
        scene.update(
            name=scene["title"],
            scene_name=scene["title"],
            note="",
            status="pending_confirmation",
            generation_version=GENERATION_VERSION,
            brand_product=product.get("brand_product") or [],
            existing_channels=product.get("channels") or [],
            evidence_gate="strong"
            if any(c["evidence_level"] == "strong" for c in linked)
            else "weak",
            linked_claims=linked,
            associated_verified_claims=copy.deepcopy(linked),
            verified_claims=copy.deepcopy(linked),
            blocked_topics=["疗效承诺", "超说明书适用范围", "将竞品评论当作本品证言"],
        )
        scene["seeding_content"].update(
            status="draft",
            claim_ids=scene["translation_source"],
            source_item_ids=scene["source_item_ids"],
        )
    # Ranking uses observed sample support and analysis linkage. It makes no
    # assertion about market size or verified sales channels.
    candidates.sort(
        key=lambda row: (
            row["voice_anchor_status"] == "verified",
            bool(row["gap_id"]),
            row.get("reported_missing_info", False),
            row["priority_metrics"]["top_likes"],
            row["direct_voice_count"],
            row["priority_metrics"]["sample_count"],
            row.get("confidence", 0),
        ),
        reverse=True,
    )
    unique = support.UniqueCopy()
    result = []
    seen_tracks: set[str] = set()
    for row in candidates:
        tracks = {support.key(track["text"]) for track in row["talk_tracks"]}
        if seen_tracks & tracks:
            continue
        common = [str(claim.get("text") or "") for claim in row["linked_claims"]]
        if not unique.accept(
            row["title"], row["seeding_content"]["body"], common_passages=common
        ):
            continue
        seen_tracks.update(tracks)
        index = len(result)
        row["scene_no"] = f"S{index + 1:02d}"
        row["scene_fingerprint"] = hashlib.sha1(
            row["semantic_key"].encode()
        ).hexdigest()[:16]
        row["scene_id"] = f"scene-{row['scene_fingerprint'][:10]}"
        row["dedupe_key"] = row["semantic_key"]
        row["priority"] = "P0" if index < 3 else "P1" if index < 7 else "P2"
        row["selected"] = index < 3
        result.append(row)
        if len(result) == 12:
            break
    return result
