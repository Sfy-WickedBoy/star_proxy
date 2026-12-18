import assert from "node:assert/strict";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createElement } from "react";
import { renderToString } from "react-dom/server";
import { createServer } from "vite";
import site from "../src/site-brand.json" with { type: "json" };

const url = new URL(process.env.TOC_SITE_ORIGIN || "https://api.richbest.cn");
assert.ok(url.protocol === "https:" || (url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname)));
assert.ok(!url.username && !url.password && url.pathname === "/" && !url.search && !url.hash, "TOC_SITE_ORIGIN 需要使用网站根地址");
const origin = url.origin;
const siteId = `${origin}/#website`;
const pages = [
  {
    path: "/workspace/", file: "index.html", module: "landing-page", name: "LandingPage",
    title: `${site.name} ${site.alternateName} | 多模型 API 接入与价格对比`,
    description: `在${site.name}（${site.alternateName}）比较文本、图片、视频和音频模型的价格与调用限制。查看 API 接入示例，创建密钥，按模型和日期核对用量。`,
  },
  {
    path: "/workspace/docs/", file: "docs/index.html", module: "developer-docs-page", name: "DeveloperDocsPage",
    title: `API 接入文档 | ${site.name}`,
    description: "查询可用模型，使用 Bearer 业务密钥发送 Chat、Responses、图片和视频请求，了解幂等重试、白名单和密钥轮换。",
  },
  {
    path: "/workspace/models/", file: "models/index.html", module: "guest-catalog", name: "GuestCatalog",
    title: `模型广场 | ${site.name}`,
    description: "无需登录即可按厂商和能力查找模型，对比计费单位、阶梯价格和请求限制，查看 Python 和 cURL 示例。",
  },
];

const template = await readFile("dist/index.html", "utf8");
assert.ok(template.includes('<div id="root"></div>') && template.includes("noindex"));
assert.ok(template.includes(`<title>${site.name}</title>`), "工作台标题与站名不一致");
await mkdir("dist/app", { recursive: true });
await writeFile("dist/app/index.html", template);
const server = await createServer({
  configFile: false, esbuild: { jsx: "automatic" },
  server: { middlewareMode: true, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true, include: [] },
});

try {
  for (const page of pages) {
    const module = await server.ssrLoadModule(`/src/${page.module}.tsx`);
    const body = renderToString(createElement(module[page.name], { origin }));
    assert.ok(body.includes('class="platformBrand"') && body.includes(site.name) && body.includes(site.alternateName), page.path);
    const canonical = origin + page.path;
    const identity = page.name === "LandingPage"
      ? { "@type": "WebSite", "@id": siteId, name: site.name, alternateName: site.alternateName }
      : { "@type": "WebPage", name: page.title, isPartOf: { "@id": siteId } };
    const structured = {
      "@context": "https://schema.org", ...identity, url: canonical, description: page.description, inLanguage: "zh-CN",
    };
    const meta = [
      '<meta name="robots" content="index, follow" />',
      `<link rel="canonical" href="${canonical}" />`,
      '<link rel="icon" type="image/svg+xml" href="/workspace/assets/star-proxy.svg" />',
      '<meta property="og:type" content="website" />',
      '<meta property="og:locale" content="zh_CN" />',
      `<meta property="og:site_name" content="${site.name}" />`,
      `<meta property="og:title" content="${page.title}" />`,
      `<meta property="og:description" content="${page.description}" />`,
      `<meta property="og:url" content="${canonical}" />`,
      `<script type="application/ld+json">${JSON.stringify(structured).replaceAll("<", "\\u003c")}</script>`,
    ].join("\n    ");
    const html = template
      .replace(/<title>.*?<\/title>/, `<title>${page.title}</title>`)
      .replace(/<meta name="description"[^>]*>/, `<meta name="description" content="${page.description}" />`)
      .replace(/<meta name="robots"[^>]*>/, () => meta)
      .replace('<div id="root"></div>', () => `<div id="root">${body}</div>`);
    assert.ok(html.includes("<h1>") && !html.includes("/src/") && !html.includes("noindex"), page.path);
    await mkdir(new URL("../dist/" + page.file.split("/").slice(0, -1).join("/"), import.meta.url), { recursive: true });
    await writeFile("dist/" + page.file, html);
  }
} finally {
  await server.close();
}

await writeFile("dist/robots.txt", `User-agent: *\nDisallow: /api/\nDisallow: /v1/\nSitemap: ${origin}/sitemap.xml\n`);
const locations = pages.map(({ path }) => `  <url><loc>${origin}${path}</loc></url>`).join("\n");
await writeFile("dist/sitemap.xml", `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${locations}\n</urlset>\n`);
console.log("已生成公开首页、模型广场、文档和站点地图");
