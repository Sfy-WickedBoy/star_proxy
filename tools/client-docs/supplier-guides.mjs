import { readFileSync } from 'node:fs';

// Public, request-relevant channel differences only. Contract tests compare
// these capabilities with the backend's effective per-channel catalogue.
export const supplierLabels = {
  linkcredit: 'LinkCredit（广州）', linkcredit_us: 'LinkCredit（硅谷）',
  vega: 'Vega（腾讯云 TokenHub）',
  volcengine_ark: '火山引擎', deepseek: 'DeepSeek 官方', byteplus_modelark: 'BytePlus', modeltop: 'ModelTop',
  volcengine_speech: '豆包语音', aliyun_bailian: '阿里百炼', minimax: 'MiniMax', maxmodel: 'MaxModel 中转',
};

export const supplierGroups = [
  { id: 'anthropic', label: 'Anthropic' },
  { id: 'deepseek', label: 'DeepSeek' },
  { id: 'google', label: 'Google' },
  { id: 'openai', label: 'OpenAI' },
  { id: 'xai', label: 'xAI' },
  { id: 'bytedance', label: '字节跳动' },
  { id: 'zhipu', label: '智谱' },
  { id: 'baidu', label: '百度' },
  { id: 'alibaba', label: '阿里巴巴' },
  { id: 'tencent', label: '腾讯' },
  { id: 'minimax', label: 'MiniMax' },
];

const linkcreditEngines = JSON.parse(readFileSync(
  new URL('../../backend/app/model_catalog/linkcredit-text.json', import.meta.url), 'utf8',
));
const maxmodelSnapshot = JSON.parse(readFileSync(
  new URL('../../backend/app/model_catalog/maxmodel-2026-12-04.json', import.meta.url), 'utf8',
));
const manufacturerByGroup = {
  Anthropic: 'anthropic', DeepSeek: 'deepseek', Google: 'google', OpenAI: 'openai', xAI: 'xai',
  '字节跳动': 'bytedance', '智谱': 'zhipu', '百度': 'baidu', '阿里巴巴': 'alibaba',
};
const maxmodelById = new Map(maxmodelSnapshot.models.map(model => [model.id, model]));
const aliModelCapabilities = {
  'qwen3.7-max': { chat: true, responses: true, stream: true },
  'qwen3.7-plus': { chat: true, responses: true, stream: true, imageInput: true, maxInputImages: 1 },
  'qwen3.8-flash': { chat: true, responses: true, stream: true, imageInput: true, maxInputImages: 1 },
  'qwen3.8-max': { chat: true, responses: true, stream: true, imageInput: true, maxInputImages: 1 },
  'qwen3-coder-flash': { chat: true, stream: true },
  'qwen3-vl-plus': { chat: true, stream: true, imageInput: true, maxInputImages: 1 },
  'qwen-flash': { chat: true, stream: true },
  'qwen-max': { chat: true, stream: true },
  'qwen-plus': { chat: true, stream: true },
  'text-embedding-v3': { embeddings: true },
  'text-embedding-v4': { embeddings: true },
};

function maxmodelCapabilities(model) {
  const endpoint = model.endpoint;
  const caps = {
    maxmodelEndpoint: endpoint,
    maxmodelDirectoryCapabilities: [...model.capabilities],
  };
  if (endpoint === 'chat' || endpoint === 'responses') {
    caps.chat = endpoint === 'chat';
    caps.responses = endpoint === 'responses';
    caps.stream = true;
    if (model.capabilities.includes('vision')) Object.assign(caps, { vision: true, imageInput: true, maxInputImages: 1 });
    if (model.capabilities.includes('reasoning')) caps.reasoning = true;
    if (model.capabilities.includes('image-generation')) caps.imageGeneration = true;
  } else if (endpoint === 'image') {
    caps.generations = true;
  } else if (endpoint === 'embedding') {
    caps.embeddings = true;
  } else if (endpoint === 'tts') {
    caps.speech = true;
  } else if (endpoint === 'transcription') {
    caps.transcriptions = true;
  }
  return caps;
}

