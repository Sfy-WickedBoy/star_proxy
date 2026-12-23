import { useState } from "react";
import { customerApi } from "./api";
import { friendlyError, money } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";
import "./call-bill.css";

const labels = { rated: "已计价", pending: "待核对", released: "未扣费", adjustment: "人工调整" };
type Bill = {
  items: {
    id: string; occurred: string; status: keyof typeof labels; amountYuan: string | null;
    originalYuan: string | null; keyId: string | null; keyName: string | null; model: string | null;
    usage: string; breakdown: string[]; requestId: string | null; taskId: string | null; lateFrom: string | null;
  }[];
  count: number; pending: number; totalYuan: string | null; pageSize: number; state: string;
  keys: Record<string, string>; models: string[];
};

export function CallBill({ project, month }: { project?: string; month?: string }) {
  const [open, setOpen] = useState(false);
  const now = new Date().getTime() + 8 * 3600000;
  const current = new Date(now).toISOString().slice(0, 7);
  const yesterday = new Date(now - 86400000).toISOString().slice(0, 10);
  const [period, setPeriod] = useState(current);
  const [daily, setDaily] = useState(false);
  const selected = daily ? yesterday.slice(0, 7) : month || period;
  return <section className="callBill">
    <button className="textButton" aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? "收起逐笔账单" : "查看逐笔账单与导出"}</button>
    {open && <>
      <div className="billSummary">
        <button className="button" aria-pressed={daily} onClick={() => setDaily(true)}>昨日账单 · {yesterday}</button>
        <button className="button" aria-pressed={!daily} onClick={() => setDaily(false)}>整月明细</button>
        {!project && !daily && <label>账期 <input type="month" max={current} min="2000-01" value={period}
          onChange={e => setPeriod(e.target.value)} /></label>}
      </div>
      {selected && <Details key={daily ? yesterday : selected} month={selected} project={project}
        day={daily ? yesterday : undefined} />}
    </>}
  </section>;
}

function Details({ month, project, day }: { month: string; project?: string; day?: string }) {
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [page, setPage] = useState(1);
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState("");
  const params = new URLSearchParams({ month });
  if (day) {
    params.set("startDate", day);
    params.set("endDate", day);
  }
  if (project) params.set("projectName", project);
  for (const [key, value] of Object.entries(filters)) if (value.trim()) params.set(key, value.trim());
  const path = "/api/customer/bill-details?" + params;
  const invalid = filters.startDate && filters.endDate && filters.startDate > filters.endDate;
  const { data, error, reload, loading } = useCustomerData<Bill>(invalid ? null : path + "&page=" + page);
  function change(name: string, value: string) {
    setFilters({ ...filters, [name]: value });
    setPage(1);
    setFailure("");
  }
  async function download() {
    setSaving(true);
    setFailure("");
    try {
      const file = await customerApi<Blob>(path + "&format=csv");
      if (!(file instanceof Blob)) throw new Error("下载失败，请重试。");
      const link = document.createElement("a");
      link.href = URL.createObjectURL(file);
      link.download = "账单-" + (project || "个人") + "-" + (day || month) + ".csv";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (reason) {
      setFailure(friendlyError(reason, "导出失败，请重试。"));
    } finally {
      setSaving(false);
    }
  }
  const pages = data ? Math.ceil(data.count / data.pageSize) : 0;
  return <>
    <p>按北京时间筛选{project ? "调用或调整日期，跨月补记按原调用时间显示" : "调用日期"}。导出包含全部匹配记录。</p>
    <fieldset disabled={saving}>
      {!day && <><label>开始日期<input type="date" value={filters.startDate || ""} onChange={e => change("startDate", e.target.value)} /></label>
      <label>结束日期<input type="date" value={filters.endDate || ""} onChange={e => change("endDate", e.target.value)} /></label></>}
      <label>API Key<select value={filters.keyId || ""} onChange={e => change("keyId", e.target.value)}>
        <option value="">全部 Key</option>
        {Object.entries(data?.keys ?? {}).map(([id, name]) => <option key={id} value={id}>{name} · {id}</option>)}
        {filters.keyId && !data?.keys[filters.keyId] && <option>{filters.keyId}</option>}
      </select></label>
      <label>模型<select value={filters.model || ""} onChange={e => change("model", e.target.value)}>
        <option value="">全部模型</option>
        {data?.models.map(m => <option key={m}>{m}</option>)}
        {filters.model && !data?.models.includes(filters.model) && <option>{filters.model}</option>}
      </select></label>
      <label>计费状态<select value={filters.status || ""} onChange={e => change("status", e.target.value)}>
        <option value="">全部状态</option>
        <option value="rated">已计价</option><option value="pending">待核对</option>
        {project ? <option value="adjustment">人工调整</option> : <option value="released">未扣费</option>}
      </select></label>
      <label>请求或任务 ID<input type="search" placeholder="精确匹配" value={filters.reference || ""}
        onChange={e => change("reference", e.target.value)} /></label>
      <button className="textButton" onClick={() => { setFilters({}); setPage(1); setFailure(""); reload(); }}>重置筛选</button>
    </fieldset>
    {invalid && <p role="alert">开始日期不能晚于结束日期</p>}
    {loading && <p role="status">正在读取账单…</p>}
    {error && <p role="alert">{error} <button className="textButton" onClick={reload}>重试</button></p>}
    {failure && <p role="alert">{failure}</p>}
    {data && <>
      <div className="billSummary">
        <span>{data.state} · {data.count} 笔 · {data.pending} 笔待核对</span>
        <strong>筛选合计 {data.totalYuan == null ? "—" : money(data.totalYuan)}</strong>
        <button className="button primary" disabled={saving || !data.count} onClick={download}>
          {saving ? "正在导出…" : "按筛选导出 CSV"}</button>
      </div>
      {!data.count ? <p>没有符合条件的账单记录</p> : <div className="billScroll" tabIndex={0}>
        <table aria-label="逐笔账单"><thead><tr>
          <th>北京时间</th><th>模型 / 用量</th><th>API Key</th><th>请求 / 任务 ID</th><th>计费状态</th><th>金额（元）</th>
        </tr></thead><tbody>
          {data.items.map(row => <tr key={row.id}>
            <td>{row.occurred}{row.lateFrom && <small>补记自 {row.lateFrom}</small>}</td>
            <td>{row.model || "—"}<small>{row.usage}</small>
              {!!row.breakdown?.length && <details><summary>计费项明细</summary>
                {row.breakdown.map(detail => <small key={detail}>{detail}</small>)}
              </details>}</td>
            <td>{row.keyName || "—"}<small>{row.keyId}</small></td>
            <td>{row.requestId || row.taskId || "—"}{row.requestId && <small>{row.taskId}</small>}</td>
            <td>{labels[row.status]}</td>
            <td><b>{row.amountYuan ?? "—"}</b>
              {row.originalYuan && row.originalYuan !== row.amountYuan && <small>原价 {row.originalYuan}</small>}</td>
          </tr>)}
        </tbody></table>
      </div>}
      {pages > 1 && <div className="billSummary">
        <button className="button" disabled={page === 1} onClick={() => setPage(page - 1)}>上一页</button>
        {page} / {pages}
        <button className="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>下一页</button>
      </div>}
    </>}
  </>;
}
