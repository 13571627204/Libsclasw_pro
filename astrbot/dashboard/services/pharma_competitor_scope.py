"""依据当前产品档案限定竞品检索与分析范围，检索词本身不算命中。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_NEGATIVE = re.compile(
    r"禁忌|禁用|忌用|慎用|谨慎|不适[宜合用]|不宜|不得|过敏者|不良反应|注意事项|"
    r"尚不明确|遵医嘱|未明确|禁服|禁止|请咨询|不建议|不推荐|不应使用|无相关|没有资料"
)
_HEADER = re.compile(
    r"^(?:\d+(?:\.\d+)*\s*[/、.．:-]?\s*)?(?:功能主治|适应[症证]|成[份分]|"
    r"用法用量|适用人群|目标人群|规格|药品名称|产品优势|临床研究|产品介绍|目录|用药人群)$"
)
_NOISE = re.compile(
    r"宠物|兽药|兽用|犬猫|猫犬|猫狗|狗狗|猫咪|狗用|猫用|犬用|"
    r"在线问诊|极速问诊|互联网医院|在线咨询|一对一问诊|医生问诊|挂号服务|问诊开方|"
    r"秒快速响应|代挂号|代开处方|招商加盟"
)
_EMPTY_REPLY = re.compile(
    r"未填写评价|默认好评|此用户没有填写|系统默认|没有评价内容|^好评[！!。]*$|^用户未评价"
    r"|(?:此|该)?用户(?:没有|未)填写(?:任何)?(?:评论|评价)|评价方未及时做出评价"
    r"|^(?:此|该)?用户觉得商品不错[，, ]*给出了?[五星5 ]*好评[。！!]*$"
)
_FORM = re.compile(
    r"(软膏|乳膏|凝胶|搽剂|喷雾剂|贴膏|口服液|滴眼液|滴剂|注射液|胶囊|颗粒|糖浆|"
    r"混悬液|气雾剂|洗剂|栓剂|贴剂|散剂|片|丸|膏|栓|液|散)$"
)
_GENERIC = {
    "消炎",
    "止痒",
    "收敛",
    "镇痛",
    "止痛",
    "抗炎",
    "抗菌",
    "清热",
    "解毒",
    "消肿",
    "杀菌",
    "镇静",
    "止血",
    "外用",
    "治疗",
    "缓解",
}
_CONTEXT = re.compile(
    r"用药|疗效|药膏|涂抹|涂了|抹了|复发|发作|症状|痒|疼|痛|瘙痒|治疗|反复|效果|过敏|能用|可以用|用多久|怎么用|多久见效|刺激|缓解|有用吗|副作用|干裂|不适"
    r"|不良反应|适用|慎用|夜醒|睡不好|睡不着|无法专注|无法集中|影响工作"
)
_UNITS = re.compile(
    r"\d+(?:\.\d+)?\s*(?:mg|g|ml|克|毫克|毫升|%|片|粒|支|袋|瓶|盒|岁)", re.I
)


def _key(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).casefold()


def has_reply_text(text: str) -> bool:
    return bool(text.strip()) and not _EMPTY_REPLY.search(text)


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(x for x in values if x))


def clean_term(value: Any) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip(" ，、。；：:")
    if _NEGATIVE.search(text) or _HEADER.fullmatch(text.strip("【】")):
        return ""
    return text if len(_key(text)) >= 2 else ""


def _ingredient(raw: str) -> str:
    raw = re.sub(r"\s+", "", raw)
    if re.search(
        r"辅料|基质|复方制剂|适量|本品为|工艺|提取方法|研究|安全|试验|对照组", raw
    ):
        return ""
    raw = re.sub(
        r"^.*(?:主要成[分份](?:为|是)?|含有|含|组[分份]为|成[分份][：:])", "", raw
    )
    raw = _UNITS.sub("", raw).strip("：:【】。")
    return (
        raw
        if 2 <= len(raw) <= 14 and re.fullmatch(r"[\w-]+", raw) and not raw.isdigit()
        else ""
    )


def _indications(value: str) -> list[str]:
    terms = []
    for line in re.split(r"[。；;\n]", value):
        if _NEGATIVE.search(line):
            continue
        parts = re.split(r"(?:适)?用于(?:治疗)?|主治|用以治疗|(?:所)?致的|引起的", line)
        for part in re.split(r"[,，、：:（）()]", parts[-1]):
            term = clean_term(
                re.sub(r"^(?:本品|治疗|缓解|辅助治疗|包括|以及|及)+", "", part.strip())
            )
            if (
                term
                and len(term) <= 16
                and not _UNITS.search(term)
                and term not in _GENERIC
            ):
                terms.append(term)
    return _unique(terms)


@dataclass(frozen=True)
class ProductScope:
    name: str
    generic: str
    form: str
    indications: tuple[str, ...]
    ingredients: tuple[str, ...]
    audiences: tuple[str, ...]
    functions: tuple[str, ...]

    @classmethod
    def from_project(cls, data: dict[str, Any]) -> ProductScope:
        fields = {
            field.get("field_code"): str(field.get("value") or "").strip()
            for field in data.get("fields") or []
            if isinstance(field, dict)
        }
        name = str(data.get("product_name") or fields.get("drug_name") or "").strip()
        generic = re.split(r"[·•®™]", name)[-1].strip() or name
        generic = re.sub(r"^【[^】]+】", "", generic).strip() or name
        match = _FORM.search(generic)
        form = match.group(1) if match else ""
        effects = [fields.get("indications", "")]
        composition = [fields.get("ingredients", "")]
        users = [fields.get("audience", ""), fields.get("applicable_people", "")]
        for dim in data.get("dimensions") or []:
            if not isinstance(dim, dict):
                continue
            target = {
                "ingredients": composition,
                "efficacy": effects,
                "audience": users,
            }.get(dim.get("dimension_id"))
            if target is not None:
                target.extend(
                    str(i.get("text") or "")
                    for i in dim.get("items") or []
                    if isinstance(i, dict) and i.get("confirmed")
                )
        for claim in data.get("literature_claims") or data.get("claims") or []:
            if (
                not isinstance(claim, dict)
                or claim.get("accepted") is False
                or claim.get("status") in {"rejected", "blocked"}
                or claim.get("evidence_level") == "none"
            ):
                continue
            term = clean_term(claim.get("text") or claim.get("claim"))
            if (
                not term
                or len(term) > 32
                or re.search(
                    r"【|】|研究|文献|提示|观察|试验|本品为|结果|方法|患者组|案例|指导原则|^\d+[.、/ ]",
                    term,
                )
            ):
                continue
            kind = claim.get("claim_type")
            if kind == "audience" and re.match(
                r"^(?:本品)?(?:适用(?:于|人群)|适合|适宜|目标人群)", term
            ):
                users.append(term.removeprefix("本品"))
            elif kind == "ingredients" and (
                not fields.get("ingredients") or term in fields["ingredients"]
            ):
                composition.append(term)
            elif kind == "efficacy" and (
                not fields.get("indications")
                or _key(term) in _key(fields["indications"])
            ):
                effects.append(term)
        indications = _unique([t for raw in effects for t in _indications(raw)])[:8]
        ingredients = []
        for raw in composition:
            for part in re.split(r"[。；;、,，]", raw):
                if re.search(r"辅料|基质", part):
                    break
                if clean_term(part):
                    ingredients.append(_ingredient(part))
        audiences = []
        for raw in users:
            if _NEGATIVE.search(raw):
                continue
            for part in re.split(r"[，,、。；;]", raw):
                term = clean_term(
                    re.sub(
                        r"^【?(?:适用人群|适合人群|适宜人群|目标人群)】?[：: ]*",
                        "",
                        part,
                    )
                )
                if (
                    term
                    and len(term) <= 14
                    and re.search(
                        r"人|者|童|妇|族|学生|青少年|婴幼儿|成人|老年|岁", term
                    )
                    and not re.search(
                        r"试验|病例|患者共|[/%]|【|研究|疗效|观察|症状|为主|服用|次|参考|产品|统计|共\d+",
                        term,
                    )
                ):
                    audiences.append(term)
        functions = _unique(
            [
                term
                for raw in effects
                for term in re.split(r"[。；;，、, ]", raw)
                if term in _GENERIC
            ]
        )
        return cls(
            name,
            generic,
            form,
            tuple(indications),
            tuple(_unique(ingredients)[:6]),
            tuple(_unique(audiences)[:4]),
            tuple(functions),
        )

    @property
    def active(self) -> bool:
        return bool(
            self.indications
            or self.ingredients
            or self.functions
            or self.form
            or (
                self.generic
                and len(_key(self.generic)) >= 3
                and "待确认" not in self.generic
            )
        )

    def keywords(self, brands: list[str]) -> list[str]:
        terms = [self.generic, *brands[:2]]
        form = self.form if len(self.form) > 1 else ""

        def with_form(term: str) -> str:
            return term + form if form and form not in term else term

        terms.extend(with_form(term) for term in self.indications[:2])
        if self.ingredients:
            terms.append(with_form(self.ingredients[0]))
        if self.audiences:
            user = self.audiences[0]
            terms.append(
                user
                if not self.indications or not form
                else re.sub(r"^(适用于|适合|适宜)", "", user) + self.indications[0]
            )
        terms.extend(self.indications)
        if self.ingredients:
            terms.append(self.ingredients[0])
        terms.extend(with_form(term) for term in self.ingredients[1:3])
        terms.extend([self.name, *brands[2:]])
        return _unique([clean_term(t)[:40] for t in terms if t not in _GENERIC])[:8]

    def queries(self, values: list[str]) -> list[str]:
        terms = []
        for raw in values:
            if not (term := clean_term(raw)):
                continue
            if term in _GENERIC:
                if self.indications:
                    term = self.indications[0] + " " + term
                elif self.generic:
                    term = self.generic + " " + term
                else:
                    continue
            terms.append(term)
        return _unique(terms)[:8]

    def matches(self, item: dict[str, Any]) -> bool:
        if not self.active:
            return True
        title = str(item.get("title") or "")
        body = str(item.get("text") or "")
        text = _key(title + " " + body)
        if not text or (_NOISE.search(text) and not _NOISE.search(self.name)):
            return False
        if _key(self.generic) and _key(self.generic) in text:
            return True
        for term in self.indications:
            alias = re.sub(r"^(?:慢性|急性|反复性|轻度|重度|改善|缓解)", "", term)
            if _key(term) in text or (
                len(alias) >= 2 and alias not in _GENERIC and _key(alias) in text
            ):
                return True
        ingredient = any(_key(term) in text for term in self.ingredients)
        if ingredient and (
            not self.indications
            or any(t in self.generic and _key(t) in text for t in self.ingredients)
        ):
            return True
        user = any(
            _key(re.sub(r"^(适用于|适合|适宜)", "", term)) in text
            for term in self.audiences
        )
        effect = any(term in text for term in self.functions)
        form = bool(self.form and self.form in text)
        return (
            (ingredient and (form or effect or user))
            or (user and effect and (form or not self.form))
            or (not self.indications and form and effect)
        )

    def useful_reply(self, item: dict[str, Any]) -> bool:
        text = str(item.get("text") or "").strip()
        if not has_reply_text(text) or _NOISE.search(text):
            return False
        if not self.active:
            return True
        return (
            self.matches(item)
            or bool(_CONTEXT.search(text))
            or any(term in text for term in self.functions)
        )

    def filter_items(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.active:
            return list(items)
        parents = {
            (r["platform"], r["kind"], r["ref_id"])
            for r in items
            if r.get("kind") in {"post", "product"}
            and r.get("ref_id")
            and self.matches(r)
        }
        matched = []
        for row in items:
            kind = row.get("kind")
            if kind in {"comment", "review"}:
                key = (
                    row.get("platform"),
                    "post" if kind == "comment" else "product",
                    row.get("parent_ref"),
                )
                if (
                    key in parents or (not row.get("parent_ref") and self.matches(row))
                ) and self.useful_reply(row):
                    matched.append(row)
            elif self.matches(row):
                matched.append(row)
        return matched
