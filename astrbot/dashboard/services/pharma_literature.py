"""Grounded extraction helpers shared by the literature matching pipeline."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Any
from urllib.parse import urlsplit

CATEGORY_QUERIES = {
    "ingredients": "核心成分 含量 配方 生产工艺 提取工艺",
    "efficacy": "说明书 功能主治 适应症 临床试验 研究结论",
    "audience": "适用人群 不适用人群 禁忌 慎用 特殊场景",
    "endorsement": "批准文号 批文 专利 奖项 权威推荐",
}
_PATTERNS = {
    "audience": re.compile(
        r"不?适[用宜合]人群|禁忌|慎用|禁用|孕妇|哺乳|儿童|老年|特殊场景|适用场景"
    ),
    "endorsement": re.compile(
        r"批准文号|批文|注册证|备案凭证|国药准字|专利|奖项|获奖|权威推荐|指南推荐"
    ),
    "efficacy": re.compile(
        r"功能主治|适应[症证]|临床.{0,12}(?:试验|研究)|研究(?:结论|结果)|试验(?:结论|结果)|随机双盲"
    ),
    "ingredients": re.compile(
        r"(?:主要|核心)?成[分份]|含量|每.{0,12}含|工艺|提取|纯化|辅料|原料|配方"
    ),
}
_HEADING = re.compile(
    r"[【\[]([^】\]\n]{1,24})[】\]]|^\s*(?:#{1,6}\s*)?([^：:\n]{1,18})[：:]"
)
_RESTRICTION = re.compile(
    r"不适|禁|慎|不宜|不得|仅限|尚未|未证实|无显著|不显著|不含|不推荐|未观察到|不能|未达到|限于|未见|未显示|无统计学|无差异|没有|并非|无法"
)


def normalized(text: str) -> str:
    return re.sub(r"\s+", "", str(text or "")).casefold()


_LIST_MARK = re.compile(
    r"^\s*(?:[•●▪◆★]\s*|[\[(]\d{1,3}[\])]\s*|"
    r"\d{1,2}[.、](?!\d)\s*|[一二三四五六七八九十]+、\s*|"
    r"\d{1,2}\s+(?=不添加|不含|本品|用于|适用|本药|主要成|采用|禁用|含有|批准文号))"
)
_FACT_LABEL = re.compile(
    r"^(?:【(?:核心成分|主要成[份分]|成[分份]|功能主治|适应[症证]|临床试验结论|批准文号)】"
    r"|(?:核心成分|主要成[份分]|成[份分]|功能主治|适应[症证]|临床试验结论|批准文号)\s*:)\s*"
)


def claim_key(text: str) -> str:
    """去掉排版和列表序号，保留数字、小数点、范围、对象、否定和限制条件。"""
    text = unicodedata.normalize("NFKC", str(text or "")).strip()
    text = _LIST_MARK.sub("", text)
    text = _FACT_LABEL.sub("", text)
    if text.startswith("【"):
        heading, separator, body = text[1:].partition("】")
        text = "【" + _LIST_MARK.sub("", heading) + separator + _LIST_MARK.sub("", body)
    text = _LIST_MARK.sub("", text)
    return re.sub(r"(?<!\d)[,、;]|[,、;](?!\d)", "", normalized(text)).rstrip("。;,.")


def _covered_formula(
    text: str, facts: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """整行配方已逐项列出时只保留明细。额外剂量、条件或未列成分不可丢失。"""
    body = re.sub(r"^(?:[成分份]{1,2}】|【(?:主要)?成[分份]】)\s*", "", text.strip())
    pieces = [claim_key(part) for part in re.split(r"[,，；;、]", body) if part.strip()]
    if len(pieces) < 2:
        return []
    matched = []
    for i, piece in enumerate(pieces):
        item = facts.get(piece)
        if item and item.get("claim_type") == "ingredients":
            matched.append(item)
            continue
        # OCR 断页残行可能在最后一个成分的剂量前截断。
        if (
            i == len(pieces) - 1
            and len(matched) >= 2
            and body != text.strip()
            and len(piece) >= 2
            and any(
                k.startswith(piece)
                and k[len(piece) :][:1].isdigit()
                and c.get("claim_type") == "ingredients"
                for k, c in facts.items()
            )
        ):
            break
        return []
    return matched if len(matched) >= 2 else []


def deduplicate_claims(claims: list[dict[str, Any]]) -> dict[str, list[str]]:
    """保留最初编号和出处，并记录重复项对应的一个或多个明细编号。"""
    seen: dict[str, dict[str, Any]] = {}
    aliases: dict[str, list[str]] = {}

    def order(claim: dict[str, Any]) -> int:
        number = str(claim.get("claim_no") or "").removeprefix("F")
        return int(number) if number.isdecimal() else 0

    for claim in sorted(claims, key=order):
        key = claim_key(claim.get("text", ""))
        if key not in seen:
            seen[key] = claim
            continue
        first = seen[key]
        aliases[claim.get("claim_no", "")] = [first.get("claim_no", "")]
        # 原文和定位仍在引用里，展示时省去列表序号。
        first["text"] = _LIST_MARK.sub("", first["text"]) or first["text"]
        for cite in claim.get("citations") or []:
            if cite not in first.setdefault("citations", []):
                first["citations"].append(cite)
        for channel, info in (claim.get("source_coverage") or {}).items():
            target = first.setdefault("source_coverage", {}).setdefault(channel, {})
            target.setdefault("labels", []).extend(info.get("labels") or [])
        if claim.get("adjusted_by_human") and not first.get("adjusted_by_human"):
            for name in (
                "adjusted_by_human",
                "adjust_reason",
                "accepted",
                "evidence_level",
            ):
                first[name] = claim.get(name)
        if claim.get("match_status") == "matched":
            if claim.get("evidence_level") == "none":
                first.update(evidence_level="none", accepted=False)
            if claim.get("accepted") is False:
                first["accepted"] = False

    for key, claim in list(seen.items()):
        if claim.get("claim_type") != "ingredients" or claim.get("adjusted_by_human"):
            continue
        pieces = _covered_formula(claim["text"], seen)
        if not pieces or any(item is claim for item in pieces):
            continue
        # 明细只继承逐字支撑该项的引用，复合陈述不能为不同剂量补证。
        for item in pieces:
            for citation in claim.get("citations") or []:
                excerpt = citation.get("excerpt") or ""
                if (
                    not citation.get("context_only")
                    and claim_key(item["text"]) in claim_key(excerpt)
                    and not contradicts(item["text"], excerpt)
                    and citation not in item.setdefault("citations", [])
                ):
                    item["citations"].append(dict(citation))
        aliases[claim.get("claim_no", "")] = [item["claim_no"] for item in pieces]
        del seen[key]
    claims[:] = [c for c in claims if seen.get(claim_key(c.get("text", ""))) is c]
    for number, targets in aliases.items():
        if len(targets) == 1 and targets[0] in aliases:
            aliases[number] = aliases[targets[0]]
    return aliases


_PMID = re.compile(
    r"(?:\bPMID\s*[:：]?\s*|pubmed\.ncbi\.nlm\.nih\.gov/)([1-9]\d{0,8})(?!\d)", re.I
)
_DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/a-z0-9]+", re.I)
_NUMBER = re.compile(
    r"国药准字\s*[A-Z]{1,2}\d{8}|(?:ZL|CN)\s*\d{7,13}(?:\.[0-9X]|[A-Z])?"
    r"|(?:报告编号|检测编号|检验编号|标准编号|注册证编号|注册证号|专利号|批文编号|批准文号|文献编号|试验注册号)"
    r"\s*[:：]?\s*(?=[a-z0-9./_-]{0,20}\d{3})[a-z0-9][a-z0-9./_-]{4,35}"
    r"|\b(?:NCT\d{8}|ChiCTR[-a-z0-9]{8,}|GB(?:/T)?\s?\d{3,7}-\d{4})\b",
    re.I,
)
_INDIRECT = re.compile(
    r"间接(?:证据|研究)|体外|离体研究|细胞(?:实验|试验|研究)|动物(?:研究|实验|试验|模型)|小鼠|大鼠|豚鼠|"
    r"综述|荟萃|系统(?:评价|回顾)|共识|指南|元分析|(?:meta)[\s-]*(?:分析|analysis)|"
    r"\b(?:review|guideline|in[\s-]vitro|mice|mouse|rats?|animals?|cell lines?)\b|\.pptx?\b",
    re.I,
)
_CLINICAL = re.compile(
    r"随机(?:双盲|对照|分组)|临床(?:试验|研究)|队列研究|病例对照|前瞻性研究|回顾性研究|"
    r"\b(?:rct|randomi[sz]ed|clinical trial|observational study|cohort study)\b",
    re.I,
)


def document_url(value: Any) -> str:
    url = str(value or "").strip().rstrip("。，；,;")
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme in {"http", "https"}
            and parsed.hostname
            and "." in parsed.hostname
            and not parsed.username
            and not re.search(r"\s", url)
            and (parsed.path.strip("/") or parsed.query)
            and not parsed.hostname.endswith((".invalid", ".example", ".localhost"))
        ):
            return url
    except ValueError:
        pass
    return ""


def document_info(entry: dict[str, Any], text: str) -> dict[str, Any]:
    """Resolve identifiers from source metadata or front matter, never internal IDs."""
    label = str(entry.get("source_label") or entry.get("filename") or "")
    head = re.split(r"参考文献|\bReferences\b", text[:1800], maxsplit=1, flags=re.I)[0]
    url = document_url(entry.get("url"))
    if not url:
        match = re.search(
            r"(?:^|\n|原文链接[:：]?|文献链接[:：]?|URL[:：]?)\s*(https?://[a-z0-9./?%_&=~+#:-]+)",
            head,
            re.I,
        )
        url = document_url(match[1]) if match else ""
    pmid = str(entry.get("pmid") or "")
    if not re.fullmatch(r"[1-9]\d{0,8}", pmid):
        match = _PMID.search(f"{label} {url} {head}")
        pmid = match[1] if match else ""
    doi = _DOI.search(f"{entry.get('doi') or ''} {url} {label} {head}")
    number = _NUMBER.search(f"{label} {head}")
    identifier = ""
    if pmid:
        identifier = f"PMID:{pmid}"
        url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
    elif doi:
        value = doi[0].rstrip(".;)")
        identifier = f"DOI:{value}"
        url = f"https://doi.org/{value}"
    elif number and (
        (entry.get("source_kind") or entry.get("doc_kind")) != "clinical"
        or re.match("NCT|ChiCTR|试验注册号|文献编号", number[0], re.I)
    ):
        identifier = re.sub(r"[\s:：]", "", number[0]).rstrip(".")
    types = " ".join(entry.get("publication_types") or [])
    description = f"{label} {types} {head}"
    return {
        "url": url,
        "reference_id": identifier,
        "doi": doi[0].rstrip(".;)").casefold() if doi else "",
        "indirect": bool(_INDIRECT.search(description)),
        "clinical_study": bool(_CLINICAL.search(description)),
        "standard": bool(
            re.search(
                r"药典|药品标准|国家标准|质量标准|标准编号|GB/T|GB\s?\d", description
            )
        ),
        "test_report": bool(
            re.search(r"(?:检测|检验|测试|报告)(?:报告|结果|编号)|检测单", description)
        ),
        "official": bool(
            re.search(r"批文|批准文号|国药准字|专利|公示|备案|注册证", description)
        ),
    }


def uploaded_info(document: dict[str, Any]) -> dict[str, Any]:
    text = "\n".join(
        str(chunk.get("text") or "") for chunk in document.get("chunks") or []
    )
    info = document_info(document, text)
    if text.strip():
        info["fingerprint"] = hashlib.sha256(normalized(text).encode()).hexdigest()[:24]
    return info


def group_documents(citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group mirrors transitively, e.g. a PubMed record joining a DOI and a PMID."""
    parents: dict[str, str] = {}

    def root(key: str) -> str:
        parents.setdefault(key, key)
        while parents[key] != key:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    def file_key(cite: dict[str, Any]) -> str:
        return f"{cite.get('source_channel')}:{cite.get('kb_id') or ''}:{cite.get('doc_id') or cite.get('source_label')}"

    # 批准文号标识产品。说明书与企业文献提及同一产品时仍是不同出处。
    def document_alias(value: str) -> str:
        key = normalized(value)
        return "" if key.startswith(("国药准字", "批准文号", "批文编号")) else value

    for cite in citations:
        aliases = [
            document_alias(cite.get("document_key") or ""),
            "doi:" + cite["doi"] if cite.get("doi") else "",
            document_alias(normalized(cite.get("reference_id") or "")),
            (cite.get("url") or "").split("#")[0].rstrip("/"),
            cite.get("fingerprint"),
        ]
        keys = [value for value in aliases if value]
        if not keys or cite.get("doc_id") or cite.get("source_channel") == "leaflet":
            keys.append(file_key(cite))
        key = root(keys[0])
        for alias in keys[1:]:
            parents[root(alias)] = key
        cite["document_key"] = key

    groups: dict[str, dict[str, Any]] = {}
    for cite in citations:
        key = cite["document_key"] = root(cite["document_key"])
        if cite.get("context_only"):
            continue
        first = groups.setdefault(key, cite)
        # Mirrors may have different pagination. Only attach locators from the
        # same physical copy to this representative, never a different edition.
        if file_key(first) != file_key(cite):
            continue
        for field, many in (("page_no", "pages"), ("chunk_id", "chunk_ids")):
            values = [*first.get(many, []), *cite.get(many, []), cite.get(field)]
            first[many] = list(dict.fromkeys(v for v in values if v))
    return list(groups.values())


