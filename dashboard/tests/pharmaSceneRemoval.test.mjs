import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";
import ts from "typescript";
import * as vue from "vue";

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
  assert.match(pageSource, /生成 8—12 个场景候选/);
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
  assert.match(script, /if \(projectId && !sceneCandidates\.value\.length && scenePrerequisites\.value\.ready && !sceneAutoAttempts/);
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

test("scene confirmation enforces the three-to-five selection range, evidence gate, and signoff", () => {
  const declaration = declarations.get("confirmScenes");
  assert.match(declaration, /selectedSceneCount\.value < MIN_SELECTED_SCENES/);
  assert.match(declaration, /MAX_SELECTED_SCENES/);
  assert.match(declaration, /sceneReviewSignerReady/);
  assert.match(declaration, /verifiedSceneClaims/);
  assert.match(declaration, /reviewer_name/);
  assert.match(declaration, /review_checks/);
  assert.match(declaration, /sceneVoiceCount/);
  assert.match(declaration, /runAction\(/);
  assert.match(declaration, /"confirm_scenes"/);
});

test("audit calculations keep active scene rows in the current chain", () => {
  const project = vue.ref({ audit_chain: [
    { step: 4, step_label: "竞品扫描", status: "confirmed", confirmed_at: "2026-12-20T09:00:00Z" },
    { step: 5, step_label: "场景生成", status: "confirmed", confirmed_at: "2026-12-20T10:00:00Z" },
    { step: 6, step_label: "合规过滤", status: "pending" },
  ] });
  const state = load(["auditChain", "activeAuditChain", "auditChainGaps", "auditChainDuration"], { project });
  assert.equal(state.activeAuditChain.value.length, 3);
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
  assert.match(declarations.get("confirmScenes"), /scene\.selected && sceneVoiceCount\(scene\) < 6/);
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
  const state = load(["sceneVoiceCount", "verifiedSceneClaims", "selectRecommendedScenes"], { sceneCandidates: { value: scenes } });
  state.selectRecommendedScenes();
  assert.deepEqual(scenes.filter((scene) => scene.selected).map((scene) => scene.scene_id), ["scene-2", "scene-3", "scene-4"]);
});

test("source dimensions use reviewed claims and raw feedback samples", () => {
  const project = vue.ref({ claims: [
    { claim_id: "E", claim_type: "efficacy", text: "虚烦不眠", evidence_level: "strong", accepted: true },
    { claim_id: "A", claim_type: "audience", text: "成人", evidence_level: "strong", medical_confirmed: true },
    { claim_id: "C", claim_type: "audience", text: "儿童慎用", evidence_level: "strong", accepted: true },
    { claim_id: "B", claim_type: "efficacy", text: "未验证功效", evidence_level: "none", accepted: true },
  ], product_name: "测试产品", competitor: { items: [
    { kind: "review", text: "ＡＢＣ 困扰！" },
    { kind: "product", text: "商品信息" },
  ] }, user_voices_pool: [ { text: "abc-困扰" }, { text: "另一条真实问题" } ] });
  const state = load(["dimensionFlowRows", "sceneFeedbackSampleCount"], { project, dimensionItems: () => [] });
  assert.equal(state.dimensionFlowRows.value.find((row) => row.code === "efficacy").text, "虚烦不眠");
  assert.equal(state.dimensionFlowRows.value.find((row) => row.code === "audience").text, "成人");
  assert.equal(state.dimensionFlowRows.value.find((row) => row.code === "channels").text, "品名与说明书未提供已核实渠道");
  assert.equal(state.sceneFeedbackSampleCount.value, 2);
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
    "输入 · 说明书原文", "AI 先拆出四个维度", "AI 翻译", "TA 搜的是",
    "scene-translation-results", "scene-translation-hook", "sceneTranslationCards",
    "查看完整场景", "查看来源", "等待生成客群场景",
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
    { scene_id: "s2", title: "工作场景", selected: true, scene_no: "S02", target_audience: "已验证人群", content_hook: "当前场景切入点" },
    { scene_id: "s3", title: "夜间场景", selected: true },
    { scene_id: "s4", title: "第四个场景", selected: false },
  ]);
  const state = load(["sceneTranslationCards"], { sceneCandidates: scenes });
  const cards = state.sceneTranslationCards.value;
  assert.deepEqual(Array.from(cards, (card) => card.sceneId), ["s2", "s3", "s1"]);
  assert.deepEqual(Array.from(cards, (card) => card.code), ["TA01", "TA02", "TA03"]);
  assert.equal(cards[0].audience, "已验证人群");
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
  assert.match(pageSource, /暂无可展示的直接情境原话/);
});
