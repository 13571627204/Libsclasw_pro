import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";
import { parse, compileScript } from "vue/compiler-sfc";
import * as vue from "vue";
import { renderToString } from "vue/server-renderer";

const read = (file) =>
  readFile(new URL("../src/" + file, import.meta.url), "utf8");
const compile = (source) =>
  ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }).outputText;
const sources = {};
new Function("exports", compile(await read("utils/competitorSource.ts")))(
  sources,
);
const { platformSource, sourceContext } = sources;

test("按平台汇总采集过程，社交只补缺额，已恢复的备用搜索不触发补采", () => {
  const groups = sources.groupScanNotices([
    "淘宝/天猫搜索暂时不可用（301），已切换备用搜索。",
    "抖音实际采集 0 条，目标 100 条。",
    "抖音搜索：采集服务连接中断",
    "小红书实际采集 46 条，目标 100 条。",
    "小红书评论（5 次）：请求超时",
    "京东商品评论（4 次）：请求超时",
    "采集已到时限",
  ], {
    mode: "justone", platforms: ["douyin", "xiaohongshu", "taobao", "jd"],
    social_count: 100, ecommerce_count: 10,
    keyword_counts: [
      { platform: "xiaohongshu", count: 42 },
      { platform: "xiaohongshu", count: 4 },
      { platform: "taobao", count: 10 },
      { platform: "jd", count: 10 },
    ],
  });
  assert.equal(groups.length, 5);
  assert.match(groups[0].title, /抖音 · 0 \/ 100 条/);
  assert.equal(groups[0].details.length, 2);
  assert.deepEqual(groups[0].retry, { platform: "douyin", count: 100 });
  assert.deepEqual(groups[1].retry, { platform: "xiaohongshu", count: 54 });
  assert.match(groups[1].details[1], /5 次/);
  assert.match(groups[2].title, /已切换备用搜索/);
  assert.equal(groups[2].retry, undefined);
  assert.deepEqual(groups[3].retry, { platform: "jd", count: 10 });
  assert.equal(groups[4].title, "采集已到时限");
});
async function loadComponent(name) {
  const { descriptor } = parse(await read(`components/pharma/${name}.vue`));
  const component = {};
  const script = compileScript(descriptor, {
    id: name,
    inlineTemplate: true,
    templateOptions: {
      compilerOptions: { isCustomElement: (tag) => tag.startsWith("v-") },
    },
  });
  new Function("exports", "require", compile(script.content))(component, (name) => {
    if (name === "vue") return vue;
    if (name === "@/utils/competitorSource") return sources;
    throw new Error(name);
  });
  return component.default;
}
const sourceDialog = await loadComponent("CompetitorSourceDialog");
const render = (item, items = [item]) =>
  renderToString(
    vue.createSSRApp(sourceDialog, {
      item,
      items,
      platform: item.platform,
      kind: item.kind,
      collected: "2026-12-18",
    }),
  );

test("snapshots match replies to the right platform and content type, including legacy links", async () => {
  const post = {
    platform: "douyin",
    kind: "post",
    item_id: "c01",
    ref_id: "123",
    title: "对应帖子",
    url: "https://www.iesdouyin.com/share/video/123/",
  };
  const comment = {
    platform: "douyin",
    kind: "comment",
    item_id: "c02",
    parent_ref: "123",
    ref_id: "456",
    text: "历史评论",
    url: "https://www.douyin.com/video/456",
  };
  const items = [
    { ...post, platform: "xiaohongshu" },
    { ...post, kind: "product" },
    post,
    comment,
    { ...comment, platform: "xiaohongshu" },
    { ...comment, kind: "review" },
  ];
  assert.equal(sourceContext(comment, items).parent, post);
  assert.deepEqual(sourceContext(post, items).related, [comment]);
  assert.equal(
    platformSource(comment, post),
    "https://www.douyin.com/video/123",
  );
  assert.equal(platformSource(comment), "https://www.douyin.com/video/123");
  const html = await render(comment, items);
  assert.match(html, /对应帖子/);
  assert.match(html, /历史评论/);
  assert.match(html, /www\.douyin\.com\/video\/123/);
  assert.doesNotMatch(html, /video\/456/);
  assert.match(await render(post, items), /已采集评论（1）/);
});

