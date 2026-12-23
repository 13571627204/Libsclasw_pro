import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import vm from 'node:vm';
import ts from 'typescript';

const pageSource = await readFile(new URL('../src/views/PharmaTranslatorPage.vue', import.meta.url), 'utf8');
const script = pageSource.match(/<script setup lang="ts">([\s\S]*?)<\/script>/)[1];
const parsed = ts.createSourceFile('PharmaTranslatorPage.ts', script, ts.ScriptTarget.Latest, true);
const functions = new Map(parsed.statements
  .filter(ts.isFunctionDeclaration)
  .map((node) => [node.name.text, node.getText(parsed)]));

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

const envelope = (data) => ({ data: { status: 'ok', data } });
const busyFlags = [
  'actionLoading', 'analyzing', 'channelsAnalyzing', 'literatureUploading',
  'literatureMatching', 'competitorScanning', 'competitorAnalyzing',
  'competitorAutoRunning', 'batchGenerating', 'topicsSaving', 'allImagesLoading',
  'ticketSubmitting', 'filterRunning', 'sceneGenerating',
];

function harness(names, overrides = {}) {
  const notices = [];
  const normalized = [];
  const state = {
    projectContext: 1,
    literatureEpoch: 0,
    literatureStage: { value: "" },
    project: { value: { project_id: 'a', literature: { matched_at: 'before' } } },
    ...Object.fromEntries(busyFlags.map((name) => [name, { value: false }])),
    openingProjectId: { value: '' },
    imageLoading: { value: '' },
    channelFile: { value: { name: 'channels.pdf', size: 100 } },
    userNotes: { value: [] },
    channelEvidenceItems: { value: [] },
    literatureFiles: { value: [{ name: 'evidence.pdf', size: 100 }] },
    literatureDocKind: { value: 'pharmacopoeia' },
    literatureSourcesLocked: { value: false },
    literatureKbChanged: { value: false },
    literatureChecklist: { value: {} },
    emptyLiteratureChecklist: () => ({}),
    literatureLevelDrafts: { value: { draft: 'keep' } },
    literatureTier: { value: 'light' },
    selectedKbIds: { value: [] },
    kbOptions: { value: [] },
    filterKbIds: { value: [] },
    filterAiSearch: { value: true },
    canEditFilter: { value: true },
    forceFilterInventorySync: false,
    ticketAnswerDrafts: { value: { ticket: { answer: 'Answer', expertName: 'Expert' } } },
    MAX_LITERATURE_MB: 200,
    Date, Set, Promise,
    nextTick: (callback) => Promise.resolve().then(callback),
    setTimeout,
    notify: (...args) => notices.push(args),
    extractError: (error) => error.message,
    normalizeProject: (data) => { normalized.push(data); return data; },
    autoAcceptLiteratureClaims: () => 1,
    filterInventoryPayload: () => [],
    selectComplianceFilterChecks() {},
    scrollToAnchor() {},
    ticketAnswerDraft: () => ({ answer: 'Answer', expertName: 'Expert' }),
    pharmaTranslatorApi: {},
    notices, normalized,
    ...overrides,
  };
  const declarations = [...new Set([
    'resetProjectContext', 'isCurrentProject', 'resetLiteratureActivity',
    'applyLiteratureMatch', 'busyLiteratureOperation', 'literatureConnectionLost',
    'followLiteratureOperation', ...names,
  ])]
    .map((name) => { assert.ok(functions.has(name), name); return functions.get(name); });
  const { outputText } = ts.transpileModule(declarations.join('\n'), {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None },
  });
  vm.createContext(state);
  vm.runInContext(outputText, state);
  return state;
}

test('查看模式不覆盖 Vuetify 内部输入框的透明度', () => {
  const rules = pageSource.match(/\.step-view-only[^{]+\{[^}]*\}/g) || [];
  for (const rule of rules) {
    const [selector, declarations] = rule.split('{');
    if (/\b(?:input|textarea)\b/.test(selector)) {
      assert.doesNotMatch(declarations, /(?:^|;)\s*opacity\s*:/);
    }
  }
});

test('上下滚动按钮随步骤边界显示，并定位到当前步骤而非历史项目', () => {
  const bounds = { top: 0, bottom: 1800 };
  const calls = [];
  const state = harness(['updateResultScrollButtons', 'scrollToResultEdge'], {
    resultSection: { value: {
      getBoundingClientRect: () => bounds,
      scrollIntoView: ({ block, behavior }) => calls.push([block, behavior]),
    } },
    window: { innerHeight: 800, matchMedia: () => ({ matches: false }) },
    showBackToTop: { value: false },
    showScrollToBottom: { value: false },
  });
  const visible = () => {
    state.updateResultScrollButtons();
    return [state.showBackToTop.value, state.showScrollToBottom.value];
  };
  assert.deepEqual(visible(), [false, true]);
  Object.assign(bounds, { top: -400, bottom: 1400 });
  assert.deepEqual(visible(), [true, true]);
  state.scrollToResultEdge('end');
  Object.assign(bounds, { top: -1000, bottom: 800.4 });
  assert.deepEqual(visible(), [true, false]);
  state.window.matchMedia = () => ({ matches: true });
  state.scrollToResultEdge('start');
  assert.deepEqual(calls, [['end', 'smooth'], ['start', 'auto']]);
  Object.assign(bounds, { top: 0, bottom: 700 });
  assert.deepEqual(visible(), [false, false]);
});

const operations = [
  ['analyzeChannels', 'analyzeChannels', 'channelsAnalyzing', []],
  ['uploadLiterature', 'uploadLiterature', 'literatureUploading', []],
  ['removeLiterature', 'deleteLiterature', 'literatureUploading', ['document']],
  ['runLiteratureMatch', 'matchLiterature', 'literatureMatching', []],
  ['runComplianceFilter', 'runComplianceFilter', 'filterRunning', []],
  ['answerComplianceTicket', 'answerComplianceTicket', 'ticketSubmitting', ['ticket']],
];

