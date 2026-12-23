import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";
import ts from "typescript";
import * as vue from "vue";
import { renderToString } from "vue/server-renderer";

const read = (file) => readFile(new URL("../src/" + file, import.meta.url), "utf8");
const pageSource = await read("views/PharmaTranslatorPage.vue");
const apiSource = await read("api/pharmaTranslator.ts");
const script = pageSource.match(/<script setup lang="ts">([\s\S]*?)<\/script>/)[1];
const parsed = ts.createSourceFile("page.ts", script, ts.ScriptTarget.Latest, true);
const declarations = new Map();
for (const statement of parsed.statements) {
  if (ts.isFunctionDeclaration(statement)) declarations.set(statement.name.text, statement.getText(parsed));
  else if (ts.isVariableStatement(statement)) {
    for (const declaration of statement.declarationList.declarations) {
      declarations.set(declaration.name.getText(parsed), `const ${declaration.getText(parsed)};`);
    }
  }
}

function load(names, state = {}) {
  const context = { computed: vue.computed, ...state };
  vm.createContext(context);
  const compiled = ts.transpileModule(names.map((name) => {
    assert.ok(declarations.has(name), name);
    return declarations.get(name);
  }).join("\n") + `\nglobalThis.model = {${names.join(",")}};`, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
  }).outputText;
  vm.runInContext(compiled, context);
  return { ...context, ...context.model };
}

test("workflow keeps the scene-generation step after competitor scanning", () => {
  const state = load(["workflowSteps", "visibleWorkflowSteps", "visibleStepAtOrAfter", "displayStepNo"], {
    project: vue.ref({ workflow: { current_step: 5 } }),
    activeStep: vue.ref(5),
  });
  assert.deepEqual(Array.from(state.visibleWorkflowSteps, (step) => step.step), [1, 3, 4, 5, 6, 9]);
  assert.equal(state.workflowSteps.find((step) => step.step === 5).title, "场景生成");
  assert.equal(state.visibleStepAtOrAfter(5), 5);
  assert.equal(state.displayStepNo(5), 4);
});

test("scene page exposes the evidence-driven candidate template", () => {
  assert.match(pageSource, /id="scene-step"/);
  assert.match(pageSource, /根据竞品分析生成场景/);
  assert.match(pageSource, /生活情境/);
  assert.match(pageSource, /情绪痛点/);
  assert.match(pageSource, /竞品缺口/);
  assert.match(pageSource, /用户原话锚点/);
  assert.match(pageSource, /确认重点场景，进入合规过滤/);
  assert.match(pageSource, /MAX_SELECTED_SCENES/);
});

test("scene API types and actions remain available", () => {
  assert.match(apiSource, /interface PharmaSceneCandidate/);
  assert.match(apiSource, /scenes\?: PharmaSceneCandidate\[\]/);
  assert.match(apiSource, /\| "generate_scenes"/);
  assert.match(apiSource, /\| "update_scene_selection"/);
  assert.match(apiSource, /\| "confirm_scenes"/);
  assert.match(apiSource, /scenes\/generate/);
});

test("scene generation is guarded by step and refreshes the project", () => {
  const declaration = declarations.get("generateSceneCandidates");
  assert.match(declaration, /currentStep\.value !== 5/);
  assert.match(declaration, /pharmaTranslatorApi\.generateScenes\(projectId\)/);
  assert.match(declaration, /selectRecommendedScenes\(\)/);
});

test("scene prerequisites default to blocked and follow the server's analysis receipt", () => {
  const project = vue.ref({ project_id: "p" });
  const state = load(["scenePrerequisites"], { project });
  assert.equal(state.scenePrerequisites.value.ready, false);
  assert.match(state.scenePrerequisites.value.reason, /品名与说明书分析/);
  project.value.scene_prerequisites = { profile_ready: true, competitor_ready: true, ready: true, reason: "" };
  assert.equal(state.scenePrerequisites.value.ready, true);
  project.value.scene_prerequisites = { profile_ready: false, competitor_ready: true, ready: false, reason: "先分析" };
  assert.equal(state.scenePrerequisites.value.ready, false);
});

