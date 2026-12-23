"use client";

import { AlertTriangle, Check, Gauge, LoaderCircle, RefreshCw, ShieldCheck, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import type { AdminApi } from "./admin-api";
import DialogBackdrop from "./dialog-backdrop";
import { getModelIconPath } from "./model-icon-library";

type Project = { name: string; displayName: string };
type ApiKey = { id: string; name: string; keyPrefix: string; projectName: string; status: "active" | "disabled" };
type Operation = "inference" | "query" | "cancel";
type Model = { model: string; displayName: string; modality: string; limits: Record<Operation, { defaultQps: number; maxQps: number }> };
type ProjectModel = { model: string; enabled: boolean };
type Override = { keyId: string; model: string; operation: Operation; qps: number };
type MinuteRule = { projectName: string; keyId: string | null; model: string; rpm: number | null; tpm: number | null };
type RateSettings = { minuteLimits?: MinuteRule[]; volumeLimits?: Record<string, number>; enabled: boolean; overrides: Override[]; models: Model[] };
type MetricPoint = { minute: string; projectName: string; keyId: string; model: string; operation: Operation; allowed: number; localRejected: number; upstreamRejected: number };
type Runtime = { active: number; qps: number; rxBytesPerSecond: number; txBytesPerSecond: number; dbMeanMs: number | null };
type Monitor = { points: MetricPoint[]; complete: boolean; lastFlush?: string | null; error?: string };
const operations: Record<Operation, string> = { inference: "推理", query: "异步查询", cancel: "取消任务" };
const modalities: Record<string, string> = { text: "文本", image: "图片", video: "视频", embedding: "向量", audio: "音频" };
function parseTimestamp(value: string) { return new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : `${value}Z`); }
function formatMinute(value: string) { const date = parseTimestamp(value); return Number.isNaN(date.getTime()) ? "时间未知" : new Intl.DateTimeFormat("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).format(date); }
function ModelIcon({ model }: { model: string }) {
  const icon = getModelIconPath(model);
  // Local model marks are small fixed-size assets.
  // eslint-disable-next-line @next/next/no-img-element
  return icon ? <img src={icon} alt="" /> : <>✦</>;
}

function MinuteEditor({ project, keyId, model, rules, busy, error, save }: {
  project: string; keyId: string; model: Model; rules: MinuteRule[]; busy: boolean;
  error: string; save: (value: MinuteRule) => Promise<void>;
}) {
  const [shared, setShared] = useState(false);
  const rule = (id: string | null) => rules.find((r) => r.projectName === project && r.keyId === id && r.model === model.model);
  const projectRule = rule(null);
  const current = shared ? projectRule : rule(keyId);
  const [draft, setDraft] = useState<{ rpm?: string; tpm?: string }>({});
  const hasTokens = ["text", "embedding"].includes(model.modality);
  const fields: ("rpm" | "tpm")[] = hasTokens ? ["rpm", "tpm"] : ["rpm"];
  const value = (field: "rpm" | "tpm") => draft[field] ?? String(current?.[field] ?? "");
  const invalid = fields.some((field) => {
    const raw = value(field);
    const cap = shared ? null : projectRule?.[field];
    return raw !== "" && (!/^[1-9]\d*$/.test(raw) || !Number.isSafeInteger(Number(raw)) || (cap != null && Number(raw) > cap));
  });
  return <form className="minuteEditor" onSubmit={(event) => {
    event.preventDefault();
    if (!busy && !invalid) void save({ projectName: project, keyId: shared ? null : keyId, model: model.model,
      rpm: Number(value("rpm")) || null, tpm: hasTokens ? Number(value("tpm")) || null : null });
  }}>
    <label>生效范围<select disabled={busy} value={shared ? "project" : "key"} onChange={(e) => {
      setShared(e.target.value === "project"); setDraft({});
    }}><option value="key">当前 Key 的此模型</option><option value="project">项目内所有 Key 共享此模型</option></select></label>
    {fields.map((field) => <label key={field}>{field === "rpm" ? "推理请求数（RPM）" : "Token 数（TPM）"}
      <input inputMode="numeric" value={value(field)} disabled={busy}
        placeholder={shared ? "不限额" : "继承项目"}
        onChange={(e) => setDraft({ ...draft, [field]: e.target.value })} />
    </label>)}
    {!shared && <small>项目模型上限 · RPM {projectRule?.rpm ?? "不限"}{hasTokens && <> · TPM {projectRule?.tpm ?? "不限"}</>}</small>}
    <small>留空取消本级限制。项目和 Key 的总额度仍然生效。</small>
    {hasTokens && <small>先预占输入和声明的输出上限，结束后按用量结算。未声明输出上限时，本分钟可能超额。</small>}
    {(invalid || error) && <div className="rateInlineError" role="alert">{invalid ? "请填写正整数，且不能超过项目模型上限。" : error}</div>}
    <div className="rateDialogActions">
      <button type="button" className="secondary" disabled={busy} onClick={() => setDraft({ rpm: "", tpm: "" })}>清空</button>
      <button type="submit" className="primary" disabled={busy || invalid}>{busy ? "保存中…" : "保存分钟限额"}</button>
    </div>
  </form>;
}

export default function ModelRateLimitsPanel({ projects, apiKeys, adminApi }: { projects: Project[]; apiKeys: ApiKey[]; adminApi: AdminApi }) {
  const [settings, setSettings] = useState<RateSettings | null>(null);
  const [settingsLoading, setSettingsLoading] = useState(true);
  const [settingsError, setSettingsError] = useState("");
  const [projectName, setProjectName] = useState("");
  const [keyId, setKeyId] = useState("");
  const [keySearch, setKeySearch] = useState("");
  const [modelSearch, setModelSearch] = useState("");
  const [modality, setModality] = useState("");
  const [projectData, setProjectData] = useState<{ project: string; models: ProjectModel[]; error?: string } | null>(null);
  const [monitorData, setMonitorData] = useState<{ project: string; key: string; value?: Monitor; error?: string } | null>(null);
  const [runtime, setRuntime] = useState<Runtime | null>();
  const [refresh, setRefresh] = useState(0);
  const [editing, setEditing] = useState<string | null>(null);
  const [minutes, setMinutes] = useState(false);
  const [operation, setOperation] = useState<Operation>("inference");
  const [draft, setDraft] = useState<{ selection: string; value: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      if (!document.hidden) {
        try {
          const data = await adminApi("/api/internal/model-rate/runtime", {
            headers: { "X-Console-Poll": "1" }, signal: controller.signal,
          });
          if (!controller.signal.aborted) setRuntime(typeof data.qps === "number" ? data as unknown as Runtime : null);
        } catch {
          if (!controller.signal.aborted) setRuntime(null);
        }
      }
      if (!controller.signal.aborted) timer = setTimeout(poll, 5000);
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [adminApi, refresh]);

  const activeProject = projects.some((p) => p.name === projectName) ? projectName : projects[0]?.name ?? "";
  const projectKeys = useMemo(() => apiKeys.filter((key) => key.projectName === activeProject), [apiKeys, activeProject]);
  const activeKey = projectKeys.find((key) => key.id === keyId) ?? projectKeys.find((key) => key.status === "active") ?? projectKeys[0];
  const activeKeyId = activeKey?.id;
  const loadSettings = useCallback(async () => {
    setSettingsLoading(true); setSettingsError("");
    try { setSettings(await adminApi("/api/internal/model-rate/settings") as unknown as RateSettings); }
    catch (error) { setSettingsError(error instanceof Error ? error.message : "限流配置加载失败"); }
    finally { setSettingsLoading(false); }
  }, [adminApi]);
  useEffect(() => { const timer = window.setTimeout(() => void loadSettings(), 0); return () => window.clearTimeout(timer); }, [loadSettings, refresh]);
  useEffect(() => {
    if (!activeProject) return;
    let cancelled = false;
    void adminApi(`/api/internal/project/${encodeURIComponent(activeProject)}/models`).then((data) => {
      if (!cancelled) setProjectData({ project: activeProject, models: (data.models ?? []) as ProjectModel[] });
    }).catch((error) => { if (!cancelled) setProjectData({ project: activeProject, models: [], error: error instanceof Error ? error.message : "项目模型加载失败" }); });
    return () => { cancelled = true; };
  }, [activeProject, adminApi, refresh]);
  useEffect(() => {
    if (!activeProject || !activeKeyId) return;
    let cancelled = false;
    const params = new URLSearchParams({ project: activeProject, key: activeKeyId });
    void adminApi(`/api/internal/model-rate/monitor?${params}`).then((data) => {
      if (!cancelled) setMonitorData({ project: activeProject, key: activeKeyId, value: data as unknown as Monitor });
    }).catch((error) => { if (!cancelled) setMonitorData({ project: activeProject, key: activeKeyId, error: error instanceof Error ? error.message : "限流监控加载失败" }); });
    return () => { cancelled = true; };
  }, [activeProject, activeKeyId, adminApi, refresh]);
  useEffect(() => {
    if (!editing || saving) return;
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === "Escape") setEditing(null); };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [editing, saving]);

  const currentProjectData = projectData?.project === activeProject ? projectData : null;
  const currentMonitorData = monitorData?.project === activeProject && monitorData.key === activeKey?.id ? monitorData : null;
  const monitor = currentMonitorData?.value;
  const models = useMemo(() => {
    const enabled = new Set(currentProjectData?.models.filter((model) => model.enabled).map((model) => model.model) ?? []);
    return (settings?.models ?? []).filter((model) => enabled.has(model.model));
  }, [settings, currentProjectData]);
  const visibleModels = models.filter((model) => (!modality || model.modality === modality) && `${model.model} ${model.displayName}`.toLowerCase().includes(modelSearch.trim().toLowerCase()));
  const minuteSummary = (model: string) => {
    const rules = settings?.minuteLimits?.filter((r) => r.model === model && r.projectName === activeProject && (r.keyId === null || r.keyId === activeKeyId)) ?? [];
    return (["rpm", "tpm"] as const).map((metric) => {
      const caps = rules.flatMap((rule) => rule[metric] == null ? [] : [rule[metric]]);
      return caps.length ? Math.min(...caps).toLocaleString("zh-CN") + " " + metric.toUpperCase() : "";
    }).filter(Boolean).join(" · ");
  };
  const selectedModel = models.find((model) => model.model === editing);
  const limit = selectedModel?.limits[operation];
  const override = settings?.overrides.find((item) => item.keyId === activeKey?.id && item.model === editing && item.operation === operation);
  const selection = `${activeKey?.id ?? ""}\u0000${editing ?? ""}\u0000${operation}`;
  const value = draft?.selection === selection ? draft.value : String(override?.qps ?? limit?.defaultQps ?? "");
  const totals = useMemo(() => (monitor?.points ?? []).reduce((total, point) => ({ allowed: total.allowed + point.allowed, rejected: total.rejected + point.localRejected, upstream: total.upstream + point.upstreamRejected }), { allowed: 0, rejected: 0, upstream: 0 }), [monitor]);
  const chart = useMemo(() => {
    const buckets = Array.from({ length: 24 }, () => ({ allowed: 0, rejected: 0, upstream: 0 }));
    const end = monitor?.lastFlush ? parseTimestamp(monitor.lastFlush).getTime() : NaN;
    for (const point of monitor?.points ?? []) {
      const age = Math.floor((end - parseTimestamp(point.minute).getTime()) / 3_600_000);
      if (!Number.isFinite(age) || age < 0 || age >= 24) continue;
      const bucket = buckets[23 - age]; bucket.allowed += point.allowed; bucket.rejected += point.localRejected; bucket.upstream += point.upstreamRejected;
    }
    return { buckets, max: Math.max(1, ...buckets.map((item) => item.allowed + item.rejected + item.upstream)) };
  }, [monitor]);
  const recent = [...(monitor?.points ?? [])].filter((point) => point.localRejected || point.upstreamRejected).sort((a, b) => b.minute.localeCompare(a.minute)).slice(0, 4);

  async function toggleEnabled() {
    if (!settings) return;
    setSaving(true); setSaveError("");
    try { const result = await adminApi("/api/internal/model-rate/settings", { method: "PUT", body: JSON.stringify({ enabled: !settings.enabled }) }); setSettings({ ...settings, enabled: result.enabled === true }); }
    catch (error) { setSaveError(error instanceof Error ? error.message : "限流开关保存失败"); }
    finally { setSaving(false); }
  }
  async function saveOverride(qps: number | null) {
    if (!selectedModel || !activeKey) return;
    setSaving(true); setSaveError("");
    try {
      await adminApi("/api/internal/model-rate/override", { method: "PUT", body: JSON.stringify({ keyId: activeKey.id, model: selectedModel.model, operation, qps }) });
      await loadSettings(); setDraft(null); setEditing(null); setMessage("限流配置已保存");
    } catch (error) { setSaveError(error instanceof Error ? error.message : "模型限流值保存失败"); }
    finally { setSaving(false); }
  }
  function chooseProject(name: string) { setProjectName(name); setKeyId(""); setKeySearch(""); setModelSearch(""); setModality(""); setEditing(null); setMessage(""); }
  function chooseKey(id: string) { setKeyId(id); setEditing(null); setMessage(""); }

  return <main className="content modelRateConsole rateWorkspace">
    <section className="pageIntro"><div><h2>模型限流</h2><p>选择项目与 Key，直接查看和调整模型速率。</p></div><button type="button" className="secondary" onClick={() => setRefresh((n) => n + 1)} disabled={settingsLoading} aria-label="刷新模型限流数据"><RefreshCw size={15} />刷新</button></section>
    {settingsError && <div className="rateError" role="alert"><AlertTriangle size={16} />{settingsError}<button type="button" className="secondary" onClick={() => void loadSettings()}>重试</button></div>}
    {settingsLoading && !settings && <div className="emptyRow" role="status"><LoaderCircle size={16} className="spin" />正在加载限流配置…</div>}
    {settings && <>
      <section className="panel relayIntro rateProjectIntro"><div className="relayIntroCopy"><span><Gauge size={22} /></span><div><h3>模型请求保护</h3><p>按项目选择业务 Key，管理模型速率并查看请求情况。</p></div></div><label><span>当前客户项目</span><select value={activeProject} onChange={(event) => chooseProject(event.target.value)}>{!projects.length && <option value="">暂无客户项目</option>}{projects.map((project) => <option key={project.name} value={project.name}>{project.displayName}  /  {project.name}</option>)}</select></label></section>
      <section className="panel rateGlobal" aria-label="全平台实时负载">
        <div><b>全平台实时负载</b>
          {runtime ? <small>当前并发 {runtime.active} · 近 5 秒 {runtime.qps} QPS · 接收 {(runtime.rxBytesPerSecond / 1e6).toFixed(2)} MB/s · 发送 {(runtime.txBytesPerSecond / 1e6).toFixed(2)} MB/s · 数据库平均耗时 {runtime.dbMeanMs == null ? "—" : runtime.dbMeanMs + " ms"}</small>
            : <small role="status">{runtime === null ? "负载数据暂不可用，5 秒后重试" : "正在读取负载…"}</small>}
        </div>
      </section>
      <section className="panel rateGlobal"><div><b>全局模型限流</b><small>关闭后所有项目的模型请求不再受本地 QPS 限制。</small></div><button type="button" role="switch" className={`rateToggle ${settings.enabled ? "enabled" : ""}`} aria-label="模型限流总开关" aria-checked={settings.enabled} disabled={saving} onClick={() => void toggleEnabled()}><span className="rateToggleTrack" aria-hidden="true"><span /></span><span>{saving ? "保存中…" : settings.enabled ? "已开启" : "已关闭"}</span></button></section>
      {saveError && !editing && <div className="rateError" role="alert">{saveError}</div>}{message && <div className="successBanner"><Check size={16} />{message}</div>}
      {!projects.length ? <div className="panel emptyRow">暂无项目，请先创建项目。</div> : <section className="panel rateWorkspaceBody">
        <section className="rateKeyPane" aria-labelledby="rate-keys-heading"><div className="rateKeyHeading"><div><h3 id="rate-keys-heading">项目 API Keys</h3><small>{projectKeys.length} 个</small></div><input type="search" placeholder="搜索 Key" aria-label="搜索当前项目的 Key" value={keySearch} onChange={(event) => setKeySearch(event.target.value)} /></div><div className="rateKeyList">{projectKeys.filter((key) => `${key.name} ${key.keyPrefix}`.toLowerCase().includes(keySearch.trim().toLowerCase())).map((key) => <button type="button" className={key.id === activeKey?.id ? "active" : ""} aria-pressed={key.id === activeKey?.id} onClick={() => chooseKey(key.id)} key={key.id}><b>{key.name}</b><span>{key.status === "active" ? "有效" : "已停用"}</span><small>{key.keyPrefix}</small></button>)}</div>{!projectKeys.length && <p className="emptyRow">此项目暂无 API Key。</p>}{!!projectKeys.length && !projectKeys.some((key) => `${key.name} ${key.keyPrefix}`.toLowerCase().includes(keySearch.trim().toLowerCase())) && <p className="emptyRow">没有匹配的 Key。</p>}</section>
        <div className="rateKeyContent">{!activeKey ? <div className="emptyRow">选择包含 Key 的项目后查看限流配置。</div> : <>
          <div className="rateKeyTitle"><div><h3>{activeKey.name}</h3><p>{projects.find((project) => project.name === activeProject)?.displayName} / {activeKey.keyPrefix}</p></div><span>{activeKey.status === "active" ? "有效" : "已停用"}</span></div>
          {settings.volumeLimits?.[activeKey.id] && <div className="rateWarning">
            此 Key 在 10 分钟内成功调用文本接口达到 {settings.volumeLimits[activeKey.id].toLocaleString("zh-CN")} 次会触发风控预警，持续触发可能暂停调用。调整 QPS 不会同步改变此阈值。
          </div>}
          {currentMonitorData?.error && <div className="rateError" role="alert">{currentMonitorData.error}<button type="button" className="secondary" onClick={() => setRefresh((n) => n + 1)}>重试</button></div>}
          {monitor?.error && <div className="rateError" role="alert">监控暂时不可用，模型请求仍可正常处理。</div>}
          {monitor?.complete === false && <div className="rateWarning" role="status">监控存在采集缺口；缺失期间的统计无法恢复。</div>}
          <div className="rateKeyMetrics">{[["24 小时放行", totals.allowed], ["本地拒绝", totals.rejected], ["上游 429", totals.upstream]].map(([label, count]) => <div key={label}><span>{label}</span><b>{!currentMonitorData || currentMonitorData.error || monitor?.error ? "—" : Number(count).toLocaleString("zh-CN")}</b></div>)}<small>{monitor?.lastFlush ? `最后刷新 ${formatMinute(monitor.lastFlush)}` : "仅统计当前 Key"}</small></div>
          <div className="rateModelHeading"><h3>模型速率</h3><div className="rateModelFilters"><button type="button" className={!modality ? "active" : ""} aria-pressed={!modality} onClick={() => setModality("")}>全部</button>{Object.entries(modalities).filter(([id]) => models.some((model) => model.modality === id)).map(([id, label]) => <button type="button" className={modality === id ? "active" : ""} aria-pressed={modality === id} onClick={() => setModality(id)} key={id}>{label}</button>)}<input type="search" placeholder="搜索模型" aria-label="搜索模型" value={modelSearch} onChange={(event) => setModelSearch(event.target.value)} /></div></div>
          {!currentProjectData ? <div className="emptyRow" role="status">正在加载项目模型…</div> : currentProjectData.error ? <div className="rateError" role="alert">{currentProjectData.error}<button type="button" className="secondary" onClick={() => setRefresh((n) => n + 1)}>重试</button></div> : <div className="rateModelList"><div className="rateModelRow rateModelHeader"><span>模型</span><span>推理速率</span><span>配置来源</span><span /></div>{visibleModels.map((model) => { const minutesLabel = minuteSummary(model.model); const custom = settings.overrides.find((item) => item.keyId === activeKey.id && item.model === model.model && item.operation === "inference"); return <div className="rateModelRow" key={model.model}><div className="rateModelIdentity"><span className="rateModelIcon"><ModelIcon model={model.model} /></span><div><b>{model.displayName}</b><small>{model.model}</small>{minutesLabel && <small title={minutesLabel}>{minutesLabel}</small>}</div></div><span className="rateQps">{custom?.qps ?? model.limits.inference.defaultQps} <small>QPS</small></span><span className="rateModelSource">{custom || minutesLabel ? "自定义" : "系统默认"}</span><button type="button" className="secondary" onClick={() => { setEditing(model.model); setMinutes(false); setOperation("inference"); setDraft(null); setSaveError(""); }} aria-label={`调整${model.displayName}限流`}>调整</button></div>; })}{!visibleModels.length && <div className="emptyRow">{models.length ? "没有符合条件的模型。" : "该项目尚未启用模型，请先在项目模型中配置。"}</div>}</div>}
          <div className="rateMonitorGrid"><section className="rateTrend"><div className="rateTrendHeading"><h3>请求趋势</h3><small>当前 Key  /  最近 24 小时</small></div>{!currentMonitorData ? <div className="emptyRow" role="status">正在加载监控数据…</div> : monitor && !monitor.error && <><div className="rateChart" role="img" aria-label="最近24小时模型请求趋势，每柱一小时">{chart.buckets.map((bucket, index) => { const total = bucket.allowed + bucket.rejected + bucket.upstream; return <div className="rateChartColumn" key={index} title={`${23 - index} 小时前：放行 ${bucket.allowed}，本地拒绝 ${bucket.rejected}，上游429 ${bucket.upstream}`}><div className="rateChartTrack"><i style={{ height: `${Math.max(total ? 4 : 0, total / chart.max * 100)}%` }}><b style={{ height: `${total ? bucket.allowed / total * 100 : 0}%` }} /><em style={{ height: `${total ? bucket.rejected / total * 100 : 0}%` }} /><small style={{ height: `${total ? bucket.upstream / total * 100 : 0}%` }} /></i></div><small>{index % 4 === 0 ? `${23 - index}h` : ""}</small></div>; })}</div><div className="rateLegend"><span><i className="allowed" />已放行</span><span><i className="rejected" />本地限流</span><span><i className="upstream" />上游 429</span></div>{!monitor.points.length && <p className="emptyRow">最近 24 小时暂无模型请求数据。</p>}</>}</section><section className="rateRecent"><h3>最近拦截</h3>{!currentMonitorData ? <p>正在加载…</p> : currentMonitorData.error || monitor?.error ? <p>监控暂不可用</p> : recent.length ? recent.map((point, index) => <p key={`${point.minute}:${point.model}:${point.operation}:${index}`}><b>{point.model}</b><br />{formatMinute(point.minute)}  /  {operations[point.operation]}<br /><span>{point.localRejected ? `本地拒绝 ${point.localRejected}` : ""}{point.localRejected && point.upstreamRejected ? "  /  " : ""}{point.upstreamRejected ? `上游 429 ${point.upstreamRejected}` : ""}</span></p>) : <p>最近 24 小时暂无拦截。</p>}</section></div>
        </>}</div></section>}
      <p className="rateScopeNote"><ShieldCheck size={14} />QPS 重启后从满桶开始。RPM 和 TPM 按自然分钟重置，独立于 QPS 开关。点击「调整」查看分钟限额。</p>
    </>}
    {selectedModel && activeKey && limit && <DialogBackdrop><section className="rateDialog" role="dialog" aria-modal="true" aria-labelledby="rate-dialog-title"><div className="rateDialogHead"><div><h3 id="rate-dialog-title">{selectedModel.displayName}</h3><p>{projects.find((project) => project.name === activeProject)?.displayName} / {activeKey.name}</p></div><button type="button" className="iconButton" aria-label="关闭" disabled={saving} onClick={() => setEditing(null)}><X size={18} /></button></div><div className="rateOperationTabs">{(Object.keys(operations) as Operation[]).map((item) => <button type="button" key={item} className={!minutes && operation === item ? "active" : ""} aria-pressed={!minutes && operation === item} onClick={() => { setMinutes(false); setOperation(item); setDraft(null); setSaveError(""); }}>{operations[item]}</button>)}
        <button type="button" disabled={saving} className={minutes ? "active" : ""} aria-pressed={minutes} onClick={() => { setMinutes(true); setSaveError(""); }}>分钟限额</button>
      </div>
      {minutes ? <MinuteEditor key={activeKey.id + selectedModel.model} model={selectedModel} project={activeProject} keyId={activeKey.id}
        rules={settings?.minuteLimits ?? []} busy={saving} error={saveError}
        save={async (rule) => {
          setSaving(true); setSaveError("");
          try {
            await adminApi("/api/internal/model-rate/minutes", { method: "PUT", body: JSON.stringify(rule) });
            await loadSettings(); setEditing(null); setMessage("分钟限额已保存");
          } catch (error) { setSaveError(error instanceof Error ? error.message : "分钟限额保存失败"); }
          finally { setSaving(false); }
        }} /> : <><label className="rateDialogValue">允许请求数（QPS）<input aria-label="允许请求数（QPS）" type="number" min={1} max={limit.maxQps} step={1} value={value} onChange={(event) => setDraft({ selection, value: event.target.value })} /></label><input type="range" aria-label="调整每秒请求数" min={1} max={limit.maxQps} value={/^\d+$/.test(value) ? Math.min(limit.maxQps, Math.max(1, Number(value))) : 1} onChange={(event) => setDraft({ selection, value: event.target.value })} /><div className="rateDialogBounds"><span>每秒 1 次</span><span>硬上限 {limit.maxQps} 次/秒</span></div><p className="rateDialogHint">系统默认 {limit.defaultQps} QPS  /  只影响当前 Key</p>{saveError && <div className="rateInlineError" role="alert">{saveError}</div>}<div className="rateDialogActions"><button type="button" className="secondary" disabled={saving || !override} onClick={() => void saveOverride(null)}>恢复默认</button><button type="button" className="primary" disabled={saving || !/^\d+$/.test(value) || Number(value) < 1 || Number(value) > limit.maxQps} onClick={() => void saveOverride(Number(value))}>{saving ? "保存中…" : "保存调整"}</button></div></>}</section></DialogBackdrop>}
  </main>;
}
