"use client";

import { useEffect, useState, type FormEvent } from "react";
import { RefreshCw } from "lucide-react";
import { AdminApiError, type AdminApi } from "./admin-api";
import "./ark-reconciliation.css";

const path = "/api/internal/billing/ark-reconciliation";
const states = { none: "未同步", queued: "排队中", running: "同步中", done: "已同步", failed: "同步失败" };
const statuses = {
  equal: "原价一致", different: "原价有差异", incomplete: "用量或参考价不全",
  awaiting: "待出账", upstream_only: "仅火山有记录", unmapped: "渠道未映射", empty: "双方无记录",
};
const reasons: Record<string, string> = {
  mapping: "请核对国内方舟渠道 ID", upstream: "请检查火山分账开通状态和查询权限",
  scope: "归属账号、日期、产品或币种不符", pagination: "分账页不完整或重复",
  amount: "分账金额缺失或格式异常", network: "请求超时或连接失败",
};
type State = keyof typeof states;
type Row = {
  project: string; channel: string; channelId: string; status: keyof typeof statuses;
  lines: number; calls: number; missing: number;
} & Record<"original" | "reference" | "delta" | "discounted" | "payable" | "sales", string | null>;
type Report = {
  configuration: "disabled" | "invalid" | "ready"; day: string; latest: string; state: State;
  syncedAt: number | null; error: string | null; unmappedLines: number | null; mappingChanged: boolean;
  rows: Row[]; history: { day: string; state: State; issues: number; unmapped: number | null }[];
};

function message(error: unknown) {
  if (error instanceof AdminApiError) return error.status === 403 ? "无权操作，请检查普通管理员权限和会话。" : error.message;
  return "请求失败，请检查网络后重试。";
}

function Results({ report }: { report: Report }) {
  const count = (status: Row["status"]) => report.rows.filter(r => r.status === status).length;
  const issues = report.rows.length - count("equal") - count("empty");
  const [onlyIssues, setOnlyIssues] = useState(false);
  const rows = report.rows.filter(r => !onlyIssues || !["equal", "empty"].includes(r.status));
  return <>
    <div className="arkToolbar">
      <strong>{count("equal")} 个渠道原价一致 · {issues} 个待核查</strong>
      <label><input type="checkbox" checked={onlyIssues} onChange={e => setOnlyIssues(e.target.checked)} /> 仅看待核查</label>
    </div>
    {!!report.unmappedLines && <p role="alert">另有 {report.unmappedLines} 条火山分账未匹配渠道，未计入下表。请检查资源 ID 映射。</p>}
    {report.mappingChanged && <p role="alert">当前映射与上次同步时不同，请核实后重新同步。</p>}
    {rows.length === 0 ? <p>{onlyIssues ? "没有待核查的渠道。" : "当天暂无渠道数据。"}</p> :
      <div className="arkScroll" role="region" aria-label="按渠道核对金额">
        <table aria-label="渠道对账明细（元）">
          <thead><tr>
            {["项目 / 渠道", "核对结果", "调用 / 分账条数", "本地参考价", "火山原价", "原价差额", "火山折后", "火山应付", "客户已计价"].map(title =>
              <th key={title} scope="col">{title}</th>)}
          </tr></thead>
          <tbody>{rows.map(row => <tr key={row.channelId}>
            <th scope="row">{row.project}<small>{row.channel} · {row.channelId}</small></th>
            <td><strong data-status={row.status}>{statuses[row.status]}</strong>
              {!!row.missing && <small>{row.missing} 次无法核价</small>}</td>
            <td>{row.calls} / {row.lines}</td>
            <td>{row.reference ?? "—"}</td><td>{row.original ?? "—"}</td>
            <td><strong data-status={row.status}>{row.delta ?? "—"}</strong></td>
            <td>{row.discounted ?? "—"}</td><td>{row.payable ?? "—"}</td><td>{row.sales ?? "—"}</td>
          </tr>)}</tbody>
        </table>
      </div>}
    <p>单位为元。原价差额 = 火山原价 − 按本地用量和参考单价计算的金额。缺少数据时显示“—”。客户已计价只汇总已计价用量，不含账单调整。</p>
  </>;
}

