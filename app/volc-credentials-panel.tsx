"use client";

import { History, LoaderCircle, RefreshCw, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import type { AdminApi } from "./admin-api";
import DialogBackdrop from "./dialog-backdrop";
import { VolcIdentity, type VolcSource } from "./project-binding";

type Credential = VolcSource & { enabled: boolean; pending: boolean; version: number; localName: string | null };
type EventRow = { action: string; actor: string; outcome: string; createdAt: string; version: number | null };
type Change = "activate" | "disable" | "enable" | "discard";
const actionNames = { activate: "确认启用", disable: "停用", enable: "重新启用", discard: "撤回待确认版本" };
export const volcAuditLabels: Record<string, string> = {
  "volc.stage": "服务器登记版本", "volc.activate": "启用火山凭证", "volc.rotate": "轮换火山凭证",
  "volc.enable": "重新启用火山凭证", "volc.disable": "停用火山凭证", "volc.check": "检测火山权限",
  "volc.discard": "撤回待确认版本", "volc.bind": "绑定项目凭证", "volc.unbind": "删除项目并解除绑定",
  "project.migrate": "迁移项目凭证",
};
const endpoint = "/api/internal/volcengine/credentials";
function time(value: string) {
  return new Date(value.replace(" ", "T") + "Z").toLocaleString("zh-CN", { hour12: false });
}
function label(row: Credential, action: Change) {
  return action === "activate" && row.version ? "确认轮换" : actionNames[action];
}
function notice(row: Credential, action: Change) {
  if (action === "disable") return "该项目的素材库请求将被拒绝。模型渠道和 TOS 存储配置保持不变。";
  if (action === "discard") return "撤回后需要在服务器重新登记。已生效的版本保持不变。";
  if (row.version && action === "activate") return "核验通过后，新请求使用新版本。" + (!row.enabled ? "凭证仍会保持停用。" : "");
  return "系统将核验用户身份、项目归属和素材组读取权限。";
}

export default function VolcCredentialsPanel({ adminApi }: { adminApi: AdminApi }) {
  const [rows, setRows] = useState<Credential[]>([]);
  const [configured, setConfigured] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [target, setTarget] = useState<{ row: Credential; operation: Change } | null>(null);
  const [history, setHistory] = useState<{ row: Credential; items: EventRow[] } | null>(null);
  const [query, setQuery] = useState("");
  const seq = useRef(0);
  const reload = useCallback(async () => {
    const n = ++seq.current;
    setLoading(true);
    setError("");
    try {
      const data = await adminApi(endpoint);
      if (seq.current !== n) return;
      setConfigured(Boolean(data.configured));
      setRows(data.credentials as Credential[]);
    } catch (caught) {
      if (seq.current !== n) return;
      setRows([]);
      setError(caught instanceof Error ? caught.message : "加载项目凭证失败");
    } finally {
      if (seq.current === n) setLoading(false);
    }
  }, [adminApi]);
  useEffect(() => {
    const timer = window.setTimeout(() => void reload(), 0);
    return () => window.clearTimeout(timer);
  }, [reload]);

  async function run(row: Credential, action: Change | "history" | "check", auth?: Record<string, string>) {
    if (busy) return;
    setBusy(row.id);
    setError("");
    setMessage("");
    try {
      const path = endpoint + "/" + row.id + "/" + action;
      if (action === "history") {
        const data = await adminApi(path);
        setHistory({ row, items: data.history as EventRow[] });
      } else {
        await adminApi(path, { method: "POST", body: JSON.stringify({ revision: row.revision, ...auth }) });
        setTarget(null);
        setMessage(row.projectName + " · " + (action === "check" ? "身份、项目与读取权限检测通过" : label(row, action) + "成功"));
        await reload();
      }
    } catch (caught) {
      if (action === "check") await reload();
      setError(caught instanceof Error ? caught.message : "操作失败，请刷新后重试");
    } finally {
      setBusy("");
    }
  }
  function confirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!target || busy) return;
    const fields = new FormData(event.currentTarget);
    event.currentTarget.reset();
    void run(target.row, target.operation, {
      currentPassword: String(fields.get("currentPassword")), totpCode: String(fields.get("totpCode")),
    });
  }
  const visible = rows.filter((row) => [row.userName, row.projectName, row.accountSuffix, row.localName, row.id.slice(0, 12)]
    .some((v) => v?.toLowerCase().includes(query.toLowerCase().trim())));
  const locked = loading || Boolean(busy);
  return <section className="panel adminSection volcPanel">
    <div className="volcToolbar">
      <input type="search" aria-label="筛选项目凭证" placeholder="搜索项目、用户、账号尾号或登记编号" value={query} onChange={(e) => setQuery(e.target.value)} />
      <button type="button" className="secondary" disabled={locked} onClick={() => { setMessage(""); void reload(); }}><RefreshCw size={16} className={loading ? "spin" : ""} />刷新凭证</button>
    </div>
    <details className="volcHelp"><summary>如何登记或轮换凭证</summary>
      <p>在火山「访问控制 → 用户管理 → 用户」中打开项目对应的用户，在「密钥」页生成 AK/SK。轮换时使用同一用户的新密钥。</p>
      <p>在服务器的发布目录执行下方命令，按提示输入真实项目名和该用户的 AK/SK。回到本页刷新，核对登记编号、主账号尾号和用户名后确认。</p>
      <code>python3 deploy/volcengine/station.py project-key</code>
    </details>
    {loading && <p role="status">正在加载项目凭证…</p>}
    {error && !target && <p role="alert" className="formError">{error}</p>}
    {message && <p role="status" className="volcOk">{message}</p>}
    {!loading && !configured && !error && <p role="alert" className="volcWarning">服务器尚未配置火山项目加密密钥，请先检查部署配置。</p>}
    {!loading && !error && !visible.length && <p className="emptyRow">{rows.length ? "没有匹配的凭证" : "暂无火山项目凭证，请先在服务器登记。"}</p>}
    {visible.map((row) => {
      const ask = (operation: Change) => { setError(""); setMessage(""); setTarget({ row, operation }); };
      return <article key={row.id} className="volcEntry" aria-label={row.projectName + " " + row.userName}>
        <VolcIdentity source={row} />
        <div className="volcState">
          <b>{row.localName ? "已绑定 " + row.localName : "尚未绑定本地项目"}</b>
          {row.version > 0 && <span className={row.enabled ? "volcOk" : "volcWarning"}>版本 {row.version} · {row.enabled ? "已启用" : "已停用"}</span>}
          {row.pending && <span className="volcWarning">版本 {row.version + 1} 待确认</span>}
          {row.checkedAt && <small>最近检测 {time(row.checkedAt)}</small>}
          {row.checkError && <small className="volcWarning">{row.checkError}</small>}
        </div>
        <div className="volcActions">
          {busy === row.id && <LoaderCircle role="status" aria-label="正在处理" className="spin" size={18} />}
          {row.pending && <><button className="primary" disabled={locked || !configured} onClick={() => ask("activate")}>{label(row, "activate")}</button>
            <button className="secondary" disabled={locked} onClick={() => ask("discard")}>撤回</button></>}
          {row.version > 0 && <>
            <button disabled={locked || !configured} className="secondary" onClick={() => void run(row, "check")}>权限检测</button>
            <button disabled={locked || (!row.enabled && !configured)} className="secondary" onClick={() => ask(row.enabled ? "disable" : "enable")}>{row.enabled ? "停用" : "重新启用"}</button>
          </>}
          <button disabled={locked} className="secondary" onClick={() => void run(row, "history")}><History size={15} />记录</button>
        </div>
      </article>;
    })}
    {target && <DialogBackdrop><section className="modal volcDialog" role="dialog" aria-modal="true" aria-labelledby="volc-change">
      <header><h2 id="volc-change">{label(target.row, target.operation)}</h2>
        <button type="button" disabled={locked} aria-label="关闭" onClick={() => { setTarget(null); setError(""); }}><X size={18} /></button></header>
      <form className="stackForm" onSubmit={confirm}>
        <VolcIdentity source={target.row} />
        <p>{notice(target.row, target.operation)}</p>
        <label>超级管理员当前密码<input name="currentPassword" required type="password" autoComplete="current-password" maxLength={128} disabled={locked} /></label>
        <label>TOTP 动态验证码<input name="totpCode" required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} autoComplete="one-time-code" disabled={locked} /></label>
        {error && <p className="formError" role="alert">{error}</p>}
        <button className="primary wide" disabled={locked}>{locked ? "正在处理…" : label(target.row, target.operation)}</button>
      </form>
    </section></DialogBackdrop>}
    {history && <DialogBackdrop><section className="modal volcDialog" role="dialog" aria-modal="true" aria-labelledby="volc-records">
      <header><h2 id="volc-records">凭证变更记录</h2><button type="button" aria-label="关闭" onClick={() => setHistory(null)}><X size={18} /></button></header>
      <div className="stackForm"><VolcIdentity source={history.row} />
        {!history.items.length && <p>暂无记录</p>}
        {history.items.map((item, i) => <div key={i} className="volcState"><b>{volcAuditLabels[item.action] || item.action} · {item.outcome === "success" ? "成功" : "失败"}</b>
          <small>{item.version ? `版本 ${item.version} · ` : ""}{item.actor} · {time(item.createdAt)}</small></div>)}
      </div>
    </section></DialogBackdrop>}
  </section>;
}
