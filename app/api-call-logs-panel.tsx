"use client";

import {
  Braces,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Clock3,
  Copy,
  Download,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type { AdminApi } from "./admin-api";

export type LogScope = {
  projectName: string;
  apiKeyId: string;
  incident?: { id: number; keyName: string; prefix: string; requestId?: string };
};
type Project = { name: string; displayName: string };
type ApiKey = { id: string; name: string; keyPrefix: string; projectName: string };

type CallLog = {
  id: number;
  requestId: string;
  apiKeyId: string;
  apiKeyName: string;
  apiKeyPrefix: string;
  keyGeneration?: number;
  inputTokens?: number | null;
  outputTokens?: number | null;
  totalTokens?: number | null;
  videoSeconds?: number | null;
  subject?: string;
  projectName: string;
  method: string;
  path: string;
  routeTemplate: string;
  action: string;
  modelAlias?: string | null;
  requestParams: Record<string, unknown> & {
    arkVideoSource?: { kind: keyof typeof videoSourceLabels; fingerprint: string };
    videoTaskReplay?: boolean;
    videoTaskId?: string;
  };
  statusCode: number;
  success: boolean;
  responseSummary: Record<string, unknown>;
  errorCode?: string | null;
  errorMessage?: string | null;
  durationMs: number;
  responseBytes: number;
  sourceIp?: string | null;
  userAgent?: string | null;
  isModelCall: boolean;
  createdAt: string;
};

const PAGE_SIZE = 50;
const videoSourceLabels = { ip: "白名单出口 IP", end_user: "终端用户", account: "个人账号", customer: "客户业务组", key: "单把 Key" };
const defaultFilters = { search: "", model: "", success: "", hours: "" };

function RequestId({ value }: { value: string }) {
  const [message, setMessage] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setMessage("已复制");
    } catch {
      setMessage("请手动复制");
    }
  }

  return <div className="callLogId">
    <b>请求 ID</b><code>{value}</code>
    <button type="button" className="consoleDrillLink" onClick={() => void copy()}><Copy size={16} />{message || "复制请求 ID"}</button>
  </div>;
}

function formatTime(value: string) {
  const normalized = value.endsWith("Z") ? value : `${value}Z`;
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(new Date(normalized));
}

