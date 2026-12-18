import assert from "node:assert/strict";
import { readFile, stat } from "node:fs/promises";
import { test } from "node:test";
import { JSDOM } from "jsdom";

const origin = new URL(process.env.TOC_SITE_ORIGIN || "https://api.richbest.cn").origin;
const name = "星辰模型开放平台";
const alternateName = "Star Proxy";

async function documentFor(file) {
  const html = await readFile(new URL(`../dist/${file}`, import.meta.url), "utf8");
  return new JSDOM(html, { url: origin }).window.document;
}

for (const path of ["/workspace/", "/workspace/docs/", "/workspace/models/"]) {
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
    const icon = doc.querySelector('link[rel="icon"]')?.getAttribute("href");
    assert.match(icon, /^\/workspace\/assets\/[\w.-]+$/);
    assert.ok((await stat("dist/" + icon.slice("/workspace/".length))).isFile());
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

test("登录和工作台的 HTML 不声明为公开页面", async () => {
  const doc = await documentFor("app/index.html");
  assert.equal(doc.querySelector('meta[name="robots"]')?.content, "noindex, nofollow");
  assert.equal(doc.querySelector('link[rel="canonical"], script[type="application/ld+json"]'), null);
});
