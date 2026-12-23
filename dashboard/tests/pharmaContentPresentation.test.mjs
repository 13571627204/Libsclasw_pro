import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";
import ts from "typescript";
import { parse, compileScript } from "vue/compiler-sfc";
import * as vue from "vue";
import { renderToString } from "vue/server-renderer";

const pageSource = await readFile(
  new URL("../src/views/PharmaTranslatorPage.vue", import.meta.url), "utf8",
);
const page = parse(pageSource);
const source = ts.createSourceFile("page.ts", page.descriptor.scriptSetup.content,
  ts.ScriptTarget.Latest, true);
const declarations = new Map();
for (const statement of source.statements) {
  if (ts.isFunctionDeclaration(statement)) {
    declarations.set(statement.name.text, statement.getText(source));
  } else if (ts.isVariableStatement(statement)) {
    for (const declaration of statement.declarationList.declarations) {
      declarations.set(declaration.name.getText(source), `const ${declaration.getText(source)};`);
    }
  }
}
const compile = (text) => ts.transpileModule(text, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const content = (id, extra = {}) => ({
  content_id: id, platform: "小红书图文", channel: "小红书图文", claim_ids: [],
  status: "draft", compliance_label: "pass", title: `内容 ${id}`, body: `正文 ${id}`, ...extra,
});
function model(items = [], batch = {}) {
  const state = {
    computed: vue.computed, ref: vue.ref, nextTick: vue.nextTick,
    contents: vue.ref(items), allRisks: vue.ref(items.flatMap(row => (row.risks || []).map(risk => ({ ...risk, content_id: row.content_id })))),
    project: vue.ref({ content_batch: { channels: [], topic_matrix: [], ...batch }, approvals: {} }),
    topicDrafts: vue.ref({}),
    anchors: [], scrollToAnchor(id) { state.anchors.push(id); },
  };
  const names = ["copyBlocked", "copyRestriction", "contentRisks", "isReviewableRisk", "approvalDone", "contentBatch", "batchFullContents", "batchContentChannel",
    "selectedChannel", "visibleContents", "channelChoices", "channelRows", "channelStats", "batchProgress",
    "batchContentGroups", "collapsedChannels", "toggleChannel", "selectChannel", "selectGeneratedTopics",
    "anchorSlug", "batchGroupAnchor", "batchContentAnchor", "contentAnchor", "jumpToContent", "showFilteredDraft",
    "demoBlocks", "boldParts"];
  vm.createContext(state);
  vm.runInContext(compile(names.map((name) => declarations.get(name)).join("\n")) +
    `\nglobalThis.model = {${names.join(",")}};`, state);
  return { ...state, ...state.model };
}

function findNode(predicate, node = page.descriptor.template.ast) {
  if (predicate(node)) return node;
  for (const child of node.children || []) {
    const match = findNode(predicate, child);
    if (match) return match;
  }
}
const fullNode = findNode((node) => node.type === 1 && node.props.some((prop) =>
  prop.type === 7 && prop.name === "for" && prop.exp?.content === "group in batchContentGroups"));
const topicNode = findNode((node) => node.type === 1 && node.props.some((prop) =>
  prop.type === 6 && prop.name === "class" && prop.value?.content.includes("batch-topic-group")));
const renderProps = ["project", "complianceReport", "group", "contentBatch", "topicDrafts", "topicsEditable",
  "batchContentChannel", "selectChannel", "batchContentAnchor", "complianceLabelColor", "collapsedChannels",
  "toggleChannel", "reworkLoading", "jumpToContent", "footnotesByContent", "content",
  "batchContentGroups", "batchGroupAnchor", "copyRestriction", "contentRisks", "isReviewableRisk", "approvalDone",
  "copyContent", "backToBatch", "showFilteredDraft", "riskClass", "riskLevelLabel", "reviewDraft", "canReviewCompliance",
  "demoBlocks", "boldParts", "canRegenerateContentImages", "batchGenerating", "imageLoading",
  "imageUrls", "channelAspect", "aspectStyle", "generateContentImages", "openImagePreview",
  "scrollToAnchor", "contentAnchor", "contents", "channelChoices", "channelRows", "channelStats", "batchProgress",
  "selectedChannel", "visibleContents", "readOnly", "currentStep", "openRework"];
function componentFor(node) {
  const { descriptor } = parse(`<template>${node.loc.source}</template><script setup>defineProps(${JSON.stringify(renderProps)})</script>`);
  const script = compileScript(descriptor, {
    id: "content-presentation", inlineTemplate: true,
    templateOptions: { compilerOptions: { isCustomElement: (tag) => tag.startsWith("v-") } },
  });
  const output = {};
  new Function("exports", "require", compile(script.content))(output, () => vue);
  return output.default;
}
const fullComponent = componentFor(fullNode);
const topicComponent = componentFor(topicNode);
function propsFor(state, groups = state.batchContentGroups.value) {
  return {
    ...Object.fromEntries(renderProps.map((name) => [name, () => {}])),
    batchContentGroups: groups, collapsedChannels: state.collapsedChannels.value,
    batchGroupAnchor: state.batchGroupAnchor, contentBatch: state.contentBatch.value,
    approvalDone: state.approvalDone, copyRestriction: state.copyRestriction, contentRisks: state.contentRisks,
    isReviewableRisk: state.isReviewableRisk, footnotesByContent: new Map(),
    reviewDraft: () => ({ decision: "", note: "" }), canReviewCompliance: false,
    currentStep: 9, readOnly: false,
    batchContentChannel: state.batchContentChannel, batchContentAnchor: state.batchContentAnchor,
    demoBlocks: state.demoBlocks, boldParts: state.boldParts,
    canRegenerateContentImages: true, batchGenerating: false, imageLoading: "",
    imageUrls: { "image.png": "data:image/png;base64,test" },
    channelAspect: () => "3:4", aspectStyle: () => ({}), complianceLabelColor: () => "success",
    contentAnchor: (id) => `content-card-${id}`,
  };
}

test("complete content groups include each sample once and retain legacy samples without a batch role", () => {
  const items = [content("sample", { batch_role: "full", sample_no: 1 }),
    content("full", { batch_role: "full" }),
    content("legacy", { batch_role: "sample", sample_no: 2, channel: "", platform: "京东" }),
    content("unnamed", { sample_no: 3, channel: "", platform: "" }),
    content("reply", { batch_role: "comment_replies" }), content("draft")];
  const before = JSON.stringify(items);
  const state = model(items, { channels: ["小红书图文"] });
  assert.deepEqual(Array.from(state.batchFullContents.value, (row) => row.content_id),
    ["sample", "full", "legacy", "unnamed", "reply"]);
  const grouped = state.batchContentGroups.value.flatMap((group) => group.items);
  assert.equal(grouped.length, 5);
  assert.equal(new Set(grouped.map((row) => row.content_id)).size, 5);
  assert.deepEqual(Array.from(state.batchContentGroups.value, (group) => group.channel),
    ["小红书图文", "京东", "未标注平台"]);
  assert.equal(JSON.stringify(items), before);
});

test("topic selection uses topic group, gap and channel without a scene lookup", () => {
  const batch = { topic_matrix: [
    { group: "T1", gap_id: "G1", topics: [{ no: 1, channel: "小红书图文" }] },
    { group: "T2", gap_id: "G1", topics: [{ no: 2, channel: "京东" }] },
    { group: "T3", gap_id: "G2", topics: [{ no: 3, channel: "小红书图文" }] },
  ] };
  const state = model([], batch);
  const reset = () => { state.topicDrafts.value = { 1: { selected: false }, 2: { selected: false }, 3: { selected: false } }; };
  const selected = () => Object.entries(state.topicDrafts.value).filter(([, row]) => row.selected).map(([no]) => Number(no));
  reset();
  state.selectGeneratedTopics(content("one", { topic_group: "T2", gap_id: "G2" }));
  assert.deepEqual(selected(), [2]);
  reset();
  state.selectGeneratedTopics(content("two", { gap_id: "G1" }));
  assert.deepEqual(selected(), [1, 2]);
  reset();
  state.selectGeneratedTopics(content("three", { scene_no: "legacy" }));
  assert.deepEqual(selected(), [1, 3]);
  reset();
  state.selectGeneratedTopics();
  assert.deepEqual(selected(), [1, 2, 3]);
  assert.equal(Object.hasOwn(state, "scenes"), false);
});

test("topic groups render saved gap and theme labels with read-only historical numbering", async () => {
  const renderGroup = async (group) => renderToString(vue.createSSRApp(topicComponent, {
    contentBatch: { topic_matrix: [{ topics: [], ...group }] }, topicDrafts: {}, topicsEditable: false,
  }));
  assert.match(await renderGroup({ group: "T1", group_name: "内容缺口标题", theme: "主题备选" }), /内容缺口标题/);
  assert.doesNotMatch(await renderGroup({ group: "T1", group_name: "内容缺口标题", theme: "主题备选" }), /主题备选/);
  assert.match(await renderGroup({ group: "T1", theme: "主题备选" }), /主题备选/);
  assert.match(await renderGroup({ group: "T1" }), /T1/);
  assert.match(await renderGroup({ group: "old", group_name: "保留原分组名", scene_no: "S2" }), /S2 ·.*保留原分组名/);
});

test("platform clicks wait for rendering and scroll to the selected group or its review card", async () => {
  const state = model([
    content("note", { batch_role: "full" }),
    content("risk", { channel: "视频号", batch_role: "full", compliance_label: "blocked" }),
    content("reply", { channel: "评论区预埋", batch_role: "comment_replies" }),
  ], { channels: ["小红书图文", "视频号", "抖音短视频"] });
  const pending = state.selectChannel("小红书图文");
  assert.deepEqual(state.anchors, []);
  await pending;
  await state.selectChannel("视频号");
  await state.selectChannel("评论区预埋");
  assert.deepEqual(Array.from(state.batchContentGroups.value, row => row.channel), ["评论区预埋"]);
  await state.selectChannel("抖音短视频");
  assert.equal(state.visibleContents.value.length, 0);
  await state.selectChannel("");
  assert.equal(state.visibleContents.value.length, 3);
  assert.deepEqual(state.anchors, [
    "batch-platform-heading", "content-card-risk", "batch-platform-heading",
  ]);
  state.project.value.content_batch = null;
  await state.selectChannel("小红书图文");
  assert.equal(state.anchors.at(-1), "content-card-note");
  assert.ok(pageSource.includes('@click="selectChannel(option.channel)"'));
  assert.ok(pageSource.includes('id="batch-platform-heading"'));
  assert.ok(pageSource.includes(':id="batchGroupAnchor(group.channel)"'));
  assert.match(fullNode.loc.source, /:id="batchContentAnchor\(sample\.content_id\)"/);
});

test("platform toggles are independent, and summary navigation reopens only its target", async () => {
  const items = [
    content("note", { batch_role: "full" }),
    content("clip", { batch_role: "full", channel: "视频号" }),
  ];
  const state = model(items, { channels: ["小红书图文", "视频号"] });
  const render = async group => renderToString(vue.createSSRApp(fullComponent, propsFor(state, [group])));
  const [note, clip] = state.batchContentGroups.value;
  const panel = state.batchGroupAnchor(note.channel) + "-contents";
  const first = await render(note);
  assert.match(first, /aria-label="收起小红书图文内容" aria-expanded="true"/);
  assert.ok(first.includes('aria-controls="' + panel + '"') && first.includes('id="' + panel + '"'));
  state.toggleChannel("小红书图文");
  const collapsed = await render(note);
  assert.match(collapsed, /aria-label="展开小红书图文内容" aria-expanded="false"/);
  assert.match(collapsed, /display:none[^]*batch-content-note[^]*content-card-note/);
  assert.doesNotMatch(await render(clip), /display:none/);
  state.toggleChannel("视频号");
  await state.selectChannel("小红书图文");
  assert.deepEqual([...state.collapsedChannels.value], ["视频号"]);
  await state.selectChannel("");
  state.toggleChannel("视频号");
  assert.equal(state.collapsedChannels.value.size, 0);
  assert.equal(state.batchFullContents.value.length, 2);
  assert.equal(state.contents.value.length, 2);
});

test("each platform owns its review cards, including restricted drafts without a production plan", async () => {
  const state = model([
    content("note", {batch_role: "full", sample_no: 1}),
    content("rejected", {channel: "视频号", batch_role: "full", compliance_label: "blocked",
      risks: [{level: "block", message: "需删除", suggestion: "删除承诺"}]}),
    content("plain", {channel: "", platform: "抖音短视频"}),
    content("pending", {channel: "视频号", compliance_label: "caution", risks: [
      {level: "caution", risk_id: "r1", message: "谨慎", replacement: "替代用语", matched_text: "原句"},
    ]}),
  ], {channels: ["小红书图文", "视频号"]});
  const render = async () => renderToString(vue.createSSRApp(fullComponent, propsFor(state)));
  const html = await render();
  assert.equal((html.match(/class="content-list"/g) || []).length, 3);
  assert.equal((html.match(/class="content-card"/g) || []).length, 4);
  assert.match(html, /小红书图文 · 正文与合规详情（1 条）[^]*content-card-note[^]*视频号 · 正文与合规详情（2 条）[^]*content-card-rejected[^]*content-card-pending[^]*抖音短视频 · 正文与合规详情（1 条）[^]*content-card-plain/);
  assert.equal(html.split("正文 note").length - 1, 1);
  assert.doesNotMatch(html, /batch-content-(rejected|pending)|全部平台 · 正文与合规详情/);
  assert.match(html, /删除承诺[^]*替代用语[^]*合规批注/);
  assert.equal((html.match(/查看送审稿件（仅供复核）/g) || []).length, 2);
  assert.doesNotMatch(html, /<details[^>]* open/);
  assert.equal((html.match(/prepend-icon="mdi-content-copy" disabled/g) || []).length, 2);
  state.project.value.content_batch = null;
  const legacy = await render();
  assert.equal((legacy.match(/class="content-card"/g) || []).length, 4);
  assert.doesNotMatch(legacy, /回到批量规划|分平台返工|class="batch-sample"/);
  assert.ok(pageSource.includes('v-if="contentBatch || contents.length"'));
});

test("summary and filter log links open the right review even when the platform was collapsed", async () => {
  const state = model([
    content("red", {batch_role: "full"}),
    content("wechat", {channel: "视频号", compliance_label: "blocked"}),
  ]);
  state.toggleChannel("视频号");
  state.toggleChannel("小红书图文");
  const jumping = state.showFilteredDraft("wechat");
  assert.deepEqual(state.anchors, []);
  await jumping;
  assert.deepEqual([...state.collapsedChannels.value], ["小红书图文"]);
  assert.equal(state.anchors.at(-1), "content-card-wechat");
  assert.equal(state.selectedChannel.value, "");
  await state.jumpToContent("小红书图文");
  assert.equal(state.anchors.at(-1), state.batchGroupAnchor("小红书图文") + "-details");
  assert.equal(state.collapsedChannels.value.size, 0);
  await state.selectChannel("小红书图文");
  state.toggleChannel("视频号");
  await state.showFilteredDraft("wechat");
  assert.equal(state.selectedChannel.value, "视频号");
  assert.equal(state.anchors.at(-1), "content-card-wechat");
  assert.deepEqual(Array.from(state.visibleContents.value, item => item.content_id), ["wechat"]);
  assert.ok(pageSource.includes('@click="showFilteredDraft(row.item.content_id)"'));
});

test("the rendered review section reopens on a summary jump and reflects the existing sign-off", async () => {
  const state = model([
    content("full", {batch_role: "full"}),
    content("answer", {batch_role: "comment_replies", channel: "评论区预埋",
      body: "一条已审核回复", faq: [{q: "疑问", a: "一条已审核回复"}]}),
  ]);
  const render = async () => renderToString(vue.createSSRApp(fullComponent, propsFor(state)));
  state.toggleChannel("小红书图文");
  assert.match(await render(), /display:none[^]*content-card-full/);
  await state.showFilteredDraft("full");
  const opened = await render();
  assert.doesNotMatch(opened, /display:none/);
  assert.ok(opened.includes('id="' + state.anchors.at(-1) + '"'));
  assert.match(opened, /仍需合规部人工确认/);
  assert.equal(opened.split("一条已审核回复").length - 1, 1);
  state.project.value.approvals = {compliance: {approved:true}};
  const signed = await render();
  assert.doesNotMatch(signed, /仍需合规部人工确认/);
  assert.match(signed, /合规部已确认/);
  await state.selectChannel("评论区预埋");
  const filtered = await render();
  assert.match(filtered, /评论区预埋 · 正文与合规详情（1 条）/);
  assert.doesNotMatch(filtered, /content-card-full|小红书图文 · 正文与合规详情/);
});

test("only verified URLs provide an actionable link in footnotes", async () => {
  const notes = componentFor(findNode(node => node.type === 1 && node.props.some(prop =>
    prop.type === 6 && prop.name === "class" && prop.value?.content === "content-footnotes")));
  const html = await renderToString(vue.createSSRApp(notes, {
    content: content("draft"),
    footnotesByContent: new Map([["draft", [
      {index: 1, text: "说明书，第1页", url: ""},
      {index: 2, text: "研究，第2页", url: "https://doi.org/10.1000/paper"},
    ]]]),
  }));
  assert.equal(html.match(/核验/g)?.length, 1);
  assert.match(html, /说明书，第1页/);
  assert.ok(html.includes('href="https://doi.org/10.1000/paper"'));
});

test("both customer service buttons open the shared dialog with the uploaded image", async () => {
  const read = name => readFile(new URL("../src/" + name, import.meta.url), "utf8");
  const header = await read("layouts/full/vertical-header/VerticalHeader.vue");
  const service = await read("components/shared/CustomerServiceButton.vue");
  assert.ok(header.includes(`<CustomerServiceButton v-if="route.name === 'PharmaTranslator'" compact />`));
  assert.ok(pageSource.includes("<CustomerServiceButton />"));
  assert.ok(service.includes('v-bind="props"'));
  assert.ok(service.includes('<v-dialog v-model="open"'));
  assert.ok(service.includes('@click="open = false"'));
  assert.ok(service.includes('@/assets/customer-service-qr.jpg'));
  assert.ok(service.includes(':src="customerServiceQr" alt="客服二维码"'));
  const qr = await readFile(new URL("../src/assets/customer-service-qr.jpg", import.meta.url));
  assert.equal(qr.readUInt16BE(), 0xffd8);
});

test("full cards retain original body and images after removal of the sample index", async () => {
  const sample = content("legacy", { sample_no: 1, scene_no: "S2", body: "原始完整正文", assets: [],
    compliance_label: "pass",
    images: [{ filename: "image.png", index: 1, asset: "原始配图", prompt: "原始提示词" }] });
  const state = model([sample]);
  const props = propsFor(state);
  assert.doesNotMatch(pageSource, /示范内容索引|batch-demo-index|查看完整内容与配图|配图画幅为/);
  assert.match(pageSource, /displayStepNo\(9\) }}\.2<\/span>\s*分平台内容[^]*?@click="generateAllImages"/);
  const fullHtml = await renderToString(vue.createSSRApp(fullComponent, props));
  assert.equal(fullHtml.split("原始完整正文").length - 1, 1);
  assert.match(fullHtml, /id="batch-content-legacy"/);
  for (const marker of ["原始配图", "原始提示词", "mdi-refresh", "mdi-magnify-plus-outline",
    "mdi-download", "下载图1", "重新生成图1", "初筛通过", "查看正文与合规", "历史内容"]) {
    assert.ok(fullHtml.includes(marker), marker);
  }
});

