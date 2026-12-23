import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

const source = await readFile(
  new URL("../src/utils/pharmaLiterature.ts", import.meta.url),
  "utf8",
);
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText;
const { formatClaimsWithFootnotes, contentWithFootnotes, displayFootnotes, groupLiteratureClaims, leafletFootnotes, mergePageLabels } =
  await import(
    "data:text/javascript;base64," + Buffer.from(compiled).toString("base64")
  );

function citation(overrides = {}) {
  return {
    source_label: "产品文献",
    source_channel: "uploaded",
    source_kind: "other",
    doc_id: "doc-1",
    chunk_id: "c1",
    page_no: 2,
    excerpt: "真实原文",
    score: 1,
    ...overrides,
  };
}
function claim(type, number = 1, overrides = {}) {
  return {
    claim_id: "c" + number,
    claim_no: "F0" + number,
    claim_type: type,
    text: "原文卖点" + number,
    evidence_level: "weak",
    citations: [citation()],
    accepted: true,
    ...overrides,
  };
}

test("category groups keep review objects, order within groups and omit empty groups", () => {
  const rows = [
    claim("audience", 1), claim("efficacy", 2), claim("endorsement", 3),
    claim("ingredients", 4), claim("efficacy", 5),
  ];
  const groups = groupLiteratureClaims(rows);
  assert.deepEqual(groups.map((group) => group.type), ["ingredients", "efficacy", "audience", "endorsement"]);
  assert.deepEqual(groups.map((group) => group.items.map((row) => row.claim_no)), [["F04"], ["F02", "F05"], ["F01"], ["F03"]]);
  groups[1].items[0].accepted = false;
  assert.equal(rows[1].accepted, false);
  assert.deepEqual(groupLiteratureClaims(rows.slice(0, 1)).map((group) => group.type), ["audience"]);
  assert.deepEqual(groupLiteratureClaims([]), []);
});

test("legacy leaflet footnotes require an exact page excerpt and never change the review", () => {
  const record = claim("endorsement", 1, {
    source_type: "document_extracted", source_text: "【批准文号】原文", page_no: 1,
    evidence_summary: { documents: 1 }, citations: [],
  });
  const project = {
    filename: "企业说明书.pdf",
    pages: [{ page_no: 1, text: record.source_text + "。" }],
    literature_claims: [record],
  };
  const notes = leafletFootnotes(project).get(record.claim_id);
  assert.equal(notes[0].excerpt, record.source_text);
  assert.match(formatClaimsWithFootnotes([{ ...record, citations: notes }]), /企业说明书.pdf，第1页/);
  assert.deepEqual(record.citations, []);
  for (const change of [
    { source_type: "manual_input" }, { source_channel: "uploaded" }, { evidence_level: "none" },
    { page_no: 2 }, { source_text: "不在说明书中" }, { citations: [citation()] },
  ]) {
    assert.equal(leafletFootnotes({ ...project, literature_claims: [{ ...record, ...change }] }).size, 0);
  }
});

test("four categories copy with inline references and a shared deduplicated footnote", () => {
  const claims = ["ingredients", "efficacy", "audience", "endorsement"].map(
    (type, index) => claim(type, index + 1),
  );
  const text = formatClaimsWithFootnotes(claims, "测试产品");
  assert.match(text, /测试产品 · 拟传播卖点清单/);
  for (const label of ["成分卖点", "功效卖点", "人群卖点", "批号"])
    assert.ok(text.includes(label));
  assert.match(text, /F01 原文卖点1\[1\]/);
  assert.match(text, /F04 原文卖点4\[1\]/);
  assert.equal(
    text.split("\n").filter((line) => line.startsWith("[1]")).length,
    1,
  );
  assert.match(text, /第2页/);
  assert.match(text, /切片 c1/);
  assert.match(text, /文档 doc-1/);
  assert.match(text, /医学部复核确认/);
});

