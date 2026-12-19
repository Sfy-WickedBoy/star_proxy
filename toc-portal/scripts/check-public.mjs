import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { JSDOM } from "jsdom";

const origin = new URL(process.env.TOC_SITE_ORIGIN || "https://api.richbest.cn").origin;
const name = "星辰模型开放平台";
const alternateName = "Star Proxy";

async function documentFor(file) {
  const html = await readFile(new URL(`../dist/${file}`, import.meta.url), "utf8");
  return new JSDOM(html, { url: origin }).window.document;
}

for (const path of ["/workspace/", "/workspace/docs/", "/workspace/models/", "/workspace/studio/"]) {
  test(`${path} 不执行 JavaScript 也能读取站名、页面身份和规范地址`, async () => {
    const doc = await documentFor(path.slice("/workspace/".length) + "index.html");
    const meta = (key) => doc.querySelector(`meta[name="${key}"], meta[property="${key}"]`)?.content;
    assert.equal(meta("robots"), "index, follow");
    assert.equal(doc.querySelector('link[rel="canonical"]')?.href, origin + path);
    assert.equal(meta("og:url"), origin + path);
    assert.equal(meta("og:site_name"), name);
    assert.equal(meta("og:title"), doc.title);
    assert.ok(doc.title.includes(name) && meta("description"));
    assert.equal(meta("og:description"), meta("description"));
    for (const tag of ["header", "footer"]) {
      const brand = doc.querySelector(`${tag} .publicWordmark`);
      assert.ok(brand?.textContent.includes(name));
      assert.equal(brand.querySelector('[lang="en"]')?.textContent, alternateName);
    }
    assert.equal(doc.querySelector('header a[href="/workspace/studio/"]')?.textContent, "创作空间");
    const blocks = doc.querySelectorAll('script[type="application/ld+json"]');
    assert.equal(blocks.length, 1);
    const schema = JSON.parse(blocks[0].textContent);
    assert.equal(schema.url, origin + path);
    assert.equal(schema.description, meta("description"));
    if (path === "/workspace/") {
      assert.equal(schema["@type"], "WebSite");
      assert.equal(schema["@id"], origin + "/#website");
      assert.equal(schema.name, name);
      assert.equal(schema.alternateName, alternateName);
      assert.equal(doc.querySelector("h1")?.textContent, name);
      assert.ok(doc.title.includes(alternateName));
    } else {
      assert.equal(schema["@type"], "WebPage");
      assert.equal(schema.name, doc.title);
      assert.equal(schema.isPartOf["@id"], origin + "/#website");
    }
  });
}

test("首页、文档、模型广场和登录工作台只使用同一个双星图标", async () => {
  for (const file of ["index.html", "docs/index.html", "models/index.html", "studio/index.html", "app/index.html"]) {
    const doc = await documentFor(file);
    const icons = doc.head.querySelectorAll('link[rel~="icon"]');
    assert.equal(icons.length, 1, file);
    assert.equal(icons[0].type, "image/svg+xml", file);
    assert.equal(icons[0].getAttribute("href"), "/workspace/assets/star-proxy.svg", file);
  }
  assert.deepEqual(
    await readFile(new URL("../dist/assets/star-proxy.svg", import.meta.url)),
    await readFile(new URL("../public/assets/star-proxy.svg", import.meta.url)),
  );
});

test("独立创作工具的站名和双星图标与主站相同", async () => {
  const read = name => readFile(new URL(name, import.meta.url), "utf8");
  const brand = JSON.parse(await read("../../user-portal/src/site-brand.json"));
  assert.deepEqual(brand, { name, alternateName });
  assert.equal((await read("../../user-portal/public/star-proxy.svg")).trim(), (await read("../public/assets/star-proxy.svg")).trim());
  const html = await read("../../user-portal/index.html");
  assert.ok(html.includes("<title>创作空间｜" + name + "</title>") && html.includes("noindex"));
});

test("登录和工作台的 HTML 不声明为公开页面", async () => {
  const doc = await documentFor("app/index.html");
  assert.equal(doc.querySelector('meta[name="robots"]')?.content, "noindex, nofollow");
  assert.equal(doc.querySelector('link[rel="canonical"], script[type="application/ld+json"]'), null);
});
