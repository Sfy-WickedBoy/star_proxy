"use client";

import { BookOpen, Check, Copy, Eye, RefreshCw, Search, Settings2, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import type { AdminApi } from "./admin-api";
import { CLIENT_DOCS_URL } from "./client-docs-manifest";
import DialogBackdrop from "./dialog-backdrop";
import { manufacturerLabels } from "./model-manufacturer";
import { ModelPriceRules, type ModelRate } from "./model-price-table";
import { loadGuides, type ModelGuide } from "./project-model-guide";
import {
  channelBlocker, channelCapabilitySummary, channelLimits, modalityLabel, providerLabel, regionLabel, supportedProviders,
  type ApiKey, type Capabilities, type CatalogModel, type ModelAvailability, type ProjectModel,
} from "./project-models";

type DialogProps = { projectName: string; adminApi: AdminApi; onClose: () => void };

function ModelDialog({ title, onClose, children, footer }: {
  title: string; onClose: () => void; children: ReactNode; footer?: ReactNode;
}) {
  return <DialogBackdrop>
    <section className="modal projectModelDialog" role="dialog" aria-modal="true" aria-labelledby="project-model-title">
      <header>
        <h2 id="project-model-title">{title}</h2>
        <button type="button" aria-label="关闭" onClick={onClose}><X size={21} /></button>
      </header>
      <div className="projectDialogBody">{children}</div>
      {footer && <footer>{footer}</footer>}
    </section>
  </DialogBackdrop>;
}

function CopyText({ value, label }: { value: string; label: string }) {
  const [state, setState] = useState<"copied" | "failed" | null>(null);
  useEffect(() => {
    if (!state) return;
    const timer = window.setTimeout(() => setState(null), 2200);
    return () => window.clearTimeout(timer);
  }, [state]);
  return <button type="button" className="projectCopy" aria-label={label} title={label} onClick={async () => {
    try { await navigator.clipboard.writeText(value); setState("copied"); }
    catch { setState("failed"); }
  }}>
    {state === "copied" ? <Check size={16} /> : <Copy size={16} />}
    <span aria-live="polite">{state === "failed" ? "请手动复制" : state ? "已复制" : "复制"}</span>
  </button>;
}

export function ChannelGuidance({ availability, projectName }: {
  availability: ModelAvailability; projectName: string;
}) {
  if (!availability.reason || !projectName) return null;
  return <div className="projectChannelGuidance" role="note">
    <b>{availability.reason}</b>
    <span>{availability.available.length
      ? "请选择其他可用渠道。"
      : `请联系超级管理员，在「供应商渠道」中为项目「${projectName}」配置并启用以下任一渠道，确认凭证和地域有效后刷新。`}</span>
    <strong>{availability.providerNames}</strong>
  </div>;
}

function PriceSection({ adminApi, modelId }: { adminApi: AdminApi; modelId: string }) {
  const [state, setState] = useState<{ month: string; rate?: ModelRate } | { error: string }>();
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let cancelled = false;
    adminApi("/api/internal/billing/rates").then(({ rates, month }) => {
      if (!Array.isArray(rates)) throw new Error("价格数据暂不可用");
      if (!cancelled) setState({ month: String(month ?? ""), rate: rates.find((item: ModelRate) => item.model === modelId) });
    }).catch((error) => {
      if (!cancelled) setState({ error: error instanceof Error ? error.message : "模型价格加载失败" });
    });
    return () => { cancelled = true; };
  }, [adminApi, modelId, revision]);

  return <section aria-label="模型价格" className="projectDetailSection">
    <h3>模型价格 <small>{state && "month" in state && state.month} 人民币税前基础价</small></h3>
    {!state ? <p role="status">正在加载价格…</p> : "error" in state
      ? <div role="alert">{state.error} <button className="secondary" type="button"
          onClick={() => { setState(undefined); setRevision((value) => value + 1); }}>重试价格</button></div>
      : state.rate ? <ModelPriceRules rate={state.rate} />
      : <p>暂无该模型的价目记录，未配置价格不代表免费。</p>}
  </section>;
}

function GuideContent({ guide, view }: { guide: ModelGuide; view: string }) {
  if (view === "parameters") {
    return <section className="projectDetailSection" aria-label="参数限制">
      {guide.parameters.length ? <table className="projectModelParams">
        <thead><tr><th>参数</th><th>必填</th><th>类型与限制</th></tr></thead>
        <tbody>{guide.parameters.map(([name, required, description], index) => (
          <tr key={index}><td><code>{name}</code></td><td>{required}</td><td>{description}</td></tr>
        ))}</tbody>
      </table> : <p>{guide.parameterNote || "请在完整接口文档中查看该渠道的参数要求。"}</p>}
    </section>;
  }
  return <section className="projectDetailSection" aria-label="调用示例">
    {guide.example ? <>
      <h3>cURL 示例 <CopyText key={guide.anchor} value={guide.example} label="复制调用示例" /></h3>
      <p>将 API_KEY 设为业务 Key，将 BASE_URL 设为服务地址。请替换示例中的媒体地址和幂等键，复制示例不会发起请求。</p>
      <pre><code>{guide.example}</code></pre>
    </> : <p>请打开完整接口文档查看示例。</p>}
  </section>;
}

