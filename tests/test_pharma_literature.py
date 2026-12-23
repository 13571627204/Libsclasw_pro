import json
from types import SimpleNamespace

import pytest

from astrbot.dashboard.services import pharma_literature as literature
from astrbot.dashboard.services.pharma_translator_service import (
    PharmaTranslatorError,
    PharmaTranslatorService,
)


def sources(*texts, **overrides):
    return literature.prepare_corpus(
        [
            {
                "text": text,
                "source_channel": "uploaded",
                "source_kind": "other",
                "source_label": "企业产品文献.txt",
                "source_type": "document_extracted",
                "doc_id": "doc-1",
                "page_no": index + 1,
                "chunk_id": f"c{index + 1}",
                **overrides,
            }
            for index, text in enumerate(texts)
        ]
    )


@pytest.mark.parametrize("heading", ["不适用人群", "禁忌", "慎用"])
@pytest.mark.parametrize("separator", ["", "\n"])
def test_literal_preserves_restrictive_headings(heading, separator):
    corpus = sources(f"【{heading}】{separator}孕妇及哺乳期妇女。")
    claims = literature.literal_candidates(corpus)
    assert len(claims) == 1
    assert claims[0]["claim_type"] == "audience"
    assert claims[0]["text"] == f"【{heading}】孕妇及哺乳期妇女"


def test_separate_chunk_restriction_is_cited_and_not_lost(tmp_path):
    corpus = sources("【不适用人群】", "孕妇。")
    candidate = literature.literal_candidates(corpus)[0]
    assert candidate["text"] == "【不适用人群】孕妇"
    claim = {
        **candidate,
        "source_id": candidate["source"]["source_id"],
        "claim_id": "c",
        "triple_card": {},
    }
    PharmaTranslatorService(tmp_path)._match_literature_claim(claim, corpus)
    assert {citation["source_id"] for citation in claim["citations"]} == {
        corpus[0]["source_id"],
        corpus[1]["source_id"],
    }
    assert any(
        cite["context_only"] and "不适用人群" in cite["excerpt"]
        for cite in claim["citations"]
    )


def test_unrelated_kb_chunks_do_not_inherit_headings():
    corpus = sources(
        "【禁忌】", "另一个不带人群信息的事实。", source_channel="knowledge_base"
    )
    corpus[0]["chunk_id"], corpus[1]["chunk_id"] = "opaque-one", "opaque-two"
    assert literature.literal_candidates(corpus) == []


def test_explicit_later_fact_overrides_old_section():
    corpus = sources("【成分】甲成分。\n临床试验结论未显示显著差异。")
    claims = literature.literal_candidates(corpus)
    assert [claim["claim_type"] for claim in claims] == ["ingredients", "efficacy"]
    assert "未显示显著差异" in claims[1]["text"]


def test_model_cannot_invent_source_quotes_or_claims():
    corpus = sources("【含量】每片含甲成分5mg。")
    valid = {
        "claim_type": "ingredients",
        "text": "甲成分5mg",
        "source_id": corpus[0]["source_id"],
        "source_text": "每片含甲成分5mg。",
    }
    results = literature.validated_model_candidates(
        [
            valid,
            {**valid, "source_id": "invented"},
            {**valid, "source_text": "含量99mg"},
            {**valid, "text": "可治疗所有疾病"},
            "bad",
            None,
        ],
        corpus,
    )
    assert len(results) == 1
    assert results[0]["text"] == "每片含甲成分5mg"


def test_model_keeps_previous_heading_and_entire_negative_sentence():
    corpus = sources(
        "【不适用人群】\n孕妇。\n【临床试验结论】仅限成年人，主要终点未达到统计学显著性。"
    )
    results = literature.validated_model_candidates(
        [
            {
                "claim_type": "audience",
                "text": "孕妇",
                "source_text": "孕妇",
                "source_id": corpus[0]["source_id"],
            },
            {
                "claim_type": "efficacy",
                "text": "统计学显著性",
                "source_text": "统计学显著性",
                "source_id": corpus[0]["source_id"],
            },
        ],
        corpus,
    )
    assert results[0]["text"] == "【不适用人群】孕妇"
    assert results[1]["text"] == "仅限成年人，主要终点未达到统计学显著性"


