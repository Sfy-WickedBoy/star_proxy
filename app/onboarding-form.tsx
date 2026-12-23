"use client";

import { useState, type FormEvent } from "react";
import { ChevronRight, ShieldCheck } from "lucide-react";
import type { AdminApi } from "./admin-api";
import QuotaFields, { quotaDraft, quotaPayload } from "./quota-fields";
import {
  credentialLabels, endpoint, localTime, modelVersion, quotaLabels, sourceLabel, type Access, type Spec, type TxtInfo, type Workspace,
} from "./onboarding";

export function PolicyFields({ value, onChange, disabled = false }: {
  value: Access; onChange: (value: Access) => void; disabled?: boolean;
}) {
  return <div className="obPolicy">
    <label>来源 IP 策略
      <select value={value.mode} disabled={disabled} onChange={(event) => onChange({ mode: event.target.value as Access["mode"], allowedIps: [] })}>
        <option value="pending">等待客户提供 IP</option>
        <option value="allowlist">指定 IP 或网段</option>
        <option value="unrestricted">不设白名单，首次验证绑定</option>
      </select>
    </label>
    {value.mode === "allowlist" ? <label>客户服务器公网出口 IP
      <textarea rows={3} required disabled={disabled} spellCheck={false} maxLength={4096} placeholder="每行一个 IPv4、IPv6 或 CIDR，最多 64 条，不接受 /0"
        value={value.allowedIps.join("\n")} onChange={(event) => onChange({ ...value, allowedIps: event.target.value.split("\n") })} />
    </label> : <p className={value.mode === "pending" ? "obHint" : "obWarning"}>
      {value.mode === "pending" ? "签发前请确认客户出口 IP，或明确选择不设白名单。" : "任何持有密钥的人都能抢先绑定，请从客户服务器首次验证。"}
    </p>}
    {value.mode === "allowlist" && <p className="obHint">只绑定白名单内首个通过验证的出口 IP。多个出口请分别签发 Key。</p>}
  </div>;
}

export function cleanPolicy(value: Access): Access {
  return { ...value, allowedIps: value.allowedIps.map((ip) => ip.trim()).filter(Boolean) };
}

export function Summary({ spec, catalog, supervisor = false }: { spec: Spec; catalog: Workspace["models"]; supervisor?: boolean }) {
  return <dl className="obSummary">
    <div><dt>客户</dt><dd>{spec.customerName} · {spec.customerRef}</dd></div>
    <div><dt>火山项目</dt><dd>{spec.projectName}</dd></div>
    {supervisor && spec.credentialRef && <div><dt>凭证引用</dt><dd>{spec.credentialRef}</dd></div>}
    {supervisor && spec.volcengineUsername && <div><dt>火山用户名</dt><dd>{spec.volcengineUsername}</dd></div>}
    <div><dt>Key 名称</dt><dd>{spec.keyName}</dd></div>
    <div><dt>到期时间</dt><dd>{spec.expiresAt ? new Date(spec.expiresAt).toLocaleString("zh-CN") : "长期有效"}</dd></div>
    <div className="obWide"><dt>开通模型</dt><dd className="obTags">{spec.models.map((model) => {
      const version = modelVersion(model, catalog);
      return <span key={model}><code>{model}</code>{version && <small>{version}</small>}
        {supervisor && model.startsWith("doubao-seedance-") &&
          <small>{spec.arkEndpoints?.[model] ?? "默认 Model ID"}</small>}
      </span>;
    })}</dd></div>
    <div><dt>各模型推理 QPS</dt><dd>{spec.qps ?? "沿用平台设置"}</dd></div>
    <div><dt>来源 IP</dt><dd>{sourceLabel(spec.access)}</dd></div>
    <div className="obWide"><dt>项目额度</dt><dd>{quotaLabels(spec.quotas)}</dd></div>
  </dl>;
}

const modalities: Record<string, string> = { text: "文本", image: "图片", video: "视频", embedding: "向量", audio: "音频" };

function searchText(value: string) {
  return value.toLowerCase().replace(/[\s._-]+/g, "");
}

