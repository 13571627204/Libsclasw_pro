<script setup lang="ts">
import { ref } from "vue";
import customerServiceQr from "@/assets/customer-service-qr.jpg";

defineProps<{ compact?: boolean }>();
const open = ref(false);
</script>

<template>
  <v-dialog v-model="open" max-width="360" aria-label="微信客服">
    <template #activator="{ props }">
      <v-btn
        v-bind="props"
        :class="{ 'mr-2 service-button': compact }"
        :rounded="compact ? 'pill' : undefined"
        :size="compact ? 'small' : 'default'"
        variant="tonal"
        color="primary"
        prepend-icon="mdi-face-agent"
      >
        {{ compact ? "客服" : "人工服务" }}
      </v-btn>
    </template>
    <v-card rounded="lg">
      <v-card-title class="d-flex align-center">
        微信客服
        <v-spacer />
        <v-btn icon="mdi-close" size="small" variant="text" aria-label="关闭" @click="open = false" />
      </v-card-title>
      <v-card-text class="text-center">
        <img class="service-qr" :src="customerServiceQr" alt="客服二维码" />
        <p class="mt-2">打开微信扫一扫，添加客服</p>
      </v-card-text>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.service-button {
  min-height: 36px;
  font-size: 14px;
  letter-spacing: 0;
}
.service-qr {
  display: block;
  box-sizing: border-box;
  width: 100%;
  max-width: 312px;
  height: auto;
  margin: auto;
  padding: 24px;
  background: #fff;
  border-radius: 12px;
}
</style>