test("blocked scene generation sends no request and preserves historical scenes", async () => {
  const historical = [{ scene_id: "history", title: "已保存场景", note: "人工批注" }];
  const project = vue.ref({ project_id: "p", scenes: historical });
  const notices = [];
  const state = load(["generateSceneCandidates"], {
    project, readOnly: vue.ref(false), currentStep: vue.ref(5), sceneGenerating: vue.ref(false),
    scenePrerequisites: { value: { ready: false, reason: "请先执行品名与说明书分析" } },
    notify: (...args) => notices.push(args),
    pharmaTranslatorApi: { generateScenes: () => assert.fail("must not request generation") },
  });
  await state.generateSceneCandidates();
  assert.match(notices[0][0], /品名与说明书分析/);
  assert.equal(project.value.scenes[0].note, "人工批注");
  assert.equal(state.sceneGenerating.value, false);
});

test("manual button and automatic generation both require completed analyses", () => {
  assert.match(pageSource, /:disabled="[^"\n]*!scenePrerequisites\.ready/);
  assert.match(script, /watch\(sceneAutoKey/);
  assert.match(declarations.get("sceneAutoKey"), /scenePrerequisites\.value\.ready/);
  assert.match(pageSource, /v-if="!scenePrerequisites\.ready"/);
  assert.match(apiSource, /scene_prerequisites\?/);
});

test("scene regeneration preserves unsaved choices by stable ID after a title update", async () => {
  const project = vue.ref({ project_id: "p", scenes: [{ scene_id: "stable", title: "旧标题", selected: false, priority: "P2", note: "未保存批注" }] });
  let requests = 0;
  const state = load(["generateSceneCandidates"], {
    project, readOnly: vue.ref(false), currentStep: vue.ref(5), sceneGenerating: vue.ref(false),
    scenePrerequisites: { value: { ready: true } }, projectContext: 1,
    sceneCandidates: vue.computed(() => project.value.scenes),
    pharmaTranslatorApi: { generateScenes: async (id) => {
      requests += 1;
      assert.equal(id, "p");
      return { data: { data: { project_id: "p", scenes: [{ scene_id: "stable", title: "从原话提取的新标题", selected: true, priority: "P0", note: "" }] } } };
    } },
    isCurrentProject: () => true, normalizeProject: (value) => value,
    notify: () => {}, nextTick: vue.nextTick, scrollToAnchor: () => {},
    selectRecommendedScenes: () => assert.fail("must preserve manual selection"),
    extractError: (error) => { throw error; },
  });
  await state.generateSceneCandidates();
  assert.equal(requests, 1);
  assert.equal(project.value.scenes[0].title, "从原话提取的新标题");
  assert.equal(project.value.scenes[0].selected, false);
  assert.equal(project.value.scenes[0].priority, "P2");
  assert.equal(project.value.scenes[0].note, "未保存批注");
  assert.equal(state.sceneGenerating.value, false);
});

const selectionFns = [
  "confirmScenes", "sceneVoiceCount", "verifiedSceneClaims", "sceneSelectable", "sceneSelectionMin",
  "sceneSelectionMax", "sceneSelectionHint", "sceneSelectionReady", "MIN_SELECTED_SCENES", "MAX_SELECTED_SCENES",
];

test("selection enters compliance without a signer and keeps optional notes and evidence checks", () => {
  assert.doesNotMatch(pageSource, /scene-review-signoff|sceneReviewSignerReady|requestSceneRework/);
  const notices = [], calls = [];
  const scenes = vue.reactive(Array.from({ length: 3 }, (_, i) => ({
    scene_id: String(i), selected: true, priority: "P0", note: i === 1 ? "需核对" : "",
    user_voices: Array.from({ length: 6 }, (_, j) => ({ item_id: String(j), quote: "评论" + j })),
    linked_claims: [{ claim_id: "E", evidence_level: "strong" }],
  })));
  const state = load(selectionFns, {
    sceneCandidates: { value: scenes }, selectedSceneCount: vue.ref(3),
    notify: (msg) => notices.push(msg), runAction: (...args) => calls.push(args),
  });
  state.confirmScenes();
  assert.equal(calls[0][0], "confirm_scenes");
  assert.deepEqual(Object.keys(calls[0][1]), ["scenes"]);
  assert.equal(calls[0][1].scenes[1].note, "需核对");
  assert.equal(calls[0][1].scenes[0].priority, "P0");
  scenes[0].user_voices.pop();
  state.confirmScenes();
  scenes[0].linked_claims = [];
  state.confirmScenes();
  state.selectedSceneCount.value = 2;
  state.confirmScenes();
  state.selectedSceneCount.value = 6;
  state.confirmScenes();
  assert.equal(calls.length, 1);
  assert.equal(notices.length, 4);
  assert.match(notices[0], /可追溯来源/);
  assert.match(notices[1], /卖点/);
  assert.match(notices[2], /请选择 3 个/);
});

