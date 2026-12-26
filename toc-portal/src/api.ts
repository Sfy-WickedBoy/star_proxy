export class CustomerApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "request_failed") {
    super(message);
    this.name = "CustomerApiError";
    this.status = status;
    this.code = code;
  }
}

let csrfToken = "";
const writes = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function setCustomerCsrfToken(value: string) {
  csrfToken = value;
}

export function clearCustomerSessionState() {
  csrfToken = "";
}

export async function customerApi<T = Record<string, unknown>>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  // Keep pasted identifiers and large selections out of the gateway request line.
  if (!init.method && path.startsWith("/api/customer/bill-details?") && (path.length > 3500 || path.includes("&reference="))) {
    const params = new URLSearchParams(path.slice(path.indexOf("?") + 1));
    const lists = new Set(["projectName", "keyId", "model", "modality", "status", "state", "kind", "metric", "dimension",
      "reference", "column"]);
    const fields = Object.fromEntries(Array.from(new Set(params.keys()), key =>
      [key, lists.has(key) ? params.getAll(key) : params.get(key)]));
    path = "/api/customer/bill-details";
    init = { ...init, method: "POST", body: JSON.stringify(fields) };
  }
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  headers.set("accept", "application/json");
  if (init.body && !headers.has("content-type")) {
    headers.set("content-type", "application/json");
  }
  if (writes.has(method) && csrfToken) headers.set("x-csrf-token", csrfToken);

  const isPublic = path.startsWith("/api/public/");
  const response = await fetch(path, {
    ...init,
    method,
    headers,
    credentials: isPublic ? "omit" : "same-origin",
    cache: isPublic ? "default" : "no-store",
  });
  if (response.ok && (path === "/api/customer/mcp/download" ||
      path === "/api/customer/bill-details" || path.startsWith("/api/customer/bill-details?") ||
      path.startsWith("/api/customer/enterprise/ark-bills?")) &&
      /^(text\/csv|application\/zip)(;|$)/i.test(response.headers.get("content-type") ?? "")) return await response.blob() as T;
  const data: unknown = response.status === 204 ? {} : await response.json().catch(() => null);
  if (!response.ok) {
    if (
      response.status === 401 &&
      path.startsWith("/api/customer/") &&
      (!path.startsWith("/api/customer/auth/") || path.includes("/bind/") || path.endsWith("/bind")
        || path === "/api/customer/auth/username/recovery-code")
    ) {
      clearCustomerSessionState();
      window.dispatchEvent(new Event("customer-session-expired"));
    }
    const body = data && typeof data === "object" ? data as {
      error?: { message?: unknown; code?: unknown };
      detail?: unknown;
    } : {};
    const first = Array.isArray(body.detail) ? body.detail[0] : undefined;
    const message = first?.loc?.[1] === "allowedIps"
      ? "请检查 IP 或 CIDR 网段。网段须从网络地址开始，例如 192.0.2.0/24。"
      : first?.loc?.[1] === "expiresAt" ? "请检查到期时间。"
      : typeof body.error?.message === "string"
      ? body.error.message
      : typeof body.detail === "string"
        ? body.detail
        : `请求失败（${response.status}）`;
    const code = typeof body.error?.code === "string" ? body.error.code : "request_failed";
    throw new CustomerApiError(message, response.status, code);
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new CustomerApiError("服务器返回了无法识别的响应", response.status, "invalid_response");
  }
  return data as T;
}

export type CustomerAccount = {
  id: string; email: string; phoneMasked?: string; username?: string; wechatBound?: boolean;
  enterprise?: { id: string; name: string; isMember?: boolean; projectNames?: string[] }; personalWorkspaceReady?: boolean;
  applicationOnly?: boolean; keyApprovalRequired?: boolean;
};
export type LoginMethods = { email: boolean; phone: boolean; username: boolean; wechat: boolean; enterpriseOnly?: boolean };

export function accountName(account: CustomerAccount) {
  return account.username || account.email || account.phoneMasked || (account.wechatBound ? "微信用户" : account.id);
}

type PriceUnit = {
  metric: string;
  dimension: string | null;
  unitSize: number;
  unit: string;
};

export type ModelPrice = PriceUnit & {
  listPriceYuan: string;
  effectivePriceYuan: string;
};

export type ReferencePrice = PriceUnit & {
  sourceMonth: string;
  unitPriceYuan: string;
};

type ModelSpecifications = {
  vision?: boolean;
  reasoning?: boolean;
  imageInput?: boolean;
  audioGenerations?: boolean;
  generateAudio?: boolean;
  draftToFinal?: boolean;
  smartDuration?: boolean;
  asyncTasks?: boolean;
  sequentialImages?: boolean;
  durationMin?: number;
  durationMax?: number;
  maxDuration?: number;
  maxContent?: number;
  maxPromptCharacters?: number;
  maxImages?: number;
  maxVideos?: number;
  maxAudios?: number;
  maxN?: number;
  maxInputImageBytes?: number;
  maxInputImages?: number;
  resolutions?: string[];
  sizes?: string[];
  formats?: string[];
  outputFormats?: string[];
  qualityLevels?: string[];
  inputTypes?: string[];
  dimensions?: number[];
};

export type TocModel = {
  id: string;
  displayName: string;
  releaseDate?: string;
  compatibilityOnly?: boolean;
  manufacturer: string | null;
  modality: "text" | "image" | "video" | "embedding" | "audio";
  capabilities: Record<string, boolean | number>;
  prices: ModelPrice[];
  catalogSalesPrices?: ModelPrice[];
  referencePrices?: ReferencePrice[];
  specifications?: ModelSpecifications;
  // Absent for guests and personal accounts, null while project access is unknown.
  projectAccess?: boolean | null;
  requestLimits?: {
    maxRequestBytes: number;
    maxMessages?: number;
    maxOutputTokens?: number;
    maxImagesPerRequest?: number;
    maxOutputPixels?: number;
    defaultImageSize?: string;
    maxReferenceImages?: number;
    minDurationSeconds?: number;
    maxDurationSeconds?: number;
    maxResolution?: string;
    supportedResolutions?: string[];
    maxReservationYuan?: string;
  };
};

export type CustomerApiKey = {
  id: string;
  name: string;
  keyPrefix: string;
  status: "active" | "disabled" | "deleted";
  createdAt: string;
  lastUsedAt: string | null;
  hasIpLimits?: boolean;
  effectiveExpiresAt?: string | null;
};

export type WalletSnapshot = {
  availableMicros: string;
  availableYuan: string;
  reservedMicros: string;
  reservedYuan: string;
  reviewRequired?: boolean;
  reviewReason?: string | null;
};
