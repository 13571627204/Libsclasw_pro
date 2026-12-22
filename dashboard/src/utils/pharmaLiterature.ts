import type {
  PharmaContent,
  PharmaLiteratureClaim,
  PharmaLiteratureCitation,
  PharmaProject,
} from "@/api/pharmaTranslator";

type ClaimReference = Pick<
  PharmaLiteratureClaim,
  "claim_id" | "claim_no" | "text" | "claim_type" | "citations"
>;
const categories = [
  ["ingredients", "成分卖点"],
  ["efficacy", "功效卖点"],
  ["audience", "人群卖点"],
  ["endorsement", "批号（批文、专利、奖项、权威推荐）"],
] as const;

export function groupLiteratureClaims(claims: PharmaLiteratureClaim[]) {
  return categories.map(([type, label]) => ({
    type,
    label,
    items: claims.filter((claim) => claim.claim_type === type),
  })).filter((group) => group.items.length > 0);
}

// 旧档案可能只在卖点上保留说明书原文和页码。只为展示与复制补齐可核验出处。
export function leafletFootnotes(project: Pick<PharmaProject, "literature_claims" | "pages" | "filename">) {
  const notes = new Map<string, PharmaLiteratureCitation[]>();
  const claims = project.literature_claims || [];
  const label = project.filename || "产品说明书";
  const leaflet = claims.flatMap((claim) => claim.citations || []).find(
    (cite) => cite.source_channel === "leaflet" && cite.source_label === label && cite.document_key,
  );
  for (const claim of claims) {
    const excerpt = claim.source_text?.trim();
    if (
      claim.citations?.length || claim.evidence_level !== "weak" ||
      claim.evidence_summary?.documents !== 1 || claim.source_type !== "document_extracted" ||
      (claim.source_channel && claim.source_channel !== "leaflet") ||
      !claim.page_no || !excerpt
    ) continue;
    const page = project.pages?.find((item) => item.page_no === claim.page_no);
    if (!page?.text?.includes(excerpt)) continue;
    notes.set(claim.claim_id, [{
      citation_id: "leaflet-" + claim.claim_id,
      document_key: leaflet?.document_key,
      source_channel: "leaflet",
      source_kind: "leaflet",
      source_label: label,
      page_no: claim.page_no,
      excerpt,
      score: 0,
    }]);
  }
  return notes;
}

export function mergePageLabels(labels: string[]) {
  const sources = new Map<string, Set<number>>();
  for (const label of labels) {
    const match = /^(.*?)\s+P(\d+(?:\/P\d+)*)$/.exec(label.trim());
    const name = match?.[1] || label.trim();
    if (!name) continue;
    const pages = sources.get(name) || new Set<number>();
    for (const page of match?.[2].split("/P") || []) pages.add(Number(page));
    sources.set(name, pages);
  }
  return Array.from(sources, ([name, pages]) => {
    const sorted = [...pages].sort((a, b) => a - b);
    return sorted.length ? name + " P" + sorted.join("/P") : name;
  });
}

function references(claims: ClaimReference[]) {
  const sources = new Map<
    string,
    {
      index: number;
      label: string;
      pages: Set<number>;
      chunks: Set<string>;
      details: Set<string>;
    }
  >();
  const byClaim = new Map<string, number[]>();
  for (const claim of claims) {
    const ids = new Set<number>();
    for (const citation of claim.citations || []) {
      const label = citation.source_label?.trim();
      if (!label) continue;
      const url = /^https?:\/\//i.test(citation.url || "") ? citation.url : "";
      const key =
        citation.document_key ||
        citation.reference_id ||
        url ||
        JSON.stringify([
          citation.source_channel,
          citation.kb_id || "",
          citation.doc_id || label,
        ]);
      const source = sources.get(key) || {
        index: sources.size + 1,
        label,
        pages: new Set<number>(),
        chunks: new Set<string>(),
        details: new Set<string>(),
      };
      sources.set(key, source);
      for (const page of [...(citation.pages || []), citation.page_no]) {
        if (page) source.pages.add(page);
      }
      for (const chunk of [...(citation.chunk_ids || []), citation.chunk_id]) {
        if (chunk) source.chunks.add(chunk);
      }
      if (citation.doc_id) source.details.add("文档 " + citation.doc_id);
      if (citation.kb_id) source.details.add("知识库 " + citation.kb_id);
      if (citation.reference_id && !label.includes(citation.reference_id))
        source.details.add(citation.reference_id);
      if (url) source.details.add(url);
      ids.add(source.index);
    }
    byClaim.set(claim.claim_id, [...ids]);
  }
  const notes = Array.from(sources.values(), (source) => {
    const pages = [...source.pages].sort((a, b) => a - b);
    const parts = [
      source.label,
      pages.length ? "第" + pages.join("、") + "页" : "",
      source.chunks.size ? "切片 " + [...source.chunks].join("、") : "",
      ...source.details,
    ];
    return "[" + source.index + "] " + parts.filter(Boolean).join("，");
  });
  return { notes, byClaim };
}