test("source-labelled comment import deduplicates lines and preserves scene edits", async () => {
  const project = vue.ref({ project_id: "p", scenes: [{ note: "保留批注" }] });
  const sent = [];
  const state = load(["emptySceneImport", "sceneImport", "importSceneFeedback"], {
    ref: vue.ref, project, projectContext: 1, isCurrentProject: () => true,
    currentStep: vue.ref(5), readOnly: vue.ref(false), actionLoading: vue.ref(false), sceneGenerating: vue.ref(false),
    pharmaTranslatorApi: { importUserVoices: async (id, rows) => {
      sent.push(...rows);
      return { data: { data: { user_voices_pool: rows, scenes: [] } } };
    } }, notify: () => {}, extractError: (error) => { throw error; },
  });
  Object.assign(state.sceneImport.value, { platform: "tmall", lines: "夜里湿疹痒醒\n夜里湿疹痒醒", source: "" });
  await state.importSceneFeedback();
  assert.equal(sent.length, 0);
  state.sceneImport.value.source = "商品123评论";
  await state.importSceneFeedback();
  assert.equal(sent.length, 1);
  assert.equal(sent[0].platform, "tmall");
  assert.equal(project.value.scenes[0].note, "保留批注");
  assert.equal(project.value.user_voices_pool[0].text, "夜里湿疹痒醒");
  assert.equal(state.sceneImport.value.lines, "");
});

test("audit calculations keep active scene rows in the current chain", () => {
  const project = vue.ref({ audit_chain: [
    { step: 4, step_label: "竞品扫描", status: "confirmed", confirmed_at: "2026-12-20T09:00:00Z" },
    { step: 5, step_label: "场景生成", status: "confirmed", confirmed_at: "2026-12-20T10:00:00Z" },
    { step: 6, step_label: "合规过滤", status: "pending" },
    { step: 7, step_label: "终审", status: "confirmed", confirmed_at: "2026-12-20T11:00:00Z" },
  ] });
  const state = load(["auditChain", "activeAuditChain", "auditChainGaps", "auditChainDuration"], { project });
  assert.equal(state.activeAuditChain.value.length, 3);
  assert.deepEqual(Array.from(state.auditChain.value, row => row.step), [4, 5, 6]);
  assert.equal(project.value.audit_chain[3].step_label, "终审");
  assert.deepEqual(Array.from(state.auditChainGaps.value), ["合规过滤"]);
  assert.equal(state.auditChainDuration.value.minutes, 60);
});


test("scene matrix, six original anchors and seeding drafts follow the reference layout", () => {
  assert.match(pageSource, /scene-priority-matrix/);
  assert.match(pageSource, /场景优先级矩阵/);
  assert.match(pageSource, /样本热度/);
  assert.match(pageSource, /内容可做度/);
  assert.match(pageSource, /scene\.user_voices.*\.slice\(0, 6\)/);
  assert.match(pageSource, /scene-seeding-preview/);
  assert.match(pageSource, /scene\.talk_tracks/);
  assert.doesNotMatch(pageSource, /禁用：\{\{ topic \}\}/);
  assert.match(declarations.get("confirmScenes"), /!sceneSelectionReady\.value/);
});

test("scene anchor count rejects repeated identities and normalized quotes", () => {
  const state = load(["sceneVoiceCount"]);
  const scene = { user_voices: [
    { item_id: "one", quote: "ＡＢＣ 困扰！" },
    { item_id: "two", quote: "abc-困扰" },
    { item_id: "three", quote: "另一个真实问题" },
    { item_id: "three", quote: "同一个编号" },
  ] };
  assert.equal(state.sceneVoiceCount(scene), 2);
});

