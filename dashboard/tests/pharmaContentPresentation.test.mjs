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
  status: "draft", title: `内容 ${id}`, body: `正文 ${id}`, ...extra,
});
function model(items = [], batch = {}) {
  const state = {
    computed: vue.computed, contents: vue.ref(items),
    project: vue.ref({ content_batch: { channels: [], topic_matrix: [], ...batch } }),
    topicDrafts: vue.ref({}),
    anchors: [], scrollToAnchor(id) { state.anchors.push(id); },
  };
  const names = ["contentBatch", "batchFullContents", "batchContentChannel",
    "batchContentGroups", "batchSampleContents", "selectGeneratedTopics",
    "batchContentAnchor", "jumpToBatchContent",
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
const indexNode = findNode((node) => node.type === 1 && node.props.some((prop) =>
  prop.type === 6 && prop.name === "class" && prop.value?.content === "batch-demo-index"));
const fullNode = findNode((node) => node.type === 1 && node.props.some((prop) =>
  prop.type === 7 && prop.name === "for" && prop.exp?.content === "(sample, index) in group.items"));
const topicNode = findNode((node) => node.type === 1 && node.props.some((prop) =>
  prop.type === 6 && prop.name === "class" && prop.value?.content.includes("batch-topic-group")));
const renderProps = ["batchSampleContents", "group", "contentBatch", "topicDrafts", "topicsEditable",
  "batchContentChannel", "jumpToBatchContent", "batchContentAnchor", "complianceLabelColor",
  "demoBlocks", "boldParts", "canRegenerateContentImages", "batchGenerating", "imageLoading",
  "imageUrls", "channelAspect", "aspectStyle", "generateContentImages", "openImagePreview",
  "scrollToAnchor", "contentAnchor"];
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
const indexComponent = componentFor(indexNode);
const fullComponent = componentFor(fullNode);
const topicComponent = componentFor(topicNode);
function propsFor(state, items) {
  return {
    ...Object.fromEntries(renderProps.map((name) => [name, () => {}])),
    batchSampleContents: items, group: { items },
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
  assert.match(await renderGroup({ group: "old", group_name: "保留原分组名", scene_no: "S2" }), /历史分组 ·.*保留原分组名/);
});

test("sample index navigation targets a stable individual full card", () => {
  const state = model();
  state.jumpToBatchContent(content("stable-id"));
  assert.deepEqual(state.anchors, ["batch-content-stable-id"]);
  assert.equal(state.batchContentAnchor("stable-id"), "batch-content-stable-id");
  assert.match(fullNode.loc.source, /:id="batchContentAnchor\(sample\.content_id\)"/);
});

test("sample index stays compact while the full card retains original body and images without assets", async () => {
  const sample = content("legacy", { sample_no: 1, scene_no: "S2", body: "原始完整正文", assets: [],
    compliance_label: "ok", compliance_label_text: "待核对",
    images: [{ filename: "image.png", index: 1, asset: "原始配图", prompt: "原始提示词" }] });
  const state = model([sample]);
  const props = propsFor(state, [sample]);
  const indexHtml = await renderToString(vue.createSSRApp(indexComponent, props));
  assert.match(indexHtml, /查看完整内容与配图/);
  assert.match(indexHtml, /历史编号 S2/);
  assert.doesNotMatch(indexHtml, /原始完整正文|<img|mdi-refresh|mdi-download/);
  const fullHtml = await renderToString(vue.createSSRApp(fullComponent, props));
  assert.equal(fullHtml.split("原始完整正文").length - 1, 1);
  assert.match(fullHtml, /id="batch-content-legacy"/);
  for (const marker of ["原始配图", "原始提示词", "mdi-refresh", "mdi-magnify-plus-outline",
    "mdi-download", "下载图1", "重新生成图1", "待核对", "查看正文与合规", "历史内容"]) {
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
  assert.doesNotMatch(indexNode.loc.source, /batch-demo-body|sample\.images|sample\.assets/);
});