test("same-named distinct documents and unknown-page chunks remain distinguishable", () => {
  const text = formatClaimsWithFootnotes([
    claim("ingredients", 1),
    claim("ingredients", 2, { citations: [citation({ doc_id: "doc-2" })] }),
    claim("audience", 3, {
      citations: [
        citation({ page_no: null, chunk_id: "chunk-b", kb_id: "kb-1" }),
      ],
    }),
  ]);
  assert.match(text, /F01 原文卖点1\[1\]/);
  assert.match(text, /F02 原文卖点2\[2\]/);
  assert.match(text, /F03 原文卖点3\[3\]/);
  assert.match(text, /切片 chunk-b/);
  assert.match(text, /知识库 kb-1/);
});

test("uncited and evidence-free claims cannot be copied as supported claims", () => {
  assert.equal(
    formatClaimsWithFootnotes([
      claim("efficacy", 1, { evidence_level: "none" }),
      claim("efficacy", 2, { citations: [] }),
      claim("efficacy", 3, { citations: [citation({ source_label: " " })] }),
    ]),
    "",
  );
});

test("copying content attaches claim links and traceable footnotes automatically", () => {
  const text = contentWithFootnotes(
    { body: "内容正文", claim_ids: ["c1", "c2"] },
    [claim("ingredients", 1), claim("audience", 2)],
  );
  assert.match(text, /^内容正文/);
  assert.match(text, /F01 原文卖点1\[1\]/);
  assert.match(text, /F02 原文卖点2\[1\]/);
  assert.match(text, /参考文献\n\[1\] 产品文献/);
});

test("unverified URLs are removed from the label and copy without renumbering sources", () => {
  const broken = "https://doi.org/10.1000/unavailable";
  const working = "https://pubmed.ncbi.nlm.nih.gov/1234/";
  const content = {
    body: "稿件",
    footnotes: [
      {index: 1, claim_no: "F09", text: "说明书，第1页"},
      {index: 2, claim_no: "F09", text: "文献，第3页，DOI:10.1000/unavailable，" + broken, url: broken},
      {index: 3, text: broken, url: broken},
      {index: 4, claim_no: "F09", text: "研究，" + working, url: working},
      {index: 5, text: "旧资料，https://old.invalid/dead"},
      {index: 6, text: "旧链接，javascript:void(0)", url: "javascript:void(0)"},
    ],
  };
  const before = JSON.stringify(content);
  const verified = new Set([working, "javascript:void(0)"]);
  const notes = displayFootnotes(content, verified);
  assert.deepEqual(notes.map(n => n.index), [1, 2, 4, 5, 6]);
  assert.deepEqual(notes.filter(n => n.url).map(n => n.url), [working]);
  assert.deepEqual(notes.map(n => n.text), ["说明书，第1页", "文献，第3页，DOI:10.1000/unavailable", "研究", "旧资料", "旧链接"]);
  const copied = contentWithFootnotes(content, [], verified);
  assert.match(copied, /F09\[1\]\[2\]\[4\]/);
  assert.equal(copied.split(working).length, 2);
  assert.doesNotMatch(copied, /doi\.org|javascript:|old\.invalid/);
  assert.doesNotMatch(contentWithFootnotes(content, []), /https?:/);
  assert.equal(JSON.stringify(content), before);
  assert.equal(contentWithFootnotes({
    body_with_footnotes: "历史正文\n\n参考文献：\n[1] 旧研究，" + broken,
    footnotes: [{text: "旧研究", url: broken}],
  }, []), "历史正文\n\n参考文献：\n[1] 旧研究");
});

test("legacy references never reintroduce an unverified link via the label or identifier", () => {
  const url = "https://doi.org/10.1234/missing";
  const draft = { body: "正文", claim_ids: ["c1"] };
  const copy = source_label => contentWithFootnotes(draft, [claim("efficacy", 1, {
    citations: [citation({source_label, reference_id: url, url})],
  })]);
  assert.equal(copy(url), "正文");
  const text = copy("来源甲，" + url);
  assert.match(text, /来源甲，第2页/);
  assert.doesNotMatch(text, /https?:/);
});

test("saved legacy footnotes and bodies remain copyable without active literature claims", () => {
  assert.match(
    contentWithFootnotes(
      { body: "旧正文", claim_ids: [], footnotes: [{ text: "旧文献，第3页" }] },
      [],
    ),
    /旧正文[\s\S]*\[1\] 旧文献，第3页/,
  );
  assert.equal(
    contentWithFootnotes(
      { body_with_footnotes: "保存的正文和脚注", claim_ids: [] },
      [],
    ),
    "保存的正文和脚注",
  );
  assert.equal(
    contentWithFootnotes({ body: "正文", claim_ids: [] }, []),
    "正文",
  );
});

