"use client";

import { useState, type FormEvent } from "react";
import { ChevronRight, ShieldCheck } from "lucide-react";
import type { AdminApi } from "./admin-api";
import QuotaFields, { quotaDraft, quotaPayload } from "./quota-fields";
import {
  endpoint, localTime, quotaLabels, sourceLabel, type Access, type Spec, type Workspace,
} from "./onboarding";

export function PolicyFields({ value, onChange, disabled = false }: {
  value: Access; onChange: (value: Access) => void; disabled?: boolean;
}) {
  return <div className="obPolicy">
    <label>来源 IP 策略
      <select value={value.mode} disabled={disabled} onChange={(event) => onChange({ mode: event.target.value as Access["mode"], allowedIps: [] })}>
        <option value="pending">等待客户提供 IP</option>
        <option value="allowlist">指定 IP 或网段</option>
        <option value="unrestricted">不限制 IP</option>
      </select>
    </label>
    {value.mode === "allowlist" ? <label>客户服务器公网出口 IP
      <textarea rows={3} required disabled={disabled} spellCheck={false} maxLength={4096} placeholder="每行一个 IPv4、IPv6 或 CIDR，最多 64 条"
        value={value.allowedIps.join("\n")} onChange={(event) => onChange({ ...value, allowedIps: event.target.value.split("\n") })} />
    </label> : <p className={value.mode === "pending" ? "obHint" : "obWarning"}>
      {value.mode === "pending" ? "可以先开项目和渠道。确认来源策略前不会签发 Key。" : "任何持有有效 Key 的来源 IP 都能调用。"}
    </p>}
  </div>;
}

export function cleanPolicy(value: Access): Access {
  return { ...value, allowedIps: value.allowedIps.map((ip) => ip.trim()).filter(Boolean) };
}

export function Summary({ spec, supervisor = false }: { spec: Spec; supervisor?: boolean }) {
  return <dl className="obSummary">
    <div><dt>客户</dt><dd>{spec.customerName} · {spec.customerRef}</dd></div>
    <div><dt>火山项目</dt><dd>{spec.projectName}</dd></div>
    {supervisor && spec.credentialRef && <div><dt>凭证引用</dt><dd>{spec.credentialRef}</dd></div>}
    {supervisor && spec.volcengineUsername && <div><dt>火山用户名</dt><dd>{spec.volcengineUsername}</dd></div>}
    <div><dt>Key 名称</dt><dd>{spec.keyName}</dd></div>
    <div><dt>到期时间</dt><dd>{spec.expiresAt ? new Date(spec.expiresAt).toLocaleString("zh-CN") : "长期有效"}</dd></div>
    <div className="obWide"><dt>开通模型</dt><dd className="obTags">{spec.models.map((model) => <code key={model}>{model}</code>)}</dd></div>
    <div><dt>各模型推理 QPS</dt><dd>{spec.qps ?? "沿用平台设置"}</dd></div>
    <div><dt>来源 IP</dt><dd>{sourceLabel(spec.access)}</dd></div>
    <div className="obWide"><dt>项目额度</dt><dd>{quotaLabels(spec.quotas)}</dd></div>
  </dl>;
}

const modalities: Record<string, string> = { text: "文本", image: "图片", video: "视频", embedding: "向量", audio: "音频" };