function formatBytes(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KiB`;
  return `${(value / 1024 / 1024).toFixed(1)} MiB`;
}

function pretty(value: Record<string, unknown>) {
  return JSON.stringify(value, null, 2);
}

type VideoTrace = {
  taskId: string; keyId: string; keyName: string; projectName: string; createdAt: number; model: string;
  kind: keyof typeof videoSourceLabels | null; fingerprint: string | null; sourceIp: string | null; ipLabel: string | null; customerRef: string | null;
};

function VideoAttribution({ adminApi, apiKeys, onLogs }: {
  adminApi: AdminApi; apiKeys: ApiKey[]; onLogs: (task: VideoTrace) => void;
}) {
  const [value, setValue] = useState("");
  const [result, setResult] = useState<{ items: VideoTrace[]; hasMore: boolean }>();
  const [problem, setProblem] = useState("");
  const [loading, setLoading] = useState(false);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  async function search() {
    if (loading) return;
    setProblem("");
    setResult(undefined);
    const input = value.trim();
    if (!/^((?:vid|req)_[a-f0-9]{32}|av_[a-f0-9]{16}|[a-f0-9]{64})$/.test(input)) {
      setProblem("请输入完整的视频任务 ID、请求 ID、来源指纹或上游的 64 位标识。不要输入业务 Key。");
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true);
    try {
      const data = await adminApi("/api/internal/video-attribution", {
        method: "POST", body: JSON.stringify({ value: input }), signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      if (!Array.isArray(data.items)) throw new Error("返回的任务信息不完整，请重新查询。");
      setResult({ items: data.items, hasMore: Boolean(data.hasMore) });
      if (input.length === 64) setValue("");
    } catch (error) {
      if (!controller.signal.aborted) setProblem(error instanceof Error ? error.message : "查询视频归属失败");
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return <section className="videoTrace" aria-label="跨项目追溯视频来源">
    <form onSubmit={(event) => { event.preventDefault(); void search(); }}>
      <label htmlFor="video-lookup">视频归属查询</label>
      <input id="video-lookup" disabled={loading} placeholder="任务 ID、请求 ID、来源指纹或上游标识" autoComplete="off"
        spellCheck={false} type="search" value={value} onChange={(event) => {
          setValue(event.target.value); setProblem(""); setResult(undefined);
        }} />
      <button type="submit" className="primary" disabled={loading || !value.trim()}>{loading ? "查询中…" : "查询归属"}</button>
    </form>
    <p>可用 vid_ 任务 ID、近 30 天的 req_ 创建请求 ID、av_ 指纹或上游 64 位标识。多人共用出口时，IP 只能定位到该出口。</p>
    {problem && <div role="alert">{problem}</div>}
    {result && <div role="status">
      {!result.items.length && <p>没有匹配的任务。未创建任务的请求请在下方筛选日志，历史任务请用任务 ID 查询。</p>}
      {result.hasMore && <p>仅显示最近 20 条。可用具体的任务 ID 精确查询。</p>}
      <ul>{result.items.map((task) => <li key={task.taskId}>
        <div>
          <b>{task.sourceIp ? "提交 IP · " + task.sourceIp : "无 IP 绑定记录"}</b>
          {task.ipLabel && <span>提交时的出口编号 · {task.ipLabel}</span>}
          <span>{task.projectName} / {task.keyName}{task.customerRef && " / " + task.customerRef}</span>
          <span>{new Date(task.createdAt * 1000).toLocaleString("zh-CN")} · {task.model}</span>
        </div>
        <div>
          <code>{task.taskId}</code>
          <span>{task.kind ? videoSourceLabels[task.kind] : "无来源记录"} {task.fingerprint}</span>
        </div>
        {apiKeys.some((key) => key.id === task.keyId && key.projectName === task.projectName) &&
          <button type="button" className="consoleDrillLink" onClick={() => onLogs(task)}>查看创建日志</button>}
      </li>)}</ul>
    </div>}
  </section>;
}

export default function ApiCallLogsPanel({
  projects,
  apiKeys,
  adminApi,
  initialScope,
  onReturn,
}: {
  initialScope?: LogScope;
  onReturn?: () => void;
  projects: Project[];
  apiKeys: ApiKey[];
  adminApi: AdminApi;
}) {
  const [project, setProjectName] = useState(initialScope?.projectName ?? "");
  const [keyId, setApiKeyId] = useState(initialScope?.apiKeyId ?? "");
  const incident = initialScope?.incident;
  const projectName = projects.some((item) => item.name === project) || (incident && project === initialScope?.projectName) ? project : "";
  const pending = useRef<AbortController | null>(null);
  const [showFilters, setShowFilters] = useState(Boolean(incident?.requestId));
  const [filters, setFilters] = useState({ ...defaultFilters, search: incident?.requestId ?? "" });
  // These filters are sent as a GET query. Keep keys and full upstream IDs out of URLs.
  const privateFilter = [filters.search, filters.model].some((text) => /vap_live_|[0-9a-f]{64}/i.test(text));
  const filtered = Boolean(filters.search || filters.model || filters.success || filters.hours);
  const [items, setItems] = useState<CallLog[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [expanded, setExpanded] = useState<number | null>(null);
  const expandedRef = useRef<number | null>(null);
  const [loading, setLoading] = useState(Boolean(initialScope));
  const [error, setError] = useState("");

  const availableKeys = useMemo(() => {
    const keys = apiKeys.filter((key) => Boolean(projectName) && key.projectName === projectName);
    // An alert can outlive a project binding or a key in the current directory.
    if (incident && initialScope && projectName === initialScope.projectName && !keys.some((key) => key.id === initialScope.apiKeyId)) {
      keys.unshift({ id: initialScope.apiKeyId, name: incident.keyName + "（历史）", keyPrefix: incident.prefix, projectName });
    }
    return keys;
  }, [apiKeys, initialScope, incident, projectName]);
  const selectedKey = availableKeys.find((key) => key.id === keyId);
  const apiKeyId = selectedKey?.id ?? "";

  const load = useCallback(async (passive = false) => {
    // Freeze the selected record until the operator closes it.
    if (!apiKeyId) {
      expandedRef.current = null;
      setExpanded(null);
      setLoading(false);
      setItems([]);
      setTotal(0);
      setError("");
      return;
    }
    if (expandedRef.current !== null || pending.current) return;
    if (privateFilter) {
      setError("请勿在筛选框中填写业务 Key。完整的上游标识请在「视频归属查询」中输入。");
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true);
    setError("");
    try {
      const query = new URLSearchParams({
        apiKeyId,
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      if (filters.search.trim()) query.set("search", filters.search.trim());
      if (filters.model.trim()) query.set("model", filters.model.trim());
      if (filters.success) query.set("success", filters.success);
      if (filters.hours) query.set("from", new Date(Date.now() - Number(filters.hours) * 3600000).toISOString());
      const data = await adminApi(`/api/internal/call-logs?${query.toString()}`, {
        signal: controller.signal, headers: passive ? { "X-Console-Poll": "1" } : undefined,
      });
      // A refresh may already be in flight when the operator opens a row.
      // Ignore that stale response instead of replacing the row under them.
      if (controller.signal.aborted || expandedRef.current !== null) return;
      const nextItems = (data.items ?? []) as CallLog[];
      setItems(nextItems);
      setTotal(Number(data.total ?? 0));
    } catch (caught) {
      if (!controller.signal.aborted) setError(caught instanceof Error ? caught.message : "调用日志加载失败");
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setLoading(false);
      }
    }
  }, [adminApi, apiKeyId, filters, offset, privateFilter]);

  useEffect(() => {
    const delay = filters.search || filters.model ? 280 : 0;
    const timer = window.setTimeout(() => void load(), delay);
    const interval = apiKeyId ? window.setInterval(() => { if (!document.hidden) void load(true); }, 5000) : undefined;
    return () => {
      pending.current?.abort();
      pending.current = null;
      window.clearTimeout(timer);
      if (interval) window.clearInterval(interval);
    };
  }, [apiKeyId, filters.search, filters.model, load]);

  const first = total ? offset + 1 : 0;
  const last = Math.min(offset + PAGE_SIZE, total);

  const resetResults = (willLoad: boolean) => {
    pending.current?.abort();
    pending.current = null;
    setItems([]);
    setTotal(0);
    setError("");
    setLoading(willLoad);
    expandedRef.current = null;
    setExpanded(null);
  };

  function updateFilters(next: Partial<typeof defaultFilters>) {
    resetResults(true);
    setOffset(0);
    setFilters((current) => ({ ...current, ...next }));
  }

  return (
    <main className="content callLogsConsole">
      <div className="pageIntro">
        <div>
          {incident && onReturn && <button className="consoleDrillLink" type="button" onClick={onReturn}><ArrowLeft size={18} />返回告警 #{incident.id}</button>}
          <h2>业务调用日志</h2>
          <p>保留近 30 天的请求 ID、来源、接口、用量特征和结果状态。新日志不保存提示词和回复正文。</p>
        </div>
        <span className={`callLogLive${apiKeyId ? " active" : ""}`}>
          <i />{expanded !== null ? "详情查看中" : apiKeyId ? "实时更新" : "等待选择 Key"}
        </span>
      </div>

      {apiKeyId && error && <div role="alert" className="errorBanner"><XCircle size={16} />{error}</div>}

      <div className="callLogWorkspace">
        <VideoAttribution adminApi={adminApi} apiKeys={apiKeys} onLogs={(task) => {
          setProjectName(task.projectName);
          setApiKeyId(task.keyId);
          setShowFilters(true);
          updateFilters({ ...defaultFilters, search: task.taskId });
        }} />
        <aside className="callLogScope" aria-label="调用日志范围">
          <section className="callLogFilters callLogSelectors">
            <label>
              客户项目
              <select
                value={projectName}
                onChange={(event) => {
                  setProjectName(event.target.value);
                  setApiKeyId("");
                  setOffset(0);
                  setFilters(defaultFilters);
                  resetResults(false);
                }}
              >
                <option value="">请选择客户项目</option>
                {incident && projectName && !projects.some((item) => item.name === projectName) &&
                  <option value={projectName}>{projectName}（历史）</option>}
                {projects.map((project) => (
                  <option key={project.name} value={project.name}>{project.displayName}  /  {project.name}</option>
                ))}
              </select>
            </label>
            <label>
              业务 Key
              <select
                value={apiKeyId}
                disabled={!projectName}
                onChange={(event) => {
                  setApiKeyId(event.target.value);
                  setOffset(0);
                  setFilters(defaultFilters);
                  resetResults(Boolean(event.target.value));
                }}
              >
                <option value="">{projectName ? "请选择业务 Key" : "请先选择客户项目"}</option>
                {availableKeys.map((key) => (
                  <option key={key.id} value={key.id}>{key.name}  /  {key.keyPrefix}</option>
                ))}
              </select>
            </label>
          </section>
          {apiKeyId && <button type="button" className="callLogFilterToggle consoleDrillLink"
            aria-controls="log-filters" aria-expanded={showFilters} onClick={() => setShowFilters((value) => !value)}>
            {showFilters ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
            {showFilters ? "收起筛选" : filtered ? "调整筛选（已应用）" : "筛选日志"}
          </button>}
          {apiKeyId && <div id="log-filters" className={`callLogFilters callLogSearch${showFilters ? " open" : ""}`} role="group" aria-label="筛选调用日志">
            <label>接口路径
              <input type="search" maxLength={128} placeholder="路径、任务 ID、请求 ID、IP 或指纹" value={filters.search}
                onChange={(event) => updateFilters({ search: event.target.value })} />
            </label>
            <label>模型 ID
              <input type="search" maxLength={128} placeholder="全部模型" value={filters.model}
                onChange={(event) => updateFilters({ model: event.target.value })} />
            </label>
            <label>请求结果
              <select value={filters.success} onChange={(event) => updateFilters({ success: event.target.value })}>
                <option value="">全部结果</option><option value="false">仅失败</option><option value="true">仅成功</option>
              </select>
            </label>
            <label>时间范围
              <select value={filters.hours} onChange={(event) => updateFilters({ hours: event.target.value })}>
                <option value="">近 30 天</option><option value="1">近 1 小时</option>
                <option value="24">近 24 小时</option><option value="168">近 7 天</option>
              </select>
            </label>
            <button type="button" className="consoleButton consoleButtonQuiet" disabled={!filtered}
              onClick={() => updateFilters(defaultFilters)}>清除筛选</button>
          </div>}
        </aside>

      <section className="panel callLogPanel callLogLedger">
        <div className="panelHead">
          <div>
            <h3>调用明细</h3>
            <p>{selectedKey && loading && !items.length ? "正在读取日志…" : selectedKey ? `${selectedKey.name}  /  共 ${total.toLocaleString()} 条，当前显示 ${first.toLocaleString()}–${last.toLocaleString()}` : "选择业务 Key 后自动展示调用记录"}</p>
          </div>
          <div className="callLogPanelActions">
            <span className="callLogPrivacy"><Braces size={14} />按时间倒序</span>
            {apiKeyId && (
              <a
                className="secondary callLogExport"
                href={`/api/internal/call-logs/export.csv?${new URLSearchParams({ apiKeyId }).toString()}`}
                download
              >
                <Download size={15} />导出近 30 天
              </a>
            )}
          </div>
        </div>
        {apiKeyId && filtered && <p className="callLogExportNote">筛选仅影响页面显示，导出包含该 Key 近 30 天的全部日志。</p>}
        <div className="dataTable callLogTable">
          <div className="tableRow tableHead">
            <span>时间</span><span>业务 Key / 项目</span><span>接口</span><span>模型</span>
            <span>结果</span><span>耗时</span><span>返回量</span><span />
          </div>
          {apiKeyId && items.map((item) => (
            <div className="callLogEntry" key={item.id}>
              <div className="tableRow">
                <span data-label="时间" className="callLogTime"><Clock3 size={13} />{formatTime(item.createdAt)}</span>
                <span data-label="业务 Key / 项目"><b>{item.apiKeyName}</b><small>{item.apiKeyPrefix || item.apiKeyId}  /  {item.projectName}</small></span>
                <span data-label="接口"><b className="callLogRoute"><i>{item.method}</i>{item.routeTemplate || item.path}</b><small>{item.requestId}</small></span>
                <span data-label="模型">{item.modelAlias ? <code>{item.modelAlias}</code> : <small>非模型接口</small>}</span>
                <span data-label="结果" className={`callLogResult ${item.success ? "success" : "failed"}`}>
                  {item.success ? <CheckCircle2 size={14} /> : <XCircle size={14} />}{item.statusCode}
                </span>
                <span data-label="耗时">{item.durationMs.toLocaleString()} ms</span>
                <span data-label="返回量">{formatBytes(item.responseBytes)}</span>
                <span data-label="详情">
                  <button
                    className="callLogExpand"
                    type="button"
                    onClick={() => {
                      const next = expanded === item.id ? null : item.id;
                      expandedRef.current = next;
                      setExpanded(next);
                      if (next === null) void load();
                    }}
                    aria-label={expanded === item.id ? "收起详情" : "展开详情"}
                    aria-expanded={expanded === item.id}
                  >
                    {expanded === item.id ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                  </button>
                </span>
              </div>
              {expanded === item.id && (
                <div className="callLogDetail">
                  {item.requestId && <RequestId value={item.requestId} />}
                  {item.requestParams.videoTaskId && <div className="callLogId">
                    <b>视频任务 ID</b><code>{item.requestParams.videoTaskId}</code>
                    {item.requestParams.videoTaskReplay && <span>幂等重放，请按任务 ID 核对首次提交的来源。</span>}
                  </div>}
                  {item.requestParams.arkVideoSource && <div className="callLogId">
                    <b>{item.requestParams.videoTaskId || item.routeTemplate?.includes("/contents/generations/tasks") ? "视频来源" : "模型来源"} · {videoSourceLabels[item.requestParams.arkVideoSource.kind]}</b>
                    <code>{item.requestParams.arkVideoSource.fingerprint}</code>
                    <button type="button" className="consoleDrillLink" onClick={() => {
                      setShowFilters(true);
                      updateFilters({ search: item.requestParams.arkVideoSource?.fingerprint ?? "" });
                    }}>筛选同一来源</button>
                  </div>}
                  <div className="callLogMeta">
                    <span><b>来源 IP</b>{item.sourceIp || "未记录"}</span>
                    <span><b>操作</b>{item.action}</span>
                    <span><b>模型请求</b>{item.isModelCall ? "是" : "否"}</span>
                    <span><b>客户端类型</b>{item.userAgent || "未记录"}</span>
                    <span><b>调用归属</b>{item.subject?.replace(/^(customer|key|account):/, "") || "历史记录"}</span>
                    <span><b>Key 版本</b>{item.keyGeneration ?? "未记录"}</span>
                    {item.isModelCall && (["/v1/chat/completions", "/v1/responses"].includes(item.routeTemplate) ||
                      typeof item.responseSummary?.taskId === "string") && <>
                      <span><b>输入 Token</b>{item.inputTokens?.toLocaleString() ?? "未知"}</span>
                      <span><b>输出 Token</b>{item.outputTokens?.toLocaleString() ?? "未知"}</span>
                      <span><b>总 Token</b>{item.totalTokens?.toLocaleString() ?? "未知"}</span>
                      {item.videoSeconds != null && <span><b>视频时长</b>{item.videoSeconds} 秒</span>}
                    </>}
                  </div>
                  {!item.success && (item.errorCode || item.errorMessage) && (
                    <div className="callLogError"><b>{item.errorCode || `HTTP ${item.statusCode}`}</b><span>{item.errorMessage}</span></div>
                  )}
                  <div className="callLogPayloads">
                    <article><header>请求元数据</header><pre>{pretty(item.requestParams)}</pre></article>
                    <article><header>响应元数据</header><pre>{pretty(item.responseSummary)}</pre></article>
                  </div>
                </div>
              )}
            </div>
          ))}
          {!apiKeyId && !loading && <div className="emptyRow">请先选择客户项目，再选择要查看的业务 Key</div>}
          {apiKeyId && !error && !items.length && !loading && <div className="emptyRow">{filtered ? "没有符合条件的调用日志" : "该业务 Key 暂无调用日志"}</div>}
          {loading && !items.length && <div className="emptyRow">正在加载调用日志…</div>}
        </div>
        {apiKeyId && total > PAGE_SIZE && (
          <div className="callLogPagination">
            <button className="secondary" type="button" disabled={offset === 0 || loading} onClick={() => { resetResults(true); setOffset(Math.max(0, offset - PAGE_SIZE)); }}>
              <ChevronLeft size={15} />上一页
            </button>
            <span>第 {Math.floor(offset / PAGE_SIZE) + 1} 页</span>
            <button className="secondary" type="button" disabled={offset + PAGE_SIZE >= total || loading} onClick={() => { resetResults(true); setOffset(offset + PAGE_SIZE); }}>
              下一页<ChevronRight size={15} />
            </button>
          </div>
        )}
      </section>
      </div>
    </main>
  );
}
