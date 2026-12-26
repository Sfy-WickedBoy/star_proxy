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

test("企业手册从文档页独立打开，目录、截图和请求示例完整", async () => {
  const docs = await documentFor("docs/index.html");
  const links = docs.querySelectorAll('a[href="/workspace/guide/"]');
  assert.equal(links.length, 1);
  assert.equal(links[0].target, "_blank");
  assert.ok(links[0].relList.contains("noopener") && links[0].relList.contains("noreferrer"));
  const file = "guide/index.html";
  const guide = await documentFor(file);
  assert.equal(guide.querySelector("h1").textContent, "企业接入与操作手册");
  assert.equal(guide.querySelector("iframe, form"), null);
  const billsLink = docs.querySelector('a[href="/workspace/guide/#ark-bills"]');
  assert.equal(billsLink?.target, "_blank");
  const bills = guide.querySelector(billsLink.hash);
  for (const label of ["DeepSeek", "火山原价", "折后", "应付", "查账授权", "CSV"]) {
    assert.ok(bills.closest("section").textContent.includes(label), label);
  }
  assert.ok(bills.querySelector('a[href="/workspace/app/?view=billing"]'));
  assert.ok(bills.querySelector('a[href^="/docs/client-api.html#toc-workspace--"]'));
  assert.doesNotMatch(bills.closest("section").textContent, /seedance|contents\/generations\/tasks/i);
  const chapters = [...guide.querySelectorAll("main section")].map(section => section.id);
  assert.equal(new Set(chapters).size, 40);
  assert.deepEqual([...guide.querySelectorAll("nav a")].map(a => a.hash.slice(1)), chapters);
  assert.equal(guide.querySelectorAll("figure img[alt]").length, 36);
  for (const a of guide.querySelectorAll('a[href^="#"]')) {
    assert.ok(guide.getElementById(a.hash.slice(1)), a.hash);
  }
  const base = new URL(`../dist/${file}`, import.meta.url);
  for (const asset of guide.querySelectorAll("figure img, script[src], link[rel=stylesheet]")) {
    const path = asset.getAttribute("src") || asset.getAttribute("href");
    assert.ok((await readFile(new URL(path, base))).length > 0, path);
  }
  for (const id of ["members", "member-invite", "member-login", "member-use", "member-bill", "member-export",
    "member-access", "member-errors", "image", "edit", "library", "project-access", "usage", "bill"]) {
    assert.ok(guide.querySelector(`#${id} figure img[alt]`), id);
  }
  const members = guide.querySelector("#member-api");
  assert.match(members.textContent, /PUT \/api\/customer\/enterprise\/members/);
  const [, request, saved] = [...members.querySelectorAll(".sample")]
    .filter(sample => sample.querySelector(".sampleTitle").textContent === "JSON")
    .map(sample => JSON.parse(sample.querySelector("code").textContent));
  assert.equal(saved.revision, request.revision + 1);
  assert.deepEqual(saved.members, [{ email: request.email, projectNames: request.projectNames }]);
  assert.match(request.currentPassword, /^<[^>]+>$/);
  assert.match(guide.querySelector("#member-errors").textContent, /enterprise_revision_conflict/);
  assert.doesNotMatch(guide.body.textContent, /seedance|\/api\/v3\/contents\/generations/i);
  for (const example of guide.querySelectorAll(".sample")) {
    const code = example.querySelector("code").textContent;
    if (example.querySelector(".sampleTitle").textContent === "JSON") JSON.parse(code);
    for (const [, body] of code.matchAll(/-d '([^']+)'/g)) JSON.parse(body);
  }
  assert.doesNotMatch(guide.body.textContent, /vap_live_[A-Za-z0-9_-]{12,}|\/api\/internal\//);
});

test("手册仅在离线资料已通过构建校验时显示下载入口", async () => {
  const guide = await documentFor("guide/index.html");
  const link = guide.querySelector("a[download]");
  const archive = new URL("../dist/guide/enterprise-onboarding.zip", import.meta.url);
  if (!link) return assert.rejects(readFile(archive), { code: "ENOENT" });
  assert.equal(link.getAttribute("href"), "enterprise-onboarding.zip");
  assert.deepEqual(await readFile(archive), await readFile(new URL("../../output/Enterprise-Onboarding.zip", import.meta.url)));
});

for (const path of ["/", "/workspace/docs/", "/workspace/models/", "/workspace/studio/"]) {
  test(`${path} 不执行 JavaScript 也能读取站名、页面身份和规范地址`, async () => {
    const doc = await documentFor(path.replace(/^\/(?:workspace\/)?/, "") + "index.html");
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
    if (path === "/") {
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
