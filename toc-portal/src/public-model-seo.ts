import type { TocModel } from "./api";
import { capabilityLabels, catalogPricing, modalityLabels } from "./model-catalog";
import site from "./site-brand.json";

export type PublicCatalog = { month: string | null; data: TocModel[] };
export const catalogPath = "/workspace/models/";

export function modelPath(id: string) {
  return catalogPath + encodeURIComponent(id);
}

// A public listing alone doesn't establish that a customer can call the model.
// Keep sparse, unpriced detail pages linkable but out of the search index.
export function hasPublishedPrice(model: TocModel) {
  return catalogPricing(model).kind !== "unavailable";
}

export function publicModelMeta(model?: TocModel) {
  if (!model) {
    return {
      path: catalogPath, index: true,
      title: `模型广场 | ${site.name}`,
      description: "无需登录即可按厂商和能力查找模型，对比计费单位、阶梯价格和请求限制，查看 Python 和 cURL 示例。",
    };
  }
  const pricing = catalogPricing(model);
  const label = pricing.kind === "reference" ? "官方参考价"
    : pricing.kind === "sale" ? "公开标价" : "模型规格";
  const capabilities = capabilityLabels(model).join("、");
  const ability = capabilities ? `，${capabilities}` : "";
  const terms = pricing.kind === "reference" ? `${pricing.month} 的官方参考价仅供比较，不参与结算。`
    : pricing.kind === "sale" ? "查看计价单位与适用条件，实际权限和价格以项目为准。"
      : "暂未公布价格，使用业务 Key 查询项目可用的模型。";
  return {
    path: modelPath(model.id), index: hasPublishedPrice(model),
    title: `${model.displayName} ${label}与 API 接入 | ${site.name}`,
    description: `${model.displayName}（${model.id}）的${modalityLabels[model.modality]}模型资料${ability}。${terms}`,
  };
}

export function publicModelSchema(origin: string, model: TocModel | undefined, models: TocModel[]) {
  const meta = publicModelMeta(model);
  const listed = model ? [] : models.filter(hasPublishedPrice);
  return {
    "@context": "https://schema.org", "@type": "WebPage",
    name: meta.title, url: origin + meta.path, description: meta.description,
    isPartOf: { "@id": origin + "/#website" }, inLanguage: "zh-CN",
    ...(model ? {
      breadcrumb: {
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "模型广场", item: origin + catalogPath },
          { "@type": "ListItem", position: 2, name: model.displayName, item: origin + meta.path },
        ],
      },
    } : listed.length ? {
      mainEntity: {
        "@type": "ItemList", name: "有公开价格资料的模型",
        itemListElement: listed.map((item, i) => ({
          "@type": "ListItem", position: i + 1, name: item.displayName, url: origin + modelPath(item.id),
        })),
      },
    } : {}),
  };
}

// Guest links use pushState, so a change of page must also replace its metadata.
// Never derive canonical links from a search query or a private workspace URL.
export function updateModelHead(id: string | null, models: TocModel[]) {
  const model = models.find(item => item.id === id);
  const meta = publicModelMeta(model);
  const missing = !!id && !model;
  const canonical = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  const structured = document.querySelector<HTMLScriptElement>('script[type="application/ld+json"]');
  const set = (selector: string, value: string) =>
    document.querySelector<HTMLMetaElement>(selector)?.setAttribute("content", value);
  const title = missing ? `模型暂不可用 | ${site.name}` : meta.title;
  document.title = title;
  set('meta[name="robots"]', !missing && meta.index ? "index, follow" : "noindex, follow");
  const url = missing ? "" : window.location.origin + meta.path;
  const description = missing ? "" : meta.description;
  if (canonical) {
    if (url) canonical.href = url;
    else canonical.removeAttribute("href");
  }
  set('meta[name="description"]', description);
  set('meta[property="og:title"]', title);
  set('meta[property="og:description"]', description);
  set('meta[property="og:url"]', url);
  if (structured) structured.textContent = missing ? "" : JSON.stringify(publicModelSchema(window.location.origin, model, models)).replaceAll("<", "\\u003c");
}
