import assert from "node:assert/strict";
import { mkdtemp, readFile, readdir, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { JSDOM } from "jsdom";
import { renderPublicPages } from "./build-public.mjs";
import { readPublicCatalog, validateCatalog } from "./public-catalog.mjs";

const origin = new URL(process.env.TOC_SITE_ORIGIN || "https://api.richbest.cn").origin;
const price = { metric: "input_tokens", dimension: null, unitSize: 1000, unit: "Token",
  listPriceYuan: "0.000000", effectivePriceYuan: "0.000000" };
const model = {
  id: "sample-1.0", displayName: '例子 <开源> "A" & $& </script><script>bad()</script>',
  modality: "text", manufacturer: "deepseek", capabilities: { chat: true }, prices: [price],
};
const fixture = {
  month: "2026-12", currency: "CNY", taxInclusive: false,
  data: [
    model, { ...model, id: "partial", displayName: "部分标价", prices: [], catalogSalesPrices: [price] },
    { ...model, id: "ref", displayName: "参考", prices: [], referencePrices: [
      { metric: "input_tokens", dimension: null, unitSize: 1000, unit: "Token", sourceMonth: "2026-10", unitPriceYuan: "1" },
    ] },
    ...Array.from({ length: 21 }, (_, i) => ({ ...model, id: `unp-${i}`, displayName: `无标价 ${i}`, prices: [] })),
  ],
};

test("拒绝项目折扣、私有字段、危险文件名、重复路径、空目录及无效数据", () => {
  for (const data of [
    [], [{ ...model, id: "../app" }], [{ ...model, id: "a/b" }], [model, { ...model, id: model.id.toUpperCase() }],
    [{ ...model, projectAccess: true }], [{ ...model, capabilities: { secret: "x" } }],
    [{ ...model, prices: [{ ...price, effectivePriceYuan: "1" }] }],
    [{ ...model, prices: [{ ...price, internal_route: "private" }] }],
    [{ ...model, requestLimits: { token: "private" } }], [{ ...model, displayName: "Bearer dummy" }],
    [{ ...model, releaseDate: "2026-02-30" }], [{ ...model, compatibilityOnly: "yes" }],
    [{ ...model, releaseDate: "2026-12-14", compatibilityOnly: true }],
  ]) assert.throws(() => validateCatalog({ ...fixture, data }));
});

async function checkCatalog(directory, catalog, base) {
  const read = path => readFile(join(directory, path), "utf8");
  const grid = new JSDOM(await read("models/index.html")).window;
  const urls = ["/workspace/", "/workspace/models/", "/workspace/docs/", "/workspace/studio/"].map(p => base + p);
  const links = new Set([...grid.document.querySelectorAll("a")].map(a => a.getAttribute("href")));
  const folder = await readdir(join(directory, "model-pages"));
  assert.equal(folder.length, catalog?.data.length ?? 0);
  if (catalog) {
    assert.doesNotMatch(grid.document.getElementById("root").textContent, /全部 0|模型加载中/);
    assert.deepEqual(JSON.parse(grid.document.getElementById("public-models").textContent), catalog);
    assert.equal(grid.document.querySelectorAll("script:not([type])").length, 0);
    for (const row of catalog.data) {
      const path = "/workspace/models/" + row.id;
      assert.ok(links.has(path), `目录缺少链接 ${path}`);
      const html = await read("model-pages/" + row.id + ".html");
      const dom = new JSDOM(html);
      try {
        const doc = dom.window.document;
        const index = !!(row.prices.length || row.catalogSalesPrices?.length || row.referencePrices?.length);
        if (index) urls.push(base + path);
        assert.equal(doc.querySelector('meta[name="robots"]').content, index ? "index, follow" : "noindex, follow");
        assert.equal(doc.querySelector("h1").textContent, row.displayName);
        if (row.releaseDate) assert.ok(doc.querySelector(".modelSpecs").textContent.includes(row.releaseDate));
        if (row.compatibilityOnly) assert.ok(doc.querySelector(".modelSpecs").textContent.includes("兼容 ID"));
        assert.ok(doc.title.includes(row.displayName));
        assert.equal(doc.querySelector('meta[property="og:title"]').content, doc.title);
        assert.equal(doc.querySelector('meta[property="og:url"]').content, base + path);
        assert.equal(doc.querySelector('link[rel="canonical"]').href, base + path);
        const data = JSON.parse(doc.getElementById("public-models").textContent);
        assert.deepEqual(data.data, [row]);
        const schema = JSON.parse(doc.querySelector('script[type="application/ld+json"]').textContent);
        assert.equal(schema.url, base + path);
        assert.equal(schema.breadcrumb.itemListElement[1].name, row.displayName);
        assert.equal(doc.querySelectorAll("script:not([type])").length, 0);
        assert.equal(doc.querySelectorAll("link[rel=canonical]").length, 1);
        assert.ok(doc.querySelector("#example").textContent.includes(base + "/"));
        assert.ok(doc.querySelector("#pricing").textContent.includes(row.referencePrices?.length ? "官方参考价" : index ? "公开标价" : "价格暂未公布"));
        if (!row.prices.length) assert.ok(doc.querySelector("#example").textContent.includes("GET /v1/models"));
        for (const img of doc.querySelectorAll("img")) assert.match(img.getAttribute("src"), /^\/workspace\/assets\//);
      } finally { dom.window.close(); }
    }
  }
  grid.close();
  const sitemap = new JSDOM(await read("sitemap.xml"), { contentType: "application/xml" }).window;
  assert.deepEqual([...sitemap.document.querySelectorAll("loc")].map(el => el.textContent).sort(), urls.sort());
  sitemap.close();
  assert.ok(!(await read("app/index.html")).includes("public-models"));
  assert.match(await read("robots.txt"), /Disallow: \/api\/\nDisallow: \/v1\//);
}

test("离线样本包含零价格、部分标价、参考价、无价格、特殊字符及非默认域名", async () => {
  const directory = await mkdtemp(join(tmpdir(), "portal-catalog-test-"));
  try {
    const catalog = validateCatalog(fixture);
    const base = "https://catalog.example.test";
    await renderPublicPages({ directory, catalog, origin: base,
      template: await readFile("dist/app/index.html", "utf8"),
      manifest: JSON.parse(await readFile("dist/.vite/manifest.json", "utf8")) });
    await checkCatalog(directory, catalog, base);
    const detail = await readFile(join(directory, "model-pages/sample-1.0.html"), "utf8");
    const html = new JSDOM(detail).window;
    assert.equal(html.document.querySelector("#pricing strong").textContent, "¥0");
    html.close();
    assert.doesNotMatch(detail, /<script>bad\(\)<\/script>/);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("每个发布模型都有可访问的独立页面，站点地图仅列出可索引页面", async () => {
  await checkCatalog("dist", await readPublicCatalog("catalog.public.json"), origin);
});
