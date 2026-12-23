import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const pageSource = await readFile(
  new URL("../src/views/PharmaTranslatorPage.vue", import.meta.url),
  "utf8",
);
const apiSource = await readFile(
  new URL("../src/api/pharmaTranslator.ts", import.meta.url),
  "utf8",
);

test("removed source and audit panels leave no markup or dedicated styles", () => {
  assert.doesNotMatch(pageSource, /识别原文与页码|审计记录与版本/);
  assert.doesNotMatch(
    pageSource,
    /source-audit-panels|ocr-pages|audit-list|audit-item/,
  );
});

test("panel removal preserves source evidence and audit data contracts", () => {
  assert.match(apiSource, /page_no: number/);
  assert.match(apiSource, /source_text: string/);
  assert.match(apiSource, /audit_events: PharmaAuditEvent\[\]/);
  assert.match(apiSource, /version_history\?: Array<Record<string, unknown>>/);
  assert.match(pageSource, /version_history: data\.version_history \|\| \[\]/);
  assert.match(pageSource, /audit_events: data\.audit_events \|\| \[\]/);
  assert.match(pageSource, /project\.value\?\.audit_events \|\| \[\]/);
  assert.match(pageSource, /!field\.source_text\.trim\(\)/);
});

test("panel removal preserves final approval audit chain and project history", () => {
  assert.match(pageSource, /v-if="auditChain\.length"/);
  assert.match(pageSource, /v-for="row in auditChain"/);
  assert.match(pageSource, /project\.value\?\.audit_chain \|\| \[\]/);
  assert.match(pageSource, /if \(auditChainGaps\.value\.length\)/);
  assert.match(pageSource, /key === "audit_chain" && auditChainGaps\.value\.length/);
  assert.match(pageSource, /@click="submitFinalApprove"/);
  assert.match(pageSource, /最近项目/);
  assert.match(pageSource, /await loadHistory\(\)/);
});