def test_corpus_identity_deduplicates_retrieval_and_keeps_distinct_documents():
    one = sources("【工艺】低温提取。")[0]
    result = literature.prepare_corpus([one, one, {**one, "doc_id": "different"}])
    assert len(result) == 2
    assert result[0]["source_id"] != result[1]["source_id"]


def test_model_batches_cover_entire_long_page_with_stable_identity():
    text = "".join(str(i % 10) for i in range(25000)) + "末页专利编号"
    corpus = sources(text, "【核心成分】乙成分。")
    batches = literature.model_batches(corpus)
    assert all(sum(len(item["text"]) for item in batch) <= 10000 for batch in batches)
    parts = [
        item
        for batch in batches
        for item in batch
        if item["source_id"] == corpus[0]["source_id"]
    ]
    assert len(parts) >= 4
    assert parts[0]["text"].startswith(text[:100])
    assert parts[-1]["text"].endswith("末页专利编号")
    rebuilt = parts[0]["text"] + "".join(part["text"][600:] for part in parts[1:])
    assert rebuilt == text


def test_focused_excerpt_contains_late_page_match():
    text = "早期无关材料。" * 300 + "【工艺】采用低温提取，温度不超过40℃。"
    assert "采用低温提取，温度不超过40℃" in literature.focused_excerpt(
        text, "采用低温提取，温度不超过40℃"
    )


def test_documents_are_no_longer_silently_limited_to_100_chunks(tmp_path):
    pages = [{"page_no": i, "text": f"第{i}页，核心成分乙。"} for i in range(1, 122)]
    chunks = PharmaTranslatorService(tmp_path)._chunk_literature_pages(pages)
    assert len(chunks) == 121
    assert chunks[-1]["page_no"] == 121
    assert chunks[-1]["chunk_id"] == "c121"


def test_footnotes_keep_all_claims_and_distinct_document_locators():
    citation = {
        "source_label": "研究报告",
        "source_channel": "knowledge_base",
        "doc_id": "doc-1",
        "kb_id": "kb-1",
        "chunk_id": "chunk-1",
        "excerpt": "完整原文",
        "citation_id": "cite-1",
    }
    claims = [
        {"claim_id": "a", "claim_no": "F01", "citations": [citation]},
        {
            "claim_id": "b",
            "claim_no": "F02",
            "citations": [{**citation, "citation_id": "cite-2"}],
        },
        {
            "claim_id": "c",
            "claim_no": "F03",
            "citations": [{**citation, "doc_id": "doc-2"}],
        },
    ]
    notes = PharmaTranslatorService._content_footnotes(claims)
    assert len(notes) == 2
    assert notes[0]["claim_ids"] == ["a", "b"]
    assert notes[0]["claim_nos"] == ["F01", "F02"]
    assert notes[0]["citation_ids"] == ["cite-1", "cite-2"]
    assert notes[0]["excerpts"] == ["完整原文"]
    assert "切片 chunk-1" in notes[0]["text"] and "知识库 kb-1" in notes[0]["text"]


