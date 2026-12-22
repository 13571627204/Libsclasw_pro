import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import ts from 'typescript';
import { createMemoryHistory, createRouter } from 'vue-router';

async function loadTypeScriptModule(path) {
  const source = await readFile(new URL(path, import.meta.url), 'utf8');
  const routeConstantsUrl = new URL('../src/router/routeConstants.mjs', import.meta.url).href;
  const { outputText } = ts.transpileModule(
    source.replace("'./routeConstants.mjs'", JSON.stringify(routeConstantsUrl)),
    { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } },
  );
  return import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`);
}

const { default: sidebarItems } = await loadTypeScriptModule('../src/layouts/full/vertical-sidebar/sidebarItem.ts');
const { default: mainRoutes } = await loadTypeScriptModule('../src/router/MainRoutes.ts');

test('sidebar removes commerce navigation and preserves existing entries', () => {
  const allItems = [...sidebarItems];
  for (const item of allItems) allItems.push(...(item.children ?? []));
  assert.equal(allItems.some(({ to, title }) => to === '/commerce-api' || title === '电商商品 API'), false);
  for (const path of [
    '/welcome', '/platforms', '/providers', '/config', '/extension#skills',
    '/extension#components', '/knowledge-base', '/pharma-translator',
    '/persona', '/cron', '/console',
  ]) {
    assert.ok(allItems.some(({ to }) => to === path), `Missing sidebar entry ${path}`);
  }
});

test('old commerce URL redirects to configuration without loading a removed page', async () => {
  const commerceRoute = mainRoutes.children.find(({ path }) => path === '/commerce-api');
  assert.equal(commerceRoute.redirect, '/config');
  assert.equal(commerceRoute.component, undefined);
  assert.equal(mainRoutes.children.some(({ name }) => name === 'CommerceApi'), false);
  await assert.rejects(readFile(new URL('../src/views/CommerceApiPage.vue', import.meta.url)), { code: 'ENOENT' });

  const router = createRouter({
    history: createMemoryHistory(),
    routes: mainRoutes.children.map((route) => ({
      ...route,
      ...(route.component ? { component: { render: () => null } } : {}),
    })),
  });
  await router.push('/commerce-api');
  assert.equal(router.currentRoute.value.path, '/config');
  assert.equal(router.currentRoute.value.name, 'Configs');
  for (const path of ['/providers', '/pharma-translator', '/persona', '/cron', '/console', '/knowledge-base']) {
    assert.ok(router.resolve(path).matched.length > 0, `Missing route ${path}`);
  }
});

test('configuration keeps encrypted credential controls without removed links', async () => {
  const credentials = await readFile(new URL('../src/components/config/CommerceApiCredentials.vue', import.meta.url), 'utf8');
  const config = await readFile(new URL('../src/components/shared/AstrBotConfigV4.vue', import.meta.url), 'utf8');
  assert.match(credentials, /label="JustOneAPI 密钥" type="password"/);
  assert.match(credentials, /label="TikHub API 密钥" type="password"/);
  assert.match(credentials, /label="TikAPI 密钥（独立保存）" type="password"/);
  assert.match(credentials, /apiV1Client\.put\('\/commerce-api\/config', body\)/);
  assert.doesNotMatch(credentials, /商品查询|API 使用指南|to="\/commerce-api"/);
  assert.match(config, /<CommerceApiCredentials\b/);
  assert.match(config, /image_caption_prompt/);
});