test("renders the six visible workflow steps with scene generation between competitor scan and compliance", () => {
  for (const title of [
    "品名与说明书",
    "多维拆解",
    "文献验证",
    "竞品扫描",
    "场景生成",
    "合规过滤",
    "搜索词与优先级",
    "医学确认",
    "内容与审批",
  ]) {
    assert.match(pageSource, new RegExp(`title: "${title}"`));
  }
  const stepsBody = pageSource.slice(
    pageSource.indexOf("const workflowSteps = ["),
    pageSource.indexOf("const productTypes"),
  );
  assert.equal((stepsBody.match(/\btitle: "/g) || []).length, 9);
  assert.deepEqual([...stepsBody.matchAll(/\bstep: (\d+)/g)].map((match) => Number(match[1])), [1, 2, 3, 4, 5, 6, 7, 8, 9]);
  assert.match(stepsBody, /场景生成/);
  assert.ok(
    stepsBody.indexOf('title: "文献验证"') <
      stepsBody.indexOf('title: "竞品扫描"') &&
      stepsBody.indexOf('title: "竞品扫描"') <
        stepsBody.indexOf('title: "合规过滤"') &&
      stepsBody.indexOf('title: "合规过滤"') <
        stepsBody.indexOf('title: "搜索词与优先级"'),
  );
  assert.match(pageSource, /六步工作流/);
  assert.match(pageSource, /visibleWorkflowSteps = workflowSteps\.filter/);
  assert.match(pageSource, /activeStep === 5"/);
  assert.match(pageSource, /id="scene-step"/);
  assert.match(
    pageSource,
    /String\(displayStepNo\(currentStep\)\)\.padStart\(2, "0"\)/,
  );
  assert.match(
    pageSource,
    /String\(visibleWorkflowSteps\.length\)\.padStart\(2, "0"\)/,
  );
  assert.doesNotMatch(pageSource, /\}\}\/8 /);
  assert.match(pageSource, /Math\.min\(9,/);
  assert.doesNotMatch(pageSource, /Math\.min\(8,/);
  for (const step of [5, 6, 7, 8, 9]) {
    assert.match(pageSource, new RegExp(`activeStep === ${step}"`));
  }
  assert.match(
    pageSource,
    /currentStep\.value === 9 &&\s*approvalDone\("market"\)/,
  );
  assert.match(pageSource, /project\.value\?\.workflow\?\.current_step/);
  assert.doesNotMatch(pageSource, /activeTab\.value === 'keywords'/);
});

test("step 6 compliance filter runs three-tier filtering and compliance sign-off", () => {
  assert.match(apiSource, /runComplianceFilter/);
  assert.match(
    apiSource,
    /\/pharma-translator\/projects\/\$\{projectId\}\/compliance-filter\/run/,
  );
  assert.match(apiSource, /["']confirm_compliance_filter["']/);
  assert.match(apiSource, /compliance_filter\?: ComplianceFilterState/);
  assert.match(
    pageSource,
    /pharmaTranslatorApi\.runComplianceFilter\(projectId, \{/,
  );
  assert.match(pageSource, /"confirm_compliance_filter"/);
  for (const marker of [
    "合规过滤",
    "🔴 一级 红线拦截",
    "🟡 二级 谨慎标记",
    "🟢 三级 建议替换",
    "❌ 删除，无替换",
    "品牌存量",
    "竞品样本",
    "处方药禁止大众媒体广告，只能走患者管理路径",
    "合规部确认并进入下一步",
    "AI 搜索交叉验证",
    "省级药品监督管理部门",
  ]) {
    assert.ok(pageSource.includes(marker), marker);
  }
  const confirmBody = pageSource.slice(
    pageSource.indexOf("function confirmComplianceFilter"),
    pageSource.indexOf("function ticketAnswerDraft"),
  );
  for (const key of [
    "signer_name",
    "signer_title",
    "reviews",
    "disposals",
    "ad_review_schedule",
    "apply_date",
  ]) {
    assert.match(confirmBody, new RegExp(key));
  }
  assert.match(confirmBody, /includes\("合规"\)/);
  assert.match(confirmBody, /filterPendingReviewCount/);
  assert.match(pageSource, /ticket\.scope !== "compliance_filter"/);
  assert.match(pageSource, /step === 6 \|\| step === 9/);
});

test("competitor scan step exposes three collection tiers and P0/P1 gap confirmation", () => {
  assert.match(pageSource, /竞品内容扫描（基于真实数据）/);
  assert.match(pageSource, /confirm_competitor/);
  assert.match(apiSource, /scanCompetitors/);
  assert.match(apiSource, /analyzeCompetitors/);
  for (const marker of [
    "P0",
    "P1",
    "gap_map",
    "pricing_advice",
    "user_voices",
    "platform_strategy",
  ]) {
    assert.match(pageSource, new RegExp(marker));
  }
});

test("workflow API sends action data and comment to the backend contract", () => {
  assert.match(
    apiSource,
    /\/pharma-translator\/projects\/\$\{projectId\}\/workflow\/actions/,
  );
  assert.match(apiSource, /\{ action, data, comment \}/);
  for (const action of [
    "confirm_profile",
    "confirm_dimensions",
    "confirm_competitor",
    "confirm_keywords",
    "confirm_evidence",
    "generate_contents",
    "market_confirm",
    "compliance_confirm",
    "final_approve",
    "rework",
    "terminate",
  ]) {
    assert.match(apiSource, new RegExp(`["']${action}["']`));
  }
});

test("client checks supported extensions and image/PDF size before upload", () => {
  for (const extension of ["jpg", "jpeg", "png", "webp", "pdf"]) {
    assert.ok(
      pageSource.includes(`"${extension}"`) ||
        pageSource.includes(`'${extension}'`),
    );
  }
  assert.ok(pageSource.includes("200 * 1024 * 1024"));
  assert.ok(pageSource.includes("20 * 1024 * 1024"));
  assert.ok(pageSource.includes("上传文件为空"));
});

test("evidence and content steps remain gated by confirmed source data", () => {
  assert.ok(pageSource.includes("claim.evidence_level"));
  assert.ok(pageSource.includes("claim.medical_confirmed"));
  assert.match(pageSource, /claims\.value\.some\(/);
  assert.match(pageSource, /无证据卖点不能进入内容白名单/);
  assert.match(pageSource, /hasBlockingRisk/);
  assert.match(pageSource, /RX 禁止大众媒体广告/);
  assert.match(pageSource, /只能走患者管理路径/);
});

test("content plan uses confirmed claims, competitor analysis and channels with gap and topic counts", () => {
  const summary = pageSource.slice(
    pageSource.indexOf('<header class="batch-report-hero">'),
    pageSource.indexOf('<p class="competitor-meta">', pageSource.indexOf('<header class="batch-report-hero">')),
  );
  assert.match(summary, /已确认卖点、竞品分析与现有渠道/);
  assert.match(summary, /contentBatch\.gap_count\s*\}\}\s*个内容缺口/);
  assert.doesNotMatch(summary, /scene_count|已确认场景/);
  assert.match(summary, /contentBatch\.topic_count\s*\}\}\s*个选题/);
  assert.match(summary, /contentBatch\.channels\.length\s*\}\}\s*个平台/);
  assert.doesNotMatch(summary, /覆盖一个月分发量/);
});

test("scene filtering keeps KB, expert tickets and sign-off without a second manual review API", () => {
  assert.match(apiSource, /\/compliance\/knowledge-base/);
  assert.match(apiSource, /\/compliance-filter\/run/);
  assert.doesNotMatch(apiSource, /\/compliance\/review/);
  assert.match(apiSource, /expert-tickets/);
  assert.match(pageSource, /signer_name/);
  assert.match(pageSource, /citation_covered: true/);
  assert.match(pageSource, /不可代签/);
  assert.match(pageSource, /中睿/);
  assert.match(pageSource, /pendingReviewCount/);
  for (const label of ["✅ 合规", "⚠️ 谨慎", "❌ 违规"]) {
    assert.ok(pageSource.includes(label), label);
  }
});

test("profile confirmation blocks empty, sourceless, and unconfirmed critical fields", () => {
  assert.ok(pageSource.includes("!field.value.trim()"));
  assert.ok(pageSource.includes("!field.source_text.trim()"));
  assert.ok(pageSource.includes("!field.confirmed"));
});

test("rework and termination require a non-empty comment", () => {
  assert.match(pageSource, /返工必须填写批注/);
  assert.match(pageSource, /终止必须填写原因/);
  assert.match(pageSource, /target_step: reworkTarget\.value/);
  assert.match(pageSource, /v-if="false" class="workflow-controls"/);
  assert.match(pageSource, /v-if="!isApproved"\s+color="error"/);
});

test("project switching resets platform selections and preserves manual keyword provenance", () => {
  const openProjectBody = pageSource.slice(
    pageSource.indexOf("async function openProject"),
    pageSource.indexOf("async function runAction"),
  );
  assert.match(openProjectBody, /resetProjectContext\(\)/);
  assert.match(pageSource, /manual_input: "人工输入"/);
  assert.match(pageSource, /manual_review: "人工校对"/);
  assert.match(apiSource, /\| "manual_input"/);
  assert.match(apiSource, /\| "manual_review"/);
});

test("dimension breakdown step is removed from the visible workflow", () => {
  assert.match(pageSource, /title: "多维拆解",[\s\S]{0,200}?hidden: true/);
  assert.doesNotMatch(pageSource, /activeStep === 2"/);
  assert.doesNotMatch(pageSource, /dimensionsLoading/);
  assert.doesNotMatch(pageSource, /autoGenerateDimensions/);
  assert.doesNotMatch(pageSource, /confirmDimensions/);
  assert.match(pageSource, /productType/);
  assert.match(pageSource, /pharmaTranslatorApi\.workflowAction\(/);
  assert.match(pageSource, /await loadHistory\(\)/);
  assert.match(pageSource, /产品档案已冻结，已进入文献来源/);
  assert.match(pageSource, /new Set\(\[2, 7, 8\]\)/);
  assert.doesNotMatch(pageSource, /sceneReworkReason|sceneReviewerName|sceneReviewChecks/);
});

test("workflow API keeps confirm_dimensions action for legacy payload compatibility", () => {
  assert.match(apiSource, /"confirm_dimensions"/);
});

test("literature step requires medical-department signoff with four-item checklist", () => {
  assert.match(pageSource, /人工确认节点 · 医学部签字/);
  assert.match(pageSource, /不可代签/);
  for (const key of [
    "claims_complete",
    "matches_valid",
    "levels_accurate",
    "redlines_complete",
  ]) {
    assert.match(pageSource, new RegExp(`key: "${key}"`));
  }
  assert.match(pageSource, /checklist: \{ \.\.\.literatureChecklist\.value \}/);
  assert.match(
    pageSource,
    /literatureSignerQualified\.value &&\s*literatureChecklistDone\.value/,
  );
  assert.match(pageSource, /🟢 强证据/);
  assert.match(pageSource, /ingredients: "🧪"/);
  assert.match(apiSource, /checklist\?: Record<string, boolean>/);
});

test("scene generation uses competitor evidence, deduplicated candidates, and real user voice anchors", () => {
  assert.match(pageSource, /SceneCandidate|PharmaSceneCandidate/);
  assert.match(pageSource, /generateSceneCandidates/);
  assert.match(pageSource, /confirmScenes/);
  assert.match(apiSource, /generateScenes/);
  assert.match(apiSource, /scenes\/generate/);
  for (const marker of [
    "根据竞品扫描结果自动生成生活场景",
    "优先提取高赞反馈",
    "内容缺口",
    "信任锚",
    "入场信号",
    "生活情境",
    "情绪痛点",
    "竞品缺口",
    "内容钩子",
    "用户原话锚点",
    "真实评论",
    "候选场景",
    "自动勾选排名靠前的场景",
    "竞品分析推导",
    "匹配说明书与已验证功效",
    "提取评论与扫描主题",
    "核对情绪痛点与竞品缺口",
    "反推种草内容与话术并去重",
    "重新生成场景",
    "确认重点场景，进入合规过滤",
  ]) {
    assert.ok(pageSource.includes(marker), marker);
  }
  assert.match(pageSource, /scene\.user_voices.*\.slice\(0, 6\)/);
  assert.match(pageSource, /sceneCandidates\.value\.filter\(sceneSelectable\)/);
  assert.match(pageSource, /selectedSceneCount\.value < sceneSelectionMin\.value/);
  assert.match(pageSource, /selectedSceneCount\.value > sceneSelectionMax\.value/);
  assert.doesNotMatch(pageSource, /sceneReviewSignerReady|scene-review-signoff/);
  assert.match(pageSource, /verifiedSceneClaims/);
  assert.match(pageSource, /priority === 'P0'/);
  assert.match(pageSource, /违规警示/);
  assert.match(pageSource, /channelCategories = \["医院", "药店", "诊所", "药品零售商", "药品批发商"\]/);
});

test("release package is removed without affecting preview, keyword or approval exports", () => {
  assert.doesNotMatch(apiSource, /delivery\.json|exportDelivery/);
  assert.doesNotMatch(pageSource, /交付包|exportDelivery/);
  assert.match(pageSource, /导出草稿关键词 CSV/);
  assert.match(pageSource, /@click="openReportPreview"/);
  for (const kind of ["approval-report.md", "approval.xlsx", "feishu-bitable.xlsx", "full-report.json"]) {
    assert.ok(pageSource.includes("exportApproval('" + kind + "')"));
  }
});

test("step 1 shows manufacturer fields and channels analysis card", () => {
  // 对症人群/适用人群字段已改为生产企业与药品上市许可持有人
  assert.doesNotMatch(pageSource, /fieldCodes: \["audience"\]/);
  assert.match(pageSource, /title: "生产企业与上市许可持有人"/);
  assert.match(pageSource, /fieldCodes: \["manufacturer", "mah"\]/);
  // 现有渠道卡片位于品名与说明书步骤内，可选上传 JPG/PNG/PDF 分析五类渠道
  const stepOneBody = pageSource.slice(
    pageSource.indexOf('v-if="activeStep === 1"'),
    pageSource.indexOf('id="literature-step"'),
  );
  assert.match(stepOneBody, /channels-panel/);
  assert.match(stepOneBody, /channel-category-row/);
  assert.match(stepOneBody, /品名与说明书.*自动识别渠道/);
  assert.match(stepOneBody, /暂未识别到明确的销售渠道/);
  assert.match(stepOneBody, /item\.source_label/);
  assert.match(stepOneBody, /补充渠道资料（可选/);
  assert.match(stepOneBody, /accept="\.jpg,\.jpeg,\.png,\.pdf"/);
  assert.match(stepOneBody, /@click="analyzeChannels"/);
  assert.match(pageSource, /渠道资料仅支持 JPG、PNG 和 PDF/);
  assert.ok(
    stepOneBody.indexOf("user-notes-panel") < stepOneBody.indexOf("channels-panel"),
  );
  assert.match(apiSource, /\/channels\/analyze/);
  assert.match(apiSource, /analyzeChannels/);
});
