export type Capabilities = Record<string, unknown>;
export type ApiKey = {
  id: string;
  name: string;
  projectName: string;
  keyPrefix: string;
  effectiveExpiresAt?: string | null;
  status: string;
};
export type CatalogModel = {
  id: string;
  displayName: string;
  provider: string;
  manufacturer?: string | null;
  providers?: string[];
  modality: string;
  enabled: boolean;
  capabilities?: Capabilities;
};
export type Channel = {
  id: string;
  projectName: string;
  name: string;
  provider: string;
  status: string;
  credentialId?: string | null;
  legacyRetired?: boolean;
  config?: { region?: string };
};
export type ProjectModel = {
  model: string;
  displayName: string;
  provider: string;
  manufacturer?: string | null;
  version?: number;
  routingMode?: "manual" | "automatic";
  weightUpdatedAt?: string | null;
  weightError?: boolean;
  defaultScoreProfile?: string;
  scoreProfiles?: ScoreProfile[];
  channels?: GroupChannel[];
  providers?: string[];
  channelRegions?: Record<string, string[]>;
  channelCapabilities?: Record<string, Capabilities>;
  channelMetering?: Record<string, { status: "compatible" | "unknown" | "incompatible"; message: string; missingMetrics: string[] }>;
  modality: string;
  enabled: boolean;
};
type ChannelHealth = { state: "healthy" | "open" | "half_open"; failureCount: number; lastErrorClass?: string | null; lastFailureAt?: number | null; cooldownUntil?: number | null; probeExpiresAt?: number | null };
type DynamicWeight = {factor: number; targetFactor?: number; effectivePercent?: number; sampleCount: number | null; durationCount?: number | null; successRate?: number | null; averageResponseMs?: number | null; status: string};
export type ScoreProfile = {id: string; operation: string; responseMode: string; latencyKind: string; updatedAt: string | null; error: boolean; channels: Record<string, DynamicWeight>};
export type GroupChannel = { channelId: string; name: string; provider: string; status: string; weight: number; health?: ChannelHealth; capabilities?: Record<string, unknown>; dynamicWeight?: DynamicWeight };

export const providerLabel: Record<string, string> = {
  openai: "OpenAI",
  deepseek: "DeepSeek",
  baidu: "百度",
  maxmodel: "MaxModel",
  modeltop: "ModelTop",
  vega: "腾讯云 TokenHub",
  volcengine_ark: "火山方舟",
  byteplus_modelark: "BytePlus ModelArk",
  volcengine_speech: "豆包语音",
  aliyun_bailian: "阿里百炼",
  minimax: "MiniMax",
};
export const modalityLabel: Record<string, string> = {
  text: "文本",
  image: "图片",
  video: "视频",
  embedding: "向量",
  audio: "音频",
};

const regionNames: Record<string, string> = {
  "cn-beijing": "北京", "ap-southeast-1": "新加坡", "eu-central-1": "法兰克福",
  "us-east-1": "弗吉尼亚", "ap-northeast-1": "东京",
};

export function regionLabel(region: string) {
  return regionNames[region] ?? region;
}

export function channelCapabilitySummary(capabilities: Capabilities | undefined) {
  if (!capabilities) return "能力未确认";
  const labels: [string, string][] = [
    ["chat", "Chat"], ["responses", "Responses"], ["stream", "流式"],
    ["imageInput", "图片输入"], ["generations", "生图"], ["embeddings", "向量化"],
    ["multimodal", "多模态向量"], ["speech", "语音合成"], ["transcriptions", "语音识别"],
    ["asyncTasks", "异步任务"], ["reasoning", "推理"], ["audioGenerations", "音频生成"],
    ["translation", "翻译"], ["webSearch", "联网搜索"], ["sequentialImages", "组图"],
    ["generateAudio", "生成音频"], ["draft", "样片"], ["draftToFinal", "样片转成片"],
    ["returnLastFrame", "返回尾帧"], ["cancelSupported", "取消任务"],
    ["text", "文本参考"], ["image", "图片参考"], ["video", "视频参考"], ["audio", "音频参考"],
  ];
  if (capabilities.videoGeneration) labels.push(["videoGeneration", "视频生成"]);
  if (capabilities.imageGeneration && !capabilities.generations) labels.push(["imageGeneration", "生图"]);
  if (capabilities.async && !capabilities.asyncTasks) labels.push(["async", "异步任务"]);
  if (capabilities.vision && !capabilities.imageInput) labels.push(["vision", "图片理解"]);
  const available = labels.filter(([key]) => capabilities[key] === true).map(([, label]) => label);
  return available.length ? available.join("、") : "能力未确认";
}

export function channelLimits(caps: Capabilities | undefined, modality: string) {
  if (!caps) return [];
  const limits: string[] = [];
  if (typeof caps.durationMin === "number" && typeof caps.durationMax === "number") {
    limits.push(`时长 ${caps.durationMin}–${caps.durationMax} 秒`);
  }
  if (typeof caps.maxDuration === "number") limits.push(`最长 ${caps.maxDuration} 秒`);
  if (typeof caps.maxN === "number") {
    if (modality === "video") limits.push(`最多生成 ${caps.maxN} 条视频`);
    if (modality === "image") limits.push(`最多生成 ${caps.maxN} 张图片`);
  }
  if (typeof caps.maxInputImages === "number") limits.push(`最多输入 ${caps.maxInputImages} 张图`);
  if (typeof caps.maxPromptCharacters === "number") limits.push(`提示词最多 ${caps.maxPromptCharacters} 字符`);
  for (const [field, label] of [["resolutions", "分辨率"], ["dimensions", "向量维度"], ["sizes", "尺寸"], ["formats", "格式"], ["outputFormats", "输出格式"]]) {
    const values = caps[field];
    if (Array.isArray(values) && values.length) limits.push(`${label} ${values.join("、")}`);
  }
  return limits;
}

export function supportedProviders(model: ProjectModel) {
  return model.providers?.length ? model.providers : [model.provider];
}

export function channelBlocker(channel: Channel, model?: ProjectModel): string {
  if (channel.legacyRetired) return "历史渠道已停用";
  if (channel.status !== "active") return "渠道已停用";
  if (!channel.credentialId) return "缺少有效凭证";
  const regions = model?.channelRegions?.[channel.provider];
  const region = channel.config?.region || "cn-beijing";
  if (regions && !regions.includes(region)) return "当前地域不支持";
  return "";
}

export function modelAvailability(model: ProjectModel, channels: Channel[]) {
  const providers = supportedProviders(model);
  const matching = channels.filter((channel) => providers.includes(channel.provider));
  const available = matching.filter((channel) => !channelBlocker(channel, model));
  const hasBoundChannel = available.some((channel) => model.channels?.some((item) => item.channelId === channel.id));
  const providerNames = providers.map((provider) => providerLabel[provider] ?? provider).join("、");
  const reason = !matching.length ? "暂无支持此模型的项目渠道"
    : !available.length ? [...new Set(matching.map((channel) => channelBlocker(channel, model)))].join("、")
    : !hasBoundChannel && model.channels?.length ? "已绑定渠道不可用" : "";
  return {
    matching, available, hasBoundChannel, providerNames, reason,
    canEnable: !model.enabled && available.length > 0,
    missing: !available.length || (model.enabled && !hasBoundChannel),
  };
}

export type ModelAvailability = ReturnType<typeof modelAvailability>;
