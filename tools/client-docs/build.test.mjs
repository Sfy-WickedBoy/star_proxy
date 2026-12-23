import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import vm from 'node:vm';
import { createHash } from 'node:crypto';
import { JSDOM, VirtualConsole } from 'jsdom';
import { build, pages, root, escapeHtml, modelCatalog, assetOperations, vegaMaterialOperations, supplierCatalog } from './build.mjs';
import { supplierModels, supplierPageId, supplierGroups } from './supplier-guides.mjs';
import { modelGuide } from './model-guides.mjs';
import { curlSamples } from './code-samples.mjs';

const internalModels = JSON.parse(await readFile(path.join(root, 'tools/client-docs/models.json'), 'utf8'));
test('video JavaScript clients guide users on missing and invalid IDs without retrying', async () => {
  const shell = 'curl -X POST "$BASE_URL/api/v3/contents/generations/tasks" -d \'{"safety_identifier":"user-test"}\'';
  const script = curlSamples(shell).find(sample => sample.language === 'javascript').text;
  for (const [code, help] of [['safety_identifier_required', /补充 safety_identifier/],
    ['safety_identifier_invalid', /核对 safety_identifier/], ['safety_identifier_rate_limited', /保留原脱敏 ID/]]) {
    let calls = 0;
    const context = vm.createContext({
      process: { env: { API_KEY: 'mock' } },
      fetch: async () => { calls++; return { ok: false, json: async () => ({ error: { code } }) }; },
    });
    await assert.rejects(new vm.Script('(async () => {\n' + script + '\n})()').runInContext(context), help);
    assert.equal(calls, 1);
  }
});

test('domestic image and video guides describe current Ark models and limits', () => {
  const ark = internalModels.filter(item => item.defaultProvider === 'volcengine_ark');
  const images = ark.filter(item => item.modality === 'image');
  assert.deepEqual(images.map(item => item.id).sort(), ['doubao-seedream-4.0', 'doubao-seedream-5.0-pro']);
  const seedream = images.find(item => item.id === 'doubao-seedream-4.0');
  assert.equal(seedream.capabilities.maxInputImages, 14);
  assert.equal(seedream.capabilities.maxTotalImages, 15);
  const guide = modelGuide(seedream, {});
  assert.match(guide, /最多 14 张参考图/);
  assert.match(guide, /参考图和生成图合计不超过 15 张/);
  assert.doesNotMatch(guide, /最多 10 张参考图/);
  const videos = ark.filter(item => item.modality === 'video');
  for (const id of ['doubao-seedance-2.6', 'doubao-seedance-2.5-flash']) {
    const model = videos.find(item => item.id === id);
    assert.ok(model, id);
    const videoGuide = modelGuide(model, {});
    assert.match(videoGuide, /omni_reference_task_type/);
    assert.doesNotMatch(videoGuide, /Idempotency-Key: seedance-draft/);
  }
  for (const model of videos) {
    assert.doesNotMatch(model.id, /seedance-1\./);
    const videoGuide = modelGuide(model, {});
    assert.match(videoGuide, /不支持 frames/);
    const resolution = videoGuide.match(/"resolution":\s*"([^"]+)"/)?.[1];
    assert.ok(model.capabilities.resolutions.includes(resolution), model.id);
  }
});

test('domestic Seedance Draft has distinct idempotency keys and no repeated inherited fields', () => {
  const model = internalModels.find(item => item.id === 'doubao-seedance-2.5');
  assert.equal(model.capabilities.draft, true);
  const guide = modelGuide(model, {});
  assert.match(guide, /Idempotency-Key: seedance-draft-001/);
  assert.match(guide, /Idempotency-Key: seedance-final-001/);
  const requests = [...guide.matchAll(/```bash\n([\s\S]*?)```/g)].flatMap(match => {
    const raw = match[1].match(/-d '([\s\S]+)'/)?.[1] ?? match[1].match(/-d "([\s\S]+)"/)?.[1]?.replaceAll('\\"', '"');
    return raw ? [JSON.parse(raw)] : [];
  });
  const draft = requests.find(body => body.draft === true);
  const final = requests.find(body => body.content?.[0]?.type === 'draft_task');
  assert.equal(draft.resolution, '480p');
  assert.equal(final.resolution, '1080p');
  assert.deepEqual(Object.keys(final).sort(), ['content', 'model', 'resolution', 'safety_identifier']);
  assert.equal(draft.safety_identifier, 'userid-7f2a94bc51e8');
  assert.equal(final.safety_identifier, draft.safety_identifier);
  for (const item of internalModels.filter(item => item.id.startsWith('dreamina-seedance'))) {
    assert.notEqual(item.capabilities.draft, true);
  }
});