test("invalid source links are not included in copied footnotes", () => {
  const text = formatClaimsWithFootnotes([
    claim("ingredients", 1, {
      citations: [citation({ url: "javascript:alert(1)" })],
    }),
  ]);
  assert.doesNotMatch(text, /javascript:/);
});

test("content copy does not reconstruct supported references from invalid citations", () => {
  const text = contentWithFootnotes(
    {
      body: "原正文",
      claim_ids: ["c1"],
      body_with_footnotes: "保存正文及历史脚注",
    },
    [claim("efficacy", 1, { citations: [citation({ source_label: "" })] })],
  );
  assert.equal(text, "保存正文及历史脚注");
});

test("saved content footnotes retain every claim even if active claims are incomplete", () => {
  const text = contentWithFootnotes(
    {
      body: "已生成的正文",
      claim_ids: ["c1", "c2"],
      footnotes: [
        { claim_nos: ["F01", "F02"], text: "共享文献，第4页" },
        { claim_nos: ["F02"], text: "补充文献，切片 kb-2" },
      ],
    },
    [claim("ingredients", 1)],
  );
  assert.match(text, /F01\[1\]/);
  assert.match(text, /F02\[1\]\[2\]/);
  assert.match(text, /\[1\] 共享文献，第4页/);
  assert.match(text, /\[2\] 补充文献，切片 kb-2/);
});

test("pre-merged and single page labels coalesce into one ordered document", () => {
  assert.deepEqual(
    mergePageLabels([
      "文献.pdf P5/P6/P15",
      "文献.pdf P5/P6/P15/P16",
      "文献.pdf P6",
      "说明书",
    ]),
    ["文献.pdf P5/P6/P15/P16", "说明书"],
  );
});

test("repeated facts share pages, chunks and one footnote without merging a different dose", () => {
  const copy = formatClaimsWithFootnotes([
    claim("ingredients", 1, { text: "每片 5mg。" }),
    claim("ingredients", 2, {
      text: "每片5mg",
      citations: [
        citation({
          page_no: 5,
          pages: [5, 6, 15, 16],
          chunk_id: "c2",
          chunk_ids: ["c2", "c3"],
        }),
      ],
    }),
    claim("ingredients", 3, { text: "每片15mg" }),
    claim("ingredients", 4, {
      text: "无依据",
      citations: [citation({ context_only: true })],
    }),
  ]);
  assert.match(copy, /F01 每片 5mg。\[1\]/);
  assert.doesNotMatch(copy, /F02|F04|\[2\]/);
  assert.match(copy, /F03 每片15mg\[1\]/);
  assert.match(copy, /第2、5、6、15、16页/);
  assert.match(copy, /切片 c1、c2、c3/);
});


test("numbering and heading variants share one claim and all source notes while preserving doses", () => {
  const copied = formatClaimsWithFootnotes([
    claim("ingredients", 1, {text:"含成分甲0.5mg"}),
    claim("ingredients", 2, {text:"【成分】1. 含成分甲 0.5mg。", citations:[citation({doc_id:"doc-2",source_label:"报告乙"})]}),
    claim("ingredients", 3, {text:"含成分甲5mg"}),
    claim("audience", 4, {text:"孕妇慎用"}),
    claim("audience", 5, {text:"孕妇禁用"}),
  ]);
  assert.equal(copied.split("\n").filter(line => line.startsWith("- ")).length, 4);
  assert.ok(copied.includes("F01 含成分甲0.5mg[1][2]"));
  assert.ok(copied.includes("F03 含成分甲5mg"));
  assert.ok(copied.includes("报告乙"));
});

test("claim numbering following a restriction heading does not duplicate the fact", () => {
  const copied = formatClaimsWithFootnotes([
    claim("audience", 1, {text:"【禁忌】1. 孕妇禁用"}),
    claim("audience", 2, {text:"【禁忌】孕妇禁用"}),
  ]);
  assert.equal(copied.split("\n").filter(line => line.startsWith("- ")).length, 1);
});
