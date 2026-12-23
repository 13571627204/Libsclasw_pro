"""Shared feedback, evidence validation and content deduplication helpers."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from typing import Any

from . import pharma_literature
from .pharma_competitor import _parse_count
from .pharma_competitor_scope import has_reply_text

Row = dict[str, Any]


RESTRICTION = re.compile(
    r"禁忌|禁用|禁止|慎用|忌用|不[宜可]|不得|不适[合宜用]|不建议|不推荐|切勿|避免使用|尚不明确|未证实|不良反应|用药禁限"
    r"|(?:尚无|暂无|缺乏|没有|无).{0,10}(?:资料|研究|数据|依据|证据)|未(?:有|开展|进行).{0,8}研究"
)


_NEGATIVE_RESULT = re.compile(
    r"\b(?:not effective|no (?:significant )?(?:effect|benefit|improvement)|ineffective|contraindicated|did not)\b",
    re.I,
)


def key(value: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", value).casefold())


def is_feedback(item: Row) -> bool:
    text = str(item.get("text") or "").strip()
    return bool(
        item.get("kind") in {"comment", "review"}
        and len(key(text)) >= 4
        and has_reply_text(text)
    )


def like_count(row: Row) -> int:
    try:
        return max(0, _parse_count(row.get("likes")) or 0)
    except (OverflowError, ValueError):
        return 0


def ranked_feedback(items: list[Row]) -> list[Row]:
    """同文跨平台转发只算一条，保留互动最高的原始记录及其出处。"""
    unique: dict[str, Row] = {}
    for item in sorted(items, key=like_count, reverse=True):
        if is_feedback(item):
            unique.setdefault(key(item["text"]), item)
    return list(unique.values())


def parent_index(items: list[Row]) -> dict[tuple[str, str], str]:
    """外部的商品/帖子编号只在同一平台有效。"""
    return {
        (item["platform"], item["ref_id"]): item["item_id"]
        for item in items
        if item.get("kind") in {"post", "product", "page"}
        and item.get("ref_id")
        and item.get("item_id")
        and item.get("platform")
    }


def _references(cite: Row) -> set[str]:
    return {
        str(value).strip().casefold().removeprefix("doi:")
        for value in (cite.get("doi"), cite.get("reference_id"))
        if value and re.match(r"^(?:pmid:\d+|(?:doi:)?10\.\d+/)", str(value), re.I)
    }


def restricted_mention(text: str, excerpt: str) -> bool:
    """A safety statement mentioning a population is not an indication for it."""
    if RESTRICTION.search(text):
        return False
    fact = pharma_literature.claim_key(text)
    return bool(fact) and any(
        (RESTRICTION.search(part) or re.search(r"无效|无显著|未见改善|没有改善", part))
        and fact in pharma_literature.claim_key(part)
        for part in re.split(r"[。；;！!？?]|(?=【)", excerpt)
    )


def restrictive_audience(claim: Row) -> bool:
    """Safety restrictions may be retained for review but never qualify as audience claims."""
    return bool(
        claim.get("claim_type") == "audience"
        and (
            claim.get("restrictive_audience") is True
            or claim.get("source_field")
            in {"contraindications", "precautions", "adverse_reactions"}
            or RESTRICTION.search(str(claim.get("text") or ""))
        )
    )


def _reviewed_term_support(claim: Row, cite: Row, excerpt: str) -> bool:
    """Allow the literature step's accepted term match without requiring a verbatim sentence."""
    try:
        score = float(cite.get("score") or 0)
    except (TypeError, ValueError):
        return False
    if (
        claim.get("literature_confirmed") is not True
        or cite.get("source_channel")
        not in (
            {"uploaded", "knowledge_base"}
            | (
                {"leaflet"}
                if claim.get("derived_from_claim")
                and claim.get("source_field") == "indications"
                else set()
            )
        )
        or score < 0.5
    ):
        return False
    claim_terms = {
        key(str(term))
        for term in claim.get("matched_terms") or []
        if isinstance(term, str) and len(key(term)) >= 2
    }
    source_terms = {
        key(str(term))
        for term in cite.get("matched_terms") or []
        if isinstance(term, str) and len(key(term)) >= 2
    }
    excerpt_key = key(excerpt)
    supported = {term for term in claim_terms & source_terms if term in excerpt_key}
    return bool(claim_terms) and len(supported) >= (len(claim_terms) + 1) // 2


