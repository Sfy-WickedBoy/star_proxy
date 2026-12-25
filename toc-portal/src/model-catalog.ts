import { AudioLines, FileCode2, ImageIcon, Layers3, MessageSquareTextRegular, type MingCuteIcon } from "./icons";

import type { ModelPrice, ReferencePrice, TocModel } from "./api";

type DisplayPrice = ModelPrice | ReferencePrice;

// Presentation only. Generation examples and wallet eligibility use model.prices.
export function catalogPricing(model: TocModel) {
  const sales = model.prices.length ? model.prices : model.catalogSalesPrices;
  if (sales?.length) return { kind: "sale", prices: sales } as const;
  if (model.referencePrices?.length) {
    return { kind: "reference", prices: model.referencePrices, month: model.referencePrices[0].sourceMonth } as const;
  }
  return { kind: "unavailable", prices: [] } as const;
}

export function displayAmount(price: DisplayPrice) {
  return priceAmount("unitPriceYuan" in price ? price.unitPriceYuan : price.effectivePriceYuan);
}

export const modalityLabels: Record<TocModel["modality"], string> = {
  text: "文本",
  image: "图像",
  video: "视频",
  audio: "音频",
  embedding: "向量",
};

export const modalityIcons: Record<TocModel["modality"], MingCuteIcon> = {
  text: MessageSquareTextRegular,
  image: ImageIcon,
  video: FileCode2,
  audio: AudioLines,
  embedding: Layers3,
};

export const metricLabels: Record<string, string> = {
  input_tokens: "输入 Token",
  cached_input_tokens: "缓存输入 Token",
  output_tokens: "输出 Token",
  image: "生成图片",
  video_second: "视频时长",
  characters: "输入字符",
  audio_second: "音频时长",
};

export function capabilityLabels(model: TocModel) {
  const caps = model.capabilities;
  if (model.modality === "text") {
    return [
      ...(model.id === "doubao-seed-translation" && caps.responses ? ["翻译"] : []),
      ...(caps.chat ? ["Chat"] : []),
      ...(caps.responses ? ["Responses"] : []),
      ...(caps.stream ? ["流式"] : []),
      ...(caps.vision || model.specifications?.vision ? ["图片理解"] : []),
      ...(caps.reasoning || model.specifications?.reasoning ? ["推理"] : []),
    ];
  }
  if (model.modality === "image") {
    return [
      ...(caps.generations || caps.imageGeneration ? ["图片生成"] : []),
      ...(caps.imageInput ? ["图片输入"] : []),
      ...(caps.maxInputImages ? [`最多 ${caps.maxInputImages} 张输入图`] : []),
      ...(typeof caps.maxInputImageBytes === "number" ? [`单张输入图最多 ${(caps.maxInputImageBytes / 1024 / 1024).toLocaleString("zh-CN")} MB`] : []),
      ...(caps.maxN ? [`单次最多生成 ${caps.maxN} 张`] : []),
    ];
  }
  if (model.modality === "video") {
    const inputs = model.specifications?.inputTypes;
    return [
      ...(caps.videoGeneration ? ["视频生成"] : []),
      ...(!caps.videoGeneration && inputs?.includes("text") ? ["文生视频"] : []),
      ...(!caps.videoGeneration && inputs?.includes("image") ? ["图生视频"] : []),
      ...(caps.asyncTasks ? ["异步任务"] : []),
      ...(caps.cancelSupported ? ["支持取消"] : []),
    ];
  }
  if (model.modality === "embedding") return caps.embeddings ? ["向量化"] : [];
  return [...(caps.speech ? ["语音合成"] : []), ...(caps.transcriptions ? ["语音识别"] : []),
    ...(model.specifications?.audioGenerations ? ["音频生成"] : [])];
}

export function priceAmount(value: string) {
  return value.includes(".") ? value.replace(/0+$/, "").replace(/\.$/, "") : value;
}