export function ModelDetails({ model, availability, catalog, adminApi, projectName, onClose, onConfigure }: DialogProps & {
  model: ProjectModel; availability: ModelAvailability; catalog?: CatalogModel; onConfigure: () => void;
}) {
  const providers = supportedProviders(model);
  const [provider, setProvider] = useState(() =>
    availability.available.find((channel) => model.channels?.some((item) => item.channelId === channel.id))?.provider
    ?? availability.available[0]?.provider ?? model.provider);
  const [view, setView] = useState("overview");
  const [guides, setGuides] = useState<Map<string, ModelGuide>>();
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let cancelled = false;
    loadGuides().then((data) => { if (!cancelled) setGuides(data); })
      .catch(() => { if (!cancelled) setFailed(true); });
    return () => { cancelled = true; };
  }, [retry]);
  const guide = guides?.get(`${model.model}/${provider}`);
  const capabilities = model.channelCapabilities?.[provider] ?? (provider === model.provider ? catalog?.capabilities : undefined);
  const manufacturer = model.manufacturer || model.provider;
  const regions = model.channelRegions?.[provider];
  const limits = channelLimits(capabilities, model.modality);
  const docsHref = guide ? `${CLIENT_DOCS_URL}#${encodeURIComponent(guide.anchor)}` : `${CLIENT_DOCS_URL}#models`;
  return <ModelDialog title={`模型详情 · ${model.displayName}`} onClose={onClose} footer={<>
    <a href={docsHref} target="_blank" rel="noopener noreferrer"><BookOpen size={17} />完整接口文档</a>
    <button type="button" className="primary" disabled={!projectName} onClick={onConfigure}>
      <Settings2 size={17} />配置渠道
    </button>
  </>}>
    <div className="projectDetailIdentity">
      <div><code>{model.model}</code><CopyText value={model.model} label="复制模型 ID" /></div>
      <span>{manufacturerLabels[manufacturer] ?? manufacturer} · {modalityLabel[model.modality]} · {projectName ? model.enabled ? "已启用" : "未启用" : "只读目录"}</span>
    </div>
    <section className="projectDetailSection" aria-label="支持渠道">
      <h3>支持渠道</h3>
      <div className="projectProviderChoices" role="group" aria-label="切换渠道说明">
        {providers.map((name) => {
          const count = availability.available.filter((channel) => channel.provider === name).length;
          return <button type="button" key={name} aria-pressed={provider === name} onClick={() => setProvider(name)}>
            {providerLabel[name] ?? name}{projectName && <small>{count ? `${count} 个可选` : "暂无可用"}</small>}
          </button>;
        })}
      </div>
      {guide?.summary && <p>{guide.summary}</p>}
      {guide?.endpoint && <code className="projectEndpoint">POST {guide.endpoint}</code>}
      {regions && <p>支持地域 {regions.map(regionLabel).join("、")}</p>}
      {limits.length > 0 && <p>{limits.join(" · ")}</p>}
    </section>
    <div className="projectDetailTabs" role="group" aria-label="详情内容">
      {Object.entries({ overview: "能力与价格", parameters: "参数限制", example: "调用示例" }).map(([value, label]) =>
        <button type="button" key={value} aria-pressed={view === value} onClick={() => setView(value)}>{label}</button>)}
    </div>
    <div hidden={view !== "overview"}>
      <section className="projectDetailSection" aria-label="模型能力">
        <h3>模型能力</h3>
        <p>{channelCapabilitySummary(capabilities)}</p>
        <ChannelGuidance availability={availability} projectName={projectName} />
        {availability.matching.filter((item) => item.provider === provider).map((channel) =>
          <div key={channel.id} className="projectDetailChannel">
            <b>{channel.name}</b>
            <span>{channelBlocker(channel, model) || (model.channels?.some((item) => item.channelId === channel.id) ? "已绑定" : "可选")}</span>
          </div>)}
      </section>
      <PriceSection adminApi={adminApi} modelId={model.model} />
    </div>
    {view !== "overview" && (failed
      ? <div role="alert">接入文档加载失败。<button type="button" className="secondary"
          onClick={() => { setFailed(false); setRetry((value) => value + 1); }}>重试文档</button></div>
      : !guides ? <p role="status">正在加载接入文档…</p>
      : !guide ? <p>当前渠道暂无单独的接入说明，请查看完整接口文档。</p>
      : <GuideContent guide={guide} view={view} />)}
  </ModelDialog>;
}

