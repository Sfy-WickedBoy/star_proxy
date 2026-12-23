import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { createElement } from "react";
import { renderToString } from "react-dom/server";
import { createServer } from "vite";
import site from "../src/site-brand.json" with { type: "json" };
import { checkShowcase } from "./check-showcase.mjs";
import { readPublicCatalog } from "./public-catalog.mjs";

const escape = text => text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const json = value => JSON.stringify(value).replaceAll("<", "\\u003c");

const url = new URL(process.env.TOC_SITE_ORIGIN || "https://api.richbest.cn");
assert.ok(url.protocol === "https:" || (url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname)));
assert.ok(!url.username && !url.password && url.pathname === "/" && !url.search && !url.hash, "TOC_SITE_ORIGIN 需要使用网站根地址");

export async function renderPublicPages({ directory, template, manifest, catalog, origin }) {
  const siteId = `${origin}/#website`;
  const icon = 'href="/workspace/assets/star-proxy.svg"';
  assert.ok(template.includes('<div id="root"></div>') && template.includes("noindex"));
  assert.ok(template.includes(`<title>${site.name}</title>`), "工作台标题与站名不一致");
  await checkShowcase();
  const pages = [
  {
    path: "/workspace/studio/", file: "studio/index.html", module: "studio-page", name: "StudioPage",
    title: `创作空间｜${site.name}`,
    description: "管理素材或测试项目模型。使用业务 API Key 进入创作工具。",
  },

    {
      path: "/workspace/", file: "index.html", module: "landing-page", name: "LandingPage",
      title: `${site.name} ${site.alternateName} | 多模型 API 接入与创作空间`,
      description: `在${site.name}（${site.alternateName}）比较文本、图片和音频模型的能力与调用限制。查看 API 接入示例，创建密钥，按模型和日期核对用量。`,
    },
    {
      path: "/workspace/docs/", file: "docs/index.html", module: "developer-docs-page", name: "DeveloperDocsPage",
      title: `API 接入文档 | ${site.name}`,
      description: "查询可用模型，使用 Bearer 业务密钥发送 Chat、Responses、图片请求，了解幂等重试、白名单和密钥轮换。",
    },
  ];
  for (const dir of ["app", "docs", "models", "model-pages", "studio"]) {
    await mkdir(join(directory, dir), { recursive: true });
  }
  await writeFile(join(directory, "app/index.html"), template);
  const server = await createServer({
    configFile: false, envFile: false, esbuild: { jsx: "automatic" },
    build: { assetsInlineLimit: 0 },
    server: { middlewareMode: true, hmr: false, watch: null },
    optimizeDeps: { noDiscovery: true, include: [] },
  });
  try {
    const { publicModelMeta, publicModelSchema } = await server.ssrLoadModule("/src/public-model-seo.ts");
    const models = catalog?.data ?? [];
    for (const model of [undefined, ...models]) {
      pages.push({
        ...publicModelMeta(model), module: "guest-catalog", name: "GuestCatalog",
        file: model ? `model-pages/${model.id}.html` : "models/index.html",
        model, schema: publicModelSchema(origin, model, models),
        seed: model ? { month: catalog.month, data: [model] } : catalog,
      });
    }

    const modules = new Map();
    for (const page of pages) {
      if (!modules.has(page.module)) modules.set(page.module, await server.ssrLoadModule(`/src/${page.module}.tsx`));
      const component = modules.get(page.module)[page.name];
      const props = { origin, initialCatalog: page.seed, initialModelId: page.model?.id };
      // Vite SSR returns development asset URLs. Reuse the production filenames
      // for icons in both React's preloads and the images themselves.
      const body = renderToString(createElement(component, props))
        .replace(/(src|href)="\/(src\/assets\/[\w./-]+)(?:\?url)?"/g, (_, attr, key) => {
          assert.ok(manifest[key], `找不到资源 ${key}`);
          return `${attr}="/workspace/${manifest[key].file}"`;
        });
      const canonical = origin + page.path;
      const identity = page.name === "LandingPage"
        ? { "@type": "WebSite", "@id": siteId, name: site.name, alternateName: site.alternateName }
        : { "@type": "WebPage", name: page.title, isPartOf: { "@id": siteId } };
      const structured = page.schema ?? {
        "@context": "https://schema.org", ...identity, url: canonical, description: page.description, inLanguage: "zh-CN",
      };
      const meta = [
        `<meta name="robots" content="${page.index === false ? "noindex" : "index"}, follow" />`,
        `<link rel="canonical" href="${escape(canonical)}" />`,
        '<meta property="og:type" content="website" />',
        '<meta property="og:locale" content="zh_CN" />',
        `<meta property="og:site_name" content="${escape(site.name)}" />`,
        `<meta property="og:title" content="${escape(page.title)}" />`,
        `<meta property="og:description" content="${escape(page.description)}" />`,
        `<meta property="og:url" content="${escape(canonical)}" />`,
        `<script type="application/ld+json">${json(structured)}</script>`,
      ].join("\n    ");
      const seed = page.seed ? `<script id="public-models" type="application/json">${json(page.seed)}</script>` : "";
      const html = template
        .replace(/<title>.*?<\/title>/, () => `<title>${escape(page.title)}</title>`)
        .replace(/<meta name="description"[^>]*>/, () => `<meta name="description" content="${escape(page.description)}" />`)
        .replace(/<meta name="robots"[^>]*>/, () => meta)
        .replace('<div id="root"></div>', () => `<div id="root">${body}</div>${seed}`);
      assert.ok(html.includes("<h1>") && html.includes(icon) && !html.includes('="/src/'), page.path);
      await writeFile(join(directory, page.file), html);
    }
  } finally {
    await server.close();
  }
  await writeFile(join(directory, "robots.txt"), `User-agent: *\nDisallow: /api/\nDisallow: /v1/\nSitemap: ${origin}/sitemap.xml\n`);
  const locations = pages.filter(page => page.index !== false)
    .map(({ path }) => `  <url><loc>${escape(origin + path)}</loc></url>`).join("\n");
  await writeFile(join(directory, "sitemap.xml"), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${locations}\n</urlset>\n`);
}

// The printable site works without the separately approved offline handout.
// Do not publish arbitrary files from output/ or expose the project-only video material.
async function publishHandout() {
  const archive = await readFile(new URL("../../output/Enterprise-Onboarding.zip", import.meta.url))
    .catch(error => { if (error.code !== "ENOENT") throw error; });
  if (!archive) return;
  const approved = "740abb96c58c024bd1d36a044789d2586fd451cc3376bd669337b36a5a91b70b";
  if (createHash("sha256").update(archive).digest("hex") !== approved) {
    console.warn("离线资料包与已核对的版本不一致，跳过下载入口。");
    return;
  }
  const page = "dist/guide/index.html";
  const html = await readFile(page, "utf8");
  const link = '<p class="downloadGuide"><a href="enterprise-onboarding.zip" download="企业接入资料包.zip">下载企业接入资料包 ↓</a><span>含完整手册、子用户指南、离线网页和模拟账单</span></p>';
  await writeFile("dist/guide/enterprise-onboarding.zip", archive);
  await writeFile(page, html.replace("<!-- enterprise-guide-download -->", link));
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const catalog = await readPublicCatalog("catalog.public.json");
  if (!catalog) console.warn("未提供 catalog.public.json，本次仅提供实时目录，不生成静态模型详情。");
  await renderPublicPages({
    directory: "dist", origin: url.origin, catalog,
    template: await readFile("dist/index.html", "utf8"),
    manifest: JSON.parse(await readFile("dist/.vite/manifest.json", "utf8")),
  });
  await publishHandout();
  console.log(`已生成公开首页、模型广场、文档、${catalog?.data.length ?? 0} 个模型详情页和站点地图`);
}