for (const [name, apiMethod, flag, args] of operations) {
  for (const outcome of ['success', 'error']) {
    test(`${name} ignores stale ${outcome} after reopening the same project`, async () => {
      const pending = deferred();
      const state = harness([name], {
        pharmaTranslatorApi: { [apiMethod]: () => pending.promise },
      });
      const task = state[name](...args);
      assert.equal(state[flag].value, true);
      state.resetProjectContext();
      const current = { project_id: 'a', marker: 'reopened' };
      state.project.value = current;
      state[flag].value = true;
      if (outcome === 'success') pending.resolve(envelope({ project_id: 'a', marker: 'stale' }));
      else pending.reject(new Error('Old request failed'));
      await task;
      assert.equal(state.project.value, current);
      assert.equal(state.normalized.length, 0);
      assert.equal(state.notices.length, 0);
      assert.equal(state[flag].value, true);
      assert.ok(state.ticketAnswerDrafts.value.ticket);
    });
  }

  test(`${name} still applies current-project results`, async () => {
    const expected = { project_id: 'a', marker: 'updated', literature: { matched_at: 'after' } };
    const state = harness([name], {
      pharmaTranslatorApi: { [apiMethod]: async () => envelope(expected) },
    });
    await state[name](...args);
    assert.equal(state.project.value, expected);
    assert.equal(state.normalized.length, 1);
    assert.equal(state[flag].value, false);
    assert.equal(state.notices.length, 1);
  });
}

test('project context reset releases loading flags', () => {
  const state = harness([]);
  for (const name of busyFlags) state[name].value = true;
  state.imageLoading.value = 'content';
  assert.equal(state.resetProjectContext(), 2);
  for (const name of busyFlags) assert.equal(state[name].value, false, name);
  assert.equal(state.imageLoading.value, '');
});

const matching = { kind: 'match', stage: '分析证据等级', started_at: 'start' };
const uploading = { kind: 'upload', stage: '解析文献 1/2', started_at: 'start' };
const matchedProject = {
  project_id: 'a', workflow: { current_step: 3, version: 2 },
  literature: { matched_at: 'after', kb_ids: [], tier: 'light' },
};
const busy = (operation) => ({
  response: { status: 409, data: { data: { literature_operation: operation } } },
});

test('literature polling stops before fetching after switching projects', async () => {
  const callbacks = [];
  let fetches = 0;
  const state = harness([], {
    setTimeout: (callback) => callbacks.push(callback),
    pharmaTranslatorApi: { literatureStatus: async () => { fetches++; return envelope({operation:null}); } },
  });
  const task = state.followLiteratureOperation('a', 1, matching);
  assert.equal(state.literatureMatching.value, true);
  assert.equal(state.literatureStage.value, matching.stage);
  state.resetProjectContext();
  callbacks.shift()();
  await task;
  assert.equal(fetches, 0);
  assert.equal(state.normalized.length, 0);
  assert.equal(state.literatureStage.value, '');
});

test('literature polling discards a response received after a project switch', async () => {
  const pending = deferred();
  const requested = deferred();
  const state = harness([], {
    setTimeout: (callback) => callback(),
    pharmaTranslatorApi: {
      literatureStatus: async () => envelope({operation:null}),
      get: () => { requested.resolve(); return pending.promise; },
    },
  });
  const task = state.followLiteratureOperation('a', 1, matching);
  await requested.promise;
  state.resetProjectContext();
  state.literatureUploading.value = true;
  pending.resolve(envelope(matchedProject));
  await task;
  assert.equal(state.normalized.length, 0);
  assert.equal(state.literatureUploading.value, true);
});

test('interrupted long matches wait on status without re-posting or reading entire projects', async () => {
  let checks = 0, posts = 0, projects = 0;
  const state = harness(['runLiteratureMatch'], {
    setTimeout: (callback) => callback(),
    pharmaTranslatorApi: {
      matchLiterature: async () => { posts++; throw { response: {status:504} }; },
      literatureStatus: async () => {
        assert.equal(state.literatureMatching.value, true);
        assert.equal(state.literatureLevelDrafts.value.draft, 'keep');
        if (++checks === 2) throw { code:'ERR_NETWORK' };
        return envelope({operation:checks < 70 ? matching : null});
      },
      get: async () => { projects++; return envelope(matchedProject); },
    },
  });
  await state.runLiteratureMatch();
  assert.deepEqual([posts, checks, projects], [1, 70, 1]);
  assert.equal(state.project.value, matchedProject);
  assert.equal(state.normalized.length, 1);
  assert.equal(state.literatureMatching.value, false);
  assert.equal(state.literatureLevelDrafts.value.draft, undefined);
});

test('upload collision retains pending files and follows existing match', async () => {
  let posts = 0;
  const state = harness(['uploadLiterature'], {
    setTimeout: (callback) => callback(),
    pharmaTranslatorApi: {
      uploadLiterature: async () => { posts++; throw busy(matching); },
      literatureStatus: async () => envelope({operation:null}),
      get: async () => envelope(matchedProject),
    },
  });
  await state.uploadLiterature();
  assert.equal(posts, 1);
  assert.equal(state.project.value, matchedProject);
  assert.equal(state.literatureFiles.value[0].name, 'evidence.pdf');
  assert.equal(state.literatureUploading.value, false);
  assert.equal(state.literatureMatching.value, false);
  assert.ok(state.notices.every(([,color]) => color !== 'error'));
});

test('match collision waits for upload and never signs or matches different sources automatically', async () => {
  const latest = {project_id:'a', literature:{matched_at:null,documents:[{doc_id:'new'}]}};
  let posts = 0;
  const state = harness(['runLiteratureMatch'], {
    setTimeout: (callback) => callback(),
    pharmaTranslatorApi: {
      matchLiterature: async () => { posts++; throw busy(uploading); },
      literatureStatus: async () => {
        assert.equal(state.literatureUploading.value,true);
        return envelope({operation:null});
      },
      get: async () => envelope(latest),
    },
  });
  await state.runLiteratureMatch();
  assert.equal(state.project.value, latest);
  assert.equal(posts,1);
  assert.equal(state.literatureUploading.value,false);
  assert.match(state.notices.at(-1)[0], /确认资料/);
});