type CustomerModel = {
  id: string;
  display_name: string;
  manufacturer?: string | null;
  modality: string;
  capabilities: Capabilities;
};

function PreviewList({ adminApi, projectName, keyId, search }: Pick<DialogProps, "adminApi" | "projectName"> & {
  keyId: string; search: string;
}) {
  const [models, setModels] = useState<CustomerModel[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    let cancelled = false;
    const query = keyId ? "?" + new URLSearchParams({ keyId }) : "";
    adminApi(`/api/internal/project/${encodeURIComponent(projectName)}/models/preview${query}`).then((data) => {
      if (data.projectName !== projectName || !Array.isArray(data.models)) throw new Error("客户模型列表数据异常，请刷新重试。");
      if (!cancelled) setModels(data.models as CustomerModel[]);
    }).catch((caught) => {
      if (!cancelled) setError(caught instanceof Error ? caught.message : "客户模型列表加载失败");
    });
    return () => { cancelled = true; };
  }, [adminApi, keyId, projectName]);

  if (error) return <div role="alert" className="formError">{error}</div>;
  if (!models) return <p role="status">正在读取客户可见模型…</p>;
  if (!models.length) return <div className="projectPreviewEmpty" role="status">
    <Eye size={24} /><b>当前范围暂无可用模型</b>
    <span>请核对项目模型是否已启用、已绑定渠道和凭证是否有效，以及平台计量是否就绪。</span>
  </div>;

  const filtered = models.filter((model) => [
    model.id, model.display_name, model.manufacturer, manufacturerLabels[model.manufacturer ?? ""],
    modalityLabel[model.modality], channelCapabilitySummary(model.capabilities),
  ].join(" ").toLowerCase().includes(search.trim().toLowerCase()));

  return <section className="projectDetailSection" aria-label="客户可用模型">
    <h3 aria-live="polite">可用模型 {filtered.length} / {models.length}</h3>
    {filtered.map((model) => <article key={model.id} className="projectPreviewRow">
      <div>
        <div>
          <b>{model.display_name}</b>
          <span>{model.manufacturer && `${manufacturerLabels[model.manufacturer] ?? model.manufacturer} · `}{modalityLabel[model.modality] ?? model.modality}</span>
        </div>
        <code>{model.id}</code>
        <p>{channelCapabilitySummary(model.capabilities)}</p>
      </div>
      <CopyText value={model.id} label={`复制 ${model.id} 模型 ID`} />
    </article>)}
    {!filtered.length && <p role="status">没有符合搜索条件的可用模型。</p>}
  </section>;
}

export function CustomerModelPreview({ projectName, projectKeys, adminApi, onClose }: DialogProps & { projectKeys: ApiKey[] }) {
  const [keyId, setKeyId] = useState("");
  const [search, setSearch] = useState("");
  const [revision, setRevision] = useState(0);
  // Use a stable time while the dialog is open. The server also checks expiry on every request.
  const [openedAt] = useState(() => Date.now());
  const active = projectKeys.filter((item) => item.status === "active" && item.projectName === projectName
    && (!item.effectiveExpiresAt || Date.parse(item.effectiveExpiresAt) > openedAt));
  const unavailable = !!keyId && !active.some((item) => item.id === keyId);
  return <ModelDialog title="客户视角预览" onClose={onClose}>
    <p>项目「{projectName}」的客户通过 <code>GET /v1/models</code> 查看可用模型，将模型 ID 填入请求的 <code>model</code> 字段。系统按请求能力和渠道权重选择渠道。</p>
    <p>{active.length || keyId ? "选择业务 Key 可以核对该客户实际可见的模型。" : "列表中没有可选的业务 Key，当前按项目默认渠道预览。"}
    </p>
    <div className="projectPreviewControls">
      <label>预览范围
        <select value={keyId} disabled={!active.length && !keyId} onChange={(event) => setKeyId(event.target.value)}>
          <option value="">项目默认渠道</option>
          {unavailable && <option value={keyId} disabled>已选 Key 不可用</option>}
          {active.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.keyPrefix}</option>)}
        </select>
      </label>
      <label className="projectPreviewSearch">
        <Search size={17} /><input type="search" aria-label="搜索客户可用模型" placeholder="搜索模型、厂商或能力"
          value={search} onChange={(event) => setSearch(event.target.value)} />
      </label>
      <button type="button" className="secondary" disabled={unavailable} onClick={() => setRevision((value) => value + 1)}>
        <RefreshCw size={16} />刷新预览
      </button>
    </div>
    <small>只读预览，不发起推理。实际调用还受网络、额度、渠道健康和实时容量限制。</small>
    {unavailable ? <p role="alert">所选业务 Key 已不可用，请重新选择预览范围。</p>
      : <PreviewList key={`${keyId}:${revision}`} adminApi={adminApi} projectName={projectName} keyId={keyId} search={search} />}
  </ModelDialog>;
}
