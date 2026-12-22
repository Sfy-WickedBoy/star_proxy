import { attemptKey, newRequestId, PendingRequests } from "./pending-requests";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

export const LOCAL_LAB = import.meta.env.BASE_URL === "/lab/" && API_BASE_URL === "" &&
  window.location.hostname === "127.0.0.1" && window.location.pathname.startsWith("/lab/");

export const EMBEDDED = import.meta.env.BASE_URL === "/workspace/studio/tools/" && !API_BASE_URL;

export type SelectedKey = { accountId: string; keyId: string; csrfToken: string };
export type ToolConnection = {
  scope: string;
  requestScope: number;
  riskMessage?: string;
  onRisk?: (message: string) => void;
  close: () => void;
  send: (path: string, init: RequestInit) => Promise<Response>;
};
export type ToolAccess = string | ToolConnection;

function toolFetch(path: string, access: ToolAccess, init: RequestInit) {
  if (typeof access !== "string") return access.send(path, init);
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${access.trim()}`);
  return fetch(`${API_BASE_URL}${path}`, { ...init, headers, credentials: "omit", redirect: "error" });
}

let requestScope = 0;

// A connection belongs to exactly one selection. A later choice must never
// replace the key in a pending upload, batch generation or polling loop.
export function connectTool(access: string | SelectedKey, onExpired: (message: string) => void): ToolConnection {
  const controller = new AbortController();
  const scope = typeof access === "string" ? apiKeyFingerprint(access) :
    `workspace:${encodeURIComponent(access.accountId)}:${encodeURIComponent(access.keyId)}`;
  return {
    scope, requestScope: ++requestScope,
    close: () => {
      controller.abort();
      clearCacheForScope(scope);
    },
    async send(path, init) {
      const { signal } = controller;
      signal.throwIfAborted();
      const options = { ...init, signal: init.signal ? AbortSignal.any([init.signal, signal]) : signal };
      let response: Response;
      if (typeof access === "string") {
        response = await toolFetch(path, access, options);
      } else {
        const headers = new Headers(init.headers);
        headers.set("X-Studio-Key-Id", access.keyId);
        headers.set("X-CSRF-Token", access.csrfToken);
        response = await fetch("/api/customer/studio" + path, {
          ...options, headers, credentials: "same-origin", cache: "no-store", redirect: "error",
        });
      }
      signal.throwIfAborted();
      const risk = response.headers.get("X-Account-Risk");
      if (risk === "warning" || risk === "limited") {
        this.riskMessage = risk === "warning"
          ? "检测到异常调用，请暂停批量请求并核对账号使用情况。持续异常可能导致限流。"
          : "异常调用持续，相关新请求已暂停。请联系管理员复核后恢复。";
        this.onRisk?.(this.riskMessage);
      }
      if ([401, 403, 404].includes(response.status)) {
        const code = (await response.clone().json().catch(() => null))?.error?.code;
        if (!signal.aborted && (response.status === 401 ||
            ["studio_key_unavailable", "api_key_ip_denied", "invalid_project_binding", "customer_csrf_failed"].includes(code))) {
          onExpired(code === "customer_session_required" || code === "customer_csrf_failed"
            ? "工作台登录状态已变更，请重新连接。"
            : "当前业务 Key 已失效或访问受限，请重新选择或输入有效的 Key。");
        }
      }
      return response;
    },
  };
}

export const DEFAULT_MODEL = "doubao-seedance-2.0";

export type VideoModelOption = {
  id: string;
  label: string;
  resolutions: string[];
  durationMax: number;
};

const customVideoLimits = { resolutions: ["480p", "720p", "1080p", "4k"], durationMax: 15 };
const DEFAULT_VIDEO_MODELS: VideoModelOption[] = [
  { id: "doubao-seedance-2.5", label: "Doubao-Seedance-2.5", resolutions: ["480p", "720p", "1080p"], durationMax: 30 },
  { id: "doubao-seedance-2.6", label: "Doubao-Seedance-2.6", resolutions: ["720p", "1080p", "4k"], durationMax: 30 },
  { id: "doubao-seedance-2.5-flash", label: "Doubao-Seedance-2.5-Flash", resolutions: ["480p", "720p"], durationMax: 30 },
  { id: "doubao-seedance-2.0", label: "Doubao-Seedance-2.0", resolutions: ["480p", "720p", "1080p"], durationMax: 15 },
  { id: "doubao-seedance-2.0-fast", label: "Doubao-Seedance-2.0-Fast", resolutions: ["480p", "720p"], durationMax: 15 },
  { id: "doubao-seedance-2.0-mini", label: "Doubao-Seedance-2.0-Mini", resolutions: ["480p", "720p"], durationMax: 15 },
];

const RETIRED_VIDEO_MODELS = new Set([
  "doubao-seedance-1.0-pro",
  "doubao-seedance-1.0-pro-fast",
  "seedance-1.0-pro",
  "seedance-1.0-pro-fast",
  "doubao-seedance-1-0-pro-250528",
  "doubao-seedance-1-0-pro-fast-251015",
  "doubao-seedance-1.5-pro",
  "doubao-seedance-1-5-pro-251215",
]);

function readVideoModels(): VideoModelOption[] {
  const configured = String(import.meta.env.VITE_VIDEO_MODELS || "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean)
    .flatMap((item) => {
      const [id, label] = item.split("|").map((part) => part.trim());
      return id && !RETIRED_VIDEO_MODELS.has(id)
        ? [{ id, label: label || id }]
        : [];
    });
  const models = new Map(
    DEFAULT_VIDEO_MODELS.map((model) => [model.id, model]),
  );
  for (const model of configured) models.set(model.id, { ...(models.get(model.id) ?? customVideoLimits), ...model });
  return [...models.values()];
}

export const VIDEO_MODELS = readVideoModels();

export function videoLimits(id: string) {
  return VIDEO_MODELS.find((model) => model.id === id) ?? customVideoLimits;
}

export function requiresVideoIdentifier(modelId: string | undefined, required: boolean) {
  return required && DEFAULT_VIDEO_MODELS.some(({ id }) => id === modelId);
}

const missingIdentifier = "请补填当前抽卡师的固定脱敏 ID。";
const identifierFormat = "请使用 1～64 位英文字母、数字、下划线或连字符，至少包含一个字母或数字。";

export function videoIdentifierError(value: string) {
  if (!value.trim()) return missingIdentifier;
  if (value.length > 64) return "脱敏 ID 超过 64 个字符，请核对平台分配的编码，不要自行截短。";
  if (/(?:^|[_-])(?:86[_-]?)?1[3-9][0-9][_-]?[0-9]{4}[_-]?[0-9]{4}(?:$|[_-])/.test(value) || /@|vap_live_|^sk[-_]/i.test(value))
    return "请改用平台分配的脱敏 ID，不能填写手机号、邮箱或密钥。";
  if (/[^A-Za-z0-9_-]/.test(value) || !/[A-Za-z0-9]/.test(value))
    return identifierFormat + "请检查空格和特殊字符。";
  return "";
}

export class VideoIdentifierInputError extends Error {}
export class VideoIdentifierRateLimitError extends Error {}

function identifierHelp(code: unknown) {
  switch (code) {
    case "safety_identifier_required":
      return missingIdentifier;
    case "safety_identifier_invalid":
      return "脱敏 ID 未通过校验，请核对平台分配的编码。" + identifierFormat;
    case "safety_identifier_rate_limited":
      return "当前用户的视频生成已被限流。请保留原脱敏 ID，暂停提交，稍后再试。如持续受限，请联系平台管理员。";
  }
}

export type VideoTask = {
  id: string;
  status: string;
  model?: string;
  created_at?: number;
  updated_at?: number;
  progress?: number;
  error?: { code?: string; message?: string };
  content?: { video_url?: string; last_frame_url?: string };
  output?: { video_url?: string; last_frame_url?: string };
  video_url?: string;
  last_frame_url?: string;
};

export function videoTaskErrorMessage(error: VideoTask["error"]) {
  return identifierHelp(error?.code) || error?.message || "请检查输入内容后重新生成。";
}

export type ApiSession = {
  authenticated: true;
  apiKeyId: string;
  arkVideoSafetyRequired?: boolean;
};

export type RelayModel = {
  id: string;
  object: "model";
  manufacturer: string;
  displayName: string;
  modality: "text" | "image" | "video" | "embedding" | "audio";
  capabilities: Record<string, unknown>;
};

export type RelayPlatformUsage = {
  prompt_tokens?: number;
  completion_tokens?: number;
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
  input_images?: number;
  output_images?: number;
  input_video_seconds?: number;
  output_video_seconds?: number;
  input_audio_seconds?: number;
  output_audio_seconds?: number;
  characters?: number;
  generated_images?: number;
  video_seconds?: number;
};

export type RelayApiResult = {
  body: Record<string, unknown> & {
    usage?: RelayPlatformUsage;
    platform_usage_status?: "pending";
    platform_meter_version?: string;
  };
  status: number;
  requestId?: string;
};

export type RelayTextStreamOptions = {
  signal?: AbortSignal;
  image?: string;
  onDelta?: (delta: string, accumulated: string) => void;
};

export type VideoGeneratePayload = {
  model: string;
  content: Array<Record<string, unknown>>;
  safety_identifier?: string;
  ratio?: string;
  duration?: number;
  resolution?: string;
  generateAudio: boolean;
  returnLastFrame: boolean;
  metadata?: {
    prompt: string;
    promptDocument?: string;
    assets: Array<
      Pick<
        Asset,
        "id" | "groupId" | "name" | "status" | "assetType" | "previewUrl"
      >
    >;
    durationMode?: "seconds" | "smart";
    generationCount?: number;
  };
};

export type AssetType = "Image" | "Video" | "Audio";

export type MediaMetadata = Record<string, string | number | boolean | null>;

export type UploadResult = {
  url: string;
  uploadId?: string;
  assetType?: AssetType;
  contentType?: string;
  size?: number;
  key?: string;
  mediaMetadata?: MediaMetadata;
};

export type AssetGroup = {
  id: string;
  name: string;
  description: string;
  assetCount?: number;
  createdAt?: string;
};

export type Asset = {
  id: string;
  groupId: string;
  name: string;
  status: string;
  assetType: AssetType;
  previewUrl: string;
  createdAt?: string;
};

export type PageResult<T> = {
  items: T[];
  total: number;
  pageNumber: number;
  pageSize: number;
};

type ApiErrorShape = {
  error?: { message?: string; code?: string };
  detail?: string | Array<{ msg?: string }>;
  message?: string;
  ResponseMetadata?: { Error?: { Message?: string; Code?: string } };
};

type UnknownRecord = Record<string, unknown>;
const inFlightReads = new Map<string, Promise<unknown>>();
const BROWSER_CACHE_PREFIX = "avatar-studio:data-cache:v1";
const BROWSER_CACHE_MAX_AGE_MS = 10 * 60 * 1000;

type BrowserCacheEntry<T> = {
  cachedAt: number;
  data: T;
};

export function apiKeyFingerprint(apiKey: ToolAccess) {
  if (typeof apiKey !== "string") return apiKey.scope;
  let hash = 2166136261;
  for (let index = 0; index < apiKey.length; index += 1) {
    hash ^= apiKey.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(36);
}

function browserCacheKey(
  apiKey: ToolAccess,
  resource: "groups" | "assets",
  path: string,
) {
  return `${BROWSER_CACHE_PREFIX}:${apiKeyFingerprint(apiKey)}:${resource}:${encodeURIComponent(path)}`;
}

function readBrowserCache<T>(key: string): T | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(key);
    if (!raw) return null;
    const entry = JSON.parse(raw) as BrowserCacheEntry<T>;
    if (
      !entry.cachedAt ||
      Date.now() - entry.cachedAt > BROWSER_CACHE_MAX_AGE_MS
    ) {
      window.sessionStorage.removeItem(key);
      return null;
    }
    return entry.data;
  } catch {
    return null;
  }
}

function writeBrowserCache<T>(key: string, data: T) {
  if (typeof window === "undefined") return;
  try {
    const entry: BrowserCacheEntry<T> = { cachedAt: Date.now(), data };
    window.sessionStorage.setItem(key, JSON.stringify(entry));
  } catch {
    // Private browsing and storage quotas must not block normal API requests.
  }
}

function invalidateBrowserCache(apiKey: ToolAccess, resource?: "groups" | "assets") {
  clearCacheForScope(apiKeyFingerprint(apiKey), resource);
}

function clearCacheForScope(fingerprint: string, resource?: "groups" | "assets") {
  if (typeof window === "undefined") return;
  const scope = `${BROWSER_CACHE_PREFIX}:${fingerprint}:`;
  const prefix = resource ? `${scope}${resource}:` : scope;
  try {
    const removals: string[] = [];
    for (let index = 0; index < window.sessionStorage.length; index += 1) {
      const key = window.sessionStorage.key(index);
      if (key?.startsWith(prefix)) removals.push(key);
    }
    for (const key of removals) window.sessionStorage.removeItem(key);
  } catch {
    // Cache invalidation is best-effort; network data remains authoritative.
  }
}

function isRecord(value: unknown): value is UnknownRecord {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function firstValue(record: UnknownRecord, keys: string[]) {
  for (const key of keys) {
    if (record[key] !== undefined && record[key] !== null) return record[key];
  }
  return undefined;
}

function firstString(record: UnknownRecord, keys: string[], fallback = "") {
  const value = firstValue(record, keys);
  return typeof value === "string" || typeof value === "number"
    ? String(value)
    : fallback;
}

function firstNumber(record: UnknownRecord, keys: string[]) {
  const value = firstValue(record, keys);
  const number = typeof value === "number" ? value : Number(value);
  return Number.isFinite(number) ? number : undefined;
}

function normalizeAssetType(value: string): AssetType {
  const normalized = value.trim().toLowerCase();
  if (normalized === "video") return "Video";
  if (normalized === "audio") return "Audio";
  return "Image";
}

function resultRecord(value: unknown): UnknownRecord {
  if (!isRecord(value)) return {};
  const result = firstValue(value, ["Result", "result", "Data", "data"]);
  return isRecord(result) ? result : value;
}

function resultItems(value: unknown, keys: string[]) {
  const result = resultRecord(value);
  for (const key of [...keys, "Items", "items", "List", "list"]) {
    const candidate = result[key];
    if (Array.isArray(candidate)) return candidate.filter(isRecord);
  }
  return [];
}

function errorMessage(value: unknown, status: number) {
  if (!isRecord(value)) return `请求失败（HTTP ${status}）`;
  const data = value as ApiErrorShape;
  if (data.error?.message) return data.error.message;
  if (data.ResponseMetadata?.Error?.Message)
    return data.ResponseMetadata.Error.Message;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    const details = data.detail
      .map((item) => item.msg)
      .filter(Boolean)
      .join("；");
    if (details) return details;
  }
  return data.message || `请求失败（HTTP ${status}）`;
}

function requestError(data: unknown, message: string, status: number, requestId?: string | null) {
  const suffix = requestId ? `（请求 ID：${requestId}）` : "";
  if (isRecord(data) && isRecord(data.error)) {
    const { code, fields } = data.error;
    const help = identifierHelp(code);
    if (help) {
      if (code === "safety_identifier_rate_limited" && status === 429)
        return new VideoIdentifierRateLimitError(help + suffix);
      if (code !== "safety_identifier_rate_limited" && status === 422)
        return new VideoIdentifierInputError(help + suffix);
      return new Error("任务状态尚未确认，请先核对任务记录，避免重复提交。" + suffix);
    }
    if (code === "video_parameter_unsupported" && Array.isArray(fields) && fields.includes("safety_identifier"))
      return new Error("当前模型不支持抽卡师脱敏 ID，请移除该字段或选择国内方舟视频模型。" + suffix);
  }
  return new Error(message + suffix);
}

export class TemporaryReadError extends Error {}

async function apiRequest<T>(
  path: string,
  apiKey: ToolAccess,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body && !(init.body instanceof FormData))
    headers.set("Content-Type", "application/json");

  const response = await toolFetch(path, apiKey, { ...init, headers });
  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let data: unknown = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { message: text };
    }
  }
  if (!init.method && (response.status === 429 || response.status >= 500)) {
    throw new TemporaryReadError(errorMessage(data, response.status));
  }
  if (!response.ok) throw requestError(data, errorMessage(data, response.status), response.status);
  return data as T;
}

async function relayRequest(
  path: string,
  apiKey: ToolAccess,
  init: RequestInit = {},
): Promise<RelayApiResult> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body) headers.set("Content-Type", "application/json");

  let response: Response;
  let text: string;
  try {
    response = await toolFetch(path, apiKey, { ...init, headers });
    text = await response.text();
  } catch (error) {
    if (init.method === "POST") {
      throw new Error("连接中断，但上游可能仍在执行。请勿重复付费提交；生图可用相同输入再次查询原请求，必要时联系管理员核对。");
    }
    throw error;
  }
  let data: unknown = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { message: text };
    }
  }
  if (!response.ok) {
    const jsonError = isRecord(data) && isRecord(data.error);
    const message = !jsonError && [502, 504].includes(response.status)
      ? "网关或供应商响应中断，上游结果尚未确认，请勿更换幂等键重复提交。"
      : errorMessage(data, response.status);
    throw requestError(data, message, response.status, response.headers.get("x-request-id"));
  }
  return {
    body: isRecord(data) ? data : {},
    status: response.status,
    requestId: response.headers.get("x-request-id") || undefined,
  };
}

export async function authenticateApiKey(apiKey: ToolAccess) {
  const result = await apiRequest<ApiSession>("/api/auth/me", apiKey);
  if (result?.authenticated !== true || !result.apiKeyId) throw new Error("业务 Key 验证未完成，请重试。");
  return result;
}

export async function listRelayModels(apiKey: ToolAccess): Promise<RelayModel[]> {
  const result = await relayRequest("/v1/models", apiKey);
  const models = Array.isArray(result.body.data) ? result.body.data : [];
  return models.filter(isRecord).flatMap((item) => {
    const id = firstString(item, ["id"]);
    const modality = firstString(item, ["modality"]);
    if (
      !id ||
      !new Set(["text", "image", "video", "embedding", "audio"]).has(modality)
    )
      return [];
    return [
      {
        id,
        object: "model" as const,
        manufacturer: firstString(item, ["manufacturer"]),
        displayName: firstString(item, ["display_name", "displayName"], id),
        modality: modality as RelayModel["modality"],
        capabilities: isRecord(item.capabilities) ? item.capabilities : {},
      },
    ];
  });
}

export type ProjectPrice = {
  metric: string;
  dimension: string;
  unitSize: number;
  effectiveYuan: string;
};

export type ProjectPriceBook = {
  month: string;
  enabled: boolean;
  prices: Map<string, ProjectPrice[]>;
};

export async function listRelayPricing(apiKey: ToolAccess, signal: AbortSignal): Promise<ProjectPriceBook> {
  const { body } = await relayRequest("/v1/pricing", apiKey, { signal });
  if (body.currency !== "CNY" || body.tax_inclusive !== false || !Array.isArray(body.data)
    || typeof body.billing_enabled !== "boolean") throw new Error("无法识别当前项目价目");
  const prices = new Map<string, ProjectPrice[]>();
  for (const item of body.data) {
    if (!isRecord(item) || typeof item.id !== "string" || item.configured !== true || !Array.isArray(item.prices)) continue;
    const rules = item.prices.filter(isRecord).flatMap((price): ProjectPrice[] => {
      if (typeof price.metric !== "string" || typeof price.unit_size !== "number" ||
        !Number.isSafeInteger(price.unit_size) || price.unit_size < 1 ||
        typeof price.effective_price_yuan !== "string" || !/^\d+(?:\.\d+)?$/.test(price.effective_price_yuan)) return [];
      return [{
        metric: price.metric,
        dimension: firstString(price, ["dimension"]),
        unitSize: price.unit_size,
        effectiveYuan: price.effective_price_yuan,
      }];
    });
    if (rules.length && rules.length === item.prices.length) prices.set(item.id, rules);
  }
  return { month: firstString(body, ["month"]), enabled: body.billing_enabled, prices };
}

export function testRelayText(
  apiKey: ToolAccess, model: string, prompt: string,
  options: { responses?: boolean; image?: string } = {},
) {
  if (options.responses) {
    const input = options.image
      ? [{ role: "user", content: [
          { type: "input_image", image_url: options.image }, { type: "input_text", text: prompt },
        ] }]
      : prompt;
    return relayRequest("/v1/responses", apiKey, {
      method: "POST",
      body: JSON.stringify({ model, input, max_output_tokens: 512 }),
    });
  }
  const content = options.image
    ? [{ type: "image_url", image_url: { url: options.image } }, { type: "text", text: prompt }]
    : prompt;
  return relayRequest("/v1/chat/completions", apiKey, {
    method: "POST",
    body: JSON.stringify({ model, messages: [{ role: "user", content }], stream: false, max_tokens: 512 }),
  });
}

export function testRelayTranslation(
  apiKey: ToolAccess,
  model: string,
  text: string,
  targetLanguage: string,
  sourceLanguage?: string,
) {
  return relayRequest("/v1/responses", apiKey, {
    method: "POST",
    body: JSON.stringify({
      model,
      input: [
        {
          role: "user",
          content: [
            {
              type: "input_text",
              text,
              translation_options: {
                ...(sourceLanguage ? { source_language: sourceLanguage } : {}),
                target_language: targetLanguage,
              },
            },
          ],
        },
      ],
      stream: false,
    }),
  });
}

function streamTextValue(value: unknown): string {
  if (typeof value === "string") return value;
  if (!Array.isArray(value)) return "";
  return value
    .flatMap((item) => {
      if (typeof item === "string") return [item];
      if (!isRecord(item)) return [];
      const text = firstString(item, ["text", "content"]);
      return text ? [text] : [];
    })
    .join("");
}

function chatStreamDelta(event: UnknownRecord): string {
  const choice =
    Array.isArray(event.choices) && isRecord(event.choices[0])
      ? event.choices[0]
      : {};
  const delta = isRecord(choice.delta) ? choice.delta : {};
  return (
    streamTextValue(delta.content) || streamTextValue(delta.reasoning_content)
  );
}

export async function testRelayTextStream(
  apiKey: ToolAccess,
  model: string,
  prompt: string,
  options: RelayTextStreamOptions = {},
): Promise<RelayApiResult> {
  const content = options.image
    ? [
        { type: "image_url", image_url: { url: options.image } },
        { type: "text", text: prompt },
      ]
    : prompt;
  const response = await toolFetch("/v1/chat/completions", apiKey, {
    method: "POST",
    headers: {
      Accept: "text/event-stream",
      "Content-Type": "application/json",
    },
    signal: options.signal,
    body: JSON.stringify({
      model,
      messages: [{ role: "user", content }],
      stream: true,
      stream_options: { include_usage: true },
      max_tokens: 512,
    }),
  });

  if (!response.ok) {
    const text = await response.text();
    let data: unknown = {};
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = { message: text };
      }
    }
    throw new Error(errorMessage(data, response.status));
  }
  if (!response.body) throw new Error("浏览器未收到可读取的流式响应");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let accumulated = "";
  let usage: Record<string, unknown> = {};
  let requestId = response.headers.get("x-request-id") || undefined;
  let completed = false;

  function consumeLine(rawLine: string) {
    const line = rawLine.endsWith("\r") ? rawLine.slice(0, -1) : rawLine;
    if (!line.startsWith("data:")) return;
    const payload = line.slice(5).trimStart();
    if (payload === "[DONE]") {
      completed = true;
      return;
    }
    if (!payload) return;
    let event: unknown;
    try {
      event = JSON.parse(payload);
    } catch {
      return;
    }
    if (!isRecord(event)) return;
    if (isRecord(event.error)) {
      throw new Error(errorMessage(event, 502));
    }
    if (!requestId) requestId = firstString(event, ["id"]) || undefined;
    if (isRecord(event.usage)) usage = event.usage;
    const delta = chatStreamDelta(event);
    if (!delta) return;
    accumulated += delta;
    options.onDelta?.(delta, accumulated);
  }

  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";
      for (const line of lines) consumeLine(line);
      if (done) break;
    }
    if (buffer) consumeLine(buffer);
    if (!completed) throw new Error("流式连接提前结束，已收到的内容仅为部分结果，请勿自动重试付费请求。");
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error("流式连接中断，当前内容可能不完整；上游可能仍在执行，请勿自动重复付费调用。");
    }
    throw error;
  } finally {
    reader.releaseLock();
  }

  return {
    status: response.status,
    requestId,
    body: {
      id: requestId,
      object: "chat.completion",
      model,
      choices: [
        {
          index: 0,
          message: { role: "assistant", content: accumulated },
          finish_reason: "stop",
        },
      ],
      ...(Object.keys(usage).length ? { usage } : {}),
    },
  };
}

export function testRelayImage(
  apiKey: ToolAccess,
  model: string,
  prompt: string,
  idempotencyKey: string,
  image?: string,
) {
  return relayRequest("/v1/images/generations", apiKey, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify({
      model,
      prompt,
      n: 1,
      response_format: "url",
      ...(image ? { image } : {}),
    }),
  });
}

export function testRelayEmbedding(
  apiKey: ToolAccess,
  model: string,
  input: string,
) {
  return relayRequest("/v1/embeddings", apiKey, {
    method: "POST",
    body: JSON.stringify({ model, input, encoding_format: "float" }),
  });
}

export async function testRelaySpeech(
  apiKey: ToolAccess,
  model: string,
  input: string,
  voice: string,
): Promise<RelayApiResult> {
  const response = await toolFetch("/v1/audio/speech", apiKey, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ model, input, voice, response_format: "mp3" }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(errorMessage(body, response.status));
  }
  const audioUrl = URL.createObjectURL(await response.blob());
  const usage: RelayPlatformUsage = {};
  const usageHeaders: [keyof RelayPlatformUsage, string][] = [
    ["characters", "x-platform-usage-characters"],
    ["input_tokens", "x-platform-usage-input-tokens"],
    ["output_tokens", "x-platform-usage-output-tokens"],
    ["total_tokens", "x-platform-usage-total-tokens"],
  ];
  for (const [field, header] of usageHeaders) {
    const value = response.headers.get(header);
    if (value !== null && /^\d+(?:\.\d+)?$/.test(value)) usage[field] = Number(value);
  }
  const usageStatus = response.headers.get("x-platform-usage-status");
  const meterVersion = response.headers.get("x-platform-meter-version");
  return {
    status: response.status,
    requestId: response.headers.get("x-request-id") || undefined,
    body: {
      model,
      audio_url: audioUrl,
      ...(Object.keys(usage).length ? { usage } : {}),
      ...(usageStatus === "pending" ? { platform_usage_status: "pending" as const } : {}),
      ...(meterVersion ? { platform_meter_version: meterVersion } : {}),
    },
  };
}

export function testRelayTranscription(
  apiKey: ToolAccess,
  model: string,
  url: string,
  idempotencyKey: string,
) {
  return relayRequest("/v1/audio/transcriptions", apiKey, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify({ model, url }),
  });
}

export function getRelayTranscription(apiKey: ToolAccess, taskId: string) {
  return relayRequest(
    `/v1/audio/transcriptions/${encodeURIComponent(taskId)}`,
    apiKey,
  );
}

export function testRelayAudioGeneration(
  apiKey: ToolAccess,
  model: string,
  prompt: string,
) {
  return relayRequest("/v1/audio/generations", apiKey, {
    method: "POST",
    body: JSON.stringify({ model, prompt, format: "mp3" }),
  });
}

export function testRelayVideo(
  apiKey: ToolAccess,
  payload: { model: string; prompt: string; image?: string; duration?: number; safety_identifier?: string },
  idempotencyKey: string,
) {
  const content: Array<Record<string, unknown>> = [
    { type: "text", text: payload.prompt },
  ];
  if (payload.image) {
    content.push({
      type: "image_url",
      image_url: { url: payload.image },
      role: "first_frame",
    });
  }
  return relayRequest("/api/v3/contents/generations/tasks", apiKey, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify({
      model: payload.model,
      content,
      safety_identifier: payload.safety_identifier,
      ...(payload.duration != null ? { duration: payload.duration } : {}),
    }),
  });
}

export function getRelayVideoTask(apiKey: ToolAccess, taskId: string) {
  return relayRequest(
    `/api/v3/contents/generations/tasks/${encodeURIComponent(taskId)}`,
    apiKey,
  );
}

async function apiRead<T>(path: string, apiKey: ToolAccess): Promise<T> {
  const cacheKey = `${typeof apiKey === "string" ? apiKey : apiKey.requestScope}\u0000${path}`;
  const existing = inFlightReads.get(cacheKey);
  if (existing) return existing as Promise<T>;
  const request = apiRequest<T>(path, apiKey);
  inFlightReads.set(cacheKey, request);
  try {
    return await request;
  } finally {
    if (inFlightReads.get(cacheKey) === request) inFlightReads.delete(cacheKey);
  }
}

function queryString(params: Record<string, string | number | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  return search.toString();
}

function assetGroupsListPath(
  options: { pageNumber?: number; pageSize?: number; name?: string } = {},
) {
  const pageNumber = options.pageNumber ?? 1;
  const pageSize = options.pageSize ?? 20;
  const query = queryString({
    pageNumber,
    pageSize,
    name: options.name?.trim(),
  });
  return { pageNumber, pageSize, path: `/api/asset-group/list?${query}` };
}

function assetsListPath(
  groupId: string,
  options: { pageNumber?: number; pageSize?: number; name?: string } = {},
) {
  const pageNumber = options.pageNumber ?? 1;
  const pageSize = options.pageSize ?? 20;
  const query = queryString({
    groupId,
    pageNumber,
    pageSize,
    name: options.name?.trim(),
  });
  return { pageNumber, pageSize, path: `/api/asset/list?${query}` };
}

export function normalizeAssetGroups(
  response: unknown,
  pageNumber: number,
  pageSize: number,
): PageResult<AssetGroup> {
  const result = resultRecord(response);
  const items = resultItems(response, [
    "AssetGroups",
    "assetGroups",
    "Groups",
    "groups",
  ])
    .map((item): AssetGroup => ({
      id: firstString(item, [
        "Id",
        "id",
        "GroupId",
        "groupId",
        "AssetGroupId",
        "assetGroupId",
      ]),
      name: firstString(
        item,
        ["Name", "name", "GroupName", "groupName"],
        "未命名素材库",
      ),
      description: firstString(item, ["Description", "description"]),
      assetCount: firstNumber(item, [
        "AssetCount",
        "assetCount",
        "TotalAssetCount",
        "totalAssetCount",
      ]),
      createdAt: firstString(item, [
        "CreateTime",
        "createTime",
        "CreatedAt",
        "createdAt",
      ]),
    }))
    .filter((item) => item.id);
  return {
    items,
    total:
      firstNumber(result, ["TotalCount", "totalCount", "Total", "total"]) ??
      items.length,
    pageNumber,
    pageSize,
  };
}

export function normalizeAssets(
  response: unknown,
  groupId: string,
  pageNumber: number,
  pageSize: number,
): PageResult<Asset> {
  const result = resultRecord(response);
  const items = resultItems(response, [
    "Assets",
    "assets",
    "AssetList",
    "assetList",
  ])
    .map((item): Asset => ({
      id: firstString(item, ["Id", "id", "AssetId", "assetId"]),
      groupId: firstString(
        item,
        ["GroupId", "groupId", "AssetGroupId", "assetGroupId"],
        groupId,
      ),
      name: firstString(
        item,
        ["Name", "name", "AssetName", "assetName"],
        "未命名素材",
      ),
      status: firstString(
        item,
        ["Status", "status", "AssetStatus", "assetStatus"],
        "Unknown",
      ),
      assetType: normalizeAssetType(
        firstString(item, ["AssetType", "assetType", "Type", "type"], "Image"),
      ),
      previewUrl: firstString(item, [
        "URL",
        "Url",
        "url",
        "PreviewUrl",
        "previewUrl",
        "ImageUrl",
        "imageUrl",
        "CoverUrl",
        "coverUrl",
      ]),
      createdAt: firstString(item, [
        "CreateTime",
        "createTime",
        "CreatedAt",
        "createdAt",
      ]),
    }))
    .filter((item) => item.id);
  return {
    items,
    total:
      firstNumber(result, ["TotalCount", "totalCount", "Total", "total"]) ??
      items.length,
    pageNumber,
    pageSize,
  };
}

export async function listAssetGroups(
  apiKey: ToolAccess,
  options: { pageNumber?: number; pageSize?: number; name?: string } = {},
) {
  const { pageNumber, pageSize, path } = assetGroupsListPath(options);
  const response = await apiRead<unknown>(path, apiKey);
  const result = normalizeAssetGroups(response, pageNumber, pageSize);
  writeBrowserCache(browserCacheKey(apiKey, "groups", path), result);
  return result;
}

export function readCachedAssetGroups(
  apiKey: ToolAccess,
  options: { pageNumber?: number; pageSize?: number; name?: string } = {},
) {
  const { path } = assetGroupsListPath(options);
  return readBrowserCache<PageResult<AssetGroup>>(
    browserCacheKey(apiKey, "groups", path),
  );
}

export async function createAssetGroup(
  apiKey: ToolAccess,
  name: string,
  description = "",
) {
  const result = await apiRequest<unknown>("/api/asset-group/create", apiKey, {
    method: "POST",
    body: JSON.stringify({
      name: name.trim(),
      description: description.trim(),
    }),
  });
  invalidateBrowserCache(apiKey, "groups");
  const record = resultRecord(result);
  const nestedGroup = firstValue(record, [
    "AssetGroup",
    "assetGroup",
    "Group",
    "group",
  ]);
  const source = isRecord(nestedGroup) ? nestedGroup : record;
  return firstString(source, [
    "Id",
    "id",
    "GroupId",
    "groupId",
    "AssetGroupId",
    "assetGroupId",
  ]);
}

export async function updateAssetGroup(
  apiKey: ToolAccess,
  groupId: string,
  name: string,
  description: string,
) {
  const result = await apiRequest<unknown>("/api/asset-group/update", apiKey, {
    method: "PUT",
    body: JSON.stringify({
      groupId,
      name: name.trim(),
      description: description.trim(),
    }),
  });
  invalidateBrowserCache(apiKey, "groups");
  return result;
}

export async function deleteAssetGroup(apiKey: ToolAccess, groupId: string) {
  const result = await apiRequest<unknown>(
    `/api/asset-group/delete?${queryString({ groupId })}`,
    apiKey,
    { method: "DELETE" },
  );
  invalidateBrowserCache(apiKey);
  return result;
}

export async function listAssets(
  apiKey: ToolAccess,
  groupId: string,
  options: { pageNumber?: number; pageSize?: number; name?: string } = {},
) {
  const { pageNumber, pageSize, path } = assetsListPath(groupId, options);
  const response = await apiRead<unknown>(path, apiKey);
  const result = normalizeAssets(response, groupId, pageNumber, pageSize);
  writeBrowserCache(browserCacheKey(apiKey, "assets", path), result);
  return result;
}

export function readCachedAssets(
  apiKey: ToolAccess,
  groupId: string,
  options: { pageNumber?: number; pageSize?: number; name?: string } = {},
) {
  const { path } = assetsListPath(groupId, options);
  return readBrowserCache<PageResult<Asset>>(
    browserCacheKey(apiKey, "assets", path),
  );
}

export function uploadAssetFile(file: File, apiKey: ToolAccess) {
  const form = new FormData();
  form.append("file", file);
  return apiRequest<UploadResult>("/api/asset/upload-file", apiKey, {
    method: "POST",
    body: form,
  });
}

export async function createAsset(
  apiKey: ToolAccess,
  groupId: string,
  upload: UploadResult,
  name?: string,
) {
  const result = await apiRequest<unknown>("/api/asset/create", apiKey, {
    method: "POST",
    body: JSON.stringify({
      groupId,
      url: upload.url,
      uploadId: upload.uploadId || undefined,
      assetType: upload.assetType || "Image",
      name: name?.trim() || undefined,
    }),
  });
  invalidateBrowserCache(apiKey, "assets");
  return result;
}

export async function updateAsset(
  apiKey: ToolAccess,
  assetId: string,
  name: string,
) {
  const result = await apiRequest<unknown>("/api/asset/update", apiKey, {
    method: "PUT",
    body: JSON.stringify({ assetId, name: name.trim() }),
  });
  invalidateBrowserCache(apiKey, "assets");
  return result;
}

export async function deleteAsset(apiKey: ToolAccess, assetId: string) {
  const result = await apiRequest<unknown>(
    `/api/asset/delete?${queryString({ assetId })}`,
    apiKey,
    { method: "DELETE" },
  );
  invalidateBrowserCache(apiKey, "assets");
  return result;
}

export function isAssetActive(asset: Asset) {
  return asset.status.toLowerCase() === "active";
}

export function assetUri(assetId: string) {
  return `asset://${assetId}`;
}

