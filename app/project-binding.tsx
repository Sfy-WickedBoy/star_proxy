"use client";

import { LoaderCircle, ShieldCheck, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import type { AdminApi } from "./admin-api";
import DialogBackdrop from "./dialog-backdrop";

export type VolcSource = {
  id: string;
  revision: number;
  projectName: string;
  accountSuffix: string;
  userName: string;
  checkError: string | null;
  checkedAt: string | null;
};

type Sources = { required: boolean; sources: VolcSource[] };

export function VolcIdentity({ source }: { source: VolcSource }) {
  return <span className="volcIdentity">
    <b>{source.projectName}</b>
    <small>主账号尾号 {source.accountSuffix} · 用户 {source.userName}</small>
    <small>登记编号 {source.id.slice(0, 12)}</small>
  </span>;
}

export default function ProjectBindingDialog({ adminApi, migrate, onClose, onSaved }: {
  adminApi: AdminApi; migrate?: string; onClose: () => void; onSaved: () => void;
}) {
  const [data, setData] = useState<Sources>();
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [choice, setChoice] = useState("");
  const [name, setName] = useState("");
  const [query, setQuery] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [description, setDescription] = useState("");
  const [password, setPassword] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    adminApi("/api/internal/project/sources", { signal: controller.signal }).then((result) => {
      if (controller.signal.aborted) return;
      if (typeof result.required !== "boolean" || !Array.isArray(result.sources)) throw new Error("无法识别火山项目列表");
      setData({ required: result.required, sources: result.sources });
    }).catch((caught) => {
      if (!controller.signal.aborted) setError(caught instanceof Error ? caught.message : "加载项目凭证失败");
    });
    return () => controller.abort();
  }, [adminApi, attempt]);

  const options = (data?.sources || []).filter((s) => !migrate || s.projectName === migrate);
  const visible = options.filter((s) => [s.projectName, s.userName, s.accountSuffix, s.id.slice(0, 12)]
    .some((value) => value.toLowerCase().includes(query.trim().toLowerCase())));
  const selected = visible.find((s) => s.id === choice);
  const legacy = !migrate && data?.required === false;
  const ready = legacy ? name.trim().length > 0 : selected && !selected.checkError && (!migrate || password);
  function refresh() {
    setData(undefined); setError(""); setPassword(""); setQuery(""); setChoice(""); setAttempt((n) => n + 1);
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready || busy) return;
    setBusy(true);
    setError("");
    const binding = legacy ? { name } : { credentialId: selected?.id, revision: selected?.revision };
    const body = migrate ? { ...binding, name: migrate, currentPassword: password } : { ...binding, displayName, description };
    setPassword("");
    try {
      await adminApi(migrate ? "/api/internal/project/migrate" : "/api/internal/project/create",
        { method: "POST", body: JSON.stringify(body) });
      onSaved();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "项目校验失败");
      setBusy(false);
    }
  }

  return <DialogBackdrop><section className="modal volcDialog" role="dialog" aria-modal="true" aria-labelledby="volc-title">
    <header><h2 id="volc-title">{migrate ? "绑定专属凭证" : "新建项目"}</h2>
      <button type="button" aria-label="关闭" onClick={onClose} disabled={busy}><X size={19} /></button>
    </header>
    <form onSubmit={submit} className="stackForm">
      {!data && !error && <div role="status">正在加载火山项目…</div>}
      {migrate && <p>为原项目 <b>{migrate}</b> 绑定专属用户。系统将核对原主账号，保留业务 Key、素材和账单。绑定后不再使用全局凭证。</p>}
      {data && !legacy && <fieldset className="volcSelector" disabled={busy}>
        <legend>选择火山资源项目</legend>
        {options.length > 5 && <input type="search" value={query} aria-label="筛选火山项目" placeholder="搜索项目、用户、账号尾号或登记编号"
          onChange={(event) => { setQuery(event.target.value); setChoice(""); }} />}
        {!options.length ? <p role="status">没有可绑定{migrate ? "到该项目" : ""}的专属凭证。请先在服务器登记，并由超级管理员确认启用。</p>
          : !visible.length ? <p role="status">没有匹配的项目，请更换搜索条件。</p>
          : <div className="volcOptions">{visible.map((source) =>
            <label className="volcOption" key={source.id}>
              <input type="radio" name="volcSource" value={source.id} checked={choice === source.id}
                onChange={() => { setChoice(source.id); setError(""); }} />
              <VolcIdentity source={source} />
              <span className={source.checkError ? "volcWarning" : "volcOk"}>{source.checkError ? "校验异常" : "可绑定"}</span>
            </label>)}</div>}
        {selected && (selected.checkError ? <p role="alert" className="volcWarning">{selected.checkError}。请联系超级管理员重新检测。</p>
          : <p className="volcOk" role="status"><ShieldCheck size={16} />提交时将复核用户、项目和素材组读取权限。</p>)}
      </fieldset>}
      {data && (legacy || options.length > 0) && (migrate
        ? <label>当前管理员密码<input required type="password" autoComplete="current-password" disabled={busy} value={password} onChange={(event) => setPassword(event.target.value)} /></label>
        : <>
          <label>显示名称<input maxLength={64} disabled={busy} value={displayName} onChange={(event) => setDisplayName(event.target.value)} placeholder="短剧生产（选填，最多 64 个字符）" /></label>
          {legacy && <label>火山 ProjectName<input required disabled={busy} minLength={1} maxLength={64} pattern="[A-Za-z0-9._\-]+" value={name} onChange={(event) => setName(event.target.value)} placeholder="例如 drama_prod" /></label>}
          <label>描述<textarea maxLength={128} disabled={busy} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="选填，最多 128 个字符" /></label>
          {legacy && <p>当前使用全局凭证。火山项目必须已存在，名称区分大小写。要使用专属凭证，请先完成服务器配置。</p>}
        </>)}
      {error && <div className="formError" role="alert">{error}</div>}
      {(error || (data && !legacy)) && <button type="button" disabled={busy} className="secondary" onClick={refresh}>刷新项目列表</button>}
      {data && <button className="primary wide" disabled={busy || !ready}>{busy ? <><LoaderCircle size={17} className="spin" />正在核验火山项目</>
        : migrate ? "校验并绑定" : legacy ? "创建项目" : "校验并创建项目"}</button>}
    </form>
  </section></DialogBackdrop>;
}