test("automatic selection requires six unique comments and verified claims", () => {
  const scenes = Array.from({ length: 6 }, (_, index) => ({
    scene_id: `scene-${index}`, priority: index < 2 ? "P0" : "P1",
    confidence: 1 - index / 10, selected: false,
    user_voices: Array.from({ length: index === 0 ? 5 : 6 }, (_, voice) => ({ item_id: `c${voice}`, quote: `第${voice}条原始问题` })),
    linked_claims: [{ claim_id: "E", evidence_level: index === 1 ? "none" : "strong" }],
  }));
  const state = load(["sceneVoiceCount", "verifiedSceneClaims", "sceneSelectable", "selectRecommendedScenes"], { sceneCandidates: { value: scenes } });
  state.selectRecommendedScenes();
  assert.deepEqual(scenes.filter((scene) => scene.selected).map((scene) => scene.scene_id), ["scene-2", "scene-3", "scene-4"]);
});

test("scene panel uses only leaflet indications, confirmed channels and product identity", () => {
  const project = vue.ref({
    fields: [{ field_code: "indications", value: "补血益气，健脾和胃。| 临床研究 | NaN" }],
    claims: [
      { claim_type: "efficacy", text: "临床研究表格", evidence_level: "strong", accepted: true },
      { claim_type: "audience", text: "研究对象", evidence_level: "strong", medical_confirmed: true },
    ], product_name: "测试产品", competitor: { excluded_ids: ["x"], items: [
      { item_id: "a", kind: "review", text: "ＡＢＣ 困扰！" },
      { item_id: "x", kind: "comment", text: "排除评论" },
      { kind: "product", text: "商品信息" },
    ] }, user_voices_pool: [{ text: "abc-困扰" }, { text: "另一条真实问题" }],
  });
  const dimensions = vue.ref([{ code: "channels", items: [{ text: "药店", confirmed: true }, { text: "京东" }] }]);
  const state = load(["dimensionSourceText", "dimensionItems", "dimensionFlowRows", "sceneFeedbackSampleCount"], {
    project, dimensions, dimensionKey: (item) => item.code,
  });
  assert.deepEqual(Array.from(state.dimensionFlowRows.value, (row) => row.text), ["补血益气，健脾和胃。", "药店", "测试产品"]);
  assert.equal(state.dimensionFlowRows.value.some((row) => row.code === "audience"), false);
  assert.equal(state.sceneFeedbackSampleCount.value, 2);
  project.value.fields = [];
  dimensions.value = [];
  assert.equal(state.dimensionSourceText.value, "");
  assert.match(state.dimensionFlowRows.value[1].text, /说明书未注明/);
});

test("scene and content navigation switches the rendered step before scrolling", () => {
  assert.match(declarations.get("jumpToLinkedContent"), /activeStep\.value = 9/);
  assert.match(declarations.get("jumpToScene"), /activeStep\.value = 5/);
  assert.match(declarations.get("jumpToLinkedContent"), /await nextTick\(\)/);
  assert.match(declarations.get("jumpToScene"), /await nextTick\(\)/);
});

test("scene translation board follows the input, arrow, and three-card reference", () => {
  const board = pageSource.slice(pageSource.indexOf('<section class="scene-translation-board"'), pageSource.indexOf('<div class="scene-toolbar"'));
  for (const marker of [
    "品名与说明书分析", "场景推导", "搜索建议",
    "scene-translation-results", "scene-translation-hook", "sceneTranslationCards",
    "查看完整场景", "查看来源", "正在根据竞品分析生成场景",
  ]) assert.ok(board.includes(marker), marker);
  assert.ok(board.indexOf('class="scene-source-panel"') < board.indexOf('class="scene-translation-bridge"'));
  assert.ok(board.indexOf('class="scene-translation-bridge"') < board.indexOf('class="scene-translation-results"'));
  assert.match(board, /safeCompetitorUrl\(card\.voice\.url\)/);
  assert.match(board, /@click="jumpToScene\(card\.sceneId\)"/);
  assert.doesNotMatch(board, /card\.inner_monologue/);
  assert.match(pageSource, /@container scene-translation \(max-width: 1000px\)/);
  assert.match(pageSource, /@container scene-translation \(max-width: 620px\)/);
});