export type ReferenceAsset = Pick<Asset, "id" | "assetType">;

export function assetTypeOf(
  asset: Partial<Pick<Asset, "assetType">> | AssetType,
): AssetType {
  const value = typeof asset === "string" ? asset : asset.assetType;
  return value === "Video" || value === "Audio" ? value : "Image";
}

export function assetTypeLabel(
  asset: Partial<Pick<Asset, "assetType">> | AssetType,
) {
  const assetType = assetTypeOf(asset);
  if (assetType === "Video") return "视频";
  if (assetType === "Audio") return "音频";
  return "图片";
}

export function assetReferenceLabel(
  asset: ReferenceAsset,
  selectedAssets: ReferenceAsset[],
) {
  const assetType = assetTypeOf(asset);
  const sameTypeIndex = selectedAssets
    .filter((candidate) => assetTypeOf(candidate) === assetType)
    .findIndex((candidate) => candidate.id === asset.id);
  return `${assetTypeLabel(asset)}${Math.max(0, sameTypeIndex) + 1}`;
}

export function assetContentItem(
  asset: ReferenceAsset,
): Record<string, unknown> {
  const url = assetUri(asset.id);
  const assetType = assetTypeOf(asset);
  if (assetType === "Video") {
    return { type: "video_url", video_url: { url }, role: "reference_video" };
  }
  if (assetType === "Audio") {
    return { type: "audio_url", audio_url: { url }, role: "reference_audio" };
  }
  return { type: "image_url", image_url: { url }, role: "reference_image" };
}

