import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown, Search, X } from "./icons";
import { filterEntries, measureNames, statusNames, type Bill, type Filters, type ProjectOption } from "./bill-options";

const modalities = { text: "文本", image: "图片", video: "视频", embedding: "向量", audio: "音频" };
const kinds = { call: "调用", late: "跨月补记", adjustment: "人工调整" };
const states = { draft: "预估", confirmed: "已确认", paid: "已支付" };
const amountTypes = { positive: "正金额", zero: "零元", negative: "负金额", unknown: "金额未定" };
const yesNo = { true: "是", false: "否" };
const references: Record<string, string> = {
  requestId: "请求 ID", taskId: "任务 ID", id: "明细 ID", statementNumber: "账单编号",
};
const names: Record<keyof Filters, string> = {
  keyId: "API Key", model: "模型", modality: "模型类型", status: "计费状态", state: "账单状态",
  kind: "费用类型", metric: "计费项", dimension: "计费规格", reference: "请求或任务 ID", referenceType: "编号类型",
  hasTask: "有任务 ID", discounted: "享受折扣", amountType: "金额类型", minAmount: "最低金额", maxAmount: "最高金额",
  measure: "用量指标", minUsage: "最低用量", maxUsage: "最高用量", startDate: "开始日期", endDate: "结束日期",
};

type Options = Record<string, string>;
type InputProps = { filters: Filters; change: (next: Filters) => void; data?: Bill; enterprise: boolean };
function options(list: string[] = []) {
  return Object.fromEntries(list.map(s => [s, s]));
}

export function Multiple({ name, options, selected, onChange, placeholder = "全部", limit = 100 }: {
  name: string; options: Options; selected: string[]; onChange: (ids: string[]) => void;
  placeholder?: string; limit?: number;
}) {
  const [placement, setPlacement] = useState("");
  const [choices, setChoices] = useState<Options>({});
  const [search, setSearch] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const id = useId();
  const open = Boolean(placement);
  // During a quick-filter refresh the table hides stale rows. Keep the menu usable until fresh choices arrive.
  const entries = Object.entries(open && !Object.keys(options).length ? choices : options);
  const matches = entries.filter(([key, label]) => (key + " " + label).toLowerCase().includes(search.trim().toLowerCase()));
  const all = matches.length > 0 && matches.every(([key]) => selected.includes(key));
  const union = Array.from(new Set([...selected, ...matches.map(([key]) => key)]));
  useEffect(() => {
    if (!open) return;
    const hide = (e: Event) => {
      if (!root.current?.contains(e.target as Node)) setPlacement("");
    };
    document.addEventListener("pointerdown", hide);
    document.addEventListener("focusin", hide);
    return () => {
      document.removeEventListener("pointerdown", hide);
      document.removeEventListener("focusin", hide);
    };
  }, [open]);
  return <div className="billMulti" ref={root} onKeyDown={e => {
    if (open && e.key === "Escape") {
      e.preventDefault(); e.stopPropagation(); setPlacement(""); trigger.current?.focus();
    }
  }}>
    <span>{name}</span>
    <button type="button" ref={trigger} aria-expanded={open} aria-controls={open ? id : undefined}
      className="billChoice" aria-label={name} data-selected={!!selected.length}
      onClick={e => {
        if (open) { setPlacement(""); return; }
        const rect = e.currentTarget.getBoundingClientRect();
        const area = root.current?.closest(".billFormBody")?.getBoundingClientRect();
        const rightEdge = area?.right ?? window.innerWidth;
        const bottom = area?.bottom ?? window.innerHeight;
        const above = bottom - rect.bottom < 260 && rect.top - (area?.top ?? 0) > 260;
        setPlacement((above ? "above" : "below") + (rect.left + 340 > rightEdge && rect.right > 340 ? " end" : ""));
        setChoices(options);
        setSearch("");
      }}>
      <span>{!selected.length ? placeholder : selected.length === 1 ? options[selected[0]] || selected[0] : "已选 " + selected.length + " 项"}</span>
      <ChevronDown size={15} />
    </button>
    {open && <div id={id} role="group" aria-label={name + "选项"} className={"billMenu " + placement}>
      <label className="billSearch"><Search size={16} /><input type="search" aria-label={"搜索" + name}
        autoFocus placeholder={"搜索" + name} value={search} onChange={e => setSearch(e.target.value)} /></label>
      <div className="billMenuActions">
        <button type="button" className="billLink" disabled={!matches.length || (!all && union.length > limit)}
          onClick={() => onChange(all ? selected.filter(k => !matches.some(([id]) => k === id)) : union)}>
          {all ? "取消全选" : search ? "全选匹配项" : "全选"}</button>
        <button type="button" className="billLink" disabled={!selected.length} onClick={() => onChange([])}>清空</button>
        <button type="button" className="billLink" onClick={() => { setPlacement(""); trigger.current?.focus(); }}>完成</button>
      </div>
      <div className="billChoices">
        {matches.map(([id, label]) => <label key={id}>
          <input type="checkbox" value={id} checked={selected.includes(id)}
            disabled={selected.length >= limit && !selected.includes(id)}
            onChange={e => onChange(e.target.checked ? [...selected, id] : selected.filter(key => key !== id))} />
          <span>{label}{label !== id && (name === "API Key" || name === "项目") && <small>{id}</small>}</span>
        </label>)}
        {!matches.length && <span className="billHint">{search ? "没有匹配的选项" : "账期内暂无可选项"}</span>}
      </div>
      {entries.length > limit && <small>最多选择 {limit} 项</small>}
    </div>}
  </div>;
}