test('domestic video guides distinguish the output audio switch from audio input', () => {
  for (const model of internalModels.flatMap(supplierModels).filter(item => item.modality === 'video' && item.provider === 'volcengine_ark')) {
    const row = modelGuide(model, {}).split('\n').find(line => line.includes('| `generate_audio` |'));
    assert.ok(row, model.id);
    assert.match(row, model.capabilities.generateAudio ? /false 生成无声视频/ : /不支持该字段，请省略/, model.id);
  }
});

test('only domestic Ark video guides include a per-user identifier', () => {
  for (const model of internalModels.flatMap(supplierModels).filter(item => item.modality === 'video')) {
    const guide = modelGuide(model, {});
    if (model.provider === 'volcengine_ark') {
      assert.match(guide, /新建企业项目默认必填/, model.id);
      assert.match(guide, /个人工作台默认自动补齐，始终按个人账号识别/, model.id);
      assert.match(guide, /用户标识优先于出口 IP/, model.id);
      assert.match(guide, /arkVideoSafetyRequired/, model.id);
      assert.match(guide, /"safety_identifier": "userid-7f2a94bc51e8"/, model.id);
      assert.match(guide, /videos\.md#视频用户标识/, model.id);
    } else {
      assert.doesNotMatch(guide, /safety_identifier/, model.id);
    }
  }
});

const html = await build();
function reader(t, options = {}) {
  const errors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on('jsdomError', error => errors.push(error.message));
  let dom = new JSDOM(html, {
    url: options.url || 'file:///docs/CLIENT_API.html', runScripts: 'dangerously', virtualConsole,
    beforeParse(window) {
      window.scrollTo = () => {};
      window.HTMLElement.prototype.scrollIntoView = () => {};
      options.beforeParse?.(window);
    },
  });
  t.after(async () => {
    dom.window.close();
    dom = null;
    // Let jsdom release queued hashchange and details toggle events before
    // constructing another copy of the entire offline model catalog.
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(errors, []);
  });
  return dom.window;
}

test('HTML is deterministic, self-contained, and both delivery copies are current', async () => {
  assert.equal(html, await build());
  const standalone = await readFile(path.join(root, 'backend/CLIENT_API.html'), 'utf8');
  assert.equal(standalone, await readFile(path.join(root, 'public/docs/client-api.html'), 'utf8'));
  assert.equal(html, standalone.replace(/\r\n/g, '\n'));
  const version = createHash('sha256').update(html).digest('hex').slice(0, 16);
  assert.match(await readFile(path.join(root, 'app/client-docs-manifest.ts'), 'utf8'), new RegExp('client-api\\.html\\?v=' + version));
  const dom = new JSDOM(html);
  const documentVersion = (await readFile(path.join(root, 'backend/CLIENT_API.md'), 'utf8')).match(/^版本：([^\s·]+)/m)[1];
  assert.equal(dom.window.document.querySelector('.version').textContent, '文档 ' + documentVersion);
  assert.equal(dom.window.document.querySelectorAll('.docs-page').length, pages.length + supplierCatalog.length + assetOperations.length + vegaMaterialOperations.length);
  assert.equal(dom.window.document.querySelectorAll('script[src], link[rel="stylesheet"], iframe, form').length, 0);
  assert.match(dom.window.document.querySelector('meta[http-equiv]').content, /connect-src 'none'/);
  const ids = [...dom.window.document.querySelectorAll('[id]')].map(el => el.id);
  assert.equal(new Set(ids).size, ids.length);
  for (const link of dom.window.document.querySelectorAll('a[href^="#"]')) {
    assert.ok(dom.window.document.getElementById(decodeURIComponent(link.hash.slice(1))), link.href);
  }
  assert.match(escapeHtml('<script>"&'), /&lt;script&gt;&quot;&amp;/);
  dom.window.close();
});

test('brand uses the original embedded Ruichi logo without external image requests or cropping', async t => {
  const window = reader(t);
  const mark = window.document.querySelector('.brand-mark');
  const image = mark.querySelector('img');
  assert.ok(image);
  assert.equal(mark.textContent, '');
  assert.equal(image.alt, '瑞池传媒');
  assert.equal(image.width, 32);
  assert.equal(image.height, 48);
  assert.match(image.src, /^data:image\/png;base64,/);
  const original = await readFile(path.join(root, 'tools/client-docs/ruichi-logo.png'));
  assert.deepEqual(Buffer.from(image.src.split(',')[1], 'base64'), original);
  assert.equal(window.getComputedStyle(image).objectFit, 'contain');
  assert.equal(window.getComputedStyle(mark).backgroundColor, 'rgba(0, 0, 0, 0)');
  assert.equal(window.document.querySelectorAll('img:not([src^="data:"])').length, 0);
});

test('supplier then model navigation includes duplicate aliases without a channel isolation layer', t => {
  const window = reader(t);
  const { document } = window;
  assert.ok(supplierCatalog.length > 0);
  assert.ok(supplierCatalog.some(variant => variant.provider === "maxmodel"));
  for (const variant of supplierCatalog) {
      const id = supplierPageId(variant);
      window.location.hash = '#' + id;
      window.dispatchEvent(new window.HashChangeEvent('hashchange'));
      const page = document.querySelector('.docs-page:not([hidden])');
      assert.equal(page.id, id);
      assert.equal(page.dataset.label, variant.id);
      assert.equal(page.querySelector('h1').textContent, variant.id);
      assert.doesNotMatch(page.textContent, /供应商：|ModelTop 供应商|BytePlus 供应商/);
      assert.equal(page.dataset.provider, variant.provider);
      assert.ok(page.querySelector('.endpoint-bar'));
      const link = document.querySelector('[aria-current="page"]');
      let folder = link.closest('details');
      let count = 0;
      while (folder) { assert.equal(folder.open, true); count++; folder = folder.parentElement.closest('details'); }
      const groupedProvider = variant.provider.startsWith('volcengine_');
      assert.equal(count, 1);
      assert.equal(link.closest('.supplier-folder').dataset.supplier, variant.manufacturer);
      if (groupedProvider) assert.equal(link.closest('.provider-folder'), null);
      if (variant.provider === 'modeltop') {
        assert.ok(![...page.querySelectorAll('pre code')].some(code => code.textContent.includes('curl -X DELETE')));
        assert.ok(!page.textContent.includes('BytePlus 渠道不接受'));
      }
  }
  assert.equal(document.querySelectorAll('.supplier-folder').length, supplierGroups.length);
  assert.equal(document.querySelectorAll('.supplier-folder').length, 11);
  assert.equal(document.querySelector('.speech-folder'), null);
  const volcanoModelLinks = [...document.querySelectorAll('.supplier-folder[data-supplier="bytedance"] > div > .page-link')];
  assert.equal(volcanoModelLinks.filter(link => document.getElementById(link.dataset.page).dataset.provider === 'volcengine_speech').length, 3);
  assert.equal(document.querySelectorAll('.channel-folder').length, 0);
});

test('original material operations remain under Volcengine and deep links expand the supplier folder', t => {
  const window = reader(t);
  const { document } = window;
  const assets = document.querySelector('[data-supplier="bytedance"] .asset-folder');
  assert.equal(assets.closest('.supplier-folder').dataset.supplier, 'bytedance');
  assert.equal(assets.closest('.provider-folder'), null);
  assert.equal(document.querySelectorAll('.asset-folder').length, 2);
  for (const [id] of assetOperations) {
    const link = document.querySelector('.page-link[data-page="' + id + '"]');
    assert.equal(link.closest('.supplier-folder').dataset.supplier, 'bytedance');
    assert.equal(link.closest('.provider-folder'), null);
    const article = document.getElementById(id);
    assert.equal(article.dataset.provider, 'volcengine_ark');
    assert.match(article.textContent, /供应商：火山引擎/);
  }
  window.location.hash = '#asset-get';
  window.dispatchEvent(new window.HashChangeEvent('hashchange'));
  assert.equal(assets.open, true);
  assert.equal(assets.closest('.supplier-folder').open, true);
  assert.equal(document.querySelector('.docs-page:not([hidden])').id, 'asset-get');
});

test('retired Tencent VOD material routes display a local retirement notice', t => {
  const window = reader(t);
  const { document } = window;
  assert.equal(vegaMaterialOperations.length, 0);
  window.location.hash = '#vega-materials';
  window.dispatchEvent(new window.HashChangeEvent('hashchange'));
  const article = document.querySelector('.docs-page:not([hidden])');
  assert.equal(article.id, 'vega-materials');
  assert.match(article.textContent, /HTTP 410/);
  assert.match(article.textContent, /legacy_vod_retired/);
  assert.match(article.textContent, /不会调用腾讯云点播或\s*TokenHub/);
  assert.equal(document.querySelectorAll('[data-page^="vega-material-"]').length, 0);
});

test('JavaScript examples execute offline with matching URLs, headers, bodies and response readers', async () => {
  const dom = new JSDOM(html);
  try {
    const blocks = [...dom.window.document.querySelectorAll('.code-block')].filter(block => block.querySelector('pre[data-language="javascript"]'));
    assert.ok(blocks.length > 150);
    for (const block of blocks) {
      const shell = block.querySelector('pre[data-language="shell"] code').textContent;
      const script = block.querySelector('pre[data-language="javascript"] code').textContent;
      const body = shell.match(/-d '([\s\S]+)'/)?.[1] ?? shell.match(/-d "([\s\S]+)"/)?.[1]?.replaceAll('\\"', '"');
      const endpoint = shell.match(/"\$BASE_URL([^"]+)"/)[1].replace('$TASK_ID', 'mock-task').replace('$DRAFT_TASK_ID', 'vid_mock_draft');
      const method = shell.match(/-X (\w+)/)?.[1] || (body ? 'POST' : 'GET');
      const output = shell.match(/--output ([\w.-]+)/)?.[1];
      const expected = body ? JSON.parse(body.replaceAll('$DRAFT_TASK_ID', 'vid_mock_draft')) : undefined;
      const calls = [];
      const writes = [];
      const source = script.replace('const { writeFile } = await import("node:fs/promises");', 'const writeFile = mockWriteFile;');
      const context = vm.createContext({
        Buffer, process: { env: { API_KEY: 'mock-key', TASK_ID: 'mock-task', DRAFT_TASK_ID:'vid_mock_draft' }, stdout: { write() {} } }, console: { log() {} },
        mockWriteFile: async (file, bytes) => { writes.push([file, bytes.toString()]); },
        fetch: async (url, options) => {
          calls.push({ url, options });
          return {
            ok: true, status: method === 'DELETE' ? 204 : 200,
            json: async () => { assert.notEqual(method, 'DELETE'); assert.ok(!output); assert.ok(!expected?.stream); return {}; },
            arrayBuffer: async () => Buffer.from('mock-audio'),
            body: (async function* () { assert.equal(expected?.stream, true); yield Buffer.from('data: [DONE]\n\n'); })(),
          };
        },
      });
      await new vm.Script('(async () => {\n' + source + '\n})()').runInContext(context);
      assert.equal(calls.length, 1);
      assert.equal(calls[0].url, 'https://api.richbest.cn' + endpoint);
      assert.equal(calls[0].options.method, method);
      assert.equal(calls[0].options.headers.Authorization, 'Bearer mock-key');
      assert.deepEqual(calls[0].options.body ? JSON.parse(calls[0].options.body) : undefined, expected);
      assert.deepEqual(writes, output ? [[output, 'mock-audio']] : []);
    }
  } finally { dom.window.close(); }
});