def supporting_sources(claim: Row) -> dict[str, Row]:
    """Return only locatable, affirmative support, never a count of search hits."""
    text = str(claim.get("text") or "")
    fact = pharma_literature.claim_key(text)
    if not fact:
        return {}
    sources: dict[str, Row] = {}
    citations = list(claim.get("citations") or [])
    if claim.get("source_channel") in (None, "", "leaflet") and claim.get(
        "source_text"
    ):
        citations.append(
            {
                "source_channel": "leaflet",
                "source_label": claim.get("source_label") or "说明书",
                "source_type": claim.get("source_type"),
                "page_no": claim.get("page_no"),
                "excerpt": claim["source_text"],
            }
        )
    # PubMed abstracts can be in English. A query translation alone proves nothing.
    # For a bilingual match require the very same primary study in the upload.
    primary_studies: dict[str, Row] = {}
    articles = []
    for cite in citations:
        channel = cite.get("source_channel")
        excerpt = str(cite.get("excerpt") or "")
        if (
            channel not in {"leaflet", "uploaded", "knowledge_base", "pubmed"}
            or not excerpt.strip()
            or cite.get("context_only")
            or cite.get("indirect")
            or cite.get("source_type") in {"manual_input", "manual_review"}
            or (channel != "leaflet" and cite.get("source_kind") == "leaflet")
            or pharma_literature.contradicts(text, excerpt)
        ):
            continue
        if channel == "pubmed":
            if _NEGATIVE_RESULT.search(excerpt):
                continue
            articles.append(cite)
        direct = fact in pharma_literature.claim_key(excerpt)
        if not direct and not _reviewed_term_support(claim, cite, excerpt):
            continue
        if restricted_mention(text, excerpt):
            continue
        sources.setdefault(channel, cite)
        if channel == "uploaded" and cite.get("source_kind") == "clinical":
            for ref in _references(cite):
                primary_studies[ref] = cite
    for cite in articles:
        common = primary_studies.keys() & _references(cite)
        if (
            common
            and cite.get("source_kind") == "clinical"
            and cite.get("matched_terms")
            and cite.get("score") == 1
        ):
            sources["pubmed"] = cite
            sources["uploaded"] = primary_studies[min(common)]
            break
    return sources


_COPY_NOTICE = re.compile(
    r"效果因个体差异而不同请仔细阅读说明书并在医师或药师指导下(?:购买和)?使用"
    r"|(?:提醒)?(?:这是otc药品)?请按药品说明书或者在药师指导下购买和使用"
)


class UniqueCopy:
    """批次与返工共用。对照正文和纯口播，忽略镜头、时间轴与固定提示。"""

    def __init__(self) -> None:
        self.titles: set[str] = set()
        self.bodies: set[str] = set()
        self.passages: list[set[str]] = []

    def accept(
        self,
        title: str,
        body: str,
        *,
        common_passages: Iterable[str] = (),
        segments: Iterable[Row] = (),
    ) -> bool:
        title = key(title)
        body = _COPY_NOTICE.sub("", key(body))
        if not title or not body or title in self.titles or body in self.bodies:
            return False

        # 视频可能把画面说明拼进正文，也可能另写一份摘要。口播与图文交叉比对。
        script = "".join(str(part.get("text") or "") for part in segments)
        script = _COPY_NOTICE.sub("", key(script))
        copies = {body}
        common = sorted({key(p) for p in common_passages if p}, key=len, reverse=True)
        if script and script not in common:
            copies.add(script)
            if script in self.bodies:
                return False
        candidates = []
        for text in copies:
            for passage in common:
                text = text.replace(passage, "")
            # 短提醒、事实原句仅做全文去重，避免相同注意事项挤掉不同场景。
            if len(text) < 14:
                continue
            pairs = {text[i : i + 2] for i in range(len(text) - 1)}
            for previous in self.passages:
                overlap = len(pairs & previous)
                smaller = min(len(pairs), len(previous))
                # 二元组 Dice 相似度，兼顾仅添加开场、结尾的短稿。
                if 2 * overlap >= 0.82 * (len(pairs) + len(previous)) or (
                    smaller >= 12
                    and overlap >= 0.92 * smaller
                    and max(len(pairs), len(previous)) <= 2 * smaller
                ):
                    return False
            candidates.append(pairs)

        # 所有检查通过后再登记，避免被淘汰的稿件占用标题或配额。
        self.passages.extend(candidates)
        self.titles.add(title)
        self.bodies.update(copies)
        return True