test('no new result releases the controls and keeps unsaved reviews and knowledge bases', async () => {
  const state = harness([], {
    selectedKbIds: {value:['draft']},
    setTimeout: callback => callback(),
    pharmaTranslatorApi: {
      literatureStatus: async () => envelope({operation:null}),
      get: async () => envelope({project_id:'a',literature:{matched_at:'before'}}),
    },
  });
  await state.followLiteratureOperation('a',1,matching);
  assert.deepEqual(state.normalized,[]);
  assert.deepEqual(state.selectedKbIds.value,['draft']);
  assert.equal(state.literatureLevelDrafts.value.draft,'keep');
  assert.equal(state.literatureMatching.value,false);
  assert.equal(state.notices.at(-1)[1],'warning');
});

test('a match superseded by rework cannot update or unlock the next run in the same project', async () => {
  const pending = deferred();
  const state = harness(['runLiteratureMatch'], {
    pharmaTranslatorApi:{matchLiterature: () => pending.promise},
  });
  const run = state.runLiteratureMatch();
  state.resetLiteratureActivity();
  state.literatureMatching.value = true;
  pending.resolve(envelope(matchedProject));
  await run;
  assert.equal(state.literatureMatching.value,true);
  assert.equal(state.normalized.length,0);
  assert.equal(state.notices.length,0);
});

test('content approval omits the standalone results panel and keeps per-platform reviews, expert service and approvals', () => {
  assert.doesNotMatch(pageSource, /kb-review-section|检索知识库并复核|runComplianceReview|pollReviewProgress|complianceKbIds/);
  const panel = pageSource.slice(pageSource.indexOf('id="approval-step"'));
  assert.doesNotMatch(panel, /content-compliance-results|<h4>合规过滤结果<\/h4>|全部平台.*正文与合规详情/);
  assert.match(panel, /group\.channel }} · 正文与合规详情[\s\S]*中睿合规专家在线答疑[\s\S]*合规部人工确认[\s\S]*class="approval-grid"/);
  assert.match(panel, /@click="submitFinalApprove"/);
});

test('selecting the content checklist focuses manual confirmation or approvals without submitting a review', async () => {
  const anchors = [];
  const state = harness(['selectAllBatchChecklist'], {
    batchChecklistOptions: [{ key: 'tone' }, { key: 'claims' }],
    batchChecklist: { value: [] },
    contents: { value: [{ content_id: 'draft' }] },
    scrollToAnchor: id => anchors.push(id),
  });
  await state.selectAllBatchChecklist();
  assert.deepEqual(state.batchChecklist.value, ['tone', 'claims']);
  state.contents.value = [];
  await state.selectAllBatchChecklist();
  assert.deepEqual(anchors, ['content-compliance-review', 'content-approvals']);
  for (const id of anchors) assert.ok(pageSource.includes('id="' + id + '"'));
});

test('scene filtering still submits the selected local KB and model review and opens scene results', async () => {
  const anchors = [];
  const requests = [];
  const state = harness(['runComplianceFilter'], {
    kbOptions: { value: [{ title: '中睿医药商学院', value: 'academy' }] },
    filterKbIds: { value: ['academy'] },
    filterConfirmChecks: { value: ['existing'] },
    scrollToAnchor: id => anchors.push(id),
    pharmaTranslatorApi: {
      async runComplianceFilter(id, input) {
        requests.push([id, input]);
        return envelope({ project_id: id, compliance_filter: { samples: [{source: 'scene'}] } });
      },
    },
  });
  await state.runComplianceFilter();
  assert.deepEqual(JSON.parse(JSON.stringify(requests)), [['a', {
    kb_ids: ['academy'], kb_names: ['中睿医药商学院'], ai_search: true, inventory: [],
  }]]);
  assert.deepEqual(anchors, ['scene-filter-results']);
  assert.equal(state.filterConfirmChecks.value.length, 0);
  assert.equal(state.filterRunning.value, false);
});

test('channel validation rejects empty and oversized files before calling the API', async () => {
  for (const file of [
    { name: 'channels.pdf', size: 0 },
    { name: 'channels.jpg', size: 20 * 1024 * 1024 + 1 },
    { name: 'channels.pdf', size: 200 * 1024 * 1024 + 1 },
  ]) {
    let calls = 0;
    const state = harness(['analyzeChannels'], {
      channelFile: { value: file },
      pharmaTranslatorApi: { analyzeChannels: () => { calls++; } },
    });
    await state.analyzeChannels();
    assert.equal(calls, 0);
    assert.equal(state.channelFile.value, null);
    assert.equal(state.channelsAnalyzing.value, false);
    assert.equal(state.notices.length, 1);
  }
});

test('补充渠道资料保留档案编辑、勾选和备注，并仅统计补充资料的命中数', async () => {
  const request = deferred();
  const state = harness(['analyzeChannels', 'confirmProfile'], {
    pharmaTranslatorApi: { analyzeChannels: () => request.promise },
    normalizeProject(data) {
      state.userNotes.value = data.user_notes;
      return data;
    },
  });
  const fields = [{ field_code: 'product_name', value: '识别品名', confirmed: false }];
  state.project.value.fields = fields;
  const pending = state.analyzeChannels();
  fields[0].value = '核对后的品名';
  fields[0].confirmed = true;
  state.userNotes.value.push({ text: '核对剂型' });
  state.confirmProfile(); // 资料识别未完成时不能并发提交档案。
  const hits = [{ text: '药店', source_label: '说明书' }];
  request.resolve(envelope({
    project_id: 'a', fields: [], user_notes: [],
    dimensions: [{ dimension_id: 'channels', items: hits }],
    channel_analysis: { channels: [] },
  }));
  await pending;
  assert.equal(state.project.value.fields[0].value, '核对后的品名');
  assert.equal(state.project.value.fields[0].confirmed, true);
  assert.equal(state.userNotes.value[0].text, '核对剂型');
  assert.equal(state.project.value.dimensions[0].items, hits);
  assert.match(state.notices[0][0], /本次补充资料中未识别到/);
  assert.equal(state.notices[0][1], 'info');
});