@pytest.mark.asyncio
async def test_extraction_model_is_grounded_and_rerun_is_idempotent(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    corpus = sources("该产品的特色记录为配伍甲乙两种原料。")
    calls = []

    async def text_chat(**kwargs):
        payload = __import__("json").loads(kwargs["prompt"])
        calls.append(payload)
        return SimpleNamespace(
            completion_text=__import__("json").dumps(
                {
                    "claims": [
                        {
                            "claim_type": "ingredients",
                            "text": "配伍甲乙两种原料",
                            "source_id": payload["sources"][0]["source_id"],
                            "source_text": "该产品的特色记录为配伍甲乙两种原料。",
                        },
                        {
                            "claim_type": "endorsement",
                            "text": "荣获最高奖项",
                            "source_id": "fake",
                            "source_text": "荣获最高奖项",
                        },
                    ]
                },
                ensure_ascii=False,
            )
        )

    data = {"product_name": "测试产品", "product_type": "OTC"}
    claims = []
    provider = SimpleNamespace(text_chat=text_chat)
    await service._extract_literature_candidates(data, claims, corpus, provider)
    initial = [(claim["claim_id"], claim["text"]) for claim in claims]
    await service._extract_literature_candidates(data, claims, corpus, provider)
    assert [(claim["claim_id"], claim["text"]) for claim in claims] == initial
    assert len(claims) == 1
    assert claims[0]["product_name"] == "测试产品"
    assert claims[0]["source_channel"] == "uploaded"
    assert claims[0]["source_id"] == corpus[0]["source_id"]
    assert "文献记载" in claims[0]["triple_card"]["compliant_copy"]
    assert "sources" in calls[0]


@pytest.mark.asyncio
async def test_legacy_long_upload_is_reindexed_from_original_file(
    tmp_path, monkeypatch
):
    service = PharmaTranslatorService(tmp_path)
    directory = tmp_path / "literature"
    directory.mkdir()
    (directory / "original.txt").write_text("原始产品档案")
    pages = [
        {"page_no": number, "text": f"核心成分乙，第{number}页。"}
        for number in range(1, 122)
    ]

    async def read_pages(filename, content):
        assert filename == "原始产品档案.txt"
        assert content.decode() == "原始产品档案"
        return pages

    monkeypatch.setattr(service, "_literature_document_pages", read_pages)
    document = {
        "filename": "原始产品档案.txt",
        "stored_filename": "original.txt",
        "doc_id": "unchanged-id",
        "chunks": [{"text": "旧片段"}] * 100,
    }
    data = {"literature": {"documents": [document]}}
    assert await service._refresh_literature_indexes(tmp_path, data) == ""
    assert document["doc_id"] == "unchanged-id"
    assert document["index_version"] == 2
    assert document["chunk_count"] == 121
    assert document["chunks"][-1]["page_no"] == 121


@pytest.mark.asyncio
async def test_missing_legacy_original_is_explicitly_reported(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = {
        "literature": {
            "documents": [
                {
                    "filename": "旧资料.txt",
                    "stored_filename": "missing.txt",
                    "chunks": [{}] * 100,
                }
            ]
        }
    }
    notice = await service._refresh_literature_indexes(tmp_path, data)
    assert "仅分析已保存片段" in notice
    assert len(data["literature"]["documents"][0]["chunks"]) == 100


def test_new_heading_controls_category_and_old_heading_is_not_misapplied():
    corpus = sources(
        "【临床试验结论】该临床试验仅纳入成年及老年志愿者，未显示显著差异。\n【成分】甲。\n孕妇慎用。"
    )
    claims = literature.literal_candidates(corpus)
    efficacy = next(claim for claim in claims if "志愿者" in claim["text"])
    assert efficacy["claim_type"] == "efficacy"
    audience = next(claim for claim in claims if "孕妇" in claim["text"])
    assert audience["text"] == "孕妇慎用"


def test_unqualified_population_names_do_not_imply_applicability():
    assert literature.literal_candidates(sources("孕妇。\n老年患者。")) == []


@pytest.mark.parametrize(
    "text,source_field",
    [
        ("【禁忌】孕妇禁用", "audience"),
        ("【慎用】过敏体质者慎用", "audience"),
        ("儿童不适用", "contraindications"),
    ],
)
def test_restrictive_population_claim_cannot_be_accepted_as_applicable_audience(
    tmp_path, text, source_field
):
    service = PharmaTranslatorService(tmp_path)
    claim = {
        "claim_id": "claim-audience-1",
        "claim_no": "F01",
        "claim_type": "audience",
        "text": text,
        "source_field": source_field,
        "evidence_level": "strong",
        "citations": [
            {"source_channel": "leaflet", "excerpt": text},
            {"source_channel": "uploaded", "excerpt": text},
        ],
    }

    rejected = service._normalize_literature_reviews(
        [claim], [{"claim_id": claim["claim_id"], "accepted": False}]
    )
    assert rejected[0]["accepted"] is False
    assert rejected[0]["restrictive_audience"] is True
    assert "不作为适用人群" in rejected[0]["claim_type_label"]

    with pytest.raises(PharmaTranslatorError, match="不能作为适用人群卖点"):
        service._normalize_literature_reviews(
            [claim], [{"claim_id": claim["claim_id"], "accepted": True}]
        )


def test_unheaded_clinical_conclusion_keeps_study_population():
    claims = literature.literal_candidates(
        sources("临床试验纳入老年志愿者，研究结果未显示显著差异。")
    )
    assert len(claims) == 1
    assert claims[0]["claim_type"] == "efficacy"
    assert "纳入老年志愿者" in claims[0]["text"]
    assert "未显示显著差异" in claims[0]["text"]


@pytest.mark.asyncio
async def test_multiple_model_batches_are_validated_in_one_pass(tmp_path, monkeypatch):
    service = PharmaTranslatorService(tmp_path)
    corpus = sources("无关文字" * 7000 + "\n【工艺】采用低温提取。")
    validated = literature.validated_model_candidates
    validations = []
    requests = []

    def validate(items, entries):
        validations.append(len(entries))
        return validated(items, entries)

    async def text_chat(**kwargs):
        requests.append(kwargs["prompt"])
        return SimpleNamespace(completion_text='{"claims":[]}')

    monkeypatch.setattr(literature, "validated_model_candidates", validate)
    claims = []
    await service._extract_literature_candidates(
        {"product_name": "测试产品"},
        claims,
        corpus,
        SimpleNamespace(text_chat=text_chat),
    )
    assert len(requests) >= 3
    assert validations == [1]
    assert any("低温提取" in claim["text"] for claim in claims)


def _study(name, text, **kwargs):
    return sources(
        text, doc_id=name, source_label=name + ".txt", source_kind="clinical", **kwargs
    )[0]


def _grade(service, corpus, fact="改善症状"):
    claim = {
        "claim_id": "c",
        "claim_no": "F01",
        "claim_type": "efficacy",
        "text": fact,
        "source_channel": "uploaded",
        "triple_card": {},
    }
    service._match_literature_claim(claim, corpus)
    return claim


def test_document_count_and_threshold_across_channels_and_pages(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    original = _study("A", "随机对照研究：改善症状。PMID:12345678")
    pages = [{**original, "page_no": p, "chunk_id": f"c{p}"} for p in [15, 5, 6, 16, 6]]
    mirror = _study(
        "B",
        "临床试验：改善症状。",
        source_channel="knowledge_base",
        url="https://pubmed.ncbi.nlm.nih.gov/12345678/",
    )
    weak = _grade(service, [*pages, mirror])
    assert weak["evidence_level"] == "weak"
    assert weak["evidence_summary"] == {"verified_primary": 1, "documents": 1}
    assert weak["source_coverage"]["uploaded"]["hit_count"] == 1
    assert weak["source_coverage"]["uploaded"]["labels"] == ["A.txt P5/P6/P15/P16"]
    assert len(weak["citations"]) == 1
    notes = service._content_footnotes([weak])
    assert len(notes) == 1 and "第5、6、15、16页" in notes[0]["text"]
    assert "c16" in notes[0]["text"]
    with pytest.raises(PharmaTranslatorError, match="至少 2 条"):
        service._normalize_literature_reviews(
            [weak],
            [
                {
                    **weak,
                    "citations": [{}, {}],
                    "adjust_reason": "test",
                    "evidence_level": "strong",
                    "accepted": True,
                }
            ],
        )
    second = _study("C", "临床研究：改善症状。DOI:10.1234/test.2")
    strong = _grade(service, [*pages, mirror, second])
    assert strong["evidence_level"] == "strong"
    assert len({c["reference_id"] for c in strong["citations"]}) == 2
    assert strong["evidence_summary"]["verified_primary"] == 2
    third = _study("D", "临床研究：改善症状。PMID:12345679")
    assert _grade(service, [original, second, third])["evidence_level"] == "strong"


@pytest.mark.parametrize(
    "prefix",
    ["体外研究", "小鼠实验", "系统综述", "Meta分析", "指南", "专家共识", "动物实验"],
)
def test_grade_counts_independent_sources_without_primary_requirement(tmp_path, prefix):
    service = PharmaTranslatorService(tmp_path)
    studies = [
        _study(str(i), f"{prefix} 临床试验：改善症状。PMID:1234567{i}")
        for i in range(2)
    ]
    assert _grade(service, studies[:1])["evidence_level"] == "weak"
    claim = _grade(service, studies)
    assert claim["evidence_level"] == "strong"
    assert claim["evidence_summary"]["verified_primary"] == 0


def test_independent_sources_count_without_urls_and_context_hits_are_excluded(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    docs = [
        _study("lit-11111111", "临床试验：改善症状。"),
        _study("lit-22222222", "临床试验：改善症状。", url="javascript:alert(1)"),
    ]
    assert _grade(service, docs)["evidence_level"] == "strong"
    claim = _grade(service, docs[:1])
    assert claim["evidence_level"] == "weak"
    assert not claim["evidence_summary"]["verified_primary"]
    assert (
        service._normalize_claim_reviews(
            [{**claim, "source_type": "document_extracted"}],
            [{"claim_id": "c", "evidence_level": "strong", "medical_confirmed": True}],
        )[0]["evidence_level"]
        == "weak"
    )
    for corpus in [
        [],
        [_study("x", "临床试验未证实改善症状。PMID:12345678")],
        [_study("x", "一段无关原文")],
    ]:
        red = _grade(service, corpus)
        assert red["evidence_level"] == "none"
        assert not service._content_footnotes([red])
        with pytest.raises(PharmaTranslatorError):
            service._normalize_literature_reviews([red], [{**red, "accepted": True}])
    assert (
        service._literature_evidence_level(
            {
                "source_label": "来源",
                "page_no": 1,
                "citations": [{"context_only": True, "excerpt": "标题"}],
            }
        )
        == "none"
    )


def test_duplicate_uploads_and_repeated_claims_keep_distinct_doses_and_negations(
    tmp_path,
):
    svc = PharmaTranslatorService(tmp_path)
    documents = [
        {
            "filename": f"RCT副本{i}.txt",
            "doc_id": str(i),
            "doc_kind": "clinical",
            "chunks": [
                {"text": "临床试验结果：改善症状。", "page_no": 1, "chunk_id": "c1"}
            ],
        }
        for i in range(2)
    ]
    entries = svc._literature_corpus({"literature": {"documents": documents}})
    assert _grade(svc, entries)["evidence_summary"]["documents"] == 1
    texts = [
        "成人使用 5mg。",
        "成人使用5mg",
        "成人使用15mg",
        "儿童使用5mg",
        "成人不使用5mg",
        "成人使用0.5mg",
    ]
    claims = [
        {"claim_no": f"F{i:02}", "text": t, "citations": [{"citation_id": str(i)}]}
        for i, t in enumerate(texts, 1)
    ]
    literature.deduplicate_claims(claims)
    assert len(claims) == 5 and len(claims[0]["citations"]) == 2
    assert literature.contradicts("适用孕妇", "不适用孕妇")
    assert literature.contradicts("5mg", "每片15mg")


def test_signed_literature_does_not_change_on_read(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    data = {
        "workflow": {"current_step": 3},
        "literature": {"matched_at": "v1"},
        "literature_signoff": {"signed_at": "prior"},
        "literature_claims": [
            {"claim_no": "F01", "text": "历史卖点", "evidence_level": "strong"}
        ],
    }
    before = json.dumps(data)
    service._upgrade_literature_grades(data)
    assert json.dumps(data) == before


@pytest.mark.parametrize(
    "legacy",
    [
        "三元组推理完成 6/31 批，剩余 25 批。模型响应超时",
        "三元组推理完成 6/31 批；剩余 25 批；模型服务响应超时，请重试",
        "三元组推理未完成：超时；已有维度未修改。",
        "三元组推理得到 11 条（仅提示，不改变证据等级）",
        "上次输入超过模型上限，可用已有引用分批重试三元组推理\n复用已匹配的引用，仅调用模型处理未完成的批次。保留卖点勾选和复核内容。",
    ],
)
def test_legacy_match_keeps_only_source_and_review_notices(tmp_path, legacy):
    service = PharmaTranslatorService(tmp_path)
    stats = "PubMed 补证检索 8 条卖点，获得 14 篇摘要"
    review = "已按同 SKU 历史验证记录预填 1 条可用结论，仍需重新签字确认"
    notice = f"{stats}；CNKI 仅使用已上传的文献；{legacy}；{review}"
    state = {
        "tier": "deep",
        "matched_at": "v1",
        "tier_notice": notice + "\n" + notice,
        "knowledge_graph": [{"claim_no": "F01"}],
        "triple_progress": {"pending": ["batch"], "notice": legacy},
        "can_retry_triples": True,
    }
    data = {"literature": state, "literature_claims": []}
    original = json.dumps(data)
    assert service._public_project(data)["literature"] == {
        "tier": "standard",
        "matched_at": "v1",
        "tier_notice": f"{stats}；{review}",
        "documents": [],
    }
    assert json.dumps(data) == original
    assert (
        literature.source_notice("PubMed 补证失败：模型响应超时")
        == "PubMed 补证失败：模型响应超时"
    )


@pytest.mark.parametrize(
    ("channel", "kind"),
    [
        ("uploaded", "other"),
        ("uploaded", "cnki"),
        ("uploaded", "wanfang"),
        ("uploaded", "pharmacopoeia"),
        ("uploaded", "testing"),
        ("knowledge_base", "other"),
        ("pubmed", "clinical"),
    ],
)
def test_all_channels_combine_with_leaflet_without_counting_product_number_as_document(
    tmp_path, channel, kind
):
    service = PharmaTranslatorService(tmp_path)
    leaflet = sources(
        "批准文号：国药准字Z12345678。改善症状。",
        source_channel="leaflet",
        source_kind="leaflet",
        doc_id="leaf",
        source_label="说明书",
    )[0]
    other = sources(
        "国药准字Z12345678。研究结果：改善症状。",
        source_channel=channel,
        source_kind=kind,
        doc_id="doc",
        source_label="研究",
    )[0]
    assert _grade(service, [other])["evidence_level"] == "weak"
    combined = _grade(service, [leaflet, other])
    assert combined["evidence_summary"]["documents"] == 2
    assert combined["evidence_level"] == "strong"


def test_full_evidence_count_is_traceable_and_reuploaded_leaflet_counted_once(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    page = {"page_no": 1, "text": "功能主治：改善症状。"}
    data = {
        "project_id": "p",
        "pages": [page],
        "literature": {
            "documents": [{"filename": "副本.txt", "doc_id": "other", "chunks": [page]}]
        },
    }
    corpus = service._literature_corpus(data)
    assert _grade(service, corpus)["evidence_level"] == "weak"
    claim = _grade(
        service, corpus + [_study(str(i), f"研究{i}：改善症状。") for i in range(5)]
    )
    assert claim["evidence_summary"]["documents"] == len(claim["citations"]) == 6


@pytest.mark.parametrize(
    ("fact", "conflict"),
    [
        ("成人使用，剂量5mg", "成人使用，剂量15mg"),
        ("成人使用，剂量0.5mg", "成人使用，剂量05mg"),
        ("适用于孕妇，外用", "孕妇禁用，外用"),
    ],
)
def test_conflicting_partial_match_cannot_upgrade_grade(tmp_path, fact, conflict):
    claim = _grade(
        PharmaTranslatorService(tmp_path),
        [_study("yes", fact), _study("no", conflict)],
        fact,
    )
    assert claim["evidence_level"] == "weak"
    assert claim["citations"][0]["doc_id"] == "yes"


def test_unfinished_v2_upgrade_keeps_review(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    claim = _grade(
        service,
        [
            _study("one", "改善症状。"),
            _study("two", "改善症状。PMID:12345678 临床试验"),
        ],
    )
    claim.update(
        evidence_level="weak",
        accepted=False,
        prior_review={"accepted": False, "comment": "保留"},
    )
    claim["citations"].reverse()
    state = {
        "matched_at": "v2",
        "evidence_version": 2,
        "tier": "deep",
        "triple_progress": {"pending": ["old"]},
    }
    data = {
        "product_name": "产品",
        "workflow": {"current_step": 3},
        "literature": state,
        "literature_claims": [claim],
    }
    service._upgrade_literature_grades(data)
    assert claim["evidence_level"] == "strong"
    assert not claim["accepted"] and claim["prior_review"]["comment"] == "保留"
    assert state["evidence_version"] == 4
    assert len(claim["citations"]) == 2
    claim.update(
        adjusted_by_human=True, evidence_level="weak", adjust_reason="范围待核实"
    )
    state["evidence_version"] = 2
    service._upgrade_literature_grades(data)
    assert claim["evidence_level"] == "weak" and claim["adjust_reason"] == "范围待核实"


@pytest.mark.parametrize(
    ("configured", "expected"),
    [("120", 120), (75, 75), (30, 30), (900, 120), (None, 45), (0, 45), ("bad", 45)],
)
def test_literature_batch_uses_bounded_provider_timeout(configured, expected):
    provider = SimpleNamespace(provider_config={"timeout": configured})
    assert PharmaTranslatorService._literature_batch_timeout(provider) == expected


@pytest.mark.asyncio
async def test_extract_splits_overflow_and_retains_all_original_sources(tmp_path):
    service = PharmaTranslatorService(tmp_path)
    corpus = sources("【核心成分】含成分甲。", "【功能主治】改善症状。")
    visited = []

    async def fake_chat(prompt, **kwargs):
        batch = json.loads(prompt)["sources"]
        if len(batch) > 1:
            raise ValueError("maximum context length exceeded")
        visited.append(batch[0]["source_id"])
        return SimpleNamespace(completion_text='{"claims":[]}')

    claims = []
    notice = await service._extract_literature_candidates(
        {}, claims, corpus, SimpleNamespace(text_chat=fake_chat)
    )
    assert visited == [entry["source_id"] for entry in corpus]
    assert "未完成" not in notice
    assert {c["claim_type"] for c in claims} == {"ingredients", "efficacy"}


@pytest.mark.asyncio
async def test_oversized_review_batches_split_without_retrying_successful_claims():
    attempts = []

    async def review(batch):
        attempts.append(len(batch))
        if len(batch) > 1:
            raise PharmaTranslatorError("模型输入超过上限")
        return {batch[0]["claim_no"]: "validated"}

    results = await PharmaTranslatorService._run_literature_batches(
        [[{"claim_no": "F01"}, {"claim_no": "F02"}]], review
    )
    assert attempts == [2, 1, 1]
    assert results == [{"F01": "validated", "F02": "validated"}]


def test_numbered_claims_and_formula_details_consolidated_without_changing_doses():
    texts = [
        "不添加成分甲",
        "3 不添加成分甲",
        "【成份】不添加成分甲。",
        "含成分甲0.5mg",
        "含成分乙5mg",
        "含成分甲0.5mg，含成分乙5mg",
        "含成分甲0.5mg，含成分乙15mg",
        "孕妇禁用",
        "孕妇慎用",
        "1岁以上适用",
        "2岁以上适用",
        "适用于儿童",
        "不适用于儿童",
        "0.5mg",
        "5mg",
        "1.2克",
        "12克",
    ]
    claims = [
        {"claim_no": f"F{i}", "claim_type": "ingredients", "text": text}
        for i, text in enumerate(texts)
    ]
    links = literature.deduplicate_claims(claims)
    assert links == {"F1": ["F0"], "F2": ["F0"], "F5": ["F3", "F4"]}
    assert len(claims) == len(texts) - 3
    assert not literature.deduplicate_claims(claims)
    assert literature.claim_key("【禁忌】1. 孕妇禁用") == literature.claim_key(
        "【禁忌】孕妇禁用"
    )
    assert literature.claim_key("【禁忌】儿童") != literature.claim_key(
        "【适用人群】儿童"
    )


def test_legacy_view_merges_sources_without_exposing_retired_graph(tmp_path):
    svc = PharmaTranslatorService(tmp_path)
    a = _grade(svc, [_study("one", "改善症状。")])
    b = _grade(svc, [_study("two", "改善症状。")])
    a.update(claim_id="a", claim_no="F01", text="1. 改善症状", accepted=True)
    b.update(claim_id="b", claim_no="F02", accepted=True)
    b["citations"][0]["citation_id"] = "cite-b"
    graph = [
        {
            "claim_no": "F02",
            "ingredient": "成分甲",
            "target": "靶点",
            "indication": "用途",
            "basis_citation_ids": ["cite-b"],
        }
    ]
    data = {
        "workflow": {"current_step": 3},
        "literature_claims": [a, b],
        "literature": {
            "matched_at": "old",
            "tier": "deep",
            "triple_progress": {"pending": ["old-id"]},
            "knowledge_graph": graph,
        },
    }
    original = json.dumps(data)
    view = svc._public_project(data)
    assert json.dumps(data) == original
    assert "triple_progress" not in view["literature"]
    assert "knowledge_graph" not in view["literature"]
    assert len(view["literature_claims"]) == 1
    claim = view["literature_claims"][0]
    assert claim["text"] == "改善症状" and claim["evidence_level"] == "strong"
    assert len(claim["citations"]) == claim["evidence_summary"]["documents"] == 2
    data["literature_signoff"] = {"signed_at": "before"}
    assert len(svc._public_project(data)["literature_claims"]) == 2