test("translation summaries prefer selected scenes and keep candidate order unchanged", () => {
  const scenes = vue.ref([
    { scene_id: "s1", title: "未勾选的场景", selected: false, search_keywords: ["症状", " 症状 ", "时段", " "] },
    { scene_id: "s2", title: "工作场景", selected: true, scene_no: "S02", emotional_pain: "工作分心很着急", content_hook: "当前场景切入点" },
    { scene_id: "s3", title: "夜间场景", selected: true },
    { scene_id: "s4", title: "第四个场景", selected: false },
  ]);
  const state = load(["sceneTranslationCards"], { sceneCandidates: scenes });
  const cards = state.sceneTranslationCards.value;
  assert.deepEqual(Array.from(cards, (card) => card.sceneId), ["s2", "s3", "s1"]);
  assert.deepEqual(Array.from(cards, (card) => card.code), ["S02", "S03", "S01"]);
  assert.equal(cards[0].pain, "工作分心很着急");
  assert.equal(cards[0].hook, "当前场景切入点");
  assert.equal(cards[0].sceneNo, "S02");
  assert.equal(cards[2].search, "症状 / 时段");
  assert.equal(cards[2].sceneNo, "S01");
  assert.deepEqual(scenes.value.map((scene) => scene.scene_id), ["s1", "s2", "s3", "s4"]);
  scenes.value[0].selected = true;
  assert.equal(state.sceneTranslationCards.value[0].sceneId, "s1");
});

test("translation summaries remove repeated identities and normalized scene titles", () => {
  const scenes = [
    { scene_id: "a", title: "ＡＢＣ 工作！" },
    { scene_id: "a", title: "同一编号的另一标题" },
    { scene_id: "b", title: "abc-工作" },
    { scene_id: "c", title: "独立情境" },
  ];
  const state = load(["sceneTranslationCards"], { sceneCandidates: { value: scenes } });
  assert.deepEqual(Array.from(state.sceneTranslationCards.value, (card) => card.sceneId), ["a", "c"]);
});

test("translation quotes use distinct direct comments and preserve the original text", () => {
  const original = "原话中的 换行\n和标点！";
  const scenes = [
    { scene_id: "a", title: "场景一", user_voices: [
      { item_id: "background", relation: "background", quote: "高赞背景评论不能充当情境原话" },
      { relation: "direct", quote: "缺少原始编号" },
      { item_id: "direct", relation: "direct", quote: original, platform: "jd", url: "https://example.org/comment" },
    ] },
    { scene_id: "b", title: "场景二", user_voices: [
      { item_id: "repeated-text", relation: "direct", quote: "原话中的换行和标点" },
      { item_id: "direct", relation: "direct", quote: "复用原始编号" },
      { item_id: "another", relation: "direct", text: "另一条直接评论", platform: "taobao" },
    ] },
    { scene_id: "c", title: "场景三", inner_monologue: "生成的独白不能作为评论", user_voices: [
      { item_id: "old", quote: "未标明关系的旧评论" },
      { item_id: "context", relation: "background", quote: "背景问题" },
    ] },
  ];
  const state = load(["sceneTranslationCards"], { sceneCandidates: { value: scenes } });
  const cards = state.sceneTranslationCards.value;
  assert.equal(cards[0].voice.quote, original);
  assert.equal(cards[0].voice.url, "https://example.org/comment");
  assert.equal(cards[1].voice.text, "另一条直接评论");
  assert.equal(cards[2].voice, undefined);
  assert.equal(cards[2].hook, "");
  assert.equal(cards[2].search, "");
});

test("translation summaries handle missing candidates without inventing scenes or comments", () => {
  const state = load(["sceneTranslationCards"], { sceneCandidates: { value: [] } });
  assert.equal(state.sceneTranslationCards.value.length, 0);
  assert.match(pageSource, /v-if="!sceneTranslationCards\.length"/);
  assert.doesNotMatch(pageSource, /当前可核实情境|请在上方补充与本品功能主治相关的原始评论|scene-empty-state|暂无可展示的直接情境原话/);
});

