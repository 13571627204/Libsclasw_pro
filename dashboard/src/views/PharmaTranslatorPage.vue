<template>
  <div class="pharma-page">
    <section class="hero-panel">
      <div class="hero-decor" aria-hidden="true">
        <span class="hero-orb hero-orb--a" />
        <span class="hero-orb hero-orb--b" />
        <svg class="hero-molecule" viewBox="0 0 240 240" fill="none">
          <g stroke="currentColor" stroke-width="1.4">
            <polygon points="120,40 155,60 155,100 120,120 85,100 85,60" />
            <polygon points="155,100 190,120 190,160 155,180 120,160 120,120" />
            <polygon points="85,100 120,120 120,160 85,180 50,160 50,120" />
            <line x1="120" y1="40" x2="120" y2="12" />
            <line x1="190" y1="160" x2="222" y2="178" />
            <line x1="50" y1="160" x2="18" y2="178" />
          </g>
          <g fill="currentColor">
            <circle cx="120" cy="12" r="5" />
            <circle cx="222" cy="178" r="5" />
            <circle cx="18" cy="178" r="5" />
            <circle cx="155" cy="100" r="3.5" />
            <circle cx="85" cy="100" r="3.5" />
            <circle cx="120" cy="160" r="3.5" />
          </g>
        </svg>
      </div>
      <div class="hero-main">
        <div class="hero-eyebrow">
          <v-icon icon="mdi-shield-check-outline" size="16" />
          原文追溯 · 六步工作流 · 人工审批后交付
        </div>
        <h1>药译言<em>·</em>药企 C 端内容翻译器</h1>
        <p>
          从说明书
          OCR、文献来源、竞品内容扫描、合规过滤到内容与合规审批，
          每个产品事实均须关联原文或已确认 Claim,系统不会补写无证据事实。
        </p>
        <ul class="hero-pillars">
          <li><v-icon icon="mdi-file-search-outline" size="16" />原文可追溯</li>
          <li><v-icon icon="mdi-flask-outline" size="16" />证据三色分级</li>
          <li><v-icon icon="mdi-scale-balance" size="16" />广告法合规过滤</li>
          <li><v-icon icon="mdi-account-check-outline" size="16" />多级人工审批</li>
        </ul>
      </div>
      <div class="hero-state">
        <span class="hero-state-label">{{
          project
            ? `项目 ${project.project_id.slice(0, 8).toUpperCase()}`
            : "新建项目"
        }}</span>
        <strong>{{ workflowStateLabel }}</strong>
        <div class="hero-state-step">
          <b>{{ String(displayStepNo(currentStep)).padStart(2, "0") }}</b>
          <span>/ {{ String(visibleWorkflowSteps.length).padStart(2, "0") }}</span>
        </div>
        <div class="hero-progress">
          <i
            :style="{
              width: `${Math.round((displayStepNo(currentStep) / visibleWorkflowSteps.length) * 100)}%`,
            }"
          />
        </div>
        <small>当前步骤 · {{ currentStepMeta.title }}</small>
      </div>
    </section>

    <nav class="workflow-strip" aria-label="六步业务流程">
      <button
        v-for="(step, index) in visibleWorkflowSteps"
        :key="step.title"
        type="button"
        :disabled="!canVisitStep(step.step)"
        :class="[
          'workflow-step',
          {
            active: activeStep === step.step,
            done: isStepDone(step.step),
            locked: !canVisitStep(step.step),
          },
        ]"
        @click="selectStep(step.step)"
      >
        <span>{{ isStepDone(step.step) ? "✓" : index + 1 }}</span>
        <div>
          <strong>{{ step.title }}</strong>
          <small>{{ step.subtitle }}</small>
        </div>
      </button>
    </nav>

    <div class="history-heading-actions workspace-actions">
      <v-btn
        color="primary"
        variant="tonal"
        prepend-icon="mdi-plus"
        @click="startNewProject"
        >新增项目</v-btn
      >
      <v-btn
        icon="mdi-refresh"
        variant="text"
        aria-label="刷新最近项目"
        :loading="loadingHistory"
        @click="loadHistory"
      />
    </div>

    <section v-if="!project || currentStep === 1" class="workspace-grid">
      <v-card class="surface-card upload-card" variant="flat">
        <div class="section-heading">
          <div>
            <span class="section-kicker">STEP 01</span>
            <h2>品名与说明书</h2>
            <p>
              支持 JPG、PNG、WEBP 和 PDF；客户端与服务端都会检查格式及大小。
            </p>
          </div>
          <v-chip color="primary" variant="tonal" size="small"
            >8 项关键字段强制复核</v-chip
          >
        </div>

        <div class="form-grid">
          <v-text-field
            v-model="productName"
            label="药品名称（可选）"
            placeholder="可留空，由图片自动识别"
            variant="outlined"
            prepend-inner-icon="mdi-pill"
            hide-details="auto"
          />
          <v-select
            v-model="productType"
            :items="productTypes"
            label="产品类型"
            variant="outlined"
            prepend-inner-icon="mdi-shape-outline"
            hide-details="auto"
          />
        </div>

        <div
          :class="[
            'drop-zone',
            {
              'drop-zone--active': dragging,
              'drop-zone--filled': selectedFile,
            },
          ]"
          @dragover.prevent="dragging = true"
          @dragleave.prevent="dragging = false"
          @drop.prevent="handleDrop"
          @click="fileInput?.click()"
        >
          <input
            ref="fileInput"
            type="file"
            accept=".jpg,.jpeg,.png,.webp,.pdf"
            hidden
            @change="handleFileInput"
          />
          <div class="drop-icon">
            <v-icon
              :icon="
                selectedFile
                  ? 'mdi-file-check-outline'
                  : 'mdi-cloud-upload-outline'
              "
              size="34"
            />
          </div>
          <template v-if="selectedFile">
            <strong>{{ selectedFile.name }}</strong>
            <span>{{ formatBytes(selectedFile.size) }} · 点击重新选择</span>
          </template>
          <template v-else>
            <strong>拖入说明书，或点击选择文件</strong>
            <span>建议页面完整、镜头垂直、光线均匀、文字清晰</span>
          </template>
        </div>

        <div class="upload-actions">
          <div class="privacy-note">
            <v-icon icon="mdi-lock-outline" size="18" />
            文件按当前登录用户隔离保存；不会用于公共模型训练。
          </div>
          <v-btn
            color="primary"
            size="large"
            variant="flat"
            prepend-icon="mdi-text-box-search-outline"
            :loading="analyzing"
            :disabled="!canAnalyze"
            @click="analyze"
          >
            开始识别并建立项目
          </v-btn>
        </div>
      </v-card>

      <v-card class="surface-card preview-card" variant="flat">
        <div class="section-heading section-heading--compact">
          <div>
            <span class="section-kicker">SOURCE</span>
            <h2>原始文件预览</h2>
          </div>
          <v-chip v-if="project" size="small" variant="tonal">
            {{ providerLabel(project.ocr_provider) }}
          </v-chip>
        </div>
        <div class="preview-stage">
          <template v-if="previewUrl">
            <iframe v-if="isPdf" :src="previewUrl" title="PDF 预览" />
            <img v-else :src="previewUrl" alt="说明书预览" />
          </template>
          <div v-else class="preview-empty">
            <v-icon icon="mdi-file-image-outline" size="54" />
            <strong>等待上传</strong>
            <span>识别后可在字段中查看页码、原文片段及置信度</span>
          </div>
        </div>
        <div v-if="project?.quality.warnings.length" class="quality-warnings">
          <div v-for="warning in project.quality.warnings" :key="warning.code">
            <v-icon icon="mdi-alert-outline" color="warning" size="18" />
            {{ warning.message }}
          </div>
        </div>
        <div v-else-if="project" class="quality-ok">
          <v-icon icon="mdi-check-circle-outline" color="success" size="18" />
          文件质量检查未发现已定义的明显问题
        </div>
      </v-card>
    </section>

    <nav v-if="project" class="result-scroll-controls" aria-label="当前步骤滚动">
      <v-btn
        v-show="showBackToTop"
        icon="mdi-arrow-up"
        color="primary"
        size="small"
        aria-label="回到开头"
        title="回到开头"
        @click="scrollToResultEdge('start')"
      />
      <v-btn
        v-show="showScrollToBottom"
        icon="mdi-arrow-down"
        color="primary"
        size="small"
        aria-label="滚动到当前步骤底部"
        title="滚动到当前步骤底部"
        @click="scrollToResultEdge('end')"
      />
    </nav>

    <section v-if="project" ref="resultSection" id="result-section-top" class="result-section">
      <div class="result-toolbar">
        <div class="result-toolbar-step" aria-hidden="true">
          <small>STEP</small>
          <b>{{ String(displayStepNo(activeStep)).padStart(2, "0") }}</b>
        </div>
        <div class="result-toolbar-main">
          <span class="section-kicker"
            >WORKFLOW V{{ project.workflow?.version || 1 }}</span
          >
          <h2>{{ project.product_name }} · {{ activeStepMeta.title }}</h2>
          <p>{{ activeStepMeta.description }}</p>
        </div>
        <div class="result-stats">
          <div>
            <strong>{{ filledFieldCount }}</strong
            ><span>已识别字段</span>
          </div>
          <div>
            <strong>{{ selectedKeywordCount }}</strong
            ><span>已选关键词</span>
          </div>
          <div>
            <strong>{{ confirmedClaimCount }}/{{ claims.length }}</strong
            ><span>医学确认卖点</span>
          </div>
        </div>
      </div>

      <nav class="result-step-nav" aria-label="步骤导航">
        <button
          type="button"
          class="result-step-nav-arrow"
          :disabled="!previousStep || !canVisitStep(previousStep)"
          aria-label="上一步"
          title="上一步"
          @click="previousStep && selectStep(previousStep)"
        >
          <v-icon icon="mdi-chevron-left" size="18" />
          <span>上一步</span>
        </button>
        <div class="result-step-nav-items">
          <button
            v-for="(step, index) in visibleWorkflowSteps"
            :key="step.step"
            type="button"
            :class="[
              'result-step-nav-item',
              {
                active: activeStep === step.step,
                done: isStepDone(step.step),
                locked: !canVisitStep(step.step),
              },
            ]"
            :disabled="!canVisitStep(step.step)"
            @click="selectStep(step.step)"
          >
            <span class="result-step-nav-no">{{
              isStepDone(step.step) ? "✓" : index + 1
            }}</span>
            <span class="result-step-nav-title">{{ step.title }}</span>
          </button>
        </div>
        <button
          type="button"
          class="result-step-nav-arrow"
          :disabled="atSceneSelection ? !canConfirmScenes : !nextStep || !canVisitStep(nextStep)"
          aria-label="下一步"
          :title="atSceneSelection ? '确认重点场景，进入合规过滤' : '下一步'"
          @click="atSceneSelection ? confirmScenes() : nextStep && selectStep(nextStep)"
        >
          <span>下一步</span>
          <v-icon icon="mdi-chevron-right" size="18" />
        </button>
      </nav>

      <v-alert
        v-if="isTerminated"
        class="status-alert"
        type="error"
        variant="tonal"
        title="项目已终止"
        text="历史记录与原始证据仍可查看，但不能继续生成或审批。"
      />
      <v-alert
        v-else-if="isApproved"
        class="status-alert"
        type="success"
        variant="tonal"
        title="项目已终审通过"
        text="可预览或导出全流程报告。上游事实如有变更，请重新审核。"
      />

      <v-alert
        v-if="viewingDoneStep && !isTerminated"
        class="status-alert"
        type="info"
        variant="tonal"
        title="已完成步骤 · 查看模式"
      >
        该步骤已完成，生成/提交等操作已锁定。如需重新执行。
        <template v-if="!readOnly" #append>
          <v-btn
            color="warning"
            variant="tonal"
            :loading="actionLoading"
            @click="openRetryDialog"
            >重试此步骤</v-btn
          >
        </template>
      </v-alert>

      <CompetitorSourceDialog
        v-if="competitorPreview"
        :item="competitorPreview"
        :items="competitor?.items || []"
        :platform="competitorPlatformLabel(competitorPreview.platform)"
        :kind="competitorKindLabel(competitorPreview.kind)"
        :collected="competitorPreview.collected_at ? formatDateTime(competitorPreview.collected_at) : ''"
        @close="competitorPreviewId = ''"
      />

      <div
        :class="{ 'step-view-only': stepViewOnly }"
        @mousedown.capture="guardViewOnly"
        @click.capture="guardViewOnly"
        @beforeinput.capture="guardViewOnly"
      >
        <div v-if="activeStep === 1" class="step-panel">
          <div class="step-intro">
            <div>
              <h3>产品档案与关键字段确认</h3>
              <p>
                人工修改不会覆盖机器原始值；关键字段缺失、无来源或未确认均会阻断。
              </p>
            </div>
            <v-chip color="error" variant="tonal"
              >{{ criticalConfirmedCount }}/{{
                criticalWithValueCount
              }}
              已确认</v-chip
            >
            <v-checkbox
              v-if="confirmableFields.length"
              v-model="allFieldsConfirmed"
              :indeterminate="someFieldsConfirmed && !allFieldsConfirmed"
              :disabled="readOnly"
              label="全部确认"
              color="primary"
              density="compact"
              hide-details
              @update:model-value="onToggleAllFieldsConfirmed"
            />
          </div>
          <div class="field-groups">
            <div
              v-for="group in fieldGroups"
              :key="group.key"
              :class="[
                'field-group',
                { 'field-group--single': group.fields.length === 1 },
              ]"
            >
              <div class="field-group-title">
                <v-icon :icon="group.icon" :color="group.color" size="20" />
                <div>
                  <strong>{{ group.title }}</strong
                  ><small>{{ group.subtitle }}</small>
                </div>
              </div>
              <div class="field-card-grid">
                <div
                  v-for="field in group.fields"
                  :key="field.field_code"
                  class="field-card"
                >
                  <div class="field-card-head">
                    <div>
                      <strong>{{ field.label }}</strong>
                      <v-chip
                        v-if="field.critical"
                        color="error"
                        size="x-small"
                        variant="tonal"
                        >关键</v-chip
                      >
                      <v-chip
                        v-if="isSkippableField(field) && !field.value.trim()"
                        color="grey"
                        size="x-small"
                        variant="tonal"
                        >可跳过</v-chip
                      >
                      <v-chip
                        v-else-if="isManualSource(field)"
                        color="warning"
                        size="x-small"
                        variant="tonal"
                        >手动补充</v-chip
                      >
                    </div>
                    <v-chip
                      :color="confidenceColor(field.confidence)"
                      size="x-small"
                      variant="tonal"
                    >
                      {{ confidenceText(field.confidence, field.source_text) }}
                    </v-chip>
                  </div>
                  <v-textarea
                    v-model="field.value"
                    :disabled="readOnly"
                    variant="outlined"
                    auto-grow
                    rows="1"
                    density="comfortable"
                    :placeholder="fieldPlaceholder(field)"
                    hide-details
                    @update:model-value="onFieldValueChange(field)"
                  />
                  <div class="evidence-line">
                    <span
                      ><v-icon icon="mdi-file-document-outline" size="15" />{{
                        field.page_no ? `第 ${field.page_no} 页` : "无页码"
                      }}</span
                    >
                    <span :title="field.source_text">{{
                      field.source_text ||
                      (isManualSource(field)
                        ? "手动补充（无原文证据）"
                        : "无原文证据")
                    }}</span>
                  </div>
                  <v-checkbox
                    v-if="field.value"
                    v-model="field.confirmed"
                    :disabled="readOnly"
                    :label="
                      isManualSource(field) && !field.source_text
                        ? '我已核实并手动补充'
                        : '我已对照原文确认'
                    "
                    color="primary"
                    density="compact"
                    hide-details
                  />
                </div>
              </div>
            </div>
          </div>
          <div class="user-notes-panel">
            <div class="field-group-title">
              <v-icon icon="mdi-note-plus-outline" color="indigo" size="20" />
              <div>
                <strong>用户手动填写信息</strong>
                <small>字段未识别或需要补充说明时，可在此添加备注</small>
              </div>
            </div>
            <div v-if="userNotes.length" class="user-notes-list">
              <div
                v-for="(note, index) in userNotes"
                :key="note.note_id"
                class="user-note-item"
              >
                <v-text-field
                  v-model="note.title"
                  :disabled="readOnly"
                  label="标题（可选）"
                  variant="outlined"
                  density="compact"
                  hide-details
                  maxlength="120"
                />
                <v-textarea
                  v-model="note.text"
                  :disabled="readOnly"
                  label="内容"
                  variant="outlined"
                  auto-grow
                  rows="2"
                  density="comfortable"
                  hide-details
                  maxlength="30000"
                />
                <v-btn
                  v-if="!readOnly"
                  variant="text"
                  color="error"
                  size="small"
                  prepend-icon="mdi-delete-outline"
                  @click="removeUserNote(index)"
                  >删除</v-btn
                >
              </div>
            </div>
            <v-btn
              v-if="!readOnly"
              variant="tonal"
              color="indigo"
              size="small"
              prepend-icon="mdi-plus"
              @click="addUserNote"
              >添加手动信息</v-btn
            >
          </div>
          <div class="user-notes-panel channels-panel">
            <div class="field-group-title">
              <v-icon
                icon="mdi-storefront-outline"
                color="indigo"
                size="20"
              />
              <div>
                <strong>现有渠道</strong>
                <small
                  >系统根据品名与说明书中的销售、购药信息自动识别渠道。确认档案时会重新核对，并将有依据的渠道用于内容规划。</small
                >
              </div>
            </div>
            <div class="channel-category-row">
              <v-chip
                v-for="category in channelCategories"
                :key="category"
                size="x-small"
                :color="identifiedChannels.has(category) ? 'success' : undefined"
                :variant="identifiedChannels.has(category) ? 'tonal' : 'outlined'"
                >{{ category }}</v-chip
              >
            </div>
            <template v-if="channelEvidenceItems.length">
              <div
                v-for="item in channelEvidenceItems"
                :key="item.item_id || item.text || item.value"
                class="evidence-line"
              >
                <strong>{{ item.text || item.value }}</strong>
                <div>
                  <span>{{ item.source_text }}</span>
                  <small>
                    {{ item.source_label || (item.source_field === "channel_material" ? "渠道资料" : "产品档案") }}
                    <template v-if="item.page_no"> · 第 {{ item.page_no }} 页</template>
                    <template v-if="item.confirmed !== true"> · 待确认档案</template>
                  </small>
                </div>
              </div>
            </template>
            <div v-else class="empty-state compact">
              暂未识别到明确的销售渠道。<template v-if="!readOnly && currentStep === 1">可补充渠道资料或直接确认档案。</template>
            </div>
            <small
              v-if="!readOnly && currentStep === 1 && project.channel_analysis?.filename"
            >
              当前补充资料《{{ project.channel_analysis.filename }}》。再次分析将替换这份资料，保留品名和说明书中的渠道依据。
            </small>
            <div v-if="!readOnly && currentStep === 1" class="channel-upload-row">
              <v-file-input
                v-model="channelFile"
                accept=".jpg,.jpeg,.png,.pdf"
                label="补充渠道资料（可选，JPG / PNG / PDF）"
                variant="outlined"
                density="compact"
                hide-details
                clearable
                :disabled="channelsAnalyzing || actionLoading"
              />
              <v-btn
                color="indigo"
                variant="tonal"
                size="small"
                prepend-icon="mdi-text-box-search-outline"
                :loading="channelsAnalyzing"
                :disabled="!channelFile || actionLoading"
                @click="analyzeChannels"
                >分析补充资料</v-btn
              >
            </div>
          </div>
          <div id="profile-step-actions" class="step-actions">
            <v-btn
              color="primary"
              :loading="actionLoading"
              :disabled="readOnly || currentStep !== 1 || channelsAnalyzing"
              @click="confirmProfile"
            >
              通过产品档案，进入文献来源
            </v-btn>
          </div>
        </div>

        <div
          v-else-if="activeStep === 3"
          id="literature-step"
          class="step-panel"
        >
          <div class="step-intro">
            <div>
              <h3>企业商品文献来源</h3>
              <p>
                从产品档案和匹配文献中提取成分、功效、人群及批号四类卖点，保留原文和出处。
              </p>
            </div>
            <v-chip
              :color="literatureBusy || literatureMatched ? 'primary' : 'warning'"
              variant="tonal"
            >
              {{
                literatureBusy
                  ? (literatureMatching ? "文献匹配中" : "资料处理中")
                  : literatureMatched
                  ? `已匹配 · ${acceptedLiteratureCount}/${literatureClaims.length} 条可用`
                  : "待执行文献匹配"
              }}
            </v-chip>
          </div>

          <v-alert
            v-if="literatureBusy"
            type="info"
            color="#2a52be"
            variant="tonal"
            density="compact"
            class="mb-4"
            role="status"
          >
            {{ literatureStage || (literatureMatching ? "正在匹配文献" : "正在处理文献资料") }}，完成后将自动更新，无需重复提交。
          </v-alert>
          <div class="literature-sources">
            <section class="literature-upload">
              <h4>企业文献库（单份 ≤ 128 MB）</h4>
              <div class="upload-row">
                <v-select
                  v-model="literatureDocKind"
                  :items="literatureDocKindOptions"
                  label="文献类型"
                  density="compact"
                  variant="outlined"
                  hide-details
                  class="doc-kind-select"
                  :disabled="literatureSourcesLocked"
                />
                <v-file-input
                  v-model="literatureFiles"
                  label="选择文献文件（可多选）"
                  multiple
                  chips
                  counter
                  show-size
                  density="compact"
                  variant="outlined"
                  hide-details
                  prepend-icon="mdi-file-upload-outline"
                  accept=".txt,.md,.markdown,.rst,.adoc,.pdf,.docx,.epub,.xls,.xlsx,.pptx"
                  :disabled="literatureSourcesLocked"
                />
                <v-btn
                  variant="tonal"
                  :loading="literatureUploading"
                  :disabled="literatureSourcesLocked || !literatureFiles.length"
                  @click="uploadLiterature"
                  >{{ literatureDocuments.length || literatureMatched ? "追加上传" : "上传文献" }}</v-btn
                >
              </div>
              <p class="text-caption text-medium-emphasis mt-1 mb-0">
                支持 PDF、DOCX、Markdown、PPTX、TXT、EPUB 和 Excel，单份最大 128 MB
              </p>
              <div
                v-if="literatureDocuments.length"
                class="literature-doc-list"
              >
                <article
                  v-for="doc in literatureDocuments"
                  :key="doc.doc_id"
                  class="literature-doc"
                >
                  <v-icon icon="mdi-file-document-outline" size="18" />
                  <div>
                    <strong>{{ doc.filename }}</strong>
                    <small
                      >{{ doc.doc_kind_label || doc.doc_kind }} ·
                      {{ doc.chunk_count || 0 }} 个切片 ·
                      {{
                        doc.uploaded_at ? formatDateTime(doc.uploaded_at) : ""
                      }}</small
                    >
                  </div>
                  <v-btn
                    icon="mdi-delete-outline"
                    size="x-small"
                    variant="text"
                    color="error"
                    :disabled="literatureSourcesLocked || literatureMatched"
                    @click="removeLiterature(doc.doc_id)"
                  />
                </article>
              </div>
              <p v-else class="literature-hint">
                未上传企业文献也可开始匹配。
              </p>
            </section>
            <section class="literature-kb">
              <h4>本地知识库（可选）</h4>
              <v-select
                v-model="selectedKbIds"
                :items="kbOptions"
                label="选择知识库（可多选）"
                multiple
                chips
                clearable
                closable-chips
                density="compact"
                variant="outlined"
                hide-details
                :loading="kbLoading"
                :disabled="literatureSourcesLocked"
              />
              <p v-if="selectedKbIds.length > 8" class="text-caption text-error">最多选择 8 个知识库，请移除多选项。</p>
              <p v-else class="literature-hint">留空跳过知识库检索，最多选择 8 个。</p>
            </section>
          </div>
          <p class="literature-hint">
            标准档可在线检索 PubMed。知网（CNKI）、万方、药典、国家标准资料可上传或从知识库匹配。
          </p>
          <div class="step-actions">
            <v-select
              v-model="literatureTier"
              :items="literatureTierOptions"
              label="技术档位"
              density="compact"
              variant="outlined"
              hide-details
              class="tier-select"
              :disabled="literatureSourcesLocked"
            />
            <v-btn
              color="primary"
              variant="tonal"
              prepend-icon="mdi-book-search-outline"
              :loading="literatureMatching"
              :disabled="literatureSourcesLocked || selectedKbIds.length > 8"
              @click="runLiteratureMatch"
            >
              {{ literatureMatched || literature.sources_changed ? "重新执行文献匹配" : "开始文献匹配" }}
            </v-btn>
            <span v-if="literatureBusy" class="text-caption text-medium-emphasis">
              {{ literatureStage || (literatureMatching ? "正在匹配文献" : "正在处理文献资料") }}
            </span>
            <span
              v-else-if="!literatureSourcesLocked"
              class="text-caption"
              :class="literature.sources_changed || literatureKbChanged ? 'text-warning' : 'text-medium-emphasis'"
            >
              <template v-if="literature.sources_changed">已保留原文献，请重新匹配全部资料。</template>
              <template v-else-if="literatureKbChanged">知识库或技术档位已更改，请重新匹配后再确认。</template>
              <template v-else-if="literatureMatched">签字前可追加文献或更改知识库，变更后需重新匹配。</template>
            </span>
          </div>
          <v-alert
            v-if="literature.extraction_notice"
            type="info"
            variant="tonal"
            density="compact"
            class="status-alert"
          >
            {{ literature.extraction_notice }}
            <template v-if="literature.source_summary">
              已分析 {{ literature.source_summary.source_count }} 个资料片段，
              含 {{ literature.source_summary.uploaded_documents }} 份上传文献及
              {{ literature.source_summary.knowledge_base_chunks }} 个知识库片段。
            </template>
          </v-alert>
          <v-alert
            v-if="literature.kb_warning"
            type="warning"
            variant="tonal"
            density="compact"
            class="status-alert"
          >{{ literature.kb_warning }}</v-alert>
          <v-alert
            v-if="literature.ai_notice"
            type="info"
            variant="tonal"
            density="compact"
            class="status-alert ui-hidden"
            icon="mdi-robot-outline"
          >
            {{ literature.ai_notice }}
          </v-alert>
          <v-alert
            v-if="literature.tier_notice"
            type="info"
            variant="tonal"
            density="compact"
            class="status-alert"
            icon="mdi-layers-outline"
          >
            {{ literature.tier_notice }}
          </v-alert>
          <v-alert
            v-if="literature.reused_from"
            type="warning"
            variant="tonal"
            density="compact"
            class="status-alert"
            icon="mdi-history"
          >
            已复用同 SKU 历史验证（签字：{{
              literature.reused_from.signer || "-"
            }}<template v-if="literature.reused_from.signed_at">
              · {{ formatDateTime(literature.reused_from.signed_at) }}</template
            >），请逐条复核后重新签字确认。
          </v-alert>
          <section class="evidence-guide" aria-label="证据分级">
            <h4>证据分级</h4>
            <div class="evidence-rules">
              <div>
                <b>🟢 强证据</b>
                2 条及以上独立证据支持，或公开文献与内部资料对同一功效或人群完成交叉核验。
              </div>
              <div>
                <b>🟡 弱证据</b>
                仅 1 条有效证据且未能交叉核验，使用时须弱化表述。
              </div>
            </div>
            <small>同一文献的多页、切片或重复上传只计 1 条。内容中的功效与适用人群还须同时有说明书和文献支持，由医学部复核。</small>
          </section>
          <div v-if="literatureClaims.length && !literatureMatched" class="claim-groups">
            <h4>{{ project.product_name }} · 待匹配卖点（{{ literatureClaims.length }} 条）</h4>
            <section
              v-for="group in literatureClaimGroups"
              :key="group.type"
              class="claim-group"
            >
              <h5>{{ claimTypeIcon(group.type) }} {{ group.label }}（{{ group.items.length }}）</h5>
              <ul>
                <li v-for="item in group.items" :key="item.claim_id">
                  <b>{{ item.claim_no }}</b> {{ literatureClaimDisplayText(item) }}
                </li>
              </ul>
            </section>
          </div>
          <div v-if="literatureMatched && literatureClaims.length" class="literature-summary">
            <div class="literature-results-head">
              <h4>卖点清单与文献证据（{{ visibleLiteratureClaims.length }} 条）</h4>
              <nav
                v-if="literatureClaimGroups.length"
                id="literature-categories"
                aria-label="按卖点类型跳转"
                class="d-flex flex-wrap align-center ga-2"
                tabindex="-1"
              >
                <v-btn
                  v-for="group in literatureClaimGroups"
                  :key="group.type"
                  size="small" variant="tonal" color="primary"
                  :aria-controls="'literature-group-' + group.type"
                  data-view-allowed
                  @click="openLiteratureGroup(group.type)"
                >
                  {{ claimTypeIcon(group.type) }} {{ group.label.split("（")[0] }}（{{ group.items.length }}）
                </v-btn>
                <v-btn
                  v-if="literatureClaimGroups.length > 1"
                  size="small" variant="text" color="primary"
                  :prepend-icon="allLiteratureGroupsCollapsed ? 'mdi-unfold-more-horizontal' : 'mdi-unfold-less-horizontal'"
                  data-view-allowed
                  @click="toggleAllLiteratureGroups"
                >{{ allLiteratureGroupsCollapsed ? "全部展开" : "全部折叠" }}</v-btn>
              </nav>
              <div class="d-flex flex-wrap align-center ga-2">
                <v-btn
                  size="small" variant="tonal" prepend-icon="mdi-content-copy"
                  :disabled="literatureKbChanged || literatureBusy || !visibleLiteratureClaims.some(canCopyLiteratureClaim)"
                  @click="copyLiteratureClaims()"
                >复制卖点清单（含文献脚注）</v-btn>
                <v-btn
                  v-if="!readOnly && currentStep === 3"
                  size="small" color="primary" variant="text"
                  :disabled="literatureBusy || !acceptableClaims.length"
                  @click="toggleAllClaimsAccepted"
                >{{ allClaimsAccepted ? "取消全选" : "全选可用卖点" }}</v-btn>
                <small v-if="completionMeta(literature.matched_at, 'run_literature_match')">
                  {{ completionMeta(literature.matched_at, "run_literature_match") }}
                </small>
              </div>
            </div>
            <table v-if="visibleLiteratureClaims.length" class="literature-summary-table">
              <thead>
                <tr>
                  <th class="col-no">编号</th>
                  <th class="col-claim">卖点</th>
                  <th class="col-source">文献来源</th>
                  <th class="col-level">证据等级</th>
                  <th class="col-note">判定说明</th>
                </tr>
              </thead>
              <tbody v-for="category in literatureClaimGroups" :key="category.type"
                :id="'literature-rows-' + category.type"
              >
                <tr>
                  <th
                    :id="'literature-group-' + category.type"
                    scope="rowgroup"
                    colspan="5"
                    tabindex="-1"
                  >
                    <div class="d-flex align-center flex-wrap ga-2">
                      <button
                        type="button"
                        class="literature-group-toggle"
                        :aria-controls="'literature-rows-' + category.type"
                        :aria-expanded="!collapsedLiteratureGroups.has(category.type)"
                        data-view-allowed
                        @click="toggleLiteratureGroup(category.type)"
                      >
                        <v-icon
                          :icon="collapsedLiteratureGroups.has(category.type) ? 'mdi-chevron-right' : 'mdi-chevron-down'"
                          size="19" aria-hidden="true"
                        />
                        {{ claimTypeIcon(category.type) }} {{ category.label }}（{{ category.items.length }} 条）
                        <span>{{ collapsedLiteratureGroups.has(category.type) ? "展开" : "折叠" }}</span>
                      </button>
                      <v-btn
                        size="x-small" variant="text" color="primary"
                        prepend-icon="mdi-arrow-up"
                        data-view-allowed
                        @click="focusLiteratureSection('literature-categories')"
                      >返回分类</v-btn>
                    </div>
                  </th>
                </tr>
                <tr
                  v-for="claim in category.items"
                  v-show="!collapsedLiteratureGroups.has(category.type)"
                  :key="`summary-${claim.claim_id}`"
                  :class="`level-row-${effectiveLevel(claim)}`"
                >
                  <td class="nowrap claim-no-cell">
                    {{ claim.claim_no }}
                    <input
                      v-if="currentStep === 3 && !readOnly"
                      v-model="claim.accepted"
                      type="checkbox"
                      :aria-label="claim.claim_no + ' 确认可用'"
                      :disabled="literatureBusy || !canAcceptLiteratureClaim(claim)"
                    />
                  </td>
                  <td class="claim-text-cell">
                    <small>
                      {{ claim.restrictive_audience ? "⚠️ 限制性提示（不作为适用人群）" : `${claimTypeIcon(claim.claim_type)} ${claim.claim_type_label}` }}
                    </small>
                    <div>{{ literatureClaimDisplayText(claim) }}</div>
                    <v-btn
                      v-if="canCopyLiteratureClaim(claim)"
                      size="x-small" variant="text" prepend-icon="mdi-content-copy"
                      :disabled="literatureKbChanged || literatureBusy"
                      @click="copyLiteratureClaims(claim)"
                    >复制（含脚注）</v-btn>
                  </td>
                  <td class="summary-source-cell">
                    <div
                      v-for="group in claimSourceSummary(claim)"
                      :key="group.key"
                      :class="[
                        'summary-source-group',
                        `channel-${group.key}`,
                        {
                          'is-miss': !group.labels.length && !group.related.length,
                          'is-related': !group.labels.length && group.related.length,
                        },
                      ]"
                    >
                      <div class="summary-source-title">
                        {{ group.title }}
                        <span v-if="group.labels.length" class="summary-source-count"
                          >命中 {{ group.count }} 篇</span
                        >
                        <span
                          v-else-if="group.related.length"
                          class="summary-source-count related"
                          >相关参考 · 未达证据阈值</span
                        >
                        <span v-else class="summary-source-count miss">未命中</span>
                      </div>
                      <ul
                        v-if="group.labels.length || group.related.length"
                        class="summary-source-items"
                      >
                        <li
                          v-for="label in group.labels.length ? group.labels : group.related"
                          :key="label"
                        >
                          {{ label }}
                        </li>
                      </ul>
                    </div>
                    <details v-if="literatureCitations(claim).length" class="evidence-excerpts">
                      <summary>核验原文与编号</summary>
                      <div v-for="item in literatureCitations(claim)" :key="item.citation_id">
                        <b>{{ citationLabel(item) }}</b>
                        <small v-if="item.context_only">上下文，不计入分级</small>
                        <small v-else-if="item.source_kind_label">{{ item.source_kind_label }}</small>
                        <a v-if="safeCitationUrl(item.url)" :href="item.url"
                           target="_blank" rel="noopener noreferrer">{{ item.reference_id || "查看来源" }}</a>
                        <span v-else-if="item.reference_id">{{ item.reference_id }}</span>
                        <p>{{ item.excerpt }}</p>
                      </div>
                    </details>
                  </td>
                  <td>
                    <v-chip
                      :color="evidenceColor(effectiveLevel(claim))"
                      size="small" variant="tonal"
                    >{{ evidenceLabel(effectiveLevel(claim)) }}</v-chip>
                    <small v-if="claim.cross_verified" class="d-block">公开文献与内部资料已核对</small>
                    <small v-if="claim.evidence_summary" class="d-block">
                      独立证据 {{ claim.evidence_summary.documents }} 条
                    </small>
                    <details v-if="!readOnly && currentStep === 3 && !claim.restrictive_audience" class="evidence-excerpts">
                      <summary>调整等级</summary>
                      <select
                        :aria-label="claim.claim_no + ' 复核等级'"
                        :disabled="literatureBusy"
                        :value="effectiveLevel(claim)"
                        @change="setClaimLevel(claim, $event)"
                      >
                        <option v-if="claim.evidence_level === 'strong'" value="strong">强证据</option>
                        <option value="weak">弱证据</option>
                        <option value="none">无证据</option>
                      </select>
                      <textarea
                        v-if="effectiveLevel(claim) !== claim.evidence_level"
                        v-model="literatureLevelDrafts[claim.claim_id].reason"
                        :aria-label="claim.claim_no + ' 调级理由'"
                        :disabled="literatureBusy"
                        placeholder="调级理由（必填）"
                        maxlength="200"
                        rows="3"
                      ></textarea>
                    </details>
                  </td>
                  <td class="claim-note-cell">
                    <div v-if="claim.restrictive_audience">仅供核对用药限制，签字时自动排除。</div>
                    <div v-else-if="effectiveLevel(claim) === 'none'">禁止使用，签字后归入红线库。</div>
                    <div v-else-if="effectiveLevel(claim) !== claim.evidence_level">人工下调，仅限弱化表述。</div>
                    <div v-else>{{ claim.verdict_note }}</div>
                    <details v-if="!claim.restrictive_audience && (claim.triple_card || claim.ai_analysis || claim.prior_review)" class="evidence-excerpts">
                      <summary>复核依据与表述边界</summary>
                      <p v-if="claim.prior_review">历史复核 {{ claim.prior_review?.accepted ? '可用' : '不可用' }}</p>
                      <p v-if="claim.ai_analysis?.suggested_level === claim.evidence_level && claim.ai_analysis?.reason">
                        {{ claim.ai_analysis?.reason }}
                      </p>
                      <p>{{ claim.expression_rule }}</p>
                      <template v-if="claim.triple_card">
                        <p>可用场景 {{ claim.triple_card.usable_scenes?.join("、") }}</p>
                        <p>合规示范 {{ claim.triple_card.compliant_copy }}</p>
                        <p class="violation-copy">违规警示 {{ claim.triple_card.violation_copy }}</p>
                        <p>{{ claim.triple_card.disclaimer }}</p>
                      </template>
                    </details>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <div v-if="literatureSignoff" class="literature-signoff-done">
            <v-icon icon="mdi-draw-pen" size="18" color="success" />
            <span
              >已签字确认：{{ literatureSignoff.signer_name }}（{{
                literatureSignoff.signer_title
              }}）<template v-if="literatureSignoff.signed_at">
                · {{ formatDateTime(literatureSignoff.signed_at) }}</template
              >
              · 可用 {{ literatureSignoff.accepted_count ?? 0 }} 条 / 卡断
              {{ literatureSignoff.blocked_count ?? 0 }} 条</span
            >
            <v-chip
              v-if="literatureSignoff.signer_qualified === false"
              size="x-small"
              color="warning"
              variant="tonal"
              >签字人非医学/学术背景</v-chip
            >
          </div>
          <div
            v-if="literatureMatched && currentStep === 3 && !readOnly"
            id="literature-signoff"
            class="literature-signoff"
          >
            <h4>🔍 人工确认节点 · 医学部签字</h4>
            <p class="literature-hint">
              确认人必须为企业医学部/学术部人员，不可代签；签字后输出卖点—文献—话术三联表并归档。铁律：无文献支撑的卖点不得进入下一步，系统强制卡断。
            </p>
            <div class="literature-checklist">
              <v-checkbox
                v-for="item in literatureChecklistItems"
                :key="item.key"
                v-model="literatureChecklist[item.key]"
                :disabled="literatureBusy"
                :label="item.label"
                color="primary"
                density="compact"
                hide-details
              />
            </div>
            <div class="upload-row">
              <v-text-field
                v-model="literatureSigner.name"
                :disabled="literatureBusy"
                label="签字人姓名（本人签字）"
                density="compact"
                variant="outlined"
                hide-details
              />
              <div class="literature-department-picker">
                <span>部门</span>
                <div class="literature-department-options">
                  <v-btn
                    v-for="department in literatureDepartmentOptions"
                    :key="department"
                    :disabled="literatureBusy"
                    size="small"
                    :variant="
                      literatureSigner.title === department ? 'flat' : 'outlined'
                    "
                    :color="
                      literatureSigner.title === department ? 'primary' : undefined
                    "
                    @click="selectLiteratureDepartment(department)"
                  >
                    {{ department }}
                  </v-btn>
                </div>
              </div>
            </div>
            <p
              v-if="literatureSigner.title.trim() && !literatureSignerQualified"
              class="literature-hint error-text"
            >
              确认人必须为企业医学部/学术部人员。
            </p>
          </div>

          <div class="step-actions">
            <v-btn
              variant="text"
              prepend-icon="mdi-shield-alert-outline"
              @click="loadLiteratureRedlines"
              >查看企业红线清单</v-btn
            >
            <v-btn
              variant="text"
              prepend-icon="mdi-table-arrow-down"
              :loading="exporting"
              :disabled="!literatureMatched || literatureKbChanged || literatureBusy"
              @click="exportLiteratureTripleTable"
              >导出三联表 CSV</v-btn
            >
            <v-btn
              color="primary"
              :loading="actionLoading"
              :disabled="readOnly || currentStep !== 3 || !canConfirmLiterature"
              @click="confirmLiterature"
            >
              签字确认卖点验证，进入竞品扫描
            </v-btn>
          </div>

          <v-dialog v-model="literatureRedlineDialog" max-width="860">
            <v-card>
              <v-card-title>企业红线清单</v-card-title>
              <v-card-text>
                <v-progress-linear
                  v-if="literatureRedlineLoading"
                  indeterminate
                  color="primary"
                />
                <div v-else-if="!literatureRedlines.length" class="empty-state">
                  暂无红线记录；文献来源签字后，弱证据/无证据卖点会自动归入。
                </div>
                <div
                  v-for="(item, index) in literatureRedlines"
                  :key="`${item.sku_key}-${item.claim_no}-${index}`"
                  class="unusable-item"
                >
                  <v-chip
                    size="x-small"
                    :color="
                      item.evidence_level === 'weak' ? 'warning' : 'error'
                    "
                    variant="tonal"
                    >{{
                      item.verdict ||
                      (item.evidence_level === "weak" ? "弱证据" : "无证据")
                    }}</v-chip
                  >
                  <span
                    >{{ item.product_name ? `${item.product_name} · ` : ""
                    }}{{ item.claim_no }} · {{ item.text }}</span
                  >
                  <small
                    >{{ item.reason
                    }}<template v-if="item.disposal">
                      · {{ item.disposal }}</template
                    ><template v-if="item.signer">
                      · 签字：{{ item.signer }}</template
                    ><template v-if="item.archived_at">
                      · {{ formatDateTime(item.archived_at) }}</template
                    ></small
                  >
                </div>
              </v-card-text>
              <v-card-actions>
                <v-spacer />
                <v-btn variant="text" @click="literatureRedlineDialog = false"
                  >关闭</v-btn
                >
              </v-card-actions>
            </v-card>
          </v-dialog>
        </div>

        <div
          v-else-if="activeStep === 4"
          id="competitor-step"
          class="step-panel competitor-step-panel"
        >
          <div class="step-intro">
            <div>
              <h3>竞品内容扫描（基于真实数据）</h3>
              <p>
                按产品主治、成分和适用人群筛选抖音、小红书、淘宝/天猫和京东的相关内容。商品价格和评论均可查看采集快照。
              </p>
            </div>
            <v-chip color="primary" variant="tonal"
              >确认人：市场部 + 运营</v-chip
            >
          </div>

          <v-alert
            v-if="competitor?.legacy_skipped"
            type="info"
            variant="tonal"
            density="compact"
            class="mb-3"
          >
            该项目创建于竞品扫描功能上线前，已跳过此步骤。
          </v-alert>
          <v-alert
            v-if="project.product_type === 'RX'"
            type="warning"
            variant="tonal"
            density="compact"
            class="mb-3"
          >
            RX 产品仅做竞品研究参考，分析结果不会用于大众平台投放。
          </v-alert>
          <section id="competitor-scan-form" class="competitor-form">
            <v-alert
              v-if="competitorCaps && !competitorCaps.just_api_configured"
              type="warning"
              variant="tonal"
              density="compact"
              class="mb-3"
            >
              请在配置文件的模型配置中保存采集密钥，再重新检查。
              <template #append>
                <v-btn
                  size="small"
                  variant="text"
                  :loading="competitorCapsRefreshing"
                  @click="loadCompetitorCaps(true)"
                >
                  重新检查
                </v-btn>
              </template>
            </v-alert>
            <v-select
              v-model="competitorPlatforms"
              @update:model-value="competitorPlatformsEdited = true"
              :items="competitorPlatformOptions"
              item-title="title"
              item-value="value"
              label="采集平台"
              multiple
              chips
              closable-chips
              density="comfortable"
              hide-details
              class="mb-3"
            />
            <v-textarea
              v-model="competitorKeywords"
              label="产品、适应症与文献卖点关键词（最多 8 个）"
              placeholder="每行一个关键词。留空时按品名、主治、成分和适用人群检索"
              rows="2"
              auto-grow
              density="comfortable"
              hide-details
              class="mb-3"
            />
            <div class="competitor-count-fields">
              <v-text-field
                v-model.number="competitorSocialCount"
                type="number"
                label="社交平台每个平台采集数"
                :min="1"
                :max="500"
                hint="默认 100 条，按互动热度排序"
                persistent-hint
                density="comfortable"
              />
              <v-text-field
                v-model.number="competitorEcommerceCount"
                type="number"
                label="电商每个平台竞品数"
                :min="1"
                :max="10"
                hint="每个平台最多 10 件，仅保留与产品相关的商品"
                persistent-hint
                density="comfortable"
              />
            </div>
            <v-checkbox
              v-model="competitorAutoRun"
              label="首次进入自动采集，采集后自动分析"
              color="primary"
              density="compact"
              hide-details
            />
            <div class="step-actions">
              <v-btn
                color="primary"
                variant="tonal"
                :loading="competitorScanning"
                :disabled="readOnly || currentStep !== 4 || competitorAnalyzing || competitorAutoRunning"
                @click="handleCompetitorScan"
              >
                {{ competitor?.items?.length ? (competitorAutoRun ? "一键补采" : "补采") : "开始实时采集" }}
              </v-btn>
              <v-btn
                v-if="!competitorAutoRun && competitor?.items?.length"
                color="primary"
                :loading="competitorAutoRunning"
                :disabled="readOnly || currentStep !== 4 || competitorScanning || competitorAnalyzing"
                @click="runCompetitorAutoFlow(true)"
              >
                一键补采并分析
              </v-btn>
              <v-btn
                color="primary"
                :loading="competitorAnalyzing"
                :disabled="readOnly || currentStep !== 4 || competitorScanning || (competitor?.items?.length || 0) < 3"
                @click="analyzeCompetitors"
              >
                {{ competitorAnalysis?.incomplete_groups?.length && !competitor?.analysis_stale
                  ? "补全未完成的分析" : competitorAnalysis?.gap_map?.length ? "重新分析" : "分析内容缺口" }}
              </v-btn>
            </div>
          </section>

          <div v-if="competitorScanning || competitorAnalyzing" class="competitor-meta my-3" role="status">
            <v-progress-linear indeterminate color="primary" rounded class="mb-2" />
            {{ competitorScanning
              ? "正在并行采集所选平台，按互动量补充详情和评论。"
              : "样本已保存，正在分析内容缺口。可先查看下方采集快照。" }}
          </div>
          <div v-if="competitor?.scans?.length || competitor?.items?.length" class="competitor-group">
            <span class="competitor-group-no">0</span>
            <span class="competitor-group-title">采集过程</span>
            <span class="competitor-group-desc">点击「查看快照」可直接阅读已采集内容，无需登录外部平台。</span>
          </div>
          <section v-if="competitor?.scans?.length" class="competitor-section sec-raw">
            <h4>采集记录</h4>
            <ul class="competitor-list">
              <li v-for="scan in competitor.scans" :key="scan.scan_id">
                {{ formatDateTime(scan.time) }} · {{ displaySource(scan.mode_label) }} ·
                {{ scan.platforms.map(competitorPlatformLabel).join("、") || "公开链接" }}
                <template v-if="scan.mode === 'justone'">
                  <template v-if="scan.platforms.some((p) => ['douyin', 'xiaohongshu'].includes(p))">
                    · 社交每平台 {{ scan.social_count }} 条
                  </template>
                  <template v-if="scan.platforms.some((p) => ['taobao', 'jd', 'ecommerce'].includes(p))">
                    · 电商每平台 {{ scan.ecommerce_count }} 件
                  </template>
                </template>
                <template v-else-if="scan.per_keyword">· 每词 {{ scan.per_keyword }} 条</template>
                · 获取 {{ scan.fetched }} 条 / 新增 {{ scan.added }} 条 ·
                {{ scan.operator }}
                <template v-if="scan.duration_ms">· 采集耗时 {{ formatDuration(scan.duration_ms) }}</template>
                <template v-if="scan.updated">· 更新 {{ scan.updated }} 件商品</template>
                <template v-if="scan.one_click_supplement">· 一键补采</template>
                <div v-if="scan.keyword_counts?.length && (scan.product_filtered || !competitor.excluded_ids?.length)" class="tag-row">
                  <v-chip
                    v-for="row in scan.keyword_counts"
                    :key="row.platform + row.keyword"
                    size="x-small"
                    variant="tonal"
                  >
                    {{ competitorPlatformLabel(row.platform) }}「{{ row.keyword }}」{{ row.count }} 条
                  </v-chip>
                </div>
              </li>
            </ul>
          </section>

          <div v-if="competitor?.excluded_ids?.length" class="competitor-meta mb-3">
            已按当前产品筛选，保留 {{ competitor.items.length }} 条相关样本，另有 {{ competitor.excluded_ids.length }} 条历史记录未参与分析。
          </div>
          <section v-if="competitorNotices.length" class="competitor-section competitor-warnings">
            <h4>上次采集情况 <small class="sec-sub">展开查看请求详情</small></h4>
            <div v-for="notice in competitorNotices" :key="notice.title" class="scan-notice">
              <details v-if="notice.details.length" data-view-allowed>
                <summary>{{ notice.title }}</summary>
                <ul class="competitor-list">
                  <li v-for="message in notice.details" :key="message">{{ message }}</li>
                </ul>
              </details>
              <span v-else>{{ notice.title }}</span>
              <v-btn
                v-if="!readOnly && currentStep === 4 && notice.retry"
                size="small" variant="tonal" color="primary"
                :disabled="competitorAutoRunning || competitorScanning || competitorAnalyzing"
                @click="runCompetitorAutoFlow(true, false, notice.retry)"
              >
                {{ socialPlatforms.includes(notice.retry.platform) ? "补采" : "复查" }}{{ competitorPlatformLabel(notice.retry.platform) }}
                {{ notice.retry.count }} {{ socialPlatforms.includes(notice.retry.platform) ? "条" : "件" }}并分析
              </v-btn>
            </div>
          </section>

          <section v-if="competitorSocialItems.length" class="competitor-section sec-raw">
            <h4>
              社交采集
              <small class="sec-sub">{{ competitorSocialItems.length }} 条</small>
            </h4>
            <div class="collection-filters">
              <v-btn-toggle
                v-model="competitorSocialPlatform"
                mandatory
                density="compact"
                color="primary"
                aria-label="社交平台"
              >
                <v-btn value="all">全部平台（{{ competitorSocialItems.length }}）</v-btn>
                <v-btn value="douyin">抖音（{{ competitorSocialCounts.douyin }}）</v-btn>
                <v-btn value="xiaohongshu">小红书（{{ competitorSocialCounts.xiaohongshu }}）</v-btn>
              </v-btn-toggle>
              <v-btn-toggle
                v-model="competitorSocialKind"
                mandatory
                density="compact"
                color="primary"
                aria-label="社交内容类型"
              >
                <v-btn value="post">帖子 / 笔记（{{ competitorSocialPosts.length }}）</v-btn>
                <v-btn value="comment">用户评论（{{ competitorSocialComments.length }}）</v-btn>
              </v-btn-toggle>
            </div>
            <v-table density="compact" class="competitor-table">
              <thead>
                <tr>
                  <th>平台</th>
                  <th>标题 / 内容</th>
                  <th>互动</th>
                  <th>来源</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in competitorSocialPageItems" :key="item.item_id">
                  <td>
                    {{ competitorPlatformLabel(item.platform) }}
                    <small class="d-block text-medium-emphasis">{{ item.item_id }}</small>
                  </td>
                  <td class="competitor-text" :title="item.text || item.title">{{ item.title || item.text }}</td>
                  <td>
                    {{ item.likes ?? item.heat ?? "-" }}
                  </td>
                  <td>
                    <button
                      type="button" data-view-allowed class="source-link"
                      :aria-label="'查看采集快照 ' + item.item_id"
                      @click="competitorPreviewId = item.item_id"
                    >查看快照</button>
                  </td>
                </tr>
                <tr v-if="!competitorSocialPageItems.length">
                  <td colspan="4" class="text-center text-medium-emphasis">该平台暂无此类记录</td>
                </tr>
              </tbody>
            </v-table>
            <v-pagination
              v-if="competitorSocialPageCount > 1"
              v-model="competitorSocialPage"
              data-view-allowed
              :length="competitorSocialPageCount"
              :total-visible="5"
              density="comfortable"
              class="mt-2"
            />
          </section>

          <section v-if="competitorEcommerceItems.length" class="competitor-section sec-raw">
            <h4>
              电商采集
              <small class="sec-sub">{{ competitorEcommerceItems.length }} 条，含商品和评论</small>
            </h4>
            <div class="collection-filters">
              <v-btn-toggle
                v-model="competitorEcommercePlatform"
                mandatory
                density="compact"
                color="primary"
                aria-label="电商平台"
              >
                <v-btn value="all">全部平台（{{ competitorEcommerceItems.length }}）</v-btn>
                <v-btn value="taobao">淘宝/天猫（{{ competitorEcommerceCounts.taobao }}）</v-btn>
                <v-btn value="jd">京东（{{ competitorEcommerceCounts.jd }}）</v-btn>
              </v-btn-toggle>
              <v-btn-toggle
                v-model="competitorEcommerceKind"
                mandatory
                density="compact"
                color="primary"
                aria-label="电商内容类型"
              >
                <v-btn value="product">商品（{{ competitorEcommerceProducts.length }}）</v-btn>
                <v-btn value="review">评论（{{ competitorEcommerceReviews.length }}）</v-btn>
              </v-btn-toggle>
            </div>
            <v-table density="compact" class="competitor-table">
              <thead>
                <tr>
                  <th>平台 / 类型</th>
                  <th>商品 / 用户内容</th>
                  <th>规格</th>
                  <th>价格</th>
                  <th>销量 / 互动</th>
                  <th>来源</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in competitorEcommercePageItems" :key="item.item_id">
                  <td>
                    {{ competitorPlatformLabel(item.platform) }} · {{ competitorKindLabel(item.kind) }}
                    <small class="d-block text-medium-emphasis">{{ item.item_id }}</small>
                  </td>
                  <td class="competitor-text" :title="item.text || item.title">{{ item.title || item.text }}</td>
                  <td>{{ item.kind === "product" ? item.spec || "未提供" : "—" }}</td>
                  <td>{{ item.kind === "product" ? formatCompetitorPrice(item.price) : "—" }}</td>
                  <td>{{ item.kind === "product" ? item.sales ?? "—" : item.likes ?? item.heat ?? "—" }}</td>
                  <td>
                    <button
                      type="button" data-view-allowed class="source-link"
                      :aria-label="'查看采集快照 ' + item.item_id"
                      @click="competitorPreviewId = item.item_id"
                    >查看快照</button>
                  </td>
                </tr>
                <tr v-if="!competitorEcommercePageItems.length">
                  <td colspan="6" class="text-center text-medium-emphasis">该平台暂无此类记录</td>
                </tr>
              </tbody>
            </v-table>
            <v-pagination
              v-if="competitorEcommercePageCount > 1"
              v-model="competitorEcommercePage"
              data-view-allowed
              :length="competitorEcommercePageCount"
              :total-visible="5"
              density="comfortable"
              class="mt-2"
            />
          </section>

          <template v-if="competitorAnalysis && competitor?.analyzed_at">
            <v-alert
              v-if="competitor.analysis_stale"
              type="warning"
              variant="tonal"
              density="compact"
              class="mb-3"
            >
              相关样本已更新。价格和评论已按当前样本显示，请重新分析后再确认缺口。
            </v-alert>
            <v-alert
              v-else-if="competitorSupplementCompleted"
              :type="competitor.warnings?.length ? 'info' : 'success'"
              variant="tonal"
              density="compact"
              class="mb-3"
            >
              已根据补采结果更新报告。
              <template v-if="competitor.warnings?.length">部分接口有提示，请查看采集记录。</template>
            </v-alert>
            <v-alert
              v-if="!competitor.analysis_stale && competitorAnalysis.incomplete_groups?.length"
              id="competitor-analysis-status"
              type="info" variant="tonal" density="compact" class="mb-3"
            >
              <strong v-if="competitorAnalysis.local_review">
                缺口来自 {{ competitor.items.length }} 条已保存样本的本地统计{{ competitor.confirmed_at ? "，已人工确认" : "" }}。
              </strong>
              <strong v-else>报告中有 {{ competitorAnalysis.incomplete_groups.length }} 项分析未完成。</strong>
              <details class="mt-1" data-view-allowed>
                <summary>查看未完成的模型分析（{{ competitorAnalysis.incomplete_groups.length }} 项）</summary>
                <ul class="competitor-list">
                  <li v-for="name in competitorAnalysis.incomplete_groups" :key="name">
                    {{ name }}<template v-if="competitorAnalysis.group_errors?.[name]"> · {{ competitorAnalysis.group_errors[name] }}</template>
                  </li>
                </ul>
              </details>
              <template v-if="!readOnly && currentStep === 4">
                <div class="mt-2">
                  <template v-if="competitorAnalysis.local_review">确认缺口前请核对样本。</template>
                  重试仅使用已保存样本。
                </div>
                <v-btn
                  class="mt-2" color="primary" variant="tonal" size="small"
                  :loading="competitorAnalyzing"
                  :disabled="competitorScanning || competitorAutoRunning || competitor.items.length < 3"
                  @click="analyzeCompetitors"
                >重试未完成的分析</v-btn>
              </template>
            </v-alert>
            <div class="competitor-report-head">
              <div class="competitor-report-kicker">竞品分析报告</div>
              <h3>
                竞品内容扫描
                <span class="competitor-report-date"
                  >{{ formatDateTime(competitor.analyzed_at) }}
                  实时采集</span
                >
              </h3>
              <p
                v-if="competitorCollectionSummary"
                class="competitor-report-source"
              >
                采集方式：{{ competitorCollectionSummary }}
              </p>
              <p class="competitor-report-meta">
                {{ completionMeta(competitor.analyzed_at, "analyze_competitors") }}
              </p>
            </div>
            <v-alert
              v-if="sampleAssessment && !sampleAssessment.sufficient && !competitor.analysis_stale && !competitorSupplementCompleted"
              type="warning"
              variant="tonal"
              density="compact"
              class="mb-3"
            >
              <div>
                <strong>样本不足</strong>
                <span v-if="sampleAssessment.post_count != null">
                  （内容样本 {{ sampleAssessment.post_count }} 条<template
                    v-if="sampleAssessment.price_count != null"
                    >，含价格 {{ sampleAssessment.price_count }} 条</template
                  ><template v-if="sampleAssessment.feedback_count != null"
                    >，有效评论 {{ sampleAssessment.feedback_count }} 条</template
                  ><template v-if="samplePlatformSummary"
                    >；{{ samplePlatformSummary }}</template
                  >）
                </span>
                ：{{ sampleAssessment.note || "缺口判断可能偏激进" }}
              </div>
              <div v-if="sampleAssessment.missing?.length" class="tag-row mt-2">
                <span>缺少：</span>
                <v-chip
                  v-for="item in sampleAssessment.missing"
                  :key="item"
                  size="x-small"
                  color="warning"
                  variant="outlined"
                >
                  {{ item }}
                </v-chip>
              </div>
              <div
                v-if="sampleAssessment.suggested_keywords?.length"
                class="tag-row mt-1"
              >
                <span>建议补采关键词：</span>
                <v-chip
                  v-for="keyword in sampleAssessment.suggested_keywords"
                  :key="keyword"
                  size="x-small"
                  variant="tonal"
                >
                  {{ keyword }}
                </v-chip>
              </div>
              <div
                v-if="sampleAssessment.suggested_platforms?.length"
                class="tag-row mt-1"
              >
                <span>建议补采平台：</span>
                <v-chip
                  v-for="platform in sampleAssessment.suggested_platforms"
                  :key="platform"
                  size="x-small"
                  variant="tonal"
                >
                  {{ competitorPlatformLabel(platform) }}
                </v-chip>
              </div>
              <div class="step-actions mt-2">
                <v-btn
                  size="small"
                  variant="tonal"
                  :loading="competitorAutoRunning"
                  :disabled="
                    readOnly ||
                    currentStep !== 4 ||
                    competitorScanning ||
                    competitorAnalyzing
                  "
                  @click="applySampleSuggestions(false)"
                >
                  填入补采参数
                </v-btn>
                <v-btn
                  size="small"
                  color="primary"
                  :loading="competitorAutoRunning"
                  :disabled="
                    readOnly ||
                    currentStep !== 4 ||
                    competitorScanning ||
                    competitorAnalyzing
                  "
                  @click="applySampleSuggestions(true)"
                >
                  一键补采
                </v-btn>
              </div>
            </v-alert>

            <div id="competitor-market-group" class="competitor-group">
              <span class="competitor-group-no">1</span>
              <span class="competitor-group-title">市场格局</span>
              <span class="competitor-group-desc">场景饱和度 · 内容热度 · 竞品价格带</span>
            </div>
            <section
              v-if="competitorAnalysis.scene_saturation?.length"
              class="competitor-section sec-heat"
            >
              <h4>
                <span class="sec-no">{{ displayStepNo(4) }}.1</span>竞品场景分布与饱和度
                <small class="sec-sub">仅统计本批样本中的关键词提及</small>
              </h4>
              <v-table density="compact" class="competitor-table">
                <thead>
                  <tr>
                    <th>生活情境</th>
                    <th>内容提及</th>
                    <th>样本占比</th>
                    <th>关联评论</th>
                    <th>来源</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in competitorAnalysis.scene_saturation" :key="row.scene">
                    <td><strong>{{ row.scene }}</strong></td>
                    <td>{{ row.coverage }} / {{ row.total }}</td>
                    <td>{{ row.share == null ? "—" : `${row.share}% · ${row.saturation}` }}</td>
                    <td>{{ row.feedback_count }}</td>
                    <td class="competitor-refs">
                      <template v-for="(id, index) in [...row.item_ids, ...row.feedback_ids].slice(0, 3)" :key="id">
                        <span v-if="index">、</span>
                        <button
                          v-if="competitorItemMap.has(id)"
                          type="button"
                          data-view-allowed
                          class="source-link"
                          @click="competitorPreviewId = id"
                        >{{ id }}</button>
                      </template>
                    </td>
                  </tr>
                </tbody>
              </v-table>
              <p class="competitor-meta mt-2">关键词提及率只反映当前采集样本，不能单独证明竞品没有覆盖该场景。</p>
            </section>
            <section
              v-if="competitorAnalysis.content_heatmap?.length"
              class="competitor-section sec-heat"
            >
              <h4>
                <span class="sec-no">{{ displayStepNo(4) }}.1</span>品类内容热度地图<small
                  class="sec-sub"
                  >本轮实证</small
                >
              </h4>
              <v-table density="compact" class="competitor-table">
                <thead>
                  <tr>
                    <th>内容主题</th>
                    <th>代表笔记</th>
                    <th>互动量</th>
                    <th>信号</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="row in competitorAnalysis.content_heatmap"
                    :key="row.theme"
                  >
                    <td>
                      <strong>{{ row.theme }}</strong>
                    </td>
                    <td class="competitor-text">
                      <template v-for="(id, index) in row.item_ids" :key="id">
                        <span v-if="index">、</span>
                        <button
                          v-if="competitorItemMap.has(id)"
                          type="button" data-view-allowed class="source-link"
                          @click="competitorPreviewId = id"
                        >《{{ competitorItemTitle(id) }}》</button>
                        <span v-else>《{{ competitorItemTitle(id) }}》</span>
                      </template>
                    </td>
                    <td>
                      {{
                        heatEngagementText(
                          row.item_ids,
                          row.commercial_item_ids,
                        )
                      }}
                    </td>
                    <td>
                      {{ heatSignalLabel(row.signal) }}
                      <span v-if="row.note"> {{ row.note }}</span>
                    </td>
                  </tr>
                </tbody>
              </v-table>
            </section>

            <section class="competitor-section sec-price">
              <h4>
                <span class="sec-no">{{ displayStepNo(4) }}.2</span>
                竞品价格带
                <small class="sec-sub">按商品展示价统计，规格可能不同</small>
              </h4>
              <div class="price-overview mb-3">
                <span v-for="band in competitorAnalysis.price_bands?.bands" :key="band.platform">
                  <strong>{{ competitorPlatformLabel(band.platform) }} · {{ band.count }} 件</strong>
                  {{ formatCompetitorPrice(band.min) }} – {{ formatCompetitorPrice(band.max) }} · 中位价
                  {{ formatCompetitorPrice(band.median) }}
                </span>
                <v-btn
                  v-if="!readOnly && currentStep === 4"
                  size="small"
                  variant="tonal"
                  color="primary"
                  :disabled="competitorAutoRunning || competitorScanning || competitorAnalyzing"
                  @click="runCompetitorAutoFlow(true, true)"
                >
                  补采淘宝和京东（每平台 {{ competitorEcommerceCount }} 件）
                </v-btn>
              </div>
              <p v-if="competitorAnalysis.pricing_advice" class="competitor-meta mb-3">
                {{ competitorAnalysis.pricing_advice }}
              </p>
              <div v-if="!competitorAnalysis.price_tiers?.length" class="empty-state compact">
                暂无可核实的商品价格，请查看电商采集记录。
              </div>
              <v-table
                v-if="competitorAnalysis.price_tiers?.length || competitorAnalysis.our_position?.price"
                density="compact"
                class="competitor-table"
              >
                <thead>
                  <tr>
                    <th>层级</th>
                    <th>平台</th>
                    <th>竞品</th>
                    <th>规格</th>
                    <th>实证价格</th>
                    <th>日服成本</th>
                    <th>定位 / 来源</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(row, index) in competitorAnalysis.price_tiers" :key="row.tier + row.brand + index">
                    <td>{{ row.tier }} {{ row.tier_label }}</td>
                    <td>
                      {{
                        competitorPlatformLabel(row.platform || competitorItemMap.get(row.item_ids[0])?.platform)
                      }}
                    </td>
                    <td>
                      <button
                        v-if="row.item_ids[0] && competitorItemMap.has(row.item_ids[0])"
                        type="button" data-view-allowed class="source-link"
                        @click="competitorPreviewId = row.item_ids[0]"
                      >{{ row.title || row.brand }}</button>
                      <span v-else>{{ row.title || row.brand }}</span>
                    </td>
                    <td>{{ row.spec || "-" }}</td>
                    <td>{{ row.price || "-" }}</td>
                    <td>{{ row.daily_cost || "-" }}</td>
                    <td>
                      {{ row.positioning }}
                      <div class="competitor-meta">{{ displaySource(row.source) }}</div>
                    </td>
                  </tr>
                  <tr v-if="competitorAnalysis.our_position?.price" class="competitor-our-row">
                    <td><strong>本品</strong></td>
                    <td>-</td>
                    <td>
                      <strong>{{ project.product_name }}</strong>
                    </td>
                    <td>
                      <strong>{{ competitorAnalysis.our_position.spec || "-" }}</strong>
                    </td>
                    <td>
                      <strong>{{ competitorAnalysis.our_position.price }}</strong>
                    </td>
                    <td>
                      <strong>{{ competitorAnalysis.our_position.daily_cost || "-" }}</strong>
                    </td>
                    <td>
                      <strong>{{ competitorAnalysis.our_position.note || "—" }}</strong>
                    </td>
                  </tr>
                </tbody>
              </v-table>
            </section>

            <div class="competitor-group">
              <span class="competitor-group-no">2</span>
              <span class="competitor-group-title">机会洞察</span>
              <span class="competitor-group-desc">内容缺口 · 信任锚</span>
            </div>
            <section class="competitor-section sec-gap competitor-gap-map">
              <h4>
                <span class="sec-no">{{ displayStepNo(4) }}.3</span>内容缺口地图<small
                  class="sec-sub sec-sub-key"
                  >核心产出</small
                >
              </h4>
              <div v-if="competitorGaps.length" class="competitor-bulk-bar">
                <v-btn
                  size="small"
                  variant="tonal"
                  prepend-icon="mdi-checkbox-multiple-marked-outline"
                  :disabled="readOnly || currentStep !== 4"
                  @click="selectGapsAndScroll('all')"
                >
                  全选（按建议优先级）
                </v-btn>
                <v-btn
                  size="small"
                  variant="tonal"
                  :disabled="readOnly || currentStep !== 4"
                  @click="selectGaps('P0')"
                >
                  仅选建议 P0
                </v-btn>
                <v-btn
                  size="small"
                  variant="tonal"
                  :disabled="readOnly || currentStep !== 4"
                  @click="selectGaps('invert')"
                >
                  反选
                </v-btn>
                <v-btn
                  size="small"
                  variant="text"
                  :disabled="readOnly || currentStep !== 4 || !selectedGapCount"
                  @click="selectGaps('none')"
                >
                  清空
                </v-btn>
                <v-divider vertical class="mx-1" />
                <span class="competitor-meta">已选批量设为</span>
                <v-btn
                  size="small"
                  variant="outlined"
                  :disabled="readOnly || currentStep !== 4 || !selectedGapCount"
                  @click="setSelectedGapPriority('P0')"
                >
                  P0
                </v-btn>
                <v-btn
                  size="small"
                  variant="outlined"
                  :disabled="readOnly || currentStep !== 4 || !selectedGapCount"
                  @click="setSelectedGapPriority('P1')"
                >
                  P1
                </v-btn>
              </div>
              <v-table
                v-if="competitorGaps.length"
                density="compact"
                class="competitor-table"
              >
                <thead>
                  <tr>
                    <th>缺口</th>
                    <th>证据</th>
                    <th>{{ project.product_name || "本品" }}动作</th>
                    <th>蓝海切口选定</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="gap in competitorGaps"
                    :key="gap.gap_id"
                    :class="{ 'competitor-gap-selected': gap.selected }"
                  >
                    <td>
                      <strong>{{ gap.gap_id }} {{ gap.scene }}</strong>
                      <div v-if="gap.opportunity">
                        <small>{{ gap.opportunity }}</small>
                      </div>
                    </td>
                    <td class="competitor-text">
                      {{ gap.evidence || "-" }}
                      <div v-if="gap.item_ids.length" class="competitor-refs">
                        <template v-for="(id, index) in gap.item_ids" :key="id">
                          <span v-if="index">、</span>
                          <button
                            v-if="competitorItemMap.has(id)"
                            type="button" data-view-allowed class="source-link"
                            @click="competitorPreviewId = id"
                          >《{{ competitorItemTitle(id) }}》</button>
                          <span v-else>《{{ competitorItemTitle(id) }}》</span>
                        </template>
                      </div>
                    </td>
                    <td>
                      {{ gap.action || gap.entry_angle || "-" }}
                    </td>
                    <td>
                      <v-checkbox
                        :model-value="gap.selected"
                        :label="`建议 ${gap.suggested_priority}`"
                        @update:model-value="toggleGap(gap, !!$event)"
                        density="compact"
                        hide-details
                        :disabled="readOnly || currentStep !== 4"
                      />
                      <v-btn-toggle
                        v-if="gap.selected"
                        v-model="gap.priority"
                        mandatory
                        density="compact"
                        color="primary"
                        divided
                        :disabled="readOnly || currentStep !== 4"
                      >
                        <v-btn value="P0" size="x-small">P0</v-btn>
                        <v-btn value="P1" size="x-small">P1</v-btn>
                      </v-btn-toggle>
                    </td>
                  </tr>
                </tbody>
              </v-table>
              <div v-else-if="competitorAnalysis.incomplete_groups?.includes('缺口地图')" class="empty-state">
                暂无可核实的缺口。{{ competitorAnalysis.group_errors?.["缺口地图"] || "模型未完成缺口分析" }}。
              </div>
              <div v-else class="empty-state">
                {{ competitorSupplementCompleted ? "一键补采分析已完成，暂未识别到可确认的内容缺口。" : "样本不足以判断内容缺口，请补采后重新分析。" }}
              </div>
            </section>

            <section
              v-if="competitorAnalysis.trust_anchors?.length"
              class="competitor-section sec-trust"
            >
              <h4><span class="sec-no">{{ displayStepNo(4) }}.4</span>信任锚类型分析</h4>
              <v-table density="compact" class="competitor-table">
                <thead>
                  <tr>
                    <th>信任锚</th>
                    <th>使用现状</th>
                    <th>{{ project.product_name || "本品" }}建议</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="anchor in competitorAnalysis.trust_anchors"
                    :key="anchor.type + anchor.label"
                    :class="{
                      'competitor-anchor-lead': anchor.stance === 'lead',
                    }"
                  >
                    <td>{{ anchor.label }}</td>
                    <td>
                      {{
                        anchor.usage_status ||
                        `竞品使用 ${anchor.usage_count} 次`
                      }}
                    </td>
                    <td>
                      <template v-if="anchor.stance">{{
                        anchorStanceLabel(anchor.stance)
                      }}</template>
                      <template v-if="anchor.stance && anchor.suggestion"
                        >（{{ anchor.suggestion }}）</template
                      >
                      <template v-else>{{ anchor.suggestion }}</template>
                    </td>
                  </tr>
                </tbody>
              </v-table>
            </section>

            <div class="competitor-group">
              <span class="competitor-group-no">3</span>
              <span class="competitor-group-title">内容策略</span>
              <span class="competitor-group-desc">内容公式 · 竞品入场信号</span>
            </div>
            <section class="competitor-section sec-formula">
              <h4>
                <span class="sec-no">{{ displayStepNo(4) }}.5</span>
                内容公式
                <small class="sec-sub">可参考模板库</small>
              </h4>
              <div v-for="group in competitorReportGroups" :key="group.label" class="platform-output-group">
                <h5>{{ group.label }}</h5>
                <div class="competitor-grid">
                  <article
                    v-for="tpl in group.templates"
                    :key="tpl.template_id"
                    class="competitor-card formula-card"
                  >
                    <span class="formula-platform">{{ competitorPlatformLabel(tpl.platform) }}</span>
                    <div class="formula-step formula-open">
                      <span class="formula-label">开头</span>
                      <span>{{ tpl.opening || "-" }}</span>
                    </div>
                    <div class="formula-step formula-middle">
                      <span class="formula-label">中间</span>
                      <span>{{ tpl.middle || "-" }}</span>
                    </div>
                    <div class="formula-step formula-end">
                      <span class="formula-label">结尾</span>
                      <span>{{ tpl.ending || "-" }}</span>
                    </div>
                    <small class="competitor-refs">
                      {{ tpl.reference_only ? "样本参考" : "模型分析" }} · {{ tpl.item_ids.join("、") }}
                    </small>
                  </article>
                </div>
                <div v-if="!group.templates.length" class="empty-state compact">暂无可引用的内容公式。</div>
              </div>
            </section>

            <section
              v-if="competitorAnalysis.competitor_signals?.length"
              class="competitor-section sec-signal"
            >
              <h4><span class="sec-no">{{ displayStepNo(4) }}.6</span>竞品入场信号</h4>
              <div class="signal-list">
                <div
                  v-for="sig in competitorAnalysis.competitor_signals"
                  :key="sig.signal_id"
                  class="signal-item"
                >
                  <div class="signal-brand">
                    <v-icon size="16" color="error">mdi-alert-outline</v-icon>
                    {{ sig.brand || sig.signal_id }}
                  </div>
                  <div class="signal-text">{{ sig.signal }}</div>
                  <div v-if="sig.item_ids.length" class="signal-refs">
                    来源：{{ sig.item_ids.map(competitorItemTitle).join("、") }}
                  </div>
                </div>
              </div>
            </section>

            <div id="competitor-user-platform-group" class="competitor-group">
              <span class="competitor-group-no">4</span>
              <span class="competitor-group-title">用户与平台</span>
              <span class="competitor-group-desc">用户原话 · 平台调性</span>
            </div>
            <section class="competitor-section sec-voice">
              <h4>
                <span class="sec-no">{{ displayStepNo(4) }}.7</span>用户真实评论<small
                  class="sec-sub"
                  >勾选后保存至用户原话样本池</small
                >
              </h4>
              <div
                v-if="competitorAnalysis.user_voices.length"
                class="competitor-bulk-bar"
              >
                <v-btn
                  size="small"
                  variant="tonal"
                  prepend-icon="mdi-checkbox-multiple-marked-outline"
                  :disabled="readOnly || currentStep !== 4"
                  @click="
                    competitorVoiceImports = competitorAnalysis.user_voices.map(
                      (v) => v.item_id,
                    )
                  "
                >
                  全选
                </v-btn>
                <v-btn
                  size="small"
                  variant="text"
                  :disabled="
                    readOnly ||
                    currentStep !== 4 ||
                    !competitorVoiceImports.length
                  "
                  @click="competitorVoiceImports = []"
                >
                  清空
                </v-btn>
                <span class="competitor-meta">
                  已选 {{ competitorVoiceImports.length }} /
                  {{ competitorAnalysis.user_voices.length }} 条
                </span>
              </div>
              <div
                v-for="voice in competitorAnalysis.user_voices"
                :key="voice.item_id"
                class="competitor-voice"
              >
                <v-checkbox
                  v-model="competitorVoiceImports"
                  :value="voice.item_id"
                  density="compact"
                  hide-details
                  :disabled="readOnly || currentStep !== 4"
                />
                <div>
                  <blockquote class="monologue">
                    「{{ voice.quote }}」
                  </blockquote>
                  <small class="voice-meta">
                    {{ competitorPlatformLabel(voice.platform) }}
                    <button
                      v-if="competitorItemMap.has(voice.item_id)"
                      type="button" data-view-allowed class="source-link"
                      @click="competitorPreviewId = voice.item_id"
                    >查看原文 {{ voice.item_id }}</button>
                    <template v-if="voice.likes != null">
                      · 赞 {{ voice.likes }}</template
                    >
                    <span v-if="voice.pain_point" class="voice-pain">
                      · 痛点：{{ voice.pain_point }}</span
                    >
                  </small>
                </div>
              </div>
              <div
                v-if="!competitorAnalysis.user_voices.length"
                class="empty-state"
              >
                当前没有可引用的相关评论。
              </div>
            </section>

            <section class="competitor-section sec-platform">
              <h4>
                <span class="sec-no">{{ displayStepNo(4) }}.8</span>
                平台调性
                <small class="sec-sub">分平台策略</small>
              </h4>
              <div v-for="group in competitorReportGroups" :key="group.label" class="platform-output-group">
                <h5>{{ group.label }}</h5>
                <div class="competitor-grid">
                  <article v-for="row in group.strategies" :key="row.platform" class="competitor-card">
                    <div class="platform-name">
                      {{ row.platform_label || competitorPlatformLabel(row.platform) }}
                    </div>
                    <div v-if="row.tone" class="platform-tone">调性：{{ row.tone }}</div>
                    <div class="platform-strategy">{{ row.strategy }}</div>
                    <small class="competitor-refs">
                      {{ row.reference_only ? "样本参考" : "模型分析" }} · {{ row.item_ids.join("、") }}
                    </small>
                  </article>
                </div>
                <div v-if="!group.strategies.length" class="empty-state compact">暂无可引用的平台策略。</div>
              </div>
            </section>

            <v-alert
              v-if="competitorAnalysis.compliance_note"
              type="info"
              variant="tonal"
              density="compact"
              class="mb-3"
            >
              {{ competitorAnalysis.compliance_note }}
            </v-alert>
          </template>

          <div id="competitor-step-actions" class="step-actions">
            <span class="competitor-meta">
              已选蓝海切口 {{ selectedGapCount }} 个（P0
              {{ selectedP0Count }} 个）
              <strong v-if="competitorGaps.length && !selectedP0Count" class="text-warning">
                请勾选至少一个切口并设为 P0，或点击“仅选建议 P0”。
              </strong>
              · 导入原话
              {{ competitorVoiceImports.length }} 条 · 返工：遗漏头部品牌 /
              缺口判断过于激进
              <template v-if="!competitorSupplementCompleted">
                / 样本不足时补采或重新分析
              </template>
            </span>
            <v-btn
              color="primary"
              :loading="actionLoading"
              :disabled="readOnly || currentStep !== 4 || !canConfirmCompetitor"
              @click="confirmCompetitor"
            >
              {{
                currentStep > 4
                  ? "竞品地图已确认（如需修改请发起返工）"
                  : "确认竞品地图与蓝海切口，进入场景生成"
              }}
            </v-btn>
          </div>
        </div>

        <div v-else-if="activeStep === 5" id="scene-step" class="step-panel scene-step-panel">
          <div class="step-intro">
            <div>
              <h3>场景生成</h3>
              <p>
                根据竞品扫描结果自动生成生活场景，优先提取高赞反馈。勾选场景后，后续内容将围绕所选痛点和已验证卖点展开。
              </p>
            </div>
            <v-chip color="amber-darken-2" variant="tonal">
              已选 {{ selectedSceneCount }} 个场景
            </v-chip>
          </div>

          <v-alert
            v-if="project?.product_type === 'RX'"
            type="warning"
            variant="tonal"
            density="compact"
            class="mb-3"
          >
            处方药场景仅用于患者服务或专业医学教育，不能直接用于大众平台投放。
          </v-alert>

          <v-alert v-if="!scenePrerequisites.ready" type="warning" variant="tonal" density="compact" class="mb-3 scene-prerequisite-alert" role="status">
            {{ scenePrerequisites.reason }}。当前不会执行场景生成，已有历史场景仍可查看。
          </v-alert>

          <section class="scene-translation-board" aria-labelledby="scene-translation-title">
            <h4 id="scene-translation-title" class="scene-translation-title">
              <span>{{ project?.product_name || "当前产品" }} · 从说明书到生活场景</span>
            </h4>
            <div class="scene-translation-layout">
              <section class="scene-source-panel" aria-label="品名与说明书分析">
                <div class="scene-dimensions-block">
                  <h5 class="scene-input-label">输入 · 说明书原文</h5>
                  <p class="scene-leaflet">{{ dimensionSourceText || "功能主治待核对" }}</p>
                  <p v-if="/辅助用$/.test(dimensionSourceText)" class="scene-truncation text-caption mb-3">原文可能截断，请核对完整说明书。</p>
                  <h5 class="scene-input-label">品名与说明书分析</h5>
                  <div class="scene-dimension-grid">
                    <article v-for="row in dimensionFlowRows" :key="row.code" class="scene-dimension-card">
                      <span>{{ row.label }}</span>
                      <strong>{{ row.text || "待补充" }}</strong>
                    </article>
                    <article class="scene-dimension-card">
                      <span>竞品分析</span>
                      <strong>{{ competitorGaps.length }} 个缺口 · {{ competitorAnalysis?.content_heatmap?.length || 0 }} 个热度主题</strong>
                    </article>
                  </div>
                </div>
              </section>

              <div v-if="sceneTranslationCards.length || sceneGenerating" class="scene-translation-bridge" aria-hidden="true">
                <span>场景推导</span>
                <span class="scene-translation-arrow"><v-icon icon="mdi-arrow-right" size="28" /></span>
              </div>

              <div v-if="sceneTranslationCards.length || sceneGenerating" class="scene-translation-results" aria-label="生活情境摘要">
                <article v-for="card in sceneTranslationCards" :key="card.sceneId" class="scene-translation-card">
                  <header>
                    <span class="scene-translation-code">{{ card.code }}</span>
                    <h5>{{ card.title }}</h5>
                  </header>
                  <p v-if="card.pain && card.pain !== card.title" class="scene-translation-pain">{{ card.pain }}</p>
                  <blockquote v-if="card.voice" class="scene-translation-quote">{{ card.voice.quote || card.voice.text }}</blockquote>
                  <p v-else-if="card.basis" class="scene-translation-basis">{{ card.basis }}</p>
                  <p v-if="card.basis" class="scene-translation-source">竞品分析推导</p>
                  <p v-if="card.voice" class="scene-translation-source">
                    {{ competitorPlatformLabel(card.voice.platform) }} · 直接情境评论
                    <a v-if="safeCompetitorUrl(card.voice.url)" :href="safeCompetitorUrl(card.voice.url)" target="_blank" rel="noopener noreferrer">查看来源<span class="scene-sr-only"> · {{ card.code }}</span></a>
                  </p>
                  <p class="scene-translation-search"><span>搜索建议</span>{{ card.search || "搜索表达待补充" }}</p>
                  <p :class="['scene-translation-hook', { 'is-pending': !card.hook }]">{{ card.hook ? `【${card.hook}】` : "内容切入点待补充" }}</p>
                  <button type="button" class="scene-translation-detail" @click="jumpToScene(card.sceneId)">查看完整场景 {{ card.sceneNo }}<v-icon icon="mdi-arrow-right" size="16" /></button>
                </article>
                <div v-if="!sceneTranslationCards.length" class="scene-translation-empty" role="status">
                  <v-icon icon="mdi-text-box-search-outline" size="36" />
                  <h5>正在根据竞品分析生成场景…</h5>
                </div>
              </div>
            </div>
            <p v-if="sceneTranslationCards.length" class="scene-translation-caption">优先展示已选场景。竞品分析推导的情境和情绪仅作为内容假设，原始评论单独标注来源。</p>
            <details class="scene-translation-method">
              <summary>查看生成步骤与扫描依据</summary>
              <div class="scene-translation-flow">
                <span><b>1</b> 匹配说明书与已验证功效</span>
                <span><b>2</b> 提取评论与扫描主题</span>
                <span><b>3</b> 核对情绪痛点与竞品缺口</span>
                <span><b>4</b> 反推种草内容与话术并去重</span>
              </div>
              <div class="scene-source-stats">
                <span><b>{{ competitorAnalysis?.content_heatmap?.length || 0 }}</b> 个热度主题</span>
                <span><b>{{ competitorGaps.length }}</b> 个内容缺口</span>
                <span><b>{{ competitorAnalysis?.trust_anchors?.length || 0 }}</b> 类信任锚</span>
                <span><b>{{ sceneFeedbackSampleCount }}</b> 条评论样本</span>
              </div>
            </details>
          </section>

          <v-alert v-if="currentStep === 5 && sceneCandidates.some((scene) => (scene.generation_version || 0) < 6)" type="info" variant="tonal" density="compact" class="mb-3">
            当前显示历史场景。点击“重新生成场景”即可按说明书和竞品分析重新匹配，未匹配的旧场景将从候选中移除。
          </v-alert>
          <div class="scene-toolbar">
            <div>
              <strong>候选场景 {{ sceneCandidates.length }} 个</strong>
              <small>自动勾选排名靠前的场景，可调整选择和优先级</small>
            </div>
            <div class="scene-toolbar-actions">
              <v-btn
                color="primary"
                variant="tonal"
                prepend-icon="mdi-auto-fix"
                :loading="sceneGenerating"
                :disabled="readOnly || currentStep !== 5 || !scenePrerequisites.ready || competitorAnalyzing || sceneImport.busy || actionLoading"
                @click="generateSceneCandidates"
              >{{ sceneCandidates.length ? "重新生成场景" : "根据竞品分析生成场景" }}</v-btn>
              <v-btn
                size="small"
                variant="text"
                :disabled="readOnly || currentStep !== 5 || sceneGenerating || actionLoading || !sceneCandidates.length"
                @click="selectRecommendedScenes"
              >恢复推荐勾选</v-btn>
            </div>
          </div>

          <details v-if="currentStep === 5 && !readOnly && scenePrerequisites.ready" class="scene-feedback-import mb-4">
            <summary>补充真实平台评论</summary>
            <p class="text-caption my-2">同一来源每行一条原话，每次最多 20 条。请删除个人信息，保留原意并标明出处。导入后可重新生成场景。</p>
            <div class="scene-feedback-fields">
              <v-select v-model="sceneImport.platform" :items="sceneImportPlatforms" label="来源平台" density="compact" variant="outlined" hide-details />
              <v-text-field v-model="sceneImport.source" label="评论出处（商品、帖子编号或来源说明）" maxlength="60" density="compact" variant="outlined" hide-details />
            </div>
            <v-textarea v-model="sceneImport.lines" label="评论原话（每条 4—200 字）" density="compact" variant="outlined" rows="3" hide-details />
            <v-btn variant="tonal" color="primary" class="mt-2" :loading="sceneImport.busy" :disabled="sceneGenerating || actionLoading || !sceneImport.lines.trim() || sceneImport.source.trim().length < 2" @click="importSceneFeedback">导入评论</v-btn>
          </details>

          <section v-if="sceneCandidates.length" class="scene-priority-matrix" aria-labelledby="scene-priority-title">
            <h4 id="scene-priority-title">场景优先级矩阵</h4>
            <p>按关联的去重样本数估算热度，1 条为低，2—4 条为中，5 条起为高。内容可做度参考来源数量和竞品缺口。</p>
            <div class="scene-matrix-scroll">
              <table>
                <thead><tr><th scope="col">场景</th><th scope="col">样本热度</th><th scope="col">内容可做度</th><th scope="col">推荐优先级</th></tr></thead>
                <tbody>
                  <tr v-for="scene in sceneCandidates" :key="scene.scene_id" :class="{ selected: scene.selected }">
                    <td>
                      <div class="scene-matrix-title">
                        <input v-if="atSceneSelection && !readOnly" v-model="scene.selected" type="checkbox"
                          :aria-label="`矩阵选择 ${scene.scene_no} ${scene.title}`"
                          :disabled="sceneSelectionLocked(scene)" />
                        <button type="button" @click="jumpToScene(scene.scene_id)">{{ scene.scene_no }} {{ scene.title || scene.name }}</button>
                      </div>
                    </td>
                    <td><span class="scene-stars">{{ sceneHeatText(scene) }}</span><small>{{ scene.priority_metrics?.sample_count ?? scene.direct_voice_count ?? 0 }} 条</small></td>
                    <td>{{ sceneReadinessText(scene) }}</td>
                    <td><v-chip size="x-small" variant="tonal" :color="scene.priority === 'P0' ? 'error' : scene.priority === 'P1' ? 'warning' : 'default'">{{ scene.priority || "P2" }} {{ priorityTierText(scene.priority || "P2") }}</v-chip></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
          <h4 v-if="sceneCandidates.length" class="scene-selection-title">选择重点场景 <small>已选 {{ selectedSceneCount }} 个</small></h4>
          <div v-if="sceneCandidates.length" class="scene-candidate-grid">
            <article
              v-for="scene in sceneCandidates"
              :key="scene.scene_id"
              :id="sceneAnchor(scene.scene_id)"
              :class="['scene-candidate-card', { selected: scene.selected }]"
            >
              <header class="scene-candidate-head">
                <v-checkbox
                  v-model="scene.selected"
                  hide-details
                  density="compact"
                  color="primary"
                  :aria-label="`选择场景 ${scene.scene_no} ${scene.title}`"
                  :disabled="sceneSelectionLocked(scene)"
                />
                <div class="scene-candidate-title">
                  <strong><span class="scene-no">{{ scene.scene_no || `S${String(sceneCandidates.indexOf(scene) + 1).padStart(2, '0')}` }}</span>{{ scene.title || scene.name }}</strong>
                  <small>{{ scene.analysis_theme || scene.tags?.[0] }} · {{ scene.priority_metrics?.sample_count || scene.direct_voice_count || 0 }} 条相关样本</small>
                </div>
                <v-chip
                  size="x-small"
                  variant="tonal"
                  :color="scene.priority === 'P0' ? 'error' : scene.priority === 'P1' ? 'warning' : 'default'"
                >{{ scene.priority || "P2" }} {{ priorityTierText(scene.priority || "P2") }}</v-chip>
              </header>

              <div :class="['scene-proof-badge', { inferred: scene.generation_mode === 'competitor_analysis' }]">
                <template v-if="scene.generation_mode === 'competitor_analysis'">竞品分析推导</template>
                <template v-else><v-icon icon="mdi-comment-quote-outline" size="15" /> 源自真实评论</template>
              </div>
              <dl class="scene-candidate-details">
                <dt>生活情境</dt>
                <dd>{{ scene.life_context || sceneLifeContext(scene) }}</dd>
                <dt>情绪痛点</dt>
                <dd>{{ scene.emotional_pain || scene.core_pain || "待补充" }}</dd>
              </dl>
              <section class="scene-insight">
                <h5>需求 / 痛点反推</h5>
                <p v-if="scene.core_pain && scene.core_pain !== scene.emotional_pain && !scene.life_context?.includes(scene.core_pain)">{{ scene.core_pain }}</p>
                <p>{{ scene.opportunity || scene.content_hook }}</p>
              </section>
              <section class="scene-insight">
                <h5>竞品缺口</h5>
                <p>{{ sceneGapText(scene) }}</p>
                <p v-if="scene.analysis_basis">{{ scene.analysis_basis }}</p>
              </section>
              <div v-if="scene.analysis_sources?.length" class="scene-analysis-sources">
                <span>扫描来源</span>
                <template v-for="source in scene.analysis_sources" :key="source.item_id">
                  <a v-if="safeCompetitorUrl(source.url)" :href="safeCompetitorUrl(source.url)" target="_blank" rel="noopener noreferrer">{{ competitorPlatformLabel(source.platform || '') }} · {{ source.item_id }}</a>
                  <span v-else>{{ competitorPlatformLabel(source.platform || '') }} · {{ source.item_id }}</span>
                </template>
              </div>
              <dl class="scene-candidate-details">
                <dt>内容钩子</dt><dd>{{ scene.content_hook }}</dd>
                <dt>建议平台</dt><dd>{{ (scene.recommended_platforms || []).map(competitorPlatformLabel).join("、") || "待确认" }}</dd>
                <dt>信任依据</dt><dd>{{ (scene.trust_anchors || []).join(" + ") || "说明书原文" }}</dd>
              </dl>
              <blockquote v-if="scene.inner_monologue && scene.inner_monologue !== scene.user_voices?.[0]?.quote" class="scene-monologue">“{{ scene.inner_monologue }}”</blockquote>

              <details v-if="scene.seeding_content" class="scene-seeding-preview">
                <summary>查看种草内容与话术 · 待审核草稿</summary>
                <h5>{{ scene.seeding_content.title }}</h5>
                <p>{{ scene.seeding_content.body }}</p>
                <dl v-if="scene.talk_tracks?.length" class="scene-talk-tracks">
                  <template v-for="track in scene.talk_tracks" :key="track.label"><dt>{{ track.label }}</dt><dd>{{ track.text }}</dd></template>
                </dl>
                <small>草稿须经人工与合规确认后使用。</small>
              </details>
              <div class="scene-product-context">
                <span>品牌与产品</span><b>{{ (scene.brand_product || []).join("、") || project?.product_name || "待核对" }}</b>
                <span>现有渠道</span><b>{{ (scene.existing_channels || []).join("、") || "说明书未注明" }}</b>
              </div>
              <details v-if="scene.user_voices?.length" class="scene-quote-section">
                <summary>用户原话锚点 · {{ sceneVoiceCount(scene) }} 条</summary>
                <ul>
                  <li v-for="voice in (scene.user_voices || []).slice(0, 6)" :key="voice.item_id || voice.quote">
                    <span>「{{ voice.quote || voice.text }}」</span>
                    <small>{{ competitorPlatformLabel(voice.platform) }}<template v-if="voice.source"> · {{ voice.source }}</template><template v-if="voice.likes != null"> · 赞 {{ voice.likes }}</template> · {{ voice.relation === "background" ? "同适应症背景评论" : "直接情境评论" }}<a v-if="safeCompetitorUrl(voice.url)" :href="safeCompetitorUrl(voice.url)" target="_blank" rel="noopener noreferrer">查看来源</a><span v-else> · 来源编号 {{ voice.item_id || "待核对" }}</span></small>
                  </li>
                </ul>
              </details>
              <div class="tag-row" v-if="scene.search_keywords?.length || scene.tags?.length">
                <v-chip v-for="tag in (scene.search_keywords || scene.tags)" :key="tag" size="x-small" variant="tonal">{{ tag }}</v-chip>
              </div>
              <div class="linked-claims" v-if="verifiedSceneClaims(scene).length">
                <span class="linked-label">关联已验证卖点：</span>
                <v-chip v-for="claim in verifiedSceneClaims(scene)" :key="claim.claim_id || claim.claim_no" size="x-small" :color="claim.evidence_level === 'strong' ? 'success' : 'warning'" variant="tonal">
                  {{ claim.claim_no || claim.claim_id }} · {{ claim.text }} · {{ claim.evidence_level === 'strong' ? '🟢 强证据' : '🟡 弱证据' }}
                </v-chip>
              </div>
              <div v-if="scene.content_count" class="scene-content-links">
                <span class="linked-label">已生成内容 {{ scene.content_count }} 条：</span>
                <v-btn
                  v-for="ref in (scene.content_refs || []).slice(0, 6)"
                  :key="ref.content_id"
                  size="x-small"
                  variant="tonal"
                  color="secondary"
                  class="mr-1 mb-1"
                  @click="jumpToLinkedContent(ref.content_id)"
                >{{ ref.platform || "内容" }} · {{ ref.title || "查看" }}</v-btn>
              </div>
              <v-alert v-if="!verifiedSceneClaims(scene).length" type="error" variant="tonal" density="compact" class="scene-evidence-warning">
                未关联 Step 2 的强证据或弱证据卖点，不能作为重点场景确认。
              </v-alert>
              <div v-if="!readOnly && currentStep === 5" class="scene-review-row">
                <v-btn-toggle v-model="scene.priority" mandatory density="compact" color="primary" divided>
                  <v-btn value="P0" size="x-small">P0 首打</v-btn>
                  <v-btn value="P1" size="x-small">P1 重点</v-btn>
                  <v-btn value="P2" size="x-small">P2 差异化</v-btn>
                </v-btn-toggle>
                <v-text-field v-model="scene.note" label="批注（可选）" density="compact" variant="outlined" hide-details maxlength="200" />
              </div>
            </article>
          </div>
          <div class="step-actions split scene-next">
            <span class="competitor-meta" aria-live="polite">已选 {{ selectedSceneCount }} 个<span v-if="sceneCandidates.length"> · {{ sceneSelectionHint }}</span></span>
            <v-btn
              color="primary"
              :loading="actionLoading"
              :disabled="!canConfirmScenes"
              @click="confirmScenes"
            >确认重点场景，进入合规过滤</v-btn>
          </div>
        </div>

        <div
          v-else-if="activeStep === 6"
          class="step-panel compliance-step-panel"
        >
          <div class="step-intro">
            <div>
              <h3>场景合规过滤</h3>
              <p>{{ complianceKb?.builder || "中睿医药商学院" }} · 规则初筛、本地知识库检索与模型复核</p>
              <p>检查已确认场景的种草文案和话术，单独标记竞品样本与品牌存量。模型不能撤销规则命中。</p>
            </div>
            <v-chip variant="tonal" color="primary">
              {{ filterRunning ? "过滤中" : filterSceneCount ? "已选 " + filterSceneCount + " 个场景" : filterScanned ? "已初筛" : "尚未初筛" }}
            </v-chip>
          </div>
          <v-alert
            v-if="
              complianceFilter?.rx_patient_only || project.product_type === 'RX'
            "
            type="error"
            variant="tonal"
            class="status-alert"
          >
            处方药禁止大众媒体广告，只能走患者管理路径。
          </v-alert>
          <v-alert
            v-if="complianceFilter?.legacy_skipped"
            type="info"
            variant="tonal"
            density="compact"
            class="status-alert"
          >
            该项目创建于合规过滤引擎上线前.已按历史版本跳过。
          </v-alert>
          <v-expansion-panels class="compliance-kb-panel" variant="accordion">
            <v-expansion-panel value="filter-kb">
              <v-expansion-panel-title>
                <v-icon icon="mdi-shield-star-outline" class="mr-2" size="18" />
                过滤底座 · {{ complianceKb?.builder || "中睿医药商学院" }}
                <v-chip
                  v-if="complianceKb"
                  size="x-small"
                  variant="tonal"
                  class="ml-2"
                  >{{ complianceKb.kb_version }} · 规则 V{{
                    complianceKb.rule_version
                  }}
                  · 过滤规则
                  {{ complianceKb.filter_rule_version || "—" }}</v-chip
                >
              </v-expansion-panel-title>
              <v-expansion-panel-text>
                <div v-if="complianceKb" class="compliance-kb">
                  <p>
                    {{ complianceKb.builder_profile }} ·
                    {{ complianceKb.endorsement }}
                  </p>
                  <p v-if="complianceKb.filter_basis">
                    <b>依据口径：</b>{{ complianceKb.filter_basis }}
                  </p>
                  <p v-if="complianceKb.filter_notice">
                    {{ complianceKb.filter_notice }}
                  </p>
                  <template v-if="complianceKb.filter_categories">
                    <h4>违规分类</h4>
                    <div class="tag-row">
                      <v-chip
                        v-for="(label, code) in complianceKb.filter_categories"
                        :key="code"
                        size="small"
                        variant="tonal"
                        >{{ label }}</v-chip
                      >
                    </div>
                  </template>
                  <template v-if="complianceKb.filter_replacements?.length">
                    <h4>三级建议替换</h4>
                    <div class="tag-row">
                      <v-chip
                        v-for="row in complianceKb.filter_replacements"
                        :key="row.original"
                        size="small"
                        variant="tonal"
                        :color="row.replacement ? 'success' : 'error'"
                        >{{ row.original }} →
                        {{ row.replacement || "❌ 删除，无替换" }}</v-chip
                      >
                    </div>
                  </template>
                  <template v-if="complianceKb.disposal_actions">
                    <h4>存量处置动作</h4>
                    <div class="tag-row">
                      <v-chip
                        v-for="(label, code) in complianceKb.disposal_actions"
                        :key="code"
                        size="small"
                        variant="outlined"
                        >{{ label }}</v-chip
                      >
                    </div>
                  </template>
                </div>
                <div v-else class="empty-state">合规知识库目录加载中…</div>
              </v-expansion-panel-text>
            </v-expansion-panel>
          </v-expansion-panels>

          <section class="compliance-section compliance-run-section">
            <header>
              <h4>运行合规过滤（规则初筛 + 本地知识库 + 模型复核）</h4>
            </header>
            <div class="platform-picker">
              <v-select
                v-model="filterKbIds"
                :items="kbOptions"
                :loading="kbLoading"
                label="本地知识库（可多选，留空时场景需人工复核）"
                multiple
                chips
                closable-chips
                variant="outlined"
                hide-details
                :disabled="!canEditFilter || filterRunning"
              />
              <v-btn
                color="primary"
                prepend-icon="mdi-shield-search"
                :loading="filterRunning"
                :disabled="!canEditFilter"
                @click="runComplianceFilter"
                >{{
                  filterScanned ? "重新运行合规过滤" : "运行合规过滤"
                }}</v-btn
              >
            </div>
            <v-checkbox
              v-model="filterAiSearch"
              label="AI 搜索交叉验证（联网检索监管口径，只能追加风险）"
              density="compact"
              hide-details
              :disabled="!canEditFilter || filterRunning"
            />
            <div v-if="filterRunning" role="status" class="filter-scene-progress">
              <v-progress-linear indeterminate color="primary" rounded />
              正在执行中睿规则初筛、检索本地知识库并提交模型复核…
            </div>
            <small v-else-if="complianceFilter?.scene_scan_required">
              当前场景尚未完成过滤，请运行合规过滤后查看结果。
            </small>
          </section>

          <template v-if="complianceFilter && filterScanned && !filterRunning">
            <v-alert v-if="complianceFilter.ai_review?.notice || complianceFilter.ai_review?.kb_warning"
              :type="complianceFilter.ai_review?.kb_warning ? 'warning' : 'info'" variant="tonal" density="compact">
              {{ maskModelLabel(complianceFilter.ai_review?.notice) }}
              <span v-if="complianceFilter.ai_review?.kb_warning"> · {{ complianceFilter.ai_review.kb_warning }}</span>
            </v-alert>
            <section v-if="sceneFilterResults.length" id="scene-filter-results" class="compliance-section scene-filter-results">
              <header>
                <h4>场景合规内容</h4>
                <div class="tag-row">
                  <v-chip v-for="stat in sceneFilterStats" :key="stat.label" size="small"
                    variant="tonal" :color="complianceLabelColor(stat.label)">
                    {{ stat.text }} {{ stat.count }}
                  </v-chip>
                </div>
              </header>
              <small>以下内容仅供内部复核，仍需合规部确认。被拦截或已采纳修改建议的原稿不会用于后续生成。</small>
              <article v-for="row in sceneFilterResults" :key="row.content_id"
                :class="['scene-filter-card', 'scene-filter-' + row.label]">
                <header>
                  <h5>{{ row.scene_no }} · {{ row.scene_title }}</h5>
                  <v-chip size="small" variant="tonal" :color="complianceLabelColor(row.label as ComplianceLabel)">
                    {{ row.excluded ? "已排除" : row.label_text }}
                  </v-chip>
                </header>
                <div class="filter-stage-summary">
                  <span>{{ row.risks.filter(risk => risk.source === 'rule').length }} 项规则命中</span>
                  <span>{{ row.kb_refs?.length ? '知识库命中 ' + row.kb_refs.length + ' 条' : '无知识库依据' }}</span>
                  <span>{{ row.model_reviewed ? "模型已复核" : "模型复核未完成" }}</span>
                </div>
                <details v-if="row.risks.length" class="review-details">
                  <summary>查看风险原句与修改建议（{{ row.risks.length }}）</summary>
                  <div v-for="risk in row.risks" :key="risk.risk_id" class="scene-filter-risk">
                    <b>{{ riskSourceLabel(risk.source) }} · {{ risk.message }}</b>
                    <div v-if="risk.matched_text">命中「{{ risk.matched_text }}」</div>
                    <div v-if="risk.suggestion">{{ risk.suggestion }}</div>
                    <small v-if="risk.legal_basis">{{ risk.legal_basis }}</small>
                  </div>
                </details>
                <details :open="row.label === 'pass' && !row.excluded" class="scene-filter-copy">
                  <summary>{{ row.label === 'pass' && !row.excluded ? '合规候选文案与话术' : '查看送审原文与话术（仅供复核）' }}</summary>
                  <strong>{{ row.title }}</strong>
                  <p v-if="row.body">{{ row.body }}</p>
                  <dl v-if="row.talk_tracks?.length">
                    <template v-for="(track, i) in row.talk_tracks" :key="i">
                      <dt>{{ track.label }}</dt><dd>{{ track.text }}</dd>
                    </template>
                  </dl>
                </details>
                <div v-if="row.verified_claims?.length" class="filter-scene-scope">
                  <span v-for="claim in row.verified_claims" :key="claim.claim_no || claim.text">{{ claim.claim_no }} · {{ claim.text }}</span>
                </div>
                <details v-if="row.hits.length">
                  <summary>本地知识库来源 · {{ row.hits.length }}</summary>
                  <div v-for="hit in row.hits" :key="hit.kb_ref" class="scene-filter-source">
                    <b>{{ hit.kb_name }} · {{ hit.doc_name }}</b>
                    <p>{{ hit.excerpt }}</p>
                  </div>
                </details>
              </article>
            </section>
            <section class="compliance-section compliance-results-section">
              <header>
                <h4>{{ displayStepNo(6) }}.1 全部内容三级过滤结果</h4>
                <v-btn size="small" variant="tonal" color="primary"
                  aria-controls="filter-result-details" :aria-expanded="filterDetailsOpen"
                  :append-icon="filterDetailsOpen ? 'mdi-chevron-up' : 'mdi-chevron-down'"
                  @click="filterDetailsOpen = !filterDetailsOpen">
                  {{ filterDetailsOpen ? "收起详情" : "展开详情" }}
                </v-btn>
              </header>
              <div id="filter-result-details" v-if="filterDetailsOpen" class="filter-result-details">
                <div class="tag-row">
                  <v-chip
                    size="small"
                    variant="tonal"
                    :color="
                      complianceLabelColor(
                        complianceFilter.label as ComplianceLabel,
                      )
                    "
                    >{{ complianceFilter.label_text }}</v-chip
                  >
                  <v-chip size="small" color="success" variant="tonal"
                    >初筛未标记 {{ complianceFilter.summary?.pass || 0 }}</v-chip
                  >
                  <v-chip size="small" color="warning" variant="tonal"
                    >⚠️ 谨慎
                    {{ complianceFilter.summary?.caution || 0 }}</v-chip
                  >
                  <v-chip size="small" color="error" variant="tonal"
                    >❌ 违规
                    {{ complianceFilter.summary?.blocked || 0 }}</v-chip
                  >
                  <v-chip size="small" variant="outlined"
                    >{{ complianceFilter.kb_version }} · 规则 V{{
                      complianceFilter.rule_version
                    }}
                    · 过滤规则
                    {{ complianceFilter.filter_rule_version }}</v-chip
                  >
                </div>
                <small
                  >{{ completionMeta(complianceFilter.scanned_at, "run_compliance_filter") }}
                  <template v-if="complianceFilter.basis">
                    · 依据：{{ complianceFilter.basis }}</template
                  ></small
                >
                <div
                  v-if="
                    Object.keys(complianceFilter.category_summary || {}).length
                  "
                  class="keyword-table-wrap"
                >
                  <table class="keyword-table">
                    <thead>
                      <tr>
                        <th>违规分类</th>
                        <th>🔴 拦截</th>
                        <th>🟡 谨慎</th>
                        <th>🟢 替换</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="(row, code) in complianceFilter.category_summary"
                        :key="code"
                      >
                        <td>{{ row.label }}</td>
                        <td>{{ row.block }}</td>
                        <td>{{ row.caution }}</td>
                        <td>{{ row.replace }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <details v-if="filterOtherSamples.length" class="filter-other-samples">
                  <summary>竞品样本与品牌存量 · {{ filterOtherSamples.length }} 条</summary>
                  <div class="tag-row">
                  <v-chip
                    v-for="sample in filterOtherSamples"
                    :key="sample.content_id"
                    size="small"
                    variant="tonal"
                    :color="complianceLabelColor(sample.label as ComplianceLabel)"
                    >{{ sampleSourceLabel(sample.source) }} ·
                    {{ sample.platform || "—" }} ·
                    {{ (sample.title || "无标题").slice(0, 18) }} ·
                    {{ sample.label === "pass" ? "初筛未标记" : sample.label_text }}</v-chip
                  >
                  </div>
                </details>
                <div
                  v-for="group in filterRiskGroups"
                  :key="group.level"
                  class="filter-risk-group"
                >
                  <h5>{{ group.title }}（{{ group.risks.length }}）</h5>
                  <div v-if="group.risks.length" class="risk-list">
                    <div
                      v-for="(risk, index) in group.risks"
                      :key="risk.risk_id || `${group.level}-${index}`"
                      class="risk-item"
                      :class="riskClass(risk.level)"
                    >
                      <div class="risk-item-head">
                        <strong>{{ riskLevelLabel(risk.level) }}</strong>
                        <span>{{ risk.message }}</span>
                        <small
                          >{{ sampleSourceLabel(risk.sample_source) }} ·
                          {{ risk.platform || "全部平台" }} ·
                          {{ riskSourceLabel(risk.source) }}
                          <template v-if="risk.rule_id">
                            · {{ risk.rule_id }}</template
                          ></small
                        >
                      </div>
                      <div
                        v-if="filterSampleTitle(risk.content_id)"
                        class="risk-item-line"
                      >
                        所属内容：{{ filterSampleTitle(risk.content_id) }}
                      </div>
                      <div
                        v-if="risk.level === 'replace' && risk.matched_text"
                        class="risk-item-line"
                      >
                        <mark>{{ risk.matched_text }}</mark> →
                        <b>{{ risk.replacement || "❌ 删除，无替换" }}</b>
                      </div>
                      <div v-else-if="risk.matched_text" class="risk-item-line">
                        命中原文：<mark>{{ risk.matched_text }}</mark>
                      </div>
                      <div v-if="risk.legal_basis" class="risk-item-line">
                        依据：{{ risk.legal_basis }}
                      </div>
                      <div v-if="risk.suggestion" class="risk-item-line">
                        修改建议：{{ risk.suggestion }}
                      </div>
                      <div
                        v-if="
                          risk.risk_id &&
                          (risk.level === 'caution' || risk.level === 'replace')
                        "
                        class="risk-review"
                      >
                        <v-btn-toggle
                          v-model="filterReviewDraft(risk.risk_id).decision"
                          density="compact"
                          divided
                          color="primary"
                          :disabled="!canEditFilter"
                        >
                          <v-btn value="adopt" size="x-small">采纳建议</v-btn>
                          <v-btn value="keep" size="x-small">保留原文</v-btn>
                        </v-btn-toggle>
                        <v-text-field
                          v-model="filterReviewDraft(risk.risk_id).note"
                          density="compact"
                          variant="outlined"
                          hide-details
                          :disabled="!canEditFilter"
                          :label="
                            risk.level === 'caution'
                              ? '合规批注（谨慎项必填）'
                              : '合规批注（可选）'
                          "
                        />
                      </div>
                    </div>
                  </div>
                  <div v-else class="empty-state compact">无</div>
                </div>
                <details v-if="complianceFilter.kb_hits?.length" class="filter-other-samples">
                  <summary>全部知识库检索片段 · {{ complianceFilter.kb_hits.length }} 条</summary>
                  <ul class="competitor-list">
                  <li
                    v-for="(hit, index) in complianceFilter.kb_hits"
                    :key="`filter-kb-hit-${index}`"
                  >
                    <strong>{{ hit.kb_name || "知识库" }}</strong>
                    <span v-if="hit.doc_name"> / {{ hit.doc_name }}</span>
                    <small> · 相关度 {{ hit.score }}</small>
                    <p>{{ hit.excerpt }}</p>
                  </li>
                  </ul>
                </details>
                <v-alert
                  v-if="complianceFilter.cross_validation?.conclusion"
                  :type="
                    complianceFilter.cross_validation.warning?.includes(
                      '已自动重试',
                    )
                      ? 'error'
                      : complianceFilter.cross_validation.warning
                      ? 'warning'
                      : 'info'
                  "
                  variant="tonal"
                  density="compact"
                  class="ui-hidden"
                >
                  AI 搜索交叉验证：{{
                    complianceFilter.cross_validation.conclusion
                  }}
                  <template v-if="complianceFilter.cross_validation.warning">
                    （{{ complianceFilter.cross_validation.warning }}）</template
                  >
                </v-alert>
              </div>
            </section>
          </template>

          <section v-if="filterScanned && !filterRunning" class="compliance-section compliance-signoff-section">
            <header>
              <h4>
                🔍 人工确认节点（最关键）· 合规部签字（必须本人，不可代签）
              </h4>
              <v-chip
                size="small"
                variant="tonal"
                :color="filterPendingReviewCount ? 'warning' : 'success'"
                >待批注 {{ filterPendingReviewCount }} /
                {{ filterReviewableRisks.length }}</v-chip
              >
            </header>
            <div v-if="filterRecord" class="compliance-record">
              <div><b>确认记录</b>{{ filterRecord.record_id }}</div>
              <div>
                <b>签字</b>{{ filterRecord.signer_name }}（{{
                  filterRecord.signer_title
                }}） · {{ formatDateTime(filterRecord.signed_at) }}
              </div>
              <div>
                <b>知识库版本</b>{{ filterRecord.kb_builder }} ·
                {{ filterRecord.kb_version }} · 规则 V{{
                  filterRecord.rule_version
                }}
                · 过滤规则 {{ filterRecord.filter_rule_version }}
              </div>
              <div>
                <b>检索日期</b
                >{{ formatDateTime(filterRecord.retrieval_date) }} · 初筛
                {{ formatDateTime(filterRecord.scanned_at) }}
              </div>
              <div v-if="filterRecord.basis">
                <b>依据</b>{{ filterRecord.basis }}
              </div>
              <div>
                <b>过滤结论</b>✅{{ filterRecord.summary?.pass || 0 }} / ⚠️{{
                  filterRecord.summary?.caution || 0
                }}
                / ❌{{ filterRecord.summary?.blocked || 0 }} · 风险
                {{ filterRecord.risk_count || 0 }} 项
              </div>
              <div>
                <b>处理情况</b>谨慎项批注 {{ filterRecord.caution_reviewed }} 条
                · 采纳替换 {{ filterRecord.replace_adopted }} 条 · 存量处置
                {{ filterRecord.disposal_count }} 项 · 答疑工单
                {{ filterRecord.expert_ticket_ids?.length || 0 }} 个
              </div>
              <div v-if="filterRecord.ad_review_schedule">
                <b>广审排期</b
                >{{ filterRecord.ad_review_schedule.apply_date }} ·
                {{ filterRecord.ad_review_schedule.authority }}
                <template v-if="filterRecord.ad_review_schedule.note">
                  · {{ filterRecord.ad_review_schedule.note }}</template
                >
              </div>
              <div><b>操作人</b>{{ filterRecord.operator || "—" }}</div>
              <div v-if="filterRecord.confirm_checks?.length">
                <b>确认内容</b>
                <span class="tag-row">
                  <v-chip
                    v-for="label in filterRecord.confirm_checks"
                    :key="label"
                    size="x-small"
                    color="success"
                    variant="tonal"
                    prepend-icon="mdi-check"
                    >{{ label }}</v-chip
                  >
                </span>
              </div>
              <div v-if="filterRecord.comment">
                <b>备注</b>{{ filterRecord.comment }}
              </div>
              <div v-if="filterRecord.endorsement">
                <b>签备</b>{{ filterRecord.endorsement }}
              </div>
            </div>
            <template v-else>
              <div
                v-if="filterReviewableRisks.length"
                class="zr-confirm-checks"
              >
                <b
                  >谨慎/替换项逐条复核（待处理 {{ filterPendingReviewCount }} /
                  {{ filterReviewableRisks.length }}，须逐条选择「采纳建议 /
                  保留原文」，谨慎项须填写批注）</b
                >
                <div id="filter-adopt-all">
                  <v-btn
                    size="small"
                    variant="tonal"
                    color="primary"
                    prepend-icon="mdi-check-all"
                    :disabled="!canEditFilter || !filterPendingReviewCount"
                    @click="adoptAllFilterReviews"
                    >一键全部采纳建议</v-btn
                  >
                </div>
                <details class="review-details" :key="complianceFilter?.scanned_at || undefined">
                  <summary>逐条复核原句与建议（待处理 {{ filterPendingReviewCount }} 项）</summary>
                  <div
                    v-for="risk in filterReviewableRisks"
                    :key="`pending-${risk.risk_id}`"
                    class="risk-item"
                    :class="riskClass(risk.level)"
                  >
                    <div class="risk-item-head">
                      <strong>{{ riskLevelLabel(risk.level) }}</strong>
                      <span>{{ risk.message }}</span>
                      <v-chip
                        size="x-small"
                        variant="tonal"
                        :color="
                          filterPendingReviewRisks.includes(risk)
                            ? 'warning'
                            : 'success'
                        "
                        >{{
                          filterPendingReviewRisks.includes(risk)
                            ? "待处理"
                            : "已处理"
                        }}</v-chip
                      >
                      <small>{{ risk.platform || "全部平台" }}</small>
                    </div>
                    <div v-if="risk.matched_text" class="risk-item-line">
                      命中原文：<mark>{{ risk.matched_text }}</mark>
                      <template v-if="risk.level === 'replace'">
                        →
                        <b>{{
                          risk.replacement || "❌ 删除，无替换"
                        }}</b></template
                      >
                    </div>
                    <div v-if="risk.suggestion" class="risk-item-line">{{ risk.suggestion }}</div>
                    <div class="risk-review">
                      <v-btn-toggle
                        v-model="
                          filterReviewDraft(risk.risk_id as string).decision
                        "
                        density="compact"
                        divided
                        color="primary"
                        :disabled="!canEditFilter"
                      >
                        <v-btn value="adopt" size="x-small">采纳建议</v-btn>
                        <v-btn value="keep" size="x-small">保留原文</v-btn>
                      </v-btn-toggle>
                      <v-text-field
                        v-model="filterReviewDraft(risk.risk_id as string).note"
                        density="compact"
                        variant="outlined"
                        hide-details
                        :disabled="!canEditFilter"
                        :label="
                          risk.level === 'caution'
                            ? '合规批注（谨慎项必填）'
                            : '合规批注（可选）'
                        "
                      />
                    </div>
                  </div>
                </details>
              </div>
              <div class="zr-confirm-checks">
                <b>确认内容（合规部确认项）</b>
                <div class="zr-confirm-checks-grid">
                  <v-chip
                    v-for="item in ZR_CONFIRM_CHECKS"
                    :key="item.value"
                    size="small"
                    :color="
                      filterConfirmChecks.includes(item.value)
                        ? 'success'
                        : undefined
                    "
                    :variant="
                      filterConfirmChecks.includes(item.value)
                        ? 'tonal'
                        : 'outlined'
                    "
                    :prepend-icon="
                      filterConfirmChecks.includes(item.value)
                        ? 'mdi-check-circle'
                        : 'mdi-checkbox-blank-circle-outline'
                    "
                  >
                    {{ item.label }}
                  </v-chip>
                </div>
                <div class="zr-confirm-actions">
                  <small v-if="!filterConfirmChecksComplete" class="zr-confirm-hint"
                    >点击“确定”自动勾选全部确认项，并采纳全部谨慎/替换项复核建议。</small
                  >
                  <small v-else class="zr-confirm-hint zr-confirm-hint--done"
                    >已全部确认，可签字提交。</small
                  >
                </div>
              </div>
              <div class="compliance-sign-form">
                <v-text-field
                  v-model="filterSignerTitle"
                  label="部门/职务（须含“合规”）"
                  density="compact"
                  variant="outlined"
                  hide-details
                  :disabled="!canEditFilter"
                />
                <v-text-field
                  v-model="filterApplyDate"
                  type="date"
                  label="广审文号申请排期（YYYY-MM-DD）"
                  density="compact"
                  variant="outlined"
                  hide-details
                  :disabled="!canEditFilter"
                />
                <v-btn
                  color="primary"
                  size="small"
                  prepend-icon="mdi-check-all"
                  class="zr-confirm-btn"
                  :disabled="
                    !canEditFilter ||
                    (filterConfirmChecksComplete && !filterPendingReviewCount)
                  "
                  @click="selectComplianceFilterChecks"
                  >确定（一键确认全部）</v-btn
                >
              </div>
            </template>
          </section>

          <div class="step-actions split">
            <span class="compliance-boundary"
              >内部合规过滤不等同于行政广告审查，发布前仍须取得广告审查批准文号。</span
            >
            <v-btn
              color="primary"
              :loading="actionLoading"
              :disabled="
                !canEditFilter ||
                !filterScanned ||
                filterRunning ||
                filterInventoryDirty ||
                Boolean(filterRecord)
              "
              @click="confirmComplianceFilter"
            >
              合规部确认并进入下一步
            </v-btn>
          </div>
        </div>

        <div v-else-if="activeStep === 7" class="step-panel">
          <div class="step-intro">
            <div>
              <h3>搜索词与内容优先级</h3>
              <p>来源标签必须如实显示；模型建议词不代表真实平台搜索量。</p>
            </div>
            <div class="keyword-actions">
              <v-text-field
                v-model="keywordSearch"
                prepend-inner-icon="mdi-magnify"
                placeholder="搜索关键词或来源"
                density="compact"
                variant="outlined"
                hide-details
                clearable
              />
              <v-btn
                variant="tonal"
                :disabled="readOnly"
                @click="selectRecommended"
                >选择高置信度</v-btn
              >
              <v-btn
                variant="text"
                :disabled="readOnly"
                @click="clearKeywordSelection"
                >清空</v-btn
              >
            </div>
          </div>
          <div class="keyword-table-wrap">
            <table class="keyword-table">
              <thead>
                <tr>
                  <th class="check-col">采用</th>
                  <th>关键词</th>
                  <th>来源</th>
                  <th>平台/时间</th>
                  <th>页码</th>
                  <th>置信度</th>
                  <th>优先级</th>
                  <th>原文证据</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="keyword in filteredKeywords"
                  :key="keyword.keyword_id"
                  :class="{ selected: keyword.selected }"
                >
                  <td class="check-col">
                    <v-checkbox
                      v-model="keyword.selected"
                      :disabled="readOnly || currentStep !== 7"
                      color="primary"
                      hide-details
                      density="compact"
                    />
                  </td>
                  <td>
                    <v-text-field
                      v-model="keyword.keyword"
                      :disabled="readOnly || currentStep !== 7"
                      variant="plain"
                      density="compact"
                      hide-details
                    />
                  </td>
                  <td>
                    <v-chip size="small" variant="tonal">{{
                      keywordSourceLabel(keyword.source_type)
                    }}</v-chip>
                  </td>
                  <td>
                    {{ keyword.platform || "—"
                    }}<small class="table-subtext">{{
                      keyword.observed_at
                        ? formatDateTime(keyword.observed_at)
                        : "无观测时间"
                    }}</small>
                  </td>
                  <td>{{ keyword.page_no ? `P${keyword.page_no}` : "—" }}</td>
                  <td>
                    <span
                      :class="[
                        'score-dot',
                        confidenceClass(keyword.confidence),
                      ]"
                    />{{ Math.round(keyword.confidence * 100) }}%
                  </td>
                  <td>
                    <strong>{{ keyword.priority_score.toFixed(1) }}</strong>
                  </td>
                  <td>
                    <div class="source-cell" :title="keyword.source_text">
                      {{ keyword.source_text }}
                    </div>
                  </td>
                </tr>
                <tr v-if="filteredKeywords.length === 0">
                  <td colspan="8" class="empty-row">没有匹配的关键词</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="step-actions split">
            <v-btn
              variant="tonal"
              prepend-icon="mdi-download-outline"
              :loading="exporting"
              @click="exportKeywords"
              >导出草稿关键词 CSV</v-btn
            >
            <v-btn
              color="primary"
              :loading="actionLoading"
              :disabled="readOnly || currentStep !== 7 || !selectedKeywordCount"
              @click="confirmKeywords"
            >
              确认搜索词，进入医学证据
            </v-btn>
          </div>
        </div>

        <div v-else-if="activeStep === 8" class="step-panel">
          <div class="step-intro">
            <div>
              <h3>卖点—证据映射与医学确认</h3>
              <p>无证据卖点不能进入内容白名单；弱证据只能使用弱化表达。</p>
            </div>
            <v-chip
              :color="
                confirmedClaimCount === claims.length && claims.length
                  ? 'success'
                  : 'warning'
              "
              variant="tonal"
            >
              {{ confirmedClaimCount }}/{{ claims.length }} 已确认
            </v-chip>
          </div>
          <div v-if="claims.length" class="claim-list">
            <article
              v-for="claim in claims"
              :key="claim.claim_id"
              class="claim-card"
            >
              <header>
                <div>
                  <strong>{{ claimText(claim) }}</strong
                  ><small>Claim ID：{{ claim.claim_id }}</small>
                </div>
                <v-chip
                  :color="evidenceColor(claim.evidence_level)"
                  size="small"
                  variant="tonal"
                  >{{ evidenceLabel(claim.evidence_level) }}</v-chip
                >
              </header>
              <div class="claim-evidence">
                <v-icon icon="mdi-book-open-page-variant-outline" size="18" />
                <div>
                  <p>
                    {{
                      claim.source_text ||
                      claim.evidence?.[0]?.source_text ||
                      "无证据片段"
                    }}
                  </p>
                  <small
                    >{{ claim.page_no ? `第 ${claim.page_no} 页` : "无页码" }} ·
                    {{ claim.source_field || "来源未标记" }}</small
                  >
                </div>
              </div>
              <v-checkbox
                v-model="claim.medical_confirmed"
                :disabled="
                  readOnly ||
                  currentStep !== 8 ||
                  claim.evidence_level === 'none'
                "
                color="primary"
                label="医学人员已核对证据并确认可用"
                hide-details
              />
            </article>
          </div>
          <div v-else class="empty-state">
            尚无卖点—证据映射；第 8 步保持锁定。
          </div>
          <div class="step-actions">
            <v-btn
              color="primary"
              :loading="actionLoading"
              :disabled="readOnly || currentStep !== 8 || !canConfirmEvidence"
              @click="confirmEvidence"
            >
              医学确认，进入内容工厂
            </v-btn>
          </div>
        </div>

        <div v-else-if="activeStep === 9" id="approval-step" class="step-panel">
          <div class="step-intro">
            <div>
              <h3>多平台内容、合规过滤与终审</h3>
              <p>
                按平台改写上一步已确认的场景文案与话术。每条稿件独立过滤，拦截稿须返工后再确认。
              </p>
            </div>
            <v-chip
              :color="
                hasBlockingRisk
                  ? 'error'
                  : complianceReport?.label === 'caution'
                  ? 'warning'
                  : contents.length
                  ? 'success'
                  : 'warning'
              "
              variant="tonal"
            >
              {{
                complianceReport?.label_text ||
                (hasBlockingRisk
                  ? "存在阻断风险"
                  : contents.length
                  ? "已生成待审内容"
                  : "尚未生成")
              }}
            </v-chip>
          </div>
          <v-alert
            v-if="project.product_type === 'RX'"
            type="error"
            variant="tonal"
            class="status-alert"
          >
            RX 禁止大众媒体广告：社媒内容直接拒绝生成，只能走患者管理路径。
          </v-alert>
          <v-expansion-panels class="compliance-kb-panel" variant="accordion">
            <v-expansion-panel value="kb">
              <v-expansion-panel-title>
                <v-icon icon="mdi-shield-star-outline" class="mr-2" size="18" />
                合规知识库底座 · {{ complianceKb?.builder || "中睿医药商学院" }}
                <v-chip
                  v-if="complianceKb"
                  size="x-small"
                  variant="tonal"
                  class="ml-2"
                  >{{ complianceKb.kb_version }} · 规则 V{{
                    complianceKb.rule_version
                  }}</v-chip
                >
              </v-expansion-panel-title>
              <v-expansion-panel-text>
                <div v-if="complianceKb" class="compliance-kb">
                  <p>
                    {{ complianceKb.builder_profile }} ·
                    {{ complianceKb.endorsement }}
                  </p>
                  <div class="compliance-kb-layers">
                    <article
                      v-for="layer in complianceKb.layers"
                      :key="layer.layer_id"
                    >
                      <strong>{{ layer.name }}</strong>
                      <ul>
                        <li v-for="item in layer.items" :key="item">
                          {{ item }}
                        </li>
                      </ul>
                    </article>
                  </div>
                  <h4>更新与解读机制</h4>
                  <ul>
                    <li
                      v-for="item in complianceKb.update_mechanism"
                      :key="item"
                    >
                      {{ item }}
                    </li>
                  </ul>
                  <h4>三级建议替换</h4>
                  <div class="tag-row">
                    <v-chip
                      v-for="row in complianceKb.replacements"
                      :key="row.original"
                      size="small"
                      variant="tonal"
                      color="success"
                      >{{ row.original }} → {{ row.replacement }}</v-chip
                    >
                  </div>
                </div>
                <div v-else class="empty-state">合规知识库目录加载中…</div>
              </v-expansion-panel-text>
            </v-expansion-panel>
          </v-expansion-panels>

          <div class="platform-picker batch-generator-panel">
            <v-select
              v-model="batchChannels"
              :items="batchChannelOptions"
              label="生成平台（可多选）"
              multiple
              chips
              closable-chips
              variant="outlined"
              :disabled="readOnly || currentStep !== 9 || batchGenerating"
              hide-details
            />
            <v-text-field
              v-model.number="batchTotal"
              type="number"
              :min="Math.max(1, batchChannels.length)"
              :max="repliesOnly ? 1 : 50"
              step="1"
              label="生成总数"
              variant="outlined"
              hide-details
              :disabled="readOnly || currentStep !== 9 || batchGenerating"
            />
            <v-btn
              color="primary"
              variant="flat"
              prepend-icon="mdi-layers-triple-outline"
              :loading="batchGenerating"
              :disabled="
                readOnly ||
                currentStep !== 9 ||
                actionLoading ||
                Boolean(batchValidation)
              "
              @click="generateContentBatch"
            >
              {{ batchGenerating ? "正在生成并过滤" : "批量生成" }}
            </v-btn>
            <div class="batch-input-hint" :class="{ 'text-error': batchValidation }" aria-live="polite">
              <template v-if="batchValidation">{{ batchValidation }}</template>
              <template v-else>
                已选 {{ batchChannels.length }} 个平台，计划生成 {{ batchTotal }} 条，每个平台至少 1 条。
                <span v-if="batchChannels.includes('评论区预埋')">评论区预埋按 1 组计入总数。</span>
              </template>
            </div>
          </div>

          <section v-if="contents.length" id="channel-summary" class="channel-summary" aria-label="多渠道合规汇总">
            <header class="channel-summary-head">
              <h4>多渠道合规汇总</h4>
              <span>
                已生成 {{ batchProgress.count }} 条<template v-if="contentBatch?.total"> / 目标 {{ contentBatch.total }} 条</template>
                <template v-if="batchProgress.extraReplies"> · 另有历史评论回复 {{ batchProgress.extraReplies }} 组</template>
              </span>
            </header>
            <p v-if="batchProgress.missing" class="channel-shortfall">
              还差 {{ batchProgress.missing }} 条。可在对应平台返工，重复稿和无有效引用的稿件不计入产量。
            </p>
            <div class="channel-switch" role="group" aria-label="按平台筛选">
              <button v-for="option in channelChoices" :key="option.channel" type="button"
                :aria-pressed="selectedChannel === option.channel"
                @click="selectChannel(option.channel)">
                {{ option.channel || '全部平台' }}
                <b>{{ option.count }}<template v-if="option.quota && option.count !== option.quota"> / {{ option.quota }}</template></b>
              </button>
            </div>
            <div class="channel-status" aria-live="polite">
              <span>当前 {{ visibleContents.length }} 条</span>
              <span class="status-ready">可用 {{ channelStats.ready }}</span>
              <span class="status-pending">待复核 {{ channelStats.pending }}</span>
              <span class="status-blocked">已拦截 {{ channelStats.blocked }}</span>
            </div>
            <div v-if="!visibleContents.length" class="channel-no-result">
              该平台暂无稿件。
              <v-btn size="small" variant="text" color="primary" :disabled="readOnly || batchGenerating || currentStep !== 9"
                @click="openRework(selectedChannel)">分平台返工</v-btn>
            </div>
            <div v-else :key="selectedChannel" class="channel-scroll">
              <table>
                <thead><tr><th>平台</th><th>内容与场景</th><th>合规状态</th><th>详情</th></tr></thead>
                <tbody>
                  <tr v-for="row in channelRows" :key="row.item.content_id">
                    <td>{{ row.channel }}</td>
                    <td>
                      <strong>{{ row.hidden ? '送审稿件' : row.item.title || '内容草稿' }}</strong>
                      <small v-if="row.item.scene_no || row.item.claim_nos?.length">
                        {{ [row.item.scene_no, ...(row.item.claim_nos || [])].filter(Boolean).join(' · ') }}
                      </small>
                    </td>
                    <td><span :class="'status-' + row.state">{{ row.label }}</span></td>
                    <td>
                      <button type="button" class="channel-link"
                        :aria-label="row.channel + ' · ' + (row.hidden ? '查看风险' : '查看正文') + ' · ' + (row.item.scene_no || '')"
                        @click="showFilteredDraft(row.item.content_id)">
                        {{ row.hidden ? '看风险' : '看正文' }}
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <small>可用稿件仍须完成审批。筛选仅改变内容视图，审批、选题与导出范围保持不变。</small>
          </section>

          <details v-if="project.copy_filter_log?.length" class="review-details copy-filter-log"
            :key="project.project_id + complianceReport?.scanned_at">
            <summary>前置合规处理记录 · {{ project.copy_filter_log.length }} 处修改</summary>
            <article v-for="(edit, index) in project.copy_filter_log" :key="index" class="risk-item">
              <strong>{{ edit.field }} · {{ edit.replacement ? '已替换' : '已删除' }} · {{ edit.rule_id }}</strong>
              <div>原句「{{ edit.original }}」</div>
              <div v-if="edit.replacement">改为「{{ edit.replacement }}」</div>
              <div>{{ edit.message }} · {{ edit.suggestion }}</div>
              <v-btn v-if="edit.content_id !== 'topics'" size="x-small" variant="text" color="primary"
                @click="showFilteredDraft(edit.content_id)">查看处理后的稿件</v-btn>
            </article>
          </details>

          <section
            v-if="contentBatch || contents.length"
            id="batch-report-top"
            class="batch-report"
          >
            <template v-if="contentBatch">
              <header class="batch-report-hero">
                <div class="batch-report-kicker">CONTENT PRODUCTION PLAN</div>
                <h3>批量内容生产规划</h3>
                <blockquote class="competitor-report-source">
                  依据已确认卖点、竞品分析与现有渠道，结合 {{ contentBatch.gap_count }} 个内容缺口，
                  本批次共 {{ contentBatch.topic_count }} 个选题，覆盖 {{ contentBatch.channels.length }} 个平台。
                  选题与排期按整批管理。
                </blockquote>
                <p class="competitor-meta">
                  {{ completionMeta(contentBatch.generated_at, "generate_content_batch") }} · 渠道
                  {{ contentBatch.channels.join("、") }}
                </p>
              </header>
              <v-alert
                v-if="contentBatch.failed_groups?.length"
                type="warning"
                variant="tonal"
                density="compact"
                class="mb-3"
              >
                {{ contentBatch.failed_groups.join("、") }}
                未完成，可在下方对应平台点击「分平台返工」重新生成。
              </v-alert>

              <h4 class="batch-section-title">
                <span class="batch-section-no">{{ displayStepNo(9) }}.1</span>
                {{ contentBatch.topic_count }} 选题矩阵（{{
                  contentBatch.channels.includes("小红书图文")
                    ? "小红书为主战场"
                    : "分平台"
                }}）
              </h4>
              <div
                v-for="group in contentBatch.topic_matrix"
                :key="group.group + group.group_name"
                class="batch-group batch-topic-group"
              >
                <h5>
                  <template v-if="group.scene_no">{{ group.scene_no }} · </template>
                  {{ group.group_name || group.theme || group.group }}（{{ group.topics.length }}条）
                </h5>
                <ol :start="group.topics[0]?.no || 1">
                  <li v-for="topic in group.topics" :key="topic.no">
                    <input
                      v-if="topicDrafts[topic.no]"
                      v-model="topicDrafts[topic.no].selected"
                      type="checkbox"
                      class="topic-check"
                      :disabled="!topicsEditable"
                      :aria-label="`勾选选题 ${topic.no}`"
                    />
                    <details v-if="topic.redline" class="review-details">
                      <summary>该选题已拦截，查看原句</summary>
                      {{ topic.title }} · 命中「{{ topic.redline }}」
                    </details>
                    <span v-else
                      :class="{
                        'topic-off':
                          topicDrafts[topic.no] &&
                          !topicDrafts[topic.no].selected,
                      }"
                      >{{ topic.title }}</span
                    >
                    <v-chip size="x-small" variant="tonal" class="ml-1">{{
                      topic.channel
                    }}</v-chip>
                    <small v-if="topic.claim_nos.length" class="ml-1"
                      >卖点 {{ topic.claim_nos.join("/") }}</small
                    >
                    <input
                      v-if="topicDrafts[topic.no]"
                      v-model="topicDrafts[topic.no].publish_time"
                      class="topic-time ml-1"
                      maxlength="60"
                      placeholder="排期，如 第1周周二 20:00"
                      :disabled="!topicsEditable"
                    />
                  </li>
                </ol>
              </div>
              <div
                id="batch-topic-actions"
                class="batch-channel-head batch-topic-actions"
              >
                <span class="competitor-meta">
                  确认①选题勾选与排期：已选 {{ selectedTopicDraftCount }}/{{
                    contentBatch.topic_count
                  }}
                  条<template v-if="contentBatch.topics_scheduled_at"
                    >（上次保存 {{ formatDateTime(contentBatch.topics_scheduled_at) }}）</template
                  >
                </span>
                <v-btn
                  size="small"
                  variant="tonal"
                  color="primary"
                  prepend-icon="mdi-calendar-check"
                  :disabled="!topicsEditable || !selectedTopicDraftCount"
                  :loading="topicsSaving"
                  @click="saveContentTopics"
                  >保存选题勾选与排期</v-btn
                >
              </div>
            </template>

            <div id="batch-platform-heading" class="batch-channel-head batch-section-heading">
              <h4 class="batch-section-title">
                <span class="batch-section-no">{{ displayStepNo(9) }}.2</span>
                分平台内容（{{ batchContentGroups.length }} 个平台 · 可用
                {{ channelStats.ready }} 条）
              </h4>
              <v-btn
                v-if="contentBatch && batchFullContents.some(item => item.batch_role !== 'comment_replies')"
                size="x-small"
                variant="tonal"
                color="secondary"
                prepend-icon="mdi-image-multiple"
                :disabled="!canRegenerateContentImages || batchGenerating || Boolean(imageLoading) || allImagesLoading"
                :loading="allImagesLoading"
                @click="generateAllImages"
                >一键生成全部配图（全项目，约 3–6 分钟）</v-btn
              >
            </div>
            <p v-if="completionMeta(null, 'generate_content_images')" class="competitor-meta">
              {{ completionMeta(null, "generate_content_images") }}
            </p>
            <div
              v-for="group in batchContentGroups"
              :key="group.channel"
              :id="batchGroupAnchor(group.channel)"
              class="batch-group batch-platform-group"
            >
              <h5 class="batch-channel-head batch-platform-head">
                <span>{{ group.channel }}（可用 {{ group.readyCount }}/{{ group.quota || group.details.length }} 条）</span>
                <button
                  v-if="group.details.length"
                  type="button"
                  class="channel-link batch-channel-toggle"
                  :aria-label="(collapsedChannels.has(group.channel) ? '展开' : '收起') + group.channel + '内容'"
                  :aria-expanded="!collapsedChannels.has(group.channel)"
                  :aria-controls="batchGroupAnchor(group.channel) + '-contents'"
                  @click="toggleChannel(group.channel)"
                >
                  <v-icon :icon="collapsedChannels.has(group.channel) ? 'mdi-chevron-down' : 'mdi-chevron-up'" size="18" />
                  {{ collapsedChannels.has(group.channel) ? "展开" : "收起" }}
                </button>
                <v-chip
                  v-if="group.blocked"
                  size="x-small"
                  color="error"
                  variant="tonal"
                  >含阻断项</v-chip
                >
                <v-chip v-if="group.reworkCount" size="x-small" variant="tonal"
                  >已返工 {{ group.reworkCount }} 次</v-chip
                >
                <v-btn
                  v-if="contentBatch"
                  size="x-small"
                  variant="tonal"
                  color="warning"
                  prepend-icon="mdi-restore"
                  :disabled="readOnly || currentStep !== 9 || batchGenerating"
                  :loading="reworkLoading === group.channel"
                  @click="openRework(group.channel)"
                  >分平台返工</v-btn
                >
                <v-btn
                  v-if="group.details.length"
                  size="x-small"
                  variant="text"
                  prepend-icon="mdi-arrow-down"
                  @click="jumpToContent(group.channel)"
                  >查看正文与合规</v-btn
                >
                <button type="button" class="channel-link" @click="scrollToAnchor('channel-summary')">返回汇总</button>
              </h5>
              <div
                v-if="group.details.length"
                v-show="!collapsedChannels.has(group.channel)"
                :id="batchGroupAnchor(group.channel) + '-contents'"
              >
                <div
                  v-for="(sample, index) in group.items"
                  :key="sample.content_id"
                  :id="batchContentAnchor(sample.content_id)"
                  class="batch-sample"
                >
                  <h5>
                    {{ index + 1 }}. {{ sample.title || batchContentChannel(sample) }}
                    <template v-if="sample.content_type || sample.length_spec">（{{
                      [sample.content_type, sample.length_spec].filter(Boolean).join(" · ")
                    }}）</template>
                  </h5>
                  <v-chip
                    v-if="sample.sample_no"
                    size="x-small"
                    color="primary"
                    variant="flat"
                    class="mr-1"
                    >示范{{ sample.sample_no }}</v-chip
                  >
                  <v-chip
                    v-if="sample.compliance_label"
                    size="x-small"
                    variant="tonal"
                    :color="complianceLabelColor(sample.compliance_label)"
                    >{{ sample.compliance_label === "pass" ? "初筛通过" : sample.compliance_label_text }}</v-chip
                  >
                  <v-chip
                    v-for="claimRef in sample.unverified_claim_refs || []"
                    :key="claimRef"
                    size="x-small"
                    color="error"
                    variant="tonal"
                    class="ml-1"
                    >未验证卖点 {{ claimRef }}</v-chip
                  >
                  <v-chip
                    v-if="sample.claim_nos?.length"
                    size="x-small"
                    variant="tonal"
                    class="ml-1"
                    >卖点 {{ sample.claim_nos.join("/") }}</v-chip
                  >
                  <v-chip
                    v-if="sample.scene_no"
                    size="x-small"
                    variant="tonal"
                    class="ml-1"
                    >{{ sample.scene_id ? "关联场景" : "历史内容" }} · {{ sample.scene_no }}</v-chip
                  >
                  <v-chip
                    v-for="sceneRef in sample.scene_ref_details || []"
                    :key="`${sample.content_id}-${sceneRef.scene_id}`"
                    size="x-small"
                    variant="tonal"
                    color="secondary"
                    class="ml-1"
                    @click="jumpToScene(sceneRef.scene_id)"
                  >{{ sceneRef.scene_no || "场景" }} · {{ sceneRef.scene_title || "回溯场景" }}</v-chip>
                  <v-btn
                    size="x-small"
                    variant="text"
                    @click="showFilteredDraft(sample.content_id)"
                    >查看正文与合规</v-btn
                  >
                  <ul>
                    <li v-if="sample.quality_issues?.length" class="text-warning">
                      调性/结构提示：{{ sample.quality_issues.join("；") }}
                    </li>
                    <li v-if="sample.segments?.length">
                      分段结构：
                      <ol>
                        <li
                          v-for="(seg, segIndex) in sample.segments"
                          :key="segIndex"
                        >
                          <b>{{ seg.label }}</b> {{ seg.text }}
                          <small v-if="seg.note">（{{ seg.note }}）</small>
                        </li>
                      </ol>
                    </li>
                    <li v-if="sample.title_options?.length">
                      标题备选：{{ sample.title_options.join(" ｜ ") }}
                    </li>
                    <li v-if="sample.hashtags?.length">
                      话题：{{
                        sample.hashtags.map((tag) => `#${tag}`).join(" ")
                      }}
                    </li>
                    <li v-if="sample.publish_time?.slot">
                      建议发布时间：{{ sample.publish_time.slot }}
                      <template v-if="sample.publish_time.reason"
                        >（{{ sample.publish_time.reason }}）</template
                      >
                    </li>
                    <li v-if="sample.assets?.length || sample.images?.length">
                      <template v-if="sample.assets?.length">
                      配图/视频素材清单（{{ sample.assets.length }}
                      条，与正文一一对应生成 {{ sample.assets.length }} 张成图）：
                      <ol>
                        <li
                          v-for="(asset, assetIndex) in sample.assets"
                          :key="asset"
                        >
                          {{ asset }}
                          <v-btn
                            size="x-small"
                            variant="text"
                            color="secondary"
                            prepend-icon="mdi-image-plus"
                            class="ml-1"
                            :disabled="
                              !canRegenerateContentImages ||
                              batchGenerating ||
                              Boolean(imageLoading)
                            "
                            :loading="
                              imageLoading ===
                              `${sample.content_id}#${assetIndex + 1}`
                            "
                            @click="
                              generateContentImages(sample, [assetIndex + 1])
                            "
                            >{{
                              sample.images?.some(
                                (image) => image.index === assetIndex + 1,
                              )
                                ? "重新生成此图"
                                : "生成此图"
                            }}</v-btn
                          >
                        </li>
                      </ol>
                      <v-btn
                        size="small"
                        variant="tonal"
                        color="secondary"
                        prepend-icon="mdi-image-multiple"
                        class="current-content-image-action mt-2"
                        :disabled="
                          !canRegenerateContentImages ||
                          batchGenerating ||
                          Boolean(imageLoading)
                        "
                        :loading="imageLoading === sample.content_id"
                        @click="generateContentImages(sample)"
                        >{{
                          sample.images?.length
                            ? "重新生成当前内容配图"
                            : "生成当前内容配图"
                        }}</v-btn
                      >
                      </template>
                      <div
                        v-if="sample.image_errors?.length"
                        class="text-warning"
                      >
                        配图失败：{{ sample.image_errors.join("；") }}
                      </div>
                      <!-- 点击「生成当前内容配图」后立即按素材清单渲染占位网格，排版与生成完成后的图片网格一致 -->
                      <div
                        v-if="
                          sample.assets?.length &&
                          imageLoading === sample.content_id &&
                          !sample.images?.length
                        "
                        class="content-image-grid content-image-grid--current"
                      >
                        <figure
                          v-for="(asset, assetIndex) in sample.assets.slice(0, 8)"
                          :key="`pending-${sample.content_id}-${assetIndex}`"
                          class="content-image"
                        >
                          <div
                            class="content-image-loading content-image-loading--pending"
                            :style="aspectStyle(channelAspect(sample.channel))"
                          >
                            <v-progress-circular
                              indeterminate
                              size="22"
                              width="2"
                              color="secondary"
                            />
                            <span>图{{ assetIndex + 1 }} 生成中…</span>
                          </div>
                          <figcaption>
                            <span class="content-image-caption" :title="asset">
                              图{{ assetIndex + 1 }}（{{
                                channelAspect(sample.channel)
                              }}）：{{ asset }}
                            </span>
                          </figcaption>
                        </figure>
                      </div>
                      <div
                        v-if="sample.images?.length"
                        class="content-image-grid content-image-grid--current"
                      >
                        <figure
                          v-for="image in sample.images"
                          :key="image.filename"
                          class="content-image"
                        >
                          <img
                            v-if="imageUrls[image.filename]"
                            :src="imageUrls[image.filename]"
                            :alt="image.asset"
                            :title="image.prompt"
                            :style="
                              aspectStyle(
                                image.aspect || channelAspect(sample.channel),
                              )
                            "
                            class="content-image-clickable"
                            @click="openImagePreview(sample, image)"
                          />
                          <div
                            v-else
                            class="content-image-loading"
                            :style="
                              aspectStyle(
                                image.aspect || channelAspect(sample.channel),
                              )
                            "
                          >
                            加载中…
                          </div>
                          <figcaption>
                            <span class="content-image-caption" :title="image.asset">
                              图{{ image.index }}（{{
                                image.aspect || channelAspect(sample.channel)
                              }}）：{{ image.asset }}
                              <small v-if="image.model"
                                >（{{ image.model }}）</small
                              >
                            </span>
                            <div class="content-image-actions">
                            <v-btn
                              size="x-small"
                              variant="text"
                              icon="mdi-refresh"
                              :disabled="
                                !canRegenerateContentImages || Boolean(imageLoading)
                              "
                              :aria-label="`重新生成图${image.index}`"
                              @click="
                                generateContentImages(sample, [image.index])
                              "
                            />
                            <v-btn
                              v-if="imageUrls[image.filename]"
                              size="x-small"
                              variant="text"
                              icon="mdi-magnify-plus-outline"
                              :aria-label="`放大图${image.index}`"
                              title="放大查看"
                              @click="openImagePreview(sample, image)"
                            />
                            <v-btn
                              v-if="imageUrls[image.filename]"
                              size="x-small"
                              variant="text"
                              icon="mdi-download"
                              :href="imageUrls[image.filename]"
                              :download="image.filename.split('/').pop()"
                              :aria-label="`下载图${image.index}`"
                              title="下载图片"
                            />
                            </div>
                          </figcaption>
                        </figure>
                      </div>
                    </li>
                    <li v-if="sample.faq?.length && (sample.batch_role !== 'comment_replies' || !(sample.body || sample.content))">
                      评论区可能被问到的 {{ sample.faq.length }} 个问题 + 标准答案：
                      <ol>
                        <li v-for="row in sample.faq" :key="row.q">
                          <b>{{ row.q }}</b> → {{ row.a }}
                        </li>
                      </ol>
                    </li>
                    <li v-if="sample.ad_review_tips?.length">
                      平台广审规避要点：{{ sample.ad_review_tips.join("；") }}
                    </li>
                  </ul>
                </div>
                <section class="content-list" :id="batchGroupAnchor(group.channel) + '-details'">
                  <h5>{{ group.channel }} · 正文与合规详情（{{ group.details.length }} 条）</h5>
                  <article
                    v-for="content in group.details"
                    :key="content.content_id"
                    :id="contentAnchor(content.content_id)"
                    class="content-card"
                  >
                    <header>
                      <div>
                        <v-chip size="small" color="primary" variant="tonal">{{
                          group.channel
                        }}</v-chip
                        ><strong><template v-if="content.scene_no">{{ content.scene_no }} · </template>{{ copyRestriction(content) || content.title || "内容草稿" }}</strong>
                      </div>
                      <small>引用 {{ content.claim_ids?.length || 0 }} 个卖点</small>
                      <v-chip
                        v-if="content.compliance_label"
                        size="small"
                        variant="tonal"
                        :color="complianceLabelColor(content.compliance_label)"
                        >{{ content.compliance_label === "pass" ? "初筛通过" : content.compliance_label_text }}</v-chip
                      >
                      <v-btn
                        size="small"
                        variant="text"
                        prepend-icon="mdi-content-copy"
                        :disabled="Boolean(copyRestriction(content))"
                        @click="copyContent(content)"
                        >{{
                          footnotesByContent.get(content.content_id)?.length ? "复制（含脚注）" : "复制"
                        }}</v-btn
                      >
                      <v-btn
                        v-if="group.items.includes(content)"
                        size="small"
                        variant="text"
                        prepend-icon="mdi-arrow-up-left"
                        @click="backToBatch(content)"
                        >回到批量规划</v-btn
                      >
                      <button class="channel-link" type="button" @click="scrollToAnchor('channel-summary')">返回汇总</button>
                    </header>
                    <details v-if="copyRestriction(content) && (content.body || content.content)" class="review-details"
                      :key="complianceReport?.scanned_at || undefined">
                      <summary>查看送审稿件（仅供复核）</summary>
                      <strong>{{ content.title }}</strong>
                      <pre>{{ content.body || content.content }}</pre>
                    </details>
                    <template v-if="!copyRestriction(content)">
                      <blockquote v-if="content.sample_no && (content.body || content.content)" class="batch-demo-body">
                        <template
                          v-for="(block, blockIndex) in demoBlocks(content.body || content.content || '')"
                          :key="`${content.content_id}-b${blockIndex}`"
                        >
                          <ul v-if="block.type === 'ul'">
                            <li v-for="(line, lineIndex) in block.lines" :key="lineIndex">
                              <template v-for="(part, partIndex) in boldParts(line)" :key="partIndex">
                                <b v-if="part.bold">{{ part.text }}</b><template v-else>{{ part.text }}</template>
                              </template>
                            </li>
                          </ul>
                          <p v-else>
                            <template v-for="(line, lineIndex) in block.lines" :key="lineIndex">
                              <br v-if="lineIndex" /><template v-for="(part, partIndex) in boldParts(line)" :key="partIndex"><b v-if="part.bold">{{ part.text }}</b><template v-else>{{ part.text }}</template></template>
                            </template>
                          </p>
                        </template>
                      </blockquote>
                      <pre v-else>{{ content.body || content.content }}</pre>
                      <ol v-if="footnotesByContent.get(content.content_id)?.length" class="content-footnotes">
                        <li v-for="note in footnotesByContent.get(content.content_id)" :key="note.index">
                          [{{ note.index }}] {{ note.text }}
                          <a
                            v-if="note.url"
                            :href="note.url"
                            target="_blank"
                            rel="noopener noreferrer"
                            >核验</a
                          >
                        </li>
                      </ol>
                    </template>
                    <details v-if="contentRisks(content.content_id).length" class="review-details"
                      :key="'risks-' + complianceReport?.scanned_at">
                      <summary>查看原句与修改建议（{{ contentRisks(content.content_id).length }} 项）</summary>
                      <div
                        v-for="(risk, index) in contentRisks(content.content_id)"
                        :key="risk.risk_id || `${content.content_id}-${index}`"
                        class="risk-item"
                        :class="riskClass(risk.level)"
                      >
                        <div class="risk-item-head">
                          <strong>{{ riskLevelLabel(risk.level) }}</strong>
                          <span>{{ risk.message }}</span>
                          <small
                            >{{ risk.source === "ai" ? "模型复核" : "规则引擎" }}
                            <template v-if="risk.rule_id">
                              · {{ risk.rule_id }} · V{{
                                risk.rule_version || 1
                              }}</template
                            ></small
                          >
                        </div>
                        <div v-if="risk.matched_text" class="risk-item-line">
                          命中原文：<mark>{{ risk.matched_text }}</mark>
                          <template v-if="risk.replacement">
                            → 建议替换为 <b>{{ risk.replacement }}</b></template
                          >
                        </div>
                        <div v-if="risk.legal_basis" class="risk-item-line">
                          依据：{{ risk.legal_basis }}
                        </div>
                        <div v-if="risk.suggestion" class="risk-item-line">
                          修改建议：{{ risk.suggestion }}
                        </div>
                        <div
                          v-if="risk.risk_id && isReviewableRisk(risk)"
                          class="risk-review"
                        >
                          <v-btn-toggle
                            v-model="reviewDraft(risk.risk_id).decision"
                            density="compact"
                            divided
                            color="primary"
                            :disabled="!canReviewCompliance"
                          >
                            <v-btn value="adopt" size="x-small">采纳建议</v-btn>
                            <v-btn value="keep" size="x-small">保留原文</v-btn>
                          </v-btn-toggle>
                          <v-text-field
                            v-model="reviewDraft(risk.risk_id).note"
                            density="compact"
                            variant="outlined"
                            hide-details
                            :disabled="!canReviewCompliance"
                            :label="
                              risk.level === 'caution'
                                ? '合规批注（谨慎项必填）'
                                : '合规批注（可选）'
                            "
                          />
                        </div>
                      </div>
                    </details>
                    <div v-else-if="!copyRestriction(content)" class="quality-ok">
                      <v-icon
                        icon="mdi-check-circle-outline"
                        size="18"
                      />
                      {{ approvalDone("compliance") ? "合规部已确认。" : "未发现风险项，仍需合规部人工确认。" }}
                    </div>
                  </article>
                </section>
              </div>
            </div>

            <!-- 早期批次的评论回复可能仅保存在规划中，没有独立稿件。 -->
            <template
              v-if="contentBatch?.comment_replies?.length
                && (!selectedChannel || selectedChannel === '评论区预埋')
                && !collapsedChannels.has('评论区预埋')
                && !contents.some(item => item.batch_role === 'comment_replies' || batchContentChannel(item) === '评论区预埋')"
            >
              <h4>
                {{ displayStepNo(9) }}.3 评论区预埋话术（{{
                  contentBatch.comment_replies.length
                }}条标准回复）
              </h4>
              <ol>
                <li v-for="row in contentBatch.comment_replies" :key="row.q">
                  <b>"{{ row.q }}"</b> → "{{ row.a }}"
                </li>
              </ol>
            </template>

            <div v-if="contentBatch" id="batch-checklist-section" class="batch-checklist">
              <div class="d-flex align-center justify-space-between">
                <strong>确认内容（市场确认前须全部勾选）</strong>
                <v-btn
                  size="small"
                  variant="tonal"
                  color="primary"
                  prepend-icon="mdi-check-all"
                  :disabled="readOnly || approvalDone('market')"
                  @click="selectAllBatchChecklist"
                  >一键全选</v-btn
                >
              </div>
              <v-checkbox
                v-for="item in batchChecklistOptions"
                :key="item.key"
                v-model="batchChecklist"
                :value="item.key"
                :label="item.text"
                density="compact"
                hide-details
                :disabled="readOnly || approvalDone('market')"
              />
            </div>
          </section>

          <v-dialog v-model="reworkDialog" max-width="520">
            <v-card :title="`分平台返工 · ${reworkChannel}`">
              <v-card-text>
                <v-select
                  v-model="reworkReason"
                  :items="reworkReasonOptions"
                  item-title="text"
                  item-value="key"
                  label="返工原因"
                  variant="outlined"
                  density="compact"
                />
                <v-textarea
                  v-model="reworkComment"
                  label="返工批注（必填，将作为重写要求）"
                  variant="outlined"
                  rows="3"
                  counter="500"
                  maxlength="500"
                />
                <small>返工仅重写该平台内容，并重置市场/合规/终审签字。</small>
              </v-card-text>
              <v-card-actions>
                <v-spacer />
                <v-btn variant="text" @click="reworkDialog = false">取消</v-btn>
                <v-btn
                  color="warning"
                  variant="flat"
                  :disabled="
                    !!reworkLoading || !reworkReason || !reworkComment.trim()
                  "
                  @click="submitRework"
                  >确认返工</v-btn
                >
              </v-card-actions>
            </v-card>
          </v-dialog>

          <div v-if="!contents.length" class="empty-state">
            完成合规过滤后选择平台生成内容。系统不会自动发布。
          </div>

          <details v-if="projectLevelRisks.length" class="review-details">
            <summary>项目风险与建议（{{ projectLevelRisks.length }} 项）</summary>
            <div
              v-for="(risk, index) in projectLevelRisks"
              :key="risk.risk_id || `project-risk-${index}`"
              class="risk-item"
              :class="riskClass(risk.level)"
            >
              <div class="risk-item-head">
                <strong>{{ riskLevelLabel(risk.level) }}</strong>
                <span>{{ risk.message }}</span>
                <small>{{ risk.platform || "全部平台" }}</small>
              </div>
              <div v-if="risk.suggestion" class="risk-item-line">
                修改建议：{{ risk.suggestion }}
              </div>
            </div>
          </details>

          <section v-if="contents.length" class="compliance-section">
            <header>
              <h4>
                中睿合规专家在线答疑（{{
                  complianceKb?.expert_sla_hours || 24
                }}小时响应）
              </h4>
            </header>
            <div class="platform-picker">
              <CustomerServiceButton />
            </div>
            <article
              v-for="ticket in complianceTickets"
              :key="ticket.ticket_id"
              class="compliance-ticket"
            >
              <header>
                <strong>{{ ticket.ticket_id }}</strong>
                <v-chip
                  size="x-small"
                  variant="tonal"
                  :color="ticket.status === 'answered' ? 'success' : 'warning'"
                  >{{
                    ticket.status === "answered" ? "已答复" : "待答复"
                  }}</v-chip
                >
                <small
                  >{{ ticket.expert_team }} · 截止
                  {{ formatDateTime(ticket.due_at) }}</small
                >
              </header>
              <p>{{ ticket.question }}</p>
              <p v-if="ticket.status === 'answered'" class="ticket-answer">
                <b>{{ ticket.answered_by }}：</b>{{ ticket.answer }}
              </p>
              <div v-else class="platform-picker">
                <v-text-field
                  v-model="ticketAnswerDraft(ticket.ticket_id).answer"
                  label="登记专家答复"
                  density="compact"
                  variant="outlined"
                  hide-details
                  :disabled="readOnly"
                />
                <v-text-field
                  v-model="ticketAnswerDraft(ticket.ticket_id).expertName"
                  label="答复专家"
                  density="compact"
                  variant="outlined"
                  hide-details
                  :disabled="readOnly"
                />
                <v-btn
                  size="small"
                  variant="tonal"
                  :loading="ticketSubmitting"
                  :disabled="readOnly"
                  @click="answerComplianceTicket(ticket.ticket_id)"
                  >登记</v-btn
                >
              </div>
            </article>
          </section>

          <section v-if="contents.length" id="content-compliance-review" class="compliance-section">
            <header>
              <h4>合规部人工确认（勾选后点击确认即可）</h4>
              <v-chip
                size="small"
                variant="tonal"
                :color="pendingReviewCount ? 'warning' : 'success'"
                >待批注 {{ pendingReviewCount }} /
                {{ reviewableRisks.length }}</v-chip
              >
              <v-btn
                v-if="!complianceRecord"
                size="small"
                variant="tonal"
                color="primary"
                prepend-icon="mdi-check-all"
                :disabled="!canReviewCompliance || !pendingReviewCount"
                @click="adoptAllComplianceReviews"
                >一键批注全部（采纳建议）</v-btn
              >
            </header>
            <template v-if="complianceRecord">
              <div class="compliance-record">
                <div><b>审查记录</b>{{ complianceRecord.record_id }}</div>
                <div>
                  <b>签字</b>{{ complianceRecord.signer_name }}（{{
                    complianceRecord.signer_title
                  }}）
                </div>
                <div>
                  <b>知识库版本</b>{{ complianceRecord.kb_builder }} ·
                  {{ complianceRecord.kb_version }} · 规则 V{{
                    complianceRecord.rule_version
                  }}
                </div>
                <div>
                  <b>检索日期</b
                  >{{ formatDateTime(complianceRecord.retrieval_date) }}
                </div>
                <div>
                  <b>处理情况</b>谨慎项批注
                  {{ complianceRecord.caution_reviewed }} 条 · 采纳替换
                  {{ complianceRecord.replace_adopted }} 条 · 答疑工单
                  {{ complianceRecord.expert_ticket_ids?.length || 0 }} 个
                </div>
                <div v-if="complianceRecord.endorsement">
                  <b>签备</b>{{ complianceRecord.endorsement }}
                </div>
              </div>
            </template>
            <div v-else class="compliance-sign-form">
              <v-checkbox
                v-model="citationCovered"
                label="已确认文献引证完整覆盖所有合规风险点"
                density="compact"
                hide-details
                :disabled="!canReviewCompliance"
              />
            </div>
          </section>

          <div id="content-approvals" class="approval-grid">
            <article :class="{ done: approvalDone('market') }">
              <v-icon icon="mdi-account-tie-outline" /><strong>市场确认</strong
              ><span>{{ approvalDone("market") ? "已签字" : "待签字" }}</span
              ><v-btn
                size="small"
                variant="tonal"
                :disabled="
                  readOnly || !contents.length || approvalDone('market')
                "
                :loading="actionLoading"
                @click="approve('market_confirm')"
                >确认</v-btn
              >
            </article>
            <article :class="{ done: approvalDone('compliance') }">
              <v-icon icon="mdi-shield-check-outline" /><strong>合规确认</strong
              ><span>{{
                approvalDone("compliance") ? "已确认" : "待确认"
              }}</span
              ><v-btn
                size="small"
                variant="tonal"
                :disabled="
                  readOnly ||
                  !approvalDone('market') ||
                  hasBlockingRisk ||
                  approvalDone('compliance')
                "
                :loading="actionLoading"
                @click="approve('compliance_confirm')"
                >确认</v-btn
              >
            </article>
            <article :class="{ done: approvalDone('final') }">
              <v-icon icon="mdi-check-decagram-outline" /><strong
                >品牌终审</strong
              ><span>{{ approvalDone("final") ? "已通过" : "待终审" }}</span
              ><v-btn
                size="small"
                color="primary"
                :disabled="
                  readOnly ||
                  !approvalDone('compliance') ||
                  hasBlockingRisk ||
                  approvalDone('final')
                "
                :loading="actionLoading"
                @click="submitFinalApprove"
                >终审</v-btn
              >
            </article>
          </div>
          <div
            v-if="contents.length && !approvalDone('final') && !readOnly"
            class="d-flex justify-end mb-3"
          >
            <v-btn
              color="primary"
              prepend-icon="mdi-lightning-bolt"
              :loading="oneClickApproving"
              :disabled="actionLoading || !!reworkLoading"
              @click="oneClickApprove"
              >一键审批进入下一步</v-btn
            >
          </div>
          <v-alert
            v-if="reworkLoading"
            type="info"
            variant="tonal"
            density="compact"
            class="mb-3"
          >
            <div class="d-flex align-center ga-2">
              <v-progress-circular indeterminate size="16" width="2" />
              「{{ reworkLoading }}」返工重写中，已用时
              {{ reworkElapsedText }}（通常 2-5 分钟），完成后自动刷新内容
            </div>
          </v-alert>
          <v-alert
            v-if="contents.length && approvalBlockers.length"
            icon="mdi-alert-circle"
            color="#FFF8E1"
            variant="flat"
            border="start"
            border-color="warning"
            density="compact"
            class="mb-3 approval-blocker-alert"
          >
            <div class="d-flex align-center flex-wrap">
              <b>当前无法进入下一步的原因：</b>
              <v-btn
                v-if="approvalBlockers.some((item) => item.fixable)"
                size="x-small"
                variant="flat"
                color="#69B076"
                class="ml-1"
                prepend-icon="mdi-shield-check"
                :disabled="
                  readOnly ||
                  (!!reworkLoading && reworkLoading !== FIX_ALL_LABEL)
                "
                :loading="reworkLoading === FIX_ALL_LABEL"
                @click="fixAllViolations"
                >{{ FIX_ALL_LABEL }}</v-btn
              >
            </div>
            <ul class="approval-blockers">
              <li v-for="item in approvalBlockers" :key="item.text">
                {{ item.text }}
                <v-btn
                  v-for="channel in item.channels || []"
                  :key="channel"
                  size="x-small"
                  variant="tonal"
                  color="warning"
                  class="ml-1"
                  prepend-icon="mdi-wrench"
                  :disabled="
                    readOnly || (!!reworkLoading && reworkLoading !== channel)
                  "
                  :loading="reworkLoading === channel"
                  @click="fixChannelViolations(channel)"
                  >修复「{{ channel }}」</v-btn
                >
              </li>
            </ul>
          </v-alert>
          <section
            v-if="contents.length"
            class="compliance-section final-review-section"
          >
            <header>
              <h4>品牌终审（品牌总监 / 业务负责人，典型 30-60 分钟）</h4>
              <v-chip
                size="small"
                variant="tonal"
                :color="auditChainGaps.length ? 'warning' : 'success'"
                >{{
                  auditChainGaps.length
                    ? `审计链缺环：${auditChainGaps.join("、")}`
                    : "审计链齐备"
                }}</v-chip
              >
            </header>
            <div v-if="finalRecord" class="compliance-record">
              <div><b>终审凭证</b>{{ finalRecord.record_id }}</div>
              <div>
                <b>签字</b>{{ finalRecord.signer_name }}（{{
                  finalRecord.signer_title
                }}）
              </div>
              <div>
                <b>确认跨度</b>
                <template v-if="auditChainDuration"
                  >{{ auditChainDuration.text }}（业务确认的首末时间跨度，按
                  {{ auditChainDuration.steps }} 个现行确认节点统计）</template
                >
                <template v-else
                  >{{ finalRecord.duration_minutes }} 分钟</template
                >
              </div>
              <div v-if="finalRecord.business_goal_note">
                <b>业务目标</b>{{ finalRecord.business_goal_note }}
              </div>
              <div>
                <b>发布授权</b
                >{{
                  finalRecord.publish_authorization?.authorized
                    ? "已授权"
                    : "未授权"
                }}
                · 渠道
                {{
                  (finalRecord.publish_authorization?.channels || []).join(
                    "、",
                  ) || "全部"
                }}
                <template v-if="finalRecord.publish_authorization?.start_date">
                  · 自
                  {{ finalRecord.publish_authorization.start_date }}
                  起</template
                >
              </div>
              <div><b>审计链归档</b>{{ activeAuditChain.length }} 个现行节点已归档</div>
            </div>
            <div v-else class="final-sign-form">
              <v-alert
                v-if="finalLockReason"
                type="info"
                variant="tonal"
                density="compact"
                icon="mdi-lock-outline"
                >{{ finalLockReason }}</v-alert
              >
              <div class="final-sign-fields">
                <v-combobox
                  v-model="finalSignerTitle"
                  :items="finalTitleOptions"
                  label="职务（品牌总监/业务负责人）"
                  density="compact"
                  variant="outlined"
                  hide-details="auto"
                  :error-messages="
                    finalTouched && !finalTitleValid
                      ? '须为品牌总监或业务负责人，不可代签'
                      : ''
                  "
                  :disabled="finalFormLocked"
                />
                <v-text-field
                  v-model.number="finalDuration"
                  type="number"
                  min="1"
                  label="确认时长（分钟）"
                  density="compact"
                  variant="outlined"
                  hide-details="auto"
                  :messages="finalDurationHint"
                  :disabled="finalFormLocked"
                />
                <v-text-field
                  v-model="finalStartDate"
                  type="date"
                  :min="todayStr"
                  label="发布开始日期"
                  density="compact"
                  variant="outlined"
                  hide-details
                  :disabled="finalFormLocked || !finalAuthorized"
                />
              </div>
              <v-textarea
                v-model="finalGoalNote"
                label="业务目标达成度说明"
                rows="2"
                auto-grow
                counter="500"
                maxlength="500"
                density="compact"
                variant="outlined"
                hide-details="auto"
                :disabled="finalFormLocked"
              />
              <div class="final-checklist-head">
                <span
                  >终审清单（{{ finalChecklist.length }}/{{
                    finalChecklistOptions.length
                  }}）</span
                >
                <v-btn
                  size="small"
                  variant="tonal"
                  :prepend-icon="
                    finalChecklistAllChecked
                      ? 'mdi-checkbox-blank-outline'
                      : 'mdi-checkbox-multiple-marked-outline'
                  "
                  :disabled="finalFormLocked"
                  @click="toggleFinalChecklistAll"
                  >{{
                    finalChecklistAllChecked ? "取消全选" : "一键全选"
                  }}</v-btn
                >
              </div>
              <div class="final-checklist">
                <v-checkbox
                  v-for="item in finalChecklistOptions"
                  :key="item.key"
                  v-model="finalChecklist"
                  :value="item.key"
                  :label="item.text"
                  density="compact"
                  hide-details="auto"
                  :messages="finalChecklistItemLockReason(item.key)"
                  :disabled="
                    finalFormLocked ||
                    Boolean(finalChecklistItemLockReason(item.key))
                  "
                />
              </div>
              <div class="compliance-sign-form">
                <v-switch
                  v-model="finalAuthorized"
                  label="授权进入发布"
                  color="primary"
                  density="compact"
                  hide-details
                  :disabled="finalFormLocked"
                />
                <v-select
                  v-model="finalChannels"
                  :items="contentChannels"
                  label="授权渠道（不选为全部）"
                  multiple
                  chips
                  closable-chips
                  density="compact"
                  variant="outlined"
                  hide-details
                  :disabled="finalFormLocked || !finalAuthorized"
                />
              </div>
              <div class="final-submit-bar">
                <span
                  v-if="!finalFormLocked && finalMissing.length"
                  class="final-missing"
                >
                  还差 {{ finalMissing.length }} 项：{{
                    finalMissing.join("；")
                  }}
                </span>
                <span v-else-if="!finalFormLocked" class="final-ready">
                  <v-icon icon="mdi-check-circle-outline" size="small" />
                  终审条件已满足
                </span>
                <v-btn
                  color="primary"
                  prepend-icon="mdi-check-decagram-outline"
                  :disabled="finalFormLocked || hasBlockingRisk"
                  :loading="actionLoading"
                  @click="submitFinalApprove"
                  >签字并终审通过</v-btn
                >
              </div>
            </div>
          </section>

          <section v-if="auditChain.length" class="compliance-section">
            <header>
              <h4>确认留痕表（含历史记录）</h4>
            </header>
            <div class="audit-chain-table">
              <table>
                <thead>
                  <tr>
                    <th>步骤</th>
                    <th>产出物</th>
                    <th>确认人</th>
                    <th>留痕</th>
                    <th>状态</th>
                    <th>确认时间</th>
                    <th>步骤历时</th>
                    <th>签字</th>
                    <th>批注</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="row in auditChain"
                    :key="row.step"
                    :class="{ gap: !row.removed && row.step < 7 && row.status !== 'confirmed' }"
                  >
                    <td>{{ row.step_label }}</td>
                    <td>{{ row.output }}</td>
                    <td>{{ row.confirmer }}</td>
                    <td>{{ row.trace }}</td>
                    <td>
                      <v-chip
                        size="x-small"
                        variant="tonal"
                        :color="!row.removed && row.status === 'confirmed' ? 'success' : 'grey'"
                        >{{ row.removed ? "历史记录（已移除）" : row.status_text }}</v-chip
                      >
                    </td>
                    <td>
                      {{
                        row.confirmed_at ? formatDateTime(row.confirmed_at) : ""
                      }}
                    </td>
                    <td>{{ auditChainStepDuration(row) }}</td>
                    <td>{{ row.signer || "" }}</td>
                    <td>{{ maskModelLabel(row.comment) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="export-meta">
              <div>
                <h5>导出物清单</h5>
                <ul>
                  <li v-for="item in exportChecklist" :key="item.text">
                    <v-icon
                      size="18"
                      :color="item.done ? 'success' : 'grey'"
                      :icon="
                        item.done
                          ? 'mdi-checkbox-marked'
                          : 'mdi-checkbox-blank-outline'
                      "
                    />{{ item.text }}
                  </li>
                </ul>
              </div>
              <!-- <div>
                <h5>复用机制</h5>
                <p>
                  同 SKU 复投时 Step 1-4
                  可直接复用本次确认结论；法规/平台规则变化时仅需重跑 Step 5。
                </p>
                <p v-if="skuReuse?.available" class="reuse-hint">
                  该 SKU 已有终审归档（{{
                    formatDateTime(skuReuse.archived_at || "")
                  }}），可复用 Step
                  {{ (skuReuse.reusable_steps || [1, 2, 3, 4]).join("、") }}
                  <template v-if="skuReuse.rule_changed"
                    >；检测到合规规则已变化，需重跑 Step 5。</template
                  >
                </p>
              </div> -->
            </div>
          </section>

          <div class="step-actions split">
            <span class="compliance-boundary"
              >内部审核不等同于行政广告审查，发布前仍须按企业制度复核.</span
            >
            <div class="export-buttons">
              <v-btn
                color="primary"
                variant="flat"
                prepend-icon="mdi-file-eye-outline"
                :loading="reportPreview.loading"
                @click="openReportPreview"
                >全流程报告预览</v-btn
              >
              <v-btn
                variant="tonal"
                prepend-icon="mdi-file-document-outline"
                :loading="exporting"
                @click="exportApproval('approval-report.md')"
                >飞书文档</v-btn
              >
              <v-btn
                variant="tonal"
                prepend-icon="mdi-table-large"
                :loading="exporting"
                @click="exportApproval('feishu-bitable.xlsx')"
                >飞书多维表格</v-btn
              >
              <v-btn
                variant="tonal"
                prepend-icon="mdi-microsoft-excel"
                :loading="exporting"
                @click="exportApproval('approval.xlsx')"
                >Excel 审批包</v-btn
              >
              <v-btn
                variant="tonal"
                prepend-icon="mdi-code-json"
                :loading="exporting"
                @click="exportApproval('full-report.json')"
                >JSON（内容管理系统）</v-btn
              >
            </div>
          </div>
        </div>
      </div>

      <v-dialog v-model="retryDialog" max-width="480">
        <v-card title="重试此步骤">
          <v-card-text>
            <p class="mb-3">
              将返工到「{{
                activeStepMeta.title
              }}」并重新执行，后续已完成步骤需要重新确认。
            </p>
            <v-text-field
              v-model="retryComment"
              label="重试原因（必填）"
              variant="outlined"
              hide-details
              autofocus
            />
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <v-btn variant="text" @click="retryDialog = false">取消</v-btn>
            <v-btn
              color="warning"
              variant="tonal"
              :loading="actionLoading"
              :disabled="!retryComment.trim()"
              @click="confirmRetryStep"
              >确认重试</v-btn
            >
          </v-card-actions>
        </v-card>
      </v-dialog>

      <div v-if="false" class="workflow-controls">
        <div>
          <v-text-field
            v-model="workflowComment"
            label="返工/终止批注"
            placeholder="执行返工或终止时必填"
            variant="outlined"
            hide-details
          />
          <v-select
            v-model="reworkTarget"
            :items="reworkOptions"
            label="返工到步骤"
            variant="outlined"
            hide-details
          />
          <v-select
            v-if="isApproved || approvalDone('compliance')"
            v-model="finalReworkReason"
            :items="finalReworkReasons"
            label="终审返工原因"
            variant="outlined"
            hide-details
          />
        </div>
        <div v-if="project?.final_reviews?.length" class="final-reviews">
          <strong>整体复盘记录</strong>
          <p v-for="review in project?.final_reviews" :key="review.review_id">
            {{ formatDateTime(review.time) }} · {{ review.operator }} ·
            {{ review.reason_text }} → 返工至 Step
            {{ displayStepNo(review.target_step) }}
            <template v-if="review.was_approved">（终审后撤回）</template>：{{
              review.comment
            }}
          </p>
        </div>
        <div>
          <v-btn
            color="warning"
            variant="tonal"
            :loading="actionLoading"
            :disabled="literatureUploading"
            @click="reworkProject"
            >返工</v-btn
          >
          <v-btn
            v-if="!isApproved"
            color="error"
            variant="tonal"
            :loading="actionLoading"
            :disabled="literatureUploading"
            @click="terminateProject"
            >终止项目</v-btn
          >
        </div>
      </div>
    </section>

    <section class="history-section">
      <div class="section-heading section-heading--compact">
        <div>
          <span class="section-kicker">HISTORY</span>
          <h2>最近项目</h2>
        </div>
      </div>
      <div v-if="history.length" class="history-grid">
        <div
          v-for="item in history"
          :key="item.project_id"
          class="history-card"
        >
          <button
            type="button"
            class="history-card-main"
            :disabled="
              openingProjectId === item.project_id ||
              deletingProjectId === item.project_id
            "
            @click="openProject(item.project_id)"
          >
            <div>
              <v-icon icon="mdi-file-document-check-outline" size="22" /><v-chip
                :color="historyStatusColor(item)"
                size="x-small"
                variant="tonal"
                >{{ historyStatusLabel(item) }}</v-chip
              >
            </div>
            <strong>{{ item.product_name }}</strong>
            <span>{{ item.filename }}</span>
            <small
              >步骤 {{ displayStepNo(item.workflow_step || 1) }}/{{
                visibleWorkflowSteps.length
              }}
              · {{ item.field_count }} 个字段 ·
              {{ item.keyword_count }} 个关键词 ·
              {{ formatDateTime(item.updated_at) }}</small
            >
          </button>
          <div class="history-card-actions">
            <v-btn
              size="small"
              variant="tonal"
              color="primary"
              prepend-icon="mdi-pencil-outline"
              :loading="openingProjectId === item.project_id"
              :disabled="!!deletingProjectId"
              @click="openProject(item.project_id)"
              >修改</v-btn
            >
            <v-btn
              size="small"
              variant="tonal"
              color="error"
              prepend-icon="mdi-delete-outline"
              :loading="deletingProjectId === item.project_id"
              :disabled="
                !!openingProjectId ||
                (!!deletingProjectId && deletingProjectId !== item.project_id)
              "
              @click="confirmDeleteProject(item)"
              >删除</v-btn
            >
          </div>
        </div>
      </div>
      <div v-else class="history-empty">
        暂无历史项目，完成首次识别后会显示在这里。
      </div>
    </section>

    <v-dialog v-model="deleteDialog" max-width="420">
      <v-card title="确认删除项目">
        <v-card-text
          >确定删除「{{
            projectToDelete?.product_name
          }}」吗？原始文件和项目记录将一并删除，且无法恢复。</v-card-text
        >
        <v-card-actions>
          <v-spacer />
          <v-btn
            variant="text"
            :disabled="!!deletingProjectId"
            @click="deleteDialog = false"
            >取消</v-btn
          >
          <v-btn
            color="error"
            variant="tonal"
            :loading="!!deletingProjectId"
            @click="deleteProject"
            >确认删除</v-btn
          >
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="previewImage.show" max-width="1100">
      <v-card>
        <v-card-title class="d-flex align-center">
          <span class="text-truncate">
            <template v-if="previewImageCurrent">
              图{{ previewImageCurrent.index }}（{{
                previewImageCurrent.aspect
              }}）：{{ previewImageCurrent.asset }}
            </template>
          </span>
          <v-chip
            v-if="previewImagePosition.total > 1"
            size="small"
            variant="tonal"
            class="ml-2 flex-shrink-0"
            >{{ previewImagePosition.current }}/{{
              previewImagePosition.total
            }}</v-chip
          >
          <v-spacer />
          <v-btn
            icon="mdi-close"
            size="small"
            variant="text"
            aria-label="关闭"
            @click="previewImage.show = false"
          />
        </v-card-title>
        <v-card-text class="text-center content-image-preview">
          <img
            v-if="
              previewImageCurrent && imageUrls[previewImageCurrent.filename]
            "
            :src="imageUrls[previewImageCurrent.filename]"
            :alt="previewImageCurrent.asset"
            :title="previewImageCurrent.prompt"
            style="max-width: 100%; max-height: 80vh; object-fit: contain"
          />
          <div v-else class="content-image-preview__loading">加载中…</div>
          <template v-if="previewImagePosition.total > 1">
            <v-btn
              class="content-image-preview__nav content-image-preview__nav--prev"
              icon="mdi-chevron-left"
              size="small"
              aria-label="上一张配图"
              title="上一张"
              @click="switchPreviewImage(-1)"
            />
            <v-btn
              class="content-image-preview__nav content-image-preview__nav--next"
              icon="mdi-chevron-right"
              size="small"
              aria-label="下一张配图"
              title="下一张"
              @click="switchPreviewImage(1)"
            />
          </template>
        </v-card-text>
      </v-card>
    </v-dialog>

    <v-dialog v-model="reportPreview.show" max-width="1000" scrollable>
      <v-card>
        <v-card-title class="d-flex align-center flex-wrap ga-2">
          <span>全流程报告预览</span>
          <v-chip v-if="isApproved" size="small" color="success" variant="tonal"
            >已终审</v-chip
          >
          <v-chip v-else size="small" color="warning" variant="tonal"
            >未终审（草稿）</v-chip
          >
          <v-spacer />
          <v-btn
            size="small"
            variant="tonal"
            prepend-icon="mdi-language-markdown-outline"
            :disabled="!reportPreview.markdown"
            @click="downloadReport('md')"
            >下载 Markdown</v-btn
          >
          <v-btn
            size="small"
            variant="tonal"
            prepend-icon="mdi-language-html5"
            :disabled="!reportPreview.html"
            @click="downloadReport('html')"
            >下载 HTML</v-btn
          >
          <v-btn
            size="small"
            color="primary"
            variant="flat"
            prepend-icon="mdi-printer-outline"
            :disabled="!reportPreview.html"
            @click="printReport"
            >打印 / 另存为 PDF</v-btn
          >
          <v-btn
            icon="mdi-close"
            variant="text"
            size="small"
            @click="reportPreview.show = false"
          />
        </v-card-title>
        <div class="d-flex align-center flex-wrap ga-2 px-4 pb-3">
          <span class="text-caption text-medium-emphasis">一键导出：</span>
          <v-btn
            size="small"
            variant="tonal"
            prepend-icon="mdi-file-document-outline"
            :loading="exporting"
            @click="exportApproval('approval-report.md')"
            >飞书文档</v-btn
          >
          <v-btn
            size="small"
            variant="tonal"
            prepend-icon="mdi-table-large"
            :loading="exporting"
            @click="exportApproval('feishu-bitable.xlsx')"
            >飞书多维表格</v-btn
          >
          <v-btn
            size="small"
            variant="tonal"
            prepend-icon="mdi-microsoft-excel"
            :loading="exporting"
            @click="exportApproval('approval.xlsx')"
            >Excel 审批包</v-btn
          >
          <v-btn
            size="small"
            variant="tonal"
            prepend-icon="mdi-code-json"
            :loading="exporting"
            @click="exportApproval('full-report.json')"
            >JSON</v-btn
          >
        </div>
        <v-divider />
        <v-card-text style="max-height: 75vh">
          <div v-if="reportPreview.loading" class="text-center pa-6">
            <v-progress-circular indeterminate color="primary" />
          </div>
          <!-- eslint-disable-next-line vue/no-v-html -->
          <article
            v-else
            class="report-preview-body"
            v-html="reportPreview.html"
          />
        </v-card-text>
      </v-card>
    </v-dialog>

    <v-snackbar
      v-model="snackbar.show"
      :color="snackbar.color"
      location="top center"
      :timeout="5000"
      >{{ snackbar.message }}</v-snackbar
    >
  </div>
</template>

<script setup lang="ts">
defineOptions({ name: "PharmaTranslatorPage" });

import {
  computed,
  nextTick,
  onActivated,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from "vue";
import type { AxiosError } from "axios";
import {
  pharmaTranslatorApi,
  type ComplianceKnowledgeBase,
  type ComplianceFilterState,
  type FilterDisposal,
  type FilterInventoryItem,
  type ComplianceLabel,
  type ComplianceReviewDecision,
  type ComplianceRisk,
  type CompetitorCapabilities,
  type CompetitorGap,
  type CompetitorMode,
  type CompetitorPlatform,
  type PharmaClaim,
  type PharmaContent,
  type PharmaDimension,
  type PharmaField,
  type PharmaLiteratureClaim,
  type PharmaLiteratureRedline,
  type PharmaProject,
  type PharmaProjectSummary,
  type PharmaSceneCandidate,
  type PharmaWorkflowAction,
  type LiteratureTier,
  type PharmaLiteratureOperation,
  type AuditChainRow,
  type PharmaApprovalExportKind,
  type PharmaAuditEvent,
  type SkuReuseStatus,
} from "@/api/pharmaTranslator";
import { knowledgeApi } from "@/api/v1";
import { displaySource, groupScanNotices, prepareGapSelection, type ScanRetry } from "@/utils/competitorSource";
import CompetitorSourceDialog from "@/components/pharma/CompetitorSourceDialog.vue";
import { copyToClipboard } from "@/utils/clipboard";
import {
  contentWithFootnotes,
  displayFootnotes,
  formatClaimsWithFootnotes,
  groupLiteratureClaims,
  leafletFootnotes,
  mergePageLabels,
} from "@/utils/pharmaLiterature";
import CustomerServiceButton from "@/components/shared/CustomerServiceButton.vue";
import MarkdownIt from "markdown-it";
import DOMPurify from "dompurify";

const workflowSteps = [
  {
    step: 1,
    title: "品名与说明书",
    subtitle: "OCR / 字段确认",
    description: "核对 8 项关键字段及原文证据，确认后冻结产品档案版本。",
  },
  {
    step: 2,
    title: "多维拆解",
    subtitle: "事实 / 安全约束",
    description: "核对成分、功效、人群、批号多维候选及独立安全约束。",
    hidden: true,
  },
  {
    step: 3,
    title: "文献验证",
    subtitle: "卖点 / 三色证据",
    description:
      "结合企业文献、说明书、本地知识库和公开文献验证卖点。",
  },
  {
    step: 4,
    title: "竞品扫描",
    subtitle: "真实采集 / 缺口地图",
    description:
      "实时采集小红书/抖音/电商/知乎竞品内容，由已配置的生成模型分析内容缺口与机会优先级，市场部+运营选定 P0/P1 蓝海切口。",
  },
  {
    step: 5,
    title: "场景生成",
    subtitle: "竞品分析 / 情境痛点",
    description:
      "竞品分析后自动生成生活场景，选择重点场景后进入合规过滤。",
  },
  {
    step: 6,
    title: "合规过滤",
    subtitle: "三级规则 / 存量处置",
    description:
      "对已选场景的文案与话术执行中睿合规过滤，同步检查竞品样本与品牌存量，提交合规部复核。",
  },
  {
    step: 7,
    title: "搜索词与优先级",
    subtitle: "来源 / 评分",
    description: "确认关键词来源、观测时间和可解释优先级，不伪装真实热度。",
    hidden: true,
  },
  {
    step: 8,
    title: "医学确认",
    subtitle: "Claim / 证据等级",
    description: "逐条确认卖点和证据等级；无证据卖点不能进入内容生成。",
    hidden: true,
  },
  {
    step: 9,
    title: "内容与审批",
    subtitle: "合规 / 终审 / 导出",
    description: "基于已确认卖点、竞品分析与现有渠道生成内容，完成合规复核与品牌终审。",
  },
];
// 保留后端步骤编号，页面仅展示当前流程中的步骤。
const visibleWorkflowSteps = workflowSteps.filter((step) => !step.hidden);
function visibleStepAtOrAfter(step: number) {
  return visibleWorkflowSteps.find((item) => item.step >= step)?.step || 9;
}
const previousStep = computed(() =>
  [...visibleWorkflowSteps].reverse().find((step) => step.step < activeStep.value)?.step,
);
const nextStep = computed(() =>
  visibleWorkflowSteps.find((step) => step.step > activeStep.value)?.step,
);
function displayStepNo(step: number) {
  const index = visibleWorkflowSteps.findIndex((item) => item.step >= step);
  return index === -1 ? visibleWorkflowSteps.length : index + 1;
}
// 证据摘录展示去重：同一行原文只显示一次，同一来源同一页只列一次
function uniqueSourceText(text?: string | null) {
  const seen = new Set<string>();
  return String(text || "")
    .split("\n")
    .filter((line) => {
      const key = line.replace(/[\s\p{P}]/gu, "");
      if (key.length < 4) return true;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .join("\n")
    .trim();
}
function uniqueEvidenceSources<
  T extends { source_label?: string; page_no?: number | null },
>(evidence?: T[] | null) {
  const seen = new Set<string>();
  return (evidence || []).filter((source) => {
    const key = `${source.source_label || ""}|${source.page_no ?? ""}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}
const productTypes = [
  "自动识别",
  "OTC",
  "RX",
  "医疗器械",
  "保健食品",
  "消字号",
  "食字号",
];

const productName = ref("");
const productType = ref("自动识别");
const selectedFile = ref<File | null>(null);
const previewUrl = ref("");
const dragging = ref(false);
const fileInput = ref<HTMLInputElement | null>(null);
const analyzing = ref(false);
const actionLoading = ref(false);
const actionRequests = new Set<string>();
let projectContext = 0;
function resetProjectContext() {
  projectContext += 1;
  actionLoading.value = false;
  analyzing.value = false;
  channelsAnalyzing.value = false;
  resetLiteratureActivity();
  competitorScanning.value = false;
  competitorAnalyzing.value = false;
  competitorAutoRunning.value = false;
  sceneGenerating.value = false;
  if (typeof sceneImport !== "undefined") sceneImport.value = emptySceneImport();
  batchGenerating.value = false;
  topicsSaving.value = false;
  imageLoading.value = "";
  allImagesLoading.value = false;
  ticketSubmitting.value = false;
  filterRunning.value = false;
  return projectContext;
}
function isCurrentProject(projectId: string, context: number) {
  return context === projectContext && project.value?.project_id === projectId;
}
const exporting = ref(false);
const loadingHistory = ref(false);
const openingProjectId = ref("");
const deletingProjectId = ref("");
const deleteDialog = ref(false);
const projectToDelete = ref<PharmaProjectSummary | null>(null);
const project = ref<PharmaProject | null>(null);
const history = ref<PharmaProjectSummary[]>([]);
const activeStep = ref(1);
const keywordSearch = ref("");
const workflowComment = ref("");
const reworkTarget = ref(1);
const finalReworkReason = ref("");
const finalReworkReasons = [
  { title: "常规返工（非终审）", value: "" },
  { title: "业务目标偏离 → 整体复盘", value: "business_deviation" },
  { title: "预算超限 → 整体复盘", value: "budget_overrun" },
  { title: "风险未提示 → 整体复盘", value: "risk_unflagged" },
  { title: "审计链缺环 → 整体复盘", value: "audit_gap" },
];
const finalChecklistOptions = [
  { key: "completeness", text: "全流程产出完整性（Step 1-6 产出物齐备）" },
  { key: "business_goal", text: "业务目标达成度已评估" },
  { key: "publish_ready", text: "内容可进入发布" },
  { key: "audit_chain", text: "文献引证链 + 合规审计链齐备" },
];
const finalSigner = ref("");
const finalSignerTitle = ref("品牌总监");
const finalChecklist = ref<string[]>([]);
const finalChecklistAllChecked = computed(() => {
  const selectable = finalChecklistOptions.filter(
    (item) => !finalChecklistItemLockReason(item.key),
  );
  return (
    selectable.length > 0 &&
    selectable.every((item) => finalChecklist.value.includes(item.key))
  );
});
function toggleFinalChecklistAll() {
  finalChecklist.value = finalChecklistAllChecked.value
    ? []
    : finalChecklistOptions
        .filter((item) => !finalChecklistItemLockReason(item.key))
        .map((item) => item.key);
}
const finalDuration = ref(45);
const finalGoalNote = ref("");
const finalAuthorized = ref(false);
const finalChannels = ref<string[]>([]);
const todayStr = (() => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 10);
})();
const finalStartDate = ref(todayStr);
const finalTouched = ref(false);
const finalTitleOptions = ["品牌总监", "业务负责人", "品牌负责人"];
const finalTitleValid = computed(() =>
  /品牌|总监|负责人/.test((finalSignerTitle.value || "").trim()),
);
const finalDurationHint = computed(() => {
  const minutes = Number(finalDuration.value) || 0;
  if (minutes <= 0) return "请填写确认时长";
  if (minutes < 30) return "低于典型 30 分钟，请确认已完整审阅";
  if (minutes > 60) return "超过典型 60 分钟";
  return "";
});
const skuReuse = ref<SkuReuseStatus | null>(null);
const snackbar = ref({ show: false, message: "", color: "success" });

const literatureDocKindOptions = [
  { value: "pharmacopoeia", title: "药典/国家标准" },
  { value: "cnki", title: "知网（CNKI）" },
  { value: "wanfang", title: "万方" },
  { value: "clinical", title: "临床研究/RCT/Meta" },
  { value: "testing", title: "原料/第三方检测报告" },
  { value: "patent", title: "专利/批文/官方公示" },
  { value: "leaflet", title: "说明书/标签" },
  { value: "other", title: "其他资料" },
];
const literatureDocKind = ref("pharmacopoeia");
const literatureFiles = ref<File[]>([]);
const MAX_LITERATURE_MB = 128;
const literatureUploading = ref(false);
const literatureMatching = ref(false);
const literatureBusy = computed(() => literatureMatching.value || literatureUploading.value);
const literatureStage = ref("");
let literatureEpoch = 0;
function resetLiteratureActivity() {
  literatureEpoch += 1;
  literatureUploading.value = false;
  literatureMatching.value = false;
  literatureStage.value = "";
}
// 原请求仍连接时只更新阶段。断线或重新打开项目后由恢复流程接管。
watch(literatureBusy, (busy, _, onCleanup) => {
  const projectId = project.value?.project_id;
  if (!busy || !projectId || literatureStage.value) return;
  const epoch = literatureEpoch;
  const update = async () => {
    if (epoch !== literatureEpoch) return;
    try {
      const response = await pharmaTranslatorApi.literatureStatus(projectId);
      if (epoch !== literatureEpoch) return;
      literatureStage.value = response.data.data.operation?.stage || "";
    } catch {
      // 阶段查询失败不影响原请求。
      return;
    }
    timer = setTimeout(update, 10000);
  };
  let timer = setTimeout(update, 5000);
  onCleanup(() => clearTimeout(timer));
});
const literatureTier = ref<LiteratureTier>("light");
const literatureTierOptions = [
  { value: "light", title: "轻量档：企业文献 + 说明书 + 本地知识库" },
  { value: "standard", title: "标准档：轻量档 + PubMed 公开文献补证" },
];
const literatureLevelDrafts = ref<
  Record<
    string,
    { level: PharmaLiteratureClaim["evidence_level"]; reason: string }
  >
>({});
const literatureSigner = ref({ name: "", title: "" });
const literatureDepartmentOptions = ["医学部", "学术部"] as const;
// 医学部/学术部确认清单四项，须全部勾选方可签字
const literatureChecklistItems = [
  { key: "claims_complete", label: "卖点清单完整" },
  { key: "matches_valid", label: "文献匹配成立" },
  { key: "levels_accurate", label: "三色标签准确" },
  { key: "redlines_complete", label: "禁用卖点无遗漏（已纳入红线清单）" },
] as const;
function emptyLiteratureChecklist(value = false): Record<string, boolean> {
  return Object.fromEntries(
    literatureChecklistItems.map((item) => [item.key, value]),
  );
}
const literatureChecklist = ref<Record<string, boolean>>(
  emptyLiteratureChecklist(),
);
const literatureChecklistDone = computed(() =>
  literatureChecklistItems.every((item) => literatureChecklist.value[item.key]),
);
function selectLiteratureDepartment(department: string) {
  literatureSigner.value.title = department;
  literatureChecklist.value = emptyLiteratureChecklist(true);
}
const literatureSignerQualified = computed(() => {
  const signer = `${literatureSigner.value.name}${literatureSigner.value.title}`;
  return (
    /医学|学术/.test(literatureSigner.value.title) &&
    !/代签|代为|代替|代理|委托|on\s*behalf/i.test(signer)
  );
});
const literatureRedlines = ref<PharmaLiteratureRedline[]>([]);
const literatureRedlineDialog = ref(false);
const literatureRedlineLoading = ref(false);
const selectedKbIds = ref<string[]>([]);
const kbOptions = ref<Array<{ title: string; value: string }>>([]);
const kbLoading = ref(false);
const kbOptionsLoaded = ref(false);
const competitorCaps = ref<CompetitorCapabilities | null>(null);
const competitorCapsRefreshing = ref(false);
const competitorMode = ref<CompetitorMode>("light");
const competitorPlatforms = ref<CompetitorPlatform[]>([
  "douyin",
  "xiaohongshu",
  "taobao",
  "jd",
]);
const competitorKeywords = ref("");
const competitorBrands = ref("");
const competitorUrls = ref("");
const competitorPerKeyword = ref(20);
const competitorSocialCount = ref(100);
const competitorEcommerceCount = ref(10);
const competitorAutoRun = ref(true);
const competitorAutoRunning = ref(false);
const competitorSupplementPrepared = ref(false);
const competitorPlatformsEdited = ref(false);
const competitorAutoAttempts = new Set<string>();
const competitorScanning = ref(false);
const competitorAnalyzing = ref(false);
const competitorVoiceImports = ref<string[]>([]);
const competitorOurPrice = ref("");
const competitorRadarBrands = ref<string[]>([]);
const competitorSignalResponses = ref<Record<string, string>>({});
const complianceKb = ref<ComplianceKnowledgeBase | null>(null);
const ticketSubmitting = ref(false);
const previewImage = ref({ show: false, contentId: "", index: 0 });
// 预览跟随内容对象：生成完成后项目刷新，预览仍指向同一条内容的最新图片
const previewImageRows = computed(() => {
  const content = contents.value.find(
    (item) => item.content_id === previewImage.value.contentId,
  );
  return [...(content?.images || [])].sort((a, b) => a.index - b.index);
});
const previewImageCurrent = computed(
  () =>
    previewImageRows.value.find(
      (image) => image.index === previewImage.value.index,
    ) || previewImageRows.value[0] || null,
);
const previewImagePosition = computed(() => {
  const pos = previewImageRows.value.findIndex(
    (image) => image.index === previewImageCurrent.value?.index,
  );
  return { current: pos + 1, total: previewImageRows.value.length };
});
const reportPreview = ref({
  show: false,
  loading: false,
  markdown: "",
  html: "",
});
const reportMarkdown = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
});
type PharmaContentImageRow = NonNullable<PharmaContent["images"]>[number];
function openImagePreview(content: PharmaContent, image: PharmaContentImageRow) {
  previewImage.value = {
    show: true,
    contentId: content.content_id,
    index: image.index,
  };
}
function switchPreviewImage(direction: -1 | 1) {
  const rows = previewImageRows.value;
  if (rows.length < 2) return;
  const current = rows.findIndex(
    (image) => image.index === previewImageCurrent.value?.index,
  );
  const next = (current + direction + rows.length) % rows.length;
  previewImage.value = { ...previewImage.value, index: rows[next].index };
}
const complianceDuration = ref<number | null>(null);
const citationCovered = ref(false);
type ReviewDraft = {
  decision: ComplianceReviewDecision["decision"] | null;
  note: string;
};
const reviewDrafts = ref<Record<string, ReviewDraft>>({});
const ticketAnswerDrafts = ref<
  Record<string, { answer: string; expertName: string }>
>({});

type FilterInventoryDraft = FilterInventoryItem & { draft_key: string };
type FilterDisposalDraft = {
  status: "done" | "scheduled" | null;
  scheduled_date: string;
  note: string;
};
const filterInventoryDrafts = ref<FilterInventoryDraft[]>([]);
const filterReviewDrafts = ref<Record<string, ReviewDraft>>({});
const filterDisposalDrafts = ref<Record<string, FilterDisposalDraft>>({});
const filterKbIds = ref<string[]>([]);
const filterAiSearch = ref(true);
const filterRunning = ref(false);
const filterDetailsOpen = ref(false);
watch([activeStep, filterRunning, () => project.value?.project_id, () => project.value?.compliance_filter?.scanned_at], () => {
  filterDetailsOpen.value = false;
});
const filterAutoAttempts = new Set<string>();
const filterSignerName = ref("");
const filterSignerTitle = ref("合规部");
const filterApplyDate = ref(todayStr);
const filterAuthority = ref("省级药品监督管理部门");
const filterAdNote = ref("");
const filterComment = ref("");
const filterConfirmChecks = ref<string[]>([]);
const filterConfirmChecksComplete = computed(() =>
  ZR_CONFIRM_CHECKS.every((item) =>
    filterConfirmChecks.value.includes(item.value),
  ),
);
const ZR_CONFIRM_CHECKS = [
  { value: "label_review", label: "三色标签复核" },
  { value: "caution_notes", label: "谨慎项逐条批注" },
  { value: "violation_adoption", label: "违规修改建议采纳情况" },
  {
    value: "evidence_coverage",
    label: "文献引证是否完整覆盖所有合规风险点",
  },
];
function selectComplianceFilterChecks() {
  filterConfirmChecks.value = ZR_CONFIRM_CHECKS.map((item) => item.value);
  adoptAllFilterReviews();
}
let forceFilterInventorySync = false;
let filterDraftCounter = 0;
function nextFilterDraftKey() {
  filterDraftCounter += 1;
  return `inv-draft-${Date.now().toString(36)}-${filterDraftCounter}`;
}
function emptyFilterInventory(): FilterInventoryItem {
  return {
    platform: "",
    channel: "",
    date: "",
    url: "",
    account: "",
    title: "",
    body: "",
    is_brand_matrix: false,
    is_koc: false,
    koc_verified: false,
  };
}
function filterInventoryPayload(): FilterInventoryItem[] {
  return filterInventoryDrafts.value.map((item) => ({
    ...(item.inventory_id ? { inventory_id: item.inventory_id } : {}),
    platform: (item.platform || "").trim(),
    channel: (item.channel || "").trim(),
    date: (item.date || "").trim(),
    url: (item.url || "").trim(),
    account: (item.account || "").trim(),
    title: (item.title || "").trim(),
    body: (item.body || "").trim(),
    is_brand_matrix: Boolean(item.is_brand_matrix),
    is_koc: Boolean(item.is_koc),
    koc_verified: Boolean(item.is_koc && item.koc_verified),
  }));
}
function filterInventoryFingerprint(items: FilterInventoryItem[]) {
  return JSON.stringify(
    items
      .filter((item) => (item.title || "").trim() || (item.body || "").trim())
      .map((item) => [
        (item.platform || "").trim(),
        (item.channel || "").trim(),
        (item.date || "").trim(),
        (item.url || "").trim(),
        (item.account || "").trim(),
        (item.title || "").trim(),
        (item.body || "").trim(),
        Boolean(item.is_brand_matrix),
        Boolean(item.is_koc),
        Boolean(item.is_koc && item.koc_verified),
      ]),
  );
}

interface UserNoteDraft {
  note_id: string;
  title: string;
  text: string;
}
const userNotes = ref<UserNoteDraft[]>([]);
let noteCounter = 0;
function nextNoteId() {
  noteCounter += 1;
  return `note-draft-${Date.now().toString(36)}-${noteCounter}`;
}
function addUserNote() {
  userNotes.value.push({ note_id: nextNoteId(), title: "", text: "" });
}
function removeUserNote(index: number) {
  userNotes.value.splice(index, 1);
}

const isPdf = computed(
  () =>
    selectedFile.value?.type === "application/pdf" ||
    selectedFile.value?.name.toLowerCase().endsWith(".pdf"),
);
const canAnalyze = computed(
  () =>
    Boolean(selectedFile.value) &&
    !analyzing.value &&
    !openingProjectId.value &&
    !actionLoading.value,
);
const currentStep = computed(() =>
  visibleStepAtOrAfter(Math.min(9, Math.max(1, Number(project.value?.workflow?.current_step || 1)))),
);
const workflowStatus = computed(() =>
  String(
    project.value?.workflow?.status || project.value?.status || "draft",
  ).toLowerCase(),
);
const isTerminated = computed(() => workflowStatus.value.includes("terminat"));
const isApproved = computed(
  () => workflowStatus.value.includes("approved") || approvalDone("final"),
);
const readOnly = computed(() => isTerminated.value || isApproved.value);
const canRegenerateContentImages = computed(
  () => Boolean(project.value) && !isTerminated.value && currentStep.value === 9,
);
const currentStepMeta = computed(() => workflowSteps.find((step) => step.step === currentStep.value)!);
const activeStepMeta = computed(() => workflowSteps.find((step) => step.step === activeStep.value)!);
const workflowStateLabel = computed(() => {
  if (!project.value) return "上传 → 证据 → 审批";
  if (isTerminated.value) return "项目已终止";
  if (isApproved.value) return "终审通过，可交付";
  return (
    project.value.workflow?.state || project.value.workflow?.status || "处理中"
  );
});
const dimensions = computed(() => project.value?.dimensions || []);
const channelCategories = ["医院", "药店", "诊所", "药品零售商", "药品批发商"];
// 说明书识别和补充上传均由后端合并到现有渠道维度。
const channelFile = ref<File | null>(null);
const channelsAnalyzing = ref(false);
const channelsDimension = computed(() =>
  dimensions.value.find((item) => dimensionKey(item) === "channels"),
);
const channelEvidenceItems = computed(() =>
  (channelsDimension.value?.items || []).filter(
    (item) =>
      item.status !== "rejected" && (item.text || item.value || "").trim(),
  ),
);
const identifiedChannels = computed(() =>
  new Set(channelEvidenceItems.value.map((item) => (item.text || item.value || "").trim())),
);
async function analyzeChannels() {
  if (
    !project.value ||
    !channelFile.value ||
    channelsAnalyzing.value ||
    actionLoading.value ||
    openingProjectId.value ||
    analyzing.value
  )
    return;
  const projectId = project.value.project_id;
  const context = projectContext;
  const file = channelFile.value;
  const extension = file.name.split(".").pop()?.toLowerCase() || "";
  if (!["jpg", "jpeg", "png", "pdf"].includes(extension)) {
    notify("渠道资料仅支持 JPG、PNG 和 PDF", "warning");
    channelFile.value = null;
    return;
  }
  const maxBytes = extension === "pdf" ? 200 * 1024 * 1024 : 20 * 1024 * 1024;
  if (!file.size || file.size > maxBytes) {
    notify(
      !file.size
        ? "上传文件为空"
        : extension === "pdf"
          ? "PDF 不得超过 200 MB"
          : "图片不得超过 20 MB",
      "warning",
    );
    channelFile.value = null;
    return;
  }
  channelsAnalyzing.value = true;
  try {
    const response = await pharmaTranslatorApi.analyzeChannels(
      projectId,
      file,
    );
    if (!isCurrentProject(projectId, context)) return;
    // 补充资料与档案草稿独立，保留上传期间修改的字段、勾选和备注。
    const fields = project.value.fields;
    const notes = userNotes.value;
    project.value = normalizeProject(response.data.data);
    project.value.fields = fields;
    userNotes.value = notes;
    channelFile.value = null;
    const hits = response.data.data.channel_analysis?.channels?.length || 0;
    notify(
      hits
        ? `补充资料中识别到 ${hits} 类渠道`
        : "本次补充资料中未识别到明确的销售渠道",
      hits ? "success" : "info",
    );
  } catch (error) {
    if (isCurrentProject(projectId, context)) notify(extractError(error), "error");
  } finally {
    if (context === projectContext) channelsAnalyzing.value = false;
  }
}
const competitor = computed(() => project.value?.competitor || null);
const sceneCandidates = computed<PharmaSceneCandidate[]>(
  () => project.value?.scenes || [],
);
const sceneGenerating = ref(false);
const sceneImport = ref(emptySceneImport());
const scenePrerequisites = computed(() => project.value?.scene_prerequisites || {
  profile_ready: false,
  competitor_ready: false,
  ready: false,
  reason: "请先执行品名与说明书分析，再完成竞品扫描和分析",
});
const sceneAutoAttempts = new Set<string>();
const MIN_SELECTED_SCENES = 3;
const MAX_SELECTED_SCENES = 5;
const dimensionItems = (code: string) => {
  const dimension = dimensions.value.find((item) => dimensionKey(item) === code);
  return (dimension?.items || [])
    .filter((item) => item.status !== "rejected" && (code !== "channels" || item.confirmed === true))
    .map((item) => String(item.text || item.value || "").trim())
    .filter(Boolean);
};
const dimensionSourceText = computed(() => {
  const indications = project.value?.fields?.find((field) => field.field_code === "indications");
  const text = String(indications?.value || "").split(/[|｜]|【(?:方法|结果|结论|参考文献)】|\bNaN\b/i)[0].trim();
  return /^(?:null|undefined|nan)$/i.test(text) ? "" : text;
});
const sceneFeedbackSampleCount = computed(() => {
  const samples = [
    ...(project.value?.competitor?.items || [])
      .filter((item) => ["comment", "review"].includes(item.kind) && !project.value?.competitor?.excluded_ids?.includes(item.item_id))
      .map((item) => item.text),
    ...(project.value?.user_voices_pool || []).filter((voice) => !voice.source?.startsWith("竞品扫描·")).map((voice) => voice.text),
  ];
  return new Set(samples.map((text) => String(text || "").normalize("NFKC").toLocaleLowerCase().replace(/[\s\p{P}\p{S}]+/gu, "")).filter(Boolean)).size;
});
const dimensionFlowRows = computed(() => [
  { code: "efficacy", label: "主治功能", text: [...new Set((project.value?.scenes || [])
      .flatMap((scene) => scene.linked_claims || [])
      .map((claim) => claim.text)
      .filter((text) => text && dimensionSourceText.value.includes(text)))].join("、") || dimensionSourceText.value || "请补充说明书功能主治" },
  { code: "channels", label: "现有渠道", text: dimensionItems("channels").join("、") || "说明书未注明" },
  { code: "brand_product", label: "品牌和产品", text: dimensionItems("brand_product").join("、") || project.value?.product_name },
]);
const sceneTranslationCards = computed(() => {
  const orderedScenes = [
    ...sceneCandidates.value.filter((scene) => scene.selected),
    ...sceneCandidates.value.filter((scene) => !scene.selected),
  ];
  const sceneIds = new Set<string>();
  const sceneTitles = new Set<string>();
  const quoteTexts = new Set<string>();
  const quoteIds = new Set<string>();
  const normalize = (value: string) => value.normalize("NFKC").toLocaleLowerCase().replace(/[\s\p{P}\p{S}]+/gu, "");
  const cards = [];
  for (const scene of orderedScenes) {
    const title = String(scene.title || scene.name || "待完善的场景").trim();
    const titleKey = normalize(title);
    if (!scene.scene_id || sceneIds.has(scene.scene_id) || sceneTitles.has(titleKey)) continue;
    sceneIds.add(scene.scene_id);
    sceneTitles.add(titleKey);
    const voice = (scene.user_voices || []).find((item) => {
      const text = normalize(String(item.quote || item.text || ""));
      return item.relation === "direct" && item.item_id && text && !quoteIds.has(item.item_id) && !quoteTexts.has(text);
    });
    if (voice) {
      quoteIds.add(voice.item_id!);
      quoteTexts.add(normalize(String(voice.quote || voice.text || "")));
    }
    cards.push({
      sceneId: scene.scene_id,
      sceneNo: scene.scene_no || `S${String(sceneCandidates.value.indexOf(scene) + 1).padStart(2, "0")}`,
      code: scene.scene_no || `S${String(sceneCandidates.value.indexOf(scene) + 1).padStart(2, "0")}`,
      title,
      pain: scene.emotional_pain || scene.core_pain || "",
      voice,
      basis: scene.generation_mode === "competitor_analysis" ? scene.analysis_basis : "",
      search: [...new Set((scene.search_keywords || []).map((word) => word.trim()).filter(Boolean))].join(" / "),
      hook: String(scene.content_hook || "").trim(),
    });
    if (cards.length === 3) break;
  }
  return cards;
});
function priorityTierText(priority: string) {
  return ({ P0: "首打", P1: "重点", P2: "差异化" } as Record<string, string>)[priority] || "";
}
function sceneLifeContext(scene: PharmaSceneCandidate) {
  const elements = scene.scene_elements || {};
  return [elements.time || scene.time_of_day, elements.location || scene.location, elements.trigger || scene.trigger]
    .filter(Boolean)
    .join(" · ") || "具体生活情境待补充";
}
function sceneGapText(scene: PharmaSceneCandidate) {
  if (typeof scene.competitor_gap === "string") return scene.competitor_gap;
  const gap = scene.competitor_gap || {};
  return [gap.summary, gap.competitor_reality, gap.entry_angle].filter(Boolean).join("。") || "暂无可核实的竞品缺口。";
}
function sceneVoiceCount(scene: PharmaSceneCandidate) {
  const ids = new Set<string>();
  const texts = new Set<string>();
  for (const voice of scene.user_voices || []) {
    const text = String(voice.quote || voice.text || "").normalize("NFKC").toLocaleLowerCase().replace(/[\s\p{P}\p{S}]+/gu, "");
    if (voice.item_id && text && !ids.has(voice.item_id) && !texts.has(text)) {
      ids.add(voice.item_id);
      texts.add(text);
    }
  }
  return Math.min(ids.size, texts.size);
}
function sceneHeatText(scene: PharmaSceneCandidate) {
  const count = scene.priority_metrics?.sample_count ?? scene.direct_voice_count ?? 0;
  return count >= 5 ? "★★★ 高" : count >= 2 ? "★★☆ 中" : count === 1 ? "★☆☆ 低" : "—";
}
function sceneReadinessText(scene: PharmaSceneCandidate) {
  return ({ high: "★★★ 高", medium: "★★☆ 中", low: "★☆☆ 低" } as Record<string, string>)[scene.priority_metrics?.content_readiness || ""] || "待复核";
}
function safeCompetitorUrl(value?: string) {
  if (!value) return undefined;
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) ? url.href : undefined;
  } catch { return undefined; }
}
function verifiedSceneClaims(scene: PharmaSceneCandidate) {
  return (scene.linked_claims || []).filter((claim) =>
    claim.evidence_level === "strong" || claim.evidence_level === "weak",
  );
}
function sceneSelectable(scene: PharmaSceneCandidate) {
  if (scene.evidence_gate === "blocked" || !verifiedSceneClaims(scene).length) return false;
  if (scene.generation_mode === "competitor_analysis") {
    return !!scene.analysis_sources?.length && scene.analysis_sources.every(
      (source) => source.item_id && scene.source_item_ids?.includes(source.item_id),
    );
  }
  const required = (scene.generation_version || 0) >= 6 ? Math.max(1, scene.voice_anchor_required_count || 1) : 6;
  return sceneVoiceCount(scene) >= required;
}
const claims = computed(() => project.value?.claims || []);
const contents = computed(() => project.value?.contents || []);
const auditChain = computed<AuditChainRow[]>(
  () => (project.value?.audit_chain || []).filter((row) => row.step !== 7),
);
const activeAuditChain = computed(() =>
  auditChain.value.filter((row) => !row.removed),
);
function auditChainStepDuration(row: AuditChainRow) {
  if (row.removed || !row.confirmed_at) return "—";
  const confirmedRows = activeAuditChain.value
    .filter((candidate) => candidate.confirmed_at)
    .sort((a, b) => a.step - b.step);
  const rowIndex = confirmedRows.findIndex((candidate) => candidate.step === row.step);
  if (rowIndex <= 0) return rowIndex === 0 ? "首个确认节点" : "—";
  const currentTime = Date.parse(row.confirmed_at);
  const previousTime = Date.parse(confirmedRows[rowIndex - 1].confirmed_at || "");
  const duration = currentTime - previousTime;
  return Number.isFinite(duration) && duration >= 0 ? formatDuration(duration) : "—";
}
const auditChainDuration = computed(() => {
  const times = activeAuditChain.value
    .map((row) => (row.confirmed_at ? new Date(row.confirmed_at).getTime() : NaN))
    .filter((t) => !Number.isNaN(t));
  if (times.length < 2) return null;
  const minutes = Math.max(
    1,
    Math.round((Math.max(...times) - Math.min(...times)) / 60000),
  );
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return {
    minutes,
    text: hours ? `${hours} 小时${rest ? ` ${rest} 分钟` : ""}` : `${minutes} 分钟`,
    steps: times.length,
  };
});
const auditChainGaps = computed(() =>
  activeAuditChain.value
    .filter((row) => row.step < 7 && row.status !== "confirmed")
    .map((row) => row.step_label),
);
const contentChannels = computed(
  () =>
    [
      ...new Set(contents.value.map((item) => item.channel).filter(Boolean)),
    ] as string[],
);
const finalRecord = computed(
  () =>
    (
      project.value?.approvals?.final as
        | { record?: Record<string, any> }
        | undefined
    )?.record || null,
);
const exportChecklist = computed(() => {
  const chain = activeAuditChain.value;
  const done = (step: number) =>
    chain.find((row) => row.step === step)?.status === "confirmed";
  return [
    { text: "本报告（飞书文档，全文）", done: true },
    {
      text: "卖点-文献三联表（飞书多维表格，可挂确认状态字段）",
      done: done(2),
    },
    { text: "选题矩阵（飞书多维表格，含发布排期字段）", done: done(6) },
    { text: "存量违规内容处置清单（执行跟踪表）", done: done(5) },
  ];
});
watch(
  () => project.value?.project_id,
  (projectId) => {
    void loadSkuReuse(projectId);
  },
);
const filledFieldCount = computed(
  () => project.value?.fields.filter((field) => field.value.trim()).length || 0,
);
const selectedKeywordCount = computed(
  () =>
    project.value?.keywords.filter((keyword) => keyword.selected).length || 0,
);
const selectedSceneCount = computed(
  () => sceneCandidates.value.filter((scene) => scene.selected).length,
);
const sceneSelectionMin = computed(() => Math.max(1, Math.min(MIN_SELECTED_SCENES, sceneCandidates.value.length)));
const sceneSelectionMax = computed(() => Math.min(MAX_SELECTED_SCENES, sceneCandidates.value.length));
const sceneSelectionHint = computed(() => sceneSelectionMin.value === sceneSelectionMax.value
  ? `请选择 ${sceneSelectionMin.value} 个场景`
  : `请选择 ${sceneSelectionMin.value}—${sceneSelectionMax.value} 个重点场景`);
const sceneSelectionReady = computed(() =>
  selectedSceneCount.value >= sceneSelectionMin.value && selectedSceneCount.value <= sceneSelectionMax.value &&
  sceneCandidates.value.every((scene) => !scene.selected || sceneSelectable(scene)),
);
const confirmedClaimCount = computed(
  () =>
    claims.value.filter(
      (claim) => claim.medical_confirmed && claim.evidence_level !== "none",
    ).length,
);
const criticalWithValueCount = computed(
  () =>
    project.value?.fields.filter(
      (field) => field.critical && field.value.trim(),
    ).length || 0,
);
const criticalConfirmedCount = computed(
  () =>
    project.value?.fields.filter(
      (field) => field.critical && field.value.trim() && field.confirmed,
    ).length || 0,
);
const confirmableFields = computed(
  () => project.value?.fields.filter((field) => field.value) || [],
);
const allFieldsConfirmed = computed({
  get: () =>
    confirmableFields.value.length > 0 &&
    confirmableFields.value.every((field) => field.confirmed),
  set: (value: boolean) => {
    confirmableFields.value.forEach((field) => {
      field.confirmed = value;
    });
  },
});
const someFieldsConfirmed = computed(() =>
  confirmableFields.value.some((field) => field.confirmed),
);
function onToggleAllFieldsConfirmed(value: boolean | null) {
  if (!value) return;
  nextTick(() => {
    document
      .getElementById("profile-step-actions")
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  });
}
const canConfirmEvidence = computed(() =>
  claims.value.some(
    (claim) => claim.evidence_level !== "none" && claim.medical_confirmed,
  ),
);
const literature = computed(
  () =>
    project.value?.literature || {
      documents: [],
      kb_ids: [],
      kb_names: [],
      matched_at: null,
    },
);
const literatureDocuments = computed(() => literature.value.documents || []);
const literatureSourcesLocked = computed(
  () =>
    literatureBusy.value || actionLoading.value || Boolean(openingProjectId.value) ||
    readOnly.value || currentStep.value !== 3 || Boolean(project.value?.literature_signoff),
);
const literatureKbChanged = computed(() => {
  if (!literature.value.matched_at || currentStep.value !== 3 || readOnly.value) return false;
  const saved = new Set(literature.value.kb_ids || []);
  return (literature.value.tier || "light") !== literatureTier.value ||
    saved.size !== selectedKbIds.value.length ||
    selectedKbIds.value.some((id) => !saved.has(id));
});
const evidenceSortRank: Record<string, number> = {
  strong: 0,
  weak: 1,
  none: 2,
};
const literatureClaims = computed(() =>
  [...(project.value?.literature_claims || [])].sort(
    (a, b) =>
      (evidenceSortRank[a.evidence_level] ?? 2) -
        (evidenceSortRank[b.evidence_level] ?? 2) ||
      a.claim_no.localeCompare(b.claim_no, undefined, { numeric: true }),
  ),
);
// 无证据和已签字排除的卖点不展示，也不能复制。
const visibleLiteratureClaims = computed(() =>
  literatureClaims.value.filter((claim) =>
    claim.evidence_level !== "none" && (!project.value?.literature_signoff || claim.accepted),
  ),
);
// 卖点抽取自说明书原文（无外部文献时按 🟡 弱证据处理，可用但需弱化表述）
function claimFromLeaflet(claim: PharmaLiteratureClaim) {
  if (claim.source_channel && claim.source_channel !== "leaflet") return false;
  if (
    /特效|根治|治愈|神药|无副作用|零副作用|百分之百|100%|最[好佳强快]|第一|保证/.test(
      claim.text || "",
    )
  )
    return false;
  return Boolean(String(claim.source_text || "").trim());
}
function claimHasEvidence(claim: PharmaLiteratureClaim) {
  return Boolean(claim.citations?.some((cite) => !cite.context_only && cite.excerpt?.trim())) || claimFromLeaflet(claim);
}
function safeCitationUrl(url?: string) {
  return Boolean(url && /^https?:\/\/[^\s/]+\//i.test(url));
}
const legacyLeafletNotes = computed(() => project.value ? leafletFootnotes(project.value) : null);
function literatureCitations(claim: PharmaLiteratureClaim) {
  return claim.citations?.length ? claim.citations : legacyLeafletNotes.value?.get(claim.claim_id) || [];
}
const citationChannelGroups = [
  { key: "uploaded", title: "企业文献", required: false },
  { key: "knowledge_base", title: "本地知识库", required: false },
  { key: "leaflet", title: "说明书", required: false },
  { key: "pubmed", title: "PubMed", required: false },
] as const;
function citationLabel(citation: PharmaLiteratureClaim["citations"][number]) {
  const pages = citation.pages?.length ? citation.pages : [citation.page_no].filter(Boolean);
  return pages.length
    ? citation.source_label + " P" + [...pages].sort((a, b) => Number(a) - Number(b)).join("/P")
    : citation.source_label;
}
function claimSourceSummary(claim: PharmaLiteratureClaim) {
  return citationChannelGroups
    .map((group) => {
      const coverage = claim.source_coverage?.[group.key as "uploaded" | "knowledge_base"];
      const labels = mergePageLabels([
        ...(coverage?.labels || []),
        ...literatureCitations(claim)
          .filter((item) => !item.context_only && item.source_channel === group.key)
          .map(citationLabel),
      ]);
      if (!labels.length && group.key === "leaflet" && claimFromLeaflet(claim))
        labels.push(claim.source_label || "产品说明书");
      return {
        ...group,
        labels,
        count: claim.evidence_summary ? coverage?.hit_count ?? labels.length : labels.length,
        related: mergePageLabels(coverage?.related_labels || []),
      };
    })
    .filter((group) => group.labels.length);
}
const literatureMatched = computed(() => Boolean(literature.value.matched_at));
const literatureClaimGroups = computed(() =>
  groupLiteratureClaims(literatureMatched.value ? visibleLiteratureClaims.value : literatureClaims.value),
);
type LiteratureGroupType = PharmaLiteratureClaim["claim_type"];
const collapsedLiteratureGroups = ref(new Set<LiteratureGroupType>());
const allLiteratureGroupsCollapsed = computed(() =>
  literatureClaimGroups.value.length > 0 &&
  literatureClaimGroups.value.every(({ type }) => collapsedLiteratureGroups.value.has(type)),
);
watch(
  [() => project.value?.project_id, () => literature.value.matched_at],
  () => collapsedLiteratureGroups.value.clear(),
);

function toggleLiteratureGroup(type: LiteratureGroupType) {
  const collapsed = collapsedLiteratureGroups.value;
  if (collapsed.has(type)) collapsed.delete(type);
  else collapsed.add(type);
}

function toggleAllLiteratureGroups() {
  collapsedLiteratureGroups.value = allLiteratureGroupsCollapsed.value
    ? new Set<LiteratureGroupType>()
    : new Set(literatureClaimGroups.value.map(({ type }) => type));
}

async function openLiteratureGroup(type: LiteratureGroupType) {
  collapsedLiteratureGroups.value.delete(type);
  await nextTick();
  focusLiteratureSection("literature-group-" + type);
}

function focusLiteratureSection(id: string) {
  const target = document.getElementById(id);
  target?.focus({ preventScroll: true });
  target?.scrollIntoView({ block: "start" });
}
function literatureClaimDisplayText(claim: PharmaLiteratureClaim) {
  return claim.claim_type === "ingredients" && claim.product_name && !claim.text.includes(claim.product_name)
    ? `${claim.product_name} · ${claim.text}`
    : claim.text;
}
function canAcceptLiteratureClaim(claim: PharmaLiteratureClaim) {
  return !claim.restrictive_audience && effectiveLevel(claim) !== "none" && claimHasEvidence(claim);
}
function canCopyLiteratureClaim(claim: PharmaLiteratureClaim) {
  return claim.accepted && canAcceptLiteratureClaim(claim) && literatureCitations(claim).length > 0;
}
// 自动勾选与全选都要清除旧匹配结果中不可勾选的记录。
function setLiteratureClaimsAccepted(accepted: boolean) {
  if (readOnly.value || currentStep.value !== 3) return 0;
  for (const claim of literatureClaims.value) {
    claim.accepted = accepted && canAcceptLiteratureClaim(claim);
  }
  return acceptedLiteratureCount.value;
}
function autoAcceptLiteratureClaims() {
  return setLiteratureClaimsAccepted(true);
}
const literatureSignoff = computed(
  () => project.value?.literature_signoff || null,
);
function effectiveLevel(claim: PharmaLiteratureClaim) {
  return (
    literatureLevelDrafts.value[claim.claim_id]?.level || claim.evidence_level
  );
}
function setClaimLevel(claim: PharmaLiteratureClaim, event: Event) {
  const level = (event.target as HTMLSelectElement).value;
  if (level === claim.evidence_level) {
    delete literatureLevelDrafts.value[claim.claim_id];
    return;
  }
  if (level !== "weak" && level !== "none") return;
  literatureLevelDrafts.value[claim.claim_id] = {
    level, reason: literatureLevelDrafts.value[claim.claim_id]?.reason || "",
  };
  if (level === "none") claim.accepted = false;
}
const acceptableClaims = computed(() =>
  literatureClaims.value.filter(canAcceptLiteratureClaim),
);
const allClaimsAccepted = computed(
  () =>
    acceptableClaims.value.length > 0 &&
    acceptableClaims.value.every((claim) => claim.accepted),
);
function toggleAllClaimsAccepted() {
  setLiteratureClaimsAccepted(!allClaimsAccepted.value);
}
const levelAdjustMissingReason = computed(() =>
  literatureClaims.value.some((claim) => {
    const draft = literatureLevelDrafts.value[claim.claim_id];
    return (
      draft && draft.level !== claim.evidence_level && !draft.reason.trim()
    );
  }),
);
const acceptedLiteratureCount = computed(
  () => acceptableClaims.value.filter((claim) => claim.accepted).length,
);
const canConfirmLiterature = computed(
  () =>
    literatureMatched.value &&
    !literatureSourcesLocked.value &&
    !literatureKbChanged.value &&
    acceptedLiteratureCount.value >= 1 &&
    !levelAdjustMissingReason.value &&
    Boolean(literatureSigner.value.name.trim()) &&
    literatureSignerQualified.value &&
    literatureChecklistDone.value,
);
const batchChannelOptions = [
  "小红书图文",
  "小红书视频",
  "抖音短视频",
  "视频号",
  "公众号",
  "朋友圈",
  "电商详情页",
  "评论区预埋",
  "私信承接",
  "问答平台",
];
const batchChannels = ref<string[]>([...batchChannelOptions]);
const batchTotal = ref<number | string>(30);
const repliesOnly = computed(() => batchChannels.value.length === 1 && batchChannels.value[0] === "评论区预埋");
const batchValidation = computed(() => {
  const count = Number(batchTotal.value);
  const channels = batchChannels.value.length;
  if (!channels) return "请至少选择一个平台。";
  if (repliesOnly.value && count !== 1) return "单独生成评论区预埋时，请输入 1，代表一组标准回复。";
  if (!Number.isInteger(count) || count < channels || count > 50)
    return `请输入 ${channels} 至 50 的整数，每个平台至少分配 1 条。`;
  return "";
});
const batchGenerating = ref(false);
const contentBatch = computed(() => project.value?.content_batch || null);
function copyBlocked(item: PharmaContent) {
  return item.status === "blocked" || item.compliance_label === "blocked" ||
    contentRisks(item.content_id).some((risk) => ["block", "违规/阻断"].includes(risk.level));
}
function copyRestriction(item: PharmaContent) {
  if (copyBlocked(item)) {
    return "已拦截，请返工";
  }
  if (!approvalDone("compliance") &&
      (item.compliance_label !== "pass" || contentRisks(item.content_id).some(isReviewableRisk))) {
    return "待合规复核";
  }
  return "";
}
const selectedChannel = ref("");
const collapsedChannels = ref(new Set<string>());
function toggleChannel(channel: string) {
  const collapsed = collapsedChannels.value;
  if (collapsed.has(channel)) collapsed.delete(channel);
  else collapsed.add(channel);
}
const batchProgress = computed(() => {
  const batch = contentBatch.value;
  // 旧版可能额外生成未勾选的评论组。保留审阅入口，单独统计，不冲抵平台配额。
  const extraReplies = batch?.channels?.length && !batch.channels.includes("评论区预埋")
    ? contents.value.filter(item => item.batch_role === "comment_replies").length : 0;
  const count = contents.value.length - extraReplies;
  return { count, extraReplies, missing: Math.max(0, (batch?.total || 0) - count) };
});
const channelChoices = computed(() => {
  const batch = contentBatch.value;
  const counts = new Map<string, number>();
  for (const channel of batch?.channels || []) counts.set(channel, 0);
  for (const item of contents.value) {
    const channel = batchContentChannel(item);
    counts.set(channel, (counts.get(channel) || 0) + 1);
  }
  return [
    { channel: "", count: contents.value.length, quota: 0 },
    ...Array.from(counts, ([channel, count]) => ({
      channel, count, quota: batch?.channel_stats?.find(row => row.channel === channel)?.quota || 0,
    })),
  ];
});
const visibleContents = computed(() => selectedChannel.value
  ? contents.value.filter(item => batchContentChannel(item) === selectedChannel.value)
  : contents.value);
const availableFootnoteUrls = ref(new Set<string>());
const footnotesByContent = computed(() => new Map(
  visibleContents.value.map(item => [item.content_id, displayFootnotes(item, availableFootnoteUrls.value)]),
));
const referenceRequest = computed(() => {
  if (activeStep.value !== 9 || !project.value) return "";
  const urls = new Set(contents.value.flatMap(item =>
    (item.footnotes || []).map(note => note.url?.trim()).filter(url => url?.startsWith("https://")),
  ));
  return urls.size ? JSON.stringify([project.value.project_id, ...urls]) : "";
});
watch(referenceRequest, async (request, _, onCleanup) => {
  availableFootnoteUrls.value.clear();
  if (!request || !project.value) return;
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  try {
    const result = await pharmaTranslatorApi.contentFootnoteLinks(project.value.project_id, controller.signal);
    if (!controller.signal.aborted && request === referenceRequest.value) {
      availableFootnoteUrls.value = new Set(result.data.data || []);
    }
  } catch {
    // 无法确认可访问时保留文献出处，稿件审阅、复制与导出继续可用。
  }
}, { immediate: true });
const channelRows = computed(() => visibleContents.value.map(item => {
  const hidden = Boolean(copyRestriction(item));
  const state: "blocked" | "pending" | "ready" = !hidden ? "ready" : copyBlocked(item) ? "blocked" : "pending";
  const label = state === "blocked" ? "已拦截" : state === "pending" ? "待复核" :
    approvalDone("compliance") ? "已确认" : "初筛通过";
  return { item, channel: batchContentChannel(item), state, label, hidden };
}));
const channelStats = computed(() => {
  const counts = { ready: 0, pending: 0, blocked: 0 };
  for (const row of channelRows.value) counts[row.state]++;
  return counts;
});
watch([() => project.value?.project_id, () => contentBatch.value?.generated_at], () => {
  selectedChannel.value = "";
  collapsedChannels.value.clear();
  const batch = contentBatch.value;
  batchChannels.value = batch?.channels?.length ? [...batch.channels] : [...batchChannelOptions];
  batchTotal.value = batch?.total ?? 30;
});
async function showFilteredDraft(contentId: string) {
  const content = contents.value.find(item => item.content_id === contentId);
  if (!content) return notify("未找到对应稿件", "warning");
  const channel = batchContentChannel(content);
  if (selectedChannel.value) selectedChannel.value = channel;
  collapsedChannels.value.delete(channel);
  await nextTick();
  scrollToAnchor(contentAnchor(contentId));
}
const batchFullContents = computed(() =>
  visibleContents.value.filter(
    (item) =>
      !copyRestriction(item) &&
      (item.batch_role === "full" || item.batch_role === "comment_replies" || Boolean(item.sample_no)),
  ),
);
function batchContentChannel(content: PharmaContent) {
  return content.channel?.trim() || content.platform?.trim() || "未标注平台";
}
const batchContentGroups = computed(() => {
  const batch = contentBatch.value;
  return channelChoices.value
    .filter(({ channel }) => channel && (!selectedChannel.value || channel === selectedChannel.value))
    .map(({ channel, quota }) => {
      // 规划和配图仅展示可用稿件。复核区保留该平台的所有稿件，包括历史稿和拦截稿。
      const rows = channelRows.value.filter(row => row.channel === channel);
      return {
        channel,
        quota,
        items: batch ? batchFullContents.value.filter(item => batchContentChannel(item) === channel) : [],
        details: rows.map(row => row.item),
        readyCount: rows.filter(row => row.state === "ready").length,
        blocked: rows.some(row => row.state === "blocked"),
        reworkCount: (batch?.reworks || []).filter(row => row.channel === channel).length,
      };
    });
});
const batchChecklistOptions = [
  { key: "topics", text: "① 选题勾选与排期已确认" },
  { key: "tone", text: "各平台内容调性贴合（无抖音写成小红书风等错位）" },
  { key: "labels", text: "② 已核对示范内容及全部稿件的合规标签" },
  { key: "comment_replies", text: "③ 已核对评论回复，或本批次未生成评论回复" },
  { key: "claims", text: "每条内容正确引用 Step 2 已验证卖点" },
];
const CHANNEL_ASPECTS: Record<string, string> = {
  小红书图文: "3:4",
  小红书视频: "3:4",
  抖音短视频: "3:4",
  视频号: "6:7",
  公众号: "2.35:1",
};
function channelAspect(channel?: string) {
  return CHANNEL_ASPECTS[channel || ""] || "1:1";
}
function aspectStyle(aspect?: string) {
  const [w, h] = (aspect || "3:4").split(":");
  return { aspectRatio: `${w} / ${h}` };
}
type DemoBlock = { type: "p" | "ul"; lines: string[] };
function demoBlocks(body: string): DemoBlock[] {
  const blocks: DemoBlock[] = [];
  for (const raw of body.split("\n")) {
    const line = raw.trim();
    if (!line) {
      blocks.push({ type: "p", lines: [] });
      continue;
    }
    const item = line.match(/^(?:[-*•·]|\d+[.、])\s*(.+)$/);
    const type = item ? "ul" : "p";
    const last = blocks[blocks.length - 1];
    if (last && last.type === type && (type === "ul" || last.lines.length))
      last.lines.push(item ? item[1] : line);
    else blocks.push({ type, lines: [item ? item[1] : line] });
  }
  return blocks.filter((block) => block.lines.length);
}
function boldParts(line: string) {
  return line.split(/\*\*(.+?)\*\*/).map((text, index) => ({
    text,
    bold: index % 2 === 1,
  }));
}
const batchChecklist = ref<string[]>([]);
function selectGeneratedComplianceChecklist() {
  batchChecklist.value = [
    ...new Set([...batchChecklist.value, "labels", "claims"]),
  ];
}
const reworkReasonOptions = [
  { key: "tone_mismatch", text: "平台调性错位" },
  { key: "label_missing", text: "合规标签遗漏" },
  { key: "comment_redline", text: "评论预埋触碰红线" },
  { key: "unverified_claim", text: "使用了未验证卖点" },
  { key: "other", text: "其他" },
];
const reworkDialog = ref(false);
const reworkChannel = ref("");
const reworkReason = ref("tone_mismatch");
const reworkComment = ref("");
const reworkLoading = ref("");
const reworkElapsed = ref(0);
let reworkTimer: ReturnType<typeof setInterval> | undefined;
const reworkElapsedText = computed(
  () =>
    `${Math.floor(reworkElapsed.value / 60)}:${String(
      reworkElapsed.value % 60,
    ).padStart(2, "0")}`,
);
const topicDrafts = ref<
  Record<number, { selected: boolean; publish_time: string }>
>({});
const topicsSaving = ref(false);
const topicsEditable = computed(
  () =>
    !readOnly.value &&
    currentStep.value === 9 &&
    !approvalDone("market") &&
    !batchGenerating.value,
);
const selectedTopicDraftCount = computed(
  () => Object.values(topicDrafts.value).filter((row) => row.selected).length,
);

function selectGeneratedTopics(content?: PharmaContent) {
  const matrix = contentBatch.value?.topic_matrix || [];
  const matching = content
    ? matrix
        .filter((group) =>
          content.topic_group
            ? group.group === content.topic_group
            : content.gap_id
              ? group.gap_id === content.gap_id
              : group.topics.some((topic) => topic.channel === batchContentChannel(content)),
        )
        .flatMap((group) => group.topics)
    : matrix.flatMap((group) => group.topics);
  for (const topic of matching) {
    const draft = topicDrafts.value[topic.no];
    if (draft) draft.selected = true;
  }
}

watch(
  () => contentBatch.value?.topic_matrix,
  (matrix) => {
    const drafts: Record<number, { selected: boolean; publish_time: string }> =
      {};
    for (const group of matrix || [])
      for (const topic of group.topics)
        drafts[topic.no] = {
          selected: topic.selected !== false,
          publish_time: topic.publish_time || "",
        };
    topicDrafts.value = drafts;
  },
  { immediate: true },
);
const imageLoading = ref("");
const imageUrls = ref<Record<string, string>>({});
const imageFetching = new Set<string>();

watch(
  () => [
    project.value?.project_id || "",
    ...contents.value.flatMap((item) =>
      (item.images || []).map((image) => image.filename),
    ),
  ],
  ([projectId, ...filenames]) => {
    const wanted = new Set(filenames);
    for (const [name, url] of Object.entries(imageUrls.value)) {
      if (wanted.has(name)) continue;
      URL.revokeObjectURL(url);
      delete imageUrls.value[name];
    }
    if (!projectId) return;
    for (const filename of wanted) {
      if (imageUrls.value[filename] || imageFetching.has(filename)) continue;
      imageFetching.add(filename);
      pharmaTranslatorApi
        .contentImage(projectId, filename)
        .then((response) => {
          if (project.value?.project_id !== projectId) return;
          imageUrls.value[filename] = URL.createObjectURL(
            response.data as Blob,
          );
        })
        .catch(() => undefined)
        .finally(() => imageFetching.delete(filename));
    }
  },
  { immediate: true },
);
const allRisks = computed(() => [
  ...(project.value?.compliance?.risks || []),
  ...contents.value.flatMap((item) =>
    (item.risks || []).map((risk) => ({ ...risk, content_id: risk.content_id || item.content_id })),
  ),
]);
const hasBlockingRisk = computed(() =>
  allRisks.value.some((risk) => ["block", "违规/阻断"].includes(risk.level)),
);
const complianceReport = computed(() => project.value?.compliance || null);
const complianceTickets = computed(() =>
  (project.value?.compliance_tickets || []).filter(
    (ticket) => ticket.scope !== "compliance_filter",
  ),
);
const complianceRecord = computed(
  () => project.value?.approvals?.compliance?.record || null,
);
const projectLevelRisks = computed(() =>
  allRisks.value.filter((risk) => !risk.content_id),
);
const reviewableRisks = computed(() =>
  allRisks.value.filter((risk) => risk.risk_id && isReviewableRisk(risk)),
);
const pendingReviewCount = computed(
  () =>
    reviewableRisks.value.filter((risk) => {
      const draft = reviewDrafts.value[risk.risk_id as string];
      if (!draft?.decision) return true;
      return risk.level === "caution" && !draft.note.trim();
    }).length,
);
const canReviewCompliance = computed(
  () =>
    !readOnly.value &&
    currentStep.value === 9 &&
    approvalDone("market") &&
    !approvalDone("compliance"),
);
const approvalBlockers = computed(() => {
  const items: { text: string; channels?: string[]; fixable?: boolean }[] = [];
  if (approvalDone("final")) return items;
  if (!approvalDone("market")) {
    items.push({
      text: "市场确认未签字：请先完成 6.x 确认清单并点击「市场确认」",
    });
    return items;
  }
  const blocking = allRisks.value.filter((risk) =>
    ["block", "违规/阻断"].includes(risk.level),
  );
  if (blocking.length) {
    const channels = [
      ...new Set(
        blocking
          .map(
            (risk) =>
              contents.value.find((item) => item.content_id === risk.content_id)
                ?.channel || "",
          )
          .filter(Boolean),
      ),
    ];
    items.push({
      text: `存在 ${blocking.length} 条 ❌ 违规（红线）项，签字与终审被锁定，可「一键修复所有违规内容」或单独修复对应平台`,
      channels,
      fixable: true,
    });
  }
  if (!approvalDone("compliance")) {
    if (pendingReviewCount.value)
      items.push({
        text: `合规部还有 ${pendingReviewCount.value} 条谨慎/替换项未批注，可点击「一键批注全部」`,
      });
    if (!citationCovered.value)
      items.push({ text: "未勾选“已确认文献引证完整覆盖”" });
    return items;
  }
  if (auditChainGaps.value.length)
    items.push({
      text: `审计链缺环：${auditChainGaps.value.join(
        "、",
      )}，请先在对应步骤完成确认`,
    });
  return items;
});
const finalFormLocked = computed(
  () => readOnly.value || !approvalDone("compliance"),
);
const finalLockReason = computed(() => {
  if (readOnly.value) return "";
  if (!approvalDone("market"))
    return "待「市场确认」签字后，再完成合规签字方可终审";
  if (!approvalDone("compliance")) return "待合规部签字归档后开放终审填写";
  if (hasBlockingRisk.value)
    return "存在 ❌ 违规（红线）项，终审被锁定，请先返工对应平台";
  return "";
});
function finalChecklistItemLockReason(key: string) {
  if (key === "audit_chain" && auditChainGaps.value.length)
    return `审计链缺环：${auditChainGaps.value.join("、")}`;
  return "";
}
watch(auditChainGaps, (gaps) => {
  if (gaps.length && finalChecklist.value.includes("audit_chain"))
    finalChecklist.value = finalChecklist.value.filter(
      (key) => key !== "audit_chain",
    );
});
const finalMissing = computed(() => {
  const items: string[] = [];
  if (!finalTitleValid.value) items.push("职务须为品牌总监/业务负责人");
  if (!(Number(finalDuration.value) > 0)) items.push("填写确认时长");
  const unchecked = finalChecklistOptions.filter(
    (item) => !finalChecklist.value.includes(item.key),
  ).length;
  if (unchecked) items.push(`终审清单未勾选 ${unchecked} 项`);
  if (auditChainGaps.value.length)
    items.push(`审计链缺环：${auditChainGaps.value.join("、")}`);
  if (!finalAuthorized.value) items.push("开启「授权进入发布」");
  else if (finalStartDate.value && finalStartDate.value < todayStr)
    items.push("发布开始日期不能早于今天");
  return items;
});
function submitFinalApprove() {
  finalTouched.value = true;
  if (
    finalAuthorized.value &&
    finalStartDate.value &&
    finalStartDate.value < todayStr
  )
    return notify("发布开始日期不能早于今天", "warning");
  approve("final_approve");
}
const reworkOptions = computed(() =>
  visibleWorkflowSteps
    .filter((step) => step.step <= Math.max(1, currentStep.value))
    .map((step) => ({
      title: `${displayStepNo(step.step)}. ${step.title}`,
      value: step.step,
    })),
);
const complianceFilter = computed<ComplianceFilterState | null>(
  () => project.value?.compliance_filter || null,
);
const filterSceneCount = computed(() => complianceFilter.value?.scene_count ?? sceneFilterResults.value.length);
const filterOtherSamples = computed(() =>
  (complianceFilter.value?.samples || []).filter(row => row.source !== "scene"),
);
const sceneFilterResults = computed(() => {
  const state = complianceFilter.value;
  if (!state || state.scene_scan_required) return [];
  return (state.samples || []).filter(row => row.source === "scene").map(row => ({
    ...row,
    excluded: state.excluded_scene_ids?.includes(row.scene_id || ""),
    risks: (state.risks || []).filter(risk => risk.content_id === row.content_id),
    hits: (state.kb_hits || []).filter(hit => hit.kb_ref && row.kb_refs?.includes(hit.kb_ref)),
  }));
});
const sceneFilterStats = computed(() =>
  (["pass", "caution", "blocked"] as const).map((label) => ({
    label, text: { pass: "初筛通过", caution: "待复核", blocked: "拦截" }[label],
    count: sceneFilterResults.value.filter(row => row.label === label).length,
  })),
);
const filterScanned = computed(() =>
  Boolean(
    !complianceFilter.value?.scene_scan_required &&
    complianceFilter.value?.scanned_at &&
      complianceFilter.value.status !== "not_scanned",
  ),
);
const filterHasResults = computed(() =>
  !complianceFilter.value?.scene_scan_required && Boolean(
    filterScanned.value ||
      (complianceFilter.value?.status &&
        complianceFilter.value.status !== "not_scanned") ||
      complianceFilter.value?.risks?.length ||
      complianceFilter.value?.samples?.length,
  ),
);
const canEditFilter = computed(
  () => !readOnly.value && currentStep.value === 6,
);
const filterInventoryDirty = computed(
  () =>
    filterInventoryFingerprint(filterInventoryDrafts.value) !==
    filterInventoryFingerprint(complianceFilter.value?.inventory || []),
);
const filterRiskGroups = computed(() => {
  const risks = complianceFilter.value?.risks || [];
  return [
    { level: "block", title: "🔴 一级 红线拦截" },
    { level: "caution", title: "🟡 二级 谨慎标记" },
    { level: "replace", title: "🟢 三级 建议替换" },
  ].map((group) => ({
    ...group,
    risks: risks.filter((risk) => risk.level === group.level),
  }));
});
const filterReviewableRisks = computed(() =>
  (complianceFilter.value?.risks || []).filter(
    (risk) =>
      risk.risk_id && (risk.level === "caution" || risk.level === "replace"),
  ),
);
const filterPendingReviewRisks = computed(() =>
  filterReviewableRisks.value.filter((risk) => {
    const draft = filterReviewDrafts.value[risk.risk_id as string];
    if (!draft?.decision) return true;
    return risk.level === "caution" && !draft.note.trim();
  }),
);
const filterPendingReviewCount = computed(
  () => filterPendingReviewRisks.value.length,
);
const filterDisposals = computed<FilterDisposal[]>(
  () => complianceFilter.value?.disposals || [],
);
const filterRecord = computed(() => complianceFilter.value?.record || null);

const fieldGroupMeta = [
  {
    key: "identity",
    title: "产品身份",
    subtitle: "药品名称与产品类型",
    icon: "mdi-card-account-details-outline",
    color: "primary",
    fieldCodes: ["drug_name", "product_type"],
  },
  {
    key: "ingredients_efficacy",
    title: "成分与主治功能",
    subtitle: "资料明确列示的成分与获批功能主治，不补写、不夸大",
    icon: "mdi-pill",
    color: "primary",
    fieldCodes: ["ingredients", "indications"],
  },
  {
    key: "spec_appearance",
    title: "规格与性状",
    subtitle: "包装规格与产品性状描述",
    icon: "mdi-package-variant",
    color: "primary",
    fieldCodes: ["specification", "appearance"],
  },
  {
    key: "manufacturer",
    title: "生产企业与上市许可持有人",
    subtitle: "说明书载明的生产企业与药品上市许可持有人",
    icon: "mdi-card-account-details-outline",
    color: "teal",
    fieldCodes: ["manufacturer", "mah"],
  },
  {
    key: "endorsement",
    title: "批文",
    subtitle: "批准文号与批文类型",
    icon: "mdi-certificate-outline",
    color: "indigo",
    fieldCodes: ["approval_number", "approval_type"],
  },
  {
    key: "safety",
    title: "安全与使用约束",
    subtitle: "不作为营销关键词，必须独立核对",
    icon: "mdi-shield-alert-outline",
    color: "error",
    fieldCodes: ["dosage", "adverse_reactions"],
  },
];
const fieldGroups = computed(() => {
  const fields = project.value?.fields || [];
  const groups = fieldGroupMeta
    .map((meta) => ({
      ...meta,
      fields: meta.fieldCodes
        .map((code) => fields.find((field) => field.field_code === code))
        .filter((field): field is PharmaField => Boolean(field)),
    }))
    .filter((group) => group.fields.length);
  const knownCodes = new Set(fieldGroupMeta.flatMap((meta) => meta.fieldCodes));
  const extraFields = fields.filter(
    (field) => !knownCodes.has(field.field_code),
  );
  if (extraFields.length) {
    groups.push({
      key: "others",
      title: "其他字段",
      subtitle: "历史版本遗留字段",
      icon: "mdi-dots-horizontal-circle-outline",
      color: "grey",
      fieldCodes: [] as string[],
      fields: extraFields,
    });
  }
  return groups;
});
const filteredKeywords = computed(() => {
  const query = keywordSearch.value.trim().toLowerCase();
  if (!query) return project.value?.keywords || [];
  return (
    project.value?.keywords.filter(
      (item) =>
        item.keyword.toLowerCase().includes(query) ||
        item.source_label.toLowerCase().includes(query) ||
        item.source_text.toLowerCase().includes(query),
    ) || []
  );
});

watch(
  () => project.value?.project_id,
  () => {
    literatureLevelDrafts.value = {};
    literatureFiles.value = [];
    channelFile.value = null;
    channelsAnalyzing.value = false;
    const signoff = project.value?.literature_signoff;
    literatureSigner.value = {
      name: signoff?.signer_name || "",
      title: signoff?.signer_title || "",
    };
    literatureChecklist.value = emptyLiteratureChecklist(
      Boolean(signoff?.checklist),
    );
  },
);
watch(selectedFile, (file) => {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
  previewUrl.value = file ? URL.createObjectURL(file) : "";
});
function previousReworkStep() {
  const steps = reworkOptions.value.map((option) => option.value);
  const earlier = steps.filter((step) => step < currentStep.value);
  return earlier.length ? earlier[earlier.length - 1] : steps[0] || 1;
}
watch(
  currentStep,
  (step) => {
    if (activeStep.value > step) activeStep.value = step;
    reworkTarget.value = previousReworkStep();
  },
  { immediate: true },
);
watch(workflowComment, (value, oldValue) => {
  if (value.trim() && !String(oldValue || "").trim()) {
    reworkTarget.value = previousReworkStep();
  }
});
// A project can change while the visible step stays the same. Only attempt
// generation once per completed analysis and never overwrite a saved selection.
const atSceneSelection = computed(() => activeStep.value === 5 && currentStep.value === 5);
const canConfirmScenes = computed(() => atSceneSelection.value && !readOnly.value &&
  scenePrerequisites.value.ready && sceneSelectionReady.value &&
  !sceneGenerating.value && !sceneImport.value.busy && !actionLoading.value && !openingProjectId.value);
function sceneSelectionLocked(scene: PharmaSceneCandidate) {
  return !atSceneSelection.value || readOnly.value || sceneGenerating.value || actionLoading.value ||
    (!scene.selected && (!sceneSelectable(scene) || selectedSceneCount.value >= MAX_SELECTED_SCENES));
}
const sceneAutoKey = computed(() => {
  const current = project.value;
  if (!current?.project_id || activeStep.value !== 5 || currentStep.value !== 5 || readOnly.value ||
      !scenePrerequisites.value.ready || sceneCandidates.value.length || sceneGenerating.value ||
      actionLoading.value || competitorAnalyzing.value || sceneImport.value.busy ||
      (current.scene_generation?.version || 0) >= 6) return "";
  return [current.project_id, current.competitor?.analyzed_at, current.profile_analysis?.analyzed_at].join("|");
});
watch(sceneAutoKey, (key) => {
  if (!key || sceneAutoAttempts.has(key)) return;
  sceneAutoAttempts.add(key);
  void generateSceneCandidates();
}, { immediate: true });
watch(activeStep, (step) => {
  if (step === 3 && !kbOptions.value.length) loadKbOptions();
  if (step === 4) {
    const projectId = project.value?.project_id;
    if (
      competitorAutoRun.value &&
      projectId &&
      currentStep.value === 4 &&
      !competitor.value?.items?.length &&
      !competitorAutoAttempts.has(projectId)
    ) {
      competitorAutoAttempts.add(projectId);
      void nextTick(() => {
        if (activeStep.value !== 4 || project.value?.project_id !== projectId || competitor.value?.items?.length) {
          competitorAutoAttempts.delete(projectId);
          return;
        }
        void runCompetitorAutoFlow();
      });
    } else {
      void loadCompetitorCaps();
    }
  }
  if (step === 6 || step === 9) loadComplianceKb();
  if (step === 6 && !kbOptionsLoaded.value) loadKbOptions();
});
watch(
  () => ({
    projectId: project.value?.project_id || "",
    round: project.value?.workflow?.version || 0,
    step: currentStep.value,
    kbReady: kbOptionsLoaded.value,
    scanned: filterHasResults.value,
    editable: canEditFilter.value,
  }),
  async ({ projectId, round, step, kbReady, scanned, editable }) => {
    if (!projectId || step !== 6) return;
    if (!kbReady) {
      await loadKbOptions();
      return;
    }
    const attemptKey = `${projectId}:${round}`;
    if (
      scanned ||
      !editable ||
      filterRunning.value ||
      filterAutoAttempts.has(attemptKey)
    )
      return;
    await nextTick();
    if (project.value?.project_id !== projectId || filterHasResults.value ||
        filterRunning.value || filterAutoAttempts.has(attemptKey)) return;
    filterAutoAttempts.add(attemptKey);
    await runComplianceFilter();
  },
  { immediate: true },
);
const LAST_PROJECT_KEY = "pharma-translator:last-project";
watch(
  () => project.value?.project_id || "",
  (id) => {
    if (id) localStorage.setItem(LAST_PROJECT_KEY, id);
  },
);
onMounted(async () => {
  await loadHistory();
  const lastId = localStorage.getItem(LAST_PROJECT_KEY);
  if (!lastId || project.value) return;
  if (history.value.some((item) => item.project_id === lastId)) {
    await openProject(lastId);
  } else {
    localStorage.removeItem(LAST_PROJECT_KEY);
  }
});
onActivated(() => {
  // The route is kept alive while the user visits configuration. Refresh the
  // credential capability when returning so a previously cached "missing key"
  // warning cannot outlive a successful save.
  if (activeStep.value === 4) void loadCompetitorCaps(true);
});
onBeforeUnmount(() => {
  clearInterval(reworkTimer);
  resetProjectContext();
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
  Object.values(imageUrls.value).forEach((url) => URL.revokeObjectURL(url));
});

// 旧版本数据的「背书」字样统一显示为「批号」口径（仅展示层改写，不回写）
const LEGACY_ENDORSEMENT_PHRASES: Array<[string, string]> = [
  ["背书背不进去", "考点记不住"],
  ["背书卖点", "批号卖点"],
  ["医师背书", "批准文号"],
  ["疗效背书", "疗效保证"],
  ["形象背书", "形象证明"],
  ["签字背书", "签字认证"],
  ["信任背书", "信任凭证"],
  ["背书可用", "批号可用"],
  ["背书类", "批号类"],
];
function purgeLegacyEndorsement<T>(node: T): T {
  if (Array.isArray(node)) {
    return node.map((item) => purgeLegacyEndorsement(item)) as T;
  }
  if (node && typeof node === "object") {
    // 术语迁移只用于旧版展示文案，采集快照、评论及证据必须保留原文。
    const isSample = "voice_id" in node || ("item_id" in node && "kind" in node);
    return Object.fromEntries(
      Object.entries(node as Record<string, unknown>).map(([key, value]) => [
        key,
        key === "quote" ||
        key === "note" ||
        key === "source_text" ||
        key === "excerpt" ||
        (isSample && (key === "text" || key === "title"))
          ? value
          : purgeLegacyEndorsement(value),
      ]),
    ) as T;
  }
  if (typeof node !== "string" || !node.includes("背书")) return node;
  if (node === "背书") return "批号" as T;
  let text: string = node;
  for (const [oldText, newText] of LEGACY_ENDORSEMENT_PHRASES) {
    text = text.split(oldText).join(newText);
  }
  return text as T;
}
function normalizeProject(raw: PharmaProject) {
  const data = purgeLegacyEndorsement(raw);
  const normalized = {
    ...data,
    dimensions: data.dimensions || [],
    safety_constraints: data.safety_constraints || [],
    user_voices_pool: data.user_voices_pool || [],
    claims: data.claims || [],
    literature: data.literature || {
      documents: [],
      kb_ids: [],
      kb_names: [],
      matched_at: null,
    },
    literature_claims: data.literature_claims || [],
    unusable_claims: data.unusable_claims || [],
    contents: data.contents || [],
    compliance_tickets: data.compliance_tickets || [],
    approvals: data.approvals || {},
    version_history: data.version_history || [],
    user_notes: data.user_notes || [],
    audit_events: data.audit_events || [],
    workflow: data.workflow || {
      current_step: 1,
      status: data.status || "active",
      version: 1,
      step_status: {},
    },
  } as PharmaProject;
  if (normalized.project_id !== project.value?.project_id || normalized.literature?.matched_at) {
    literatureTier.value = normalized.literature?.tier || "light";
    // 同项目追加资料时保留尚未提交的选择，包括主动清空的空数组。
    selectedKbIds.value = normalized.literature?.kb_auto && normalized.workflow?.current_step === 3
      ? []
      : [...(normalized.literature?.kb_ids || [])];
  }
  const savedReviews = normalized.compliance?.reviews || {};
  const nextDrafts: Record<string, ReviewDraft> = {};
  for (const risk of normalized.compliance?.risks || []) {
    if (!risk.risk_id) continue;
    const saved = savedReviews[risk.risk_id];
    const previous =
      project.value?.project_id === normalized.project_id
        ? reviewDrafts.value[risk.risk_id]
        : undefined;
    nextDrafts[risk.risk_id] = saved
      ? { decision: saved.decision, note: saved.note || "" }
      : previous || { decision: null, note: "" };
  }
  reviewDrafts.value = nextDrafts;
  const defaultConfirm = <
    T extends { text?: string; value?: unknown; confirmed?: boolean },
  >(
    items: T[] = [],
  ): T[] =>
    items.map((item) =>
      (item.text || item.value) && item.confirmed === undefined
        ? { ...item, confirmed: true }
        : item,
    );
  normalized.dimensions = (normalized.dimensions || []).map((dimension) => ({
    ...dimension,
    items: dimensionKey(dimension) === "channels"
      ? (dimension.items || [])
      : defaultConfirm(dimension.items || []),
  }));
  normalized.safety_constraints = defaultConfirm(normalized.safety_constraints);
  userNotes.value = (normalized.user_notes || []).map((note) => ({
    note_id: String(note.note_id || nextNoteId()),
    title: String(note.title || ""),
    text: String(note.text || ""),
  }));
  syncComplianceFilterDrafts(normalized);
  if (kbOptionsLoaded.value) syncFilterKbSelection();
  return normalized;
}
function syncComplianceFilterDrafts(normalized: PharmaProject) {
  const sameProject = project.value?.project_id === normalized.project_id;
  const filter = normalized.compliance_filter || null;
  const serverInventory = filter?.inventory || [];
  const keepLocalInventory =
    sameProject &&
    !forceFilterInventorySync &&
    filterInventoryDirty.value &&
    filterInventoryFingerprint(filterInventoryDrafts.value) !==
      filterInventoryFingerprint(serverInventory);
  forceFilterInventorySync = false;
  if (!keepLocalInventory)
    filterInventoryDrafts.value = serverInventory.map((item) => ({
      ...emptyFilterInventory(),
      ...item,
      draft_key: item.inventory_id || nextFilterDraftKey(),
    }));
  const savedReviews = filter?.reviews || {};
  const nextReviews: Record<string, ReviewDraft> = {};
  for (const risk of filter?.risks || []) {
    if (!risk.risk_id) continue;
    const saved = savedReviews[risk.risk_id];
    const previous = sameProject && filter?.scanned_at === project.value?.compliance_filter?.scanned_at
      ? filterReviewDrafts.value[risk.risk_id]
      : undefined;
    nextReviews[risk.risk_id] = saved
      ? { decision: saved.decision, note: saved.note || "" }
      : previous || { decision: null, note: "" };
  }
  filterReviewDrafts.value = nextReviews;
  const nextDisposals: Record<string, FilterDisposalDraft> = {};
  for (const disposal of filter?.disposals || []) {
    const previous = sameProject
      ? filterDisposalDrafts.value[disposal.disposal_id]
      : undefined;
    nextDisposals[disposal.disposal_id] =
      disposal.status === "done" || disposal.status === "scheduled"
        ? {
            status: disposal.status,
            scheduled_date: disposal.scheduled_date || "",
            note: disposal.note || "",
          }
        : previous || { status: null, scheduled_date: "", note: "" };
  }
  filterDisposalDrafts.value = nextDisposals;
  const filterAiKbIds = filter?.ai_review?.kb_ids;
  if (!sameProject || filterAiKbIds?.length)
    filterKbIds.value = [
      ...(filterAiKbIds?.length ? filterAiKbIds : selectedKbIds.value),
    ];
  const record = filter?.record;
  if (record) {
    filterSignerName.value = record.signer_name || "";
    filterSignerTitle.value = record.signer_title || "合规部";
    filterApplyDate.value = record.ad_review_schedule?.apply_date || todayStr;
    filterAuthority.value =
      record.ad_review_schedule?.authority || "省级药品监督管理部门";
    filterAdNote.value = record.ad_review_schedule?.note || "";
    filterComment.value = record.comment || "";
  } else if (!sameProject) {
    filterSignerName.value = "";
    filterSignerTitle.value = "合规部";
    filterApplyDate.value = todayStr;
    filterAuthority.value = "省级药品监督管理部门";
    filterAdNote.value = "";
    filterComment.value = "";
    filterConfirmChecks.value = [];
  }
}
function notify(message: string, color = "success") {
  snackbar.value = { show: true, message: maskModelLabel(message), color };
}
function extractError(error: unknown) {
  if (typeof error === "string" && error.trim()) return error;
  type ValidationIssue = { loc?: Array<string | number>; msg?: string };
  type ErrorPayload = { message?: string; detail?: string | ValidationIssue[] };
  const axiosError = error as AxiosError<ErrorPayload>;
  const payload = axiosError.response?.data;
  if (payload?.message) return payload.message;
  const detail = payload?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length)
    return detail
      .map(
        (issue) =>
          `${
            issue.loc?.filter((part) => part !== "body").join(".") || "请求参数"
          }：${issue.msg || "格式不正确"}`,
      )
      .join("；");
  if (axiosError.response?.status)
    return `请求失败（HTTP ${axiosError.response.status}）`;
  if (axiosError.code === "ERR_NETWORK")
    return "与后端的连接中断（网络波动或服务重启），已自动重试仍失败；耗时操作后台可能仍在处理，请稍后刷新查看结果";
  if (axiosError.code === "ECONNABORTED")
    return "请求超时，后台可能仍在处理，请稍后刷新查看结果";
  return axiosError.message || "操作失败，请稍后重试";
}
function setFile(file?: File) {
  if (!file) return;
  const extension = file.name.split(".").pop()?.toLowerCase() || "";
  if (!["jpg", "jpeg", "png", "webp", "pdf"].includes(extension))
    return notify("仅支持 JPG、JPEG、PNG、WEBP 和 PDF", "error");
  const maxBytes = extension === "pdf" ? 200 * 1024 * 1024 : 20 * 1024 * 1024;
  if (file.size > maxBytes)
    return notify(
      extension === "pdf" ? "PDF 不得超过 200 MB" : "图片不得超过 20 MB",
      "error",
    );
  if (!file.size) return notify("上传文件为空", "error");
  selectedFile.value = file;
}
function handleDrop(event: DragEvent) {
  dragging.value = false;
  setFile(event.dataTransfer?.files?.[0]);
}
function handleFileInput(event: Event) {
  setFile((event.target as HTMLInputElement).files?.[0]);
}
function canVisitStep(step: number) {
  return Boolean(project.value) && visibleWorkflowSteps.some((item) => item.step === step) && step <= currentStep.value;
}
function selectStep(step: number) {
  if (canVisitStep(step)) activeStep.value = step;
}
// Step 5 场景翻译支持返工。后端会保留竞品扫描和真实评论样本，
// 清空旧场景确认状态后回到场景生成步骤。
const NON_RETRYABLE_STEPS = new Set([2, 7, 8]);
const viewingDoneStep = computed(
  () => Boolean(project.value) && activeStep.value < currentStep.value,
);
const stepViewOnly = computed(() => viewingDoneStep.value);
const VIEW_ALLOWED_SELECTOR =
  ".v-expansion-panel-title, .v-tab, .v-btn-toggle, a[href], [data-view-allowed]";
const VIEW_BLOCKED_SELECTOR =
  'button, .v-btn, input, textarea, select, .v-selection-control, .v-field, .v-chip--link, [role="button"], [role="checkbox"], [role="switch"], [role="combobox"], [contenteditable="true"]';
function guardViewOnly(event: Event) {
  if (!viewingDoneStep.value) return;
  const target = event.target as HTMLElement | null;
  if (!target || target.closest(VIEW_ALLOWED_SELECTOR)) return;
  if (!target.closest(VIEW_BLOCKED_SELECTOR)) return;
  event.preventDefault();
  event.stopPropagation();
  if (event.type === "click") {
    notify("该步骤已完成，仅供查看；如需重新执行请点击「重试此步骤」", "info");
  }
}
const retryDialog = ref(false);
const retryComment = ref("");
function openRetryDialog() {
  if (NON_RETRYABLE_STEPS.has(activeStep.value)) {
    notify("该步骤不支持单独重试", "warning");
    return;
  }
  retryComment.value = "";
  retryDialog.value = true;
}
async function confirmRetryStep() {
  const comment = retryComment.value.trim();
  if (!comment) {
    notify("请填写重试原因", "warning");
    return;
  }
  const step = activeStep.value;
  retryDialog.value = false;
  await runAction(
    "rework",
    { target_step: step },
    `已返工到第 ${displayStepNo(step)} 步，可重新执行`,
    comment,
  );
}
function isStepDone(step: number) {
  const configured = project.value?.workflow?.step_status?.[String(step)];
  return configured
    ? ["passed", "completed", "approved", "confirmed"].includes(
        configured.toLowerCase(),
      )
    : Boolean(project.value && currentStep.value > step);
}

async function analyze() {
  if (!selectedFile.value || analyzing.value || openingProjectId.value) return;
  const context = resetProjectContext();
  analyzing.value = true;
  try {
    const response = await pharmaTranslatorApi.analyze({
      productName: productName.value.trim(),
      productType: productType.value,
      file: selectedFile.value,
    });
    if (context !== projectContext) return;
    project.value = normalizeProject(response.data.data);
    productName.value = project.value.product_name;
    productType.value = project.value.product_type;
    activeStep.value = currentStep.value;
    workflowComment.value = "";
    if (!readOnly.value) allFieldsConfirmed.value = true;
    notify(`识别完成：${filledFieldCount.value} 个字段，已自动勾选确认，请核对`);
    await loadHistory();
  } catch (error) {
    if (context === projectContext) notify(extractError(error), "error");
  } finally {
    if (context === projectContext) analyzing.value = false;
  }
}
async function loadHistory() {
  loadingHistory.value = true;
  try {
    history.value = (await pharmaTranslatorApi.list()).data.data;
  } catch (error) {
    notify(extractError(error), "error");
  } finally {
    loadingHistory.value = false;
  }
}
function startNewProject() {
  resetProjectContext();
  openingProjectId.value = "";
  project.value = null;
  localStorage.removeItem(LAST_PROJECT_KEY);
  selectedFile.value = null;
  productName.value = "";
  productType.value = "自动识别";
  activeStep.value = 1;
  workflowComment.value = "";
  if (fileInput.value) fileInput.value.value = "";
  window.scrollTo({ top: 0, behavior: "smooth" });
  notify("请填写药品信息并上传说明书以建立新项目", "info");
}
function confirmDeleteProject(item: PharmaProjectSummary) {
  projectToDelete.value = item;
  deleteDialog.value = true;
}
async function deleteProject() {
  const item = projectToDelete.value;
  if (!item || deletingProjectId.value) return;
  deletingProjectId.value = item.project_id;
  try {
    await pharmaTranslatorApi.delete(item.project_id);
    if (project.value?.project_id === item.project_id) startNewProject();
    deleteDialog.value = false;
    projectToDelete.value = null;
    await loadHistory();
    notify("项目已删除");
  } catch (error) {
    notify(extractError(error), "error");
  } finally {
    deletingProjectId.value = "";
  }
}
async function openProject(projectId: string) {
  if (openingProjectId.value || deletingProjectId.value || analyzing.value)
    return;
  const context = resetProjectContext();
  openingProjectId.value = projectId;
  try {
    const [response, sourceResponse] = await Promise.all([
      pharmaTranslatorApi.get(projectId),
      pharmaTranslatorApi.source(projectId),
    ]);
    if (context !== projectContext) return;
    project.value = normalizeProject(response.data.data);
    selectedFile.value = new File(
      [sourceResponse.data as Blob],
      project.value.filename,
      { type: (sourceResponse.data as Blob).type },
    );
    productName.value = project.value.product_name;
    productType.value = project.value.product_type;
    activeStep.value = currentStep.value;
    window.scrollTo({ top: 640, behavior: "smooth" });
    const operation = project.value.literature_operation;
    if (operation) {
      void followLiteratureOperation(projectId, context, operation);
    } else {
      notify("项目已打开，可以继续修改未冻结的内容");
    }
    openingProjectId.value = "";
  } catch (error) {
    if (context === projectContext) notify(extractError(error), "error");
  } finally {
    if (context === projectContext) openingProjectId.value = "";
  }
}
// 页面状态与服务端步骤不一致（多标签页/他人操作/返工）时，拉取最新项目并跳到实际步骤。
async function syncProjectProgress(projectId: string, context: number) {
  try {
    const response = await pharmaTranslatorApi.get(projectId);
    if (context !== projectContext || project.value?.project_id !== projectId)
      return;
    project.value = normalizeProject(response.data.data);
    activeStep.value = currentStep.value;
    if (project.value.literature_operation && !literatureBusy.value)
      void followLiteratureOperation(projectId, context, project.value.literature_operation);
  } catch {
    // 同步失败时保留原错误提示
  }
}
async function runAction(
  action: PharmaWorkflowAction,
  data: Record<string, unknown>,
  successMessage: string,
  comment = "",
) {
  if (
    !project.value ||
    actionLoading.value ||
    openingProjectId.value ||
    analyzing.value
  )
    return;
  const projectId = project.value.project_id;
  if (actionRequests.has(projectId)) return;
  actionRequests.add(projectId);
  const context = projectContext;
  actionLoading.value = true;
  try {
    const response = await pharmaTranslatorApi.workflowAction(
      projectId,
      action,
      data,
      comment,
    );
    if (context !== projectContext || project.value?.project_id !== projectId)
      return;
    if (action === "rework" || action === "terminate") resetLiteratureActivity();
    project.value = normalizeProject(response.data.data);
    activeStep.value = currentStep.value;
    notify(successMessage);
    await loadHistory();
  } catch (error) {
    if (context === projectContext) {
      const operation = busyLiteratureOperation(error);
      if (operation) {
        void followLiteratureOperation(projectId, context, operation);
        return;
      }
      const message = extractError(error);
      notify(message, "error");
      if (message.includes("只能在第"))
        await syncProjectProgress(projectId, context);
    }
  } finally {
    actionRequests.delete(projectId);
    if (context === projectContext) actionLoading.value = false;
  }
}
const SKIPPABLE_FIELD_CODES = new Set(["approval_number", "approval_type"]);
function isSkippableField(field: PharmaField) {
  return field.critical && SKIPPABLE_FIELD_CODES.has(field.field_code);
}
function isManualSource(field: PharmaField) {
  return (
    field.source_type === "manual_input" ||
    field.source_type === "manual" ||
    field.source_type === "manual_review"
  );
}
function fieldPlaceholder(field: PharmaField) {
  if (isSkippableField(field)) return "未从原文识别到，可留空跳过或手动补充";
  return "未从原文识别到，保持为空";
}
function onFieldValueChange(field: PharmaField) {
  const value = field.value.trim();
  const machineValue = (field.machine_value || "").trim();
  if (!value) {
    if (!field.source_text) field.confirmed = false;
    return;
  }
  if (!field.source_text && value !== machineValue) {
    field.source_type = "manual_input";
    field.modified_by_human = true;
  }
}
function confirmProfile() {
  if (!project.value || channelsAnalyzing.value) return;
  const skippableCodes = new Set(["approval_number", "approval_type"]);
  const missing = project.value.fields.filter((field) => {
    if (!field.critical) return false;
    const value = field.value.trim();
    if (!value) return !skippableCodes.has(field.field_code);
    const hasSource = !!field.source_text.trim();
    const isManual =
      field.source_type === "manual_input" ||
      field.source_type === "manual" ||
      field.source_type === "manual_review";
    if (!hasSource && !isManual) return true;
    return !field.confirmed;
  });
  if (missing.length)
    return notify(
      `请先确认关键字段：${missing.map((field) => field.label).join("、")}`,
      "warning",
    );
  return runAction(
    "confirm_profile",
    {
      fields: project.value.fields,
      user_notes: userNotes.value.filter((note) => note.text.trim()),
    },
    "产品档案已冻结，已进入文献来源",
  );
}
function syncFilterKbSelection() {
  const visibleIds = new Set(kbOptions.value.map((item) => item.value));
  const existingFilterIds = filterKbIds.value.filter((id) => visibleIds.has(id));
  const academy = kbOptions.value.find(item => item.title.includes("中睿医药商学院"));
  const inheritedIds = selectedKbIds.value.filter((id) => visibleIds.has(id));
  filterKbIds.value = existingFilterIds.length
    ? existingFilterIds
    : inheritedIds.length
      ? inheritedIds
      : kbOptions.value.slice(0, 8).map((item) => item.value);
  if (academy && !filterKbIds.value.includes(academy.value) && filterKbIds.value.length < 8)
    filterKbIds.value = [academy.value, ...filterKbIds.value];
}
// 知识库选项加载完成后清洗勾选：剔除已失效的 kb_id（避免选择器透出原始 UUID），
// 无勾选时自动继承文献来源选择或默认勾选前 8 个
watch(kbOptionsLoaded, (loaded) => {
  if (loaded) syncFilterKbSelection();
});
async function loadKbOptions() {
  if (kbLoading.value) return;
  kbLoading.value = true;
  try {
    const response = await knowledgeApi.list({ page: 1, page_size: 100 });
    const items =
      (
        response as {
          data?: {
            data?: { items?: Array<{ kb_id?: string; kb_name?: string }> };
          };
        }
      ).data?.data?.items || [];
    kbOptions.value = items
      .filter((item) => item.kb_id)
      .map((item) => ({
        title: String(item.kb_name || item.kb_id),
        value: String(item.kb_id),
      }));
    syncFilterKbSelection();
  } catch {
    kbOptions.value = [];
  } finally {
    kbLoading.value = false;
    kbOptionsLoaded.value = true;
  }
}
async function uploadLiterature() {
  if (
    !project.value ||
    literatureSourcesLocked.value ||
    literatureUploading.value ||
    openingProjectId.value ||
    analyzing.value ||
    !literatureFiles.value.length
  )
    return;
  const allowed = [
    "txt", "md", "markdown", "rst", "adoc", "pdf",
    "docx", "epub", "xls", "xlsx", "pptx",
  ];
  const rejected: string[] = [];
  const accepted = literatureFiles.value.filter((file) => {
    const extension = file.name.split(".").pop()?.toLowerCase() || "";
    if (!allowed.includes(extension)) {
      rejected.push(`${file.name}（格式不支持）`);
      return false;
    }
    if (file.size > MAX_LITERATURE_MB * 1024 * 1024) {
      rejected.push(`${file.name}（超过 ${MAX_LITERATURE_MB} MB）`);
      return false;
    }
    if (!file.size) {
      rejected.push(`${file.name}（空文件）`);
      return false;
    }
    return true;
  });
  // 不合规文件自动从待上传列表清除
  literatureFiles.value = accepted;
  if (rejected.length)
    notify(`已自动清除无法上传的文件：${rejected.join("、")}`, "warning");
  if (!accepted.length) return;
  if (accepted.length > 10) return notify("单次最多上传 10 份文献", "error");
  const projectId = project.value.project_id;
  const context = projectContext;
  const epoch = literatureEpoch;
  literatureUploading.value = true;
  try {
    const response = await pharmaTranslatorApi.uploadLiterature(
      projectId,
      { docKind: literatureDocKind.value, files: accepted },
    );
    if (!isCurrentProject(projectId, context)) return;
    const failures = response.data.data.literature_upload_failures;
    project.value = normalizeProject(response.data.data);
    literatureFiles.value = [];
    if (project.value.literature?.sources_changed) {
      literatureLevelDrafts.value = {};
      literatureChecklist.value = emptyLiteratureChecklist(false);
    }
    if (failures?.length)
      notify(
        `已上传 ${accepted.length - failures.length} 份，请重新匹配。已跳过以下文件 ` +
          failures.map((f) => `${f.filename}（${f.reason}）`).join("、"),
        "warning",
      );
    else notify(project.value.literature?.sources_changed
      ? "文献已追加，请重新匹配全部资料"
      : "文献已上传，可以继续添加或开始匹配");
  } catch (error) {
    if (!isCurrentProject(projectId, context)) return;
    const operation = busyLiteratureOperation(error);
    if (operation || literatureConnectionLost(error)) {
      await followLiteratureOperation(projectId, context, operation, "upload");
    } else {
      notify(extractError(error), "error");
    }
  } finally {
    if (epoch === literatureEpoch && context === projectContext) resetLiteratureActivity();
  }
}
async function removeLiterature(docId: string) {
  if (
    !project.value ||
    literatureSourcesLocked.value ||
    literatureUploading.value ||
    openingProjectId.value ||
    analyzing.value
  )
    return;
  const projectId = project.value.project_id;
  const context = projectContext;
  const epoch = literatureEpoch;
  literatureUploading.value = true;
  try {
    const response = await pharmaTranslatorApi.deleteLiterature(
      projectId,
      docId,
    );
    if (!isCurrentProject(projectId, context)) return;
    project.value = normalizeProject(response.data.data);
    notify("文献已移除，请重新执行文献匹配");
  } catch (error) {
    if (!isCurrentProject(projectId, context)) return;
    const operation = busyLiteratureOperation(error);
    if (operation || literatureConnectionLost(error)) {
      await followLiteratureOperation(projectId, context, operation, "delete");
    } else {
      notify(extractError(error), "error");
    }
  } finally {
    if (epoch === literatureEpoch && context === projectContext) resetLiteratureActivity();
  }
}
function busyLiteratureOperation(error: unknown) {
  const response = (error as AxiosError<{ data?: { literature_operation?: PharmaLiteratureOperation } }>).response;
  if (response?.status !== 409) return null;
  return response.data?.data?.literature_operation || null;
}
function literatureConnectionLost(error: unknown) {
  const { response, code } = error as AxiosError;
  return response ? [502, 503, 504].includes(response.status)
    : ["ERR_NETWORK", "ECONNABORTED", "ETIMEDOUT"].includes(code || "");
}
function applyLiteratureMatch(latest: PharmaProject) {
  project.value = normalizeProject(latest);
  literatureLevelDrafts.value = {};
  literatureChecklist.value = emptyLiteratureChecklist(false);
  const accepted = autoAcceptLiteratureClaims();
  notify(`文献匹配完成，已自动勾选 ${accepted} 条有证据的卖点，请逐条核对`);
}

// 只有服务端确认任务结束才取回完整项目。短暂断线只重试查询，不重复提交文件或匹配。
async function followLiteratureOperation(
  projectId: string,
  context: number,
  operation: PharmaLiteratureOperation | null,
  pending?: "upload" | "match" | "delete",
) {
  if (!isCurrentProject(projectId, context) || !project.value) return;
  const before = project.value;
  const previous = before.literature;
  const kbIds = [...selectedKbIds.value];
  const tier = literatureTier.value;
  const epoch = ++literatureEpoch;
  const current = () => epoch === literatureEpoch && isCurrentProject(projectId, context);
  let failures = 0;
  let idleChecks = 0;
  try {
    while (current()) {
      literatureMatching.value = (operation?.kind || pending) === "match";
      literatureUploading.value = !literatureMatching.value;
      literatureStage.value = operation?.stage || "正在同步文献任务";
      await new Promise((resolve) => setTimeout(resolve, operation ? 4000 : 1500));
      if (!current()) return;
      try {
        const status = await pharmaTranslatorApi.literatureStatus(projectId);
        if (!current()) return;
        if (status.data.data.operation) {
          operation = status.data.data.operation;
          failures = 0;
          continue;
        }
        const response = await pharmaTranslatorApi.get(projectId);
        if (!current()) return;
        const latest = response.data.data;
        if (latest.literature_operation) {
          operation = latest.literature_operation;
          continue;
        }
        const matched = latest.literature?.matched_at;
        const newMatch = matched && matched !== previous?.matched_at;
        const documents = latest.literature?.documents || [];
        const changed = documents.length !== (previous?.documents?.length || 0) ||
          documents.some((doc, i) => doc.doc_id !== previous?.documents?.[i]?.doc_id);
        if (newMatch && !latest.literature_signoff && latest.workflow?.current_step === 3) {
          applyLiteratureMatch(latest);
          if (pending && (tier !== (latest.literature?.tier || "light") ||
              kbIds.length !== (latest.literature?.kb_ids || []).length ||
              kbIds.some(id => !latest.literature?.kb_ids?.includes(id)))) {
            selectedKbIds.value = kbIds;
            literatureTier.value = tier;
            notify("已取回另一组设置的匹配结果。已保留当前选择，请按需重新匹配。", "warning");
          }
        } else if (changed || latest.workflow?.version !== before.workflow?.version) {
          project.value = normalizeProject(latest);
          literatureLevelDrafts.value = {};
          literatureChecklist.value = emptyLiteratureChecklist(false);
          if (latest.workflow?.current_step !== before.workflow?.current_step)
            activeStep.value = currentStep.value;
          notify(changed ? "文献资料已更新，请核对文献列表" : "项目已变更，已同步最新版本", "info");
        } else {
          // 连接可能在请求到达服务端前断开，给上传解析一次登记机会。
          if (!operation && ++idleChecks < 2) continue;
          notify("文献任务已结束，未发现新的结果。已保留原有资料和选择，可重新提交。", "warning");
        }
        if (pending === "upload" && literatureFiles.value.length)
          notify("已同步项目，待上传文件仍保留。请核对文献列表后提交尚未上传的文件。", "info");
        if (pending === "match" && changed && !newMatch)
          notify("文献资料已更新，请确认资料后开始匹配", "info");
        return;
      } catch (error) {
        if (!current()) return;
        if (literatureConnectionLost(error) && ++failures < 5) continue;
        notify(`无法同步文献任务，已保留当前资料。请重新打开项目确认进度。\n${extractError(error)}`, "warning");
        return;
      }
    }
  } finally {
    if (current()) resetLiteratureActivity();
  }
}
async function runLiteratureMatch() {
  if (
    !project.value ||
    literatureSourcesLocked.value ||
    literatureMatching.value ||
    literatureUploading.value ||
    openingProjectId.value ||
    analyzing.value
  )
    return;
  if (selectedKbIds.value.length > 8) return notify("最多选择 8 个知识库", "warning");
  literatureMatching.value = true;
  const projectId = project.value.project_id;
  const context = projectContext;
  const epoch = literatureEpoch;
  const current = () => epoch === literatureEpoch && isCurrentProject(projectId, context);
  try {
    const response = await pharmaTranslatorApi.matchLiterature(projectId, {
      kbIds: [...selectedKbIds.value],
      tier: literatureTier.value,
    });
    if (current()) applyLiteratureMatch(response.data.data);
  } catch (error) {
    if (!current()) return;
    const operation = busyLiteratureOperation(error);
    if (operation || literatureConnectionLost(error)) {
      await followLiteratureOperation(projectId, context, operation, "match");
    } else if ((error as AxiosError).response?.status === 409) {
      if (!actionLoading.value) {
        notify(extractError(error), "warning");
        await syncProjectProgress(projectId, context);
      }
    } else {
      notify(extractError(error), "error");
    }
  } finally {
    if (current()) resetLiteratureActivity();
  }
}
async function confirmLiterature() {
  if (!canConfirmLiterature.value) {
    if (literatureKbChanged.value) return notify("知识库或技术档位已更改，请先重新匹配", "warning");
    if (levelAdjustMissingReason.value)
      return notify("调整证据等级必须填写理由", "warning");
    if (
      !literatureSigner.value.name.trim() ||
      !literatureSigner.value.title.trim()
    )
      return notify("请填写确认签字人姓名与职务", "warning");
    if (!literatureSignerQualified.value)
      return notify("确认人必须为企业医学部/学术部人员，不可代签", "warning");
    if (!literatureChecklistDone.value)
      return notify("请逐项完成医学部确认清单", "warning");
    return notify("请先执行文献匹配，并至少确认一条有证据的卖点", "warning");
  }
  const claims = literatureClaims.value.map((claim) => {
    const draft = literatureLevelDrafts.value[claim.claim_id];
    return {
      ...claim,
      accepted: claim.accepted && canAcceptLiteratureClaim(claim),
      evidence_level: effectiveLevel(claim),
      adjust_reason: draft?.reason?.trim() || claim.adjust_reason || "",
    };
  });
  await runAction(
    "confirm_literature",
    {
      claims,
      signoff: {
        signer_name: literatureSigner.value.name.trim(),
        signer_title: literatureSigner.value.title.trim(),
        checklist: { ...literatureChecklist.value },
      },
    },
    "文献来源已签字确认，进入竞品扫描",
  );
  if (literatureSignoff.value) literatureLevelDrafts.value = {};
  if (activeStep.value === 4) {
    nextTick(() => scrollToAnchor("competitor-step"));
  }
}
async function exportLiteratureTripleTable() {
  if (!project.value) return;
  await download(
    pharmaTranslatorApi.exportLiteratureTripleTable(project.value.project_id),
    `${project.value.product_name}_卖点文献话术三联表.csv`,
    "三联表已导出",
  );
}
async function loadLiteratureRedlines() {
  literatureRedlineDialog.value = true;
  literatureRedlineLoading.value = true;
  try {
    const response = await pharmaTranslatorApi.literatureRedlines(
      project.value?.project_id,
    );
    literatureRedlines.value = response.data.data?.items || [];
  } catch (error) {
    notify(extractError(error), "error");
  } finally {
    literatureRedlineLoading.value = false;
  }
}
const anchorSlug = (s?: string) =>
  encodeURIComponent(s || "default").replace(/%/g, "");
const batchGroupAnchor = (ch?: string) => `batch-group-${anchorSlug(ch)}`;
const contentAnchor = (id: string) => `content-card-${id}`;
const batchContentAnchor = (id: string) => `batch-content-${id}`;
const sceneAnchor = (id?: string) => `scene-card-${anchorSlug(id)}`;
async function jumpToLinkedContent(contentId: string) {
  if (activeStep.value !== 9) {
    if (!canVisitStep(9)) return notify("内容步骤尚未开放", "warning");
    activeStep.value = 9;
    await nextTick();
  }
  if (selectedChannel.value && !visibleContents.value.some(item => item.content_id === contentId)) {
    selectedChannel.value = "";
    await nextTick();
  }
  const content = visibleContents.value.find(item => item.content_id === contentId);
  if (content && collapsedChannels.value.delete(batchContentChannel(content))) await nextTick();
  const target = document.getElementById(batchContentAnchor(contentId)) || document.getElementById(contentAnchor(contentId));
  if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
  else notify("该场景暂未找到对应内容卡片", "warning");
}
async function jumpToScene(sceneId: string) {
  if (activeStep.value !== 5) {
    if (!canVisitStep(5)) return notify("场景步骤尚未开放", "warning");
    activeStep.value = 5;
    await nextTick();
  }
  const target = document.getElementById(sceneAnchor(sceneId));
  if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
  else notify("未找到对应场景卡片", "warning");
}
async function selectChannel(channel: string) {
  selectedChannel.value = channel;
  if (!channel) return;
  collapsedChannels.value.delete(channel);
  await nextTick();
  const first = visibleContents.value[0];
  if (!first || selectedChannel.value !== channel) return;
  // 筛选后只显示该平台，连同配图操作栏一起定位。只有风险稿时直接定位到复核卡片。
  const hasGroup = batchContentGroups.value.some(group => group.channel === channel && group.items.length);
  scrollToAnchor(hasGroup ? "batch-platform-heading" : contentAnchor(first.content_id));
}
function scrollToAnchor(id: string) {
  document
    .getElementById(id)
    ?.scrollIntoView({ behavior: "smooth", block: "start" });
}
// 等待数据渲染完成后再滚动到锚点
async function scrollAfterRender(id: string) {
  await nextTick();
  requestAnimationFrame(() =>
    document
      .getElementById(id)
      ?.scrollIntoView({ behavior: "smooth", block: "center" }),
  );
}
const resultSection = ref<HTMLElement | null>(null);
const showBackToTop = ref(false);
const showScrollToBottom = ref(false);
function updateResultScrollButtons() {
  const bounds = resultSection.value?.getBoundingClientRect();
  showBackToTop.value = !!bounds && bounds.top < -200;
  showScrollToBottom.value = !!bounds && bounds.bottom > window.innerHeight + 1;
}
watch(resultSection, (section, _, onCleanup) => {
  if (!section) return;
  // 切换步骤、展开内容或异步加载资料都可能改变当前步骤的高度。
  const observer = new ResizeObserver(updateResultScrollButtons);
  observer.observe(section);
  window.addEventListener("scroll", updateResultScrollButtons, { capture: true, passive: true });
  window.addEventListener("resize", updateResultScrollButtons);
  onCleanup(() => {
    observer.disconnect();
    window.removeEventListener("scroll", updateResultScrollButtons, true);
    window.removeEventListener("resize", updateResultScrollButtons);
  });
});
function scrollToResultEdge(block: "start" | "end") {
  resultSection.value?.scrollIntoView({
    block,
    behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
  });
}
async function backToBatch(content: PharmaContent) {
  if (collapsedChannels.value.delete(batchContentChannel(content))) await nextTick();
  const el =
    document.getElementById(batchContentAnchor(content.content_id)) ||
    document.getElementById(
      batchGroupAnchor(batchContentChannel(content)),
    ) || document.getElementById("batch-report-top");
  el?.scrollIntoView({ behavior: "smooth", block: "start" });
}
async function jumpToContent(channel: string) {
  collapsedChannels.value.delete(channel);
  await nextTick();
  scrollToAnchor(batchGroupAnchor(channel) + "-details");
}
async function copyContent(content: PharmaContent) {
  const restriction = copyRestriction(content);
  if (restriction) return notify(restriction, "warning");
  const text = contentWithFootnotes(content, literatureClaims.value, availableFootnoteUrls.value);
  const ok = await copyToClipboard(text).catch(() => false);
  if (ok) notify(text.includes("参考文献") ? "已复制（含文献脚注）" : "已复制");
  else notify("复制失败，请手动选择文本复制", "error");
}
async function copyLiteratureClaims(claim?: PharmaLiteratureClaim) {
  if (literatureBusy.value) return;
  if (literatureKbChanged.value) return notify("资料已更改，请先重新匹配", "warning");
  const selected = (claim ? [claim] : visibleLiteratureClaims.value)
    .filter(canCopyLiteratureClaim)
    .map((item) => ({
      ...item,
      citations: literatureCitations(item),
      evidence_level: effectiveLevel(item),
    }));
  const text = formatClaimsWithFootnotes(selected, project.value?.product_name || "");
  if (!text) return notify("暂无带可追溯引用的卖点可复制", "warning");
  const ok = await copyToClipboard(text).catch(() => false);
  if (ok) notify("已复制卖点及文献脚注，请按原文条件复核后使用");
  else notify("复制失败，请手动选择文本复制", "error");
}
const competitorAnalysis = computed(() => competitor.value?.analysis || null);
const socialPlatforms = ["douyin", "xiaohongshu", "zhihu"];
const ecommercePlatforms = ["taobao", "jd", "ecommerce"];
const competitorSocialItems = computed(() =>
  competitor.value?.social_items?.length
    ? competitor.value.social_items
    : (competitor.value?.items || []).filter((item) =>
        socialPlatforms.includes(item.platform),
      ),
);
const competitorEcommerceItems = computed(() =>
  (competitor.value?.ecommerce_items?.length
    ? competitor.value.ecommerce_items
    : (competitor.value?.items || []).filter((item) =>
        ecommercePlatforms.includes(item.platform),
      )
  ).filter((item) => item.kind === "product" || item.kind === "review"),
);
const competitorSocialPlatform = ref<"all" | "douyin" | "xiaohongshu">("all");
const competitorEcommercePlatform = ref<"all" | "taobao" | "jd">("all");
const competitorSocialCounts = computed(() => ({
  douyin: competitorSocialItems.value.filter((item) => item.platform === "douyin").length,
  xiaohongshu: competitorSocialItems.value.filter((item) => item.platform === "xiaohongshu")
    .length,
}));
const competitorEcommerceCounts = computed(() => ({
  taobao: competitorEcommerceItems.value.filter((item) => item.platform === "taobao").length,
  jd: competitorEcommerceItems.value.filter((item) => item.platform === "jd").length,
}));
const filteredSocialItems = computed(() =>
  competitorSocialItems.value.filter(
    (item) =>
      competitorSocialPlatform.value === "all" ||
      item.platform === competitorSocialPlatform.value,
  ),
);
const filteredEcommerceItems = computed(() =>
  competitorEcommerceItems.value.filter(
    (item) =>
      competitorEcommercePlatform.value === "all" ||
      item.platform === competitorEcommercePlatform.value,
  ),
);
const competitorReportGroups = computed(() =>
  [
    { label: "社交类", platforms: socialPlatforms },
    { label: "电商类", platforms: ecommercePlatforms },
  ].map(({ label, platforms }) => ({
    label,
    templates: (competitorAnalysis.value?.formula_templates || []).filter((tpl) =>
      platforms.includes(tpl.platform || ""),
    ),
    strategies: (competitorAnalysis.value?.platform_strategy || []).filter((row) =>
      platforms.includes(row.platform),
    ),
  })),
);
function formatCompetitorPrice(price?: number | null) {
  return typeof price === "number" && Number.isFinite(price) && price > 0
    ? "¥" + price.toFixed(2)
    : "—";
}
const COMPETITOR_PAGE_SIZE = 50;
const competitorSocialKind = ref<"post" | "comment">("post");
const competitorSocialPage = ref(1);
const competitorSocialPosts = computed(() =>
  filteredSocialItems.value
    .filter((item) => item.kind === "post")
    .sort((left, right) => (right.likes || right.heat || 0) - (left.likes || left.heat || 0)),
);
const competitorSocialComments = computed(() =>
  filteredSocialItems.value.filter((item) => item.kind === "comment"),
);
const competitorSocialSelectedItems = computed(() =>
  competitorSocialKind.value === "comment"
    ? competitorSocialComments.value
    : competitorSocialPosts.value,
);
const competitorSocialPageCount = computed(() =>
  Math.max(1, Math.ceil(competitorSocialSelectedItems.value.length / COMPETITOR_PAGE_SIZE)),
);
const competitorSocialPageItems = computed(() =>
  competitorSocialSelectedItems.value.slice(
    (competitorSocialPage.value - 1) * COMPETITOR_PAGE_SIZE,
    competitorSocialPage.value * COMPETITOR_PAGE_SIZE,
  ),
);
const competitorEcommerceKind = ref<"product" | "review">("product");
const competitorEcommercePage = ref(1);
const competitorEcommerceProducts = computed(() =>
  filteredEcommerceItems.value
    .filter((item) => item.kind === "product")
    .sort((left, right) => (right.sales || 0) - (left.sales || 0)),
);
const competitorEcommerceReviews = computed(() =>
  filteredEcommerceItems.value.filter((item) => item.kind === "review"),
);
const competitorEcommerceSelectedItems = computed(() =>
  competitorEcommerceKind.value === "review"
    ? competitorEcommerceReviews.value
    : competitorEcommerceProducts.value,
);
const competitorEcommercePageCount = computed(() =>
  Math.max(1, Math.ceil(competitorEcommerceSelectedItems.value.length / COMPETITOR_PAGE_SIZE)),
);
const competitorEcommercePageItems = computed(() =>
  competitorEcommerceSelectedItems.value.slice(
    (competitorEcommercePage.value - 1) * COMPETITOR_PAGE_SIZE,
    competitorEcommercePage.value * COMPETITOR_PAGE_SIZE,
  ),
);
watch([competitorSocialPlatform, competitorSocialKind], () => {
  competitorSocialPage.value = 1;
});
watch([competitorEcommercePlatform, competitorEcommerceKind], () => {
  competitorEcommercePage.value = 1;
});
watch(
  () => competitorSocialSelectedItems.value.length,
  () => {
    competitorSocialPage.value = 1;
  },
);
watch(
  () => competitorEcommerceSelectedItems.value.length,
  () => {
    competitorEcommercePage.value = 1;
  },
);
watch(
  () => project.value?.project_id,
  () => {
    competitorSupplementPrepared.value = false;
    competitorPlatformsEdited.value = false;
    competitorSocialPlatform.value = "all";
    competitorEcommercePlatform.value = "all";
    competitorSocialKind.value = "post";
    competitorEcommerceKind.value = "product";
    competitorKeywords.value = "";
    competitorPlatforms.value = ["douyin", "xiaohongshu", "taobao", "jd"];
    competitorSocialCount.value = 100;
    competitorEcommerceCount.value = 10;
    competitorSocialPage.value = 1;
    competitorEcommercePage.value = 1;
  },
);
const sampleAssessment = computed(() => competitorAnalysis.value?.sample_assessment || null);
const competitorSupplementCompleted = computed(
  () => !competitor.value?.analysis_stale && !!sampleAssessment.value?.supplement_completed,
);
const samplePlatformSummary = computed(() =>
  Object.entries(sampleAssessment.value?.platform_counts || {})
    .map(([platform, count]) => `${competitorPlatformLabel(platform)} ${count}`)
    .join(" / "),
);
async function applySampleSuggestions(scanNow: boolean) {
  const assessment = sampleAssessment.value;
  if (
    !assessment ||
    assessment.sufficient ||
    competitorAutoRunning.value ||
    competitorSupplementCompleted.value
  )
    return;
  if (!scanNow) {
    const suggestions = (assessment.suggested_platforms || []).flatMap(
      (p): CompetitorPlatform[] =>
        p === "ecommerce" ? ["taobao", "jd"] : p === "zhihu" ? [] : [p],
    );
    const platforms: CompetitorPlatform[] = suggestions.length
      ? suggestions
      : ["taobao", "jd"];
    if (!competitorPlatformsEdited.value) competitorPlatforms.value = [...new Set(platforms)];
    const entered = [...new Set(splitLines(competitorKeywords.value))];
    const suggested = splitLines((assessment.suggested_keywords || []).join("\n"));
    const additions = [...new Set(suggested)].filter((keyword) => !entered.includes(keyword));
    const available = Math.max(0, 8 - entered.length);
    competitorKeywords.value = [...additions.slice(0, available), ...entered].join("\n");
    competitorSupplementPrepared.value = true;
    notify(
      additions.length > available
        ? "已保留手动关键词，建议词未全部填入，请核对后再采集"
        : "已填入补采参数，可调整后点击「一键补采」",
      "success",
    );
    await nextTick();
    scrollToAnchor("competitor-scan-form");
    return;
  }
  // 已编辑的表单按原样提交，不再合并已移除的平台或关键词。
  if (!competitorSupplementPrepared.value && !competitorKeywords.value.trim())
    competitorKeywords.value = splitLines((assessment.suggested_keywords || []).join("\n"))
      .slice(0, 8)
      .join("\n");
  await runCompetitorAutoFlow(true);
}
const competitorItemMap = computed(
  () =>
    new Map(
      (competitor.value?.items || []).map((item) => [item.item_id, item]),
    ),
);
const competitorPreviewId = ref("");
const competitorPreview = computed(() =>
  competitorPreviewId.value ? competitorItemMap.value.get(competitorPreviewId.value) : undefined,
);
watch([() => project.value?.project_id, activeStep], () => {
  competitorPreviewId.value = "";
});

const competitorGaps = computed<CompetitorGap[]>(
  () => competitorAnalysis.value?.gap_map || [],
);
const selectedGapCount = computed(
  () => competitorGaps.value.filter((gap) => gap.selected).length,
);
const selectedP0Count = computed(
  () =>
    competitorGaps.value.filter((gap) => gap.selected && gap.priority === "P0")
      .length,
);
function toggleGap(gap: CompetitorGap, selected: boolean) {
  gap.selected = selected;
  if (selected && !gap.priority) gap.priority = gap.suggested_priority || "P1";
}
function selectGaps(mode: "all" | "P0" | "invert" | "none") {
  for (const gap of competitorGaps.value) {
    const next =
      mode === "all"
        ? true
        : mode === "P0"
        ? gap.suggested_priority === "P0"
        : mode === "invert"
        ? !gap.selected
        : false;
    toggleGap(gap, next);
    if (next && (mode === "all" || mode === "P0"))
      gap.priority = gap.suggested_priority;
  }
}
function selectGapsAndScroll(mode: "all") {
  selectGaps(mode);
  nextTick(() => scrollToAnchor("competitor-user-platform-group"));
}
function setSelectedGapPriority(priority: "P0" | "P1") {
  for (const gap of competitorGaps.value)
    if (gap.selected) gap.priority = priority;
}
// 分析结果或项目切换时，用已保存的确认数据/模型建议预填确认区
watch(
  () => [
    project.value?.project_id,
    competitor.value?.analyzed_at,
    competitor.value?.confirmed_at,
  ],
  () => {
    const state = competitor.value;
    if (state?.analysis && !state.analysis_stale && !state.confirmed_at &&
        currentStep.value === 4 && !readOnly.value) {
      prepareGapSelection(state.analysis.gap_map || []);
    }
    competitorOurPrice.value = state?.our_price || "";
    competitorRadarBrands.value = [
      ...new Set([
        ...(state?.radar_brands || []),
        ...(state?.analysis?.radar_brands || []),
      ]),
    ];
    const saved = new Map(
      (state?.signal_responses || []).map((row) => [
        row.signal_id,
        row.response,
      ]),
    );
    competitorSignalResponses.value = Object.fromEntries(
      (state?.analysis?.competitor_signals || []).map((sig) => [
        sig.signal_id,
        saved.get(sig.signal_id) ?? sig.suggested_response ?? "",
      ]),
    );
  },
  { immediate: true },
);
function competitorItemTitle(id: string) {
  const item = competitorItemMap.value.get(id);
  return item?.title || item?.text?.slice(0, 30) || id;
}
function heatEngagementText(ids: string[], commercialIds: string[] = []) {
  const values = ids
    .map((id) => {
      const item = competitorItemMap.value.get(id);
      return item?.likes ?? item?.heat;
    })
    .filter((value) => value != null);
  if (!values.length) return "-";
  return `${values.join("/")}赞${commercialIds.length ? "（商单）" : ""}`;
}
const competitorNotices = computed(() =>
  groupScanNotices(competitor.value?.warnings, competitor.value?.scans?.slice(-1)[0]),
);
const competitorCollectionSummary = computed(() =>
  (competitor.value?.scans || [])
    .map((scan) => {
      if (!scan.product_filtered && competitor.value?.excluded_ids?.length)
        return "历史采集（已按产品筛选）";
      const counts = (scan.keyword_counts || [])
        .map(
          (row) =>
            `${competitorPlatformLabel(row.platform)}「${row.keyword}」${
              row.count
            }条`,
        )
        .join(" + ");
      return `${displaySource(scan.mode_label)}${
        counts ? ` ${counts}` : `（${scan.added} 条）`
      }`;
    })
    .join("；"),
);
function heatSignalLabel(signal: string) {
  return (
    (
      {
        hot: "🔥 热",
        new: "🆕 新切口",
        warning: "⚠️ 预警",
        stable: "稳定",
      } as Record<string, string>
    )[signal] || signal
  );
}
function anchorStanceLabel(stance: string) {
  return (
    (
      {
        follow: "跟",
        avoid: "不跟",
        lead: "主打",
        leverage: "借势",
        reverse: "反向操作",
      } as Record<string, string>
    )[stance] || stance
  );
}
const canConfirmCompetitor = computed(
  () =>
    selectedP0Count.value > 0 &&
    !competitor.value?.analysis_stale &&
    !competitorScanning.value &&
    !competitorAnalyzing.value &&
    !competitorAutoRunning.value &&
    competitorGaps.value.every(
      (gap) => !gap.selected || gap.priority === "P0" || gap.priority === "P1",
    ),
);
const competitorPlatformOptions = [
  { value: "douyin", title: "抖音" },
  { value: "xiaohongshu", title: "小红书" },
  { value: "taobao", title: "淘宝/天猫" },
  { value: "jd", title: "京东" },
];
const sceneImportPlatforms = [
  ...competitorPlatformOptions.filter((item) => item.value !== "taobao"),
  { value: "taobao", title: "淘宝" },
  { value: "tmall", title: "天猫" },
];
function emptySceneImport() {
  return { platform: "jd", source: "", lines: "", busy: false };
}
async function importSceneFeedback() {
  const draft = sceneImport.value;
  const projectId = project.value?.project_id;
  if (!projectId || readOnly.value || currentStep.value !== 5 || draft.busy || sceneGenerating.value || actionLoading.value) return;
  const source = draft.source.trim();
  const lines = [...new Set(draft.lines.split(/\r?\n/).map((line) => line.trim()).filter(Boolean))];
  if (source.length < 2 || source.length > 60 || !lines.length || lines.length > 20 || lines.some((line) => line.length < 4 || line.length > 200))
    return notify("请填 2—60 字的出处和 1—20 条评论，每条 4—200 字", "warning");
  const context = projectContext;
  draft.busy = true;
  try {
    const response = await pharmaTranslatorApi.importUserVoices(projectId, lines.map((text) => ({ text, source, platform: draft.platform })));
    if (!isCurrentProject(projectId, context) || !project.value) return;
    // 仅同步样本及版本，保留尚未提交的优先级、选择和批注。
    const updated = response.data.data;
    project.value = { ...project.value, user_voices_pool: updated.user_voices_pool, workflow: updated.workflow, audit_events: updated.audit_events };
    draft.lines = "";
    notify("已补充原始评论，请重新生成场景", "success");
  } catch (error) {
    if (isCurrentProject(projectId, context)) notify(extractError(error), "error");
  } finally {
    draft.busy = false;
  }
}
function competitorPlatformLabel(platform?: string) {
  if (platform === "tmall") return "天猫";
  return (
    competitorPlatformOptions.find((item) => item.value === platform)?.title ||
    (platform === "ecommerce" ? "电商" : platform === "zhihu" ? "知乎" : platform === "user_import" ? "人工导入" : platform) ||
    "未知平台"
  );
}
function competitorKindLabel(kind?: string) {
  return ({ product: "商品", review: "商品评价", comment: "用户评论", post: "帖子 / 笔记", hot: "热点", page: "页面" } as Record<string, string>)[kind || ""] || kind || "内容";
}
function splitLines(value: string) {
  return value
    .split(/[\r\n,，、]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}
async function loadCompetitorCaps(force = false) {
  if (competitorCaps.value && !force) return;
  if (force) competitorCapsRefreshing.value = true;
  try {
    const response = await pharmaTranslatorApi.competitorCapabilities();
    competitorCaps.value = response.data.data;
    competitorMode.value = "justone";
  } catch {
    competitorCaps.value = null;
  } finally {
    if (force) competitorCapsRefreshing.value = false;
  }
}
async function scanCompetitors(supplement = false, ecommerceOnly = false, retry?: ScanRetry): Promise<boolean> {
  if (
    !project.value ||
    competitorScanning.value ||
    competitorAnalyzing.value ||
    openingProjectId.value ||
    analyzing.value
  )
    return false;
  const projectId = project.value.project_id;
  const context = projectContext;
  competitorScanning.value = true;
  try {
    // 先锁定按钮，避免等待能力配置期间重复发起采集。
    // 用户可能刚在配置页保存密钥，扫描前重新读取服务端状态。
    await loadCompetitorCaps(true);
    if (!isCurrentProject(projectId, context)) return false;
    if (!competitorCaps.value) {
      notify("无法读取 Just API 配置状态，请检查网络后重试", "error");
      return false;
    }
    if (!competitorCaps.value.just_api_configured) {
      notify("请在配置文件的模型配置中保存采集密钥", "error");
      return false;
    }
    competitorMode.value = "justone";
    const platforms = retry ? [retry.platform] : ecommerceOnly ? ["taobao", "jd"] : [...competitorPlatforms.value];
    const lastScan = retry ? project.value.competitor?.scans?.slice(-1)[0] : undefined;
    const keywords = [...new Set(lastScan?.keywords ?? splitLines(competitorKeywords.value))];
    if (!platforms.length || keywords.length > 8) {
      notify(
        !platforms.length ? "请至少选择一个采集平台" : "最多可填写 8 个关键词",
        "warning",
      );
      return false;
    }
    const socialCount = retry?.count ?? Number(competitorSocialCount.value);
    const ecommerceCount = retry?.count ?? Number(competitorEcommerceCount.value);
    const needsSocial = platforms.some((p) => p === "douyin" || p === "xiaohongshu");
    const needsProducts = platforms.some((p) => p === "taobao" || p === "jd");
    if (
      needsSocial &&
      (!Number.isInteger(socialCount) || socialCount < 1 || socialCount > 500)
    ) {
      notify("社交每平台采集数请填写 1 至 500 的整数", "warning");
      return false;
    }
    if (
      needsProducts &&
      (!Number.isInteger(ecommerceCount) || ecommerceCount < 1 || ecommerceCount > 10)
    ) {
      notify("电商每平台竞品数请填写 1 至 10 的整数", "warning");
      return false;
    }
    const urls = splitLines(competitorUrls.value);
    const response = await pharmaTranslatorApi.scanCompetitors(projectId, {
      mode: "justone",
      platforms,
      keywords,
      one_click_supplement: supplement,
      brands: lastScan?.brands ?? splitLines(competitorBrands.value),
      urls,
      per_keyword: Math.min(50, Math.max(1, Number(competitorPerKeyword.value) || 20)),
      social_count: needsSocial ? socialCount : 100,
      ecommerce_count: needsProducts ? ecommerceCount : 10,
    });
    if (context !== projectContext || project.value?.project_id !== projectId) return false;
    const latest = response.data.data.competitor?.scans?.slice(-1)[0];
    if (
      supplement &&
      (!latest ||
        (latest.scan_id &&
          latest.scan_id === project.value.competitor?.scans?.slice(-1)[0]?.scan_id))
    ) {
      notify("未收到新的补采记录，请刷新采集记录核对", "warning");
      return false;
    }
    if (
      latest &&
      !latest.added &&
      !latest.updated &&
      project.value.competitor &&
      project.value.competitor.analyzed_at === response.data.data.competitor?.analyzed_at
    ) {
      // 没有变化时保留尚未确认的切口和优先级。
      const analysis = project.value.competitor.analysis;
      const refreshed = normalizeProject(response.data.data);
      if (refreshed.competitor) refreshed.competitor.analysis = analysis;
      project.value = refreshed;
    } else {
      project.value = normalizeProject(response.data.data);
    }
    if (latest && !latest.added && !latest.updated) {
      notify("未新增或更新样本，已保留原有数据。可调整关键词后重试", "warning");
      return false;
    }
    notify(
      latest
        ? "采集完成，新增 " + latest.added + " 条，更新 " + (latest.updated || 0) + " 件商品"
        : "采集完成",
    );
    return true;
  } catch (error) {
    if (context === projectContext) notify(extractError(error), "error");
    return false;
  } finally {
    if (context === projectContext) competitorScanning.value = false;
  }
}
async function analyzeCompetitors(): Promise<boolean> {
  if (!project.value || readOnly.value || currentStep.value !== 4 ||
      competitorScanning.value || competitorAnalyzing.value) return false;
  if (project.value.competitor?.items && project.value.competitor.items.length < 3) {
    notify("已保存本次采集结果，至少需要 3 条相关样本才能分析。", "warning");
    return false;
  }
  const projectId = project.value.project_id;
  const context = projectContext;
  competitorAnalyzing.value = true;
  try {
    const response = await pharmaTranslatorApi.analyzeCompetitors(projectId, {
      our_price: competitorOurPrice.value.trim() || undefined,
    });
    if (context !== projectContext || project.value?.project_id !== projectId) return false;
    if (response.data.data.competitor?.analysis_preserved) {
      const reason = response.data.data.competitor.retry_errors?.join("、");
      notify((reason || "本次没有可核实的新结果") + "。已保留现有报告和勾选。", "info");
      return false;
    }
    const prior = project.value.competitor;
    const previous = !prior?.analysis_stale && prior?.analysis?.incomplete_groups?.length
      ? prior.analysis : undefined;
    const selectedVoices = new Set(competitorVoiceImports.value);
    const keepSignals = previous && !previous.incomplete_groups?.includes("竞品信号");
    const brands = keepSignals ? competitorRadarBrands.value : null;
    const responses = keepSignals ? competitorSignalResponses.value : null;
    project.value = normalizeProject(response.data.data);
    if (project.value.competitor?.analysis_stale) {
      notify("补采结果已保存，报告尚未更新，请重新分析", "warning");
      return false;
    }
    // 等待项目切换的预填逻辑完成后，恢复用户在同批样本上的未提交选择。
    await nextTick();
    if (!isCurrentProject(projectId, context)) return false;
    prepareGapSelection(competitorGaps.value);
    if (previous) {
      for (const gap of competitorGaps.value) {
        const match = previous.gap_map.find((old) =>
          old.scene === gap.scene && old.item_ids.some((id) => gap.item_ids.includes(id)),
        );
        if (match) {
          gap.selected = match.selected;
          gap.priority = match.priority;
        }
      }
    }
    if (brands && responses) {
      competitorRadarBrands.value = brands;
      competitorSignalResponses.value = responses;
    }
    const knownVoices = new Set(previous?.user_voices.map((v) => v.item_id));
    competitorVoiceImports.value = (competitorAnalysis.value?.user_voices || [])
      .map((v) => v.item_id)
      .filter((id) => !knownVoices.has(id) || selectedVoices.has(id));
    const pending = competitorAnalysis.value?.incomplete_groups?.length;
    if (pending) notify("已保存报告，还有 " + pending + " 项分析未完成，可查看原因并重试。", "info");
    else notify("竞品分析完成，请核对预选的 P0/P1 蓝海切口");
    if (!competitorPreviewId.value && activeStep.value === 4 && isCurrentProject(projectId, context))
      scrollToAnchor(pending ? "competitor-analysis-status" : "competitor-market-group");
    return true;
  } catch (error) {
    if (context === projectContext) notify(extractError(error), "error");
    return false;
  } finally {
    if (context === projectContext) competitorAnalyzing.value = false;
  }
}
async function runCompetitorAutoFlow(supplement = false, ecommerceOnly = false, retry?: ScanRetry) {
  if (
    !project.value ||
    competitorAutoRunning.value ||
    readOnly.value ||
    currentStep.value !== 4
  )
    return;
  const projectId = project.value.project_id;
  const context = projectContext;
  competitorAutoRunning.value = true;
  try {
    const scanned = await scanCompetitors(supplement, ecommerceOnly, retry);
    if (scanned && isCurrentProject(projectId, context)) {
      const analyzed = await analyzeCompetitors();
      if (analyzed && isCurrentProject(projectId, context))
        competitorSupplementPrepared.value = false;
    }
  } finally {
    if (context === projectContext) competitorAutoRunning.value = false;
  }
}
function handleCompetitorScan() {
  if (competitorAutoRunning.value) return;
  if (competitorAutoRun.value) void runCompetitorAutoFlow(!!competitor.value?.items?.length);
  else void scanCompetitors(competitorSupplementPrepared.value);
}
function confirmCompetitor() {
  if (!canConfirmCompetitor.value)
    return notify("请至少勾选一个 P0 先行切口，并为其余已选切口设置优先级", "warning");
  return runAction(
    "confirm_competitor",
    {
      gaps: competitorGaps.value.map((gap) => ({
        gap_id: gap.gap_id,
        selected: gap.selected,
        priority: gap.priority,
      })),
      import_voices: competitorVoiceImports.value,
      radar_brands: competitorRadarBrands.value,
      signal_responses: Object.entries(competitorSignalResponses.value)
        .filter(([, response]) => response.trim())
        .map(([signal_id, response]) => ({
          signal_id,
          response: response.trim(),
        })),
    },
    "竞品地图与蓝海切口已确认，进入场景生成",
  );
}
async function generateSceneCandidates() {
  if (!project.value || readOnly.value || currentStep.value !== 5 || sceneGenerating.value) return;
  if (!scenePrerequisites.value.ready) return notify(scenePrerequisites.value.reason, "warning");
  const projectId = project.value.project_id;
  const context = projectContext;
  const previousSceneDrafts = new Map();
  sceneCandidates.value.forEach((scene) => {
    const draft = { selected: scene.selected, priority: scene.priority, note: scene.note || "" };
    if (scene.scene_id) previousSceneDrafts.set(scene.scene_id, draft);
    previousSceneDrafts.set(scene.title || scene.name || scene.scene_id, draft);
  });
  sceneGenerating.value = true;
  try {
    const response = await pharmaTranslatorApi.generateScenes(projectId);
    if (!isCurrentProject(projectId, context)) return;
    project.value = normalizeProject(response.data.data);
    // 重新生成会清除旧确认凭证，按稳定编号或同名候选保留选择和批注。
    let restoredDraft = false;
    sceneCandidates.value.forEach((scene) => {
      const draft = previousSceneDrafts.get(scene.scene_id) || previousSceneDrafts.get(scene.title || scene.name || scene.scene_id);
      if (!draft || scene.status === "confirmed") return;
      scene.selected = draft.selected;
      scene.priority = draft.priority;
      scene.note = draft.note;
      restoredDraft = true;
    });
    if (!restoredDraft && !sceneCandidates.value.some((scene) => scene.status === "confirmed")) {
      selectRecommendedScenes();
    }
    if (sceneCandidates.value.length) {
      notify(`已生成 ${sceneCandidates.value.length} 个场景候选，请勾选重点场景`, "success");
    } else {
      notify("未找到可关联已验证主治的竞品记录，请核对扫描结果与说明书。", "warning");
    }
    await nextTick();
    scrollToAnchor("scene-step");
  } catch (error) {
    if (isCurrentProject(projectId, context)) notify(extractError(error), "error");
  } finally {
    if (context === projectContext) sceneGenerating.value = false;
  }
}
function selectRecommendedScenes() {
  const ranked = sceneCandidates.value.filter(sceneSelectable).sort(
    (a, b) => (a.priority || "P2").localeCompare(b.priority || "P2") || (b.confidence || 0) - (a.confidence || 0),
  );
  const recommended = new Set(ranked.slice(0, 3).map((scene) => scene.scene_id));
  sceneCandidates.value.forEach((scene) => {
    scene.selected = recommended.has(scene.scene_id);
    if (!scene.priority) scene.priority = recommended.has(scene.scene_id) ? "P0" : "P1";
  });
}
function confirmScenes() {
  if (selectedSceneCount.value < sceneSelectionMin.value || selectedSceneCount.value > sceneSelectionMax.value)
    return notify(sceneSelectionHint.value, "warning");
  if (!sceneSelectionReady.value)
    return notify("已选场景缺少可追溯来源或关联卖点，请重新生成后选择", "warning");
  return runAction(
    "confirm_scenes",
    {
      scenes: sceneCandidates.value.map((scene) => ({
        scene_id: scene.scene_id,
        selected: scene.selected,
        priority: scene.priority,
        note: scene.note || "",
      })),
    },
    "重点场景已确认，进入合规过滤",
  );
}
function confirmKeywords() {
  if (!selectedKeywordCount.value)
    return notify("请至少选择一个关键词", "warning");
  return runAction(
    "confirm_keywords",
    { keywords: project.value?.keywords || [] },
    "关键词与优先级已确认",
  );
}
function confirmEvidence() {
  if (!canConfirmEvidence.value)
    return notify("每个卖点都必须有证据并经医学确认", "warning");
  return runAction(
    "confirm_evidence",
    { claims: claims.value },
    "医学证据已确认，内容工厂已解锁",
  );
}
async function showBatchSummary() {
  selectedChannel.value = "";
  if (!contents.value.length) {
    notify("未生成稿件，请查看合规拦截原因", "warning");
    return;
  }
  const total = contentBatch.value?.total || contents.value.length;
  const ready = channelStats.value.ready;
  notify(`已生成 ${contents.value.length} / ${total} 条，初筛可用 ${ready} 条`,
    ready < total ? "warning" : "success");
  await scrollAfterRender("channel-summary");
}
async function generateContentBatch() {
  if (
    !project.value ||
    readOnly.value ||
    currentStep.value !== 9 ||
    actionLoading.value ||
    batchGenerating.value ||
    batchValidation.value
  ) return;
  const projectId = project.value.project_id;
  const context = projectContext;
  batchGenerating.value = true;
  const previousGeneratedAt = project.value.content_batch?.generated_at || "";
  try {
    const response = await pharmaTranslatorApi.generateContentBatch(projectId, {
      channels: [...batchChannels.value],
      total: Number(batchTotal.value),
    });
    if (context !== projectContext || project.value?.project_id !== projectId)
      return;
    project.value = normalizeProject(response.data.data);
    selectGeneratedComplianceChecklist();
    selectGeneratedTopics();
    await showBatchSummary();
  } catch (error) {
    if (context !== projectContext) return;
    if ((error as AxiosError).response) {
      notify(extractError(error), "error");
      return;
    }
    // 连接中断（Network Error/超时）：后端仍在后台生成，轮询项目取回结果
    notify("连接中断，后台仍在生成，正在等待结果…", "info");
    const deadline = Date.now() + 15 * 60 * 1000;
    while (Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 10000));
      if (context !== projectContext || project.value?.project_id !== projectId)
        return;
      try {
        const latest = await pharmaTranslatorApi.get(projectId);
        if (!isCurrentProject(projectId, context)) return;
        const generatedAt = latest.data.data.content_batch?.generated_at || "";
        if (generatedAt && generatedAt !== previousGeneratedAt) {
          project.value = normalizeProject(latest.data.data);
          selectGeneratedComplianceChecklist();
          selectGeneratedTopics();
          await showBatchSummary();
          return;
        }
      } catch {
        // 后端重启或网络抖动时继续等待
      }
    }
    notify("批量生成未返回结果，请检查模型服务后重试", "error");
  } finally {
    if (context === projectContext) batchGenerating.value = false;
  }
}
async function saveContentTopics() {
  if (!project.value || topicsSaving.value || !topicsEditable.value) return;
  const projectId = project.value.project_id;
  const context = projectContext;
  topicsSaving.value = true;
  try {
    const topics = Object.entries(topicDrafts.value).map(([no, row]) => ({
      no: Number(no),
      selected: row.selected,
      publish_time: row.publish_time.trim(),
    }));
    const response = await pharmaTranslatorApi.updateContentTopics(
      projectId,
      topics,
    );
    if (context !== projectContext || project.value?.project_id !== projectId)
      return;
    project.value = normalizeProject(response.data.data);
    notify(`选题勾选与排期已保存（已选 ${selectedTopicDraftCount.value} 条）`);
    await scrollAfterRender("batch-checklist-section");
  } catch (error) {
    if (context === projectContext) notify(extractError(error), "error");
  } finally {
    if (context === projectContext) topicsSaving.value = false;
  }
}
async function generateContentImages(
  content: PharmaContent,
  indexes?: number[],
) {
  if (!project.value || imageLoading.value || !canRegenerateContentImages.value)
    return;
  if (
    isApproved.value &&
    !window.confirm(
      "重新生成配图将撤销当前市场、合规与终审签字，生成成功后需重新审核。是否继续？",
    )
  )
    return;
  const projectId = project.value.project_id;
  const context = projectContext;
  const wasApproved = isApproved.value;
  imageLoading.value =
    indexes?.length === 1
      ? `${content.content_id}#${indexes[0]}`
      : content.content_id;
  try {
    const response = await pharmaTranslatorApi.generateContentImages(
      projectId,
      {
        content_id: content.content_id,
        ...(indexes?.length ? { indexes } : {}),
      },
    );
    if (context !== projectContext || project.value?.project_id !== projectId)
      return;
    project.value = normalizeProject(response.data.data);
    const updated = project.value.contents?.find(
      (item) => item.content_id === content.content_id,
    );
    selectGeneratedTopics(updated || content);
    const duration = formatDuration(
      latestAuditEvent("generate_content_images")?.duration_ms,
    );
    notify(
      (updated?.image_errors?.length
        ? `配图部分完成：${updated.image_errors.length} 张失败，可单张重试`
        : wasApproved
          ? indexes?.length === 1
            ? `图${indexes[0]} 已重新生成，原审批已撤销，请重新完成市场、合规与终审确认`
            : "配图已重新生成，原审批已撤销，请重新完成市场、合规与终审确认"
          : indexes?.length === 1
            ? `图${indexes[0]} 已生成，请核对图文对应关系`
            : "配图已按正文段落逐张生成，请核对图文对应关系") +
        (duration ? `（AI 用时：${duration}）` : ""),
      updated?.image_errors?.length ? "warning" : "success",
    );
  } catch (error) {
    if (context === projectContext) notify(extractError(error), "error");
  } finally {
    if (context === projectContext) imageLoading.value = "";
  }
}
const allImagesLoading = ref(false);
/** 全项目批量配图：后台全局并发池一次生成全部内容的配图，前端轮询任务状态 */
async function generateAllImages() {
  if (
    !project.value ||
    allImagesLoading.value ||
    !canRegenerateContentImages.value
  )
    return;
  if (
    isApproved.value &&
    !window.confirm(
      "重新生成配图将撤销当前市场、合规与终审签字，生成成功后需重新审核。是否继续？",
    )
  )
    return;
  const projectId = project.value.project_id;
  const context = projectContext;
  const wasApproved = isApproved.value;
  allImagesLoading.value = true;
  notify(
    "已启动全项目批量配图（后台全局并发，全部内容的配图一次生成），可继续浏览页面",
    "info",
  );
  try {
    const response =
      await pharmaTranslatorApi.generateAllContentImages(projectId);
    if (context !== projectContext || project.value?.project_id !== projectId)
      return;
    project.value = normalizeProject(response.data.data);
    const failedCount = (project.value.contents || []).reduce(
      (sum, item) => sum + (item.image_errors?.length || 0),
      0,
    );
    notify(
      failedCount
        ? `全项目配图完成：${failedCount} 张失败，可到对应内容单张重试`
        : wasApproved
          ? "全项目配图已生成，原审批已撤销，请重新完成市场、合规与终审确认"
          : "全项目配图已生成，请核对图文对应关系",
      failedCount ? "warning" : "success",
    );
  } catch (error) {
    if (context === projectContext) notify(extractError(error), "error");
  } finally {
    if (context === projectContext) allImagesLoading.value = false;
  }
}
function channelBlockingRisks(channel: string) {
  return allRisks.value.filter(
    (risk) =>
      ["block", "违规/阻断"].includes(risk.level) &&
      contents.value.find((item) => item.content_id === risk.content_id)
        ?.channel === channel,
  );
}
function blockingReworkComment(channel: string) {
  const lines = channelBlockingRisks(channel)
    .slice(0, 8)
    .map((risk, index) =>
      [
        `${index + 1}. ${risk.message || "违规表述"}`,
        risk.matched_text ? `原文「${risk.matched_text}」` : "",
        risk.suggestion ? `建议：${risk.suggestion}` : "",
      ]
        .filter(Boolean)
        .join("；"),
    );
  return `修复以下 ❌ 违规（红线）项，删除或改写违规表述后重新生成：\n${lines.join("\n")}`.slice(
    0,
    500,
  );
}
function blockingReworkReason(channel: string) {
  return channel === "评论区预埋" ? "comment_redline" : "other";
}
function openRework(channel: string) {
  if (reworkLoading.value)
    return notify(
      `「${reworkLoading.value}」正在返工，请等待完成后再返工其他平台`,
      "warning",
    );
  reworkChannel.value = channel;
  const blocked = channelBlockingRisks(channel).length > 0;
  reworkReason.value = blocked
    ? blockingReworkReason(channel)
    : "tone_mismatch";
  reworkComment.value = blocked ? blockingReworkComment(channel) : "";
  reworkDialog.value = true;
}
function fixChannelViolations(channel: string) {
  if (reworkLoading.value)
    return notify(
      `「${reworkLoading.value}」正在处理，请等待完成后再修复其他平台`,
      "warning",
    );
  if (!channelBlockingRisks(channel).length) return openRework(channel);
  reworkChannel.value = channel;
  reworkReason.value = blockingReworkReason(channel);
  reworkComment.value = blockingReworkComment(channel);
  submitRework();
}
async function requestRework(
  projectId: string,
  channel: string,
  reason: string,
  comment: string,
) {
  const response = await pharmaTranslatorApi.reworkContentChannel(projectId, {
    channel,
    reason,
    comment,
  });
  if (project.value?.project_id === projectId)
    project.value = normalizeProject(response.data.data);
}
async function submitRework() {
  const comment = reworkComment.value.trim();
  if (!project.value || reworkLoading.value || !comment) return;
  const projectId = project.value.project_id;
  const context = projectContext;
  const channel = reworkChannel.value;
  reworkLoading.value = channel;
  // 返工需模型重写整组内容（通常 2-5 分钟），不阻塞弹窗，改为页面内进度提示
  reworkDialog.value = false;
  reworkElapsed.value = 0;
  clearInterval(reworkTimer);
  reworkTimer = setInterval(() => reworkElapsed.value++, 1000);
  notify(`已开始返工「${channel}」，约需 2-5 分钟，可继续浏览页面`, "info");
  try {
    await requestRework(projectId, channel, reworkReason.value, comment);
    if (context !== projectContext || project.value?.project_id !== projectId)
      return;
    batchChecklist.value = [];
    notify(`「${channel}」已返工重写并重新合规自检，请重新双确认`);
  } catch (error) {
    if (context === projectContext) notify(extractError(error), "error");
  } finally {
    clearInterval(reworkTimer);
    if (context === projectContext) reworkLoading.value = "";
  }
}
const FIX_ALL_LABEL = "一键修复所有违规内容";
async function fixAllViolations() {
  if (!project.value || reworkLoading.value) return;
  const projectId = project.value.project_id;
  const context = projectContext;
  reworkLoading.value = FIX_ALL_LABEL;
  reworkElapsed.value = 0;
  clearInterval(reworkTimer);
  reworkTimer = setInterval(() => reworkElapsed.value++, 1000);
  notify(
    "已开始一键修复所有违规内容：先 AI 改写违规片段，仍未清零的平台自动返工重写（后台运行），可继续浏览页面",
    "info",
  );
  const failed: string[] = [];
  try {
    try {
      const response = await pharmaTranslatorApi.autoFixContent(projectId);
      if (context !== projectContext || project.value?.project_id !== projectId)
        return;
      project.value = normalizeProject(response.data.data);
    } catch (error) {
      if (context !== projectContext) return;
      failed.push(`片段改写：${extractError(error)}`);
    }
    const channels = [
      ...new Set(
        allRisks.value
          .filter((risk) => ["block", "违规/阻断"].includes(risk.level))
          .map(
            (risk) =>
              contents.value.find((item) => item.content_id === risk.content_id)
                ?.channel || "",
          )
          .filter(Boolean),
      ),
    ];
    for (const channel of channels) {
      if (context !== projectContext || project.value?.project_id !== projectId)
        return;
      try {
        await requestRework(
          projectId,
          channel,
          blockingReworkReason(channel),
          blockingReworkComment(channel),
        );
      } catch (error) {
        failed.push(`「${channel}」：${extractError(error)}`);
      }
    }
    if (context !== projectContext) return;
    batchChecklist.value = [];
    if (!hasBlockingRisk.value)
      notify(
        "所有 ❌ 违规项已清零；请重新市场确认，再一键批注并点击合规确认",
        failed.length ? "warning" : "success",
      );
    else
      notify(
        `仍有 ❌ 违规项未清零${
          failed.length ? `（${failed.slice(0, 3).join("；")}）` : ""
        }，可再次点击「一键修复所有违规内容」或单独返工对应平台`,
        "warning",
      );
  } finally {
    clearInterval(reworkTimer);
    if (context === projectContext) reworkLoading.value = "";
  }
}
function approve(
  action: "market_confirm" | "compliance_confirm" | "final_approve",
) {
  const messages = {
    market_confirm: "市场确认已记录",
    compliance_confirm: "合规审查记录已签字归档",
    final_approve: "品牌终审已通过，可预览或导出全流程报告",
  };
  if (action === "market_confirm" && contentBatch.value) {
    const missing = batchChecklistOptions.filter(
      (item) => !batchChecklist.value.includes(item.key),
    );
    if (missing.length)
      return notify(
        `请完成确认清单：${missing
          .map((item) => item.text)
          .join("；")}；不符合项请分平台返工`,
        "warning",
      );
    return runAction(
      action,
      { checklist: batchChecklist.value },
      messages[action],
    );
  }
  if (action === "final_approve") {
    const signer = finalSigner.value.trim();
    const title = (finalSignerTitle.value || "").trim();
    if (!/品牌|总监|负责人/.test(title))
      return notify("终审确认人须为品牌总监或业务负责人，不可代签", "warning");
    const missing = finalChecklistOptions.filter(
      (item) => !finalChecklist.value.includes(item.key),
    );
    if (missing.length)
      return notify(
        `请逐项完成终审清单：${missing.map((item) => item.text).join("；")}`,
        "warning",
      );
    if (auditChainGaps.value.length)
      return notify(
        `审计链缺环：${auditChainGaps.value.join("、")}，请返工整体复盘`,
        "warning",
      );
    if (!finalAuthorized.value)
      return notify("终审通过须同时授权发布", "warning");
    return runAction(
      action,
      {
        signer_name: signer,
        signer_title: title,
        checklist: finalChecklist.value,
        duration_minutes: Number(finalDuration.value) || 0,
        business_goal_note: finalGoalNote.value.trim(),
        publish_authorization: {
          authorized: true,
          channels: finalChannels.value,
          start_date: finalStartDate.value,
        },
      },
      messages[action],
    );
  }
  if (action !== "compliance_confirm")
    return runAction(action, {}, messages[action]);
  if (pendingReviewCount.value)
    return notify(
      `仍有 ${pendingReviewCount.value} 条谨慎/替换项未逐条处理`,
      "warning",
    );
  if (!citationCovered.value)
    return notify("请先确认文献引证已覆盖全部合规风险点", "warning");
  const reviews: Record<string, ComplianceReviewDecision> = {};
  for (const risk of reviewableRisks.value) {
    const draft = reviewDrafts.value[risk.risk_id as string];
    if (draft?.decision)
      reviews[risk.risk_id as string] = {
        decision: draft.decision,
        note: draft.note.trim(),
      };
  }
  return runAction(
    "compliance_confirm",
    {
      signer_title: "合规部",
      citation_covered: true,
      duration_minutes: complianceDuration.value || null,
      reviews,
    },
    messages[action],
  );
}
async function loadComplianceKb() {
  if (complianceKb.value) return;
  try {
    const response = await pharmaTranslatorApi.complianceKnowledgeBase();
    complianceKb.value = response.data.data;
  } catch (error) {
    notify(extractError(error), "error");
  }
}
async function selectAllBatchChecklist() {
  batchChecklist.value = batchChecklistOptions.map((item) => item.key);
  await nextTick();
  scrollToAnchor(contents.value.length ? "content-compliance-review" : "content-approvals");
}
async function answerComplianceTicket(ticketId: string) {
  if (
    !project.value ||
    ticketSubmitting.value ||
    openingProjectId.value ||
    analyzing.value
  )
    return;
  const projectId = project.value.project_id;
  const context = projectContext;
  const draft = ticketAnswerDraft(ticketId);
  if (!draft.answer.trim() || !draft.expertName.trim())
    return notify("请填写专家答复和答复专家", "warning");
  ticketSubmitting.value = true;
  try {
    const response = await pharmaTranslatorApi.answerComplianceTicket(
      projectId,
      ticketId,
      { answer: draft.answer.trim(), expertName: draft.expertName.trim() },
    );
    if (!isCurrentProject(projectId, context)) return;
    project.value = normalizeProject(response.data.data);
    delete ticketAnswerDrafts.value[ticketId];
    notify("专家答复已登记");
  } catch (error) {
    if (isCurrentProject(projectId, context)) notify(extractError(error), "error");
  } finally {
    if (context === projectContext) ticketSubmitting.value = false;
  }
}
function reviewDraft(riskId: string) {
  if (!reviewDrafts.value[riskId])
    reviewDrafts.value[riskId] = { decision: null, note: "" };
  return reviewDrafts.value[riskId];
}
function sampleSourceLabel(source?: string) {
  if (source === "scene") return "场景文案";
  if (source === "inventory") return "品牌存量";
  if (source === "competitor") return "竞品样本";
  return source || "—";
}
function riskSourceLabel(source?: string) {
  if (source === "rule") return "规则引擎";
  if (source === "ai") return "模型复核";
  if (source === "ai_search") return "AI 搜索";
  return source || "规则引擎";
}
function filterSampleTitle(contentId?: string) {
  if (!contentId) return "";
  const sample = complianceFilter.value?.samples?.find(
    (item) => item.content_id === contentId,
  );
  if (!sample) return "";
  if (sample.source === "scene") return [sample.scene_no, sample.scene_title, sample.title].filter(Boolean).join(" · ");
  return `${sampleSourceLabel(sample.source)} · ${sample.platform || "—"} · ${
    sample.title || "无标题"
  }`;
}
function filterReviewDraft(riskId: string) {
  if (!filterReviewDrafts.value[riskId])
    filterReviewDrafts.value[riskId] = { decision: null, note: "" };
  return filterReviewDrafts.value[riskId];
}
function adoptAllFilterReviews() {
  for (const risk of filterPendingReviewRisks.value) {
    const draft = filterReviewDraft(risk.risk_id as string);
    if (!draft.decision) draft.decision = "adopt";
    if (risk.level === "caution" && !draft.note.trim())
      draft.note = "已复核，采纳合规建议";
  }
}
function adoptAllComplianceReviews() {
  for (const risk of reviewableRisks.value) {
    const draft = reviewDraft(risk.risk_id as string);
    if (!draft.decision) draft.decision = "adopt";
    if (risk.level === "caution" && !draft.note.trim())
      draft.note = "已复核，采纳合规建议";
  }
  notify("已批量批注全部谨慎/替换项，请核对后填写签字信息并确认");
}
const oneClickApproving = ref(false);
function blockingChannels() {
  return approvalBlockers.value.flatMap((item) => item.channels || []);
}
async function oneClickApprove() {
  if (readOnly.value || oneClickApproving.value || approvalDone("final"))
    return;
  oneClickApproving.value = true;
  try {
    if (!approvalDone("market")) {
      batchChecklist.value = batchChecklistOptions.map((item) => item.key);
      await approve("market_confirm");
      if (!approvalDone("market")) return;
    }
    if (hasBlockingRisk.value) {
      const channels = blockingChannels();
      return notify(
        `存在 ❌ 违规（红线）项，不能一键跳过，请先返工${
          channels.length ? `「${channels.join("」「")}」` : "对应平台"
        }，自检通过后再点一键审批`,
        "warning",
      );
    }
    if (!approvalDone("compliance")) {
      for (const risk of reviewableRisks.value) {
        const draft = reviewDraft(risk.risk_id as string);
        if (!draft.decision) draft.decision = "adopt";
        if (risk.level === "caution" && !draft.note.trim())
          draft.note = "已复核，采纳合规建议";
      }
      citationCovered.value = true;
      if (!complianceDuration.value) complianceDuration.value = 15;
      await approve("compliance_confirm");
      if (!approvalDone("compliance")) return;
    }
    if (auditChainGaps.value.length)
      return notify(
        `审计链缺环：${auditChainGaps.value.join(
          "、",
        )}，请先在对应步骤完成确认`,
        "warning",
      );
    finalChecklist.value = finalChecklistOptions.map((item) => item.key);
    finalAuthorized.value = true;
    if (!finalTitleValid.value) finalSignerTitle.value = "品牌总监";
    if (!(Number(finalDuration.value) > 0)) finalDuration.value = 45;
    if (!finalStartDate.value || finalStartDate.value < todayStr)
      finalStartDate.value = todayStr;
    await approve("final_approve");
  } finally {
    oneClickApproving.value = false;
  }
}
function filterDisposalDraft(disposalId: string) {
  if (!filterDisposalDrafts.value[disposalId])
    filterDisposalDrafts.value[disposalId] = {
      status: null,
      scheduled_date: "",
      note: "",
    };
  return filterDisposalDrafts.value[disposalId];
}
async function runComplianceFilter() {
  if (
    !project.value ||
    filterRunning.value ||
    !canEditFilter.value ||
    openingProjectId.value ||
    analyzing.value
  )
    return;
  const projectId = project.value.project_id;
  const context = projectContext;
  filterRunning.value = true;
  try {
    const kbNames = filterKbIds.value.map(
      (id) => kbOptions.value.find((item) => item.value === id)?.title || id,
    );
    const response = await pharmaTranslatorApi.runComplianceFilter(projectId, {
      kb_ids: filterKbIds.value,
      kb_names: kbNames,
      ai_search: filterAiSearch.value,
      inventory: filterInventoryPayload(),
    });
    if (!isCurrentProject(projectId, context)) return;
    forceFilterInventorySync = true;
    project.value = normalizeProject(response.data.data);
    const hasScenes = project.value.compliance_filter?.samples?.some(row => row.source === "scene");
    if (hasScenes) filterConfirmChecks.value = [];
    else selectComplianceFilterChecks();
    notify("合规过滤结果已更新，请核对场景文案与待复核项");
    const anchor = hasScenes ? "scene-filter-results" : "filter-adopt-all";
    nextTick(() => scrollToAnchor(anchor));
  } catch (error) {
    if (isCurrentProject(projectId, context)) notify(extractError(error), "error");
  } finally {
    if (context === projectContext) filterRunning.value = false;
  }
}
async function confirmComplianceFilter() {
  if (filterRunning.value || !filterScanned.value) return notify("请先完成合规过滤", "warning");
  if (filterInventoryDirty.value)
    return notify("存量内容已修改，请重新运行合规过滤后再确认", "warning");
  if (!sceneFilterResults.value.length) selectComplianceFilterChecks();
  const signer = filterSignerName.value.trim();
  const title = filterSignerTitle.value.trim();
  if (!title.includes("合规"))
    return notify("签字人部门/职务须为合规部，不可代签", "warning");
  if (filterPendingReviewCount.value)
    return notify(
      `仍有 ${filterPendingReviewCount.value} 条谨慎/替换项未逐条复核（谨慎项须填写批注）`,
      "warning",
    );
  const datePattern = /^\d{4}-\d{2}-\d{2}$/;
  const reviews: Record<string, ComplianceReviewDecision> = {};
  for (const risk of filterReviewableRisks.value) {
    const draft = filterReviewDraft(risk.risk_id as string);
    if (draft.decision)
      reviews[risk.risk_id as string] = {
        decision: draft.decision,
        note: draft.note.trim(),
      };
  }
  const disposals: Record<
    string,
    { status: string; scheduled_date: string; note: string }
  > = {};
  for (const disposal of filterDisposals.value) {
    const draft = filterDisposalDraft(disposal.disposal_id);
    if (!draft.status) continue;
    disposals[disposal.disposal_id] = {
      status: draft.status,
      scheduled_date: draft.status === "scheduled" ? draft.scheduled_date : "",
      note: draft.note.trim(),
    };
  }
  const applyDate = filterApplyDate.value.trim();
  if (!datePattern.test(applyDate))
    return notify("请填写广审文号申请排期日期（YYYY-MM-DD）", "warning");
  if (!filterConfirmChecksComplete.value)
    return notify("请逐项勾选人工确认节点的 4 项确认内容", "warning");
  await runAction(
    "confirm_compliance_filter",
    {
      signer_name: signer,
      signer_title: title,
      reviews,
      disposals,
      confirm_checks: filterConfirmChecks.value,
      ad_review_schedule: {
        apply_date: applyDate,
        authority: filterAuthority.value.trim() || "省级药品监督管理部门",
        note: filterAdNote.value.trim(),
      },
    },
    "合规过滤已确认，已进入搜索词排序",
    filterComment.value.trim(),
  );
  if (activeStep.value !== 9) return;
  await nextTick();
  scrollToAnchor(
    document.getElementById("batch-report-top")
      ? "batch-report-top"
      : "approval-step",
  );
}
function ticketAnswerDraft(ticketId: string) {
  if (!ticketAnswerDrafts.value[ticketId])
    ticketAnswerDrafts.value[ticketId] = { answer: "", expertName: "" };
  return ticketAnswerDrafts.value[ticketId];
}
function isReviewableRisk(risk: ComplianceRisk) {
  return ["caution", "replace", "谨慎"].includes(risk.level);
}
function riskLevelLabel(level: ComplianceRisk["level"]) {
  return ["block", "违规/阻断"].includes(level)
    ? "❌ 违规"
    : ["caution", "谨慎"].includes(level)
    ? "⚠️ 谨慎"
    : level === "replace"
    ? "🟢 建议替换"
    : "✅ 合规";
}
function complianceLabelColor(label?: ComplianceLabel) {
  return label === "blocked"
    ? "error"
    : label === "caution"
    ? "warning"
    : "success";
}
function formatDuration(durationMs?: number | null) {
  if (durationMs == null || !Number.isFinite(durationMs) || durationMs < 0) return "";
  if (durationMs < 1000) return `${Math.round(durationMs)} 毫秒`;
  const seconds = durationMs / 1000;
  if (seconds < 60) return `${seconds.toFixed(seconds < 10 ? 1 : 0)} 秒`;
  const minutes = Math.floor(seconds / 60);
  const restSeconds = Math.round(seconds % 60);
  if (minutes < 60)
    return `${minutes} 分钟${restSeconds ? ` ${restSeconds} 秒` : ""}`;
  const hours = Math.floor(minutes / 60);
  const restMinutes = minutes % 60;
  return `${hours} 小时${restMinutes ? ` ${restMinutes} 分钟` : ""}`;
}
function latestAuditEvent(actions: string | string[]) {
  const actionSet = new Set(Array.isArray(actions) ? actions : [actions]);
  return (project.value?.audit_events || []).reduce<PharmaAuditEvent | null>(
    (latest, event) => {
      if (!event.action || !actionSet.has(event.action)) return latest;
      if (!latest) return event;
      const eventTime = event.time ? Date.parse(event.time) : NaN;
      const latestTime = latest.time ? Date.parse(latest.time) : NaN;
      if (Number.isNaN(eventTime)) return latest;
      return Number.isNaN(latestTime) || eventTime >= latestTime ? event : latest;
    },
    null,
  );
}
function completionMeta(
  businessTime: string | null | undefined,
  actions: string | string[],
) {
  const event = latestAuditEvent(actions);
  const time = businessTime || event?.time;
  if (!time) return "";
  const duration = formatDuration(event?.duration_ms);
  return `完成时间：${formatDateTime(time)}${duration ? ` · AI 用时：${duration}` : ""}`;
}
function formatDateTime(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}
function reworkProject() {
  if (!workflowComment.value.trim())
    return notify("返工必须填写批注", "warning");
  return runAction(
    "rework",
    { target_step: reworkTarget.value, reason: finalReworkReason.value },
    `已返工到第 ${reworkTarget.value} 步`,
    workflowComment.value.trim(),
  ).then(() => {
    workflowComment.value = "";
    finalReworkReason.value = "";
  });
}
function terminateProject() {
  if (!workflowComment.value.trim())
    return notify("终止必须填写原因", "warning");
  return runAction(
    "terminate",
    {},
    "项目已终止并归档",
    workflowComment.value.trim(),
  ).then(() => {
    workflowComment.value = "";
  });
}
async function exportKeywords() {
  if (project.value)
    await download(
      pharmaTranslatorApi.exportKeywords(project.value.project_id),
      `${project.value.product_name}_关键词表.csv`,
      "关键词表已导出",
    );
}
async function exportApproval(kind: PharmaApprovalExportKind) {
  if (!project.value) return;
  const names: Record<PharmaApprovalExportKind, [string, string]> = {
    "approval-report.md": [
      "全流程报告.md",
      "飞书文档（全流程报告）已导出，可直接导入飞书",
    ],
    "approval.xlsx": ["审批包.xlsx", "市场部审批 Excel 已导出"],
    "feishu-bitable.xlsx": [
      "多维表格.xlsx",
      "多维表格已导出（含发布状态字段），可导入飞书多维表格",
    ],
    "full-report.json": [
      "全流程报告.json",
      "全流程 JSON 已导出，可对接企业内容管理系统",
    ],
  };
  const [suffix, message] = names[kind];
  await download(
    pharmaTranslatorApi.exportApproval(project.value.project_id, kind),
    `${project.value.product_name}_${suffix}`,
    message,
  );
}
const REPORT_STYLE = `body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;max-width:960px;margin:24px auto;padding:0 24px;color:#222;line-height:1.7;font-size:14px}
h1{font-size:24px;border-bottom:2px solid #5e35b1;padding-bottom:8px}h2{font-size:20px;margin-top:28px;border-bottom:1px solid #ddd;padding-bottom:4px}h3{font-size:16px;margin-top:20px}
table{border-collapse:collapse;width:100%;margin:12px 0;font-size:13px}th,td{border:1px solid #ccc;padding:6px 8px;text-align:left;vertical-align:top}th{background:#f3effa}
blockquote{margin:12px 0;padding:8px 14px;border-left:4px solid #b39ddb;background:#faf8fd;color:#555}code{background:#f4f4f4;padding:1px 4px;border-radius:3px}
img{max-width:100%;max-height:480px;border:1px solid #eee;border-radius:6px;margin:8px 0}a{color:#5e35b1;word-break:break-all}
@media print{body{margin:0;max-width:none}h2{page-break-after:avoid}tr,img{page-break-inside:avoid}}`;
function reportFileBase() {
  return `${project.value?.product_name || "项目"}_全流程报告`;
}
function buildReportHtml() {
  return `<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>${reportFileBase()}</title><style>${REPORT_STYLE}</style></head><body>${
    reportPreview.value.html
  }</body></html>`;
}
function blobToDataUrl(blob: Blob) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}
// 报告中的配图以 content-images/{filename} 相对路径引用，预览/下载/打印前内嵌为 data URL；外链新窗口打开
async function resolveReportAssets(projectId: string, html: string) {
  const doc = new DOMParser().parseFromString(
    `<div>${html}</div>`,
    "text/html",
  );
  const root = doc.body.firstElementChild as HTMLElement;
  root.querySelectorAll("a[href^='http']").forEach((a) => {
    a.setAttribute("target", "_blank");
    a.setAttribute("rel", "noopener noreferrer");
  });
  await Promise.all(
    Array.from(
      root.querySelectorAll<HTMLImageElement>("img[src^='content-images/']"),
    ).map(async (img) => {
      const filename = decodeURIComponent(
        img.getAttribute("src")!.slice("content-images/".length),
      );
      try {
        const res = await pharmaTranslatorApi.contentImage(projectId, filename);
        img.setAttribute("src", await blobToDataUrl(res.data as Blob));
      } catch {
        img.replaceWith(doc.createTextNode(`[配图缺失：${filename}]`));
      }
    }),
  );
  return root.innerHTML;
}
async function openReportPreview() {
  if (!project.value) return;
  const projectId = project.value.project_id;
  reportPreview.value = { show: true, loading: true, markdown: "", html: "" };
  try {
    const res = await pharmaTranslatorApi.exportApproval(
      projectId,
      "approval-report.md",
    );
    const markdown = await (res.data as Blob).text();
    reportPreview.value.markdown = markdown;
    reportPreview.value.html = await resolveReportAssets(
      projectId,
      DOMPurify.sanitize(reportMarkdown.render(markdown)),
    );
  } catch (error) {
    reportPreview.value.show = false;
    notify(extractError(error), "error");
  } finally {
    reportPreview.value.loading = false;
  }
}
function downloadReport(kind: "md" | "html") {
  if (!reportPreview.value.markdown) return;
  const blob =
    kind === "md"
      ? new Blob([reportPreview.value.markdown], {
          type: "text/markdown;charset=utf-8",
        })
      : new Blob([buildReportHtml()], { type: "text/html;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${reportFileBase()}.${kind}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  notify(
    kind === "md"
      ? "报告已下载（Markdown）"
      : "报告已下载（HTML，可直接用浏览器打开）",
  );
}
function printReport() {
  if (!reportPreview.value.html) return;
  const frame = document.createElement("iframe");
  frame.style.cssText =
    "position:fixed;right:0;bottom:0;width:0;height:0;border:0";
  document.body.appendChild(frame);
  const doc = frame.contentWindow?.document;
  if (!doc || !frame.contentWindow) {
    frame.remove();
    return;
  }
  doc.open();
  doc.write(buildReportHtml());
  doc.close();
  setTimeout(() => {
    frame.contentWindow?.focus();
    frame.contentWindow?.print();
    setTimeout(() => frame.remove(), 1000);
  }, 300);
}
async function loadSkuReuse(projectId?: string) {
  skuReuse.value = null;
  if (!projectId) return;
  try {
    const response = await pharmaTranslatorApi.skuReuse(projectId);
    if (project.value?.project_id === projectId)
      skuReuse.value = response.data.data;
  } catch {
    skuReuse.value = null;
  }
}
async function download(
  request: ReturnType<typeof pharmaTranslatorApi.exportKeywords>,
  filename: string,
  message: string,
) {
  exporting.value = true;
  try {
    const response = await request;
    const url = URL.createObjectURL(response.data as Blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(url);
    notify(message);
  } catch (error) {
    notify(extractError(error), "error");
  } finally {
    exporting.value = false;
  }
}

function selectRecommended() {
  project.value?.keywords.forEach((keyword) => {
    keyword.selected = keyword.confidence >= 0.7;
  });
}
function clearKeywordSelection() {
  project.value?.keywords.forEach((keyword) => {
    keyword.selected = false;
  });
}
function dimensionKey(item: PharmaDimension) {
  return item.dimension_id || item.dimension_code || item.code || "unknown";
}
function claimText(claim: PharmaClaim) {
  return claim.text || claim.claim_text || "未命名卖点";
}
function approvalDone(type: "market" | "medical" | "compliance" | "final") {
  return Boolean(project.value?.approvals?.[type]);
}
function contentRisks(contentId: string) {
  return allRisks.value.filter((risk) => risk.content_id === contentId);
}
function evidenceLabel(level: PharmaClaim["evidence_level"]) {
  return (
    { strong: "🟢 强证据", weak: "🟡 弱证据", none: "🔴 无证据" } as const
  )[level];
}
function claimTypeIcon(type?: string) {
  return (
    (
      {
        ingredients: "🧪",
        efficacy: "🎯",
        audience: "👥",
        endorsement: "📄",
      } as Record<string, string>
    )[type || ""] || ""
  );
}
function evidenceColor(level: PharmaClaim["evidence_level"]) {
  return level === "strong"
    ? "success"
    : level === "weak"
    ? "warning"
    : "error";
}
function riskClass(level: ComplianceRisk["level"]) {
  return ["block", "违规/阻断"].includes(level)
    ? "risk-block"
    : ["caution", "谨慎"].includes(level)
    ? "risk-caution"
    : level === "replace"
    ? "risk-replace"
    : "risk-pass";
}
function keywordSourceLabel(source: string) {
  return (
    (
      {
        platform_observed: "平台真实观测",
        enterprise_history: "企业历史数据",
        model_suggested: "模型建议（无真实搜索量）",
        document_extracted: "说明书抽取",
        manual_input: "人工输入",
        manual_review: "人工校对",
        manual: "人工添加",
      } as Record<string, string>
    )[source] || source
  );
}
function confidenceColor(value: number) {
  return value >= 0.9 ? "success" : value >= 0.7 ? "warning" : "error";
}
function confidenceClass(value: number) {
  return value >= 0.9 ? "high" : value >= 0.7 ? "medium" : "low";
}
function confidenceText(value: number, source: string) {
  return source ? `${Math.round(value * 100)}%` : "无证据";
}
function providerLabel(provider: string) {
  return (
    (
      {
        manual_review_text: "人工校对文本",
        pdf_text_layer: "PDF 文本层",
        remote_provider: "外部 OCR Provider",
        rapidocr_local: "本地 RapidOCR",
        tesseract: "Tesseract OCR",
      } as Record<string, string>
    )[provider] || provider
  );
}
// 页面不展示后端调用的模型名称（如 kimweixin/kimi-k3.1-pro）：
// 模型标签以全角/半角括号嵌入在 notice/comment/通知里，内容为纯 ASCII
// （provider_id、provider_type、模型 id），可能嵌套，逐层剥离；含中文的括号保留。
function maskModelLabel(text?: string | null): string {
  if (!text) return "";
  let result = String(text);
  const pattern = /[（(][^一-鿿（）()]*[）)]/g;
  for (let i = 0; i < 3; i += 1) {
    const next = result.replace(pattern, (match) => {
      const inner = match.slice(1, -1).trim();
      return /[/_\-.]/.test(inner) || inner.length > 4 ? "" : match;
    });
    if (next === result) break;
    result = next;
  }
  return result.replace(/ {2,}/g, " ").trim();
}
function historyStatusLabel(item: PharmaProjectSummary) {
  const status = (item.workflow_status || item.status).toLowerCase();
  return status.includes("terminat")
    ? "已终止"
    : status.includes("approved")
    ? "已终审"
    : "进行中";
}
function historyStatusColor(item: PharmaProjectSummary) {
  const label = historyStatusLabel(item);
  return label === "已终止"
    ? "error"
    : label === "已终审"
    ? "success"
    : "warning";
}
function formatBytes(bytes: number) {
  return bytes < 1024 * 1024
    ? `${(bytes / 1024).toFixed(1)} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
</script>

<style scoped>
.approval-blocker-alert {
  color: #3e2723 !important;
  font-size: 14px;
  line-height: 1.7;
}
.approval-blocker-alert :deep(.v-alert__prepend .v-icon) {
  color: #ef6c00;
}
.approval-blocker-alert b {
  color: #bf360c;
}
.approval-blockers {
  margin: 4px 0 0;
  padding-left: 20px;
}
.approval-blockers li {
  margin: 2px 0;
  color: #3e2723;
}
.approval-blockers :deep(.v-btn.text-warning) {
  color: #e65100 !important;
  font-weight: 600;
}
.report-preview-body {
  font-size: 14px;
  line-height: 1.7;
  color: #222;
  overflow-x: auto;
}
.report-preview-body :deep(h1) {
  font-size: 22px;
  border-bottom: 2px solid #5e35b1;
  padding-bottom: 6px;
  margin: 8px 0 12px;
}
.report-preview-body :deep(h2) {
  font-size: 18px;
  border-bottom: 1px solid #ddd;
  padding-bottom: 4px;
  margin: 24px 0 10px;
}
.report-preview-body :deep(h3) {
  font-size: 15px;
  margin: 18px 0 8px;
}
.report-preview-body :deep(p),
.report-preview-body :deep(ul),
.report-preview-body :deep(ol) {
  margin: 6px 0;
}
.report-preview-body :deep(ul),
.report-preview-body :deep(ol) {
  padding-left: 22px;
}
.report-preview-body :deep(table) {
  border-collapse: collapse;
  width: 100%;
  margin: 10px 0;
  font-size: 13px;
}
.report-preview-body :deep(th),
.report-preview-body :deep(td) {
  border: 1px solid #ccc;
  padding: 6px 8px;
  text-align: left;
  vertical-align: top;
}
.report-preview-body :deep(th) {
  background: #f3effa;
}
.report-preview-body :deep(blockquote) {
  margin: 10px 0;
  padding: 8px 14px;
  border-left: 4px solid #b39ddb;
  background: #faf8fd;
  color: #555;
}
.pharma-page {
  --pharma-primary: #2a52be;
  --pharma-primary-deep: #13285f;
  --pharma-teal: #0f9b8e;
  --pharma-ink: #142038;
  --pharma-muted: #66718b;
  --pharma-border: #e2e7f0;
  --pharma-soft: #f5f7fb;
  --shadow-1: none;
  --shadow-2: none;
  --shadow-3: none;
  --shadow-4: none;
  position: relative;
  max-width: 1500px;
  margin: 0 auto;
  padding: 24px 24px 64px;
  color: var(--pharma-ink);
  isolation: isolate;
}
/* L0 背景层：柔光 + 细网格 */
.pharma-page::before {
  content: "";
  position: absolute;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  background: radial-gradient(
      900px 420px at 15% 0%,
      rgba(42, 82, 190, 0.08),
      transparent 70%
    ),
    radial-gradient(
      700px 380px at 95% 30%,
      rgba(15, 155, 142, 0.06),
      transparent 70%
    ),
    linear-gradient(rgba(42, 82, 190, 0.035) 1px, transparent 1px) 0 0 / 32px
      32px,
    linear-gradient(90deg, rgba(42, 82, 190, 0.035) 1px, transparent 1px) 0 0 /
      32px 32px;
  mask-image: linear-gradient(to bottom, #000 0, #000 900px, transparent 1400px);
}

/* ===== L4 主视觉 Hero ===== */
.hero-panel {
  position: relative;
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  gap: 32px;
  padding: 40px 44px 60px;
  overflow: hidden;
  border-radius: 16px 16px 0 0;
  color: white;
  background: radial-gradient(
      120% 140% at 100% 0%,
      rgba(64, 196, 220, 0.32),
      transparent 45%
    ),
    radial-gradient(80% 120% at 0% 100%, rgba(15, 155, 142, 0.28), transparent 50%),
    linear-gradient(135deg, #0e1f4d 0%, #1a3a8f 48%, #2a52be 100%);
  box-shadow: none;
  animation: pharma-rise 0.6s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
.hero-panel::after {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(rgba(255, 255, 255, 0.05) 1px, transparent 1px) 0
      0 / 28px 28px,
    linear-gradient(90deg, rgba(255, 255, 255, 0.05) 1px, transparent 1px) 0 0 /
      28px 28px;
  mask-image: radial-gradient(70% 90% at 70% 30%, #000, transparent 75%);
}
.hero-decor {
  position: absolute;
  inset: 0;
  pointer-events: none;
}
.hero-orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(2px);
}
.hero-orb--a {
  top: -120px;
  right: 220px;
  width: 300px;
  height: 300px;
  background: radial-gradient(
    circle at 35% 35%,
    rgba(255, 255, 255, 0.18),
    rgba(255, 255, 255, 0) 65%
  );
}
.hero-orb--b {
  bottom: -160px;
  left: 30%;
  width: 360px;
  height: 360px;
  background: radial-gradient(
    circle,
    rgba(64, 196, 220, 0.22),
    rgba(64, 196, 220, 0) 65%
  );
}
.hero-molecule {
  position: absolute;
  top: 50%;
  right: 300px;
  width: 260px;
  height: 260px;
  color: rgba(255, 255, 255, 0.13);
  transform: translateY(-50%) rotate(-8deg);
  animation: pharma-float 14s ease-in-out infinite;
}
.hero-main,
.hero-state {
  position: relative;
  z-index: 1;
}
.hero-main {
  min-width: 0;
  max-width: 820px;
}
.hero-eyebrow {
  display: inline-flex;
  gap: 8px;
  align-items: center;
  padding: 0 0 7px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.28);
  background: transparent;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.04em;
  backdrop-filter: blur(6px);
}
.hero-panel h1 {
  margin: 18px 0 12px;
  font-size: clamp(28px, 3.2vw, 44px);
  font-weight: 800;
  line-height: 1.15;
  letter-spacing: -0.03em;
  text-shadow: 0 2px 18px rgba(4, 14, 44, 0.35);
}
.hero-panel h1 em {
  margin: 0 6px;
  color: #6fe3d4;
  font-style: normal;
}
.hero-panel p {
  max-width: 760px;
  margin: 0;
  color: rgba(255, 255, 255, 0.78);
  font-size: 14.5px;
  line-height: 1.85;
}
.hero-pillars {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin: 24px 0 0;
  padding: 0;
  list-style: none;
}
.hero-pillars li {
  display: inline-flex;
  gap: 7px;
  align-items: center;
  padding: 6px 14px 6px 0;
  color: rgba(255, 255, 255, 0.92);
  background: transparent;
  font-size: 12.5px;
  font-weight: 600;
}
.hero-pillars li :deep(.v-icon) {
  color: #6fe3d4;
}
.hero-state {
  display: flex;
  min-width: 280px;
  max-width: 320px;
  flex-direction: column;
  padding: 8px 0 8px 28px;
  border-left: 1px solid rgba(255, 255, 255, 0.24);
  background: transparent;
  box-shadow: none;
  animation: pharma-rise 0.7s 0.12s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
.hero-state-label {
  align-self: flex-start;
  padding: 0 0 5px;
  border-bottom: 1px solid rgba(111, 227, 212, 0.5);
  color: #bff3ec;
  background: transparent;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
}
.hero-state strong {
  display: block;
  margin: 14px 0 4px;
  font-size: 17px;
  font-weight: 700;
}
.hero-state-step {
  display: flex;
  align-items: baseline;
  gap: 6px;
  margin-top: auto;
  padding-top: 10px;
}
.hero-state-step b {
  font-size: 54px;
  font-weight: 800;
  line-height: 1;
  letter-spacing: -0.04em;
  font-variant-numeric: tabular-nums;
  background: linear-gradient(180deg, #ffffff, #9fd8ff);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.hero-state-step span {
  color: rgba(255, 255, 255, 0.55);
  font-size: 16px;
  font-weight: 700;
}
.hero-progress {
  height: 6px;
  margin: 14px 0 10px;
  overflow: hidden;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.14);
}
.hero-progress i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #6fe3d4, #9fd8ff);
  box-shadow: 0 0 12px rgba(111, 227, 212, 0.7);
  transition: width 0.5s ease;
}
.hero-state small {
  display: block;
  color: rgba(255, 255, 255, 0.7);
  font-size: 12px;
}

/* ===== 步骤导航：作为报告目录接续 Hero ===== */
.workflow-strip {
  position: relative;
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 0;
  margin: 0 0 34px;
  padding: 14px 0 16px;
  border-bottom: 1px solid var(--pharma-border);
  background: transparent;
  animation: pharma-rise 0.6s 0.18s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
/* 保留 Vuetify 对原生输入框和占位文字的显隐控制，避免与标签、选中项重叠。 */
.step-view-only :deep(.v-input--disabled),
.step-view-only :deep(.v-field--disabled) {
  --v-disabled-opacity: 1;
}
.step-view-only
  :deep(:is(.v-field, .v-selection-control, textarea, input):not([data-view-allowed], [data-view-allowed] *)) {
  cursor: not-allowed;
}
.step-view-only
  :deep(
    .v-btn:not(
        .v-expansion-panel-title,
        .v-expansion-panel-title *,
        .v-tab,
        .collection-filters .v-btn-toggle *,
        .v-pagination[data-view-allowed] *,
        [data-view-allowed]
      )
  ) {
  cursor: not-allowed;
  opacity: 0.6;
}
.workflow-step {
  position: relative;
  display: flex;
  min-width: 0;
  gap: 10px;
  align-items: center;
  padding: 11px 12px;
  border: 0;
  border-right: 1px solid var(--pharma-border);
  border-radius: 0;
  color: var(--pharma-muted);
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: color 0.2s ease, background 0.2s ease;
}
.workflow-step:last-child {
  border-right: 0;
}
.workflow-step:not(:disabled):not(.active):hover {
  background: rgba(42, 82, 190, 0.035);
}
.workflow-step:disabled {
  cursor: not-allowed;
}
.workflow-step > span {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: none;
  border: 1px solid var(--pharma-border);
  border-radius: 10px;
  background: rgb(var(--v-theme-surface));
  font-size: 12px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.workflow-step strong,
.workflow-step small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.workflow-step strong {
  color: var(--pharma-ink);
  font-size: 12.5px;
}
.workflow-step small {
  margin-top: 2px;
  font-size: 10.5px;
}
.workflow-step.done > span {
  border-color: transparent;
  color: var(--pharma-teal);
  background: rgba(15, 155, 142, 0.12);
}
.workflow-step.active {
  color: var(--pharma-primary);
  background: rgba(42, 82, 190, 0.055);
  box-shadow: inset 0 -2px 0 var(--pharma-primary);
}
.workflow-step.active > span {
  border-color: var(--pharma-primary);
  color: var(--pharma-primary);
  background: transparent;
  box-shadow: none;
}
.workflow-step.locked {
  opacity: 0.5;
}

/* ===== 工作区：连续报告双栏 ===== */
.workspace-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(360px, 0.65fr);
  gap: 0;
  border-bottom: 1px solid var(--pharma-border);
  animation: pharma-rise 0.6s 0.26s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
.surface-card {
  position: relative;
  padding: 10px 30px 38px;
  border: 0;
  border-radius: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
}
.surface-card + .surface-card {
  border-left: 1px solid var(--pharma-border);
}
.result-scroll-controls {
  position: fixed;
  right: 12px;
  bottom: max(16px, env(safe-area-inset-bottom));
  z-index: 20;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.section-heading,
.step-intro,
.result-toolbar {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.section-heading {
  margin-bottom: 22px;
  padding-bottom: 18px;
  border-bottom: 1px solid var(--pharma-border);
}
.section-heading--compact {
  align-items: center;
  margin-bottom: 16px;
}
.section-kicker {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
  color: var(--pharma-primary);
  font-size: 10.5px;
  font-weight: 900;
  letter-spacing: 0.16em;
}
.section-kicker::before {
  content: "";
  width: 14px;
  height: 2px;
  border-radius: 2px;
  background: currentColor;
}
.section-heading h2,
.result-toolbar h2,
.step-intro h3 {
  margin: 0;
  color: var(--pharma-ink);
  font-weight: 800;
  letter-spacing: -0.02em;
}
.section-heading h2,
.result-toolbar h2 {
  font-size: 22px;
}
.step-intro h3 {
  font-size: 18px;
}
.section-heading p,
.result-toolbar p,
.step-intro p {
  margin: 6px 0 0;
  color: var(--pharma-muted);
  font-size: 13px;
  line-height: 1.7;
}
.form-grid {
  display: grid;
  grid-template-columns: 1.3fr 0.7fr;
  gap: 14px;
}
/* L1 内嵌凹槽 */
.drop-zone {
  display: flex;
  min-height: 168px;
  margin-top: 18px;
  padding: 26px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: 1.5px dashed #c3cce0;
  border-radius: 18px;
  background: radial-gradient(
      120% 100% at 50% 0%,
      rgba(42, 82, 190, 0.05),
      transparent 60%
    ),
    var(--pharma-soft);
  box-shadow: inset 0 2px 6px rgba(20, 32, 56, 0.04);
  cursor: pointer;
  transition: 0.25s ease;
}
.drop-zone:hover,
.drop-zone--active {
  border-color: var(--pharma-primary);
  background: #f0f4ff;
  box-shadow: inset 0 0 0 4px rgba(42, 82, 190, 0.06);
}
.drop-zone--filled {
  border-style: solid;
  border-color: rgba(15, 155, 142, 0.45);
  background: #f2fbf9;
}
.drop-icon {
  display: grid;
  place-items: center;
  width: 60px;
  height: 60px;
  margin-bottom: 8px;
  border-radius: 18px;
  color: white;
  background: linear-gradient(135deg, #2a52be, #1a3a8f);
  box-shadow: 0 12px 24px -10px rgba(42, 82, 190, 0.7),
    inset 0 1px 0 rgba(255, 255, 255, 0.25);
  transition: transform 0.25s ease;
}
.drop-zone:hover .drop-icon {
  transform: translateY(-3px);
}
.drop-zone span {
  color: var(--pharma-muted);
  font-size: 12px;
}
.upload-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  margin-top: 22px;
  padding-top: 18px;
  border-top: 1px dashed var(--pharma-border);
}
.privacy-note {
  display: flex;
  gap: 7px;
  align-items: center;
  color: var(--pharma-muted);
  font-size: 12px;
}
.preview-card {
  display: flex;
  min-height: 520px;
  flex-direction: column;
}
.preview-stage {
  display: grid;
  min-height: 395px;
  flex: 1;
  place-items: center;
  overflow: hidden;
  border: 1px solid var(--pharma-border);
  border-radius: 16px;
  background: linear-gradient(rgba(42, 82, 190, 0.04) 1px, transparent 1px) 0 0 /
      20px 20px,
    linear-gradient(90deg, rgba(42, 82, 190, 0.04) 1px, transparent 1px) 0 0 /
      20px 20px,
    #f3f5f9;
  box-shadow: inset 0 2px 10px rgba(20, 32, 56, 0.06);
}
.preview-stage iframe,
.preview-stage img {
  width: 100%;
  height: 100%;
  min-height: 395px;
  border: 0;
  object-fit: contain;
}
.preview-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: #8d96aa;
  text-align: center;
}
.preview-empty span {
  max-width: 260px;
  font-size: 12px;
}
.quality-warnings,
.quality-ok {
  margin-top: 14px;
  padding: 12px 14px;
  border-radius: 12px;
  font-size: 12px;
}
.quality-warnings {
  border-left: 3px solid #e0a526;
  color: #8a6412;
  background: #fff8e8;
}
.quality-warnings div,
.quality-ok {
  display: flex;
  align-items: center;
  gap: 7px;
}
.quality-ok {
  border-left: 3px solid var(--pharma-teal);
  color: #12715f;
  background: #ecf8f5;
}

/* ===== 结果 / 历史：同一报告流中的章节 ===== */
.result-section,
.history-section {
  position: relative;
  margin-top: 0;
  padding: 42px 30px;
  border: 0;
  border-bottom: 1px solid var(--pharma-border);
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.result-section {
  scroll-margin-top: var(--v-layout-top, 0px);
  animation: pharma-rise 0.6s 0.34s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
.result-toolbar {
  align-items: center;
  margin: 0;
  padding: 0 0 24px;
  border-bottom: 1px solid var(--pharma-border);
  border-radius: 0;
  background: transparent;
}
.result-step-nav {
  display: flex;
  align-items: stretch;
  gap: 8px;
  margin: 0 0 20px;
  padding: 10px 0;
  border-bottom: 1px solid var(--pharma-border);
}
.result-step-nav-items {
  display: flex;
  min-width: 0;
  flex: 1;
  gap: 4px;
  overflow-x: auto;
}
.result-step-nav-item {
  display: flex;
  min-width: 0;
  flex: 1 0 auto;
  gap: 6px;
  align-items: center;
  justify-content: center;
  padding: 6px 10px;
  border: 0;
  border-radius: 8px;
  color: var(--pharma-muted);
  background: transparent;
  font-size: 12px;
  white-space: nowrap;
  cursor: pointer;
}
.result-step-nav-item:not(:disabled):not(.active):hover {
  background: rgba(42, 82, 190, 0.05);
}
.result-step-nav-item:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}
.result-step-nav-no {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  flex: none;
  border: 1px solid var(--pharma-border);
  border-radius: 6px;
  font-size: 11px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.result-step-nav-item.done .result-step-nav-no {
  border-color: transparent;
  color: var(--pharma-teal);
  background: rgba(15, 155, 142, 0.12);
}
.result-step-nav-item.active {
  color: var(--pharma-primary);
  background: rgba(42, 82, 190, 0.08);
  font-weight: 700;
}
.result-step-nav-item.active .result-step-nav-no {
  border-color: var(--pharma-primary);
  color: var(--pharma-primary);
}
.result-step-nav-arrow {
  display: flex;
  flex: none;
  gap: 2px;
  align-items: center;
  padding: 6px 12px;
  border: 1px solid var(--pharma-border);
  border-radius: 8px;
  color: var(--pharma-primary);
  background: transparent;
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}
.result-step-nav-arrow:not(:disabled):hover {
  background: rgba(42, 82, 190, 0.06);
}
.result-step-nav-arrow:disabled {
  color: var(--pharma-muted);
  cursor: not-allowed;
  opacity: 0.5;
}
.result-toolbar-step {
  display: flex;
  width: 64px;
  min-height: 64px;
  flex: none;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  border-right: 1px solid var(--pharma-border);
  color: var(--pharma-primary);
  background: transparent;
  box-shadow: none;
}
.result-toolbar-step small {
  font-size: 9.5px;
  font-weight: 800;
  letter-spacing: 0.2em;
  opacity: 0.7;
}
.result-toolbar-step b {
  font-size: 28px;
  font-weight: 800;
  line-height: 1.05;
  font-variant-numeric: tabular-nums;
}
.result-toolbar-main {
  min-width: 0;
  flex: 1;
}
.result-stats {
  display: flex;
  gap: 0;
}
.result-stats div {
  min-width: 112px;
  padding: 8px 16px;
  border-left: 1px solid var(--pharma-border);
  background: transparent;
  box-shadow: none;
  text-align: center;
}
.result-stats strong,
.result-stats span {
  display: block;
}
.result-stats strong {
  color: var(--pharma-primary);
  font-size: 22px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.result-stats span {
  color: var(--pharma-muted);
  font-size: 11px;
}
.status-alert {
  margin-top: 20px;
}
.step-panel {
  padding-top: 28px;
  animation: pharma-fade 0.35s ease both;
}
.step-intro {
  align-items: center;
  margin-bottom: 28px;
  padding: 0 0 18px 18px;
  border: 0;
  border-left: 3px solid var(--pharma-primary);
  border-bottom: 1px solid var(--pharma-border);
  border-radius: 0;
  background: transparent;
}
@keyframes pharma-rise {
  from {
    opacity: 0;
    transform: translateY(14px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@keyframes pharma-fade {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@keyframes pharma-float {
  0%,
  100% {
    transform: translateY(-50%) rotate(-8deg);
  }
  50% {
    transform: translateY(-54%) rotate(-3deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .hero-panel,
  .hero-state,
  .hero-molecule,
  .workflow-strip,
  .workspace-grid,
  .result-section,
  .step-panel {
    animation: none;
  }
}
.field-group + .field-group {
  margin-top: 28px;
}
.field-group--single .field-card-grid {
  grid-template-columns: minmax(0, 1fr);
}
.user-notes-panel {
  margin-top: 24px;
  padding: 16px;
  border: 1px dashed rgba(99, 102, 241, 0.4);
  border-radius: 10px;
  background: rgba(99, 102, 241, 0.04);
}
.user-notes-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin: 12px 0;
}
.user-note-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border-radius: 8px;
  background: #fff;
  border: 1px solid rgba(99, 102, 241, 0.2);
}
.field-group-title {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}
.field-group-title strong,
.field-group-title small {
  display: block;
}
.field-group-title small {
  margin-top: 2px;
  color: var(--pharma-muted);
  font-size: 11px;
}
.field-card-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  align-items: start;
}
.field-card,
.claim-card,
.content-card {
  padding: 16px;
  border: 1px solid var(--pharma-border);
  border-radius: 14px;
  background: #fbfcfe;
}
.field-card-head,
.claim-card header,
.content-card header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.field-card-head > div {
  display: flex;
  align-items: center;
  gap: 7px;
}
.evidence-line {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 10px;
  margin-top: 9px;
  color: var(--pharma-muted);
  font-size: 11px;
}
.evidence-line span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.evidence-line span:first-child {
  color: #485675;
}
.step-actions {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 12px;
  margin-top: 22px;
  padding-top: 18px;
  border-top: 1px solid var(--pharma-border);
}
.step-actions.split {
  justify-content: space-between;
}
.ui-hidden {
  display: none !important;
}
.channel-category-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 6px 0;
}
.channels-panel .evidence-line {
  margin-top: 6px;
  font-size: 13px;
  color: var(--pharma-ink);
  overflow-wrap: anywhere;
}
.channels-panel .evidence-line span {
  white-space: normal;
}
.channels-panel .evidence-line small {
  display: block;
  color: var(--pharma-muted);
}
.channel-upload-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-top: 12px;
}
.channel-upload-row :deep(.v-input) {
  flex: 1 1 250px;
}
.channel-upload-row .v-btn {
  flex: 0 0 auto;
}
.gap-preview {
  border-radius: 12px;
  padding: 16px;
  border: 1px solid var(--pharma-border);
  background: #fff;
  overflow-wrap: anywhere;
}
.gap-preview p {
  margin: 6px 0;
}
.gap-preview summary {
  cursor: pointer;
}
.competitor-form {
  display: grid;
  gap: 12px;
  margin-bottom: 14px;
}
.competitor-count-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(220px, 1fr));
  gap: 14px;
}
.competitor-report-head h4 {
  font-size: 1.15rem;
  margin-bottom: 6px;
}
/* 竞品报告层级：L1 报告头 > L2 分组 > L3 板块卡片 > L4 条目 */
.competitor-step-panel {
  --report-ink: #17213b;
  --report-muted: #64708a;
  --report-line: #dce3f0;
  padding: 0 0 4px;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.competitor-step-panel > .step-intro {
  margin: 0 0 28px;
  padding: 0 0 18px 18px;
  border: 0;
  border-left: 3px solid var(--pharma-primary);
  border-bottom: 1px solid var(--report-line);
  border-radius: 0;
  background: transparent;
  color: var(--report-ink);
}
.competitor-step-panel > .step-intro h3 {
  color: var(--report-ink);
  font-size: 22px;
}
.competitor-step-panel > .step-intro p {
  max-width: 820px;
  color: var(--report-muted);
  line-height: 1.75;
}
.competitor-step-panel > .step-intro .v-chip {
  color: var(--pharma-primary) !important;
  background: rgba(42, 82, 190, 0.07) !important;
  border: 0;
}
.competitor-report-head {
  position: relative;
  overflow: hidden;
  margin: 12px 0 22px;
  padding: 24px 26px;
  border-radius: 18px;
  background: linear-gradient(135deg, #17213b, #263d74 70%, #3159c8);
  border: 1px solid rgba(49, 89, 200, 0.24);
  box-shadow: 0 14px 34px rgba(31, 49, 92, 0.18);
  color: #fff;
}
.competitor-report-head::after {
  position: absolute;
  right: -45px;
  top: -70px;
  width: 210px;
  height: 210px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  border-radius: 50%;
  content: "";
}
.competitor-report-kicker {
  position: relative;
  z-index: 1;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.16em;
  color: #8fb0ff;
  margin-bottom: 5px;
}
.competitor-report-head h3 {
  position: relative;
  z-index: 1;
  font-size: 1.55rem;
  font-weight: 800;
  line-height: 1.4;
  margin: 0 0 10px;
  color: #fff;
}
.competitor-report-date {
  margin-left: 10px;
  font-size: 0.8rem;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.66);
}
.competitor-report-head .competitor-report-source {
  position: relative;
  z-index: 1;
  border: none;
  padding: 0;
  margin: 0 0 3px;
  font-size: 13px;
  line-height: 1.7;
  color: rgba(255, 255, 255, 0.78);
}
.competitor-report-meta {
  position: relative;
  z-index: 1;
  margin: 0;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.55);
}
.competitor-group {
  position: relative;
  display: flex;
  align-items: center;
  gap: 11px;
  margin: 34px 0 16px;
  padding: 0 0 11px 4px;
  border-bottom: 1px solid #dce3f0;
}
.competitor-group::after {
  position: absolute;
  bottom: -1px;
  left: 4px;
  width: 92px;
  height: 3px;
  border-radius: 3px;
  background: #3159c8;
  content: "";
}
.competitor-group-no {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: #17213b;
  box-shadow: 0 5px 12px rgba(23, 33, 59, 0.18);
  color: #fff;
  font-weight: 800;
  font-size: 13px;
}
.competitor-group-title {
  color: var(--report-ink);
  font-size: 1.15rem;
  font-weight: 800;
  letter-spacing: 0.01em;
}
.competitor-group-desc {
  padding-left: 2px;
  font-size: 12px;
  color: var(--report-muted);
}
.competitor-report-source {
  border-left: 3px solid rgba(var(--v-border-color), 0.3);
  padding: 4px 12px;
  margin: 0 0 10px;
  color: rgba(var(--v-theme-on-surface), 0.65);
}
.competitor-gap-selected {
  background: rgba(var(--v-theme-success), 0.06);
}
.competitor-anchor-lead td {
  font-weight: 700;
}
.competitor-section {
  --sec: 49, 89, 200;
  position: relative;
  margin: 0 0 18px 14px;
  padding: 18px 22px 20px;
  border: 1px solid rgba(var(--sec), 0.17);
  border-left: 4px solid rgb(var(--sec));
  border-radius: 14px;
  background: linear-gradient(110deg, rgba(var(--sec), 0.035), #fff 34%);
  box-shadow: 0 7px 22px rgba(31, 49, 92, 0.065);
  line-height: 1.75;
  font-size: 14px;
}
.competitor-section.sec-raw {
  --sec: 120, 130, 145;
  box-shadow: none;
  background: rgba(var(--v-theme-on-surface), 0.02);
}
.competitor-section.sec-heat {
  --sec: 229, 115, 25;
}
.competitor-section.sec-price {
  --sec: 0, 137, 123;
}
.competitor-section.sec-gap {
  --sec: 46, 160, 67;
}
.competitor-section.sec-trust {
  --sec: 63, 81, 181;
}
.competitor-section.sec-formula {
  --sec: 191, 120, 0;
}
.competitor-section.sec-signal {
  --sec: 211, 47, 47;
}
.competitor-section.sec-voice {
  --sec: 142, 36, 170;
}
.competitor-section.sec-platform {
  --sec: 2, 136, 209;
}
.scene-step-panel {
  container: scene-panel / inline-size;
  --scene-ink: #17213b;
  --scene-muted: #64708a;
  --scene-line: #dce3f0;
  color: var(--scene-ink);
  min-width: 0;
}
.scene-step-panel > .step-intro {
  margin-bottom: 22px;
  padding: 0 0 18px 18px;
  border-left: 3px solid #c58a11;
  border-bottom: 1px solid var(--scene-line);
}
.scene-step-panel > .step-intro h3 {
  color: var(--scene-ink);
  font-size: 22px;
}
.scene-step-panel > .step-intro p {
  max-width: 900px;
  color: var(--scene-muted);
  line-height: 1.75;
}
.scene-translation-board {
  container: scene-translation / inline-size;
  margin-bottom: 18px;
  padding: 26px 24px 18px;
  border: 1px solid #dfe5ef;
  border-radius: 22px;
  background: linear-gradient(145deg, #fbfcff, #f6f9fe);
}
.scene-translation-title {
  margin: 0 0 24px;
  padding-left: 16px;
  border-left: 5px solid #3154c6;
  color: var(--scene-ink);
  font-size: clamp(19px, 1.5vw, 25px);
  font-weight: 750;
  line-height: 1.65;
  overflow-wrap: anywhere;
}
.scene-translation-layout {
  display: grid;
  grid-template-columns: minmax(238px, 0.95fr) 70px minmax(0, 2.7fr);
  gap: 16px;
  align-items: stretch;
}
.scene-source-panel:only-child { grid-column: 1 / -1; }
.scene-source-panel {
  min-width: 0;
  padding: 22px 18px;
  border: 1px solid #cbd6f6;
  border-radius: 18px;
  background: linear-gradient(145deg, #e7ecfb, #f1f4fc);
}
.scene-truncation { color: #865509; }
.scene-leaflet {
  margin: 14px 0 20px;
  color: var(--scene-ink);
  font-size: 15px;
  line-height: 1.8;
  overflow-wrap: anywhere;
}
.scene-input-label {
  display: inline-block;
  margin: 0;
  padding: 7px 13px;
  border-radius: 24px;
  color: #fff;
  background: #3154c6;
  font-size: 15px;
  font-weight: 700;
  line-height: 1.5;
}
.scene-translation-bridge {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: #91711f;
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 1px;
}
.scene-translation-arrow {
  display: grid;
  width: 42px;
  height: 42px;
  place-items: center;
  border-radius: 50%;
  color: #fff;
  background: linear-gradient(145deg, #f7bd2a, #dd9400);
  box-shadow: 0 10px 24px #dca01f35;
}
.scene-translation-results {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  min-width: 0;
}
.scene-translation-card {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: 20px 16px 16px;
  border: 1px solid #eee0bb;
  border-radius: 17px;
  background: #fff;
  box-shadow: 0 6px 20px #23325405;
}
.scene-translation-card::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 5px;
  border-radius: 17px 17px 0 0;
  background: linear-gradient(90deg, #efb321, #f9d767);
}
.scene-translation-card header {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.scene-translation-code {
  align-self: flex-end;
  color: #b5a577;
  font-size: 13px;
  letter-spacing: 1px;
}
.scene-translation-card h5 {
  margin: 0;
  color: #8e6d16;
  font-size: 19px;
  font-weight: 750;
  line-height: 1.55;
  overflow-wrap: anywhere;
}
.scene-translation-pain {
  margin: 7px 0 15px;
  color: var(--scene-muted);
  font-size: 12px;
  overflow-wrap: anywhere;
}
.scene-translation-quote,
.scene-translation-basis {
  margin: 0;
  padding: 0;
  color: var(--scene-ink);
  font-size: 16px;
  line-height: 1.9;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
.scene-translation-source {
  margin: 9px 0 0;
  color: #7c879b;
  font-size: 11px;
  line-height: 1.8;
}
.scene-translation-source a { color: #3154c6; white-space: nowrap; }
.scene-translation-search {
  margin: 18px 0 0;
  color: #687794;
  font-size: 15px;
  line-height: 1.8;
  overflow-wrap: anywhere;
}
.scene-translation-search > span {
  display: block;
  margin-bottom: 3px;
}
.scene-translation-hook {
  margin: 18px 0 24px;
  color: #9a710b;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.85;
  overflow-wrap: anywhere;
}
.scene-translation-hook.is-pending { color: var(--scene-muted); font-weight: 400; }
.scene-translation-detail {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  align-self: flex-start;
  margin-top: auto;
  padding: 4px 0;
  color: #8e6d16;
  font-size: 12px;
  text-align: left;
}
.scene-translation-detail:hover { color: #3154c6; text-decoration: underline; }
.scene-translation-detail:focus-visible,
.scene-translation-source a:focus-visible { outline: 2px solid #3154c6; outline-offset: 4px; border-radius: 3px; }
.scene-sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
.scene-translation-empty {
  grid-column: 1 / -1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  min-height: 150px;
  padding: 22px;
  border: 1px dashed #dac998;
  border-radius: 17px;
  background: #fffdf7;
  color: #8e6d16;
  text-align: center;
}
.scene-translation-empty h5 { margin: 0; font-size: 18px; }
.scene-translation-empty p { max-width: 400px; margin: 0; color: var(--scene-muted); font-size: 14px; line-height: 1.8; }
.scene-translation-caption,
.scene-translation-method { margin: 16px 0 0; color: var(--scene-muted); font-size: 12px; line-height: 1.8; }
.scene-translation-method summary { width: fit-content; cursor: pointer; color: #4f6292; }
.scene-translation-method[open] { border-top: 1px solid var(--scene-line); padding-top: 14px; }
@container scene-translation (max-width: 1000px) {
  .scene-translation-layout { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .scene-translation-bridge { flex-direction: row; gap: 12px; font-size: 14px; }
  .scene-translation-arrow { width: 34px; height: 34px; transform: rotate(90deg); }
  .scene-translation-card { padding: 16px 12px; }
  .scene-translation-card h5 { font-size: 16px; }
  .scene-translation-card header { gap: 3px; }
  .scene-translation-hook { font-size: 15px; line-height: 1.6; }
  .scene-translation-basis, .scene-translation-quote { font-size: 14px; line-height: 1.65; }
}
@container scene-translation (max-width: 620px) {
  .scene-source-panel { padding: 15px; }
  .scene-source-panel .scene-dimension-card { padding: 9px 10px 9px 14px; }
  .scene-input-label { font-size: 13px; padding: 5px 11px; }
  .scene-leaflet { margin: 10px 0 12px; font-size: 14px; }
  .scene-translation-results { gap: 9px; }
  .scene-translation-card h5 { font-size: 15px; }
  .scene-translation-card { padding: 12px; }
  .scene-translation-search, .scene-translation-hook { font-size: 13px; margin: 10px 0; }
  .scene-translation-quote, .scene-translation-basis { font-size: 13px; }
}
@container scene-translation (max-width: 535px) {
  .scene-translation-results { grid-template-columns: minmax(0, 1fr); }
  .scene-translation-card { min-height: 0; padding: 20px; }
  .scene-translation-card header { flex-direction: row-reverse; align-items: flex-start; justify-content: space-between; gap: 16px; }
  .scene-translation-code { align-self: flex-start; flex-shrink: 0; margin-top: 4px; }
  .scene-translation-detail { margin-top: 0; }
}
.scene-source-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin-top: 16px;
  color: var(--scene-muted);
  font-size: 12px;
}
.scene-source-stats b {
  color: #3159c8;
  font-size: 17px;
  margin-right: 3px;
}
.scene-translation-flow {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-top: 14px;
  color: #44516c;
  font-size: 12px;
}
.scene-translation-flow span {
  padding: 7px 9px;
  border: 1px solid #d6e0f7;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.72);
}
.scene-translation-flow b {
  display: inline-flex;
  width: 20px;
  height: 20px;
  align-items: center;
  justify-content: center;
  margin-right: 4px;
  border-radius: 50%;
  color: #fff;
  background: #3159c8;
}
.scene-feedback-import summary {
  cursor: pointer;
  color: rgb(var(--v-theme-primary));
  font-size: 14px;
  font-weight: 600;
}
.scene-feedback-fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%), 1fr));
  gap: 10px;
  margin-bottom: 12px;
}
.scene-dimension-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-top: 16px;
}
.scene-dimension-card {
  position: relative;
  min-width: 0;
  padding: 12px 9px 12px 13px;
  border: 1px solid #dfe6fa;
  border-radius: 14px;
  background: #fff;
  box-shadow: 0 4px 12px #293c7510;
}
.scene-dimension-card::before {
  content: "";
  position: absolute;
  top: 12px;
  bottom: 12px;
  left: 0;
  width: 5px;
  border-radius: 5px;
  background: linear-gradient(#5872dc, #94a6ed);
}
.scene-dimension-card span {
  display: block;
  color: #6c7a96;
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 7px;
  overflow-wrap: anywhere;
}
.scene-dimension-card strong {
  color: var(--scene-ink);
  font-size: 14px;
  line-height: 1.75;
  overflow-wrap: anywhere;
}
.scene-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin: 16px 0;
  padding: 13px 16px;
  flex-wrap: wrap;
  border: 1px solid var(--scene-line);
  border-radius: 12px;
  background: #f9faff;
}
.scene-toolbar > div:first-child strong,
.scene-toolbar > div:first-child small {
  display: block;
}
.scene-toolbar > div:first-child small {
  color: var(--scene-muted);
  margin-top: 3px;
}
.scene-toolbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.scene-priority-matrix {
  margin: 18px 0;
  padding: 16px;
  border: 1px solid #e3e7f0;
  border-radius: 12px;
  background: #fff;
}
.scene-priority-matrix h4 { color: var(--scene-ink); font-size: 17px; }
.scene-priority-matrix p { margin: 4px 0 12px; color: var(--scene-muted); font-size: 12px; }
.scene-matrix-scroll { overflow-x: auto; }
.scene-priority-matrix table { width: 100%; border-collapse: collapse; text-align: left; font-size: 13px; }
.scene-matrix-title { display: flex; align-items: center; gap: 10px; }
.scene-matrix-title input { flex: 0 0 auto; width: 16px; height: 16px; cursor: pointer; accent-color: #3154c6; }
.scene-matrix-title input:disabled { cursor: default; }
.scene-priority-matrix tr.selected { background: #f6f9ff; }
.scene-priority-matrix th:not(:first-child),
.scene-stars { white-space: nowrap; }
.scene-priority-matrix th { color: #64718a; background: #f6f8fc; font-weight: 600; }
.scene-priority-matrix th, .scene-priority-matrix td { padding: 10px 12px; border-bottom: 1px solid #edf0f5; }
.scene-priority-matrix td:first-child { width: 50%; overflow-wrap: anywhere; }
.scene-priority-matrix button { text-align: left; color: #26324c; line-height: 1.6; }
.scene-priority-matrix button:hover { color: #3159c8; text-decoration: underline; }
.scene-priority-matrix small { color: #7e8aa0; margin-left: 5px; }
.scene-seeding-preview { margin-top: 12px; padding: 10px; background: #eef3ff; border-radius: 8px; }
.scene-candidate-card summary { cursor: pointer; color: #3154a4; font-size: 13px; font-weight: 650; }
.scene-selection-title { font-size: 17px; margin: 22px 0 12px; }
.scene-selection-title small { color: #526486; margin-left: 8px; font-size: 12px; }
.scene-insight { margin: 10px 0; border-left: 3px solid #eab53c; padding: 9px 11px; background: #fffbf1; }
.scene-insight h5 { font-size: 13px; line-height: 1.65; }
.scene-insight p { font-size: 12px; color: #4d5c77; line-height: 1.65; margin: 3px 0 0; }
.scene-analysis-sources { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; font-size: 12px; margin: 10px 0 14px; color: #556483; }
.scene-analysis-sources a { color: #345bb1; text-underline-offset: 2px; }
.scene-analysis-sources a:hover { text-decoration: underline; }
.scene-next { flex-wrap: wrap; gap: 12px; }
.scene-next .competitor-meta { overflow-wrap: anywhere; }
.scene-candidate-card :deep(.v-chip) { max-width: 100%; white-space: normal; height: auto; min-height: 22px; padding-block: 3px; }
.scene-candidate-card :deep(.v-chip__content) { min-width: 0; overflow-wrap: anywhere; }
.scene-candidate-card :deep(.v-btn__content) { min-width: 0; overflow: hidden; }
.scene-candidate-card .tag-row, .scene-candidate-card .linked-claims { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 5px; font-size: 12px; }
.scene-candidate-card .linked-label { color: var(--scene-muted); font-size: 12px; }
.scene-seeding-preview h5 { margin: 4px 0 8px; font-size: 13px; color: #8e6b11; }
.scene-seeding-preview p { margin: 0; white-space: pre-line; font-size: 12px; line-height: 1.75; color: #35415c; }
.scene-seeding-preview small { color: #7e8aa0; font-size: 11px; }
.scene-talk-tracks { margin: 10px 0; padding-top: 8px; border-top: 1px solid #ecdfba; font-size: 12px; line-height: 1.6; }
.scene-talk-tracks dt { margin-top: 6px; color: #8e6b11; font-weight: 700; }
.scene-talk-tracks dd { margin: 2px 0 0; }
.scene-product-context { display: grid; grid-template-columns: 78px minmax(0, 1fr); gap: 6px 10px; margin-top: 12px; font-size: 12px; }
.scene-product-context span { color: #75819a; }
.scene-product-context b { font-weight: 500; overflow-wrap: anywhere; }
.scene-quote-section a { display: inline-block; margin-left: 7px; color: #3159c8; }
.scene-candidate-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}
.scene-candidate-card {
  min-width: 0;
  padding: 16px;
  overflow-wrap: anywhere;
  border: 1px solid var(--scene-line);
  border-radius: 14px;
  background: #fff;
  box-shadow: 0 8px 22px rgba(31, 49, 92, 0.06);
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}
.scene-candidate-card.selected {
  border-color: #86a3ef;
  background: #fafbff;
  box-shadow: 0 10px 26px rgba(49, 89, 200, 0.13);
  transform: translateY(-1px);
}
.scene-candidate-head {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.scene-candidate-title {
  min-width: 0;
  flex: 1;
}
.scene-candidate-title strong,
.scene-candidate-title small {
  display: block;
}
.scene-candidate-title strong {
  color: var(--scene-ink);
  font-size: 14px;
  line-height: 1.45;
  overflow-wrap: anywhere;
}
.scene-candidate-title small {
  color: var(--scene-muted);
  margin-top: 5px;
}
.scene-no {
  display: inline-block;
  color: #3154ac;
  font-weight: 800;
  font-size: 12px;
  margin-right: 5px;
}
.scene-proof-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin: 12px 0 10px;
  padding: 4px 8px;
  border-radius: 999px;
  background: #def7e7;
  color: #167344;
  font-size: 11px;
  font-weight: 700;
}
.scene-proof-badge.inferred { background: #e9efff; color: #3154ac; }
.scene-evidence-warning {
  grid-column: 1 / -1;
}
.scene-candidate-details {
  display: grid;
  grid-template-columns: 70px minmax(0, 1fr);
  column-gap: 10px;
  row-gap: 7px;
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
}
.scene-candidate-details dt {
  color: #75819a;
  font-weight: 700;
}
.scene-candidate-details dd {
  margin: 0;
  color: #26324c;
  overflow-wrap: anywhere;
}
.scene-monologue {
  margin: 12px 0;
  padding: 9px 12px;
  border-left: 3px solid #91a9e8;
  border-radius: 0 8px 8px 0;
  background: #f5f7fd;
  color: #33415f;
  font-size: 13px;
  line-height: 1.65;
}
.scene-quote-section {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid #edf0f6;
}
.scene-quote-section ul {
  margin: 0;
  padding-left: 17px;
}
.scene-quote-section li {
  margin: 5px 0;
  color: #35415c;
  font-size: 12px;
  line-height: 1.55;
}
.scene-quote-section li small {
  display: block;
  color: #7e8aa0;
}
.scene-review-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid #edf0f6;
}
.scene-review-row :deep(.v-btn-toggle) { width: fit-content; max-width: 100%; }
.scene-review-row :deep(.v-btn) { padding-inline: 8px; min-width: 0; }
@container scene-panel (max-width: 1020px) {
  .scene-candidate-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .scene-priority-matrix td:first-child { width: auto; }
  .scene-priority-matrix th, .scene-priority-matrix td { padding: 9px 6px; }
  .scene-priority-matrix small { display: block; margin: 0; }
  .scene-candidate-card { padding: 12px; }
  .scene-candidate-head { gap: 5px; }
  .scene-candidate-head :deep(.v-input) { flex: 0 0 auto; }
  .scene-candidate-details { grid-template-columns: 60px minmax(0, 1fr); column-gap: 6px; font-size: 12px; }
  .scene-toolbar-actions { justify-content: flex-start; }
  .scene-feedback-fields { grid-template-columns: minmax(0, 1fr); }
}
@container scene-panel (max-width: 610px) {
  .scene-candidate-grid { grid-template-columns: minmax(0, 1fr); }
  .scene-priority-matrix { padding: 12px 10px; }
  .scene-priority-matrix table { font-size: 12px; }
  .scene-priority-matrix td:first-child { min-width: 110px; }
  .scene-source-panel .scene-dimension-card { padding: 10px 8px 10px 13px; }
  .scene-toolbar { padding: 12px; }
  .scene-next { align-items: flex-start; flex-direction: column; }
}
@container scene-panel (max-width: 430px) {
  .scene-source-panel .scene-dimension-grid { grid-template-columns: minmax(0, 1fr); }
  .scene-priority-matrix thead { display: none; }
  .scene-priority-matrix tr { display: grid; grid-template-columns: auto auto auto; border-bottom: 1px solid #e7ebf5; }
  .scene-priority-matrix td { border: 0; }
  .scene-priority-matrix td:first-child { grid-column: 1 / -1; padding-bottom: 0; }
  .scene-priority-matrix td:nth-child(2)::before { content: "样本热度"; }
  .scene-priority-matrix td:nth-child(3)::before { content: "内容可做度"; }
  .scene-priority-matrix td::before { display: block; color: var(--scene-muted); }
}
.competitor-section h4 {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 9px;
  margin: 0 0 16px;
  padding-bottom: 11px;
  border-bottom: 1px solid rgba(var(--sec), 0.18);
  font-size: 1.06rem;
  font-weight: 800;
  color: #17213b;
}
.competitor-section .sec-no {
  display: inline-block;
  padding: 0 9px;
  border-radius: 7px;
  background: rgba(var(--sec), 0.12);
  color: rgb(var(--sec));
  font-size: 12px;
  line-height: 23px;
  font-weight: 800;
}
.competitor-section .sec-sub {
  font-size: 12px;
  font-weight: 500;
  color: rgba(var(--v-theme-on-surface), 0.5);
}
.competitor-section .sec-sub-key {
  padding: 0 8px;
  border-radius: 10px;
  background: rgba(var(--sec), 0.12);
  color: rgb(var(--sec));
  font-weight: 600;
}
.competitor-section p {
  margin: 6px 0;
}
.competitor-list {
  padding-left: 20px;
}
.competitor-list li {
  margin-bottom: 8px;
}
.competitor-list li strong {
  color: rgb(var(--sec));
}
.collection-filters,
.price-overview {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}
.collection-filters :deep(.v-btn-toggle) {
  max-width: 100%;
  overflow-x: auto;
}
.collection-filters :deep(.v-btn) {
  padding-inline: 10px;
  font-size: 13px;
  letter-spacing: normal;
}
.price-overview span {
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.price-overview strong {
  display: block;
  color: rgb(var(--sec));
}
.platform-output-group h5 {
  margin: 12px 0 8px;
  font-size: 14px;
}
.scan-notice {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding-block: 6px;
  overflow-wrap: anywhere;
}
.scan-notice details {
  flex: 1 1 280px;
  min-width: 0;
}
#competitor-analysis-status :deep(.v-alert__content) {
  color: var(--report-ink);
}
#competitor-analysis-status .v-btn, .scan-notice .v-btn {
  color: var(--pharma-primary) !important;
}
.competitor-warnings summary, #competitor-analysis-status summary {
  cursor: pointer;
  line-height: 1.8;
}
.platform-name {
  font-size: 15px;
  font-weight: 700;
  color: rgb(var(--sec));
  margin-bottom: 2px;
}
.platform-tone {
  font-size: 12px;
  color: rgba(var(--v-theme-on-surface), 0.55);
  margin-bottom: 6px;
}
.platform-strategy {
  line-height: 1.75;
}
.formula-platform {
  display: inline-block;
  margin-bottom: 10px;
  padding: 0 10px;
  border-radius: 10px;
  background: rgba(var(--sec), 0.12);
  color: rgb(var(--sec));
  font-size: 12px;
  font-weight: 700;
  line-height: 22px;
}
.formula-step {
  --step: 46, 160, 67;
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 10px;
  align-items: start;
  padding: 6px 0 6px 10px;
  border-left: 3px solid rgb(var(--step));
  margin-bottom: 8px;
  line-height: 1.7;
}
.formula-step:last-child {
  margin-bottom: 0;
}
.formula-open {
  --step: 46, 160, 67;
}
.formula-middle {
  --step: 229, 115, 25;
}
.formula-end {
  --step: 142, 36, 170;
}
.formula-label {
  font-size: 12px;
  font-weight: 700;
  color: rgb(var(--step));
  white-space: nowrap;
  line-height: 1.9;
}
.signal-list {
  display: grid;
  gap: 10px;
}
.signal-item {
  padding: 10px 14px;
  border-radius: 8px;
  background: rgba(var(--sec), 0.05);
  border-left: 3px solid rgba(var(--sec), 0.6);
}
.signal-brand {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 700;
  color: rgb(var(--sec));
}
.signal-text {
  margin-top: 2px;
  line-height: 1.75;
}
.signal-refs {
  margin-top: 4px;
  font-size: 12px;
  color: rgba(var(--v-theme-on-surface), 0.5);
}
.voice-meta {
  color: rgba(var(--v-theme-on-surface), 0.55);
}
.voice-pain {
  color: rgb(211, 47, 47);
}
.source-link {
  color: rgb(var(--v-theme-primary));
  cursor: pointer;
  font: inherit;
  text-align: left;
  overflow-wrap: anywhere;
}
.source-link:hover, .source-link:focus-visible { text-decoration: underline; }
.competitor-table .source-link { min-width: 4em; }
.competitor-table th {
  color: rgb(var(--sec)) !important;
  font-weight: 700 !important;
}
.competitor-table td {
  line-height: 1.7;
  padding-top: 6px !important;
  padding-bottom: 6px !important;
}
.competitor-table .competitor-text {
  max-width: 420px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.competitor-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 12px;
}
.competitor-card {
  border: 1px solid rgba(var(--sec), 0.2);
  border-radius: 10px;
  padding: 14px 16px;
  background: rgba(var(--sec), 0.03);
}
.competitor-our-row td {
  font-weight: 600;
  background: rgba(49, 89, 200, 0.06);
}
.competitor-card.selected {
  border-color: rgba(49, 89, 200, 0.7);
  background: rgba(49, 89, 200, 0.04);
}
.competitor-refs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 12px;
  color: var(--pharma-muted);
}
.competitor-voice {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}
.competitor-meta {
  color: var(--pharma-muted);
  font-size: 12px;
  margin-right: auto;
}
.competitor-bulk-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
}
.competitor-bulk-bar .competitor-meta {
  margin-right: 0;
}
.tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.keyword-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.keyword-actions .v-text-field {
  width: 250px;
}
.keyword-table-wrap {
  overflow: auto;
  border: 1px solid var(--pharma-border);
  border-radius: 14px;
}
.keyword-table {
  width: 100%;
  min-width: 1100px;
  border-collapse: collapse;
  font-size: 13px;
}
.keyword-table th {
  padding: 12px 14px;
  color: #5f6a82;
  background: #f6f7fa;
  font-size: 11px;
  text-align: left;
  white-space: nowrap;
}
.keyword-table td {
  padding: 9px 14px;
  border-top: 1px solid #edf0f5;
  vertical-align: middle;
}
.keyword-table tr.selected td {
  background: rgba(49, 89, 200, 0.035);
}
.check-col {
  width: 62px;
  text-align: center !important;
}
.source-cell {
  max-width: 320px;
  overflow: hidden;
  color: var(--pharma-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.table-subtext {
  display: block;
  color: var(--pharma-muted);
}
.score-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 6px;
  border-radius: 50%;
}
.score-dot.high {
  background: #20a66a;
}
.score-dot.medium {
  background: #e5a12c;
}
.score-dot.low {
  background: #dc4b55;
}
.empty-row {
  padding: 42px !important;
  color: var(--pharma-muted);
  text-align: center;
}
.claim-list {
  margin: 16px 0;
  padding: 16px;
  border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
  border-radius: 8px;
}
.platform-picker.batch-generator-panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 134px auto;
  align-items: start;
  margin: 22px 0 18px;
  padding: 18px 0;
  border: 0;
  border-top: 1px solid rgba(36, 86, 126, 0.18);
  border-bottom: 1px solid rgba(36, 86, 126, 0.18);
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.batch-generator-panel > .v-btn {
  min-height: 56px;
  padding-inline: 22px;
  letter-spacing: 0.02em;
}
.batch-generator-panel > .v-input {
  min-width: 0;
}
.batch-input-hint {
  grid-column: 1 / -1;
  font-size: 13px;
  color: #526b80;
}
.channel-summary {
  padding: 18px;
  margin-bottom: 20px;
  background: #fff;
  border: 1px solid #d9e4ef;
  border-radius: 14px;
  scroll-margin-top: 84px;
}
.channel-summary-head, .channel-switch, .channel-status {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 14px;
}
.channel-summary-head {
  justify-content: space-between;
  color: #516980;
  font-size: 13px;
}
.channel-summary-head h4 {
  font-size: 17px;
  margin: 0;
  color: #193653;
}
.channel-switch {
  gap: 8px;
  margin: 16px 0 12px;
}
.channel-switch button {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 11px;
  border-radius: 18px;
  font-size: 13px;
  color: #324f6c;
  background: #f1f5fa;
  border: 1px solid transparent;
}
.channel-switch button:hover {
  border-color: #5685b0;
}
.channel-switch button[aria-pressed="true"] {
  color: white;
  background: #205d95;
}
.channel-link, .channel-switch button {
  cursor: pointer;
}
.channel-link:focus-visible, .channel-switch button:focus-visible {
  outline: 2px solid #286eb0;
  outline-offset: 2px;
}
.channel-link {
  color: #145d9b;
  font-weight: 600;
  white-space: nowrap;
}
.channel-link:hover {
  text-decoration: underline;
}
.channel-status, .channel-scroll, .channel-no-result, .channel-shortfall {
  font-size: 13px;
  color: #374e65;
}
.channel-summary .status-ready { color: #087154; }
.channel-summary .status-pending, .channel-summary .channel-shortfall { color: #905500; }
.channel-summary .status-blocked { color: #b42c39; }
.channel-shortfall { margin: 10px 0 0; }
.channel-scroll, .channel-no-result {
  max-height: 360px;
  overflow: auto;
  margin: 12px 0;
  border: 1px solid #e1eaf1;
  border-radius: 9px;
}
.channel-no-result { padding: 12px; }
.channel-scroll table {
  width: 100%;
  border-spacing: 0;
  text-align: left;
}
.channel-scroll th, .channel-scroll td {
  padding: 10px;
  white-space: nowrap;
  text-align: left;
}
.channel-scroll th {
  position: sticky;
  top: 0;
  background: #eff5fa;
}
.channel-scroll td { border-top: 1px solid #e6edf3; }
.channel-scroll td:nth-child(2) {
  min-width: 124px;
  width: 100%;
  white-space: normal;
  overflow-wrap: anywhere;
}
.channel-summary small {
  display: block;
  font-size: 12px;
  color: #546d84;
}
@media (max-width: 1100px) {
  .platform-picker.batch-generator-panel {
    grid-template-columns: minmax(0, 1fr) 134px;
  }
  .batch-generator-panel > .v-btn {
    grid-column: 1 / -1;
    min-height: 44px;
  }
}
@media (max-width: 560px) {
  .platform-picker.batch-generator-panel { grid-template-columns: minmax(0, 1fr); }
  .channel-summary { padding: 12px; }
  .channel-scroll th, .channel-scroll td { padding: 8px 6px; }
}
.batch-report {
  margin: 30px 0 0;
  padding: 0 0 32px;
  overflow: visible;
  border: 0;
  border-top: 1px solid rgba(29, 69, 97, 0.18);
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.batch-report-hero {
  position: relative;
  margin: 0 0 34px;
  padding: 28px 30px;
  overflow: hidden;
  color: #f8fbfc;
  background: linear-gradient(125deg, #122b3c 0%, #1d4b5a 62%, #2b6b69 100%);
}
.batch-report-hero::after {
  position: absolute;
  right: -52px;
  bottom: -80px;
  width: 210px;
  height: 210px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  border-radius: 50%;
  content: "";
}
.batch-report-kicker {
  margin-bottom: 8px;
  color: #8fd5c5;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.18em;
}
.batch-report-hero h3 {
  margin: 0 0 12px;
  font-family: "Noto Serif SC", "Source Han Serif SC", serif;
  font-size: clamp(24px, 3vw, 34px);
  font-weight: 700;
  letter-spacing: 0.04em;
}
.batch-report-hero .competitor-report-source {
  max-width: 980px;
  margin: 0;
  padding: 0;
  border: 0;
  color: rgba(248, 251, 252, 0.9);
  background: transparent;
  font-size: 14px;
  line-height: 1.85;
}
.batch-report-hero .competitor-meta {
  margin: 14px 0 0;
  color: rgba(219, 237, 238, 0.72);
  line-height: 1.7;
}
.batch-section-title {
  display: flex;
  align-items: center;
  gap: 11px;
  margin: 30px 0 14px;
  color: #183a4a;
  font-size: 18px;
  font-weight: 750;
  letter-spacing: 0.01em;
}
.batch-section-no {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 46px;
  height: 28px;
  padding: 0 10px;
  border-radius: 8px;
  color: #fff;
  background: #1d5963;
  box-shadow: 0 6px 14px rgba(29, 89, 99, 0.2);
  font-size: 12px;
  letter-spacing: 0.05em;
}
.batch-group {
  margin: 0;
  border: 0;
  border-bottom: 1px solid rgba(35, 75, 99, 0.14);
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.batch-topic-group {
  padding: 16px 18px 12px;
  border-left: 4px solid #3b8e86;
}
.batch-topic-group > h5 {
  margin: 0 0 8px;
  color: #1e5960;
  font-size: 14px;
  font-weight: 750;
}
.batch-topic-group ol {
  margin: 0;
  padding-left: 28px;
}
.batch-topic-group li {
  padding: 9px 8px 9px 3px;
  border-bottom: 1px dashed rgba(40, 85, 104, 0.12);
  color: #294451;
  line-height: 1.75;
}
.batch-topic-group li:last-child {
  border-bottom: 0;
}
.batch-topic-actions {
  justify-content: space-between;
  margin: 18px 0 34px;
  padding: 14px 0;
  border: 0;
  border-top: 1px solid rgba(47, 112, 107, 0.18);
  border-bottom: 1px solid rgba(47, 112, 107, 0.18);
  border-radius: 0;
  background: rgba(238, 247, 244, 0.58);
}
.batch-topic-actions .competitor-meta {
  color: #285c5b;
  font-weight: 650;
}
.batch-section-heading {
  justify-content: space-between;
  margin: 30px 0 14px;
}
.batch-section-heading .batch-section-title {
  margin: 0 auto 0 0;
}
.batch-platform-group {
  overflow: hidden;
}
.batch-platform-head {
  margin: 0 !important;
  padding: 18px 0 12px;
  border-bottom: 1px solid rgba(31, 73, 94, 0.11);
  background: transparent;
}
.batch-channel-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 5px 8px;
  border-radius: 6px;
  background: #ecf5fa;
  font-size: 13px;
}
.batch-platform-head > span:first-child {
  margin-right: auto;
  color: #193f4d;
  font-size: 15px;
  font-weight: 750;
}
.batch-report h5 {
  margin: 0 0 8px;
}
.batch-report ol,
.batch-report ul {
  line-height: 1.8;
}
.batch-sample {
  margin: 0;
  padding: 20px 16px;
  border: 0;
  border-bottom: 1px solid rgba(35, 77, 99, 0.11);
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.batch-sample > h5 {
  color: #173c4d;
  font-size: 14px;
  line-height: 1.65;
}
.batch-section-heading,
.batch-platform-group,
.batch-sample,
.content-list,
#content-compliance-review,
.content-card {
  scroll-margin-top: 84px;
}
.batch-demo-body {
  max-width: 980px;
  margin: 16px 0 4px;
  padding: 8px 0 8px 18px;
  border-left: 3px solid #57a497;
  border-radius: 0;
  color: #334c57;
  background: transparent;
}
.batch-demo-body pre {
  margin: 4px 0;
  white-space: pre-wrap;
  font-family: inherit;
}
.batch-demo-body p {
  margin: 9px 0;
  line-height: 1.85;
}
.batch-demo-body ul {
  margin: 8px 0 8px 20px;
  line-height: 1.85;
}
.topic-check {
  width: 15px;
  height: 15px;
  margin-right: 8px;
  vertical-align: middle;
  accent-color: #28766f;
}
.topic-off {
  color: var(--pharma-muted);
  text-decoration: line-through;
}
.topic-time {
  width: 190px;
  min-height: 30px;
  padding: 3px 9px;
  border: 1px solid rgba(44, 87, 105, 0.2);
  border-radius: 7px;
  color: #294854;
  background: #f9fbfb;
  font-size: 12px;
  transition:
    border-color 0.18s ease,
    box-shadow 0.18s ease;
}
.topic-time:focus {
  border-color: #3a8d84;
  outline: none;
  box-shadow: 0 0 0 3px rgba(58, 141, 132, 0.12);
}
.topic-time:disabled {
  color: #72858c;
  background: #f1f5f5;
  opacity: 1;
}
.current-content-image-action {
  min-width: 190px;
  font-weight: 700;
}
/* 最多 3 列，容器变窄时自动降为 2 列 / 1 列 */
.content-image-grid {
  display: grid;
  grid-template-columns: repeat(
    auto-fill,
    minmax(max(200px, calc((100% - 40px) / 3)), 1fr)
  );
  gap: 20px;
  margin-top: 14px;
  align-items: stretch;
}
.content-image-grid--current {
  padding: 16px;
  border: 1px solid rgba(49, 123, 113, 0.16);
  border-radius: 14px;
  background: linear-gradient(145deg, #f5faf8 0%, #eef6f5 100%);
}
.content-image {
  display: flex;
  flex-direction: column;
  min-width: 0;
  margin: 0;
  border: 1px solid rgba(35, 77, 99, 0.1);
  border-radius: 16px;
  overflow: hidden;
  background: #fff;
  box-shadow: 0 10px 24px rgba(32, 65, 82, 0.08);
  transition: box-shadow 0.2s, transform 0.2s;
}
.content-image:hover {
  transform: translateY(-2px);
  box-shadow: 0 14px 30px rgba(32, 65, 82, 0.13);
}
.content-image-clickable {
  cursor: zoom-in;
  transition: opacity 0.15s;
}
.content-image-clickable:hover {
  opacity: 0.88;
}
.content-image img,
.content-image-loading {
  display: block;
  width: 100%;
  aspect-ratio: 3 / 4;
  object-fit: cover;
}
.content-image-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--pharma-muted);
  font-size: 12px;
}
/* 生成中占位：与成品图同画幅，逐张对应素材文案 */
.content-image-loading--pending {
  flex-direction: column;
  gap: 8px;
  color: #4d6f6a;
  font-weight: 600;
  background: linear-gradient(145deg, #f3f8f7 0%, #e8f1f0 100%);
}
.content-image figcaption {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px 8px;
  color: #36535e;
  font-size: 13px;
  line-height: 1.6;
}
.content-image-caption {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  word-break: break-all;
}
.content-image-caption small {
  color: var(--pharma-muted);
  font-size: 11px;
}
.content-image-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  margin-top: auto;
  margin-left: -6px;
  color: #4b6670;
}
/* 放大预览：上一张/下一张悬浮切换按钮 */
.content-image-preview {
  position: relative;
}
.content-image-preview__nav {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  background: rgba(255, 255, 255, 0.94);
  box-shadow: 0 4px 14px rgba(32, 65, 82, 0.22);
}
.content-image-preview__nav--prev {
  left: 12px;
}
.content-image-preview__nav--next {
  right: 12px;
}
.content-image-preview__loading {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 40vh;
  color: var(--pharma-muted);
  font-size: 13px;
}
.batch-channel-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.batch-checklist {
  margin-top: 8px;
  padding: 8px 12px;
  border: 1px dashed rgba(var(--v-theme-on-surface), 0.2);
  border-radius: 8px;
}
.content-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
  margin: 18px 0 24px;
}
.content-list > h5 {
  margin: 0;
  padding-left: 10px;
  border-left: 3px solid #34847e;
  color: #1d535a;
  font-size: 15px;
}
.content-card {
  min-width: 0;
  overflow-wrap: anywhere;
}
.content-card header,
.content-card header > div {
  flex-wrap: wrap;
  gap: 6px 10px;
}
.content-card header > div {
  flex: 1 1 100%;
  min-width: 0;
}
.content-card header > small {
  color: var(--pharma-muted);
  margin-right: auto;
}
.claim-card header > div strong,
.claim-card header > div small {
  display: block;
}
.claim-card header small {
  margin-top: 3px;
  color: var(--pharma-muted);
}
.claim-evidence {
  display: flex;
  gap: 10px;
  margin: 14px 0 8px;
  padding: 12px;
  border-radius: 10px;
  background: #f4f6fa;
}
.claim-evidence p,
.claim-evidence small {
  margin: 0;
}
.claim-evidence small {
  display: block;
  margin-top: 4px;
  color: var(--pharma-muted);
}
.literature-sources {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(260px, 1fr);
  gap: 16px;
  margin-bottom: 14px;
}
.literature-sources h4 {
  margin: 0 0 10px;
  font-size: 15px;
}
.literature-upload,
.literature-kb {
  padding: 14px;
  border: 1px solid #e3e8f0;
  border-radius: 12px;
  background: #fafbfe;
}
.upload-row {
  display: grid;
  grid-template-columns: 180px 1fr auto;
  gap: 10px;
  align-items: center;
}
.literature-doc-list {
  display: grid;
  gap: 8px;
  margin-top: 12px;
}
.literature-doc {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #ffffff;
  border: 1px solid #eceff5;
}
.literature-doc > div {
  flex: 1;
  min-width: 0;
}
.literature-doc strong,
.literature-doc small {
  display: block;
  overflow-wrap: anywhere;
}
.literature-doc small {
  color: var(--pharma-muted);
}
.literature-hint {
  margin: 10px 0 0;
  color: var(--pharma-muted);
  font-size: 13px;
}
.citation-list {
  display: grid;
  gap: 8px;
}
.citation-list .claim-evidence {
  margin: 8px 0 0;
}
.ai-analysis {
  display: flex;
  gap: 10px;
  margin: 10px 0 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: #eef4ff;
  border: 1px solid #d8e5fb;
}
.ai-analysis.adjusted {
  background: #fdf6ec;
  border-color: #f0dcb8;
}
.ai-analysis p,
.ai-analysis small {
  margin: 0;
}
.ai-analysis small {
  display: block;
  margin-top: 4px;
  color: var(--pharma-muted);
}
.verdict-note {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  margin: 10px 0 0;
  padding: 8px 12px;
  border-radius: 10px;
  background: #f6f8fa;
  border: 1px solid #e3e8ee;
}
.verdict-note p {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}
.verdict-note small {
  display: block;
  margin-top: 2px;
  color: var(--pharma-muted);
}
.ai-note-line {
  margin-top: 2px;
}
.disposal-text {
  color: #b3261e;
}
.triple-card-panels {
  margin: 10px 0;
}
.claim-groups {
  margin: 16px 0;
}
.claim-groups h4,
.literature-summary h4,
.claim-list-title {
  margin: 0 0 10px;
  font-size: 15px;
  font-weight: 700;
}
.claim-group {
  margin-bottom: 10px;
}
.claim-group h5 {
  margin: 0 0 4px;
  font-size: 13px;
  font-weight: 600;
}
.claim-group ul {
  margin: 0;
  padding-left: 18px;
}
.claim-group li {
  font-size: 13px;
  line-height: 1.9;
}
.claim-group li b {
  margin-right: 4px;
}
.claim-group li .v-chip {
  margin-left: 6px;
}
.literature-summary {
  margin: 16px 0;
  overflow-x: auto;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}
.evidence-guide { margin: 16px 0; color: #334155; }
.evidence-guide small, .claim-text-cell small, .literature-summary-table td > small {
  color: #64748b;
  font-size: 12px;
}
.evidence-rules {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin: 8px 0;
}
.evidence-rules > div {
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.65;
  background: #effaf4;
}
.evidence-rules > div:nth-child(2) { background: #fffaeb; }
@media (max-width: 640px) {
  .evidence-rules { grid-template-columns: 1fr; }
}
.evidence-rules b { display: block; margin-bottom: 3px; }
.literature-results-head { display: grid; gap: 8px; padding: 12px 14px 2px; font-size: 13px; }
.evidence-excerpts { margin-top: 6px; }
.evidence-excerpts summary { cursor: pointer; color: #5145b8; }
.evidence-excerpts select, .evidence-excerpts textarea {
  width: 100%;
  margin-top: 6px;
  padding: 4px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
}
.evidence-excerpts > div, .evidence-excerpts p { margin-top: 6px; }
.evidence-excerpts a, .evidence-excerpts small { display: block; }
.claim-no-cell input { display: block; margin-top: 8px; width: 16px; height: 16px; }
.literature-summary-table {
  width: 100%;
  min-width: 880px;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 13px;
  background: #fff;
  table-layout: fixed;
  margin-top: 10px;
}
.literature-summary-table th,
.literature-summary-table td {
  border-top: 1px solid #edf1f5;
  padding: 10px 12px;
  text-align: left;
  vertical-align: top;
  line-height: 1.65;
  word-break: break-word;
  overflow-wrap: anywhere;
}
.literature-group-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 2px 6px;
  border-radius: 6px;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.literature-group-toggle span {
  color: rgb(var(--v-theme-primary));
  font-size: 12px;
  white-space: nowrap;
}
.literature-group-toggle:hover { background: #e0e7ff; }
.literature-group-toggle:focus-visible { outline: 2px solid currentColor; }
#literature-categories,
.literature-summary-table th[scope="rowgroup"] {
  scroll-margin-top: 88px;
}
.literature-summary-table th[scope="rowgroup"] {
  font-size: 14px;
  font-weight: 600;
  color: #373080;
  background: #eef2ff;
}
.literature-summary-table thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: #f8fafc;
  color: #475569;
  font-weight: 600;
  white-space: nowrap;
}
.literature-summary-table .col-no { width: 64px; }
.literature-summary-table .col-claim { width: 20%; }
.literature-summary-table .col-source { width: auto; }
.literature-summary-table .col-level { width: 122px; }
.literature-summary-table .col-note { width: 22%; }
.literature-summary-table td.nowrap {
  white-space: nowrap;
}
.literature-summary-table tbody tr:hover td {
  background: #fafbff;
}
.literature-summary-table tr.level-row-strong td:first-child {
  box-shadow: inset 3px 0 0 #22c55e;
}
.literature-summary-table tr.level-row-weak td:first-child {
  box-shadow: inset 3px 0 0 #f59e0b;
}
.literature-summary-table tr.level-row-none td:first-child {
  box-shadow: inset 3px 0 0 #ef4444;
}
.claim-no-cell {
  font-weight: 600;
  color: #334155;
}
.claim-text-cell {
  white-space: pre-wrap;
  color: #1e293b;
  font-weight: 500;
}
.summary-source-cell {
  white-space: normal;
}
.summary-source-group {
  padding: 6px 8px;
  border-radius: 6px;
  background: #f8fafc;
  border-left: 3px solid #cbd5e1;
}
.summary-source-group + .summary-source-group {
  margin-top: 6px;
}
.summary-source-group.channel-uploaded { border-left-color: #6366f1; }
.summary-source-group.channel-knowledge_base { border-left-color: #0ea5e9; }
.summary-source-group.channel-leaflet { border-left-color: #14b8a6; }
.summary-source-group.channel-pubmed { border-left-color: #a855f7; }
.summary-source-group.is-related { background: #fffbeb; }
.summary-source-group.is-miss { background: #f8fafc; opacity: 0.75; }
.summary-source-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  color: #334155;
}
.summary-source-count {
  font-size: 11px;
  font-weight: 500;
  padding: 0 6px;
  border-radius: 10px;
  background: #e0e7ff;
  color: #4338ca;
}
.summary-source-count.related { background: #fef3c7; color: #b45309; }
.summary-source-count.miss { background: #f1f5f9; color: #94a3b8; }
.summary-source-items {
  margin: 4px 0 0;
  padding-left: 18px;
  color: #475569;
}
.summary-source-items li + li {
  margin-top: 2px;
}
.claim-note-cell {
  color: #475569;
}
.claim-disposal {
  margin-top: 4px;
  color: #dc2626;
  font-size: 12px;
}
.citation-group h6 {
  display: flex;
  align-items: center;
  gap: 4px;
  margin: 6px 0 0;
  font-size: 13px;
  font-weight: 600;
}
.citation-miss {
  margin: 4px 0 0;
  font-size: 12px;
  color: #b26a00;
}
.claim-list-title {
  margin-top: 18px;
}
.claim-list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 18px 0 10px;
}
.claim-list-head .claim-list-title {
  margin: 0;
}
.triple-card-grid {
  display: grid;
  grid-template-columns: 110px 1fr;
  gap: 8px 14px;
  margin: 0;
}
.triple-card-grid dt {
  font-weight: 600;
  color: var(--pharma-muted);
}
.triple-card-grid dd {
  margin: 0;
}
.triple-source-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.triple-source-row {
  display: grid;
  grid-template-columns: 96px 1fr;
  gap: 8px;
  padding: 6px 10px;
  border-left: 3px solid #94a3b8;
  border-radius: 6px;
  background: rgba(148, 163, 184, 0.08);
  word-break: break-word;
}
.triple-source-row.channel-leaflet {
  border-left-color: #14b8a6;
}
.triple-source-row.channel-uploaded {
  border-left-color: #6366f1;
}
.triple-source-row.channel-knowledge_base {
  border-left-color: #0ea5e9;
}
.triple-source-row.channel-pubmed {
  border-left-color: #a855f7;
}
.triple-source-row.is-miss .triple-source-labels {
  color: var(--pharma-muted);
}
.triple-source-title {
  font-weight: 600;
}
.violation-copy {
  color: #b3261e;
}
.tier-select {
  max-width: 420px;
}
.claim-chips {
  display: flex;
  gap: 6px;
  align-items: center;
  flex-wrap: wrap;
}
.literature-signoff {
  margin-top: 16px;
  padding: 14px;
  border: 1px solid #c8d6f0;
  border-radius: 12px;
  background: #f5f8fd;
}
.literature-checklist {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  margin-bottom: 8px;
}
.literature-department-picker {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 40px;
  gap: 12px;
}
.literature-department-picker > span {
  color: rgba(var(--v-theme-on-surface), 0.68);
  font-size: 13px;
  white-space: nowrap;
}
.literature-department-options {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.error-text {
  color: rgb(var(--v-theme-error));
}
.literature-signoff h4 {
  margin: 0 0 6px;
}
.literature-signoff-done {
  margin-top: 16px;
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
.content-footnotes {
  margin: 8px 0 0;
  padding-left: 0;
  list-style: none;
  overflow-wrap: anywhere;
  font-size: 12px;
  color: #5f6368;
}
.unusable-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 0;
}
.unusable-item span {
  flex: 1;
}
.unusable-item small {
  color: var(--pharma-muted);
}
@media (max-width: 1100px) {
  .literature-sources {
    grid-template-columns: 1fr;
  }
  .upload-row {
    grid-template-columns: 1fr;
  }
}
.platform-picker {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 12px;
  margin-bottom: 18px;
}
.content-card header > div {
  display: flex;
  align-items: center;
}
.content-card pre {
  margin: 14px 0;
  padding: 14px;
  border-radius: 10px;
  background: #f4f6fa;
  white-space: pre-wrap;
  font-family: inherit;
  font-size: 14px;
  line-height: 1.8;
}
.risk-list {
  display: grid;
  gap: 7px;
  margin-top: 10px;
}
.risk-item {
  display: grid;
  gap: 5px;
  padding: 9px 11px;
  border-radius: 9px;
  font-size: 12px;
}
.risk-item-head {
  display: grid;
  grid-template-columns: 90px 1fr auto;
  gap: 8px;
  align-items: baseline;
}
.risk-item-head small {
  opacity: 0.75;
}
.risk-item-line {
  padding-left: 98px;
  line-height: 1.5;
}
.risk-item-line mark {
  padding: 0 3px;
  color: #b3261e;
  background: #ffe1e1;
  border-radius: 3px;
}
.risk-review {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 8px;
  align-items: center;
  padding-left: 98px;
}
.risk-block {
  color: #972d38;
  background: #fff0f2;
}
.risk-caution {
  color: #8a6412;
  background: #fff8e8;
}
.risk-replace {
  color: #1d5f8a;
  background: #eef6fc;
}
.risk-pass {
  color: #16714a;
  background: #edf9f4;
}
.compliance-kb-panel {
  margin-bottom: 14px;
}
.compliance-kb p,
.compliance-kb h4 {
  margin: 8px 0;
  font-size: 13px;
}
.compliance-kb ul {
  margin: 0;
  padding-left: 18px;
  font-size: 12px;
  line-height: 1.6;
}
.compliance-kb-layers {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 10px;
}
.compliance-kb-layers article {
  padding: 10px 12px;
  border: 1px solid var(--pharma-border);
  border-radius: 10px;
}
.compliance-step-panel {
  --compliance-ink: #17213b;
  --compliance-muted: #64708a;
  --compliance-line: #dce3f0;
  padding: 0 0 4px;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.compliance-step-panel > .step-intro {
  position: relative;
  overflow: hidden;
  margin: 0 0 28px;
  padding: 0 0 18px 18px;
  border: 0;
  border-left: 3px solid var(--pharma-primary);
  border-bottom: 1px solid var(--compliance-line);
  border-radius: 0;
  background: transparent;
  color: var(--compliance-ink);
}
.compliance-step-panel > .step-intro::after {
  content: none;
}
.compliance-step-panel > .step-intro > * {
  position: relative;
  z-index: 1;
}
.compliance-step-panel > .step-intro h3 {
  margin-bottom: 8px;
  color: var(--compliance-ink);
  font-size: 22px;
  letter-spacing: 0.02em;
}
.compliance-step-panel > .step-intro p {
  max-width: 960px;
  margin: 0;
  color: var(--compliance-muted);
  line-height: 1.8;
}
.compliance-step-panel > .step-intro .v-chip {
  color: var(--pharma-primary) !important;
  background: rgba(42, 82, 190, 0.07) !important;
  border: 0;
}
.compliance-step-panel > .compliance-kb-panel {
  overflow: hidden;
  border: 1px solid #dce5f2;
  border-radius: 14px;
  box-shadow: 0 6px 18px rgba(31, 49, 92, 0.05);
}
.compliance-step-panel > .compliance-kb-panel :deep(.v-expansion-panel-title) {
  min-height: 56px;
  color: #29456f;
  background: #f7faff;
  font-weight: 700;
}
.compliance-section {
  display: grid;
  gap: 14px;
  margin-top: 18px;
  padding: 20px 22px;
  border: 1px solid var(--pharma-border);
  border-radius: 15px;
  background: #fff;
}
.compliance-section > header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 13px;
  border-bottom: 1px solid #e5eaf3;
}
.compliance-section h4 {
  margin: 0;
  color: var(--compliance-ink, #17213b);
  font-size: 15px;
  line-height: 1.55;
}
.compliance-section small {
  color: var(--compliance-muted, var(--pharma-muted));
}
.compliance-run-section {
  border-color: #cddbf2;
  border-left: 4px solid #3159c8;
  background: linear-gradient(115deg, rgba(49, 89, 200, 0.055), #fff 38%);
  box-shadow: 0 8px 24px rgba(49, 89, 200, 0.07);
}
.scene-filter-results { scroll-margin-top: 80px; }
.scene-filter-card {
  display: grid;
  gap: 12px;
  min-width: 0;
  padding: clamp(12px, 2vw, 20px);
  border: 1px solid var(--pharma-border);
  border-left: 4px solid #16826a;
  border-radius: 12px;
  overflow-wrap: anywhere;
  line-height: 1.75;
}
.scene-filter-blocked { border-left-color: #bd3e45; }
.scene-filter-caution { border-left-color: #cb861a; }
.scene-filter-card header, .filter-stage-summary, .filter-scene-scope {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
}
.scene-filter-card header { justify-content: space-between; }
.scene-filter-card h5 { color: var(--compliance-ink); font-size: 15px; }
.filter-stage-summary, .filter-scene-scope { color: #50627c; font-size: 13px; }
.filter-scene-progress { display: grid; gap: 8px; color: #3558ae; }
.scene-filter-card summary, .filter-other-samples summary { cursor: pointer; color: #3159ac; font-weight: 600; }
.scene-filter-copy, .scene-filter-source, .scene-filter-risk {
  border-radius: 9px;
  padding: 12px 15px;
  background: #f5f8fd;
}
.scene-filter-card p { white-space: pre-line; margin: 6px 0; }
.scene-filter-copy[open] summary, .filter-other-samples[open] summary { margin-bottom: 8px; }
.scene-filter-copy dl {
  display: grid;
  grid-template-columns: minmax(4em, auto) minmax(0, 1fr);
  gap: 6px 12px;
  padding-top: 10px;
  border-top: 1px solid #dfe7f0;
}
.scene-filter-copy dt { color: #486696; }
.scene-filter-copy dd { margin: 0; }
.scene-filter-source { margin-top: 8px; font-size: 13px; }
.scene-filter-risk { background: #fff7ed; color: #844718; }
.scene-filter-blocked .scene-filter-risk { background: #fff2f2; color: #98383e; }
.filter-result-details {
  display: grid;
  min-width: 0;
  gap: 14px;
}
.review-details {
  margin-block: 8px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.review-details > summary {
  cursor: pointer;
  color: #375684;
  font-weight: 600;
  font-size: 14px;
  padding-block: 6px;
}
.review-details > .risk-item { margin-top: 8px; }
.copy-filter-log {
  border: 1px solid #c9e5dc;
  border-radius: 12px;
  background: #f5fbfa;
  padding: 8px 16px;
}
.copy-filter-log > summary { color: #146650; }
.copy-filter-log > article { background: white; justify-items: start; }
.compliance-results-section {
  border-color: #c9e5dc;
  border-left: 4px solid #16826a;
  background: linear-gradient(115deg, rgba(22, 130, 106, 0.05), #fff 38%);
  box-shadow: 0 8px 24px rgba(22, 130, 106, 0.07);
}
.compliance-signoff-section {
  border-color: #dacff1;
  border-left: 4px solid #6546a8;
  background: linear-gradient(115deg, rgba(101, 70, 168, 0.055), #fff 38%);
  box-shadow: 0 10px 28px rgba(63, 42, 108, 0.09);
}
.compliance-signoff-section > header h4 {
  color: #3f2a6c;
  font-size: 16px;
}
.compliance-step-panel .keyword-table-wrap {
  overflow: hidden;
  border: 1px solid #e0e6f0;
  border-radius: 12px;
}
.compliance-step-panel .keyword-table th {
  color: #50607c;
  background: #f4f7fb;
  font-size: 12px;
  font-weight: 750;
}
.compliance-step-panel .keyword-table td {
  line-height: 1.55;
}
.compliance-step-panel .filter-risk-group {
  padding-top: 4px;
}
.compliance-step-panel .filter-risk-group h5 {
  margin: 12px 0 9px;
  color: #293752;
  font-size: 14px;
}
.compliance-step-panel .risk-list {
  gap: 10px;
}
.compliance-step-panel .risk-item {
  padding: 13px 14px;
  border: 1px solid transparent;
  border-left-width: 3px;
  line-height: 1.6;
}
.compliance-step-panel .risk-block {
  border-color: #f1cbd0;
}
.compliance-step-panel .risk-caution {
  border-color: #ead9a8;
}
.compliance-step-panel .risk-replace {
  border-color: #c8dfef;
}
.compliance-step-panel .risk-pass {
  border-color: #c7e6d7;
}
.compliance-ticket {
  display: grid;
  gap: 6px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f7f8fb;
  font-size: 12px;
}
.compliance-ticket header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.compliance-ticket p {
  margin: 0;
}
.ticket-answer {
  padding: 6px 9px;
  border-radius: 7px;
  background: #edf9f4;
}
.compliance-record {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  overflow: hidden;
  border: 1px solid #dfe5f0;
  border-radius: 12px;
  background: #dfe5f0;
  font-size: 12px;
}
.compliance-record > div {
  min-width: 0;
  padding: 11px 13px;
  background: rgba(255, 255, 255, 0.96);
  line-height: 1.6;
}
.compliance-record b {
  display: inline-block;
  min-width: 84px;
  color: #596780;
  font-weight: 700;
}
.compliance-sign-form {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  align-items: center;
  padding: 16px;
  border: 1px solid #e1d9f0;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.78);
}
.compliance-signoff-section .zr-confirm-checks {
  padding: 15px 16px;
  border: 1px solid #e5def1;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.72);
}
.compliance-signoff-section .zr-confirm-checks > b {
  display: block;
  margin-bottom: 9px;
  color: #3f2a6c;
  line-height: 1.6;
}
.compliance-signoff-section .zr-confirm-checks-grid {
  gap: 3px 18px;
}
.compliance-signoff-section .risk-item {
  margin-top: 10px;
}
.zr-confirm-checks {
  margin: 10px 0;
}
.zr-confirm-checks-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 6px;
}
.zr-confirm-checks-grid .v-chip {
  justify-self: start;
  max-width: 100%;
}
.zr-confirm-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 10px;
}
.zr-confirm-btn {
  justify-self: start;
  min-height: 40px;
}
.zr-confirm-hint {
  color: rgb(var(--v-theme-warning));
}
.zr-confirm-hint--done {
  color: rgb(var(--v-theme-success));
}
@media (max-width: 760px) {
  .zr-confirm-checks-grid {
    grid-template-columns: 1fr;
  }
}
.compliance-sign-form .v-checkbox {
  grid-column: 1 / -1;
}
.approval-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin-top: 20px;
}
.approval-grid article {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 15px;
  border: 1px solid var(--pharma-border);
  border-radius: 13px;
}
.approval-grid article span {
  grid-column: 2;
  color: var(--pharma-muted);
  font-size: 11px;
}
.approval-grid article .v-btn {
  grid-column: 3;
  grid-row: 1/3;
}
.approval-grid article.done {
  border-color: #bce4d0;
  background: #f2fbf6;
}
.final-sign-form {
  display: grid;
  gap: 10px;
}
.final-sign-fields {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  align-items: start;
}
.final-checklist-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}
.final-submit-bar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  flex-wrap: wrap;
  padding-top: 8px;
  border-top: 1px dashed rgba(0, 0, 0, 0.12);
}
.final-missing {
  color: rgb(var(--v-theme-warning));
  font-size: 13px;
}
.final-ready {
  color: rgb(var(--v-theme-success));
  font-size: 13px;
}
.final-checklist {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
}
.audit-chain-table {
  overflow-x: auto;
  margin-top: 8px;
}
.audit-chain-table table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.audit-chain-table th,
.audit-chain-table td {
  border: 1px solid #e3e6ec;
  padding: 6px 8px;
  text-align: left;
  vertical-align: top;
}
.audit-chain-table th {
  background: #f5f6f8;
  font-weight: 600;
  white-space: nowrap;
}
.audit-chain-table tr.gap td:first-child {
  border-left: 3px solid #f0a020;
}
.export-meta {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 12px;
  font-size: 13px;
}
.export-meta h5 {
  margin: 0 0 6px;
  font-size: 13px;
}
.export-meta ul {
  margin: 0;
  padding: 0;
  list-style: none;
}
.export-meta li {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
}
.export-meta p {
  margin: 0 0 6px;
}
.reuse-hint {
  color: #2f7a52;
}
.export-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.final-reviews {
  flex-basis: 100%;
  font-size: 12px;
}
.final-reviews p {
  margin: 4px 0 0;
  color: var(--pharma-muted);
}
.compliance-boundary {
  color: var(--pharma-muted);
  font-size: 11px;
}
.empty-state {
  padding: 40px 36px;
  border: 1.5px dashed #cfd6e4;
  border-radius: 16px;
  color: var(--pharma-muted);
  background: radial-gradient(
      100% 120% at 50% 0%,
      rgba(42, 82, 190, 0.05),
      transparent 60%
    ),
    var(--pharma-soft);
  box-shadow: inset 0 2px 6px rgba(20, 32, 56, 0.035);
  text-align: center;
}
.empty-state.compact {
  padding: 18px;
}
.filter-risk-group h5 {
  margin: 12px 0 8px;
  font-size: 13px;
  font-weight: 700;
}
.workflow-controls {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-top: 24px;
  padding: 18px 20px;
  border: 1px solid var(--pharma-border);
  border-radius: 16px;
  background: linear-gradient(180deg, var(--pharma-soft), rgb(var(--v-theme-surface)));
  box-shadow: var(--shadow-1);
}
.workflow-controls > div {
  display: flex;
  flex: 1;
  gap: 10px;
}
.workflow-controls > div:last-child {
  flex: none;
  align-items: center;
}
.history-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}
.history-heading-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.workspace-actions {
  justify-content: flex-end;
  margin: -20px 0 14px;
}
.history-card {
  position: relative;
  display: flex;
  flex-direction: column;
  border: 1px solid var(--pharma-border);
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
  box-shadow: var(--shadow-1);
  overflow: hidden;
  transition: transform 0.22s ease, box-shadow 0.22s ease,
    border-color 0.22s ease;
}
.history-card::before {
  content: "";
  position: absolute;
  inset: 0 0 auto;
  height: 3px;
  background: linear-gradient(90deg, var(--pharma-primary), var(--pharma-teal));
  opacity: 0;
  transition: opacity 0.22s ease;
}
.history-card:hover {
  border-color: rgba(42, 82, 190, 0.3);
  box-shadow: var(--shadow-3);
  transform: translateY(-3px);
}
.history-card:hover::before {
  opacity: 1;
}
.history-card-main {
  display: flex;
  width: 100%;
  padding: 18px 18px 14px;
  flex-direction: column;
  gap: 6px;
  border: 0;
  color: inherit;
  background: transparent;
  text-align: left;
  cursor: pointer;
}
.history-card-main > div {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: var(--pharma-primary);
}
.history-card-main span,
.history-card-main small {
  overflow: hidden;
  max-width: 100%;
  color: var(--pharma-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.history-card-actions {
  display: flex;
  gap: 8px;
  padding: 12px 18px 16px;
  border-top: 1px solid var(--pharma-border);
  background: var(--pharma-soft);
  flex-wrap: wrap;
}
.history-empty {
  padding: 36px;
  border: 1.5px dashed #cfd6e4;
  border-radius: 16px;
  color: var(--pharma-muted);
  background: var(--pharma-soft);
  text-align: center;
}
@media (max-width: 1250px) {
  .workflow-strip {
    grid-template-columns: repeat(4, 1fr);
  }
  .hero-molecule {
    display: none;
  }
  .approval-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 900px) {
  .workspace-grid {
    grid-template-columns: 1fr;
  }
  .history-grid,
  .field-card-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .result-toolbar,
  .step-intro {
    align-items: flex-start;
    flex-direction: column;
  }
  .workflow-strip {
    margin: 0 0 28px;
  }
  .surface-card + .surface-card {
    border-left: 0;
    border-top: 1px solid var(--pharma-border);
  }
  .workflow-controls {
    flex-direction: column;
  }
}
@media (max-width: 650px) {
  .competitor-count-fields {
    grid-template-columns: 1fr;
  }
  .pharma-page {
    padding: 14px 12px 36px;
  }
  .hero-panel {
    padding: 24px 22px 30px;
    flex-direction: column;
    border-radius: 12px 12px 0 0;
  }
  .hero-state {
    min-width: 0;
    max-width: none;
    padding: 18px 0 0;
    border-top: 1px solid rgba(255, 255, 255, 0.24);
    border-left: 0;
  }
  .hero-state-step b {
    font-size: 40px;
  }
  .result-toolbar {
    margin: 0;
    padding: 0 0 18px;
  }
  .result-toolbar-step {
    width: auto;
    min-height: 0;
    padding-bottom: 8px;
    border-right: 0;
    border-bottom: 1px solid var(--pharma-border);
    align-items: flex-start;
  }
  .result-toolbar-step b {
    font-size: 22px;
  }
  .result-stats {
    flex-wrap: wrap;
  }
  .workflow-strip,
  .form-grid,
  .field-card-grid,
  .history-grid {
    grid-template-columns: 1fr;
  }
  .workflow-step:not(.active):not(.done) {
    display: none;
  }
  .surface-card,
  .result-section,
  .history-section {
    padding: 28px 6px;
  }
  .result-section {
    padding-bottom: calc(64px + env(safe-area-inset-bottom));
  }
  .upload-actions,
  .keyword-actions,
  .step-actions,
  .platform-picker,
  .workflow-controls > div {
    align-items: stretch;
    flex-direction: column;
  }
  .platform-picker {
    display: flex;
  }
  .batch-generator-panel {
    gap: 10px;
    padding: 16px 0;
    border-radius: 0;
  }
  .batch-generator-panel :deep(.v-text-field) {
    max-width: none !important;
  }
  .batch-report {
    padding: 0 0 20px;
    border-radius: 0;
  }
  .batch-report-hero {
    margin: 0 0 24px;
    padding: 24px 18px 21px;
  }
  .batch-report-hero h3 {
    font-size: 24px;
  }
  .batch-section-title {
    align-items: flex-start;
    margin-top: 24px;
    font-size: 16px;
    line-height: 1.55;
  }
  .batch-topic-group {
    padding: 14px 12px 10px;
  }
  .batch-topic-group li {
    padding-block: 10px;
  }
  .topic-time {
    display: block;
    width: 100%;
    margin: 7px 0 0 !important;
  }
  .batch-topic-actions,
  .batch-section-heading,
  .batch-platform-head {
    align-items: stretch;
    flex-direction: column;
  }
  .batch-topic-actions .v-btn,
  .batch-section-heading .v-btn,
  .batch-platform-head .v-btn {
    width: 100%;
  }
  .batch-platform-head > span:first-child {
    margin-right: 0;
  }
  .batch-sample {
    margin: 0;
    padding: 18px 0;
  }
  .batch-demo-body {
    padding: 8px 0 8px 13px;
  }
  .content-card {
    padding: 12px;
  }
  .content-card .risk-item-head,
  .content-card .risk-review {
    grid-template-columns: minmax(0, 1fr);
  }
  .content-card .risk-item-line,
  .content-card .risk-review {
    padding-left: 0;
  }
  .content-image-grid,
  .content-image-grid--current {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
    padding: 10px;
  }
  .current-content-image-action {
    width: 100%;
  }
  .keyword-actions .v-text-field {
    width: 100%;
  }
  .result-stats {
    width: 100%;
    overflow: auto;
  }
  .step-actions.split {
    align-items: stretch;
  }
  .risk-item-head,
  .risk-review,
  .compliance-sign-form,
  .compliance-record,
  .final-sign-fields {
    grid-template-columns: 1fr;
  }
  .risk-item-line,
  .risk-review {
    padding-left: 0;
  }
  .competitor-step-panel,
  .compliance-step-panel,
  .scene-step-panel {
    padding: 0 0 4px;
    border-radius: 0;
  }
  .competitor-step-panel > .step-intro,
  .compliance-step-panel > .step-intro,
  .scene-step-panel > .step-intro {
    margin: 0 0 22px;
    padding: 0 0 16px 14px;
    border-radius: 0;
  }
  .compliance-section {
    padding: 16px 14px;
  }
  .compliance-sign-form {
    padding: 12px;
  }
  .scene-translation-board { padding: 18px 13px 14px; border-radius: 18px; }
  .scene-translation-title { padding-left: 12px; margin-bottom: 20px; font-size: 19px; }
  .scene-source-panel { padding: 14px; }
  .scene-translation-flow,
  .scene-review-row {
    grid-template-columns: 1fr;
  }
  .scene-review-row .v-btn-toggle {
    justify-self: start;
  }
  .scene-toolbar,
  .scene-toolbar-actions {
    align-items: stretch;
  }
  .scene-toolbar {
    flex-direction: column;
  }
  .scene-toolbar-actions {
    justify-content: flex-start;
  }
}
.literature-kb .v-select {
  margin-top: 4px;
}
</style>
