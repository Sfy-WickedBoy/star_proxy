import { quotaFields, type QuotaValues } from "./quota-fields";
import { readArkEndpoints, type ArkEndpoints } from "./ark-endpoints";
import example from "./customer-onboarding.example.json";

export const endpoint = "/api/internal/onboarding";

export type Access = { mode: "pending" | "allowlist" | "unrestricted"; allowedIps: string[] };
export type Spec = {
  customerName: string; customerRef: string; projectName: string; keyName: string;
  credentialRef?: string; volcengineUsername?: string | null;
  models: string[]; qps: number | null; quotas: QuotaValues;
  arkEndpoints?: ArkEndpoints;
  access: Access; expiresAt: string | null;
};
export type Order = {
  awaitingClaim?: boolean;
  claimedByApplicant?: boolean;
  id: string; stage: "project" | "channel" | "issue" | "complete" | "cancelled";
  spec: Spec; createdAt: string; updatedAt: string; keyId: string | null; channelId: string | null;
  txtArchived?: boolean;
};
export type Workspace = {
  orders: Order[];
  references?: { ref: string; projectName: string }[];
  models: {
    model: string; displayName: string; modality: string; defaultQps: number; maxQps: number;
    releaseDate?: string; compatibilityOnly?: boolean;
  }[];
  rateEnabled: boolean;
};

export function modelVersion(alias: string, catalog: Workspace["models"]) {
  const entry = catalog.find((item) => item.model === alias);
  return entry?.releaseDate ?? (entry?.compatibilityOnly ? "兼容 ID" : "");
}

export const emptySpec: Spec = {
  customerName: "", customerRef: "", projectName: "", keyName: "", credentialRef: "",
  volcengineUsername: null, models: [], qps: null, quotas: {},
  access: { mode: "pending", allowedIps: [] }, expiresAt: null,
};

export const template = example as Spec;

export const credentialLabels = { ak: "火山 AK", sk: "火山 SK", apiKey: "方舟 API Key" };
export type TxtInfo = { missing: (keyof typeof credentialLabels)[]; warnings: string[] };

export function txtDraft(result: Record<string, unknown>, workspace: Workspace) {
  const { spec, missing, warnings } = result as { spec: Spec } & TxtInfo;
  if (!spec || ![spec.customerName, spec.customerRef, spec.projectName, spec.keyName].every((value) => typeof value === "string")
      || (spec.volcengineUsername != null && typeof spec.volcengineUsername !== "string")
      || !Array.isArray(spec.models) || !Array.isArray(missing) || !Array.isArray(warnings)
      || !missing.every((key) => typeof key === "string" && Object.hasOwn(credentialLabels, key))
      || !warnings.every((message) => typeof message === "string")) {
    throw new Error("无法识别 TXT 解析结果，请重新导入。");
  }
  const { customerName, customerRef, projectName, keyName, volcengineUsername } = spec;
  const models = spec.models.filter((alias) => workspace.models.some(({ model }) => model === alias));
  const arkEndpoints = readArkEndpoints(spec.arkEndpoints, models);
  return {
    spec: { ...emptySpec, customerName, customerRef, projectName, keyName, volcengineUsername, models,
      ...(Object.keys(arkEndpoints).length ? { arkEndpoints } : {}) },
    txt: { missing, warnings },
  };
}

function objectWithKeys(value: unknown, keys: string[]): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value)
    && Object.keys(value).every((key) => keys.includes(key)));
}

const positive = (value: unknown) => value == null || (typeof value === "number" && Number.isSafeInteger(value) && value > 0);
const safeText = (value: unknown) => typeof value === "string" && value.trim() && !/^(?:vap_live_|aklt|sk-)/i.test(value.trim());

function validExpiry(value: unknown) {
  if (value == null) return true;
  if (typeof value !== "string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(Z|[+-]\d\d:\d\d)$/.test(value)
      || !Number.isFinite(Date.parse(value))) return false;
  // Reject dates that Date.parse would roll into another month or an invalid local input.
  const day = value.slice(0, 10);
  const local = localTime(value);
  return new Date(day).toISOString().slice(0, 10) === day && /^\d{4}-/.test(local);
}

// JSON imports stay local. Never echo parser errors or copy unrecognized fields into the form.
export function parseImport(text: string, workspace: Workspace): Spec {
  let input: unknown;
  try {
    input = JSON.parse(text.replace(/^\uFEFF/, ""));
  } catch {
    throw new Error("无法读取 JSON，请使用 UTF-8 编码的单张开通单。");
  }
  if (!objectWithKeys(input, Object.keys(emptySpec)) || !objectWithKeys(input.access, ["mode", "allowedIps"])
      || !objectWithKeys(input.quotas ?? {}, quotaFields.map((field) => field.key))) {
    throw new Error("开通单字段与模板不符。请移除密码、AK、SK、方舟密钥和其他未定义字段。");
  }
  const { access, expiresAt, models } = input;
  if (![input.customerName, input.customerRef, input.keyName, input.projectName, input.credentialRef].every(safeText)
      || (input.volcengineUsername != null && !safeText(input.volcengineUsername))
      || !positive(input.qps) || !Object.values(input.quotas ?? {}).every(positive)
      || !validExpiry(expiresAt)) {
    throw new Error("请核对客户、项目、凭证引用、正整数额度和带时区的到期时间。");
  }
  if (!workspace.references?.some((item) => item.ref === input.credentialRef && item.projectName === input.projectName)) {
    throw new Error("凭证引用与项目不匹配，请核对服务端配置和项目名大小写。");
  }
  if (!Array.isArray(models) || !models.length || new Set(models).size !== models.length
      || models.some((alias) => !workspace.models.some((item) => item.model === alias))) {
    throw new Error("请使用当前方舟目录中的模型标识，至少选择一项且不能重复。");
  }
  const ips = access.allowedIps ?? [];
  if (typeof access.mode !== "string" || !["pending", "allowlist", "unrestricted"].includes(access.mode)
      || !Array.isArray(ips) || ips.length > 64 || ips.some((ip) => typeof ip !== "string" || !/^[a-f\d.:/]+$/i.test(ip))
      || ((access.mode === "allowlist") !== Boolean(ips.length))) {
    throw new Error("请核对来源策略与 IP 列表。指定 IP 时必须提供有效地址，其他策略请留空。");
  }
  return { ...emptySpec, ...input, access: { mode: access.mode as Access["mode"], allowedIps: ips },
    quotas: input.quotas ?? {} } as Spec;
}

export function sourceLabel(access: Access) {
  if (access.mode === "pending") return "等待提供出口 IP";
  return access.mode === "allowlist" ? access.allowedIps.join("、") : "不设白名单，首次验证绑定";
}

export function quotaLabels(quotas: QuotaValues) {
  return quotaFields.flatMap(({ key, label, bytes }) => {
    const amount = quotas[key];
    return amount == null ? [] : [label + " " + (bytes ? amount / 1024 ** 3 : amount)];
  }).join(" · ") || "不限额";
}

export function localTime(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 19);
}

export function readyFor(order: Order, supervisor: boolean) {
  return supervisor ? order.stage === "channel" : order.stage === "project" || (order.stage === "issue" && !order.awaitingClaim);
}

export const stageTitles = {
  project: "待确认项目", channel: "待授权渠道", issue: "待签发 Key", complete: "已开通", cancelled: "已撤销",
};
