import { describe, expect, it } from "vitest";
import type { ModelPrice, TocModel } from "./api";
import { catalogSearch, readCatalogFilters } from "./catalog-filters";
import { priceAmount, pricePreview, requestLimitLabel, unitLabel } from "./model-catalog";
import { exampleEndpoints, requestExample } from "./model-examples";

const price: ModelPrice = {
  metric: "input_tokens", unitSize: 1_000_000, unit: "Token", dimension: "tokens:0-32000",
  effectivePriceYuan: "0.800000", listPriceYuan: "1.000000",
};
const model: TocModel = {
  id: "demo", displayName: "示例", modality: "text", manufacturer: null,
  capabilities: { chat: true, responses: true }, prices: [price],
};
const origin = "https://example.test";

describe("模型计价与示例", () => {
  it("同单位取完整价格区间，保留极小单价并区分未计价和零价", () => {
    expect(priceAmount("0.00000100")).toBe("0.000001");
    expect(priceAmount("100")).toBe("100");
    expect(pricePreview([])).toEqual([]);
    expect(pricePreview([price, { ...price, dimension: "tokens:32001-128000", effectivePriceYuan: "1.2" },
      { ...price, effectivePriceYuan: "0.000000", unitSize: 1000 }])).toEqual([
      { label: "输入 Token", amount: "¥0.8–1.2", unit: "100 万 Token" },
      { label: "输入 Token", amount: "¥0", unit: "1,000 Token" },
    ]);
    expect(unitLabel(price)).toContain("输入 0–32,000 Token");
  });

  it("生成图和额外参考图分别计价，缺失的限制不编造默认值", () => {
    const image = { ...price, unit: "张", unitSize: 1, metric: "image", dimension: "output:le2610000" };
    const references = { ...image, effectivePriceYuan: "0.020000", dimension: "input:after_first" };
    expect(pricePreview([references, image])).toEqual([
      { label: "生成图片", amount: "¥0.8", unit: "张" },
      { label: "第 2 张起的参考图", amount: "¥0.02", unit: "张" },
    ]);
    expect(unitLabel(image)).toContain("2,610,000 像素");
    expect(requestLimitLabel(model)).toBe("暂未公布");
    expect(requestLimitLabel({ ...model, requestLimits: { maxRequestBytes: 65536, maxReservationYuan: "10.000000" } }))
      .toBe("请求体 ≤ 64 KiB · 单次预占 ≤ ¥10");
  });

  it("只生成当前模型支持的接口示例，未定价和未适配模型回退到可用目录", () => {
    expect(exampleEndpoints(model)).toEqual(["chat", "responses", "models"]);
    expect(exampleEndpoints({ ...model, capabilities: { responses: true } })).toEqual(["responses", "models"]);
    expect(exampleEndpoints({ ...model, prices: [] })).toEqual(["models"]);
    expect(exampleEndpoints({ ...model, modality: "audio" })).toEqual(["models"]);
    expect(requestExample(origin, model, "models", "cURL")).toContain("https://example.test/v1/models");
    expect(requestExample(origin, model, "models", "Python")).toContain("client.models.list()");
    expect(requestExample(origin, model, "responses", "Python")).toContain("client.responses.create");
  });

  it("翻译模型示例提供 Responses 所需的目标语种", () => {
    const translation = { ...model, id: "doubao-seed-translation", capabilities: { responses: true } };
    for (const language of ["Python", "cURL"] as const) {
      const example = requestExample(origin, translation, "responses", language);
      expect(example).toContain("translation_options");
      expect(example).toContain("target_language");
    }
  });

  it("按图片和视频模型的实际参数生成 POST，带有幂等标识", () => {
    const image: TocModel = { ...model, modality: "image", capabilities: { generations: true } };
    expect(exampleEndpoints(image)).toEqual(["image", "models"]);
    const sample = requestExample(origin, image, "image", "Python");
    expect(sample).toContain("client.images.generate");
    expect(sample).toContain('"Idempotency-Key": request_id');
    const video: TocModel = {
      ...model, modality: "video", capabilities: { asyncTasks: true },
      requestLimits: { maxRequestBytes: 65536, maxReservationYuan: "10", minDurationSeconds: 4, maxDurationSeconds: 8, supportedResolutions: ["480p"] },
    };
    expect(exampleEndpoints(video)).toEqual(["video", "models"]);
    for (const language of ["cURL", "Python"] as const) {
      const snippet = requestExample(origin, video, "video", language);
      expect(snippet).toContain("/api/v3/contents/generations/tasks");
      expect(snippet).toContain('"resolution": "480p"');
      expect(snippet).toContain('"duration": 4');
      expect(snippet).toContain("Idempotency-Key");
    }
    expect(exampleEndpoints({ ...video, requestLimits: undefined })).toEqual(["models"]);
  });

  it("模型 ID 中的引号和换行按语言转义，返回链接只包含目录筛选", () => {
    const quoted = { ...model, id: "org/a'b\"c\nd" };
    expect(requestExample(origin, quoted, "chat", "Python")).toContain("model=" + JSON.stringify(quoted.id));
    expect(requestExample(origin, quoted, "chat", "cURL")).toContain("a'\"'\"'b\\\"c\\nd");
    const filters = readCatalogFilters("?token=sensitive&view=security&q=hello&layout=list&priced=1");
    expect(catalogSearch(filters)).toBe("?q=hello&priced=1&layout=list");
    expect(catalogSearch({ ...filters, query: "Bearer example" })).not.toContain("example");
  });
});