test('every model and original asset operation has a dedicated navigable reference', t => {
  const window = reader(t);
  const { document } = window;
  for (const model of modelCatalog) {
    const id = 'model-' + model.id;
    const article = document.getElementById(id);
    assert.ok(article, model.id);
    assert.ok(article.querySelector('.endpoint-bar'), model.id);
    assert.match(article.textContent, /请求|参数/);
    assert.match(article.textContent, /响应|结果/);
    assert.ok([...document.querySelectorAll('.page-link')].some(link => link.dataset.page === id));
  }
  for (const [id, , , method, endpoint] of assetOperations) {
    const article = document.getElementById(id);
    assert.ok(article, id);
    assert.equal(article.querySelector('.endpoint-bar .method').textContent, method);
    assert.equal(article.querySelector('.endpoint-bar code').textContent, endpoint);
  }
  window.location.hash = '#model-gpt-image-2.5-flare';
  window.dispatchEvent(new window.HashChangeEvent('hashchange'));
  const active = document.querySelector('[aria-current="page"]');
  assert.equal(active.dataset.page, 'model-gpt-image-2.5-flare');
  assert.equal(active.closest('details').open, true);
  window.location.hash = '#asset-get';
  window.dispatchEvent(new window.HashChangeEvent('hashchange'));
  assert.equal(document.querySelector('.docs-page:not([hidden])').id, 'asset-get');
});