test("scene compliance renders only reviewed candidates open and hides stale scans", async () => {
  const complianceFilter = vue.ref({
    status: "blocked", scanned_at: "scan-1",
    samples: [
      { source: "competitor", content_id: "sample-a", title: "竞品资料" },
      { source: "scene", content_id: "scene:a", scene_no: "S01", scene_title: "家庭药箱",
        title: "核对成分", body: "查看包装", talk_tracks: [{ label: "开场", text: "先读说明书" }],
        label: "pass", label_text: "初筛通过", model_reviewed: true, kb_refs: ["kb-1"] },
      { source: "scene", content_id: "scene:b", scene_no: "S02", scene_title: "夜间",
        title: "待核对", label: "caution", label_text: "待复核", model_reviewed: false },
      { source: "scene", content_id: "scene:c", scene_no: "S03", scene_title: "通勤",
        title: "违规稿", label: "blocked", label_text: "已拦截" },
    ],
    risks: [{ content_id: "scene:c", source: "rule", message: "疗效承诺", suggestion: "删除承诺" }],
    kb_hits: [{ kb_ref: "kb-1", kb_name: "药企", doc_name: "资料一", excerpt: "引用片段" }],
  });
  const { model } = load(["sceneFilterResults", "sceneFilterStats", "filterOtherSamples",
    "filterScanned", "filterHasResults", "riskSourceLabel"], { complianceFilter });
  assert.equal(model.filterOtherSamples.value.length, 1);
  assert.deepEqual(Array.from(model.sceneFilterStats.value, row => row.count), [1, 1, 1]);
  const start = pageSource.indexOf('<section v-if="sceneFilterResults.length"');
  const end = pageSource.indexOf("</section>", start);
  const template = pageSource.slice(start, end + 10).replaceAll(" as ComplianceLabel", "");
  const app = vue.createSSRApp({
    template, setup: () => ({ ...model, complianceLabelColor: () => "primary" }),
  });
  app.component("v-chip", { template: "<span><slot /></span>" });
  const html = await renderToString(app);
  for (const text of ["家庭药箱", "先读说明书", "药企", "引用片段", "模型复核未完成", "删除承诺"])
    assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /竞品资料/);
  assert.equal(html.match(/<details open/g)?.length, 1);
  complianceFilter.value.scene_scan_required = true;
  assert.equal(model.sceneFilterResults.value.length, 0);
  assert.equal(model.filterHasResults.value, false);
  assert.equal(model.filterScanned.value, false);
});

test("renders scene sources and selection without the audience card and departmental signoff", async () => {
  const start = pageSource.indexOf('<div v-else-if="activeStep === 5" id="scene-step"');
  const end = pageSource.indexOf('v-else-if="activeStep === 6"', start);
  assert.ok(start > 0 && end > start);
  const template = pageSource.slice(start, pageSource.lastIndexOf("<div", end)).replace('v-else-if="activeStep === 5"', "");
  const { model } = load(["dimensionSourceText", "dimensionFlowRows"], {
    project: vue.ref({ fields: [{ field_code: "indications", value: "补血益气，健脾和胃。适用于缺铁性贫血的辅助用" }] }),
    dimensionItems: () => [],
  });
  const app = vue.createSSRApp({
    template,
    setup: () => ({
      ...model, project: { product_name: "示例产品" }, currentStep: 5, readOnly: false,
      selectedSceneCount: 0, canConfirmScenes: false, sceneSelectionHint: "",
      scenePrerequisites: { ready: true }, sceneCandidates: [], sceneTranslationCards: [],
      competitorAnalysis: {}, competitorGaps: [], sceneFeedbackSampleCount: 0,
      sceneGenerating: false, competitorAnalyzing: false, actionLoading: false,
      sceneImport: { busy: false, lines: "", platform: "jd", source: "" }, sceneImportPlatforms: [],
      generateSceneCandidates() {}, selectRecommendedScenes() {}, confirmScenes() {}, importSceneFeedback() {},
    }),
  });
  for (const tag of new Set(template.match(/v-(?:chip|alert|icon|btn(?:-toggle)?|select|text-field|textarea|checkbox)\b/g))) {
    app.component(tag, { render() { return vue.h("div", this.$slots.default?.()); } });
  }
  const html = await renderToString(app);
  assert.match(html, /补血益气，健脾和胃/);
  assert.match(html, /原文可能截断/);
  assert.match(html, /补充真实平台评论/);
  assert.match(html, /确认重点场景，进入合规过滤/);
  assert.doesNotMatch(html, /适用人群|市场部|品牌经理|scene-review-signoff/);
});

