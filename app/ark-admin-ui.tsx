"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { X } from "lucide-react";
import { AdminApiError, type AdminApi } from "./admin-api";
import DialogBackdrop from "./dialog-backdrop";
import "./ark-operations.css";

export function problem(error: unknown) {
  if (error instanceof AdminApiError && error.status === 403) return "没有操作权限，请核对登录角色与会话。";
  return error instanceof Error ? error.message : "请求失败，请刷新核对状态。";
}

export function useArkLoad<T extends { jobs?: { state: string }[] }>(api: AdminApi, path: string) {
  const [version, bump] = useState(0);
  const [result, setResult] = useState<{ path: string; version: number; data?: T; error?: string }>();
  const current = result?.path === path && result.version === version ? result : undefined;
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function read(poll: boolean) {
      try {
        const data = await api(path, poll ? { headers: { "X-Console-Poll": "1" } } : undefined) as T;
        if (!active) return;
        setResult({ path, version, data });
        if (data.jobs?.some(j => j.state === "queued" || j.state === "running")) {
          timer = setTimeout(() => void read(true), 3000);
        }
      } catch (error) {
        if (active) setResult({ path, version, error: problem(error) });
      }
    }
    void read(false);
    return () => { active = false; clearTimeout(timer); };
  }, [api, path, version]);
  return { data: current?.data, error: current?.error, loading: !current, refresh: () => bump(v => v + 1) };
}

export function ArkDialog({ title, children, busy, close, wide = false }: {
  title: string; children: ReactNode; busy?: boolean; wide?: boolean; close: () => void;
}) {
  useEffect(() => {
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape" && !busy) close();
    }
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [busy, close]);
  return <DialogBackdrop><section role="dialog" aria-modal="true" aria-label={title}
    className={"modal arkDialog" + (wide ? " arkWide" : "")}>
    <header><h2>{title}</h2><button type="button" disabled={busy} aria-label="关闭" onClick={close}><X size={18} /></button></header>
    <div className="arkDialogBody">{children}</div>
  </section></DialogBackdrop>;
}

export function ArkConfirm({ title, children, totp, close, send, submitLabel, wide, disabled }: {
  title: string; children: ReactNode; totp?: boolean; close: () => void; wide?: boolean; disabled?: boolean;
  send: (data: FormData) => Promise<void>; submitLabel?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || disabled) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    for (const name of ["currentPassword", "totpCode"]) {
      const input = form.elements.namedItem(name);
      if (input instanceof HTMLInputElement) input.value = "";
    }
    setBusy(true);
    setError("");
    try {
      await send(fields);
    } catch (caught) {
      setError(problem(caught));
    } finally {
      setBusy(false);
    }
  }
  return <ArkDialog title={title} close={close} busy={busy} wide={wide}>
    <form autoComplete="off" onSubmit={e => void submit(e)}>
      <fieldset className="arkStack" disabled={busy}>
        {children}
        <div className={totp ? "arkFields" : "arkStack"}>
          <label>当前管理员密码<input type="password" name="currentPassword" autoComplete="current-password" required maxLength={128} /></label>
          {totp && <label>验证器动态码<input name="totpCode" autoComplete="one-time-code" inputMode="numeric"
            required pattern="[0-9]{6}" minLength={6} maxLength={6} /></label>}
        </div>
        {error && <p className="arkAlert" role="alert">{error}</p>}
        <div className="arkActions arkRight"><button className="secondary" type="button" onClick={close}>取消</button>
          <button className="primary" type="submit" disabled={busy || disabled}>{busy ? "正在提交…" : submitLabel || title}</button></div>
      </fieldset>
    </form>
  </ArkDialog>;
}