export default function OnboardingForm({ adminApi, workspace, initial, onClose, onSubmit, busy }: {
  adminApi: AdminApi; workspace: Workspace; initial: Spec; busy: boolean;
  onClose: () => void; onSubmit: (spec: Spec) => void;
}) {
  const [ref, setRef] = useState(initial.credentialRef ?? "");
  const [models, setModels] = useState(initial.models);
  const [search, setSearch] = useState("");
  const [access, setAccess] = useState(initial.access);
  const [draft, setDraft] = useState(() => quotaDraft(initial.quotas));
  const [preview, setPreview] = useState<Spec>();
  const [checking, setChecking] = useState(false);
  const [problem, setProblem] = useState("");
  const project = workspace.references?.find((item) => item.ref === ref)?.projectName ?? "";
  const choices = workspace.models.filter((item) => [item.model, item.displayName, modalities[item.modality]]
    .some((word) => word?.toLowerCase().includes(search.trim().toLowerCase())));
  const maxQps = Math.min(...workspace.models.filter((item) => models.includes(item.model)).map((item) => item.maxQps));
  const quota = quotaPayload(draft);
  const disabled = checking || busy;
  async function validate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled) return;
    const fields = new FormData(event.currentTarget);
    if (!models.length) { setProblem("请至少选择一个方舟模型。"); return; }
    if (!quota.valid) { setProblem("请展开项目额度，修正标记的数值。"); return; }
    const date = fields.get("expiresAt");
    const spec = {
      customerName: fields.get("customerName"), customerRef: fields.get("customerRef"), keyName: fields.get("keyName"),
      credentialRef: ref, projectName: project, volcengineUsername: fields.get("volcengineUsername") || null,
      expiresAt: date ? new Date(String(date)).toISOString() : null, models, access: cleanPolicy(access),
      qps: fields.get("qps") ? Number(fields.get("qps")) : null, quotas: quota.values,
    };
    setChecking(true);
    setProblem("");
    try {
      const result = await adminApi(endpoint + "/preview", { method: "POST", body: JSON.stringify(spec) });
      setPreview(result.spec as Spec);
      if (window.scrollY) window.scrollTo({ top: 0 });
    } catch (caught) {
      setProblem(caught instanceof Error ? caught.message : "暂时无法校验，请稍后重试。");
    } finally { setChecking(false); }
  }
  return <section className="obCard">
    {preview && <div className="obBlock">
      <h3><ShieldCheck size={19} />核对开通单</h3>
      <p className="obSuccess">火山项目已核对。提交后由普通管理员确认创建本地项目。</p>
      <Summary spec={preview} supervisor />
      <div className="obActions">
        <button className="secondary" disabled={busy} onClick={() => setPreview(undefined)}>返回修改</button>
        <button className="primary" disabled={busy} onClick={() => onSubmit(preview)}>{busy ? "正在提交…" : "提交开通单"}</button>
      </div>
    </div>}
    <form hidden={Boolean(preview)} onSubmit={(event) => void validate(event)} autoComplete="off">
      <fieldset disabled={disabled}>
        <section className="obBlock">
          <h3>客户与项目</h3>
          <div className="obGrid">
            <label>客户名称<input name="customerName" defaultValue={initial.customerName} required maxLength={64} placeholder="用作项目显示名称" /></label>
            <label>客户编号<input name="customerRef" defaultValue={initial.customerRef} required placeholder="C-1001" pattern="C-[A-Z0-9]{2,24}" maxLength={26} /></label>
            <label>火山凭证引用<select value={ref} required onChange={(e) => setRef(e.target.value)}>
              <option value="">选择已配置的凭证</option>
              {workspace.references?.map((item) => <option key={item.ref} value={item.ref}>{item.ref} · {item.projectName}</option>)}
            </select></label>
            <label>火山项目名<input value={project} readOnly placeholder="按凭证引用自动匹配" /></label>
            <label>火山用户名（选填）<input name="volcengineUsername" maxLength={64} defaultValue={initial.volcengineUsername ?? ""} placeholder="仅用于超级管理员核对" /></label>
            <label>业务 Key 名称<input name="keyName" defaultValue={initial.keyName} maxLength={100} required placeholder="例如 生产服务" /></label>
          </div>
          <p className="obHint">仅使用服务端凭证引用。请勿在名称或文件中填写密码、AK、SK 或方舟密钥。</p>
        </section>
        <section className="obBlock">
          <h3>模型权限与限流</h3>
          <div className="obSearch"><input type="search" aria-label="搜索方舟模型" placeholder="按名称、标识或类型搜索" value={search} onChange={(e) => setSearch(e.target.value)} />
            <span>已选 {models.length} 项</span></div>
          <div className="obModels">
            {choices.map((item) => <label key={item.model}>
              <input type="checkbox" checked={models.includes(item.model)} onChange={(e) => setModels(e.target.checked ?
                [...models, item.model] : models.filter((name) => name !== item.model))} />
              <span>{item.displayName}<small>{modalities[item.modality]} · {item.model}</small></span>
            </label>)}
            {!choices.length && <p>没有匹配的方舟模型</p>}
          </div>
          <div className="obGrid">
            <label>各模型推理 QPS<input name="qps" type="number" min={1} max={Number.isFinite(maxQps) ? maxQps : undefined}
              defaultValue={initial.qps ?? ""} placeholder={models.length ? "可选，最大 " + maxQps : "留空沿用平台设置"} /></label>
            <label>到期时间（本地时间）<input name="expiresAt" type="datetime-local" step={1} defaultValue={localTime(initial.expiresAt)} /></label>
          </div>
          {!workspace.rateEnabled && <p className="obWarning">模型限流总开关已关闭，请先启用或将 QPS 留空。</p>}
          <details open={Object.values(initial.quotas).some((value) => value != null)}>
            <summary>项目额度 · {quotaLabels(quota.values)}</summary>
            <QuotaFields draft={draft} onChange={setDraft} errors={quota.errors} disabled={disabled} />
          </details>
        </section>
        <section className="obBlock">
          <h3>客户调用白名单</h3>
          <PolicyFields value={access} onChange={setAccess} />
          <p className="obHint">如火山侧还限制来源，请在火山控制台登记代理服务器的公网出口 IP。</p>
        </section>
      </fieldset>
      <footer className="obBlock">
        {problem && <p role="alert" className="obWarning">{problem}</p>}
        <div className="obActions">
          <button type="button" className="secondary" disabled={disabled} onClick={onClose}>取消</button>
          <button type="submit" className="primary" disabled={disabled || !project || !workspace.models.length}>
            {checking ? "正在核对项目…" : "校验并预览"} <ChevronRight size={16} />
          </button>
        </div>
      </footer>
    </form>
  </section>;
}
