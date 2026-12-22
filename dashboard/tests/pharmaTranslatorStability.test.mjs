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
  'complianceReviewing', 'ticketSubmitting', 'filterRunning', 'sceneGenerating',
];

function harness(names, overrides = {}) {
  const notices = [];
  const normalized = [];
  const clearedTimers = [];
  const timers = [];
  const state = {
    projectContext: 1,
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
    complianceKbIds: { value: [] },
    kbOptions: { value: [] },
    reviewProgress: { value: null },
    reviewProgressVersion: 0,
    reviewProgressRequests: new Set(),
    reviewTimer: undefined,
    filterKbIds: { value: [] },
    filterAiSearch: { value: true },
    canEditFilter: { value: true },
    forceFilterInventorySync: false,
    ticketAnswerDrafts: { value: { ticket: { answer: 'Answer', expertName: 'Expert' } } },
    MAX_LITERATURE_MB: 200,
    Date, Set, Promise,
    nextTick: (callback) => Promise.resolve().then(callback),
    setTimeout,
    clearInterval: (id) => clearedTimers.push(id),
    window: { setInterval: (callback) => { timers.push(callback); return timers.length; } },
    document: { querySelectorAll: () => [] },
    notify: (...args) => notices.push(args),
    extractError: (error) => error.message,
    normalizeProject: (data) => { normalized.push(data); return data; },
    autoAcceptLiteratureClaims: () => 1,
    filterInventoryPayload: () => [],
    selectComplianceFilterChecks() {},
    scrollToAnchor() {},
    ticketAnswerDraft: () => ({ answer: 'Answer', expertName: 'Expert' }),
    pharmaTranslatorApi: {},
    notices, normalized, clearedTimers, timers,
    ...overrides,
  };
  const declarations = [...new Set(['resetProjectContext', 'isCurrentProject', ...names])]
    .map((name) => { assert.ok(functions.has(name), name); return functions.get(name); });
  const { outputText } = ts.transpileModule(declarations.join('\n'), {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None },
  });
  vm.createContext(state);
  vm.runInContext(outputText, state);
  return state;
}

const operations = [
  ['analyzeChannels', 'analyzeChannels', 'channelsAnalyzing', []],
  ['uploadLiterature', 'uploadLiterature', 'literatureUploading', []],
  ['removeLiterature', 'deleteLiterature', 'literatureUploading', ['document']],
  ['runLiteratureMatch', 'matchLiterature', 'literatureMatching', []],
  ['runComplianceFilter', 'runComplianceFilter', 'filterRunning', []],
  ['answerComplianceTicket', 'answerComplianceTicket', 'ticketSubmitting', ['ticket']],
  ['runComplianceReview', 'runComplianceReview', 'complianceReviewing', []],
];

for (const [name, apiMethod, flag, args] of operations) {
  for (const outcome of ['success', 'error']) {
    test(`${name} ignores stale ${outcome} after reopening the same project`, async () => {
      const pending = deferred();
      const state = harness([name], {
        pollReviewProgress: async () => {},
        pharmaTranslatorApi: { [apiMethod]: () => pending.promise },
      });
      const task = state[name](...args);
      assert.equal(state[flag].value, true);
      state.resetProjectContext();
      const current = { project_id: 'a', marker: 'reopened' };
      state.project.value = current;
      state[flag].value = true;
      state.reviewTimer = 99;
      const cleared = state.clearedTimers.length;
      if (outcome === 'success') pending.resolve(envelope({ project_id: 'a', marker: 'stale' }));
      else pending.reject(new Error('Old request failed'));
      await task;
      assert.equal(state.project.value, current);
      assert.equal(state.normalized.length, 0);
      assert.equal(state.notices.length, 0);
      assert.equal(state[flag].value, true);
      assert.equal(state.clearedTimers.length, cleared);
      assert.ok(state.ticketAnswerDrafts.value.ticket);
    });
  }

  test(`${name} still applies current-project results`, async () => {
    const expected = { project_id: 'a', marker: 'updated', literature: { matched_at: 'after' } };
    const state = harness([name], {
      pollReviewProgress: async () => {},
      pharmaTranslatorApi: { [apiMethod]: async () => envelope(expected) },
    });
    await state[name](...args);
    assert.equal(state.project.value, expected);
    assert.equal(state.normalized.length, 1);
    assert.equal(state[flag].value, false);
    assert.equal(state.notices.length, 1);
  });
}

test('project context reset releases loading flags and clears review progress', () => {
  const state = harness([]);
  for (const name of busyFlags) state[name].value = true;
  state.imageLoading.value = 'content';
  state.reviewProgress.value = { running: true };
  state.reviewTimer = 7;
  assert.equal(state.resetProjectContext(), 2);
  for (const name of busyFlags) assert.equal(state[name].value, false, name);
  assert.equal(state.imageLoading.value, '');
  assert.equal(state.reviewProgress.value, null);
  assert.ok(state.clearedTimers.includes(7));
});