test("gap and theme presentation preserves original labels, review and rework actions", () => {
  assert.deepEqual(page.errors, []);
  assert.match(pageSource, /<h3>批量内容生产规划<\/h3>/);
  assert.match(pageSource, /group\.group_name \|\| group\.theme \|\| group\.group/);
  assert.doesNotMatch(pageSource, /batchHasHistoricalScenes|sceneNameOf|isHistoricalContentScene/);
  for (const marker of ["@click=\"generateAllImages\"", "@click=\"openRework(group.channel)\"",
    "@click=\"copyContent(content)\"", "@click=\"backToBatch(content)\"",
    ":id=\"contentAnchor(content.content_id)\"", "contentRisks(content.content_id)"]) {
    assert.ok(pageSource.includes(marker), marker);
  }
});

test("blocked drafts stay available for rework but cannot appear in samples or platform copy", () => {
  const state = model([
    content("ready", { batch_role: "full", sample_no: 1, compliance_label: "pass" }),
    content("risk", { batch_role: "full", sample_no: 2, compliance_label: "blocked" }),
    content("old", { batch_role: "comment_replies", status: "blocked" }),
    content("late", { sample_no: 3, risks: [{ level: "block" }] }),
    content("unchecked", { batch_role: "full", compliance_label: undefined }),
  ], { channels: ["小红书图文"] });
  assert.deepEqual(Array.from(state.batchFullContents.value, x => x.content_id), ["ready"]);
  assert.equal(state.batchContentGroups.value[0].blocked, true);
  assert.equal(state.contents.value.length, 5);
  assert.equal(state.channelStats.value.pending, 1);
  state.allRisks.value.push({content_id:"ready",level:"caution"});
  assert.equal(state.batchFullContents.value.length, 0);
  state.project.value.approvals = {compliance: {approved:true}};
  assert.deepEqual(Array.from(state.batchFullContents.value, x => x.content_id), ["ready", "unchecked"]);
});

