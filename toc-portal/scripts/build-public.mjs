import assert from "node:assert/strict";
import { mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import { createElement } from "react";
import { renderToString } from "react-dom/server";
import { createServer } from "vite";

const url = new URL(process.env.TOC_SITE_ORIGIN || "https://api.richbest.cn");
assert.ok(url.protocol === "https:" || (url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname)));
assert.ok(!url.username && !url.password && url.pathname === "/" && !url.search && !url.hash, "TOC_SITE_ORIGIN 需要使用网站根地址");
const origin = url.origin;
const pages = [
  {
    path: "/workspace/", file: "index.html", module: "landing-page", name: "LandingPage",
    title: "星辰模型开放平台 | 多模型 API 接入与用量管理",
    description: "在星辰模型开放平台筛选文本、图片、视频及音频模型，比较公开价格，获取 API 接入示例并管理密钥与调用记录。",
  },
  {
    path: "/workspace/docs/", file: "docs/index.html", module: "developer-docs-page", name: "DeveloperDocsPage",
    title: "API 接入文档 | 星辰模型开放平台",
    description: "查询可用模型，使用 Bearer 业务密钥发送 Chat、Responses、图片和视频请求，了解幂等重试、白名单和密钥轮换。",
  },
  {
    path: "/workspace/models/", file: "models/index.html", module: "guest-catalog", name: "GuestCatalog",
    title: "模型广场 | 星辰模型开放平台",
    description: "无需登录即可按厂商和能力查找模型，对比计费单位、阶梯价格和请求限制，查看 Python 和 cURL 示例。",
  },
];

const template = await readFile("dist/index.html", "utf8");
assert.ok(template.includes('<div id="root"></div>') && template.includes("noindex"));
const logo = (await readdir("dist/assets")).find((file) => /^mascot-b2-[\w-]+\.png$/.test(file));
assert.ok(logo, "找不到品牌图片");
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
    const body = renderToString(createElement(module[page.name], { origin }))
      .replaceAll("/src/assets/mascot-b2.png", `/workspace/assets/${logo}`);
    const canonical = origin + page.path;
    const structured = {
      "@context": "https://schema.org", "@type": page.name === "LandingPage" ? "WebSite" : "WebPage",
      name: page.title, description: page.description, url: canonical, inLanguage: "zh-CN",
    };
    const meta = [
      '<meta name="robots" content="index, follow" />',
      `<link rel="canonical" href="${canonical}" />`,
      '<meta property="og:type" content="website" />',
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
    assert.ok(html.includes("<h1>") && html.includes(logo) && !html.includes("/src/") && !html.includes("noindex"), page.path);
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