function competitorHarness(names, overrides = {}) {
  return harness(names, {
    competitorCaps: { value: { just_api_configured: true, tik_api_configured: true } },
    competitorMode: { value: 'light' },
    competitorPlatforms: { value: ['douyin'] },
    competitorKeywords: { value: 'existing' },
    competitorBrands: { value: '' },
    competitorUrls: { value: '' },
    competitorPerKeyword: { value: 20 },
    competitorSocialCount: { value: 100 },
    competitorEcommerceCount: { value: 10 },
    competitorSupplementCompleted: { value: false },
    competitorSupplementPrepared: { value: false },
    competitorPlatformsEdited: { value: false },
    readOnly: { value: false },
    currentStep: { value: 4 },
    splitLines: (text) => text.split('\n').map((line) => line.trim()).filter(Boolean),
    sampleAssessment: { value: { sufficient: false, suggested_keywords: ['suggested'], suggested_platforms: ['ecommerce'] } },
    loadCompetitorCaps: async () => {},
    ...overrides,
  });
}

test('fill-suggestion button changes parameters without starting collection', async () => {
  let scans = 0;
  const state = competitorHarness(['applySampleSuggestions'], {
    competitorPlatforms: { value: ['douyin', 'xiaohongshu', 'taobao', 'jd'] },
    scanCompetitors: () => { scans++; },
  });
  await state.applySampleSuggestions(false);
  assert.equal(scans, 0);
  assert.equal(state.competitorKeywords.value, 'suggested\nexisting');
  assert.deepEqual(Array.from(state.competitorPlatforms.value), ['taobao', 'jd']);
  assert.equal(state.competitorSupplementPrepared.value, true);
  assert.equal(state.competitorAutoRunning.value, false);
  assert.match(pageSource, /@click="applySampleSuggestions\(false\)"\s*>\s*填入补采参数/);
  assert.match(pageSource, /@click="applySampleSuggestions\(true\)"\s*>\s*一键补采/);
});

test('competitor collection is locked while capabilities are loading', async () => {
  const caps = deferred();
  let scans = 0;
  const state = competitorHarness(['scanCompetitors'], {
    loadCompetitorCaps: () => caps.promise,
    pharmaTranslatorApi: { scanCompetitors: async () => { scans++; return envelope({ project_id: 'a' }); } },
  });
  const task = state.scanCompetitors();
  assert.equal(state.competitorScanning.value, true);
  assert.equal(await state.scanCompetitors(), false);
  caps.resolve();
  assert.equal(await task, true);
  assert.equal(scans, 1);
  assert.equal(state.competitorScanning.value, false);
});

test('competitor collection refreshes capability status after credentials are saved', async () => {
  let requestCount = 0;
  let state;
  state = competitorHarness(['scanCompetitors'], {
    competitorCaps: { value: { just_api_configured: false } },
    loadCompetitorCaps: async (force) => {
      assert.equal(force, true);
      requestCount++;
      state.competitorCaps.value = { just_api_configured: true };
    },
    pharmaTranslatorApi: {
      scanCompetitors: async () => envelope({ project_id: 'a' }),
    },
  });

  assert.equal(await state.scanCompetitors(), true);
  assert.equal(requestCount, 1);
});

test('competitor collection sends independently configured social and ecommerce counts', async () => {
  let request;
  const state = competitorHarness(['scanCompetitors'], {
    competitorPlatforms: { value: ['douyin', 'xiaohongshu', 'taobao', 'jd'] },
    competitorKeywords: { value: '产品名\n适应症' },
    competitorSocialCount: { value: 73 },
    competitorEcommerceCount: { value: 6 },
    pharmaTranslatorApi: {
      scanCompetitors: async (_projectId, payload) => {
        request = payload;
        return envelope({ project_id: 'a', competitor: { items: [] } });
      },
    },
  });

  assert.equal(await state.scanCompetitors(), true);
  assert.equal(request.mode, 'justone');
  assert.deepEqual(Array.from(request.platforms), ['douyin', 'xiaohongshu', 'taobao', 'jd']);
  assert.equal(request.social_count, 73);
  assert.equal(request.ecommerce_count, 6);
  assert.deepEqual(Array.from(request.keywords), ['产品名', '适应症']);
  assert.match(pageSource, /v-btn value="post"/);
  assert.match(pageSource, /v-btn value="comment"/);
  assert.match(pageSource, /v-btn value="product"/);
  assert.match(pageSource, /v-btn value="review"/);
  assert.doesNotMatch(pageSource, /v-btn value="question"|competitorEcommerceQuestions|含商品、评论与问答/);
  assert.match(pageSource, /competitorSocialPageItems/);
  assert.match(pageSource, /competitorEcommercePageItems/);
});

test('competitor collection fails closed when capability status cannot be loaded', async () => {
  let scans = 0;
  const state = competitorHarness(['scanCompetitors'], {
    competitorCaps: { value: null },
    loadCompetitorCaps: async () => {},
    pharmaTranslatorApi: { scanCompetitors: async () => { scans++; return envelope({ project_id: 'a' }); } },
  });

  assert.equal(await state.scanCompetitors(), false);
  assert.equal(scans, 0);
  assert.match(state.notices[0][0], /无法读取 Just API 配置状态/);
});

test('competitor collection stops if the project changes during capabilities loading', async () => {
  const caps = deferred();
  let scans = 0;
  const state = competitorHarness(['scanCompetitors'], {
    loadCompetitorCaps: () => caps.promise,
    pharmaTranslatorApi: { scanCompetitors: async () => { scans++; } },
  });
  const task = state.scanCompetitors();
  state.resetProjectContext();
  state.project.value = null;
  caps.resolve();
  assert.equal(await task, false);
  assert.equal(scans, 0);
  assert.equal(state.notices.length, 0);
});

test('an old competitor flow does not unlock the new project flow', async () => {
  const scan = deferred();
  let analyzes = 0;
  const state = competitorHarness(['runCompetitorAutoFlow'], {
    scanCompetitors: () => scan.promise,
    analyzeCompetitors: () => { analyzes++; },
  });
  const task = state.runCompetitorAutoFlow();
  state.resetProjectContext();
  state.project.value = { project_id: 'b' };
  state.competitorAutoRunning.value = true;
  scan.resolve(true);
  await task;
  assert.equal(analyzes, 0);
  assert.equal(state.competitorAutoRunning.value, true);
});

test('nullable literature review fields are guarded in template expressions', () => {
  assert.doesNotMatch(pageSource, /claim\.(?:prior_review|ai_analysis)\./);
  assert.match(pageSource, /claim\.prior_review\?\.accepted/);
  assert.match(pageSource, /claim\.ai_analysis\?\.suggested_level/);
});


