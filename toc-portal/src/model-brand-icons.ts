import alibabaCloud from "./assets/model-icons/alibaba-cloud.svg?url";
import anthropic from "./assets/model-icons/anthropic.svg?url";
import baidu from "./assets/model-icons/baidu.svg?url";
import coze from "./assets/model-icons/coze.svg?url";
import deepseek from "./assets/model-icons/deepseek.svg?url";
import doubao from "./assets/model-icons/doubao.svg?url";
import gemini from "./assets/model-icons/gemini.svg?url";
import minimax from "./assets/model-icons/minimax.svg?url";
import openai from "./assets/model-icons/openai.svg?url";
import tencentCloud from "./assets/model-icons/tencent-cloud.svg?url";
import xai from "./assets/model-icons/xai.svg?url";
import zhipu from "./assets/model-icons/zhipu.svg?url";

import type { TocModel } from "./api";

type BrandKey =
  | "alibabaCloud"
  | "anthropic"
  | "baidu"
  | "coze"
  | "deepseek"
  | "doubao"
  | "gemini"
  | "minimax"
  | "openai"
  | "tencentCloud"
  | "xai"
  | "zhipu";

export type ModelBranding = { label: string; src: string };

const brandAssets: Record<BrandKey, ModelBranding> = {
  alibabaCloud: { label: "阿里巴巴", src: alibabaCloud },
  anthropic: { label: "Anthropic", src: anthropic },
  baidu: { label: "百度", src: baidu },
  coze: { label: "字节跳动", src: coze },
  deepseek: { label: "DeepSeek", src: deepseek },
  doubao: { label: "字节跳动", src: doubao },
  gemini: { label: "Google", src: gemini },
  minimax: { label: "MiniMax", src: minimax },
  openai: { label: "OpenAI", src: openai },
  tencentCloud: { label: "腾讯", src: tencentCloud },
  xai: { label: "xAI", src: xai },
  zhipu: { label: "智谱", src: zhipu },
};

const manufacturerAliases: Record<string, BrandKey> = {
  alibaba: "alibabaCloud",
  "alibaba cloud": "alibabaCloud",
  anthropic: "anthropic",
  baidu: "baidu",
  "byte dance": "doubao",
  bytedance: "doubao",
  deepseek: "deepseek",
  google: "gemini",
  "google deepmind": "gemini",
  minimax: "minimax",
  openai: "openai",
  tencent: "tencentCloud",
  "tencent cloud": "tencentCloud",
  xai: "xai",
  zhipu: "zhipu",
  阿里巴巴: "alibabaCloud",
  百度: "baidu",
  字节跳动: "doubao",
  腾讯: "tencentCloud",
  智谱: "zhipu",
};

const modelPrefixes: Array<[string, BrandKey]> = [
  ["anthropic/", "anthropic"],
  ["claude", "anthropic"],
  ["deepseek", "deepseek"],
  ["doubao", "doubao"],
  ["dreamina", "doubao"],
  ["dola", "doubao"],
  ["gemini", "gemini"],
  ["gpt", "openai"],
  ["minimax", "minimax"],
  ["openai/", "openai"],
  ["qwen", "alibabaCloud"],
  ["vega", "tencentCloud"],
  ["wand-vega", "tencentCloud"],
  ["glm", "zhipu"],
  ["ernie", "baidu"],
];

export function modelBranding(model: Pick<TocModel, "id" | "manufacturer">): ModelBranding | undefined {
  const manufacturer = model.manufacturer?.trim().toLocaleLowerCase();
  const manufacturerKey = manufacturer ? manufacturerAliases[manufacturer] : undefined;
  const modelId = model.id.trim().toLocaleLowerCase();
  if (modelId.startsWith("coze-") && (!manufacturerKey || manufacturerKey === "doubao")) return brandAssets.coze;
  if (manufacturerKey) return brandAssets[manufacturerKey];

  const prefix = modelPrefixes.find(([value]) => modelId.startsWith(value));
  return prefix ? brandAssets[prefix[1]] : undefined;
}
