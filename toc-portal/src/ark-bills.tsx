import { useEffect, useRef, useState } from "react";
import { DownloadRegular } from "@mingcute/react/core-regular";
import { customerApi } from "./api";
import { ChevronRight, LoaderCircle } from "./icons";
import { friendlyError, money } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";
import "./ark-bills.css";

const path = "/api/customer/enterprise/ark-bills?";
const stateNames = { ready: "已同步", partial: "部分同步", failed: "同步失败", empty: "暂无记录", pending: "不在可查期", missing: "待同步" };
const reviews = { pending: "待核对", different: "存在差异", matched: "已核对", stale: "待复核" };
const fields = ["original", "discounted", "payable"] as const;
const titles = { original: "火山原价", discounted: "火山折后", payable: "火山应付" };
type Prices = Record<(typeof fields)[number], string | null>;
type Detail = Prices & { day: string; model: string; item: string; usage: string | null; unit: string; lines: number; stale: boolean };
type Source = Prices & {
  id: string; label: string; project: string | null; cloudProject: string; days: number; dueDays: number;
  syncedAt: number | null; status: keyof typeof stateNames; review: keyof typeof reviews; lines: number;
  start: string; end: string | null; details: Detail[]; calendar: { day: string; status: keyof typeof stateNames }[];
};
type Report = { month: string; keys: Source[]; latest: string; totals: Prices };

const amount = (value: string | null) => value === null ? "—" : money(value);
const timestamp = (time: number | null) => time ? new Date(time * 1000).toLocaleString("zh-CN",
  { timeZone: "Asia/Shanghai", hour12: false }) : "暂无";

// The API returns amounts to six decimal places. Metered quantities can have a different scale per row.
function subtotal(rows: Detail[], field: keyof Prices | "usage") {
  if (!rows.length || rows.some(r => r[field] == null)) return null;
  const parts = rows.map(r => r[field]!.split("."));
  const scale = parts.reduce((max, [, d]) => Math.max(max, d?.length ?? 0), 0);
  const sum = parts.reduce((n, [whole, fraction = ""]) =>
    n + BigInt(whole + fraction.padEnd(scale, "0")), BigInt(0));
  const raw = (sum < 0 ? -sum : sum).toString().padStart(scale + 1, "0");
  return (sum < 0 ? "-" : "") + (scale ? raw.slice(0, -scale) + "." + raw.slice(-scale) : raw);
}

function byConfiguration(rows: Detail[]): Detail[] {
  const groups = new Map<string, Detail[]>();
  for (const r of rows) {
    const id = JSON.stringify([r.model, r.item, r.unit]);
    const group = groups.get(id);
    if (group) group.push(r);
    else groups.set(id, [r]);
  }
  return [...groups.values()].map(group => ({
    ...group[0], day: new Set(group.map(r => r.day)).size + " 天", stale: group.some(r => r.stale),
    lines: group.reduce((n, r) => n + r.lines, 0), usage: subtotal(group, "usage"),
    original: subtotal(group, "original"), discounted: subtotal(group, "discounted"), payable: subtotal(group, "payable"),
  }));
}

