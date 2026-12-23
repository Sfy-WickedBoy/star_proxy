"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Check, CheckCircle2, Copy, KeyRound, ShieldCheck } from "lucide-react";
import { CLIENT_DOCS_URL } from "./client-docs-manifest";
import { cleanPolicy, PolicyFields, Summary } from "./onboarding-form";
import { emptySpec, modelVersion, quotaLabels, readyFor, sourceLabel, stageTitles, type Order, type Workspace } from "./onboarding";

const steps = ["project", "channel", "issue"] as const;
const labels = { project: "确认项目", channel: "授权渠道", issue: "签发 Key" };

export function Progress({ stage }: { stage: Order["stage"] }) {
  const index = stage === "complete" ? 3 : steps.findIndex((key) => key === stage);
  return <ol className="obProgress" aria-label="开通进度">
    {steps.map((step, position) => <li key={step} data-done={position < index}
      aria-current={position === index ? "step" : undefined}>
      <span>{position < index ? <Check size={15} /> : position + 1}</span>
      <div>{labels[step]}<small>{step === "channel" ? "超级管理员" : "普通管理员"}</small></div>
    </li>)}
  </ol>;
}

export function Delivery({ order, catalog, secret, close }: { order: Order; catalog: Workspace["models"]; secret: string; close: () => void }) {
  const [status, setStatus] = useState("");
  const { spec } = order;
  const origin = window.location.origin;
  const docs = new URL(CLIENT_DOCS_URL, origin).href;
  const bundle = [
    "API 地址 " + origin, "OpenAI 兼容 Base URL " + origin + "/v1", "API Key " + secret,
    "鉴权方式 Authorization: Bearer <API Key>", "模型 " + spec.models.join("、"),
    ...spec.models.flatMap((alias) => {
      const version = modelVersion(alias, catalog);
      return version ? [`模型版本 ${alias} · ${version}`] : [];
    }),
    "来源 IP " + sourceLabel(spec.access), "请从调用服务器首次验证。每把 Key 只能绑定一个出口 IP。",
    "单模型推理 QPS " + (spec.qps ?? "沿用平台设置"),
    "项目额度 " + quotaLabels(spec.quotas), "到期时间 " + (spec.expiresAt ?? "长期有效"), "接入文档 " + docs,
  ].join("\n");
  async function copy(text: string, label: string) {
    try { await navigator.clipboard.writeText(text); setStatus("已复制" + label); }
    catch { setStatus("复制失败，请手动选择密钥复制。"); }
  }
  return <section className="obCard obBlock" aria-label="客户交付信息">
    <h3><CheckCircle2 size={21} />{spec.customerName} 已开通</h3>
    <p className="obWarning">完整密钥仅显示一次。请通过安全渠道交付，离开页面后只能轮换密钥。</p>
    <div className="obSecret"><code>{secret}</code>
      <button className="secondary" onClick={() => void copy(secret, "密钥")}><Copy size={16} />复制密钥</button>
    </div>
    <div className="obHint">业务 API 地址 <b>{origin}</b> · <a href={docs} target="_blank" rel="noreferrer">接入文档</a></div>
    <Summary spec={spec} catalog={catalog} />
    {status && <p role="status">{status}</p>}
    <div className="obActions">
      <button className="secondary" onClick={close}>我已保存，关闭</button>
      <button className="primary" onClick={() => void copy(bundle, "客户交付信息")}><Copy size={16} />复制客户交付信息</button>
    </div>
  </section>;
}