test('one click uses the edited platform, keyword and counts exactly once', async () => {
  let sent;
  let analyzes = 0;
  const state = competitorHarness(['applySampleSuggestions', 'runCompetitorAutoFlow', 'scanCompetitors'], {
    competitorPlatformsEdited: { value: true },
    competitorPlatforms: { value: ['douyin', 'taobao'] },
    competitorSocialCount: { value: 7 },
    competitorEcommerceCount: { value: 3 },
    pharmaTranslatorApi: {
      scanCompetitors: async (_, payload) => {
        sent = payload;
        return envelope({project_id: 'a', competitor: {scans: [{added: 0, updated: 1}]}});
      },
    },
    analyzeCompetitors: async () => { analyzes++; return true; },
  });
  await state.applySampleSuggestions(false);
  assert.deepEqual(Array.from(state.competitorPlatforms.value), ['douyin','taobao']);
  assert.equal(state.competitorSocialCount.value, 7);
  state.competitorPlatforms.value = ['xiaohongshu', 'jd'];
  state.competitorKeywords.value = '手动调整\n手动调整';
  await state.applySampleSuggestions(true);
  assert.deepEqual(Array.from(sent.platforms), ['xiaohongshu','jd']);
  assert.deepEqual(Array.from(sent.keywords), ['手动调整']);
  assert.equal(sent.one_click_supplement, true);
  assert.equal(sent.social_count, 7);
  assert.equal(sent.ecommerce_count, 3);
  assert.equal(analyzes, 1);
  assert.equal(state.competitorAutoRunning.value, false);
});

test('price refresh targets only both stores, no-op keeps selections and skips analysis', async () => {
  let sent;
  const original = {project_id:'a', competitor:{analysis:{gap_map:[{selected:true}]}}};
  const state = competitorHarness(['runCompetitorAutoFlow', 'scanCompetitors'], {
    project: { value: original },
    pharmaTranslatorApi: {
      scanCompetitors: async (_, payload) => {
        sent = payload;
        return envelope({project_id:'a', competitor:{scans:[{added:0,updated:0}], warnings:[]}});
      },
    },
    analyzeCompetitors: () => assert.fail('no changed samples'),
  });
  await state.runCompetitorAutoFlow(true, true);
  assert.deepEqual(Array.from(sent.platforms), ['taobao', 'jd']);
  assert.equal(sent.one_click_supplement, true);
  assert.deepEqual(state.competitorPlatforms.value, ['douyin']);
  assert.equal(state.project.value.competitor.analysis.gap_map[0].selected, true);
  assert.equal(state.notices[0][1], 'warning');
});

test('filters, pagination and persisted supplement status follow the selected project', async () => {
  const { ref, computed, watch, nextTick } = await import('vue');
  const fragment = script.slice(script.indexOf('const competitorAnalysis = computed('),
    script.indexOf('const samplePlatformSummary = computed('));
  const items = Array.from({length: 51}, (_, index) => ({platform:'douyin', kind:'post',item_id:String(index)}));
  items.push({platform:'xiaohongshu', kind:'post'}, {platform:'douyin',kind:'comment'},
    {platform:'taobao',kind:'question'}, {platform:'jd',kind:'review'},
    {platform:'taobao',kind:'product'}, {platform:'jd',kind:'product'});
  const competitor = ref({items, social_items:[], ecommerce_items:[], analysis:{
    formula_templates:[{platform:'jd'},{platform:'douyin'}], platform_strategy:[{platform:'taobao'}],
    sample_assessment:{sufficient:false,supplement_completed:true},
  }});
  const state = {ref, computed, watch, competitor, project:ref({project_id:'a'})};
  const names = ['competitorSocialPlatform','competitorSocialPage','competitorEcommercePlatform',
    'competitorSocialPageItems','competitorSocialComments','competitorEcommercePageItems',
    'competitorEcommerceItems', 'competitorEcommerceCounts',
    'competitorEcommerceKind','competitorSupplementCompleted','competitorReportGroups'];
  const js = ts.transpileModule(fragment, {compilerOptions:{target:ts.ScriptTarget.ES2022}}).outputText;
  vm.runInNewContext(js + '\nglobalThis.model = {' + names.join(',') + '}',state);
  const model = state.model;
  assert.equal(model.competitorEcommerceItems.value.length, 3);
  assert.equal(model.competitorEcommerceCounts.value.taobao, 1);
  competitor.value.ecommerce_items = items.filter(item => ['jd', 'taobao'].includes(item.platform));
  assert.equal(model.competitorEcommerceItems.value.length, 3);
  assert.equal(model.competitorEcommerceCounts.value.taobao, 1);
  model.competitorSocialPage.value = 2;
  assert.equal(model.competitorSocialPageItems.value.length,2);
  model.competitorSocialPlatform.value = 'xiaohongshu';
  model.competitorEcommercePlatform.value = 'jd';
  await nextTick();
  assert.equal(model.competitorSocialPage.value,1);
  assert.equal(model.competitorSocialPageItems.value.length,1);
  assert.equal(model.competitorSocialComments.value.length,0);
  assert.equal(model.competitorEcommercePageItems.value.length,1);
  model.competitorEcommerceKind.value = 'review';
  assert.equal(model.competitorEcommercePageItems.value[0].platform,'jd');
  assert.equal(model.competitorReportGroups.value[0].templates[0].platform,'douyin');
  assert.equal(model.competitorReportGroups.value[1].strategies[0].platform,'taobao');
  assert.equal(model.competitorSupplementCompleted.value,true);
  competitor.value.analysis_stale = true;
  assert.equal(model.competitorSupplementCompleted.value,false);
});


test('manual keywords survive a full suggestion list and repeat scans keep one-click behavior', async () => {
  const calls = [];
  const state = competitorHarness(['applySampleSuggestions', 'handleCompetitorScan'], {
    competitor: { value: {items: [{item_id:'c001'}]} },
    competitorAutoRun: { value: true },
    competitorKeywords: {value:'自选词一\n自选词二'},
    sampleAssessment: { value: {sufficient:false, suggested_keywords: Array.from({length:8},(_,i) => '新词'+i)} },
    runCompetitorAutoFlow: async (supplement) => { calls.push(supplement); },
  });
  await state.applySampleSuggestions(false);
  const terms = state.competitorKeywords.value.split('\n');
  assert.equal(terms.length,8);
  assert.deepEqual(terms.slice(-2),['自选词一','自选词二']);
  state.competitorSupplementPrepared.value = false;
  state.handleCompetitorScan();
  assert.deepEqual(calls,[true]);
});