def is_direct(claim: str, citation: dict[str, Any]) -> bool:
    """A search hit alone does not establish that the source affirms the fact."""
    if (
        citation.get("context_only")
        or citation.get("indirect")
        or citation.get("source_type") in {"manual_input", "manual_review"}
        or not (citation.get("reference_id") or document_url(citation.get("url")))
        or float(citation.get("score") or 0) < 0.6
    ):
        return False
    excerpt = str(citation.get("excerpt") or "")
    if _INDIRECT.search(excerpt):
        return False
    required_type = {
        "clinical": "clinical_study",
        "pharmacopoeia": "standard",
        "testing": "test_report",
        "patent": "official",
    }.get(citation.get("source_kind"))
    if required_type and not citation.get(required_type):
        return False
    return bool(claim_key(claim)) and claim_key(claim) in claim_key(excerpt)


def contradicts(claim: str, excerpt: str) -> bool:
    """Reject misleading substring matches such as 不适用, 未证实 and 5mg in 15mg."""
    text, fact = claim_key(excerpt), claim_key(claim)
    pos = text.find(fact)
    if not fact:
        return False
    if pos < 0:
        # 部分关键词命中不能用相反的人群限定语作为第二条证据。
        for population in ("孕妇", "哺乳期妇女", "儿童", "老年人", "成人"):
            if population not in fact or population not in text:
                continue
            restriction = rf"(?:不适[合用宜]|禁用|禁止|不宜|慎用|不推荐)(?:于)?{population}|{population}(?:禁用|慎用|不宜|不适用|不推荐)"
            if bool(re.search(restriction, fact)) != bool(re.search(restriction, text)):
                return True
        return False
    before = text[max(0, pos - 16) : pos]
    after = text[pos + len(fact) : pos + len(fact) + 12]
    if re.search(
        r"(?:并非|尚未|不能|未能|未|不|无|禁|非|否认|无法|禁止)(?:证实|证明|显示|支持|推荐|用于|可)?[:：]?$",
        before,
    ):
        return True
    if fact[0].isdigit() and before and before[-1] in ".0123456789":
        return True
    return bool(
        re.match(
            r"(?:无效|不成立|未获证实|无显著|尚未证实|未见显著|禁用|不适用|禁止使用)",
            after,
        )
    )


