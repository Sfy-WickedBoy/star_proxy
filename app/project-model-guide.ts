import { CLIENT_DOCS_URL } from "./client-docs-manifest";

export type ModelGuide = {
  anchor: string;
  summary: string;
  endpoint: string;
  parameters: string[][];
  parameterNote?: string;
  example: string;
};

// This versioned public document contains a separate article per model and
// provider. Keep only plain text. Never mount its HTML or run the reader script.
export function indexGuides(html: string) {
  const document = new DOMParser().parseFromString(html, "text/html");
  const index = new Map<string, ModelGuide>();
  for (const page of document.querySelectorAll<HTMLElement>('article[data-kind="model"]')) {
    const { label, provider } = page.dataset;
    if (!label || !provider) continue;
    const parameters = Array.from(page.querySelector("table")?.querySelectorAll("tbody tr") ?? [],
      (row) => Array.from(row.querySelectorAll("td"), (cell) => cell.textContent.trim()));
    const parameterNote = parameters.length ? undefined : Array.from(page.querySelectorAll("p"))
      .find((item) => item.textContent.startsWith("请求参数"))?.textContent;
    index.set(`${label}/${provider}`, {
      anchor: page.id,
      summary: page.querySelector(":scope > p")?.textContent.trim() ?? "",
      endpoint: page.querySelector(".endpoint-bar code")?.textContent.trim() ?? "",
      parameters,
      parameterNote,
      example: page.querySelector('pre[data-language="shell"] code')?.textContent.trim() ?? "",
    });
  }
  if (!index.size) throw new Error("模型接入文档内容缺失");
  return index;
}

let guides: Promise<ReturnType<typeof indexGuides>> | undefined;

export function loadGuides() {
  guides ??= fetch(CLIENT_DOCS_URL, { credentials: "omit", mode: "same-origin" })
    .then(async (response) => {
      if (!response.ok) throw new Error("模型接入文档加载失败");
      return indexGuides(await response.text());
    })
    .catch((error) => {
      guides = undefined;
      throw error;
    });
  return guides;
}