test("filter records are closed by default and display escaped original text only for review", async () => {
  const log = findNode(node => node.type === 1 && node.props.some(prop =>
    prop.type === 6 && prop.name === "class" && prop.value?.content.includes("copy-filter-log")));
  const html = await renderToString(vue.createSSRApp(componentFor(log), {
    project: { project_id: "test", copy_filter_log: [
      {content_id: "topics", field: "选题标题", original: "<b>根治</b>", replacement: "", suggestion: "删除该句"},
      {content_id: "c1", field: "正文", original: "降血压", replacement: "请咨询药师。"},
    ] },
  }));
  assert.match(html, /<details[^>]*class="review-details copy-filter-log"[^>]*><summary>前置合规处理记录/);
  assert.doesNotMatch(html, /<details[^>]* open|<b>根治/);
  assert.match(html, /已删除.*&lt;b&gt;根治.*已替换.*请咨询药师/s);
  assert.match(pageSource, /const filterDetailsOpen = ref\(false\)/);
  assert.match(pageSource, /aria-controls="filter-result-details" :aria-expanded="filterDetailsOpen"/);
  assert.match(pageSource, /id="filter-result-details" v-if="filterDetailsOpen"/);
  assert.match(pageSource, /:disabled="Boolean\(copyRestriction\(content\)\)"/);
});

