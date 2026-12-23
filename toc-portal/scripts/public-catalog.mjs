import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

// Only the unauthenticated guest response is a build input. Reject changed schemas
// instead of serialising arbitrary backend fields into publicly cacheable markup.
function record(value, allowed) {
  assert.ok(value && typeof value === "object" && !Array.isArray(value), "目录项目格式错误");
  const keys = allowed.split(" ");
  assert.ok(Object.keys(value).every(k => keys.includes(k)), "目录含非公开字段或未知字段");
}

const amount = value => typeof value === "string" && /^\d+(?:\.\d+)?$/.test(value);
const positive = value => Number.isSafeInteger(value) && value > 0;
const month = value => typeof value === "string" && /^\d{4}-(?:0[1-9]|1[0-2])$/.test(value);
const label = value => typeof value === "string" && value.length <= 160 && value.trim().length > 0 && !/\p{Cc}/u.test(value);

function checkPrices(rows, reference) {
  assert.ok(Array.isArray(rows), "价格列表格式错误");
  for (const price of rows) {
    record(price, "metric dimension unit unitSize " + (reference ? "sourceMonth unitPriceYuan" : "listPriceYuan effectivePriceYuan"));
    assert.ok(label(price.metric) && label(price.unit) && positive(price.unitSize) &&
      (price.dimension == null || label(price.dimension)), "缺少计价信息");
    if (reference) {
      assert.ok(month(price.sourceMonth) && amount(price.unitPriceYuan), "参考价格式错误");
    } else {
      assert.ok(amount(price.listPriceYuan) && price.listPriceYuan === price.effectivePriceYuan, "禁止公开项目折扣价");
    }
  }
}

const capabilities = "chat responses stream vision reasoning imageInput generations imageGeneration asyncTasks cancelSupported " +
  "embeddings multimodal speech transcriptions videoGeneration outputFormat maxInputImages maxInputImageBytes maxN";
const specifications = "vision reasoning imageInput audioGenerations generateAudio draftToFinal smartDuration asyncTasks " +
  "sequentialImages durationMin durationMax maxDuration maxContent maxPromptCharacters maxImages maxVideos maxAudios maxN " +
  "maxInputImageBytes maxInputImages resolutions sizes formats outputFormats qualityLevels inputTypes dimensions";
const limits = "maxRequestBytes maxMessages maxOutputTokens maxImagesPerRequest maxOutputPixels defaultImageSize " +
  "maxReferenceImages minDurationSeconds maxDurationSeconds maxResolution supportedResolutions maxReservationYuan";
const listKeys = new Set(["resolutions", "sizes", "formats", "outputFormats", "qualityLevels", "inputTypes", "dimensions", "supportedResolutions"]);

function checkFeatures(data, keys) {
  record(data, keys);
  for (const [key, value] of Object.entries(data)) {
    if (listKeys.has(key)) {
      assert.ok(Array.isArray(value) && value.every(item => key === "dimensions" ? positive(item) : label(item)), "模型规格列表错误");
    } else if (key === "maxReservationYuan") {
      assert.ok(amount(value), "额度格式错误");
    } else if (key === "defaultImageSize" || key === "maxResolution") {
      assert.ok(label(value), "图像规格错误");
    } else {
      assert.ok(typeof value === "boolean" || Number.isSafeInteger(value), "模型能力格式错误");
    }
  }
}

export function validateCatalog(value) {
  record(value, "month currency taxInclusive data");
  assert.ok(month(value.month) && value.currency === "CNY" && value.taxInclusive === false, "需要人民币税前公开目录");
  assert.ok(Array.isArray(value.data) && value.data.length, "拒绝发布空模型目录");
  assert.ok(!/vap_live_|Bearer\s|(?:^|[^a-z])sk-[\w-]{12,}|-----BEGIN [^"]*PRIVATE KEY/i.test(JSON.stringify(value)), "目录包含疑似凭据");
  const seen = new Set();
  for (const model of value.data) {
    record(model, "id displayName releaseDate compatibilityOnly manufacturer modality capabilities prices catalogSalesPrices referencePrices specifications requestLimits");
    assert.notEqual(model.modality, "video", "禁止发布受限模型");
    const id = model.id;
    assert.ok(typeof id === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(id) &&
      !/^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(id), "无效的模型路径");
    assert.ok(!seen.has(id.toLowerCase()), "模型路径重复");
    seen.add(id.toLowerCase());
    assert.ok(label(model.displayName) && (model.manufacturer === null || label(model.manufacturer)), "模型名称或厂商格式错误");
    if ("releaseDate" in model) {
      const date = model.releaseDate;
      assert.ok(typeof date === "string" && /^\d{4}-\d\d-\d\d$/.test(date) && Number.isFinite(Date.parse(date)) &&
        new Date(date).toISOString().slice(0, 10) === date, "版本日期格式错误");
    }
    if ("compatibilityOnly" in model) {
      assert.ok(model.compatibilityOnly === true && !model.releaseDate, "兼容 ID 不能声明固定版本");
    }
    assert.ok(["text", "image", "video", "audio", "embedding"].includes(model.modality), "未知的模型类型");
    checkFeatures(model.capabilities, capabilities);
    if (model.specifications) checkFeatures(model.specifications, specifications);
    if (model.requestLimits) checkFeatures(model.requestLimits, limits);
    checkPrices(model.prices, false);
    if (model.catalogSalesPrices) checkPrices(model.catalogSalesPrices, false);
    if (model.referencePrices) checkPrices(model.referencePrices, true);
    assert.ok([model.prices, model.catalogSalesPrices, model.referencePrices].filter(p => p?.length).length <= 1,
      "同一模型不能混用公开标价与参考价");
  }
  return { month: value.month, data: value.data };
}

export async function readPublicCatalog(path) {
  let text;
  try {
    text = await readFile(path, "utf8");
  } catch (err) {
    if (err.code === "ENOENT") return undefined;
    throw err;
  }
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error("公开目录必须是有效 JSON");
  }
  return validateCatalog(data);
}
