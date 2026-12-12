import { AudioLines, FileCode2, ImageIcon, Layers3, MessageSquareTextRegular, type MingCuteIcon } from "./icons";

import type { ModelPrice, TocModel } from "./api";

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
    return [
      ...(caps.videoGeneration ? ["视频生成"] : []),
      ...(caps.asyncTasks ? ["异步任务"] : []),
      ...(caps.cancelSupported ? ["支持取消"] : []),
    ];
  }
  if (model.modality === "embedding") return caps.embeddings ? ["向量化"] : [];
  return [...(caps.speech ? ["语音合成"] : []), ...(caps.transcriptions ? ["语音识别"] : [])];
}

export function priceAmount(value: string) {
  return value.includes(".") ? value.replace(/0+$/, "").replace(/\.$/, "") : value;
}

export function requestLimitLabel(model: TocModel) {
  const limits = model.requestLimits;
  if (!limits) return "暂未公布";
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
  if (limits.maxDurationSeconds) {
    const min = limits.minDurationSeconds;
    parts.push(min ? `时长 ${min}–${limits.maxDurationSeconds} 秒` : `时长 ≤ ${limits.maxDurationSeconds} 秒`);
  }
  if (limits.supportedResolutions?.length) parts.push(limits.supportedResolutions.join(" / "));
  else if (limits.maxResolution) parts.push(`分辨率 ≤ ${limits.maxResolution}`);
  if (limits.maxReservationYuan) parts.push(`单次预占 ≤ ¥${priceAmount(limits.maxReservationYuan)}`);
  return parts.join(" · ") || "暂未公布";
}

const dimensionLabels: Record<string, string> = {
  "tokens:0-32000": "输入 0–32,000 Token",
  "tokens:32001-128000": "输入 32,001–128,000 Token",
  "output:le2610000": "输出 ≤ 2,610,000 像素",
  "output:gt2610000": "输出 > 2,610,000 像素",
};

export function priceLabel(price: ModelPrice) {
  if (price.dimension === "input:after_first") return "第 2 张起的参考图";
  return metricLabels[price.metric] ?? price.metric;
}

export function unitLabel(price: ModelPrice) {
  const count = price.unitSize.toLocaleString("zh-CN");
  const dimension = price.dimension && price.dimension !== "input:after_first"
    ? ` · ${dimensionLabels[price.dimension] ?? price.dimension}` : "";
  return `每 ${count} ${price.unit}${dimension}`;
}

// Keep the original decimal strings. Only group tariffs with matching units.
export function pricePreview(prices: ModelPrice[]) {
  const groups = new Map<string, ModelPrice[]>();
  for (const price of prices) {
    const key = JSON.stringify([priceLabel(price), price.unitSize, price.unit]);
    const group = groups.get(key) ?? [];
    group.push(price);
    groups.set(key, group);
  }
  const order = ["输入 Token", "输出 Token", "生成图片", "视频时长"];
  const rank = (price: ModelPrice) => {
    const index = order.indexOf(priceLabel(price));
    return index < 0 ? order.length : index;
  };
  return Array.from(groups.values()).sort(([a], [b]) => rank(a) - rank(b)).slice(0, 2).map((group) => {
    const [first] = group;
    const values = [...new Set(group.map((price) => priceAmount(price.effectivePriceYuan)))]
      .sort((a, b) => Number(a) - Number(b));
    const range = values.length > 1 ? `–${values.at(-1)}` : "";
    return {
      label: priceLabel(first),
      amount: `¥${values[0]}${range}`,
      unit: first.unitSize === 1 ? first.unit : first.unitSize === 1_000_000 ? "100 万 " + first.unit : `${first.unitSize.toLocaleString("zh-CN")} ${first.unit}`,
    };
  });
}
