import type {
  CompetitorGap, CompetitorItem, CompetitorPlatform, CompetitorState,
} from "@/api/pharmaTranslator";

// 评论编号和原帖、商品编号不同。只在同平台的对应类型中查找。
export function sourceContext(item: CompetitorItem, items: CompetitorItem[]) {
  const isReply = item.kind === "review" || item.kind === "comment";
  const parentKind = item.kind === "review" ? "product" : "post";
  const parent =
    isReply && item.parent_ref
      ? items.find(
          (row) =>
            row.platform === item.platform &&
            row.kind === parentKind &&
            row.ref_id === item.parent_ref,
        )
      : undefined;
  const related =
    (item.kind === "post" || item.kind === "product") && item.ref_id
      ? items.filter(
          (row) =>
            row.platform === item.platform &&
            row.kind === (item.kind === "product" ? "review" : "comment") &&
            row.parent_ref === item.ref_id,
        )
      : [];
  return { parent, related };
}

const platformHosts: Record<string, string[]> = {
  douyin: ["douyin.com", "iesdouyin.com"],
  xiaohongshu: ["xiaohongshu.com", "xhslink.com"],
  taobao: ["taobao.com", "tmall.com"],
  jd: ["jd.com", "3.cn"],
  zhihu: ["zhihu.com"],
};

export function platformSource(item: CompetitorItem, parent?: CompetitorItem) {
  const source = parent || item;
  const ref =
    source.kind === "review" || source.kind === "comment"
      ? source.parent_ref
      : source.ref_id;
  const raw = source.url?.trim() || "";
  let parsed: URL | undefined;
  try {
    const url = new URL(raw.startsWith("//") ? "https:" + raw : raw);
    const domains = platformHosts[source.platform];
    if (
      /^https?:$/.test(url.protocol) &&
      !url.username &&
      !url.password &&
      !url.port &&
      Array.isArray(domains) &&
      domains.some(
        (domain) =>
          url.hostname === domain || url.hostname.endsWith("." + domain),
      )
    )
      parsed = url;
  } catch {
    // 无外部地址的历史样本仍可在项目内查看。
  }

  // 使用源记录的内容编号，避免分享中转页、登录跳转和评论自身的编号。
  if (ref && /^\d{1,30}$/.test(ref)) {
    if (source.platform === "douyin") {
      const kind = parsed?.pathname.includes("/note/") ? "note" : "video";
      return "https://www.douyin.com/" + kind + "/" + ref;
    }
    if (source.platform === "jd") return "https://item.jd.com/" + ref + ".html";
    if (source.platform === "taobao") {
      const host =
        parsed?.hostname.endsWith(".tmall.com") ||
        parsed?.hostname === "tmall.com"
          ? "detail.tmall.com"
          : "item.taobao.com";
      return "https://" + host + "/item.htm?id=" + ref;
    }
  }
  if (
    !parsed ||
    /(^|\.)(?:login|passport|account)\./i.test(parsed.hostname) ||
    /\/(?:login|signin|passport)(?:[./]|$)/i.test(parsed.pathname)
  )
    return "";
  if (
    source.platform === "xiaohongshu" &&
    parsed.pathname.startsWith("/search_result")
  ) {
    // 旧样本可能仅有搜索页，缺少笔记分享参数时不拼接失效的详情链接。
    const keyword = parsed.searchParams.get("keyword")?.trim();
    return keyword
      ? "https://www.xiaohongshu.com/search_result?keyword=" +
          encodeURIComponent(keyword)
      : "";
  }
  if (parsed.hostname === "api.zhihu.com") {
    const match = parsed.pathname.match(
      /^\/(answers|articles|questions|zvideos|pins)\/(\d+)/,
    );
    if (!match) return "";
    const pages: Record<string, string> = {
      answers: "https://www.zhihu.com/answer/",
      articles: "https://zhuanlan.zhihu.com/p/",
      questions: "https://www.zhihu.com/question/",
      zvideos: "https://www.zhihu.com/zvideo/",
      pins: "https://www.zhihu.com/pin/",
    };
    return pages[match[1]] + match[2];
  }
  return parsed.href;
}