test("product snapshots include the matched variant, price and collected reviews, without raw data", async () => {
  const product = {
    platform: "jd",
    kind: "product",
    item_id: "c01",
    ref_id: "123",
    title: "示例商品",
    price: 52.8,
    spec: "10g/支",
    detail_data: { irrelevant: "internal-fixture" },
  };
  const review = {
    platform: "jd",
    kind: "review",
    item_id: "c02",
    parent_ref: "123",
    text: "真实评价",
    ref_id: "987",
  };
  for (const row of [product, review]) {
    const html = await render(row, [product, review]);
    assert.match(html, /示例商品/);
    assert.match(html, /10g\/支/);
    assert.match(html, /¥52.80/);
    assert.match(html, /真实评价/);
    assert.match(html, /https:\/\/item\.jd\.com\/123\.html/);
    assert.doesNotMatch(html, /internal-fixture/);
  }
  assert.equal(
    platformSource({
      ...product,
      platform: "taobao",
      url: "//detail.tmall.com/item.htm?id=123&spm=x",
    }),
    "https://detail.tmall.com/item.htm?id=123",
  );
  assert.equal(
    platformSource({ ...product, platform: "taobao" }),
    "https://item.taobao.com/item.htm?id=123",
  );
});

test("preserve note links, identify search results and reject unsafe or login-only targets", async () => {
  const item = {
    platform: "xiaohongshu",
    kind: "post",
    text: "<b>快照内容</b>",
    item_id: "c01",
  };
  const note =
    "https://www.xiaohongshu.com/explore/abc?xsec_token=demo&xsec_source=pc_search";
  assert.equal(platformSource({ ...item, url: note }), note);
  const search = {
    ...item,
    url: "https://www.xiaohongshu.com/search_result?keyword=demo&redirect=x",
  };
  assert.equal(
    platformSource(search),
    "https://www.xiaohongshu.com/search_result?keyword=demo",
  );
  assert.match(await render(search), /在小红书搜索/);
  for (const url of [
    "",
    "https://login.xiaohongshu.com/",
    "javascript:alert(1)",
    "https://www.xiaohongshu.com.evil.test/",
    "https://user@www.xiaohongshu.com/",
    "https://www.xiaohongshu.com/login",
    "https://item.jd.com/123",
  ]) {
    assert.equal(platformSource({ ...item, url }), "");
  }
  const html = await render(item);
  assert.match(html, /&lt;b&gt;快照内容/);
  assert.doesNotMatch(html, /href=|打开平台原页/);
});

test("completed scans can open both tables and all report references without running another scan", async () => {
  const page = await read("views/PharmaTranslatorPage.vue");
  for (const pageName of ["competitorSocialPage", "competitorEcommercePage"]) {
    assert.match(
      page,
      new RegExp('v-model="' + pageName + '"\\s+data-view-allowed'),
    );
  }
  const buttons =
    page.match(/<button\b[^>]*@click="competitorPreviewId = [^"]+"[^>]*>/g) ||
    [];
  assert.ok(buttons.length >= 6); // Tables and retained competitor-report source links.
  for (const button of buttons) assert.match(button, /data-view-allowed/);
  assert.match(
    page,
    /watch\(\[\(\) => project\.value\?\.project_id, activeStep\],[^]*?competitorPreviewId\.value = ""/,
  );
  assert.match(page, /!competitorPreviewId\.value && activeStep\.value === 4/);
});

test("全为 P1 时按样本量和互动量预选先行切口，保留原顺序", () => {
  const gaps = [
    { item_ids: ["a"], evidence_engagement: 100 },
    { item_ids: ["b", "c"], evidence_engagement: 2 },
    { item_ids: ["d", "e"], evidence_engagement: 5 },
  ].map(row => ({ ...row, suggested_priority: "P1", selected: false }));
  sources.prepareGapSelection(gaps);
  assert.deepEqual(gaps.map(g => g.priority), ["P1", "P1", "P0"]);
  assert.ok(gaps.every(g => g.selected));
});

test("保留模型 P0 和人工调整，兼容空列表及单条本地分析", () => {
  sources.prepareGapSelection([]);
  const gaps = [{ suggested_priority: "P0" }, { suggested_priority: "P1", item_ids: ["evidence"] }];
  sources.prepareGapSelection(gaps);
  assert.deepEqual(gaps.map(g => g.priority), ["P0", "P1"]);
  gaps[0].selected = false;
  gaps[1].priority = "P0";
  sources.prepareGapSelection(gaps);
  assert.equal(gaps[0].selected, false);
  assert.equal(gaps[1].priority, "P0");
  const local = [{ suggested_priority: "P1" }];
  sources.prepareGapSelection(local);
  assert.equal(local[0].priority, "P0");
  assert.equal(local[0].selected, true);
});
