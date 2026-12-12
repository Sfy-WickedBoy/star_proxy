"use client";

import {
  Activity,
  AudioLines,
  Boxes,
  Check,
  CloudCog,
  Image as ImageIcon,
  KeyRound,
  MessageSquareText,
  Network,
  RefreshCw,
  Route,
  ServerCog,
  ShieldCheck,
  Video,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import type { AdminApi } from "./admin-api";
import DialogBackdrop from "./dialog-backdrop";
import ModelCatalogFilters from "./model-catalog-filters";
import { getProviderIconPath, MODEL_ICON_ASSETS } from "./model-icon-library";

const PROJECT_PROVIDER_ICON_OVERRIDES: Record<string, string> = {
  alibaba: MODEL_ICON_ASSETS.qwen,
  alibaba_cloud: MODEL_ICON_ASSETS.qwen,
  aliyun_bailian: MODEL_ICON_ASSETS.qwen,
  bailian: MODEL_ICON_ASSETS.qwen,
};

type Project = { name: string; displayName: string };
type ApiKey = {
  id: string;
  name: string;
  projectName: string;
  keyPrefix: string;
  status: string;
};
type CatalogModel = {
  id: string;
  displayName: string;
  provider: string;
  manufacturer?: string | null;
  providers?: string[];
  modality: string;
  enabled: boolean;
};
type Channel = {
  id: string;
  projectName: string;
  name: string;
  provider: string;
  status: string;
  credentialId?: string | null;
};
type ProjectModel = {
  model: string;
  displayName: string;
  provider: string;
  manufacturer?: string | null;
  version?: number;
  routingMode?: "manual" | "automatic";
  weightUpdatedAt?: string | null;
  weightError?: boolean;
  defaultScoreProfile?: string;
  scoreProfiles?: ScoreProfile[];
  channels?: GroupChannel[];
  providers?: string[];
  upstreamModels?: Record<string, string>;
  channelCapabilities?: Record<string, Record<string, unknown>>;
  channelMetering?: Record<string, { status: "compatible" | "unknown" | "incompatible"; message: string; missingMetrics: string[] }>;
  modality: string;
  enabled: boolean;
};
type ChannelHealth = { state: "healthy" | "open" | "half_open"; failureCount: number; lastErrorClass?: string | null; lastFailureAt?: number | null; cooldownUntil?: number | null; probeExpiresAt?: number | null };
type DynamicWeight = {factor: number; targetFactor?: number; effectivePercent?: number; sampleCount: number | null; durationCount?: number | null; successRate?: number | null; averageResponseMs?: number | null; status: string};
type ScoreProfile = {id: string; operation: string; responseMode: string; latencyKind: string; updatedAt: string | null; error: boolean; channels: Record<string, DynamicWeight>};
type GroupChannel = { channelId: string; name: string; provider: string; status: string; weight: number; health?: ChannelHealth; capabilities?: Record<string, unknown>; dynamicWeight?: DynamicWeight };

function scoreProfileLabel(profile: ScoreProfile): string {
  const operations: Record<string, string> = {chat: "Chat", responses: "Responses", image: "图片", video: "视频", embeddings: "文本向量", embeddings_multimodal: "多模态向量", tts: "语音合成", asr: "语音识别", audio_generation: "音频生成"};
  const modes: Record<string, string> = {sync: "非流式", stream: "流式", async_submit: "异步提交"};
  return `${operations[profile.operation] ?? profile.operation}  /  ${modes[profile.responseMode] ?? profile.responseMode}`;
}

function channelHealthDescription(channel: GroupChannel): string {
  if (channel.status !== "active") return "管理员已停用";
  const health = channel.health;
  if (!health) return "健康状态暂不可用";
  const state = health.state === "open" ? "冷却中" : health.state === "half_open" ? "试探中" : "正常";
  const parts = [state, `连续故障 ${health.failureCount} 次`];
  if (health.lastErrorClass) {
    const labels: Record<string, string> = { authentication: "供应商鉴权失败", connect: "连接失败", transport: "传输失败", invalid_response: "供应商响应无效", rate_limit: "供应商限流", server: "供应商服务异常" };
    parts.push(`最近故障：${labels[health.lastErrorClass] ?? health.lastErrorClass}`);
  }
  if (health.lastFailureAt) parts.push(`故障时间：${new Date(health.lastFailureAt * 1000).toLocaleString()}`);
  if (health.state === "open" && health.cooldownUntil) parts.push(`可试探时间：${new Date(health.cooldownUntil * 1000).toLocaleString()}`);
  return parts.join("  /  ");
}
type Usage = {
  id: string;
  projectName: string;
  apiKeyId: string;
  model: string;
  provider: string;
  channelName?: string | null;
  status: string;
  inputTokens?: number | null;
  outputTokens?: number | null;
  totalTokens?: number | null;
  generatedImages?: number | null;
  videoSeconds?: number | null;
  inputCharacters?: number | null;
  audioSeconds?: number | null;
  createdAt: string;
  platformMeasurement?: {
    status: "complete" | "pending";
    metrics: Record<string, number | string>;
    meterVersion: string;
    tokenizerVersion?: string | null;
    method: string;
    pendingReason?: string | null;
  } | null;
};
type ChannelRequestStats = {
  channelId: string;
  channelName: string;
  provider: string;
  requestCount: number;
  successCount: number;
  failureCount: number;
  unknownCount: number;
  successRate: number | null;
  averageResponseMs: number | null;
};
type Task = {
  id: string;
  object: string;
  model: string;
  status: string;
  progress?: number;
  created_at: string | number;
};

const providerLabel: Record<string, string> = {
  openai: "OpenAI",
  deepseek: "DeepSeek",
  baidu: "百度",
  maxmodel: "MaxModel",
  modeltop: "ModelTop",
  vega: "腾讯云 TokenHub",
  volcengine_ark: "火山方舟",
  byteplus_modelark: "BytePlus ModelArk",
  volcengine_speech: "豆包语音",
  aliyun_bailian: "阿里百炼",
  minimax: "MiniMax",
};
const manufacturerLabel: Record<string, string> = { baidu: "百度", bytedance: "字节跳动", deepseek: "DeepSeek", zhipu: "智谱", openai: "OpenAI", tencent: "腾讯", alibaba: "阿里巴巴", minimax: "MiniMax" };
const modalityLabel: Record<string, string> = {
  text: "文本",
  image: "图片",
  video: "视频",
  embedding: "向量",
  audio: "音频",
};

function channelCapabilitySummary(capabilities: Record<string, unknown> | undefined) {
  if (!capabilities) return "能力未确认";
  const labels: [string, string][] = [
    ["chat", "Chat"], ["responses", "Responses"], ["stream", "流式"],
    ["imageInput", "图片输入"], ["generations", "生图"], ["embeddings", "向量化"],
    ["multimodal", "多模态向量"], ["speech", "语音合成"], ["transcriptions", "语音识别"],
    ["text", "文本参考"], ["image", "图片参考"], ["video", "视频参考"], ["audio", "音频参考"],
  ];
  const available = labels.filter(([key]) => capabilities[key] === true).map(([, label]) => label);
  return available.length ? available.join("、") : "能力未确认";
}

const CHANNEL_ALLOCATION_COLORS = ["#155eef", "#000", "#1746a2", "#3273da", "#101d43", "#1238bc"];
const CHANNEL_WEIGHT_TOTAL = 10_000;

function formatSharePercent(value: number) {
  if (!Number.isFinite(value)) return "0%";
  return `${(Math.round(value * 100) / 100).toFixed(2).replace(/\.?0+$/, "")}%`;
}

function groupWeightTotal(group: GroupChannel[]) {
  return group.reduce((sum, channel) => sum + Math.max(1, channel.weight || 1), 0);
}

function channelSharePercent(group: GroupChannel[], channelId: string) {
  const channel = group.find((item) => item.channelId === channelId);
  const total = groupWeightTotal(group);
  return channel && total ? channel.weight / total * 100 : 0;
}

function proportionalChannelUnits(group: GroupChannel[], totalUnits: number) {
  const unitsByChannel = new Map<string, number>();
  if (!group.length || totalUnits < group.length) return unitsByChannel;

  const distributableUnits = totalUnits - group.length;
  const weightTotal = groupWeightTotal(group);
  const allocations = group.map((item) => {
    const exactUnits = distributableUnits * Math.max(1, item.weight || 1) / weightTotal;
    return { channelId: item.channelId, units: 1 + Math.floor(exactUnits), remainder: exactUnits % 1 };
  });
  let remainingUnits = totalUnits - allocations.reduce((sum, item) => sum + item.units, 0);
  for (const allocation of [...allocations].sort((a, b) => b.remainder - a.remainder)) {
    if (remainingUnits <= 0) break;
    allocation.units += 1;
    remainingUnits -= 1;
  }
  for (const allocation of allocations) unitsByChannel.set(allocation.channelId, allocation.units);
  return unitsByChannel;
}

function redistributeChannelShares(group: GroupChannel[], channelId: string, requestedPercent: number, fixedChannelIds: string[] = []) {
  const target = group.find((item) => item.channelId === channelId);
  const fixedIds = new Set(fixedChannelIds);
  if (!target || fixedIds.has(channelId)) return group;
  const fixed = group.filter((item) => fixedIds.has(item.channelId));
  const others = group.filter((item) => item.channelId !== channelId && !fixedIds.has(item.channelId));
  if (!others.length) return group;

  const currentUnits = proportionalChannelUnits(group, CHANNEL_WEIGHT_TOTAL);
  const fixedUnits = fixed.reduce((sum, item) => sum + (currentUnits.get(item.channelId) ?? 1), 0);
  const targetUnits = Math.max(1, Math.min(
    CHANNEL_WEIGHT_TOTAL - fixedUnits - others.length,
    Math.round(requestedPercent * 100),
  ));
  const otherUnits = proportionalChannelUnits(others, CHANNEL_WEIGHT_TOTAL - fixedUnits - targetUnits);
  return group.map((item) => ({
    ...item,
    weight: item.channelId === channelId ? targetUnits
      : fixedIds.has(item.channelId) ? currentUnits.get(item.channelId) ?? item.weight
        : otherUnits.get(item.channelId) ?? item.weight,
  }));
}

function ModelGlyph({
  modality,
  size = 20,
}: {
  modality: string;
  size?: number;
}) {
  if (modality === "image") return <ImageIcon size={size} />;
  if (modality === "video") return <Video size={size} />;
  if (modality === "embedding") return <Network size={size} />;
  if (modality === "audio") return <AudioLines size={size} />;
  return <MessageSquareText size={size} />;
}

function ProjectModelIcon({ provider, size = 28 }: { provider: string; size?: number }) {
  const normalizedProvider = provider.trim().toLowerCase();
  const icon = PROJECT_PROVIDER_ICON_OVERRIDES[normalizedProvider] ?? getProviderIconPath(provider);
  if (!icon) return <CloudCog aria-hidden="true" size={size} />;
  // Provider marks are small, fixed-size local assets.
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={icon} width={size} height={size} alt="" aria-hidden="true" />;
}

export default function ModelRelayPanel({
  projects,
  apiKeys,
  adminApi,
}: {
  projects: Project[];
  apiKeys: ApiKey[];
  adminApi: AdminApi;
}) {
  const [projectName, setProjectName] = useState(projects[0]?.name || "");
  const [catalog, setCatalog] = useState<CatalogModel[]>([]);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [models, setModels] = useState<ProjectModel[]>([]);
  const [usage, setUsage] = useState<Usage[]>([]);
  const [channelStats, setChannelStats] = useState<ChannelRequestStats[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [modelFilter, setModelFilter] = useState("");
  const [providerFilter, setProviderFilter] = useState("");
  const [catalogProvider, setCatalogProvider] = useState("");
  const [catalogModality, setCatalogModality] = useState("");
  const [catalogSearch, setCatalogSearch] = useState("");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [editingModel, setEditingModel] = useState<ProjectModel | null>(null);
  const [selectedProfileId, setSelectedProfileId] = useState("");
  const [draftChannels, setDraftChannels] = useState<GroupChannel[]>([]);
  const [draftMode, setDraftMode] = useState<"manual" | "automatic">("manual");
  const [fixedChannelIds, setFixedChannelIds] = useState<string[]>([]);
  const [dialogError, setDialogError] = useState("");
  const selectedProfile = editingModel?.scoreProfiles?.find((profile) => profile.id === selectedProfileId)
    ?? editingModel?.scoreProfiles?.[0];
  const selectedScoreUpdatedAt = selectedProfile ? selectedProfile.updatedAt : editingModel?.weightUpdatedAt;
  const selectedScoreError = selectedProfile ? selectedProfile.error : editingModel?.weightError;

  const activeProjectName = projects.some((item) => item.name === projectName)
    ? projectName
    : projects[0]?.name || "";
  const projectKeys = useMemo(
    () => apiKeys.filter((item) => item.projectName === activeProjectName),
    [apiKeys, activeProjectName],
  );
  const enabledModelCount = models.filter((item) => item.enabled).length;
  const filteredModels = useMemo(() => {
    const needle = catalogSearch.trim().toLowerCase();
    return models.filter((model) => {
      if (catalogProvider && (model.manufacturer || model.provider) !== catalogProvider) return false;
      if (catalogModality && model.modality !== catalogModality) return false;
      return (
        !needle ||
        model.displayName.toLowerCase().includes(needle) ||
        model.model.toLowerCase().includes(needle)
      );
    });
  }, [catalogModality, catalogProvider, catalogSearch, models]);

  const loadProject = useCallback(async () => {
    if (!activeProjectName) {
      setLoading(true);
      setError("");
      try {
        const data = await adminApi("/api/internal/model/catalog");
        const items = (data.models ?? []) as CatalogModel[];
        setCatalog(items);
        setModels(items.map((item) => ({ model: item.id, displayName: item.displayName, provider: item.provider,
          manufacturer: item.manufacturer, providers: item.providers, modality: item.modality, enabled: false })));
        setChannels([]);
        setUsage([]);
        setChannelStats([]);
        setTasks([]);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "模型目录加载失败");
      } finally {
        setLoading(false);
      }
      return;
    }
    setLoading(true);
    setError("");
    try {
      const usageQuery = new URLSearchParams({
        projectName: activeProjectName,
        limit: "200",
      });
      if (modelFilter) usageQuery.set("model", modelFilter);
      if (providerFilter) usageQuery.set("provider", providerFilter);
      if (startTime) usageQuery.set("start", startTime);
      if (endTime) usageQuery.set("end", endTime);
      const statsQuery = new URLSearchParams(usageQuery);
      statsQuery.delete("limit");
      const [catalogData, channelData, modelData, usageData, statsData, taskData] =
        await Promise.all([
          adminApi("/api/internal/model/catalog"),
          adminApi(
            `/api/internal/provider/channels?projectName=${encodeURIComponent(activeProjectName)}`,
          ),
          adminApi(
            `/api/internal/project/${encodeURIComponent(activeProjectName)}/models`,
          ),
          adminApi(`/api/internal/inference/usage?${usageQuery.toString()}`),
          adminApi(`/api/internal/inference/channel-stats?${statsQuery.toString()}`),
          adminApi(
            `/api/internal/inference/tasks?projectName=${encodeURIComponent(activeProjectName)}&limit=100`,
          ),
        ]);
      setCatalog((catalogData.models ?? []) as CatalogModel[]);
      setChannels((channelData.channels ?? []) as Channel[]);
      setModels((modelData.models ?? []) as ProjectModel[]);
      setUsage((usageData.usage ?? []) as Usage[]);
      setChannelStats((statsData.stats ?? []) as ChannelRequestStats[]);
      setTasks((taskData.tasks ?? []) as Task[]);
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "项目模型配置加载失败",
      );
    } finally {
      setLoading(false);
    }
  }, [
    activeProjectName,
    adminApi,
    endTime,
    modelFilter,
    providerFilter,
    startTime,
  ]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadProject(), 0);
    return () => window.clearTimeout(timer);
  }, [loadProject]);

  function openChannelEditor(model: ProjectModel) {
    setDialogError("");
    setFixedChannelIds([]);
    setDraftChannels((model.channels ?? []).map((item) => ({ ...item })));
    setDraftMode(model.routingMode ?? "manual");
    setSelectedProfileId(model.defaultScoreProfile ?? model.scoreProfiles?.[0]?.id ?? "");
    setEditingModel(model);
  }

  async function saveGroup(model: ProjectModel, group: GroupChannel[], enabled: boolean, routingMode?: "manual" | "automatic") {
    setBusy(`project-model:${model.model}`);
    setError("");
    setDialogError("");
    try {
      const data = await adminApi(`/api/internal/project/${encodeURIComponent(activeProjectName)}/models/${encodeURIComponent(model.model)}/channels`, {
        method: "PUT",
        body: JSON.stringify({ version: model.version ?? 0, enabled, ...(routingMode ? {routingMode} : {}), channels: group.map(({channelId, weight}) => ({channelId, weight})) }),
      });
      const updated = data.model as ProjectModel;
      setModels((current) => current.map((item) => item.model === model.model ? updated : item));
      setEditingModel(null);
      setMessage(`${model.model} 配置已保存`);
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "渠道配置保存失败";
      if (editingModel) setDialogError(detail); else setError(detail);
    } finally {
      setBusy("");
    }
  }

  function changeModelEnabled(model: ProjectModel, enabled: boolean) {
    const members = model.channels ?? [];
    if (!members.length) { openChannelEditor(model); return; }
    void saveGroup(model, members, enabled);
  }

  return (
    <div className="content modelRelayPanel">
      <section className="panel relayIntro">
        <div className="relayIntroCopy">
          <span>
            <CloudCog size={22} />
          </span>
          <div>
            <h3>多供应商模型中转</h3>
            <p>
              为项目统一启用模型能力，项目下所有有效业务 Key 自动共享相同权限。
            </p>
          </div>
        </div>
        <label>
          <span>当前客户项目</span>
          <select
            value={activeProjectName}
            onChange={(event) => setProjectName(event.target.value)}
          >
            {!projects.length && <option value="">暂无客户项目</option>}
            {projects.map((project) => (
              <option key={project.name} value={project.name}>
                {project.displayName}  /  {project.name}
              </option>
            ))}
          </select>
        </label>
      </section>
      {!activeProjectName && <div className="note" role="status">尚无客户项目。下方展示只读模型目录，请先在“项目”中创建项目后配置渠道。</div>}
      {editingModel && <DialogBackdrop><section className="modal channelGroupModal" role="dialog" aria-modal="true" aria-labelledby="channel-group-title">
        <header><h2 id="channel-group-title">配置模型渠道  /  {editingModel.displayName}</h2><button type="button" aria-label="关闭" onClick={() => setEditingModel(null)}>×</button></header>
        <div className="channelGroupBody">
          <fieldset className="channelRoutingMode"><legend>权重模式</legend>
            <label><input type="radio" name="routingMode" checked={draftMode === "manual"} onChange={() => setDraftMode("manual")} />手动权重</label>
            <label><input type="radio" name="routingMode" checked={draftMode === "automatic"} onChange={() => setDraftMode("automatic")} />自动权重</label>
            <small>自动模式以手动权重为基准，按请求类型使用最近 60 分钟成功率和耗时评分；至少两个渠道各有 20 次已知结果和 20 次有效耗时。正常调整每次不超过 20%，样本不足或统计失败时立即回退。</small>
          </fieldset>
          <p className="channelGroupNotice">上方比例按当前勾选的全部渠道计算。每次请求先筛选健康且能力兼容的渠道，再按候选渠道权重重新计算比例。确认上游未受理时可安全切换，结果未知时不会重复提交。</p>
          {dialogError && <div className="formError" role="alert">{dialogError}</div>}
          {editingModel.routingMode === "automatic" && <section className="dynamicWeightSummary" aria-label="当前自动权重">
            <strong>已保存配置的当前生效比例</strong>
            {editingModel.scoreProfiles?.length ? <label>请求类型 <select aria-label="请求类型" value={selectedProfile?.id ?? ""} onChange={(event) => setSelectedProfileId(event.target.value)}>{editingModel.scoreProfiles.map((profile) => <option key={profile.id} value={profile.id}>{scoreProfileLabel(profile)}</option>)}</select></label> : null}
            <small>{selectedScoreError ? "统计暂不可用，当前使用手动基准" : selectedScoreUpdatedAt ? `评分时间：${new Date(selectedScoreUpdatedAt).toLocaleString()}` : "等待评分"}。耗时口径：{!selectedProfile ? "旧版评分口径" : selectedProfile.latencyKind === "first_text" ? "首字耗时" : selectedProfile.latencyKind === "submit" ? "提交耗时" : "完整响应耗时"}。修改配置后保存生效。</small>
            {(editingModel.channels ?? []).map((item) => {
              const weight = selectedProfile ? selectedProfile.channels[item.channelId] : item.dynamicWeight;
              const share = weight?.effectivePercent ?? channelSharePercent(editingModel.channels ?? [], item.channelId);
              return <div key={item.channelId} className="dynamicWeightRow">
                <b>{item.name}</b><span>基准 {formatSharePercent(channelSharePercent(editingModel.channels ?? [], item.channelId))}，生效 {formatSharePercent(share)}，系数 {(weight?.factor ?? 1).toFixed(2)}</span>
                <div className="dynamicWeightTrack"><i style={{width:`${share}%`}} /></div>
                <small>{!weight ? "暂无评分，暂用手动基准" : weight.status === "insufficient" ? "样本不足，暂用手动基准（已知结果或有效耗时未达门槛）" : weight.status === "comparison_insufficient" ? "可比较渠道不足，暂用手动基准" : weight.status === "error" ? "统计不可用，暂用手动基准" : "自动调整中"}  /  已知 {weight?.sampleCount ?? "—"} 次  /  有效耗时 {weight?.durationCount ?? "—"} 次  /  成功率 {weight?.successRate == null ? "—" : `${(weight.successRate * 100).toFixed(1)}%`}  /  平均 {weight?.averageResponseMs == null ? "—" : `${Math.round(weight.averageResponseMs)} ms`}</small>
              </div>;
            })}
          </section>}
          <section className="channelAllocationSummary" aria-label="渠道流量分配预览">
            <div className="channelAllocationHead">
              <div><strong>手动基准分配</strong><small>{fixedChannelIds.length ? `已固定 ${fixedChannelIds.length} 个渠道的占比；调整未固定渠道时，其他未固定渠道按当前比例同步变化。增删渠道会解除固定。` : "可固定多个渠道的占比；至少保留一个未固定渠道用于调整"}</small></div>
              <div className="channelAllocationActions">
                <span>{draftChannels.length ? `${draftChannels.length} 个渠道  /  合计 100%` : "待选择渠道"}</span>
                {draftChannels.length > 1 && <button type="button" className="channelEqualizeButton" onClick={() => { setFixedChannelIds([]); setDraftChannels((current) => current.map((item) => ({ ...item, weight: 1 }))); }}>平均分配</button>}
              </div>
            </div>
            {draftChannels.length ? <>
              <div className="channelAllocationBar" role="img" aria-label={`流量分配：${draftChannels.map((item) => `${item.name} ${formatSharePercent(channelSharePercent(draftChannels, item.channelId))}`).join("，")}`}>
                {draftChannels.map((item, index) => {
                  const share = channelSharePercent(draftChannels, item.channelId);
                  return <span key={item.channelId} className="channelAllocationSegment" title={`${item.name}  /  ${formatSharePercent(share)}`} style={{ width: `${share}%`, backgroundColor: CHANNEL_ALLOCATION_COLORS[index % CHANNEL_ALLOCATION_COLORS.length] }}>
                    {share >= 14 && <b>{formatSharePercent(share)}</b>}
                  </span>;
                })}
              </div>
              <div className="channelAllocationLegend">
                {draftChannels.map((item, index) => <span key={item.channelId}><i style={{ backgroundColor: CHANNEL_ALLOCATION_COLORS[index % CHANNEL_ALLOCATION_COLORS.length] }} />{item.name}<b>{formatSharePercent(channelSharePercent(draftChannels, item.channelId))}</b></span>)}
              </div>
            </> : <div className="channelAllocationEmpty">勾选下方可用渠道后，这里会显示实时分配比例。</div>}
          </section>
          <div className="channelGroupList">
          {channels.filter((channel) => (editingModel.providers ?? [editingModel.provider]).includes(channel.provider)).map((channel) => {
            const member = draftChannels.find((item) => item.channelId === channel.id);
            const available = channel.status === "active" && !!channel.credentialId;
            const share = member ? channelSharePercent(draftChannels, channel.id) : 0;
            const fixedIds = new Set(fixedChannelIds);
            const isFixed = fixedIds.has(channel.id);
            const normalizedUnits = proportionalChannelUnits(draftChannels, CHANNEL_WEIGHT_TOTAL);
            const fixedShare = draftChannels.reduce((sum, item) => sum + (fixedIds.has(item.channelId) && item.channelId !== channel.id ? normalizedUnits.get(item.channelId) ?? 0 : 0), 0) / 100;
            const otherAdjustableCount = draftChannels.filter((item) => item.channelId !== channel.id && !fixedIds.has(item.channelId)).length;
            const maxShare = Math.max(0.01, 100 - fixedShare - otherAdjustableCount * 0.01, isFixed ? share : 0);
            const canSetFixed = isFixed || draftChannels.filter((item) => !fixedIds.has(item.channelId)).length > 1;
            return <article className={`channelGroupCard ${member ? "selected" : ""}`} key={channel.id}>
              <div className="channelGroupIdentity">
                <label className="channelGroupToggle">
                  <input type="checkbox" aria-label={`添加${channel.name}`} checked={!!member} disabled={!available && !member} onChange={(event) => {
                    const checked = event.target.checked;
                    setFixedChannelIds([]);
                    setDraftChannels((current) => {
                      if (!checked) return current.filter((item) => item.channelId !== channel.id);
                      const averageWeight = current.length ? Math.max(1, Math.round(groupWeightTotal(current) / current.length)) : 1;
                      return [...current, {channelId:channel.id,name:channel.name,provider:channel.provider,status:channel.status,weight:averageWeight}];
                    });
                  }} />
                </label>
                <div className="channelGroupMeta">
                  <div className="channelGroupTitle"><b>{channel.name}</b><span className={`channelGroupStatus ${available ? "available" : "unavailable"}`}>{available ? "可用" : "不可用或缺少凭证"}</span></div>
                  <small className="channelGroupProvider">{providerLabel[channel.provider] || channel.provider}</small>
                  {member && <small className="channelGroupHealth">{channelHealthDescription(member)}</small>}
                  <small className="channelGroupCapabilities">支持：{channelCapabilitySummary(editingModel.channelCapabilities?.[channel.provider])}</small>
                  <small className="channelGroupMetering">{editingModel.channelMetering?.[channel.provider]?.message || "计量兼容性未知，缺失时待核算"}{editingModel.channelMetering?.[channel.provider]?.missingMetrics.length ? `（${editingModel.channelMetering[channel.provider].missingMetrics.join("、")}）` : ""}</small>
                </div>
              </div>
              {member ? <div className="channelShareControl">
                <div className="channelShareHeading"><span>请求占比</span><strong>{formatSharePercent(share)}</strong>{draftChannels.length > 1 && <button type="button" className={`channelPinButton ${isFixed ? "active" : ""}`} disabled={!canSetFixed} aria-pressed={isFixed} aria-label={`${channel.name}${isFixed ? "取消固定比例" : "固定当前比例"}`} title={isFixed ? "取消固定，恢复自动分配" : canSetFixed ? "固定当前比例；调整其他渠道时保持不变" : "至少保留一个未固定渠道用于调整"} onClick={() => setFixedChannelIds((current) => current.includes(channel.id) ? current.filter((id) => id !== channel.id) : [...current, channel.id])}>{isFixed ? "已固定" : "固定比例"}</button>}</div>
                {draftChannels.length > 1 ? <>
                  {otherAdjustableCount > 0 ? <>
                    <input type="range" min="0.01" max={maxShare} step="0.01" value={Math.min(share, maxShare)} disabled={isFixed} aria-label={`${channel.name}流量占比`} aria-valuetext={formatSharePercent(share)} onChange={(event) => setDraftChannels((current) => redistributeChannelShares(current, channel.id, Number(event.target.value), fixedChannelIds))} />
                    <div className="channelShareScale"><span>较少</span><span>较多</span></div>
                  </> : <small className="channelShareOnly">{isFixed ? "该渠道比例已固定" : "剩余比例由固定渠道自动确定"}</small>}
                </> : <small className="channelShareOnly">唯一选中渠道，承接所有兼容请求</small>}
              </div> : <span className="channelGroupExcluded">未参与分配</span>}
              {member && <span className="channelGroupColor" aria-hidden="true" style={{ backgroundColor: CHANNEL_ALLOCATION_COLORS[draftChannels.findIndex((item) => item.channelId === channel.id) % CHANNEL_ALLOCATION_COLORS.length] }} />}
            </article>;
          })}
          </div>
          {!channels.some((channel) => (editingModel.providers ?? [editingModel.provider]).includes(channel.provider)) && <p className="emptyRow">暂无支持此模型的项目渠道，请联系超级管理员创建。</p>}
        </div>
        <footer className="channelGroupFooter"><button type="button" className="secondary" onClick={() => setEditingModel(null)}>取消</button><button type="button" className="primary" disabled={busy === `project-model:${editingModel.model}`} onClick={() => { if (!draftChannels.length || draftChannels.some((item) => !Number.isInteger(item.weight) || item.weight < 1 || item.weight > 10000)) { setDialogError("请至少选择一个渠道，并填写 1–10000 的整数权重。"); return; } void saveGroup(editingModel,draftChannels,editingModel.enabled,draftMode); }}>保存配置</button></footer>
      </section></DialogBackdrop>}
      {error && <div className="errorBanner">{error}</div>}
      {message && (
        <div className="successBanner">
          <Check size={16} />
          {message}
        </div>
      )}

      <section className="relaySummary" aria-label="模型中转概览">
        <article>
          <span className="coral">
            <Route size={19} />
          </span>
          <div>
            <small>已绑定模型</small>
            <b>
              {enabledModelCount}
              <em> / {models.length}</em>
            </b>
          </div>
        </article>
        <article>
          <span className="cyan">
            <ServerCog size={19} />
          </span>
          <div>
            <small>可用渠道</small>
            <b>
              {channels.filter((item) => item.status === "active").length}
              <em> 个</em>
            </b>
          </div>
        </article>
        <article>
          <span className="amber">
            <KeyRound size={19} />
          </span>
          <div>
            <small>项目业务 Key</small>
            <b>
              {projectKeys.length}
              <em> 枚</em>
            </b>
          </div>
        </article>
        <article>
          <span className="purple">
            <ShieldCheck size={19} />
          </span>
          <div>
            <small>权限范围</small>
            <b>
              项目级<em> 全部 Key</em>
            </b>
          </div>
        </article>
      </section>

      <section className="panel relayCatalogPanel">
        <div className="panelHead">
          <div>
            <div className="relaySectionLabel">
              <Boxes size={14} />
              模型目录
            </div>
            <h3>项目模型绑定</h3>
            <p>
              按项目为模型配置渠道组及相对权重，系统会按每次请求的能力与渠道可用性筛选候选。
            </p>
          </div>
        </div>
        <ModelCatalogFilters
          items={models.map((model) => ({ ...model, provider: model.manufacturer || model.provider }))}
          provider={catalogProvider}
          modality={catalogModality}
          search={catalogSearch}
          onProviderChange={setCatalogProvider}
          onModalityChange={setCatalogModality}
          onSearchChange={setCatalogSearch}
          providerLabels={{ ...providerLabel, ...manufacturerLabel }}
          modalityLabels={modalityLabel}
          providerIconOverrides={PROJECT_PROVIDER_ICON_OVERRIDES}
          resultCount={filteredModels.length}
          searchLabel="搜索项目模型"
        />
        <div className="relayModelTable">
          <div className="relayModelTableHead">
            <span>模型</span>
            <span>类型</span>
            <span>渠道组</span>
            <span>渠道权重</span>
            <span>状态</span>
          </div>
          {filteredModels.map((model) => {
            const candidates = channels.filter(
              (channel) =>
                (model.providers ?? [model.provider]).includes(channel.provider) &&
                channel.status === "active" && Boolean(channel.credentialId),
            );
            return (
              <article
                key={model.model}
                className={`relayModelTableRow ${model.enabled ? "enabled" : "disabled"}`}
              >
                <div className="relayModelCell">
                  <span
                    className={`relayModelIcon brand ${model.modality}`}
                    data-model={model.model}
                  >
                    <ProjectModelIcon provider={model.manufacturer || model.provider} size={30} />
                  </span>
                  <div className="relayModelIdentity">
                    <b>{model.model}</b>
                    <small>
                      {manufacturerLabel[model.manufacturer || ""] || providerLabel[model.provider] || model.provider}
                    </small>
                  </div>
                </div>
                <span className={`relayTypePill ${model.modality}`}>
                  <ModelGlyph modality={model.modality} size={13} />
                  {modalityLabel[model.modality] || model.modality}
                </span>
                <div className="relayInlineControl">
                  <button type="button" className="secondary" aria-label={`配置${model.displayName}渠道`} onClick={() => openChannelEditor(model)} disabled={!activeProjectName || busy === `project-model:${model.model}`}>
                    {(model.channels?.length ?? 0) ? `${model.channels?.length} 个渠道  /  配置` : "配置渠道"}
                  </button>
                  {!candidates.length && <small>暂无可用渠道</small>}
                </div>
                <div className="relayFixedModel">
                  {(model.channels ?? []).length ? model.channels?.map((item) => {
                    const state = item.status !== "active" ? "disabled" : item.health?.state ?? "unknown";
                    const stateLabel = { healthy: "正常", open: "冷却中", half_open: "试探中", disabled: "已停用", unknown: "未知" }[state];
                    return <div className="relayChannelSummary" key={item.channelId}>
                      <span className="relayChannelName" title={item.name}>{item.name}</span>
                      <span className="relayChannelShare" aria-label={`请求占比 ${formatSharePercent(channelSharePercent(model.channels ?? [], item.channelId))}`}>{formatSharePercent(channelSharePercent(model.channels ?? [], item.channelId))}</span>
                      <span className={`relayChannelHealth ${state}`} title={channelHealthDescription(item)} aria-label={channelHealthDescription(item)}>{stateLabel}</span>
                    </div>;
                  }) : <span className="relayChannelEmpty">未配置渠道</span>}
                </div>
                <label className="relaySwitch">
                  <input
                    aria-label={`启用${model.displayName}`}
                    type="checkbox"
                    checked={model.enabled}
                    disabled={!activeProjectName || busy === `project-model:${model.model}`}
                    onChange={(event) =>
                      changeModelEnabled(model, event.target.checked)
                    }
                  />
                  <span aria-hidden="true">
                    <i />
                  </span>
                  <em>
                    {busy === `project-model:${model.model}`
                      ? "保存中"
                      : model.enabled
                        ? "已启用"
                        : "未启用"}
                  </em>
                </label>
              </article>
            );
          })}
          {!loading && catalog.length > 0 && models.length === 0 && (
            <div className="emptyRow">
              目录已加载，但项目模型状态为空，请刷新重试。
            </div>
          )}
          {!loading && models.length > 0 && filteredModels.length === 0 && (
            <div className="emptyRow">没有符合当前筛选条件的模型。</div>
          )}
        </div>
      </section>

      <section className="panel relayUsagePanel">
        <div className="panelHead">
          <div>
            <div className="relaySectionLabel">
              <Activity size={14} />
              可观测性
            </div>
            <h3>中转用量与任务</h3>
            <p>
              只记录供应商真实返回的 Token、图片数和视频时长；未知值保持为空。
            </p>
          </div>
          <button
            className="iconButton"
            onClick={() => void loadProject()}
            disabled={loading}
            aria-label="刷新中转用量"
          >
            <RefreshCw size={16} className={loading ? "spin" : ""} />
          </button>
        </div>
        <div className="relayFilters">
          <select
            aria-label="按模型筛选"
            value={modelFilter}
            onChange={(event) => setModelFilter(event.target.value)}
          >
            <option value="">全部模型</option>
            {catalog.map((model) => (
              <option key={model.id} value={model.id}>
                {model.displayName}
              </option>
            ))}
          </select>
          <select
            aria-label="按供应商筛选"
            value={providerFilter}
            onChange={(event) => setProviderFilter(event.target.value)}
          >
            <option value="">全部供应商</option>
            {Object.entries(providerLabel).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <input
            aria-label="用量开始时间"
            type="datetime-local"
            value={startTime}
            onChange={(event) => setStartTime(event.target.value)}
          />
          <input
            aria-label="用量结束时间"
            type="datetime-local"
            value={endTime}
            onChange={(event) => setEndTime(event.target.value)}
          />
        </div>
        <section className="relayChannelStats" aria-label="渠道调用表现">
          <div className="relayChannelStatsHead">
            <div>
              <strong>渠道调用表现</strong>
              <small>统计当前筛选范围内实际发往供应商的调用；未知结果不计入成功率，异步任务按供应商是否接受提交计算。</small>
            </div>
          </div>
          <div className="dataTable relayUsageTable relayChannelStatsTable">
            <div className="tableRow tableHead">
              <span>实际渠道</span>
              <span>供应商</span>
              <span>调用数</span>
              <span>成功率</span>
              <span>未知结果</span>
              <span>平均响应</span>
            </div>
            {channelStats.map((item) => (
              <div className="tableRow" key={item.channelId}>
                <b data-label="实际渠道">{item.channelName || "未知渠道"}</b>
                <span data-label="供应商">{providerLabel[item.provider] || item.provider}</span>
                <span data-label="调用数">{item.requestCount}</span>
                <span data-label="成功率">{item.successRate == null ? "暂无明确结果" : `${item.successRate.toFixed(2).replace(/\.?0+$/, "")}%`}</span>
                <span data-label="未知结果">{item.unknownCount}</span>
                <span data-label="平均响应">{item.averageResponseMs == null ? "—" : `${item.averageResponseMs} ms`}</span>
              </div>
            ))}
            {!loading && !channelStats.length && (
              <div className="emptyRow">当前筛选条件下暂无渠道调用记录。</div>
            )}
          </div>
        </section>
        <div className="dataTable relayUsageTable">
          <div className="tableRow tableHead">
            <span>时间</span>
            <span>模型 / 供应商</span>
            <span>实际渠道</span>
            <span>业务 Key</span>
            <span>真实用量</span>
            <span>状态</span>
          </div>
          {usage.map((item) => (
            <div className="tableRow" key={item.id}>
              <span data-label="时间">{item.createdAt}</span>
              <div data-label="模型 / 供应商">
                <b>{item.model}</b>
                <small>{providerLabel[item.provider] || item.provider}</small>
              </div>
              <span data-label="实际渠道">{item.channelName || "未知渠道"}</span>
              <code data-label="业务 Key">
                {apiKeys.find((key) => key.id === item.apiKeyId)?.name ||
                  item.apiKeyId.slice(0, 8)}
              </code>
              <span data-label="真实用量">
                {item.inputTokens != null || item.outputTokens != null
                  ? `${item.inputTokens ?? "—"} / ${item.outputTokens ?? "—"} tokens`
                  : item.generatedImages != null
                    ? `${item.generatedImages} 张图片`
                    : item.totalTokens != null
                      ? `${item.totalTokens} tokens（总量）`
                    : item.videoSeconds != null
                      ? `${item.videoSeconds} 秒视频`
                      : item.inputCharacters != null
                        ? `${item.inputCharacters} 字符`
                        : item.audioSeconds != null
                          ? `${item.audioSeconds} 秒音频`
                          : "未返回"}
                <small>供应商用量（诊断）</small>
                {item.platformMeasurement && (
                  <small>
                    平台计量{item.platformMeasurement.method.startsWith("shadow_") ? "（影子，未计费）" : ""}
                    {`  /  ${item.platformMeasurement.meterVersion}`}
                    {item.platformMeasurement.tokenizerVersion ? `  /  ${item.platformMeasurement.tokenizerVersion}` : ""}
                    {item.platformMeasurement.status === "pending" ? "  /  待核算" : ""}
                    {Object.entries(item.platformMeasurement.metrics).map(([name, value]) => {
                      const labels: Record<string, string> = {
                        input_tokens: "输入 Token", output_tokens: "输出 Token", total_tokens: "总 Token",
                        generated_images: "图片", video_seconds: "视频秒数", audio_seconds: "音频秒数",
                        input_characters: "输入字符",
                      };
                      return `  /  ${labels[name] ?? name} ${value}`;
                    })}
                  </small>
                )}
              </span>
              <i className={item.status} data-label="状态">{item.status}</i>
            </div>
          ))}
          {!loading && !usage.length && (
            <div className="emptyRow">当前筛选条件下暂无中转用量。</div>
          )}
        </div>
        <div className="relayTaskStrip">
          <Activity size={15} />
          <span>最近任务</span>
          {tasks.slice(0, 8).map((task) => (
            <code key={task.id}>
              {task.model}  /  {task.status}
              {task.progress != null ? ` ${task.progress}%` : ""}
            </code>
          ))}
          {!tasks.length && <small>暂无异步任务</small>}
        </div>
      </section>
    </div>
  );
}