export const newVideoRequestKey = newRequestId;

function videoRequestBody(payload: VideoGeneratePayload) {
  const {
    metadata: _localMetadata,
    generateAudio,
    returnLastFrame,
    ...nativePayload
  } = payload;
  void _localMetadata;
  return JSON.stringify({
    ...nativePayload,
    generate_audio: generateAudio,
    return_last_frame: returnLastFrame,
  });
}

export function generateVideo(payload: VideoGeneratePayload, apiKey: ToolAccess, requestKey = newVideoRequestKey()) {
  return apiRequest<VideoTask>("/api/v3/contents/generations/tasks", apiKey, {
    method: "POST",
    headers: { "Idempotency-Key": requestKey },
    body: videoRequestBody(payload),
  });
}

export class VideoSubmissions {
  constructor(private readonly pending = new PendingRequests()) {}
  private sending = false;
  private revision = 0;

  detach() {
    this.revision += 1;
  }

  clear() {
    this.detach();
    this.pending.clear("create");
  }

  async submit(
    payload: VideoGeneratePayload, access: ToolAccess, count: number, action: string,
    onCreated: (task: VideoTask) => void,
  ) {
    if (this.sending) throw new Error("正在提交视频任务，请稍候");
    const revision = this.revision;
    const scope = typeof access === "string" ? apiKeyFingerprint(access.trim()) : access.scope;
    const identity = JSON.stringify([scope, action, videoRequestBody(payload)]);
    this.sending = true;
    try {
      let attempt = await this.pending.prepare({
        kind: "create", action, model: payload.model, prompt: payload.metadata?.prompt ?? "",
        promptDocument: payload.metadata?.promptDocument, assets: payload.metadata?.assets,
        ratio: payload.ratio ?? "adaptive", duration: payload.duration,
        resolution: payload.resolution ?? "720p", generateAudio: payload.generateAudio,
        needsIdentifier: payload.safety_identifier !== undefined,
      }, identity, count);
      while (this.revision === revision && this.pending.current(attempt)) {
        let task: VideoTask;
        try {
          task = await generateVideo(payload, access, attemptKey(attempt));
        } catch (error) {
          if (this.revision !== revision || !this.pending.current(attempt)) return false;
          if (error instanceof VideoIdentifierInputError || error instanceof VideoIdentifierRateLimitError)
            this.pending.clear("create");
          throw error;
        }
        if (this.revision !== revision || !this.pending.current(attempt)) return false;
        if (typeof task?.id !== "string" || !task.id.trim()) throw new Error("视频服务未返回任务 ID");
        onCreated(task);
        const next = await this.pending.acknowledge(attempt);
        if (!next) return true;
        attempt = next;
      }
      return false;
    } catch (error) {
      if (this.revision !== revision) return false;
      throw error;
    } finally {
      this.sending = false;
    }
  }
}

export function getVideoTask(
  taskId: string,
  apiKey: ToolAccess,
  signal?: AbortSignal,
) {
  return apiRequest<VideoTask>(
    `/api/v3/contents/generations/tasks/${encodeURIComponent(taskId)}`,
    apiKey,
    { signal },
  );
}

export function cancelVideoTask(taskId: string, apiKey: ToolAccess) {
  return apiRequest<void>(
    `/api/v3/contents/generations/tasks/${encodeURIComponent(taskId)}`,
    apiKey,
    { method: "DELETE" },
  );
}

export function getVideoUrl(task: VideoTask | null) {
  return (
    task?.content?.video_url || task?.output?.video_url || task?.video_url || ""
  );
}

export function getLastFrameUrl(task: VideoTask | null) {
  return (
    task?.content?.last_frame_url ||
    task?.output?.last_frame_url ||
    task?.last_frame_url ||
    ""
  );
}