export function ProjectFilter({ projects, selected, change }: {
  projects: ProjectOption[]; selected: ProjectOption[]; change: (value: ProjectOption[]) => void;
}) {
  return <Multiple name="项目" selected={selected.map(p => p.name)} placeholder="请选择项目" limit={200}
    options={Object.fromEntries(projects.map(p => [p.name, p.displayName]))}
    onChange={ids => change(projects.filter(p => ids.includes(p.name)))} />;
}

export function MainFilters({ filters, change, data, enterprise }: InputProps) {
  const statuses = { rated: "已计价", pending: "待核对", [enterprise ? "adjustment" : "released"]: enterprise ? "人工调整" : "未扣费" };
  return <>
    <Multiple name={names.keyId} options={data?.keys ?? {}} selected={filters.keyId ?? []} onChange={keyId => change({ ...filters, keyId })} />
    <Multiple name={names.model} options={options(data?.models)} selected={filters.model ?? []} onChange={model => change({ ...filters, model })} />
    <Multiple name={names.status} options={statuses} selected={filters.status ?? []} onChange={status => change({ ...filters, status })} />
  </>;
}

export function FilterFields(props: InputProps) {
  const { filters: f, change, data, enterprise } = props;
  const input = (key: keyof Filters, type = "text", placeholder = "") =>
    <label>{names[key]}{key.endsWith("Amount") && "（元）"}
      <input type={type} inputMode={type === "text" ? "decimal" : undefined}
        placeholder={placeholder} value={f[key] ?? ""} disabled={key.endsWith("Usage") && !f.measure}
        onChange={e => change({ ...f, [key]: e.target.value })} />
    </label>;
  const one = (key: keyof Filters, options: Options) =>
    <label>{names[key]}<select value={f[key] ?? ""} onChange={e => change({
      ...f, [key]: e.target.value, ...(key === "measure" ? { minUsage: "", maxUsage: "" } : {}),
    })}>
      <option value="">全部</option>
      {Object.entries(options).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
    </select></label>;
  const many = (key: "state" | "kind" | "modality" | "metric" | "dimension", opts: Options) =>
    <Multiple name={names[key]} options={opts} selected={f[key] ?? []}
      onChange={value => change({ ...f, [key]: value })} limit={key === "metric" || key === "dimension" ? 50 : 100} />;
  return <>
    <section className="billFieldGroup"><h3>时间与调用</h3>
      <div className="billFields">
        {input("startDate", "date")}{input("endDate", "date")}{many("modality", modalities)}
        <MainFilters {...props} />
        <label>{names.referenceType}<select value={f.referenceType ?? ""}
          onChange={e => change({ ...f, referenceType: e.target.value })}>
          <option value="">请求或任务 ID</option>
          {Object.entries(references).filter(([key]) => enterprise || key !== "statementNumber")
            .map(([key, label]) => <option value={key} key={key}>{label}</option>)}
        </select></label>
        <label className="billSpan">{references[f.referenceType ?? ""] ?? names.reference}<textarea rows={2} value={f.reference ?? ""}
          placeholder="支持批量粘贴，用逗号、空格或换行分隔，最多 100 个 ID"
          onChange={e => change({ ...f, reference: e.target.value })} /></label>
        {one("hasTask", yesNo)}
      </div>
    </section>
    <section className="billFieldGroup"><h3>金额与计费</h3>
      <div className="billFields">
        {one("amountType", amountTypes)}{input("minAmount", "text", "不限")}{input("maxAmount", "text", "不限")}
        {enterprise && <>
          {many("state", states)}{many("kind", kinds)}{one("discounted", yesNo)}
          {many("metric", data?.metrics ?? {})}{many("dimension", options(data?.dimensions))}
        </>}
      </div>
      {enterprise && <p className="billHint">计费项和规格需在同一项内匹配，金额按整笔调用计算。</p>}
    </section>
    <section className="billFieldGroup"><h3>实际用量</h3>
      <div className="billFields">
        {one("measure", measureNames)}{input("minUsage", "text", "不限")}{input("maxUsage", "text", "不限")}
      </div>
      <p className="billHint">选择指标后，仅保留有该项用量的记录。上下限均包含边界值。</p>
    </section>
  </>;
}

export function FilterTags({ filters, change, data }: Pick<InputProps, "filters" | "change" | "data">) {
  const labels: Partial<Record<keyof Filters, Options>> = {
    measure: measureNames, keyId: data?.keys, status: statusNames, metric: data?.metrics, state: states, modality: modalities,
    amountType: amountTypes, hasTask: yesNo, discounted: yesNo, kind: kinds,
  };
  const entries = filterEntries(filters);
  if (!entries.length) return null;
  return <div className="billChips">{entries.map(key => {
    const label = key === "reference" ? references[filters.referenceType ?? ""] ?? names[key] : names[key];
    const raw = filters[key]!;
    const value = (Array.isArray(raw) ? raw : [raw]).map(v => labels[key]?.[v] ?? v).join("、");
    return <button type="button" key={key} title={value} aria-label={"移除" + label}
      onClick={() => change({ ...filters, [key]: undefined, ...(key === "measure" ? { minUsage: "", maxUsage: "" } : {}) })}>
      <span>{label} · {value}</span><X size={14} /></button>;
  })}</div>;
}
