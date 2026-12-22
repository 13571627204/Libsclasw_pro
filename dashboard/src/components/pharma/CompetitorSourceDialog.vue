<template>
  <v-dialog
    :model-value="true"
    max-width="660"
    scrollable
    aria-labelledby="competitor-source-title"
    @update:model-value="
      (value) => {
        if (!value) emit('close');
      }
    "
  >
    <v-card class="source-preview">
      <v-card-title class="d-flex align-center justify-space-between">
        <span id="competitor-source-title">采集快照</span>
        <v-btn
          data-view-allowed
          icon="mdi-close"
          variant="text"
          size="small"
          aria-label="关闭预览"
          @click="emit('close')"
        />
      </v-card-title>
      <v-divider />
      <v-card-text>
        <div class="source-meta">
          <v-chip size="small" color="primary"
            >{{ platform }} · {{ kind }}</v-chip
          >
          <span>{{ item.item_id }}</span>
          <span v-if="collected">采集于 {{ collected }}</span>
        </div>
        <h3 v-if="item.title">{{ item.title }}</h3>
        <p v-if="item.text && item.text !== item.title" class="source-body">
          {{ item.text }}
        </p>
        <p v-if="!item.text && !item.title" class="source-body">
          本条样本未保存正文。
        </p>
        <div v-if="item.author" class="source-meta">
          发布者 {{ item.author }}
        </div>
        <div v-if="metrics.length" class="source-meta">
          <span v-for="metric in metrics" :key="metric">{{ metric }}</span>
        </div>
        <section v-if="product" class="source-panel">
          <strong v-if="context.parent"
            >对应商品 · {{ product.title || product.text }}</strong
          >
          <div class="source-meta">
            <span v-if="product.brand">{{ product.brand }}</span>
            <span>规格 {{ product.spec || "未提供" }}</span>
            <span>采集价 {{ price }}</span>
            <span v-if="product.sales != null">销量 {{ product.sales }}</span>
            <span v-if="product.price_source"
              >价格来自{{ displaySource(product.price_source) }}</span
            >
          </div>
        </section>
        <section v-else-if="context.parent" class="source-panel">
          <strong>对应帖子 / 笔记</strong>
          <p class="source-body">
            {{ context.parent.title || context.parent.text }}
          </p>
          <p
            v-if="
              context.parent.title &&
              context.parent.text !== context.parent.title
            "
            class="source-body"
          >
            {{ context.parent.text }}
          </p>
        </section>
        <section v-if="context.related.length" class="source-panel">
          <strong>已采集评论（{{ context.related.length }}）</strong>
          <div
            v-for="row in context.related"
            :key="row.item_id"
            class="source-comment"
          >
            <div class="source-meta">
              <span>{{ row.item_id }}</span>
              <span v-if="row.likes != null">{{ row.likes }} 赞</span>
            </div>
            <p class="source-body">{{ row.text || row.title }}</p>
          </div>
        </section>
        <p class="source-meta">
          快照仅展示采集时保存的内容，可能有截断。{{
            href ? "访问平台原页可能需要登录。" : "未保存可用的原页链接。"
          }}
        </p>
      </v-card-text>
      <v-divider />
      <v-card-actions class="flex-wrap">
        <v-btn
          v-if="href"
          data-view-allowed
          :href="href"
          target="_blank"
          rel="noopener noreferrer"
          color="primary"
          append-icon="mdi-open-in-new"
        >
          {{ linkLabel }}
        </v-btn>
        <v-spacer />
        <v-btn
          data-view-allowed
          variant="tonal"
          color="primary"
          @click="emit('close')"
          >关闭</v-btn
        >
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { CompetitorItem } from "@/api/pharmaTranslator";
import {
  displaySource,
  platformSource,
  sourceContext,
} from "@/utils/competitorSource";

const props = defineProps<{
  item: CompetitorItem;
  items: CompetitorItem[];
  platform: string;
  kind: string;
  collected: string;
}>();
const emit = defineEmits<{ (event: "close"): void }>();
const context = computed(() => sourceContext(props.item, props.items));
const href = computed(() => platformSource(props.item, context.value.parent));
const linkLabel = computed(() => {
  if (props.item.kind === "product" || props.item.kind === "review")
    return "打开商品页";
  if (href.value.startsWith("https://www.xiaohongshu.com/search_result?"))
    return "在小红书搜索";
  return "打开平台原页";
});
const product = computed(() =>
  props.item.kind === "product"
    ? props.item
    : context.value.parent?.kind === "product"
    ? context.value.parent
    : undefined,
);
const price = computed(() => {
  const value = product.value?.price;
  return value && Number.isFinite(value) && value > 0
    ? "¥" + value.toFixed(2)
    : "未提供";
});
const metrics = computed(() => {
  const { likes, comments, shares, collects, heat } = props.item;
  return Object.entries({
    点赞: likes,
    评论: comments,
    分享: shares,
    收藏: collects,
    热度: heat,
  })
    .filter(([, value]) => value != null)
    .map(([label, value]) => label + " " + value);
});
</script>

<style scoped>
.source-preview {
  overflow-wrap: anywhere;
}
.source-preview h3 {
  font-size: 17px;
  line-height: 1.55;
}
.source-meta {
  display: flex;
  gap: 6px 14px;
  align-items: center;
  flex-wrap: wrap;
  margin: 8px 0;
  color: rgba(var(--v-theme-on-surface), 0.72);
  font-size: 13px;
}
.source-body {
  white-space: pre-wrap;
  line-height: 1.75;
  margin: 8px 0;
}
.source-panel {
  padding: 12px 16px;
  border-radius: 10px;
  margin: 16px 0;
  background: rgba(var(--v-theme-primary), 0.05);
}
.source-comment {
  margin-top: 10px;
  border-top: 1px solid rgba(var(--v-theme-on-surface), 0.12);
}
</style>