// 兼容历史来源字段，保留平台和采集方式。
export function displaySource(value?: string) {
  return (value || "")
    .replace(/\bjust(?:one(?:api)?|\s+api)\b\s*[·：:/]?\s*/gi, "")
    .replace(/\s+V\d+\b/gi, "")
    .trim();
}

export function scanNotices(warnings: string[] = []) {
  const summary = new Map<string, number>();
  for (const warning of warnings) {
    const message = displaySource(warning)
      .replace(/搜索「[^」]+」/g, "搜索")
      .replace(/商品数据采集失败，请稍后手动重试/g, "平台暂未返回数据")
      .replace(/无法连接\s*服务，请检查服务器网络/g, "采集服务连接中断");
    if (!message) continue;
    summary.set(message, (summary.get(message) || 0) + 1);
  }
  return [...summary].map(([message, count]) =>
    count > 1 ? message + "（" + count + " 次）" : message,
  );
}

const scanPlatforms = [
  ["douyin", "抖音"],
  ["xiaohongshu", "小红书"],
  ["taobao", "淘宝/天猫"],
  ["jd", "京东"],
] as const;

export type ScanRetry = { platform: CompetitorPlatform; count: number };

export function groupScanNotices(
  warnings?: string[],
  scan?: CompetitorState["scans"][number],
) {
  const notices = scanNotices(warnings);
  const remaining = new Set(notices);
  const groups: Array<{ title: string; details: string[]; retry?: ScanRetry }> = [];
  for (const [platform, label] of scanPlatforms) {
    const details = notices.filter((message) =>
      platform === "taobao" ? /^(淘宝|天猫)/.test(message) : message.startsWith(label),
    );
    if (!details.length) continue;
    details.forEach((message) => remaining.delete(message));
    const social = platform === "douyin" || platform === "xiaohongshu";
    const target = social ? scan?.social_count : scan?.ecommerce_count;
    const actual = scan?.keyword_counts
      ?.filter((row) => row.platform === platform)
      .reduce((sum, row) => sum + row.count, 0);
    const counted = scan?.mode === "justone" && scan.platforms.includes(platform)
      && target && actual != null;
    const status = [];
    if (counted) status.push(actual + " / " + target + (social ? " 条" : " 件"));
    if (details.some((message) => message.includes("已切换备用搜索")))
      status.push("已切换备用搜索");
    const missingDetails = details.some((message) => /详情|评论|销量|价格/.test(message));
    if (missingDetails) status.push("部分详情或反馈缺失");
    else if (details.some((message) => /搜索[（：]/.test(message) && !message.includes("备用搜索")))
      status.push("部分搜索未完成");
    // 社交补采会排除已保存帖子，电商则重新核对本批商品的报价、详情和评价。
    const count = counted && (actual < target || (!social && missingDetails))
      ? (social ? target - actual : target) : 0;
    groups.push({
      title: [label, ...status].join(" · "),
      details,
      retry: count > 0 ? { platform, count } : undefined,
    });
  }
  for (const message of remaining) groups.push({ title: message, details: [] });
  return groups;
}

// 保留模型排序作为同分时的优先顺序。仅预选，仍由用户确认。
export function prepareGapSelection(gaps: CompetitorGap[]) {
  if (!gaps.length) return;
  if (!gaps.some((gap) => gap.suggested_priority === "P0")) {
    const ranked = [...gaps].sort(
      (a, b) =>
        (b.item_ids?.length || 0) - (a.item_ids?.length || 0) ||
        (b.evidence_engagement || 0) - (a.evidence_engagement || 0),
    );
    ranked[0].suggested_priority = "P0";
  }
  if (gaps.some((gap) => gap.selected)) return;
  for (const gap of gaps) {
    gap.selected = true;
    gap.priority = gap.suggested_priority;
  }
}