test("scene autogeneration follows the project and analysis even when the active step stays at five", () => {
  const project = vue.ref({ project_id: "first", scene_generation: { version: 5, count: 0 }, competitor: { analyzed_at: "t1" } });
  const state = load(["sceneAutoKey", "sceneCandidates"], {
    project, activeStep: vue.ref(5), currentStep: vue.ref(5), readOnly: vue.ref(false),
    scenePrerequisites: vue.ref({ ready: true }), sceneGenerating: vue.ref(false), sceneImport: vue.ref({ busy: false }),
    actionLoading: vue.ref(false), competitorAnalyzing: vue.ref(false),
  });
  assert.equal(state.sceneAutoKey.value, "first|t1|");
  project.value.project_id = "second";
  assert.equal(state.sceneAutoKey.value, "second|t1|");
  project.value.competitor.analyzed_at = "t2";
  assert.equal(state.sceneAutoKey.value, "second|t2|");
  project.value.scenes = [{ scene_id: "saved" }];
  assert.equal(state.sceneAutoKey.value, "");
  project.value.scenes = [];
  state.readOnly.value = true;
  assert.equal(state.sceneAutoKey.value, "");
  state.readOnly.value = false;
  project.value.scene_generation.version = 6;
  assert.equal(state.sceneAutoKey.value, "");
});

test("analysis-backed scenes with no quotes can be selected and sent to compliance", () => {
  const sceneCandidates = vue.ref([{
    scene_id: "a", generation_mode: "competitor_analysis", user_voices: [],
    analysis_basis: "平台扫描主题", analysis_sources: [{ item_id: "r" }], source_item_ids: ["r"],
    linked_claims: [{ claim_id: "E", evidence_level: "strong" }],
  }]);
  const calls = [], notices = [];
  const state = load([...selectionFns, "selectedSceneCount", "selectRecommendedScenes", "sceneTranslationCards"], {
    sceneCandidates, notify: (msg) => notices.push(msg), runAction: (...args) => calls.push(args),
  });
  state.selectRecommendedScenes();
  assert.equal(state.selectedSceneCount.value, 1);
  assert.equal(state.sceneTranslationCards.value[0].basis, "平台扫描主题");
  assert.equal(state.sceneTranslationCards.value[0].voice, undefined);
  assert.equal(state.sceneSelectionReady.value, true);
  state.confirmScenes();
  assert.equal(calls[0][0], "confirm_scenes");
  assert.equal(calls[0][1].scenes[0].scene_id, "a");
  sceneCandidates.value[0].analysis_sources = [];
  state.confirmScenes();
  assert.equal(calls.length, 1);
  assert.match(notices[0], /可追溯来源/);
});

test("matrix checkboxes, card checkboxes and both next actions share the selection state", () => {
  const step = pageSource.slice(pageSource.indexOf('id="scene-step"'), pageSource.indexOf('v-else-if="activeStep === 6"'));
  assert.equal(step.match(/v-model="scene.selected"/g).length, 2);
  assert.equal(step.match(/:disabled="sceneSelectionLocked\(scene\)"/g).length, 2);
  assert.match(step, /:disabled="!canConfirmScenes"/);
  assert.match(pageSource, /atSceneSelection \? confirmScenes\(\) : nextStep/);
  const state = load(["atSceneSelection", "canConfirmScenes", "sceneSelectionLocked", "MAX_SELECTED_SCENES"], {
    activeStep: vue.ref(5), currentStep: vue.ref(5), readOnly: vue.ref(false), actionLoading: vue.ref(false),
    scenePrerequisites: vue.ref({ ready: true }), sceneGenerating: vue.ref(false), sceneImport: vue.ref({ busy: false }),
    sceneSelectionReady: vue.ref(true), openingProjectId: vue.ref(""), selectedSceneCount: vue.ref(5), sceneSelectable: () => true,
  });
  assert.equal(state.canConfirmScenes.value, true);
  assert.equal(state.sceneSelectionLocked({ selected: false }), true);
  assert.equal(state.sceneSelectionLocked({ selected: true }), false);
  state.actionLoading.value = true;
  assert.equal(state.canConfirmScenes.value, false);
  state.actionLoading.value = false;
  state.currentStep.value = 6;
  assert.equal(state.atSceneSelection.value, false);
  assert.equal(state.sceneSelectionLocked({ selected: true }), true);
});