test('navigation and deep links show only the requested page', t => {
  const window = reader(t, { url: 'file:///docs/CLIENT_API.html#images--gpt-image-与渠道差异' });
  const { document } = window;
  assert.equal(document.querySelector('.docs-page:not([hidden])').id, 'images');
  assert.equal(document.querySelector('[aria-current="page"]').dataset.page, 'images');
  assert.ok(document.querySelector('#toc a[href="#images--创建图片"]'));
  assert.doesNotMatch(document.documentElement.outerHTML, /seedance|contents\/generations\/tasks|异步视频/i);
  window.location.hash = '#videos';
  window.dispatchEvent(new window.HashChangeEvent('hashchange'));
  assert.equal(document.querySelector('.docs-page:not([hidden])').id, 'start');
  window.location.hash = '#not-a-real-page';
  window.dispatchEvent(new window.HashChangeEvent('hashchange'));
  assert.equal(document.querySelector('.docs-page:not([hidden])').id, 'start');
});

test('quick start leads with three steps and the outline follows manual scrolling without changing the URL', t => {
  const window = reader(t);
  const { document } = window;
  const start = document.getElementById('start');
  const steps = [...start.querySelectorAll('h3[data-step]')];
  assert.equal(start.querySelector('h2').textContent, '快速开始');
  assert.deepEqual(steps.map(h => [h.dataset.step, h.textContent]), [
    ['1', '准备业务 Key'], ['2', '查询可用模型和价格'], ['3', '发起第一次模型调用'],
  ]);
  assert.equal(start.querySelector('a[href="#start"]'), null);
  assert.ok(start.querySelector('td .method-post'));
  const toc = document.getElementById('toc');
  assert.equal(toc.parentElement.open, true);
  assert.deepEqual([...toc.querySelectorAll('.sub')].slice(0, 3).map(a => a.textContent), steps.map(h => h.textContent));

  // jsdom has no layout engine. Simulate headings passing under the sticky header.
  const sections = [...start.querySelectorAll('h2, h3')];
  document.documentElement.style.scrollPaddingTop = '82px';
  sections[0].style.scrollMarginTop = '0px';
  let offset = 0;
  sections.forEach((h, i) => { h.getBoundingClientRect = () => ({ top: i * 300 + 82 - offset }); });
  for (const target of [steps[1], document.getElementById('start--按模型查阅'), steps[0]]) {
    offset = sections.indexOf(target) * 300;
    window.dispatchEvent(new window.Event('scroll'));
    assert.deepEqual([...toc.querySelectorAll('[aria-current="location"]')].map(a => a.textContent), [target.textContent]);
    assert.equal(window.location.hash, '');
  }
});

