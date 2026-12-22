<template>
  <div class="pa-4">
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{ error }}</v-alert>
    <v-alert v-if="saved" type="success" variant="tonal" class="mb-3">密钥已加密保存</v-alert>
    <v-text-field v-model="justKey" label="JustOneAPI 密钥" type="password" autocomplete="new-password" :disabled="loading || saving" :placeholder="state.just_api_key_set ? '已保存，留空保留原密钥' : '输入 JustOneAPI 密钥'" />
    <v-text-field v-model="tikhubKey" label="TikHub API 密钥" type="password" autocomplete="new-password" :disabled="loading || saving" :placeholder="state.tikhub_api_key_set ? '已保存，留空保留原密钥' : '输入 TikHub API 密钥'" />
    <v-text-field v-model="tikKey" label="TikAPI 密钥（独立保存）" type="password" autocomplete="new-password" :disabled="loading || saving" :placeholder="state.tik_api_key_set ? '已保存，留空保留原密钥' : '输入 TikAPI 密钥'" />
    <p class="text-caption text-medium-emphasis mb-3">密钥分别加密保存，对所有配置文件生效。抖音、小红书、淘宝/天猫和京东竞品采集使用 JustOneAPI。TikHub 用于深度社交采集和备用补采。TikAPI 单独保存，当前未接入业务接口。</p>
    <div class="d-flex ga-2 flex-wrap align-center">
      <v-btn color="primary" :loading="saving" :disabled="loading || (!justKey.trim() && !tikhubKey.trim() && !tikKey.trim())" @click="save">加密保存密钥</v-btn>
      <v-btn v-if="state.just_api_key_set" variant="text" :disabled="saving || loading" @click="remove('just_api_key')">清除 Just API</v-btn>
      <v-btn v-if="state.tikhub_api_key_set" variant="text" :disabled="saving || loading" @click="remove('tikhub_api_key')">清除 TikHub</v-btn>
      <v-btn v-if="state.tik_api_key_set" variant="text" :disabled="saving || loading" @click="remove('tik_api_key')">清除 TikAPI</v-btn>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { apiV1Client } from '@/api/http';

const state = ref({ just_api_key_set: false, tik_api_key_set: false, tikhub_api_key_set: false });
const justKey = ref('');
const tikKey = ref('');
const tikhubKey = ref('');
const loading = ref(true);
const saving = ref(false);
const saved = ref(false);
const error = ref('');
function message(e: unknown) {
  const failure = e as { response?: { data?: { message?: string } }; message?: string };
  return failure?.response?.data?.message || failure?.message || String(e);
}
async function load() {
  loading.value = true;
  try { state.value = (await apiV1Client.get('/commerce-api/config')).data.data; }
  catch (e) { error.value = message(e); }
  finally { loading.value = false; }
}
async function persist(body: Record<string, string>) {
  saving.value = true; saved.value = false; error.value = '';
  try {
    state.value = (await apiV1Client.put('/commerce-api/config', body)).data.data;
    justKey.value = ''; tikKey.value = ''; tikhubKey.value = ''; saved.value = true;
  } catch (e) { error.value = message(e); }
  finally { saving.value = false; }
}
async function save() {
  const body: Record<string, string> = {};
  if (justKey.value.trim()) body.just_api_key = justKey.value.trim();
  if (tikKey.value.trim()) body.tik_api_key = tikKey.value.trim();
  if (tikhubKey.value.trim()) body.tikhub_api_key = tikhubKey.value.trim();
  await persist(body);
}
async function remove(field: string) { await persist({ [field]: '' }); }
onMounted(load);
</script>