export function OrderDetail({ order, catalog, supervisor, busy, onAction }: {
  order: Order; catalog: Workspace["models"]; supervisor: boolean; busy: boolean;
  onAction: (action: string, payload?: Record<string, unknown>) => void;
}) {
  const { stage, spec } = order;
  const [cancel, setCancel] = useState(false);
  const [access, setAccess] = useState(emptySpec.access);
  const [now, setNow] = useState(() => Date.now());
  const deadline = spec.expiresAt ? Date.parse(spec.expiresAt) : null;
  const expired = deadline !== null && deadline <= now;
  const pending = spec.access.mode === "pending";
  const needsPolicy = stage === "issue" && pending && !cancel;
  const unrestricted = (pending ? access : spec.access).mode === "unrestricted";
  const mine = readyFor(order, supervisor);
  const finished = stage === "complete" || stage === "cancelled";

  useEffect(() => {
    if (stage !== "issue" || !mine || deadline === null || deadline <= now) return;
    const timer = window.setTimeout(() => setNow(Date.now()), Math.min(deadline - now, 2_147_483_647));
    return () => window.clearTimeout(timer);
  }, [deadline, mine, now, stage]);

  function confirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || (!mine && !cancel)) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const password = data.get("currentPassword");
    const auth = { currentPassword: password, totpCode: data.get("totpCode") };
    form.querySelectorAll<HTMLInputElement>('input[type="password"],input[name="totpCode"]').forEach((input) => { input.value = ""; });
    if (cancel) onAction("cancel", { ...auth, stage });
    else if (stage === "project") onAction(stage);
    else if (stage === "channel") onAction(stage, auth);
    else onAction("issue", {
      currentPassword: password, ...(needsPolicy ? { access: cleanPolicy(access) } : {}),
      ...(unrestricted ? { confirmUnrestricted: data.has("confirmUnrestricted") } : {}),
      ...(expired ? { expiresAt: new Date(String(data.get("expiresAt"))).toISOString() } : {}),
    });
  }

  return <article className="obCard" aria-label="开通单详情">
    <header className="obBlock">
      <div className="obRow">
        <h3>{spec.customerName}</h3>
        <span className="obStatus" data-stage={stage}>{stageTitles[stage]}</span>
      </div>
      {stage !== "cancelled" && <Progress stage={stage} />}
    </header>
    <div className="obBlock">
      <Summary spec={spec} catalog={catalog} supervisor={supervisor} />
      <small>开通单号 <code>{order.id}</code></small>
      {supervisor && order.txtArchived && <p className="obSuccess"><ShieldCheck size={16} /> TXT 原件已加密留存</p>}
      {order.keyId && <small>Key ID <code>{order.keyId}</code></small>}
      {stage === "complete" && <p className="obSuccess">以上为签发时的记录。{order.claimedByApplicant ? "申请人已验证身份并自行领取密钥。" : supervisor ? "业务密钥由普通管理员交付。" :
        "如未收到密钥，请在「API Keys」核对状态，必要时轮换。"} </p>}
      {stage === "cancelled" && <p>开通单已撤销。已创建的项目和渠道仍保留。</p>}
    </div>
    {!finished && <form className="obBlock obDecision" onSubmit={confirm} autoComplete="off">
      {cancel ? <p className="obWarning">撤销后不能继续签发。已创建的项目和渠道将保留，需在对应页面单独管理。</p>
        : order.awaitingClaim ? <p className="obHint">已批准企业申请，等待负责人领取。撤销开通单将同步取消领取授权。</p>
        : !mine ? <p className="obHint">等待{stage === "channel" ? "超级管理员" : "普通管理员"}{labels[stage]}。</p>
        : stage === "project" ? <p>再次核对火山项目后，创建同名的本地项目。接下来请超级管理员授权渠道。</p>
        : stage === "channel" ? <p>将使用专用凭证创建方舟渠道。此操作不会发起模型推理。</p>
        : <>
          <p>确认后将启用所选模型、设置项目额度与来源策略，并签发一把业务 Key。计费默认关闭。</p>
          {needsPolicy && <PolicyFields value={access} onChange={setAccess} disabled={busy} />}
          {expired && <label>原到期时间已过，请重新指定<input type="datetime-local" name="expiresAt" required /></label>}
          {unrestricted && <label className="obConfirm"><input type="checkbox" name="confirmUnrestricted" required />确认允许任何 IP 首次绑定，绑定后仅该 IP 可用</label>}
        </>}
      {(cancel || (mine && stage !== "project")) && <div className="obGrid" key={String(cancel)}>
        <label>当前管理员密码<input type="password" name="currentPassword" maxLength={128} autoComplete="current-password" required disabled={busy} /></label>
        {supervisor && <label>验证器动态码<input name="totpCode" inputMode="numeric" autoComplete="one-time-code"
          pattern="[0-9]{6}" maxLength={6} placeholder="6 位数字" required disabled={busy} /></label>}
      </div>}
      <div className="obActions">
        {supervisor && <button type="button" className="secondary" disabled={busy} onClick={() => setCancel(!cancel)}>{cancel ? "返回" : "撤销开通单"}</button>}
        {(cancel || mine) && <button type="submit" className={cancel ? "dangerButton" : "primary"}
          disabled={busy || (needsPolicy && access.mode === "pending")}>
          {busy ? "正在处理…" : cancel ? "确认撤销" : stage === "project" ? "确认创建项目"
            : stage === "channel" ? <><ShieldCheck size={16} />授权并创建渠道</> : <><KeyRound size={16} />确认开通并签发 Key</>}
        </button>}
      </div>
    </form>}
  </article>;
}