export default function OnboardingForm({ adminApi, workspace, initial, txt, onClose, onSubmit, busy }: {
  adminApi: AdminApi; workspace: Workspace; initial: Spec; txt?: TxtInfo; busy: boolean;
  onClose: () => void; onSubmit: (spec: Spec, credentials?: FormData) => void;
}) {
  const [ref, setRef] = useState(initial.credentialRef ?? "");
  const [txtProject, setTxtProject] = useState(initial.projectName);
  const [customerName, setCustomerName] = useState(initial.customerName || null);
  const [keyName, setKeyName] = useState(initial.keyName || null);
  const [models, setModels] = useState(initial.models);
  const [search, setSearch] = useState("");
  const [access, setAccess] = useState(initial.access);
  const [draft, setDraft] = useState(() => quotaDraft(initial.quotas));
  const [preview, setPreview] = useState<Spec>();
  const [checking, setChecking] = useState(false);
  const [problem, setProblem] = useState("");
  const project = txt ? txtProject : workspace.references?.find((item) => item.ref === ref)?.projectName ?? "";
  const defaultName = txt ? project : "";
  // An older import must keep its exact ID unless the operator explicitly changes it.
  const catalog = workspace.models.filter((item) => !item.compatibilityOnly || initial.models.includes(item.model));
  const terms = search.trim().split(/\s+/).map(searchText);
  const choices = catalog.filter((item) => {
    const words = [item.model, item.displayName, modalities[item.modality] ?? "",
      item.releaseDate ? "标准版 " + item.releaseDate : ""].map(searchText);
    return terms.every((term) => words.some((word) => word.includes(term)));
  }).sort((a, b) => Number(Boolean(initial.arkEndpoints?.[b.model])) - Number(Boolean(initial.arkEndpoints?.[a.model])));
  const arkEndpoints = Object.fromEntries(Object.entries(initial.arkEndpoints ?? {}).filter(([alias]) => models.includes(alias)));
  const endpointCount = Object.keys(arkEndpoints).length;
  const maxQps = Math.min(...workspace.models.filter((item) => models.includes(item.model)).map((item) => item.maxQps));
  const quota = quotaPayload(draft);
  const disabled = checking || busy;
  async function validate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled) return;
    if (!models.length) { setProblem("请至少选择一个方舟模型。"); return; }
    if (!quota.valid) { setProblem("请展开项目额度，修正标记的数值。"); return; }
    const fields = new FormData(event.currentTarget);
    const field = (name: string) => String(fields.get(name) ?? "");
    const date = field("expiresAt");
    const spec: Spec = {
      customerName: field("customerName"), customerRef: field("customerRef"), keyName: field("keyName"),
      ...(txt ? {} : { credentialRef: ref }), projectName: project, volcengineUsername: field("volcengineUsername") || null,
      expiresAt: date ? new Date(date).toISOString() : null, models, access: cleanPolicy(access),
      ...(endpointCount ? { arkEndpoints } : {}),
      qps: field("qps") ? Number(field("qps")) : null, quotas: quota.values,
    };
    setProblem("");
    if (txt) {
      const credentials = new FormData();
      for (const name of ["currentPassword", ...txt.missing]) credentials.set(name, field(name));
      event.currentTarget.querySelectorAll<HTMLInputElement>('input[type="password"]').forEach((input) => { input.value = ""; });
      onSubmit(spec, credentials);
      return;
    }
    setChecking(true);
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
      <Summary spec={preview} catalog={catalog} supervisor />
      <div className="obActions">
        <button className="secondary" disabled={busy} onClick={() => setPreview(undefined)}>返回修改</button>
        <button className="primary" disabled={busy} onClick={() => onSubmit(preview)}>{busy ? "正在提交…" : "提交开通单"}</button>
      </div>
    </div>}
    <form hidden={Boolean(preview)} onSubmit={(event) => void validate(event)} autoComplete="off">
      <fieldset disabled={disabled}>
        <section className="obBlock">
          <h3>客户与项目</h3>
          {txt && txt.warnings.length > 0 && <div className="obWarning">
            {txt.warnings.map((warning) => <p key={warning}>{warning}</p>)}
          </div>}
          {txt && !initial.projectName && <p className="obHint">请补填火山项目名，注意大小写。客户名称和业务 Key 名称留空时会自动填入项目名，可修改。</p>}
          <div className="obGrid">
            {txt && <label>火山项目名<input value={txtProject} onChange={(e) => setTxtProject(e.target.value)} readOnly={Boolean(initial.projectName)}
              required maxLength={64} pattern="[A-Za-z0-9._\-]+" placeholder="按火山控制台的项目名填写" /></label>}
            <label>客户名称<input name="customerName" value={customerName ?? defaultName} onChange={(e) => setCustomerName(e.target.value)}
              required maxLength={64} placeholder="用作项目显示名称" /></label>
            <label>客户编号<input name="customerRef" defaultValue={initial.customerRef} required placeholder="C-1001" pattern="C-[A-Z0-9]{2,24}" maxLength={26} /></label>
            {!txt && <label>火山凭证引用<select value={ref} required onChange={(e) => setRef(e.target.value)}>
              <option value="">选择已配置的凭证</option>
              {workspace.references?.map((item) => <option key={item.ref} value={item.ref}>{item.ref} · {item.projectName}</option>)}
            </select></label>}
            {!txt && <label>火山项目名<input value={project} readOnly placeholder="按凭证引用自动匹配" /></label>}
            <label>火山用户名（选填）<input name="volcengineUsername" maxLength={64} defaultValue={initial.volcengineUsername ?? ""} placeholder="仅用于超级管理员核对" /></label>
            <label>业务 Key 名称<input name="keyName" value={keyName ?? defaultName} onChange={(e) => setKeyName(e.target.value)}
              maxLength={100} required placeholder="例如 生产服务" /></label>
          </div>
          {!txt && <p className="obHint">仅使用服务端凭证引用。请勿在名称或文件中填写密码、AK、SK 或方舟密钥。</p>}
        </section>
        <section className="obBlock">
          <div className="obRow">
            <h3>模型权限与限流</h3>
            <span className="obHint">国内方舟 · 共 {catalog.length} 项</span>
          </div>
          {txt && !models.length && <p className="obWarning">请手动选择至少一个已获授权的方舟模型。</p>}
          {txt && initial.arkEndpoints && <p className="obHint" role="status">
            已选 {endpointCount} 个自定义接入点。请核对各接入点在方舟绑定的型号和版本，取消勾选的模型不会开通。
          </p>}
          {catalog.some((item) => item.compatibilityOnly && models.includes(item.model)) &&
            <p className="obWarning">导入文件包含不带日期的兼容 ID。如需固定版本，请取消勾选兼容 ID，再选择带日期的模型。</p>}
          <div className="obSearch"><input type="search" aria-label="搜索方舟模型" placeholder="按名称、标识、版本日期或类型搜索，如 Seedance、视频" value={search} onChange={(e) => setSearch(e.target.value)} />
            <span>已选 {models.length} 项</span></div>
          <div className="obModels">
            {choices.map((item) => <label key={item.model}>
              <input type="checkbox" checked={models.includes(item.model)} onChange={(e) => setModels(e.target.checked ?
                [...models, item.model] : models.filter((name) => name !== item.model))} />
              <span>{item.displayName}{item.releaseDate && <time dateTime={item.releaseDate}>标准版 · {item.releaseDate}</time>}
                <small>{modalities[item.modality]} · {item.model}</small>
                {item.model.startsWith("doubao-seedance-") && <small className="obEndpoint">
                  {initial.arkEndpoints?.[item.model] ?? "默认 Model ID"}
                </small>}</span>
            </label>)}
            {!choices.length && <p>{catalog.length ? "没有匹配的方舟模型" : "暂无已启用的国内方舟模型"}</p>}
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
        {txt && <section className="obBlock">
          <h3><ShieldCheck size={19} />凭证与身份复核</h3>
          <p className="obHint">{txt.missing.length
            ? "请补齐 TXT 缺少的凭证。文件中已有的凭证不会显示。"
            : "TXT 中的火山 AK、SK 和方舟 API Key 已齐全，凭证不会显示。"}</p>
          <div className="obGrid">
            {txt.missing.map((key) => <label key={key}>{credentialLabels[key]}
              <input type="password" name={key} autoComplete="off" required maxLength={4096} minLength={key === "apiKey" ? 8 : 1} />
            </label>)}
            <label>当前超级管理员密码<input type="password" name="currentPassword" autoComplete="current-password" maxLength={128} required /></label>
          </div>
        </section>}
      </fieldset>
      <footer className="obBlock">
        {problem && <p role="alert" className="obWarning">{problem}</p>}
        <div className="obActions">
          <button type="button" className="secondary" disabled={disabled} onClick={onClose}>取消</button>
          <button type="submit" className="primary" disabled={disabled || !project || !catalog.length || Boolean(txt && !models.length)}>
            {txt ? (busy ? "正在校验并提交…" : "校验并提交开通单") : checking ? "正在核对项目…" : "校验并预览"} <ChevronRight size={16} />
          </button>
        </div>
      </footer>
    </form>
  </section>;
}