test('a recovered request without a new scan cannot trigger analysis', async () => {
  const project = {project_id:'a',competitor:{scans:[{scan_id:'prior',added:10}]}};
  const state = competitorHarness(['scanCompetitors'], {
    project: {value:project},
    pharmaTranslatorApi:{scanCompetitors:async()=>envelope(project)},
  });
  assert.equal(await state.scanCompetitors(true),false);
  assert.equal(state.notices.at(-1)[1],'warning');
});


test('只补采未达标的社交平台，沿用原关键词并按缺额请求', async () => {
  let request;
  const state = competitorHarness(['scanCompetitors'], {
    project: {value: {project_id: 'a', competitor: {scans: [
      {scan_id: 'previous', keywords: ['睡眠体验'], brands: ['品牌']},
    ]}}},
    pharmaTranslatorApi: {
      scanCompetitors: async (_, body) => {
        request = body;
        return envelope({project_id: 'a', competitor: {scans: [{scan_id: 'new', added: 4}]}});
      },
    },
  });
  assert.equal(await state.scanCompetitors(true, false, {platform: 'xiaohongshu', count: 54}), true);
  assert.equal(request.one_click_supplement, true);
  assert.equal(request.social_count, 54);
  assert.deepEqual(Array.from(request.platforms), ['xiaohongshu']);
  assert.deepEqual(Array.from(request.keywords), ['睡眠体验']);
  assert.deepEqual(Array.from(request.brands), ['品牌']);
});

test('补分析保留人工勾选、优先级和已选原话，不启动采集', async () => {
  const previous = {
    incomplete_groups: ['竞品信号'],
    gap_map: [{scene: '夜间困扰', item_ids: ['c1'], selected: false, priority: ''},
              {scene: '工作', item_ids: ['c2'], selected: true, priority: 'P0'}],
    user_voices: [{item_id:'c1'}, {item_id:'c2'}],
  };
  const recovered = {
    gap_map: previous.gap_map.map((gap) => ({...gap, selected:true, priority:'P1'})),
    user_voices: previous.user_voices,
  };
  const state = competitorHarness(['analyzeCompetitors'], {
    project: {value: {project_id: 'a', competitor: {analysis: previous}}},
    competitorVoiceImports: {value: ['c2']}, competitorOurPrice: {value: ''},
    competitorGaps: {value: recovered.gap_map}, competitorAnalysis: {value: recovered},
    activeStep: {value:4}, competitorPreviewId: {value:''}, prepareGapSelection() {},
    pharmaTranslatorApi: {
      analyzeCompetitors: async () => envelope({project_id:'a', competitor:{analysis: recovered}}),
    },
  });
  assert.equal(await state.analyzeCompetitors(), true);
  assert.deepEqual(recovered.gap_map, previous.gap_map);
  assert.deepEqual(Array.from(state.competitorVoiceImports.value), ['c2']);
  state.readOnly.value = true;
  assert.equal(await state.analyzeCompetitors(), false);
  assert.equal(state.normalized.length, 1);
});

test('analysis without a verified new gap keeps prior selections and voice imports', async () => {
  const original = {
    project_id: 'a',
    competitor: {
      analysis_stale: true,
      analysis: {
        gap_map: [
          {gap_id: 'G-old-1', theme: '夜间困扰', selected: false, priority: '', suggested_priority: 'P1'},
          {gap_id: 'G-old-2', theme: '工作影响', selected: true, priority: 'P0', suggested_priority: 'P1'},
        ],
        user_voices: [{item_id: 'c-old', quote: '旧原话'}],
      },
    },
  };
  const imports = ['c-old'];
  const state = competitorHarness(['analyzeCompetitors'], {
    project: {value: original},
    competitorOurPrice: {value: ''},
    competitorVoiceImports: {value: imports},
    pharmaTranslatorApi: {
      analyzeCompetitors: async () => envelope({
        project_id: 'a',
        competitor: {
          analysis_preserved: true,
          analysis_stale: true,
          analysis: {
            incomplete_groups: ['缺口地图', '样本评估与用户原话'],
            gap_map: [
              {gap_id: 'G-new-1', theme: '不同编号的新缺口', selected: false, priority: '', suggested_priority: 'P1'},
            ],
            user_voices: [{item_id: 'c-new', quote: '未核实原话'}],
          },
        },
      }),
    },
  });

  assert.equal(await state.analyzeCompetitors(), false);
  assert.equal(state.project.value, original);
  assert.deepEqual(
    Array.from(state.project.value.competitor.analysis.gap_map, gap => [gap.gap_id, gap.selected, gap.priority]),
    [['G-old-1', false, ''], ['G-old-2', true, 'P0']],
  );
  assert.deepEqual(Array.from(state.competitorVoiceImports.value), ['c-old']);
  assert.equal(state.normalized.length, 0);
  assert.equal(state.notices.at(-1)[1], 'info');
});

test('literature restrictions remain unselectable after removal of the scene evidence gate', () => {
  assert.doesNotMatch(pageSource, /openLiteratureRetryFromEvidenceGate/);
  assert.match(pageSource, /:disabled="literatureBusy \|\| !canAcceptLiteratureClaim\(claim\)"/);
  assert.match(pageSource, /限制性提示（不作为适用人群）/);
});