def prepare_corpus(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate retrieval hits while retaining document and chunk locators."""
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in entries:
        text = str(entry.get("text") or "").strip()
        if not text:
            continue
        identity = (
            "|".join(
                str(entry.get(key) or "")
                for key in (
                    "source_channel",
                    "kb_id",
                    "doc_id",
                    "source_label",
                    "page_no",
                    "chunk_id",
                )
            )
            + "|"
            + normalized(text)
        )
        source_id = "src-" + hashlib.sha256(identity.encode()).hexdigest()[:20]
        if source_id in seen:
            continue
        seen.add(source_id)
        info = entry.get("document_info") or document_info(entry, text)
        result.append(
            {**entry, "text": text, "source_id": source_id, "document_info": info}
        )
    return result


def _category(text: str) -> str | None:
    return next(
        (
            key
            for key in ("endorsement", "efficacy", "audience", "ingredients")
            if _PATTERNS[key].search(text)
        ),
        None,
    )


def _adjacent(previous: dict[str, Any], current: dict[str, Any]) -> bool:
    """Carry headings only across contiguous source pages or numbered chunks."""
    before, after = previous.get("chunk_id"), current.get("chunk_id")
    if before and after:
        a, b = re.fullmatch(r"c(\d+)", str(before)), re.fullmatch(r"c(\d+)", str(after))
        if a and b:
            return int(b[1]) == int(a[1]) + 1
        if current.get("source_channel") == "knowledge_base":
            return False
    a, b = previous.get("page_no"), current.get("page_no")
    return isinstance(a, int) and isinstance(b, int) and b in {a, a + 1}


def _statements(corpus: list[dict[str, Any]]):
    contexts: dict[tuple[Any, ...], tuple[str, dict[str, Any], dict[str, Any]]] = {}
    for source in corpus:
        if source.get("source_channel") == "pubmed":
            continue
        document = tuple(
            source.get(key)
            for key in (
                "source_channel",
                "kb_id",
                "doc_id",
                "source_label",
            )
        )
        context = contexts.get(document)
        if context and not _adjacent(context[2], source):
            context = None
        title, heading_source = (context[0], context[1]) if context else ("", None)
        text = re.sub(r"(?=[【\[][^】\]\n]{1,24}[】\]])", "\n", source["text"])
        for sentence in re.split(r"(?<=[。；;])|\n+", text):
            sentence = sentence.strip()
            if not sentence:
                continue
            heading = _HEADING.search(sentence)
            if heading and heading.start() == 0:
                title = heading.group(1) or heading.group(2) or ""
                heading_source = source
                body = sentence[heading.end() :].strip()
            else:
                body = sentence
                if body.rstrip("。；; ") in {
                    "成分",
                    "成份",
                    "主要成份",
                    "核心成分",
                    "含量",
                    "工艺",
                    "功能主治",
                    "适应症",
                    "临床试验结论",
                    "适用人群",
                    "不适用人群",
                    "禁忌",
                    "慎用",
                    "批准文号",
                    "专利",
                    "奖项",
                    "权威推荐",
                }:
                    title, heading_source = body.rstrip("。；; "), source
                    continue
            if not body or body.strip("。；; ") in {
                "无",
                "尚不明确",
                "未提供",
                "待补充",
            }:
                continue
            category = (
                (_category(title) if heading and heading.start() == 0 else None)
                or _category(body)
                or _category(title)
            )
            if (
                category == "audience"
                and _category(title) != "audience"
                and not re.search(
                    r"适[用宜合]|禁|慎|不宜|不得|仅|限|研究对象|用于|场景", body
                )
            ):
                continue
            yield {
                "body": body.rstrip("。；;"),
                "sentence": sentence,
                "title": title,
                "category": category,
                "source": source,
                "heading_source": heading_source,
            }
        if title:
            contexts[document] = (title, heading_source or source, source)
        else:
            contexts.pop(document, None)


def _candidate(statement: dict[str, Any], category: str, method: str) -> dict[str, Any]:
    body, title = statement["body"], statement["title"]
    body = _LIST_MARK.sub("", body) or body
    preserve_heading = (
        title
        and _category(title) == category
        and (category == "audience" or _RESTRICTION.search(title))
    )
    text = f"【{title}】{body}" if preserve_heading else body
    source, heading_source = statement["source"], statement["heading_source"]
    return {
        "claim_type": category,
        "text": text,
        "source_text": statement["sentence"],
        "source": source,
        "context_source_id": heading_source["source_id"]
        if preserve_heading and heading_source and heading_source is not source
        else None,
        "extraction_method": method,
    }


def literal_candidates(corpus: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Read complete factual sentences and preserve restrictions and conditions."""
    return [
        _candidate(item, item["category"], "literal")
        for item in _statements(corpus)
        if item["category"] and 2 <= len(item["body"]) <= 600
    ]


def validated_model_candidates(
    items: Any, sources: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Models may select supplied sentences. Quotations and locators are checked."""
    if not isinstance(items, list):
        return []
    by_id = {entry["source_id"]: entry for entry in sources}
    statements: dict[str, list[dict[str, Any]]] = {}
    for statement in _statements(sources):
        statements.setdefault(statement["source"]["source_id"], []).append(statement)
    result: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict) or item.get("claim_type") not in CATEGORY_QUERIES:
            continue
        source = by_id.get(str(item.get("source_id") or ""))
        quote = str(item.get("source_text") or "").strip()
        text = str(item.get("text") or "").strip().rstrip("。；;")
        if not source or not (2 <= len(text) <= 600) or not quote:
            continue
        if normalized(quote) not in normalized(source["text"]) or normalized(
            text
        ) not in normalized(quote):
            continue
        enclosing = next(
            (
                statement
                for statement in statements.get(source["source_id"], [])
                if normalized(quote) in normalized(statement["sentence"])
            ),
            None,
        )
        if enclosing and len(enclosing["body"]) <= 600:
            result.append(
                _candidate(
                    enclosing, enclosing["category"] or item["claim_type"], "model"
                )
            )
        elif not _RESTRICTION.search(source["text"]) and len(quote) <= 600:
            result.append(
                {
                    "claim_type": item["claim_type"],
                    "text": quote.rstrip("。；;"),
                    "source_text": quote,
                    "source": source,
                    "extraction_method": "model",
                }
            )
    return result


def model_batches(
    corpus: list[dict[str, Any]], budget: int = 10000
) -> list[list[dict[str, Any]]]:
    """Read every long source in bounded overlapping windows, preserving IDs."""
    batches: list[list[dict[str, Any]]] = []
    batch: list[dict[str, Any]] = []
    size = 0
    window = min(8000, budget)
    overlap = min(600, window // 4)
    for entry in corpus:
        text = entry["text"]
        start = 0
        while start < len(text):
            end = min(len(text), start + window)
            part = {**entry, "text": text[start:end]}
            if batch and (
                size + len(part["text"]) > budget
                or any(source["source_id"] == part["source_id"] for source in batch)
            ):
                batches.append(batch)
                batch, size = [], 0
            batch.append(part)
            size += len(part["text"])
            if end == len(text):
                break
            start = end - overlap
    if batch:
        batches.append(batch)
    return batches


def focused_excerpt(text: str, claim_text: str, limit: int = 720) -> str:
    """Keep the actual matched sentence in the quoted window, including late-page hits."""
    position = text.find(claim_text)
    if position < 0:
        stripped = normalized(text)
        needle = normalized(claim_text)
        offset = stripped.find(needle) if needle else -1
        if offset >= 0:
            nonspace = [index for index, char in enumerate(text) if not char.isspace()]
            position = nonspace[min(offset, len(nonspace) - 1)]
    if position < 0:
        return text[:limit]
    start = max(0, position - 50)
    return text[start : max(start + limit, position + len(claim_text))]


def input_limit_error(exc: Exception) -> bool:
    """Recognize model input limits without forwarding provider messages or secrets."""
    return bool(
        re.search(
            r"context[_ -]length|context window|too many tokens|maximum (?:input|context)|"
            r"input (?:is )?too long|(?:prompt|request) (?:is )?too (?:large|long)|"
            r"(?:token|input) limit exceeded|(?:输入|上下文|提示词).{0,15}(?:超出|超过|过长|超限)|"
            r"超过模型上限|(?:^|\D)413(?:\D|$)",
            str(exc),
            re.I,
        )
    )


def source_notice(notice: str) -> str:
    """保留检索结果和复核说明，移除历史推理进度及重复的提示。"""
    parts = []
    for raw in re.split(r"[；;\n]", notice):
        part = raw.strip()
        if (
            not part
            or "三元组" in part
            or part.startswith(("CNKI", "复用已匹配的引用", "已有维度未修改"))
        ):
            continue
        if "三元组" in notice and (
            re.match(r"剩余\s*\d+\s*批", part)
            or part.startswith(
                ("模型响应超时", "模型服务响应超时", "保留卖点勾选和复核内容")
            )
        ):
            continue
        if part not in parts:
            parts.append(part)
    return "；".join(parts)


def current_literature(literature: dict[str, Any]) -> dict[str, Any]:
    """兼容旧版深度档，只保留文献匹配结果，不改写原始记录。"""
    result = literature.copy()
    for key in ("knowledge_graph", "triple_progress", "can_retry_triples"):
        result.pop(key, None)
    if result.get("tier") == "deep":
        result["tier"] = "standard"
    if result.get("tier_notice"):
        result["tier_notice"] = source_notice(result["tier_notice"])
    return result