test('literature polling stops before fetching after switching projects', async () => {
  const callbacks = [];
  let fetches = 0;
  const state = harness(['pollLiteratureMatch'], {
    setTimeout: (callback) => callbacks.push(callback),
    pharmaTranslatorApi: { get: async () => { fetches++; return envelope({}); } },
  });
  const task = state.pollLiteratureMatch('a', 'before', 1);
  state.resetProjectContext();
  callbacks.shift()();
  assert.equal(await task, null);
  assert.equal(fetches, 0);
  assert.equal(state.normalized.length, 0);
});

test('literature polling discards a response received after a project switch', async () => {
  const pending = deferred();
  const state = harness(['pollLiteratureMatch'], {
    setTimeout: (callback) => callback(),
    pharmaTranslatorApi: { get: () => pending.promise },
  });
  const task = state.pollLiteratureMatch('a', 'before', 1);
  await Promise.resolve();
  state.resetProjectContext();
  pending.resolve(envelope({ project_id: 'a', literature: { matched_at: 'after' } }));
  assert.equal(await task, null);
  assert.equal(state.normalized.length, 0);
});

test('literature polling leaves drafts untouched until the matching result changes', async () => {
  let fetches = 0;
  const state = harness(['pollLiteratureMatch'], {
    setTimeout: (callback) => callback(),
    pharmaTranslatorApi: {
      get: async () => envelope({ project_id: 'a', literature: { matched_at: ++fetches === 1 ? 'before' : 'after' } }),
    },
  });
  const result = await state.pollLiteratureMatch('a', 'before', 1);
  assert.equal(fetches, 2);
  assert.equal(result.literature.matched_at, 'after');
  assert.equal(state.normalized.length, 1);
});

test('review progress polling permits only one pending request per project context', async () => {
  const pending = deferred();
  let calls = 0;
  const state = harness(['pollReviewProgress'], {
    complianceReviewing: { value: true },
    pharmaTranslatorApi: { complianceReviewProgress: () => { calls++; return pending.promise; } },
  });
  const task = state.pollReviewProgress('a', 1);
  await state.pollReviewProgress('a', 1);
  assert.equal(calls, 1);
  const expected = { running: true, logs: [] };
  pending.resolve(envelope(expected));
  await task;
  assert.equal(state.reviewProgress.value, expected);
  assert.equal(state.reviewProgressRequests.size, 0);
});

test('review progress polling can retry after a network failure', async () => {
  let calls = 0;
  const state = harness(['pollReviewProgress'], {
    complianceReviewing: { value: true },
    pharmaTranslatorApi: {
      complianceReviewProgress: async () => {
        if (++calls === 1) throw new Error('Offline');
        return envelope({ running: true });
      },
    },
  });
  await state.pollReviewProgress('a', 1);
  await state.pollReviewProgress('a', 1);
  assert.equal(calls, 2);
  assert.equal(state.reviewProgress.value.running, true);
});

test('late progress from a finished review does not replace a newer review', async () => {
  const oldResponse = deferred();
  const newResponse = deferred();
  let calls = 0;
  const state = harness(['pollReviewProgress'], {
    complianceReviewing: { value: true },
    pharmaTranslatorApi: {
      complianceReviewProgress: () => ++calls === 1 ? oldResponse.promise : newResponse.promise,
    },
  });
  const oldTask = state.pollReviewProgress('a', 1);
  state.reviewProgressVersion += 1;
  const newTask = state.pollReviewProgress('a', 1);
  assert.equal(calls, 2);
  const expected = { running: true, logs: ['Current review'] };
  newResponse.resolve(envelope(expected));
  await newTask;
  oldResponse.resolve(envelope({ running: false, logs: ['Old review'] }));
  await oldTask;
  assert.equal(state.reviewProgress.value, expected);
  assert.equal(state.reviewProgressRequests.size, 0);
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
  assert.match(pageSource, /claim\.restrictive_audience \|\| effectiveLevel\(claim\) === 'none'/);
  assert.match(pageSource, /限制性提示（不作为适用人群）/);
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
    actionLoading:ref(false), literatureMatching:ref(false), literatureUploading:ref(false)};
  vm.runInNewContext(ts.transpileModule(fragment, {compilerOptions:{target:ts.ScriptTarget.ES2022}}).outputText +
    '\nglobalThis.locked=literatureSourcesLocked;globalThis.kbChanged=literatureKbChanged;', model);
  assert.equal(model.locked.value, false);
  assert.equal(model.kbChanged.value, false);
  model.selectedKbIds.value=[];
  assert.equal(model.kbChanged.value, true);
  model.literatureUploading.value=true;
  assert.equal(model.locked.value, true);
  model.literatureUploading.value=false;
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