// 与文献匹配使用相同的排版去重规则。临床数字、范围和否定词必须保留。
export function literatureClaimKey(text: string) {
  const mark = /^\s*(?:[•●▪◆★]\s*|[\[(]\d{1,3}[\])]\s*|\d{1,2}[.、](?!\d)\s*|[一二三四五六七八九十]+、\s*|\d{1,2}\s+(?=不添加|不含|本品|用于|适用|本药|主要成|采用|禁用|含有|批准文号))/;
  let value = text.normalize("NFKC").trim().replace(mark, "")
    .replace(/^(?:【(?:核心成分|主要成[份分]|成[分份]|功能主治|适应[症证]|临床试验结论|批准文号)】|(?:核心成分|主要成[份分]|成[份分]|功能主治|适应[症证]|临床试验结论|批准文号)\s*:)\s*/, "");
  if (value.startsWith("【")) {
    const end = value.indexOf("】");
    value = end < 0
      ? "【" + value.slice(1).replace(mark, "")
      : "【" + value.slice(1, end).replace(mark, "") + "】" + value.slice(end + 1).replace(mark, "");
  }
  return value.replace(mark, "").toLowerCase().replace(/\s+/g, "")
    .replace(/(?<!\d)[,、;]|[,、;](?!\d)/g, "").replace(/[。;,.]+$/, "");
}

export function formatClaimsWithFootnotes(
  claims: PharmaLiteratureClaim[],
  productName = "",
) {
  const unique = new Map<string, PharmaLiteratureClaim>();
  for (const claim of claims) {
    if (
      claim.evidence_level === "none" ||
      !claim.citations?.some(
        (cite) => !cite.context_only && cite.source_label?.trim(),
      )
    )
      continue;
    const key = literatureClaimKey(claim.text);
    const existing = unique.get(key);
    if (existing) {
      existing.citations.push(...claim.citations);
      if (claim.evidence_level === "weak") existing.evidence_level = "weak";
    } else {
      unique.set(key, { ...claim, citations: [...claim.citations] });
    }
  }
  const cited = [...unique.values()];
  if (!cited.length) return "";
  const { notes, byClaim } = references(cited);
  const lines = [
    productName ? `${productName} · 拟传播卖点清单` : "拟传播卖点清单",
  ];
  for (const { label, items } of groupLiteratureClaims(cited)) {
    lines.push("", label);
    for (const claim of items) {
      const markers = (byClaim.get(claim.claim_id) || [])
        .map((index) => `[${index}]`)
        .join("");
      const level =
        claim.evidence_level === "weak" ? "弱证据，需弱化表述" : "强证据";
      lines.push(`- ${claim.claim_no} ${claim.text}${markers}（${level}）`);
    }
  }
  lines.push(
    "",
    "以上为拟传播事实，须按原文条件使用并经医学部复核确认。",
    "",
    "参考文献",
    ...notes,
  );
  return lines.join("\n");
}

export function contentWithFootnotes(
  content: PharmaContent,
  claims: PharmaLiteratureClaim[],
) {
  const body = content.body || content.content || "";
  // Saved references belong to the generated content, including legacy claims
  // which may no longer be present in the active project's matching results.
  const saved = (content.footnotes || []).filter((note) => note.text?.trim());
  if (body && saved.length) {
    const links = new Map<string, number[]>();
    const notes = saved.map((note, index) => {
      for (const number of note.claim_nos?.length
        ? note.claim_nos
        : [note.claim_no || ""]) {
        if (!number) continue;
        const indexes = links.get(number) || [];
        indexes.push(index + 1);
        links.set(number, indexes);
      }
      return "[" + (index + 1) + "] " + note.text;
    });
    const mapping = Array.from(
      links,
      ([number, indexes]) =>
        number + indexes.map((index) => "[" + index + "]").join(""),
    );
    return (
      body +
      (mapping.length ? "\n\n卖点引用\n" + mapping.join("\n") : "") +
      "\n\n参考文献\n" +
      notes.join("\n")
    );
  }
  const linked = claims.filter(
    (claim) =>
      (content.claim_ids || []).includes(claim.claim_id) &&
      claim.evidence_level !== "none" &&
      claim.citations?.some((citation) => citation.source_label?.trim()),
  );
  if (body && linked.length) {
    const { notes, byClaim } = references(linked);
    const links = linked.map(
      (claim) =>
        claim.claim_no +
        " " +
        claim.text +
        (byClaim.get(claim.claim_id) || [])
          .map((index) => "[" + index + "]")
          .join(""),
    );
    return (
      body +
      "\n\n卖点引用\n" +
      links.join("\n") +
      "\n\n参考文献\n" +
      notes.join("\n")
    );
  }
  return content.body_with_footnotes || body;
}