test("platform summary separates formats, keeps missing channels and hides restricted titles", async () => {
  const summary = findNode(node => node.type === 1 && node.props.some(prop =>
    prop.type === 6 && prop.name === "id" && prop.value?.content === "channel-summary"));
  const component = componentFor(summary);
  const items = [
    content("note", { batch_role: "full", sample_no: 1, scene_no: "S01", claim_nos: ["F09"], compliance_label: "pass" }),
    content("video", { batch_role: "full", sample_no: 2, channel: "小红书视频", compliance_label: "pass" }),
    content("danger", { batch_role: "full", channel: "小红书视频", compliance_label: "blocked" }),
    content("pending", { batch_role: "full", channel: "抖音短视频", compliance_label: "caution" }),
  ];
  const state = model(items, {
    channels: ["小红书图文", "小红书视频", "抖音短视频", "视频号"], total: 5,
    channel_stats: [{channel: "视频号", quota: 1}],
  });
  const render = () => renderToString(vue.createSSRApp(component, {
    ...propsFor(state, []), ...Object.fromEntries(["contents", "contentBatch", "batchProgress", "channelChoices", "channelRows",
      "channelStats", "selectedChannel", "visibleContents"].map(key => [key, state[key].value])),
    currentStep: 9, readOnly: false,
  }));
  assert.deepEqual(Array.from(state.channelChoices.value, row => row.count), [4, 1, 2, 1, 0]);
  assert.deepEqual({...state.channelStats.value}, {ready: 2, blocked: 1, pending: 1});
  const html = await render();
  assert.match(html, /S01 · F09/);
  assert.match(html, /还差 1 条/);
  assert.match(html, /看风险/);
  assert.doesNotMatch(html, /内容 danger|内容 pending/);
  state.selectedChannel.value = "小红书视频";
  assert.deepEqual(Array.from(state.visibleContents.value, row => row.content_id), ["video", "danger"]);
  assert.deepEqual(Array.from(state.batchFullContents.value, row => row.content_id), ["video"]);
  assert.equal(state.batchContentGroups.value.length, 1);
  assert.deepEqual({...state.channelStats.value}, {ready: 1, blocked: 1, pending: 0});
  assert.doesNotMatch(await render(), /内容 note/);
  state.selectedChannel.value = "视频号";
  assert.match(await render(), /该平台暂无稿件.*分平台返工/s);
  state.selectedChannel.value = "";
  assert.equal(state.visibleContents.value.length, 4);
  assert.equal(state.contents.value.length, 4);
});