test('narrow screens can open the page outline and jump to a section before returning to a wide layout', t => {
  let media;
  const window = reader(t, { beforeParse(w) {
    media = new w.EventTarget();
    media.matches = true;
    w.matchMedia = () => media;
  } });
  const { document } = window;
  const outline = document.querySelector('.toc');
  assert.equal(outline.hidden, false);
  assert.equal(outline.open, false);
  outline.querySelector('summary').click();
  assert.equal(outline.open, true);
  const target = outline.querySelector('a[href="#start--按模型查阅"]');
  window.location.hash = target.hash;
  window.dispatchEvent(new window.HashChangeEvent('hashchange'));
  assert.equal(outline.open, false);
  assert.equal(target.getAttribute('aria-current'), 'location');
  media.matches = false;
  media.dispatchEvent(new window.Event('change'));
  assert.equal(outline.open, true);
  assert.equal(document.querySelector('.docs-page:not([hidden])').id, 'start');
});

test('section navigation keeps the current page and repeat selections close the mobile menu', t => {
  const scrolls = [];
  const window = reader(t, {
    url: 'file:///docs/CLIENT_API.html#images',
    beforeParse(w) {
      w.scrollTo = options => scrolls.push(options.behavior);
      w.HTMLElement.prototype.scrollIntoView = options => scrolls.push(options.behavior);
    },
  });
  const { document } = window;
  assert.equal(scrolls.at(-1), 'instant');
  const section = document.querySelector('#toc a');
  window.location.hash = section.hash;
  window.dispatchEvent(new window.HashChangeEvent('hashchange'));
  assert.equal(scrolls.at(-1), 'auto');
  assert.equal(section.getAttribute('aria-current'), 'location');
  document.getElementById('menu').click();
  section.click();
  assert.equal(document.getElementById('menu').getAttribute('aria-expanded'), 'false');
  assert.equal(document.activeElement.id, 'main');
  document.querySelector('.skip-link').click();
  assert.equal(window.location.hash, section.hash);
  assert.equal(document.querySelector('.docs-page:not([hidden])').id, 'images');
});