export function modelManufacturer(id) {
  const maxmodelModel = maxmodelById.get(id);
  if (maxmodelModel) return manufacturerByGroup[maxmodelModel.group];
  if (id.startsWith('deepseek-')) return 'deepseek';
  if (id.startsWith('glm-')) return 'zhipu';
  if (/^(doubao-|dreamina-|dola-|coze-)/.test(id)) return 'bytedance';
  if (id.startsWith('gemini-')) return 'google';
  if (id.startsWith('claude-')) return 'anthropic';
  if (id.startsWith('gpt-')) return 'openai';
  if (/^(vega-|wand-vega-)/.test(id)) return 'tencent';
  if (/^(wan|qwen|text-embedding-v)/.test(id)) return 'alibaba';
  if (id.startsWith('minimax-')) return 'minimax';
  throw new Error('Unknown model manufacturer: ' + id);
}

export const supplierPageId = model => 'model-' + model.id + (model.primary ? '' : '-' + model.provider);

export function supplierModels(model) {
  if (model.modality === 'video') return [];
  const primary = model.defaultProvider;
  const variants = [{ ...model, primary: true, provider: primary, supplierLabel: supplierLabels[primary] }];

  if (model.id === 'deepseek-v4.1-flash' || model.id === 'deepseek-v4-pro') {
    variants.push({ ...model, primary: false, provider: 'deepseek', supplierLabel: supplierLabels.deepseek,
      capabilities: { chat: true, responses: true, stream: true, imageInput: model.id === 'deepseek-v4.1-flash' } });
  }
  if (model.id === 'gpt-image-2') {
    Object.assign(variants[0], {
      summary: '同步文生图；最多 10 张，原生返回 Base64',
      capabilities: {
        generations: true, maxN: 10, billingMetric: 'image_tokens', billingUnit: 1000000,
        imageTokenBilling: true, qualityLevels: ['auto', 'low', 'medium', 'high'],
        customSizes: false, outputFormat: false,
      },
    });
  }
  if (Object.hasOwn(linkcreditEngines, model.id)) {
    for (const provider of ['linkcredit', 'linkcredit_us']) {
      if (provider !== primary) variants.push({ ...model, primary: false, provider, supplierLabel: supplierLabels[provider],
        capabilities: { chat: true, stream: true, responses: false }, summary: '文本对话，支持流式输出。' });
    }
  }
  const hasMaxModel = maxmodelById.get(model.id);
  if (hasMaxModel && primary !== 'maxmodel') {
    variants.push({ ...model, primary: false, provider: 'maxmodel', supplierLabel: supplierLabels.maxmodel,
      capabilities: maxmodelCapabilities(hasMaxModel) });
  }
  if (aliModelCapabilities[model.id] && primary !== 'aliyun_bailian') {
    variants.push({ ...model, primary: false, provider: 'aliyun_bailian', supplierLabel: supplierLabels.aliyun_bailian,
      capabilities: { ...aliModelCapabilities[model.id] } });
  }

  const text = ['deepseek-v4.1-flash', 'deepseek-v4-pro', 'glm-5.2'];
  const image = ['doubao-seedream-5.0-pro', 'dola-seedream-5.0-pro', 'dola-seedream-5.0-flash'];
  if (text.includes(model.id)) variants.push({ ...model, primary: false, provider: 'vega', supplierLabel: '腾讯云 TokenHub', capabilities: { chat: true, responses: true, stream: true } });
  if (image.includes(model.id)) variants.push({ ...model, primary: false, provider: 'vega', supplierLabel: '腾讯云 TokenHub', capabilities: { generations: true, imageInput: true, maxInputImages: 10, maxInputImageBytes: 30 * 1024 * 1024, maxN: 1, outputFormat: true } });

  return variants.map(variant => ({ ...variant, manufacturer: modelManufacturer(variant.id) }));
}
