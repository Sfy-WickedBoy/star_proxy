"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { RotateCcw, X } from "lucide-react";
import type { AdminApi } from "./admin-api";

type KeyPolicy = {
  revision: number;
  allowedIps: string[];
  boundIp: string | null;
  expiresAt: string | null;
  effectiveExpiresAt: string | null;
  otherRestrictions: boolean;
  canRotate: boolean;
  keyPrefix: string;
  customerRef?: string | null;
  arkVideoSafetyRequired?: boolean;
  videoIpLabels?: { ip: string; label: string }[];
};

type DialogProps = {
  item: { id: string; name: string; isPersonal?: boolean };
  adminApi: AdminApi;
  onClose: () => void;
  onSaved: (secret?: string) => void;
};

function localTime(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 19);
}

function formatLabels(policy: KeyPolicy) {
  return (policy.videoIpLabels ?? []).map(({ ip, label }) => ip + " " + label).join("\n");
}

export default function KeyAccessDialog({ item, adminApi, onClose, onSaved }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const path = `/api/internal/apikey/${encodeURIComponent(item.id)}`;
  const [policy, setPolicy] = useState<KeyPolicy>();
  const [attempt, setAttempt] = useState(0);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [rotate, setRotate] = useState(false);
  const [ips, setIps] = useState("");
  const [confirmUnrestricted, setConfirmUnrestricted] = useState(false);
  const needsConfirmation = !item.isPersonal && !ips.trim() && !confirmUnrestricted;
  const [labels, setLabels] = useState("");
  const [expiry, setExpiry] = useState("");
  const [password, setPassword] = useState("");
  const [customerRef, setCustomerRef] = useState("");
  const labelsChanged = policy && labels !== formatLabels(policy);
  const changed = policy && (ips !== policy.allowedIps.join("\n") || labelsChanged || expiry !== localTime(policy.expiresAt) || Boolean(customerRef));

  useEffect(() => {
    const dialog = ref.current!;
    if (dialog.showModal) dialog.showModal();
    else dialog.setAttribute("open", "");
    return () => dialog.close?.();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    adminApi(path + "/access", { signal: controller.signal }).then((data) => {
      if (controller.signal.aborted) return;
      const current = data as KeyPolicy;
      setIps(current.allowedIps.join("\n"));
      setLabels(formatLabels(current));
      setExpiry(localTime(current.expiresAt));
      setPolicy(current);
    }).catch((error) => {
      if (!controller.signal.aborted) setProblem(error instanceof Error ? error.message : "无法读取访问设置");
    });
    return () => controller.abort();
  }, [adminApi, attempt, path]);

  function reload() {
    setPolicy(undefined); setConfirmUnrestricted(false); setPassword(""); setCustomerRef(""); setRotate(false); setProblem("");
    setAttempt((value) => value + 1);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!policy || !password || busy || (!rotate && (!changed || needsConfirmation))) return;
    const allowedIps = ips.split(/[\s,，]+/).filter(Boolean);
    if (!rotate && (allowedIps.length > 64 || (ips.trim() && !allowedIps.length))) {
      setProblem("请填写有效的 IP 或 CIDR 网段，最多 64 条。");
      return;
    }
    // Clearing the allowlist also clears its labels on the server. Never
    // submit or validate drafts from a section that is no longer shown.
    const saveLabels = !rotate && !item.isPersonal && !!allowedIps.length && labelsChanged;
    const videoIpLabels = [];
    if (saveLabels) {
      for (const line of labels.split("\n").filter((value) => value.trim())) {
        const [ip, label, extra] = line.trim().split(/\s+/);
        if (!label || extra || ip.includes("/") || !/^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$/.test(label) ||
          /^(vap_live_|sk[-_])/i.test(label) || /\d{11}/.test(label.replace(/[-_]/g, ""))) {
          setProblem("每行填写单个 IP 和非敏感编号，用空格分隔。例如 192.0.2.10 ART-01。");
          return;
        }
        videoIpLabels.push({ ip, label });
      }
    }
    const auth = { revision: policy.revision, currentPassword: password };
    setBusy(true); setPassword(""); setProblem("");
    try {
      const data = await adminApi(path + (rotate ? "/rotate" : "/access"), {
        method: rotate ? "POST" : "PUT",
        body: JSON.stringify(rotate ? auth : { ...auth, customerRef: customerRef || undefined,
          videoIpLabels: saveLabels ? videoIpLabels : undefined,
          confirmUnrestricted: !item.isPersonal && !allowedIps.length ? confirmUnrestricted : undefined,
          allowedIps, expiresAt: expiry ? new Date(expiry).toISOString() : null }),
      });
      if (ref.current?.isConnected) onSaved(rotate ? data.secret as string : undefined);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "操作未完成，请重新读取当前设置");
    } finally { setBusy(false); }
  }

  return <dialog className="modal keyAccessDialog" ref={ref} aria-labelledby="admin-key-access"
    onCancel={(event) => { event.preventDefault(); if (!busy) onClose(); }}>
    <header>
      <h2 id="admin-key-access">{rotate ? "轮换业务密钥" : "访问设置"}</h2>
      <button type="button" aria-label="关闭访问设置" disabled={busy} onClick={onClose}><X size={20} /></button>
    </header>
    <form className="stackForm" onSubmit={(event) => void submit(event)}>
      <div><b>{item.name}</b>{policy && <> · <code>{policy.keyPrefix}</code></>}</div>
      {!policy && !problem && <p role="status">正在读取访问设置…</p>}
      {policy && (rotate ? <p role="alert">旧密钥将立即失效，正在使用它的应用需要更新。白名单、有效期、额度和调用历史将保留。新密钥只显示一次，首次验证时重新绑定出口 IP。</p> : <>
        <p>绑定 IP <code>{policy.boundIp ?? "等待首次验证"}</code><br />
          每把 Key 只能使用一个出口 IP。修改白名单不会解除绑定，更换出口需轮换密钥。</p>
        {item.isPersonal && <p>个人密钥仅允许用户本人轮换。管理员与用户的限制同时生效。</p>}
        {!item.isPersonal && (policy.customerRef ? <p>客户编号 <b>{policy.customerRef}</b></p> :
          <label>客户编号（可选）
            <input value={customerRef} autoComplete="off" disabled={busy} maxLength={26} pattern="C-[A-Z0-9]{2,24}"
              placeholder="C-1001" onChange={(event) => setCustomerRef(event.target.value.trim().toUpperCase())} />
            <small>使用 C- 加 2 至 24 位大写字母或数字。登记后固定，后续调用按此编号汇总。请勿填写手机号或密钥。</small>
            {customerRef && <small>补登编号会撤销这把 Key 的企业工作台授权，请在「企业客户」重新核对并授权。</small>}
            {customerRef && Boolean(policy.videoIpLabels?.length) && <small>补登客户编号会清空旧出口编号，历史视频的归属保留。</small>}
          </label>)}
        <label>IP 白名单
          <textarea value={ips} spellCheck={false} disabled={busy} rows={3} maxLength={4096}
            placeholder={"203.0.113.10\n2001:db8::/48"} onChange={(event) => { setIps(event.target.value); setConfirmUnrestricted(false); }} />
          <small>服务器出口 IP 或 CIDR 网段，每行一条，最多 64 条。{item.isPersonal
            ? "留空表示管理端不额外设置白名单。" : "不设白名单需留空并确认，不能填写 /0。"}</small>
        </label>
        {!item.isPersonal && !ips.trim() && <label className="keyIpConsent">
          <input type="checkbox" required disabled={busy} checked={confirmUnrestricted}
            onChange={(event) => setConfirmUnrestricted(event.target.checked)} />
          确认允许任何 IP 首次绑定，已有绑定不变
        </label>}
        {!item.isPersonal && ips.trim() && (policy.arkVideoSafetyRequired
          ? <p>项目已设为必填脱敏 ID。国内视频请求通过 IP 白名单校验后，仍需提供用户标识。</p>
          : <div className="videoIpSettings">
            <p>国内视频优先使用抽卡师的脱敏 ID。省略 ID 时才按实际出口 IP 区分来源，共用出口的用户会共用标识。</p>
            <details open={Boolean(policy.videoIpLabels?.length) || undefined}>
              <summary>视频出口编号（可选）</summary>
              <label>IP 与出口编号
                <textarea rows={3} maxLength={20480} spellCheck={false} autoComplete="off" placeholder="192.0.2.10 ART-01"
                  value={labels} disabled={busy} onChange={(event) => setLabels(event.target.value)} />
                <small>每行一个白名单内的 IP，空格后填写内部编号（最多 32 位字母、数字、连字符或下划线）。编号只用于排查，请勿填个人信息。删除白名单地址会同步移除对应编号。</small>
              </label>
            </details>
          </div>)}
        <label>到期时间（本地时区）
          <input type="datetime-local" step="1" disabled={busy} value={expiry} onChange={(event) => setExpiry(event.target.value)} />
        </label>
        {expiry && <button type="button" className="consoleDrillLink" disabled={busy} onClick={() => setExpiry("")}>清除到期时间</button>}
        {policy.otherRestrictions && <p>用户还设置了访问限制。{policy.effectiveExpiresAt && `当前有效期至 ${new Date(policy.effectiveExpiresAt).toLocaleString("zh-CN")}。`}</p>}
      </>)}
      {policy && <label>当前管理员密码
        <input type="password" autoComplete="current-password" required maxLength={256} value={password}
          onChange={(event) => setPassword(event.target.value)} disabled={busy} />
      </label>}
      {problem && <div role="alert">{problem} <button type="button" className="consoleDrillLink" disabled={busy} onClick={reload}>重新读取</button></div>}
      {policy && <div className="keyPolicyActions">
        {policy.canRotate && <button type="button" className="consoleButton consoleButtonQuiet" disabled={busy || changed}
          onClick={() => { setRotate(!rotate); setProblem(""); setPassword(""); }}>
          <RotateCcw size={16} />{rotate ? "取消轮换" : "轮换密钥"}
        </button>}
        <button type="submit" className="consoleButton consoleButtonPrimary" disabled={busy || !password || (!rotate && (!changed || needsConfirmation))}>
          {busy ? "正在处理…" : rotate ? "确认轮换" : "保存设置"}
        </button>
      </div>}
    </form>
  </dialog>;
}
