export type BillGroup = "detail" | "day" | "model" | "key" | "project";
export type Column = { id: string; label: string; group: string; numeric: boolean; sortable: boolean };
export type Cell = string | number | null;
export type BillItem = Record<string, Cell | string[] | Record<string, Cell>[]> & {
  breakdown?: string[]; lines?: Record<string, Cell>[];
};
export type Preview = {
  count: number; rowCount: number; pending: number; totalYuan: string | null; state: string; columns: Column[];
};
export type Bill = Preview & {
  items: BillItem[]; pageSize: number;
  keys: Record<string, string>; models: string[]; metrics: Record<string, string>; dimensions: string[];
};
export type ProjectOption = { name: string; displayName: string };
export type Period = { month: string; projects: ProjectOption[] };
export type Sort = { sortBy: string; order: "asc" | "desc" };
export type TableSettings = {
  wrap: boolean; header: boolean; first: boolean; last: boolean; visible: string[];
};
type MultiField = "keyId" | "model" | "modality" | "status" | "state" | "kind" | "metric" | "dimension";
export type Filters = Partial<Record<MultiField, string[]> & Record<
  "reference" | "referenceType" | "startDate" | "endDate" | "measure" | "minUsage" | "maxUsage" |
  "minAmount" | "maxAmount" | "hasTask" | "discounted" | "amountType", string>>;

export const groupNames: Record<BillGroup, string> = {
  detail: "逐笔明细", day: "按日", key: "按 Key", model: "按模型", project: "按项目",
};
export const statusNames: Record<string, string> = {
  rated: "已计价", pending: "待核对", released: "未扣费", adjustment: "人工调整",
};
export const measureNames: Record<string, string> = {
  input_tokens: "输入 Token", cached_input_tokens: "缓存 Token", output_tokens: "输出 Token",
  total_tokens: "总 Token", generated_images: "图片数", video_seconds: "视频秒数",
  audio_seconds: "音频秒数", input_characters: "输入字符",
};
const referenceIds = (s: string) => [...new Set(s.split(/[，,\s；;]+/).filter(Boolean))];

export function filterEntries(filters: Filters) {
  return (Object.keys(filters) as (keyof Filters)[]).filter(key => key !== "referenceType" && filters[key]?.length);
}

// Compare the same decimal strings the server receives without rounding them through Number.
function millionths(value: string) {
  const [integer, fraction = ""] = value.split(".");
  return BigInt(integer + fraction.padEnd(6, "0"));
}

export function filterError(filters: Filters) {
  const { startDate, endDate, minAmount, maxAmount, minUsage, maxUsage, reference } = filters;
  if (startDate && endDate && startDate > endDate) return "开始日期不能晚于结束日期";
  if ([minAmount, maxAmount].some(v => v && !/^-?\d{1,12}(\.\d{1,6})?$/.test(v))) return "金额最多 12 位整数、6 位小数";
  if ([minUsage, maxUsage].some(v => v && !/^\d{1,15}(\.\d{1,6})?$/.test(v))) return "用量须为非负数，最多 15 位整数、6 位小数";
  if (minAmount && maxAmount && millionths(minAmount) > millionths(maxAmount)) return "最低金额不能高于最高金额";
  if (minUsage && maxUsage && millionths(minUsage) > millionths(maxUsage)) return "最低用量不能高于最高用量";
  if (reference && !referenceIds(reference).length) return "请输入有效的请求或任务 ID";
  if (reference && referenceIds(reference).length > 100) return "一次最多查询 100 个请求或任务 ID";
  if (reference && referenceIds(reference).some(id => id.length > 256)) return "每个 ID 最多 256 个字符";
  return "";
}

export function billPath(period: Period, filters: Filters, group: BillGroup, sort?: Sort, extra?: {
  page?: number; pageSize?: number; format?: "preview" | "csv" | "zip"; column?: string[];
}) {
  const params = new URLSearchParams({ month: period.month });
  for (const project of period.projects) params.append("projectName", project.name);
  if (group !== "detail") params.set("groupBy", group);
  if (sort) { params.set("sortBy", sort.sortBy); params.set("order", sort.order); }
  for (const [key, value] of Object.entries({ ...filters, ...extra })) {
    if (!value || (key === "referenceType" && !filters.reference)) continue;
    const values = key === "reference" ? referenceIds(String(value)) : Array.isArray(value) ? value : [value];
    for (const v of values) params.append(key, String(v));
  }
  return "/api/customer/bill-details?" + params;
}

const groupKeys = {
  day: ["day"], key: ["keyName", "keyId"], model: ["model"], project: ["projectName"], detail: ["occurred"],
};
export function mandatory(group: BillGroup) {
  return [groupKeys[group][0], "amountYuan"];
}

export function defaults(group: BillGroup, multi: boolean): TableSettings {
  const visible = group === "detail"
    ? ["occurred", ...(multi ? ["projectName"] : []), "keyName", "model", "requestId", "usage", "status", "amountYuan"]
    : [...groupKeys[group], "records", "pending", "total_tokens", "generated_images", "video_seconds", "amountYuan"];
  return { visible, wrap: false, header: true, first: true, last: true };
}

export function settingsKey(period: Period, group: BillGroup) {
  const scope = period.projects.length > 1 ? "portfolio" : period.projects.length ? "enterprise" : "personal";
  return "call-bill-layout-v1:" + scope + ":" + group;
}

export function readSettings(key: string, group: BillGroup, multi: boolean): TableSettings {
  const fallback = defaults(group, multi);
  try {
    const saved = JSON.parse(localStorage.getItem(key) || "null");
    if (!Array.isArray(saved?.visible) || saved.visible.some((id: unknown) => typeof id !== "string") ||
      !mandatory(group).every(id => saved.visible.includes(id)) ||
      ["wrap", "header", "first", "last"].some(id => typeof saved[id] !== "boolean")) return fallback;
    return { visible: Array.from(new Set<string>(saved.visible)), wrap: saved.wrap, header: saved.header,
      first: saved.first, last: saved.last };
  } catch { return fallback; }
}

export function visibleColumns(columns: Column[], ids: string[]) {
  const catalog = new Map(columns.map(column => [column.id, column]));
  return ids.flatMap(id => catalog.get(id) ?? []);
}

export function cellText(row: BillItem, id: string) {
  const value = row[id];
  if (value == null || value === "" || (Array.isArray(value) && !value.length)) return "—";
  if (id === "status") return statusNames[String(value)] ?? String(value);
  if (Array.isArray(value)) return value.join(" · ");
  return String(value);
}