test("generate sends exactly the selected channels and integer total, including one-item batches", async () => {
  const calls = [];
  const state = {
    ref: vue.ref, computed: vue.computed, project: vue.ref({project_id: "demo"}), projectContext: 1,
    currentStep: vue.ref(9), actionLoading: vue.ref(false), readOnly: vue.ref(false),
    normalizeProject: value => value, selectGeneratedComplianceChecklist() {}, selectGeneratedTopics() {},
    showBatchSummary() { state.opened = true; },
    pharmaTranslatorApi: {async generateContentBatch(id, params) {
      calls.push({id, ...params});
      return {data: {data: {project_id: id}}};
    }},
  };
  const names = ["batchChannelOptions", "batchChannels", "batchTotal", "repliesOnly", "batchValidation",
    "batchGenerating", "generateContentBatch"];
  vm.createContext(state);
  vm.runInContext(compile(names.map(name => declarations.get(name)).join("\n")) +
    "\nglobalThis.submit = {batchChannels, batchTotal, generateContentBatch};", state);
  const {batchChannels, batchTotal, generateContentBatch} = state.submit;
  batchChannels.value = [];
  await generateContentBatch();
  batchChannels.value = ["抖音短视频", "视频号"];
  for (const invalid of [1, "", 1.2, 51]) {
    batchTotal.value = invalid;
    await generateContentBatch();
  }
  assert.equal(calls.length, 0);
  batchTotal.value = "5";
  await generateContentBatch();
  batchChannels.value = ["朋友圈"];
  batchTotal.value = 1;
  await generateContentBatch();
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [
    {id: "demo", channels: ["抖音短视频", "视频号"], total: 5},
    {id: "demo", channels: ["朋友圈"], total: 1},
  ]);
  assert.equal(state.opened, true);
});

test("legacy extra comment groups remain reviewable without filling a selected platform quota", () => {
  const state = model([
    content("article", { batch_role: "full" }),
    content("reply", { batch_role: "comment_replies", channel: "评论区预埋" }),
  ], { channels: ["小红书图文"], total: 2 });
  assert.deepEqual({...state.batchProgress.value}, { count: 1, extraReplies: 1, missing: 1 });
  assert.equal(state.channelChoices.value[0].count, 2);
  state.project.value.content_batch.channels.push("评论区预埋");
  assert.deepEqual({...state.batchProgress.value}, { count: 2, extraReplies: 0, missing: 0 });
});
