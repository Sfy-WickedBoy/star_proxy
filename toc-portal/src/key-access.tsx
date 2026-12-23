import { useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { customerApi, type CustomerApiKey } from "./api";
import { X } from "./icons";
import { friendlyError, timeLabel } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";

type Access = {
  revision: number;
  allowedIps: string[];
  boundIp: string | null;
  expiresAt: string | null;
  effectiveExpiresAt: string | null;
  hasIpLimits: boolean;
  otherRestrictions: boolean;
  canRotate: boolean;
  keyPrefix: string;
};

type Props = {
  item: CustomerApiKey;
  onClose: () => void;
  onSaved: (changes: Partial<CustomerApiKey>, secret?: string) => void;
};

export function KeyDialog({ titleId, onClose, children, busy = false, closeLabel, className = "" }: {
  titleId: string; onClose: () => void; children: ReactNode; busy?: boolean; closeLabel?: string; className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  // Close before React detaches the dialog so the browser can return focus to its trigger.
  useLayoutEffect(() => {
    const dialog = ref.current!;
    if (dialog.showModal) dialog.showModal();
    else dialog.setAttribute("open", "");
    return () => dialog.close?.();
  }, []);
  return <dialog ref={ref} className={("secretDialog keyDialog " + className).trim()} aria-labelledby={titleId}
    onCancel={(event) => { event.preventDefault(); if (!busy) onClose(); }}>
    <button className="modalClose" type="button" aria-label={closeLabel ?? (titleId === "secret-title" ? "关闭密钥提示" : "关闭访问设置")}
      disabled={busy} onClick={onClose}><X size={18} /></button>
    {children}
  </dialog>;
}

function localTime(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0,19);
}

export function KeyAccess({ item, onClose, onSaved }: Props) {
  const path = `/api/customer/keys/${encodeURIComponent(item.id)}`;
  const { data, error, reload } = useCustomerData<Access>(path + "/access");
  const [busy, setBusy] = useState(false);

  return <KeyDialog titleId="access-title" busy={busy} onClose={onClose}>
    <h2 id="access-title">访问设置</h2>
    <p>{item.name} · <code>{data?.keyPrefix ?? item.keyPrefix}</code></p>
    {data ? <AccessEditor initial={data} path={path} busy={busy} setBusy={setBusy} onSaved={onSaved} reload={reload} />
      : error ? <div role="alert">{error} <button className="textButton" onClick={reload}>重新加载</button></div>
      : <p role="status">正在读取访问设置…</p>}
  </KeyDialog>;
}

function AccessEditor({ initial, path, busy, setBusy, onSaved, reload }: {
  initial: Access; path: string; busy: boolean; setBusy: (value: boolean) => void;
  onSaved: Props["onSaved"]; reload: () => void;
}) {
  const [ips, setIps] = useState(initial.allowedIps.join("\n"));
  const [expiry, setExpiry] = useState(localTime(initial.expiresAt));
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState("");
  const changed = ips !== initial.allowedIps.join("\n") || expiry !== localTime(initial.expiresAt);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || (!confirm && !changed)) return;
    const allowedIps = ips.split(/[\s,，]+/).filter(Boolean);
    if (!confirm && (allowedIps.length > 64 || (ips.trim() && !allowedIps.length))) {
      setError("请填写有效的 IP 或 CIDR 网段，最多 64 条。");
      return;
    }
    setBusy(true); setError("");
    try {
      const result = await customerApi<Access & { secret?: string }>(path + (confirm ? "/rotate" : "/access"), {
        method: confirm ? "POST" : "PUT",
        body: JSON.stringify(confirm ? { revision: initial.revision } : {
          revision: initial.revision, allowedIps, expiresAt: expiry ? new Date(expiry).toISOString() : null,
        }),
      });
      onSaved({ keyPrefix: result.keyPrefix, effectiveExpiresAt: result.effectiveExpiresAt, hasIpLimits: result.hasIpLimits }, result.secret);
    } catch (caught) {
      setError(friendlyError(caught, "操作未完成，请重新读取当前设置。"));
    } finally { setBusy(false); }
  }

  return <form className="accessEditor" onSubmit={(event) => void submit(event)}>
    {confirm ? <p role="alert">轮换会立即停用旧密钥，正在使用它的应用需要更新。额度、白名单、有效期和历史记录会保留。新密钥只显示一次，首次验证时重新绑定出口 IP。</p> : <>
      <p>绑定 IP <code>{initial.boundIp ?? "等待首次验证"}</code><br />
        修改白名单不会解除绑定，更换出口需轮换密钥。</p>
      <label>IP 白名单
        <textarea value={ips} onChange={(event) => setIps(event.target.value)} disabled={busy}
          placeholder={"203.0.113.10\n2001:db8::/48"} rows={3} maxLength={4096} spellCheck={false} />
      </label>
      <p>填写服务器出口 IP 或 CIDR 网段，每行一条。留空表示你不额外限制来源。</p>
      <label>到期时间（本地时区）
        <input type="datetime-local" step="1" value={expiry} disabled={busy} onChange={(event) => setExpiry(event.target.value)} />
      </label>
      {expiry && <button type="button" className="textButton clearExpiry" disabled={busy} onClick={() => setExpiry("")}>清除到期时间</button>}
      {initial.otherRestrictions && <p>管理员设置的限制同时生效。{initial.effectiveExpiresAt && `当前有效期至 ${timeLabel(initial.effectiveExpiresAt)}。`}</p>}
    </>}
    {error && <div role="alert">{error} <button className="textButton" type="button" onClick={reload}>重新读取</button></div>}
    <div className="accessActions">
      {confirm ? <button type="button" className="button" disabled={busy} onClick={() => setConfirm(false)}>取消轮换</button> :
        initial.canRotate && <button type="button" className="button" disabled={busy || changed}
          onClick={() => { setConfirm(true); setError(""); }}>轮换密钥</button>}
      <button className="button primary" disabled={busy || (!confirm && !changed)} type="submit">
        {busy ? "正在处理…" : confirm ? "确认轮换" : "保存设置"}
      </button>
    </div>
  </form>;
}