export default function ArkReconciliation({ adminApi }: { adminApi: AdminApi }) {
  const [day, setDay] = useState("");
  const [revision, setRevision] = useState(0);
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [posting, setPosting] = useState(false);
  const busy = loading || posting;

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function read(selected: string, poll = false) {
      try {
        const data = await adminApi(path + (selected ? "?day=" + selected : ""),
          poll ? { headers: { "X-Console-Poll": "1" } } : undefined) as Report;
        if (!active) return;
        setReport(data);
        setError("");
        if (data.configuration === "ready" && ["queued", "running"].includes(data.state)) {
          timer = setTimeout(() => void read(data.day, true), 3000);
        }
      } catch (err) {
        if (active) {
          setError(message(err));
          setReport(undefined);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void read(day);
    return () => { active = false; clearTimeout(timer); };
  }, [adminApi, day, revision]);

  function refresh(selected = day) {
    setDay(selected);
    setError("");
    setLoading(true);
    setRevision(v => v + 1);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!report || busy) return;
    const form = event.currentTarget;
    const body = JSON.stringify({ currentPassword: new FormData(form).get("password") });
    form.reset();
    setPosting(true);
    setError("");
    try {
      await adminApi(path + "?day=" + report.day, { method: "POST", body });
      refresh(report.day);
    } catch (err) {
      setError(message(err));
    } finally {
      setPosting(false);
    }
  }

  return <section className="panel arkBills" aria-label="火山方舟对账">
    <div className="arkToolbar">
      <h2>火山方舟对账</h2>
      <button type="button" disabled={busy} onClick={() => refresh()}><RefreshCw size={15} /> 刷新</button>
    </div>
    <p>按北京时间和国内渠道汇总。费用发生后第 2 天中午首次同步，随后每天复核至第 5 天。对账不会更改客户账单。</p>
    {error && <p role="alert">{error}</p>}
    {loading && <p role="status">正在读取对账记录…</p>}
    {report && !loading && <>
      <div className="arkToolbar">
        <label>费用日期 <input type="date" value={report.day} max={report.latest} disabled={busy}
          onChange={e => { if (e.target.validity.valid && e.target.value) refresh(e.target.value); }} /></label>
        <label>同步历史 <select value="" disabled={busy || !report.history.length} onChange={e => refresh(e.target.value)}>
          <option value="" disabled>{report.history.length ? "选择最近同步的日期" : "暂无记录"}</option>
          {report.history.map(h => <option key={h.day} value={h.day}>
            {h.day} · {states[h.state]}{h.issues ? " · 待核查 " + h.issues : ""}{h.unmapped ? " · 未匹配 " + h.unmapped : ""}
          </option>)}
        </select></label>
      </div>
      {report.configuration !== "ready" ?
        <p role="alert">分账同步{report.configuration === "invalid" ? "配置有误" : "尚未启用"}。请联系超级管理员，在「平台运维 → 火山分账配置」核对只读账号和渠道映射。</p> :
        !["queued", "running"].includes(report.state) &&
        <details key={report.day}>
          <summary>手动同步所选日期</summary>
          <form className="arkToolbar" onSubmit={submit}>
            <label>当前管理员密码 <input type="password" name="password" autoComplete="current-password" required disabled={busy} /></label>
            <button disabled={busy} type="submit">{posting ? "提交中…" : "确认同步"}</button>
          </form>
        </details>}
      <div role="status">
        <strong>{report.day} · {states[report.state]}</strong>
        {report.syncedAt && <> · 上次成功 {new Date(report.syncedAt * 1000).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai" })}</>}
      </div>
      {report.state === "failed" && <p role="alert">{reasons[report.error ?? ""] ?? "无法完成分账核对"}。{report.syncedAt ? "下表保留上次成功结果。" : ""}</p>}
      {report.syncedAt ? <Results report={report} /> : <p>该日期暂无成功同步的结果。</p>}
    </>}
  </section>;
}