test('literature selection, copy and signoff exclude restrictions even with stale selections', async () => {
  const { computed, reactive } = await import('vue');
  const restriction = reactive({
    claim_id: 'F17', restrictive_audience: true, accepted: true,
    evidence_level: 'weak', citations: [{ excerpt: '孕妇慎用' }],
  });
  const rows = reactive([
    restriction,
    { ...restriction, claim_id: 'F18', evidence_level: 'strong' },
    { claim_id: 'F21', evidence_level: 'weak', citations: [{ excerpt: '成年人' }] },
    { claim_id: 'F22', evidence_level: 'weak', citations: [], source_text: '说明书原文' },
    { claim_id: 'F23', evidence_level: 'none', citations: [{ excerpt: '未核实' }] },
  ]);
  let submitted;
  let copied;
  const state = {
    computed,
    readOnly: { value: false }, currentStep: { value: 3 }, activeStep: { value: 3 },
    literatureClaims: { value: rows }, visibleLiteratureClaims: { value: rows },
    literatureLevelDrafts: { value: {} }, legacyLeafletNotes: { value: null },
    literatureMatched: { value: true }, literatureSourcesLocked: { value: false },
    literatureKbChanged: { value: false }, literatureBusy: { value: true },
    literatureSigner: { value: { name: '复核员', title: '医学部' } },
    literatureSignerQualified: { value: true }, literatureChecklistDone: { value: true },
    literatureChecklist: { value: {} }, project: { value: {} },
    runAction: async (_, payload) => { submitted = payload.claims; },
    formatClaimsWithFootnotes: (items) => { copied = items; return '卖点'; },
    copyToClipboard: async () => true, notify() {},
  };
  const fragment = [
    ...['claimFromLeaflet', 'claimHasEvidence', 'literatureCitations', 'confirmLiterature', 'copyLiteratureClaims']
      .map((name) => functions.get(name)),
    script.slice(script.indexOf('function literatureClaimDisplayText('), script.indexOf('const batchChannelOptions =')),
    'globalThis.review = { acceptedLiteratureCount, canConfirmLiterature };',
  ].join('\n');
  vm.runInNewContext(ts.transpileModule(fragment, { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText, state);
  assert.equal(state.autoAcceptLiteratureClaims(), 2);
  assert.deepEqual(rows.map((row) => row.accepted), [false, false, true, true, false]);
  state.toggleAllClaimsAccepted();
  restriction.accepted = true;
  assert.equal(state.review.acceptedLiteratureCount.value, 0);
  assert.equal(state.review.canConfirmLiterature.value, false);
  state.toggleAllClaimsAccepted();
  assert.deepEqual(rows.map((row) => row.accepted), [false, false, true, true, false]);
  restriction.accepted = true;
  rows[3].accepted = false;
  await state.copyLiteratureClaims();
  assert.equal(copied, undefined);
  state.literatureBusy.value = false;
  await state.copyLiteratureClaims();
  assert.deepEqual(Array.from(copied, (row) => row.claim_id), ['F21']);
  await state.confirmLiterature();
  assert.deepEqual(Array.from(submitted, (row) => row.accepted), [false, false, true, false, false]);
});

test('literature presents only source matching and groups the review table by claim type', () => {
  const step = pageSource.slice(pageSource.indexOf('id="literature-step"'), pageSource.indexOf('id="competitor-step"'));
  assert.doesNotMatch(step, /三元组|深度档|knowledge_graph|retryLiteratureTriples|无有效证据，禁止用于内容生成/);
  assert.match(step, /标准档可在线检索 PubMed/);
  const guide = step.slice(step.indexOf('class="evidence-guide"'), step.indexOf('</section>', step.indexOf('class="evidence-guide"')));
  assert.doesNotMatch(guide, /无证据/);
  assert.match(step, /<tbody v-for="category in literatureClaimGroups"/);
  assert.match(step, /scope="rowgroup"/);
  assert.match(step, /v-for="claim in category.items"/);
  assert.match(step, /v-model="claim.accepted"/);
  assert.match(step, /copyLiteratureClaims\(claim\)/);
  assert.match(step, /value="none">无证据/);
});

test('completed literature steps allow group controls through the capture guard and still block edits', () => {
  const notices = [];
  const state = { viewingDoneStep: { value: true }, notify: (message) => notices.push(message) };
  const guard = script.slice(script.indexOf('const VIEW_ALLOWED_SELECTOR'), script.indexOf('const retryDialog ='));
  vm.runInNewContext(ts.transpileModule(guard, {compilerOptions: {target: ts.ScriptTarget.ES2022}}).outputText, state);
  const section = pageSource.slice(pageSource.indexOf('id="literature-step"'), pageSource.indexOf('id="competitor-step"'));
  const buttons = [...section.matchAll(/<(?:v-btn|button)\s+((?:"[^"]*"|[^">])*)>/g)].map((match) => match[1]);
  const allowed = (action, type) => {
    const attrs = buttons.find((button) => button.includes('@click="' + action + '"'));
    assert.ok(attrs, action);
    // An icon or label inside a button resolves to the same closest button.
    const target = {
      closest(selector) {
        return selector.split(', ').some((rule) =>
          rule === 'button' || (rule === '[data-view-allowed]' && /\bdata-view-allowed\b/.test(attrs))
        ) ? this : null;
      },
    };
    let prevented = false;
    let stopped = false;
    state.guardViewOnly({
      type, target,
      preventDefault() { prevented = true; },
      stopPropagation() { stopped = true; },
    });
    return !prevented && !stopped;
  };
  for (const action of [
    'toggleLiteratureGroup(category.type)', 'toggleAllLiteratureGroups',
    'openLiteratureGroup(group.type)', "focusLiteratureSection('literature-categories')",
  ]) {
    assert.ok(allowed(action, 'mousedown'), action);
    assert.ok(allowed(action, 'click'), action);
  }
  assert.deepEqual(notices, []);
  for (const action of ['runLiteratureMatch', 'toggleAllClaimsAccepted', 'confirmLiterature']) {
    assert.equal(allowed(action, 'click'), false, action);
  }
  assert.equal(notices.length, 3);
  state.viewingDoneStep.value = false;
  assert.ok(allowed('runLiteratureMatch', 'click'));
});