test('search covers body, model names, routes, and error codes without injecting markup', t => {
  const window = reader(t);
  const { document } = window;
  const search = document.getElementById('search');
  for (const query of ['GPT-IMAGE-2.5-FLARE', '/v1/audio/speech', 'idempotency_outcome_unknown', '30 秒']) {
    search.value = query;
    search.dispatchEvent(new window.Event('input'));
    assert.ok(document.querySelectorAll('#search-results a').length > 0, query);
    assert.equal(document.getElementById('navigation').hidden, true);
  }
  search.value = '<img src=x onerror=alert(1)>';
  search.dispatchEvent(new window.Event('input'));
  assert.equal(document.querySelectorAll('#search-results img').length, 0);
  assert.match(document.getElementById('search-status').textContent, /没有匹配/);
  search.value = '';
  search.dispatchEvent(new window.Event('input'));
  assert.equal(document.getElementById('navigation').hidden, false);
});

test('code copy preserves source exactly and reports success', async t => {
  let copied;
  const window = reader(t, { beforeParse(w) {
    Object.defineProperty(w.navigator, 'clipboard', { value: { writeText: async text => { copied = text; } } });
  }});
  const block = window.document.querySelector('.code-block');
  block.querySelector('.copy-code').click();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(copied, block.querySelector('code').textContent);
  assert.equal(window.document.getElementById('toast').textContent, '代码已复制');
});

test('language tabs copy the selected example and JavaScript examples parse', async t => {
  let copied = '';
  const window = reader(t, { beforeParse(w) {
    Object.defineProperty(w.navigator, 'clipboard', { value: { writeText: async value => { copied = value; } } });
  }});
  const { document } = window;
  for (const code of document.querySelectorAll('pre[data-language="javascript"] code')) {
    assert.doesNotThrow(() => new vm.Script('(async () => {\n' + code.textContent + '\n})'));
  }
  const block = document.querySelector('.code-block:has(.code-tab)');
  block.querySelector('[data-language="python"]').click();
  assert.equal(block.querySelector('pre:not([hidden])').dataset.language, 'python');
  block.querySelector('.copy-code').click();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(copied, block.querySelector('pre[data-language="python"] code').textContent);
  assert.match(copied, /urllib.request/);
  block.querySelector('.code-tab[aria-selected="true"]').focus();
  document.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'ArrowLeft' }));
  assert.equal(block.querySelector('pre:not([hidden])').dataset.language, 'javascript');
});

test('offline clipboard fallback, failure feedback, menu, keyboard, and print', async t => {
  let prints = 0;
  const window = reader(t, { beforeParse(w) {
    w.print = () => { prints++; };
    w.document.execCommand = () => false;
  }});
  const { document } = window;
  document.querySelector('.copy-code').click();
  await new Promise(resolve => setImmediate(resolve));
  assert.match(document.getElementById('toast').textContent, /复制失败/);
  assert.equal(document.querySelector('textarea'), null);
  document.getElementById('menu').click();
  assert.equal(document.getElementById('menu').getAttribute('aria-expanded'), 'true');
  document.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Escape' }));
  assert.equal(document.getElementById('menu').getAttribute('aria-expanded'), 'false');
  document.getElementById('menu').focus();
  document.dispatchEvent(new window.KeyboardEvent('keydown', { key: '/' }));
  assert.equal(document.activeElement.id, 'search');
  document.getElementById('print').click();
  assert.equal(prints, 1);
});

test('模型目录按模型厂商分组并区分相同模型的渠道版本', t => {
  const { document } = reader(t);
  const folder = id => document.querySelector('.supplier-folder[data-supplier="' + id + '"]');
  assert.ok(folder('zhipu').querySelector('[data-page="model-glm-5.2"]'));
  assert.ok(folder('deepseek').querySelector('[data-page="model-deepseek-v4.1-flash"]'));
  for (const version of ['1017', '1214']) {
    assert.ok(folder('deepseek').querySelector('[data-page="model-deepseek-v4.1-flash-' + version + '"]'));
  }
  assert.ok(folder('deepseek').querySelector('[data-page="model-deepseek-v4-pro-deepseek"]'));
  assert.ok(!folder('bytedance').querySelector('[data-page="model-dreamina-seedance-2.5"]'));
  assert.ok(!folder('bytedance').querySelector('[data-page="model-dreamina-seedance-2.5-modeltop"]'));
  assert.ok(folder('openai').querySelector('[data-page="model-gpt-image-2"]'));
});