export function requestLimitItems(model: TocModel) {
  const limits = model.requestLimits;
  if (!limits) return [];
  const parts = [];
  if (limits.maxRequestBytes) parts.push(`请求体 ≤ ${limits.maxRequestBytes / 1024} KiB`);
  if (limits.maxMessages) parts.push(`最多 ${limits.maxMessages} 条消息`);
  if (limits.maxOutputTokens) parts.push(`输出 ≤ ${limits.maxOutputTokens.toLocaleString("zh-CN")} Token`);
  if (limits.maxImagesPerRequest) parts.push(`最多生成 ${limits.maxImagesPerRequest} 张`);
  if (limits.maxReferenceImages) parts.push(`最多 ${limits.maxReferenceImages} 张参考图`);
  if ((limits.maxImagesPerRequest ?? 0) + (limits.maxReferenceImages ?? 0) > 4) {
    parts.push("生成图与参考图合计 ≤ 4 张");
  }
  if (limits.maxOutputPixels) parts.push(`输出 ≤ ${limits.maxOutputPixels.toLocaleString("zh-CN")} 像素`);
  if (limits.defaultImageSize) parts.push(`默认尺寸 ${limits.defaultImageSize}`);
  if (limits.maxDurationSeconds) {
    const min = limits.minDurationSeconds;
    parts.push(min ? `时长 ${min}–${limits.maxDurationSeconds} 秒` : `时长 ≤ ${limits.maxDurationSeconds} 秒`);
  }
  if (limits.supportedResolutions?.length) parts.push(limits.supportedResolutions.join(" / "));
  else if (limits.maxResolution) parts.push(`分辨率 ≤ ${limits.maxResolution}`);
  if (limits.maxReservationYuan) parts.push(`单次预占 ≤ ¥${priceAmount(limits.maxReservationYuan)}`);
  return parts;
}

export function requestLimitLabel(model: TocModel) {
  return requestLimitItems(model).join(" · ") || "暂未公布";
}

const dimensionLabels: Record<string, string> = {
  standard: "普通生成", separation: "音频分轨", dubbing: "视频翻配",
  domestic: "国内站", international: "国际站", text: "文本", image: "图片",
  input: "输入", output: "输出", no_video: "无视频输入", video: "含视频输入",
};

const referenceImageLabels: Record<string, string> = {
  "input:after_first": "第 2 张起的参考图",
  "input:after_three": "第 4 张起的参考图",
  "input:after_five": "第 6 张起的参考图",
};

export function priceLabel(price: DisplayPrice) {
  const dimension = price.dimension?.replace(/^(domestic|international):/, "");
  if (dimension && referenceImageLabels[dimension]) return referenceImageLabels[dimension];
  if (price.metric === "image" && dimension === "input") return "输入图片";
  return metricLabels[price.metric] ?? price.metric;
}

export function dimensionLabel(price: DisplayPrice) {
  const raw = price.dimension ?? "";
  if (raw === "output:mid4630000") return "输出图 >261 万且 ≤463 万像素";
  if (raw === "output:layer_le2610000") return "拆分图 ≤261 万像素";
  if (raw === "output:layer_gt2610000") return "拆分图 >261 万像素";
  const tokens = /^tokens:(\d+)-(\d+)$/.exec(raw);
  if (tokens) return `输入 ${Number(tokens[1]).toLocaleString("zh-CN")}–${Number(tokens[2]).toLocaleString("zh-CN")} Token`;
  const pixels = /^output:(le|gt)(\d+)$/.exec(raw);
  if (pixels) return `输出 ${pixels[1] === "le" ? "≤" : ">"} ${Number(pixels[2]).toLocaleString("zh-CN")} 像素`;
  return raw.replace(/(^|:)input:after_(first|three|five)$/, "").split(":").filter(Boolean)
    .map(part => dimensionLabels[part] ?? part).join(" · ");
}

export function priceUnit(price: DisplayPrice) {
  return price.unitSize === 1 ? price.unit : price.unitSize === 1_000_000
    ? "100 万 " + price.unit : `${price.unitSize.toLocaleString("zh-CN")} ${price.unit}`;
}

export function unitLabel(price: DisplayPrice) {
  return ["每 " + (price.unitSize === 1 ? "1 " : "") + priceUnit(price), dimensionLabel(price)].filter(Boolean).join(" · ");
}

// Keep the original decimal strings. Only group tariffs with matching units.
export function pricePreview(prices: readonly DisplayPrice[]) {
  const groups = new Map<string, DisplayPrice[]>();
  for (const price of prices) {
    const key = JSON.stringify([priceLabel(price), price.unitSize, price.unit]);
    const group = groups.get(key) ?? [];
    group.push(price);
    groups.set(key, group);
  }
  const order = ["输入 Token", "输出 Token", "生成图片", "视频时长"];
  const rank = (price: DisplayPrice) => {
    const index = order.indexOf(priceLabel(price));
    return index < 0 ? order.length : index;
  };
  return Array.from(groups.values()).sort(([a], [b]) => rank(a) - rank(b)).slice(0, 2).map((group) => {
    const [first] = group;
    const values = [...new Set(group.map(displayAmount))]
      .sort((a, b) => Number(a) - Number(b));
    const range = values.length > 1 ? `–${values.at(-1)}` : "";
    return {
      label: priceLabel(first),
      amount: `¥${values[0]}${range}`,
      unit: priceUnit(first),
    };
  });
}