function Download({ url, month, single }: { url: string; month: string; single: boolean }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  async function save() {
    if (busy) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setError("");
    try {
      const file = await customerApi<Blob>(url + "&export=true", { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (!(file instanceof Blob) || !file.type.startsWith("text/csv") || !file.size) throw new Error("没有收到有效的 CSV 文件。");
      const href = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = href;
      link.download = "方舟分账-" + month + ".csv";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(href), 30000);
    } catch (caught) {
      if (!controller.signal.aborted) setError(friendlyError(caught, "导出失败，请刷新授权后重试。"));
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return <div><button className="button" disabled={busy} onClick={() => void save()}>
    {busy ? <LoaderCircle className="spin" size={17} /> : <DownloadRegular size={17} />}
    {single ? "导出该 Key 整月 CSV" : "导出全部官 Key CSV"}</button>
    {error && <p role="alert" className="inlineError">{error}</p>}</div>;
}

function Details({ source }: { source: Source }) {
  const [model, select] = useState("");
  const [day, setDay] = useState("");
  const [grouped, group] = useState(false);
  const details = source.details.filter(r => (!model || model === r.model) && (!day || r.day === day));
  const rows = grouped ? byConfiguration(details) : details;
  const days = source.calendar.filter(d => !day || d.day === day);
  return <div className="entInset arkBillDetails">
    <div className="entRow">
      <h3>分账统计</h3>
      <div className="arkBillFilters">
        <select value={grouped ? "model" : "day"} aria-label="统计方式" onChange={e => group(e.target.value === "model")}>
          <option value="day">按日明细</option>
          <option value="model">按配置汇总</option>
        </select>
        <select value={model} aria-label="筛选配置名称" onChange={e => select(e.target.value)}>
          <option value="">全部配置</option>{[...new Set(source.details.map(r => r.model).filter(Boolean))].map(name =>
            <option key={name}>{name}</option>)}
        </select>
        <select value={day} aria-label="筛选费用日期" onChange={e => setDay(e.target.value)}>
          <option value="">全部日期</option>
          {source.calendar.map(d => <option key={d.day} value={d.day}>{d.day} · {stateNames[d.status]}</option>)}
        </select>
      </div>
    </div>
    <p className="entMuted">归属期 {source.start} 至 {source.end || "今"} · 最近成功同步 {timestamp(source.syncedAt)}（北京时间）</p>
    {days.some(d => d.status === "failed") && <p className="arkBillWarn">同步失败的日期保留上次成功结果，最终金额请在复核后确认。</p>}
    {details.length ? <>
      <div className="entBreakdown" aria-label="筛选合计"><b>筛选合计</b>
        {fields.map(f => <span key={f}>{titles[f]} {amount(subtotal(details, f))}</span>)}</div>
      {grouped && <p className="entMuted">按配置、计费项和单位分别汇总。存在用量缺失的分组显示「—」。导出文件保留整月按日明细。</p>}
      <div role="region" aria-label="方舟分账明细表" tabIndex={0} className="arkBillScroll">
        <table><thead><tr>{[grouped ? "计费天数" : "费用日期", "配置名称", "计费项", "分拆用量", "条数", "原价（元）", "折后（元）", "应付（元）"].map(t =>
          <th key={t} scope="col">{t}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i}>
            <th scope="row">{r.day}{r.stale && <small>{grouped ? "含上次结果" : "上次结果"}</small>}</th>
            <td>{r.model || "—"}</td><td>{r.item || "—"}</td><td>{r.usage === null ? "—" : r.usage + " " + r.unit}</td>
            <td>{r.lines}</td>{fields.map(f => <td key={f}>{r[f] ?? "—"}</td>)}
          </tr>)}</tbody></table>
      </div>
    </> : <p className="entMuted">{day && days[0] && days[0].status !== "ready" ? stateNames[days[0].status] : "当前条件下暂无分账记录"}。缺失金额或用量以「—」表示。</p>}
  </div>;
}

export function ArkBills({ month }: { month: string }) {
  const [keyId, select] = useState("");
  const [search, setSearch] = useState("");
  const url = path + new URLSearchParams({ month, ...(keyId && { keyId }) });
  const { data, error, reload } = useCustomerData<Report>(url);
  const visible = data?.keys.filter(k => keyId || [k.label, k.project ?? "", k.cloudProject].join(" ")
    .toLowerCase().includes(search.trim().toLowerCase())) ?? [];
  return <section className="arkBill" aria-label="火山官 Key 分账">
    <div className="entRow">
      <h2>{keyId ? <button className="textButton" onClick={() => select("")}>← 全部官 Key</button> : "火山官 Key 分账"}</h2>
      {data?.keys.some(k => k.lines > 0) && <Download key={url} url={url} month={month} single={Boolean(keyId)} />}
    </div>
    {error ? <p role="alert" className="inlineError">{error} <button className="textButton" onClick={reload}>重试</button></p> :
      !data ? <p className="listLoading" role="status"><LoaderCircle className="spin" size={18} />正在读取方舟分账…</p> :
      !data.keys.length ? <p className="emptyPanel">暂无获授权的官 Key，请联系管理员核对查账权限。</p> : <>
      <div className="entMetrics">
        <div><span>本次汇总</span><strong>{data.keys.length} 把</strong><small>{data.keys.reduce((n, k) => n + k.lines, 0)} 条分账</small></div>
        {fields.map(f => <div key={f}><span>{titles[f]}</span><strong>{amount(data.totals[f])}</strong></div>)}
      </div>
      <p className="entMuted">数据来自火山方舟，按北京时间 T+2 开始同步，当前最晚可查 {data.latest}，到 T+5 持续复核。火山应付仅供对账，不计入平台待支付金额。</p>
      {data.keys.some(k => ["partial", "missing", "failed"].includes(k.status)) &&
        <p className="arkBillWarn">部分日期尚未同步成功。合计仅包含已取得的快照，缺失金额未按零元计算。</p>}
      <section className="entPanel">
        {!keyId && <div className="entHeading"><h3>已授权的官 Key</h3>
          <input type="search" aria-label="查找官 Key" placeholder="查找名称或项目" value={search} onChange={e => setSearch(e.target.value)} /></div>}
        {visible.map(k => <article className="entProject" key={k.id}>
          <div className="arkBillRow">
            <div><b>{k.label}</b><small>方舟项目 {k.cloudProject}{k.project && " · " + k.project}</small></div>
            {fields.map(f => <div key={f}><small>{titles[f]}</small>{amount(k[f])}</div>)}
            {!keyId && <button className="textButton" aria-label={"查看 " + k.label + " 分账"} onClick={() => select(k.id)}>
              查看明细 <ChevronRight size={16} /></button>}
          </div>
          <div className="entBreakdown"><span data-state={k.status}>{stateNames[k.status]} · {k.days}/{k.dueDays} 天</span>
            <span>{k.lines} 条分账</span><span data-state={k.review}>{reviews[k.review]}</span></div>
        </article>)}
        {!visible.length && <p className="emptyPanel">没有匹配的官 Key</p>}
        {keyId && visible[0] && <Details source={visible[0]} />}
      </section>
    </>}
  </section>;
}