test('literature groups fold independently, preserve choices and reopen on navigation', async () => {
  const {ref, computed, watch, nextTick} = await import('vue');
  const types = ['ingredients', 'efficacy', 'audience', 'endorsement'];
  const groups = types.map((type, index) => ({type, items: [{accepted: index % 2 === 0}]}));
  const before = JSON.stringify(groups);
  const targets = [];
  const state = {
    ref, computed, watch, nextTick, literatureClaimGroups: ref(groups),
    project: ref({project_id: 'a'}), literature: ref({matched_at: 'first'}),
    focusLiteratureSection: (id) => targets.push(id),
  };
  const fragment = script.slice(script.indexOf('type LiteratureGroupType ='), script.indexOf('function focusLiteratureSection('));
  vm.runInNewContext(ts.transpileModule(fragment, {compilerOptions: {target: ts.ScriptTarget.ES2022}}).outputText +
    '\nglobalThis.closed = collapsedLiteratureGroups; globalThis.allClosed = allLiteratureGroupsCollapsed;', state);
  const closed = () => Array.from(state.closed.value);
  assert.deepEqual(closed(), []);
  for (const type of types) {
    state.toggleLiteratureGroup(type);
    assert.deepEqual(closed(), [type]);
    state.toggleLiteratureGroup(type);
    assert.deepEqual(closed(), []);
  }
  state.toggleAllLiteratureGroups();
  assert.equal(state.allClosed.value, true);
  await state.openLiteratureGroup('efficacy');
  assert.deepEqual(targets, ['literature-group-efficacy']);
  assert.deepEqual(closed(), ['ingredients', 'audience', 'endorsement']);
  state.toggleAllLiteratureGroups();
  state.toggleAllLiteratureGroups();
  assert.deepEqual(closed(), []);
  state.toggleLiteratureGroup('ingredients');
  state.project.value = {project_id: 'a'};
  await nextTick();
  assert.deepEqual(closed(), ['ingredients']);
  state.literature.value.matched_at = 'second';
  await nextTick();
  assert.deepEqual(closed(), []);
  state.toggleAllLiteratureGroups();
  state.project.value = {project_id: 'b'};
  await nextTick();
  assert.deepEqual(closed(), []);
  assert.equal(JSON.stringify(groups), before);
  assert.match(pageSource, /:aria-expanded="!collapsedLiteratureGroups.has\(category.type\)"/);
  assert.match(pageSource, /v-show="!collapsedLiteratureGroups.has\(category.type\)"/);
  assert.match(pageSource, /@click="toggleLiteratureGroup\(category.type\)"/);
});

test('literature shows the count rules once and keeps the separate signed archive', () => {
  assert.doesNotMatch(pageSource, /literature-redlines|scrollToRedlines|不可用卖点库|复用已匹配的引用/);
  assert.match(pageSource, /查看企业红线清单/);
  assert.match(pageSource, /2 条及以上独立证据支持/);
  assert.match(pageSource, /仅 1 条有效证据/);
  assert.match(pageSource, /同一文献的多页、切片或重复上传只计 1 条/);
  assert.match(pageSource, /claim\.evidence_summary\.documents/);
  assert.match(pageSource, /知网（CNKI）、万方、药典、国家标准/);
  assert.equal(pageSource.match(/\{\{ literature\.tier_notice \}\}/g)?.length, 1);
  assert.match(pageSource, /claim\.evidence_level !== "none" &&/);
});


test('a matched project permits new sources, an empty KB choice and invalidates stale results after append', async () => {
  const {ref, computed} = await import('vue');
  const fragment = script.slice(script.indexOf('const literatureSourcesLocked = computed('),
    script.indexOf('const evidenceSortRank:'));
  const model = {computed, project:ref({project_id:'a'}), currentStep:ref(3), readOnly:ref(false),
    literature:ref({matched_at:'matched',kb_ids:['one']}), selectedKbIds:ref(['one']),
    actionLoading:ref(false), openingProjectId:ref(''), literatureBusy:ref(false), literatureTier:ref('light')};
  vm.runInNewContext(ts.transpileModule(fragment, {compilerOptions:{target:ts.ScriptTarget.ES2022}}).outputText +
    '\nglobalThis.locked=literatureSourcesLocked;globalThis.kbChanged=literatureKbChanged;', model);
  assert.equal(model.locked.value, false);
  assert.equal(model.kbChanged.value, false);
  model.literatureTier.value='standard';
  assert.equal(model.kbChanged.value, true);
  model.literatureTier.value='light';
  model.selectedKbIds.value=[];
  assert.equal(model.kbChanged.value, true);
  model.literatureBusy.value=true;
  assert.equal(model.locked.value, true);
  model.literatureBusy.value=false;
  model.currentStep.value=4;
  assert.equal(model.locked.value, true);
  const state=harness(['uploadLiterature','runLiteratureMatch'], {
    pharmaTranslatorApi:{
      uploadLiterature:async()=>envelope({project_id:'a',literature:{matched_at:null,sources_changed:true,documents:[{},{}]}}),
      matchLiterature:async(_,params)=>{
        assert.deepEqual(Array.from(params.kbIds),[]);
        return envelope({project_id:'a',literature:{matched_at:'after',kb_ids:[],documents:[{},{}]}});
      },
    },
  });
  await state.uploadLiterature();
  assert.equal(state.project.value.literature.documents.length,2);
  assert.equal(state.literatureFiles.value.length,0);
  assert.equal(state.project.value.literature.matched_at,null);
  await state.runLiteratureMatch();
  assert.equal(state.project.value.literature.matched_at,'after');
  assert.match(pageSource,/本地知识库（可选）/);
  assert.match(pageSource,/v-model="selectedKbIds"[^>]+clearable[^>]+closable-chips/);
  assert.match(pageSource,/追加上传/);
  assert.doesNotMatch(pageSource,/企业文献与本地知识库来源已锁定/);
});

test('旧术语迁移保留电商和社交快照、用户原话和说明书证据', () => {
  const { purgeLegacyEndorsement } = harness(['purgeLegacyEndorsement'], {
    LEGACY_ENDORSEMENT_PHRASES: [['医师背书', '批准文号']],
  });
  const original = '医师背书在哪里可以查到？';
  const result = purgeLegacyEndorsement({
    label: '医师背书',
    items: [
      { item_id: 'a', kind: 'review', text: original },
      { item_id: 'b', kind: 'comment', text: original },
    ],
    user_voices: [{ voice_id: 'a', text: original }, { item_id: 'b', quote: original }],
    source_text: original,
    excerpt: original,
  });
  assert.equal(result.label, '批准文号');
  for (const sample of [...result.items, ...result.user_voices]) {
    assert.equal(sample.text || sample.quote, original);
  }
  assert.equal(result.source_text, original);
  assert.equal(result.excerpt, original);
});
