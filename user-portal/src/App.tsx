import {
  ArrowLeft,
  ArrowUp,
  AtSign,
  AudioLines,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  Clock3,
  Download,
  Image as ImageIcon,
  KeyRound,
  Layers3,
  LoaderCircle,
  LogOut,
  MessageCirclePlus,
  PauseCircle,
  Pencil,
  Play,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trash2,
  Video,
  WandSparkles,
  X,
} from "lucide-react";
import { type ReactNode, lazy, Suspense, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import site from "./site-brand.json";
import { StudioKeyPicker } from "./StudioKeyPicker";
import { useStudioConnection } from "./use-studio-connection";
import AssetLibrary from "./AssetLibrary";
import ModelPlayground from "./ModelPlayground";
import RecoveryNotice from "./RecoveryNotice";
import VideoSafetyField from "./VideoSafetyField";
import type { AssetPromptEditorHandle, AssetPromptValue } from "./AssetPromptEditor";
import {
  EMBEDDED as embedded,
  apiKeyFingerprint,
  type ToolConnection,
  LOCAL_LAB,
  type VideoModelOption,
  assetContentItem,
  assetReferenceLabel,
  assetTypeOf,
  cancelVideoTask,
  VideoSubmissions,
  getLastFrameUrl,
  getVideoTask,
  getVideoUrl,
  isAssetActive,
  requiresVideoIdentifier,
  videoLimits,
  videoIdentifierError,
  VideoIdentifierInputError,
  VideoIdentifierRateLimitError,
  videoTaskErrorMessage,
  TemporaryReadError,
  type Asset,
  type VideoTask,
} from "./api";

type Workspace = "create" | "library" | "models" | "tasks";
type BusyAction = "generate" | "query" | "cancel" | null;
type TaskAsset = Pick<Asset, "id" | "groupId" | "name" | "status" | "assetType" | "previewUrl">;

type TaskRecord = {
  id: string;
  createdAt: number;
  prompt: string;
  promptDocument?: string;
  assetName?: string;
  assetNames?: string[];
  assets?: TaskAsset[];
  model?: string;
  ratio?: string;
  duration?: number;
  durationMode?: "seconds" | "smart";
  resolution?: string;
  generationCount?: number;
  generateAudio?: boolean;
  status?: string;
  videoUrl?: string;
  lastFrameUrl?: string;
};

const AssetPromptEditor = lazy(() => import("./AssetPromptEditor"));
const HISTORY_PREFIX = "avatar-studio:task-ids:v2";
const ACTIVE_STATUSES = new Set(["queued", "pending", "running", "processing"]);
const SUCCESS_STATUSES = new Set(["succeeded", "success", "completed", "done"]);
const FAILED_STATUSES = new Set(["failed", "error"]);
const TASK_REFRESH_BATCH_SIZE = 4;
const RATIO_OPTIONS = ["21:9", "16:9", "4:3", "1:1", "3:4", "9:16", "adaptive"] as const;

const workspaceItems: Array<{ id: Workspace; label: string; icon: typeof WandSparkles }> = [
  { id: "create", label: "视频生成", icon: WandSparkles },
  { id: "library", label: "素材库", icon: Layers3 },
  { id: "models", label: "模型测试", icon: Sparkles },
  { id: "tasks", label: "任务记录", icon: Clock3 },
];

function readTaskAssets(value: unknown): TaskAsset[] | undefined {
  if (!Array.isArray(value)) return undefined;
  const assets = value.flatMap((item): TaskAsset[] => {
    if (!item || typeof item !== "object" || !("id" in item) || typeof item.id !== "string") return [];
    const asset = item as Partial<TaskAsset> & { id: string };
    return [{
      id: asset.id,
      groupId: typeof asset.groupId === "string" ? asset.groupId : "",
      name: typeof asset.name === "string" ? asset.name : "参考素材",
      status: typeof asset.status === "string" ? asset.status : "Active",
      assetType: asset.assetType === "Video" || asset.assetType === "Audio" ? asset.assetType : "Image",
      previewUrl: typeof asset.previewUrl === "string" ? asset.previewUrl : "",
    }];
  });
  return assets.length ? assets : undefined;
}

function taskHistoryKey(apiKey: ToolConnection) {
  return `${HISTORY_PREFIX}:${apiKeyFingerprint(apiKey)}`;
}

function readTaskHistory(apiKey: ToolConnection): TaskRecord[] {
  if (!apiKey) return [];
  try {
    const parsed = JSON.parse(localStorage.getItem(taskHistoryKey(apiKey)) || "[]") as unknown;
    const source = Array.isArray(parsed)
      ? parsed
      : parsed && typeof parsed === "object" && "items" in parsed && Array.isArray(parsed.items)
        ? parsed.items
        : [];
    return source.flatMap((item): TaskRecord[] => {
      if (typeof item === "string") return [{ id: item, createdAt: 0, prompt: "历史视频任务" }];
      if (!item || typeof item !== "object" || !("id" in item) || typeof item.id !== "string") return [];
      const record = item as Partial<TaskRecord> & { id: string };
      return [{
        id: record.id,
        createdAt: typeof record.createdAt === "number" ? record.createdAt : 0,
        prompt: typeof record.prompt === "string" && record.prompt ? record.prompt : "历史视频任务",
        promptDocument: typeof record.promptDocument === "string" ? record.promptDocument : undefined,
        assetName: typeof record.assetName === "string" ? record.assetName : undefined,
        assetNames: Array.isArray(record.assetNames) ? record.assetNames.filter((name): name is string => typeof name === "string") : undefined,
        assets: readTaskAssets(record.assets),
        model: typeof record.model === "string" ? record.model : undefined,
        ratio: typeof record.ratio === "string" ? record.ratio : undefined,
        duration: typeof record.duration === "number" ? record.duration : undefined,
        durationMode: record.durationMode === "smart" ? "smart" : "seconds",
        resolution: typeof record.resolution === "string" ? record.resolution : undefined,
        generationCount: typeof record.generationCount === "number" ? record.generationCount : undefined,
        generateAudio: typeof record.generateAudio === "boolean" ? record.generateAudio : undefined,
        status: typeof record.status === "string" ? record.status : undefined,
        videoUrl: typeof record.videoUrl === "string" ? record.videoUrl : undefined,
        lastFrameUrl: typeof record.lastFrameUrl === "string" ? record.lastFrameUrl : undefined,
      }];
    }).slice(0, 20);
  } catch {
    return [];
  }
}

function readConversation(scope: string, history: TaskRecord[]) {
  try {
    const ids = JSON.parse(sessionStorage.getItem("star-studio:conversation:" + scope) || "[]");
    return Array.isArray(ids) ? ids.filter((id): id is string => history.some(item => item.id === id)).slice(-20) : [];
  } catch { return []; }
}

function taskLabel(status?: string) {
  const value = status?.toLowerCase() || "idle";
  if (value === "queued" || value === "pending") return "排队中";
  if (value === "running" || value === "processing") return "生成中";
  if (SUCCESS_STATUSES.has(value)) return "已完成";
  if (FAILED_STATUSES.has(value)) return "生成失败";
  if (value === "cancelled" || value === "canceled") return "已取消";
  return status || "等待查询";
}

function taskTone(status?: string) {
  const value = status?.toLowerCase() || "";
  if (SUCCESS_STATUSES.has(value)) return "success";
  if (FAILED_STATUSES.has(value)) return "error";
  if (ACTIVE_STATUSES.has(value)) return "active";
  return "muted";
}

function progressFor(status?: string, serverProgress?: number) {
  if (typeof serverProgress === "number") {
    return Math.max(0, Math.min(100, serverProgress <= 1 ? serverProgress * 100 : serverProgress));
  }
  const value = status?.toLowerCase();
  if (value === "queued" || value === "pending") return 22;
  if (value === "running" || value === "processing") return 68;
  if (value && (SUCCESS_STATUSES.has(value) || FAILED_STATUSES.has(value))) return 100;
  return 0;
}

function formatTaskTime(value: number, withDate = false) {
  if (!value) return "较早创建";
  return new Intl.DateTimeFormat("zh-CN", withDate
    ? { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }
    : { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

function modelLabel(model?: string) {
  return model || "历史任务";
}

function StudioDialog({ title, className, action, onClose, children }: {
  title: string;
  className: string;
  action: ReactNode;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = dialogRef.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className={`studioDialog ${className}`}
      aria-label={title}
      onCancel={onClose}
      onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}
    >
      <header>
        <h2>{title}</h2>
        <button type="button" className="primaryButton" onClick={onClose}><Check size={18} />{action}</button>
      </header>
      <div className="dialogBody">{children}</div>
    </dialog>
  );
}

async function fetchTaskStatuses(ids: string[], apiKey: ToolConnection) {
  const results: PromiseSettledResult<VideoTask>[] = [];
  for (let index = 0; index < ids.length; index += TASK_REFRESH_BATCH_SIZE) {
    const batch = ids.slice(index, index + TASK_REFRESH_BATCH_SIZE);
    results.push(...await Promise.allSettled(batch.map((id) => getVideoTask(id, apiKey))));
  }
  return results;
}

// Only status reads are safe to repeat. Fetch rejects with TypeError when offline.
function needsReadRetry(results: PromiseSettledResult<VideoTask>[]) {
  return results.some(result => result.status === "rejected" &&
    (result.reason instanceof TemporaryReadError || result.reason instanceof TypeError));
}

function StatusBadge({ status }: { status?: string }) {
  const tone = taskTone(status);
  return (
    <span className={`officialStatus ${tone}`}>
      {tone === "active" ? <LoaderCircle size={13} className="spin" /> : null}
      {tone === "success" ? <CircleCheck size={13} /> : null}
      {tone === "error" ? <CircleAlert size={13} /> : null}
      {taskLabel(status)}
    </span>
  );
}

function PromptWithMentions({ text }: { text: string }) {
  return <>{text.split(/((?:图片|视频|音频)\d+)/g).map((part, index) => /^(?:图片|视频|音频)\d+$/.test(part)
    ? <span className="inlineMention" key={`${part}-${index}`}>@{part}</span>
    : <span key={`${part}-${index}`}>{part}</span>)}</>;
}

function AssetReferencePreview({ asset }: { asset: TaskAsset | Asset }) {
  const assetType = assetTypeOf(asset);
  if (assetType === "Audio") return <div className="referenceMediaFallback audio"><AudioLines size={22} /></div>;
  if (assetType === "Video") {
    return asset.previewUrl
      ? <video src={asset.previewUrl} muted playsInline preload="metadata" />
      : <div className="referenceMediaFallback video"><Video size={22} /></div>;
  }
  return asset.previewUrl
    ? <img src={asset.previewUrl} alt="" />
    : <div className="referenceMediaFallback image"><ImageIcon size={20} /></div>;
}

function ResultPanel({ task, busy, onRefresh, onCancel }: {
  task: VideoTask | null;
  busy: BusyAction;
  onRefresh: (id: string) => void;
  onCancel: () => void;
}) {
  if (!task) return (
    <section className="resultPanel resultPlaceholder">
      <div className="officialEmpty"><Video size={32} /><b>选择任务查看生成结果</b></div>
    </section>
  );
  const outputUrl = getVideoUrl(task);
  const lastFrameUrl = getLastFrameUrl(task);
  const active = ACTIVE_STATUSES.has(task.status.toLowerCase());
  const progress = progressFor(task.status, task.progress);
  return (
    <section className="resultPanel" id="task-result" aria-labelledby="result-title" tabIndex={-1}>
      <div className="sectionTitleRow">
        <div><h2 id="result-title">生成结果</h2><p>任务状态会自动刷新，完成后可直接预览和下载。</p></div>
        <StatusBadge status={task.status} />
      </div>
      <div className="resultContent">
        <div className="officialPreview">
          {outputUrl ? <ResultVideo url={outputUrl} poster={lastFrameUrl} /> : <div className="officialPreviewEmpty">{active ? <LoaderCircle size={32} className="spin" /> : <Video size={32} />}<b>{taskLabel(task.status)}</b><span>{active ? "正在生成视频，请稍候" : "暂时没有可预览的视频"}</span></div>}
        </div>
        <div className="resultMeta">
          <div className="progressHeader"><span>{taskLabel(task.status)}</span><b>{Math.round(progress)}%</b></div>
          <div className={`progressTrack ${active ? "isMoving" : ""}`}><span style={{ width: `${progress}%` }} /></div>
          {task.error ? <div className="taskError" role="alert"><CircleAlert size={16} /><span><b>视频生成失败</b>{videoTaskErrorMessage(task.error)}</span></div> : null}
          <div className="taskActions">
            <button type="button" className="secondaryButton" disabled={busy === "query"} onClick={() => onRefresh(task.id)}>{busy === "query" ? <LoaderCircle size={15} className="spin" /> : <RefreshCw size={15} />}刷新</button>
            {active ? <button type="button" className="dangerButton" disabled={busy === "cancel"} onClick={onCancel}>{busy === "cancel" ? <LoaderCircle size={15} className="spin" /> : <PauseCircle size={15} />}取消任务</button> : null}
            {outputUrl ? <a className="downloadButton" href={outputUrl} download target="_blank" rel="noreferrer"><Download size={15} />下载视频</a> : null}
          </div>
        </div>
      </div>
    </section>
  );
}

function VideoSettingsPanel({
  videos, model,
  ratio,
  resolution,
  duration,
  durationMode,
  generateAudio,
  generationCount,
  onRatioChange,
  onResolutionChange,
  onDurationChange,
  onDurationModeChange,
  onAudioChange,
  onGenerationCountChange,
  onClose,
}: {
  videos: VideoModelOption[];
  model: string;
  ratio: string;
  resolution: string;
  duration: number;
  durationMode: "seconds" | "smart";
  generateAudio: boolean;
  generationCount: number;
  onRatioChange: (value: string) => void;
  onResolutionChange: (value: string) => void;
  onDurationChange: (value: number) => void;
  onDurationModeChange: (value: "seconds" | "smart") => void;
  onAudioChange: (value: boolean) => void;
  onGenerationCountChange: (value: number) => void;
  onClose: () => void;
}) {
  const { resolutions, durationMax } = videoLimits(model, videos);
  const durations = Array.from({ length: durationMax - 3 }, (_, index) => index + 4);
  return (
    <StudioDialog className="videoSettingsPopover" title="视频生成设置" action="完成" onClose={onClose}>
      <section className="settingsSection">
        <h3>视频比例</h3>
        <div className="ratioSettingsGrid">
          {RATIO_OPTIONS.map((value) => <button type="button" key={value} className={ratio === value ? "selected" : ""} aria-pressed={ratio === value} onClick={() => onRatioChange(value)}>
            <span className={`ratioShape ${value === "adaptive" ? "adaptive" : ""}`} style={{ aspectRatio: value === "adaptive" ? "1 / 1" : value.replace(":", " / ") }}>{value === "adaptive" ? <WandSparkles size={12} /> : null}</span>
            <b>{value === "adaptive" ? "智能" : value}</b>
          </button>)}
        </div>
      </section>
      <section className="settingsSection">
        <h3>分辨率</h3>
        <div className="settingsSegments resolutionSegments">
          {resolutions.map((value) => <button type="button" key={value} className={resolution === value ? "selected" : ""} aria-pressed={resolution === value} onClick={() => onResolutionChange(value)}>{value.toUpperCase()}</button>)}
        </div>
      </section>
      <section className="settingsSection">
        <h3>视频时长</h3>
        <div className="settingsSegments"><button type="button" className={durationMode === "seconds" ? "selected" : ""} aria-pressed={durationMode === "seconds"} onClick={() => onDurationModeChange("seconds")}>按秒数</button><button type="button" className={durationMode === "smart" ? "selected" : ""} aria-pressed={durationMode === "smart"} onClick={() => onDurationModeChange("smart")}>智能时长</button></div>
        {durationMode === "seconds" ? <div className="durationStrip">{durations.map((value) => <button type="button" key={value} className={duration === value ? "selected" : ""} aria-pressed={duration === value} onClick={() => onDurationChange(value)}>{value}s</button>)}</div> : <p className="smartDurationNote">由模型根据画面内容自动决定合适时长</p>}
      </section>
      <section className="settingsSection">
        <h3>输出声音</h3>
        <div className="settingsSegments"><button type="button" className={generateAudio ? "selected" : ""} aria-pressed={generateAudio} onClick={() => onAudioChange(true)}>开</button><button type="button" className={!generateAudio ? "selected" : ""} aria-pressed={!generateAudio} onClick={() => onAudioChange(false)}>关</button></div>
      </section>
      <section className="settingsSection">
        <h3>选择生成数量</h3>
        <div className="countSegments">{Array.from({ length: 8 }, (_, index) => index + 1).map((value) => <button type="button" key={value} className={generationCount === value ? "selected" : ""} aria-pressed={generationCount === value} onClick={() => onGenerationCountChange(value)}>{value}</button>)}</div>
      </section>
    </StudioDialog>
  );
}

function ConversationTaskCard({ record, task, busy, onOpen, onRefresh, onCancel }: {
  record: TaskRecord;
  task?: VideoTask;
  busy: BusyAction;
  onOpen: () => void;
  onRefresh: () => void;
  onCancel: () => void;
}) {
  const status = task?.status || record.status || "queued";
  const active = ACTIVE_STATUSES.has(status.toLowerCase());
  const failed = FAILED_STATUSES.has(status.toLowerCase());
  const videoUrl = getVideoUrl(task || null) || record.videoUrl || "";
  const poster = getLastFrameUrl(task || null) || record.lastFrameUrl || "";
  const progress = progressFor(status, task?.progress);
  const assetCount = record.assets?.length || record.assetNames?.length || (record.assetName ? 1 : 0);
  return (
    <article className="conversationTask">
      <div className="conversationPromptLine"><PromptWithMentions text={record.prompt} /></div>
      <div className="conversationMetaChips">
        <span><Video size={13} />{assetCount ? "参考生成" : "文本生成"}</span>
        <span>{(record.resolution || "720p").toUpperCase()}</span><span>{record.ratio === "adaptive" ? "智能比例" : record.ratio || "16:9"}</span><span>{record.durationMode === "smart" ? "智能时长" : `${record.duration || 5}秒`}</span>
        {assetCount ? <span>{assetCount}个素材</span> : null}<span>{record.generateAudio === false ? "无声" : "有声"}</span><span>{record.generationCount || 1}条</span>
        <span className="modelChip">{modelLabel(record.model)}</span>
      </div>
      {videoUrl ? (
        <button type="button" className="conversationVideoOpen" onClick={onOpen} aria-label="打开视频详情">
          <video src={videoUrl} muted playsInline preload="metadata" poster={poster || undefined} />
          <span className="openVideoHint"><Play size={18} fill="currentColor" />查看视频详情</span>
        </button>
      ) : !active && !failed ? (
        <div className="conversationVideoStage">
          <div className="stageStatus"><Video size={30} /><b>{taskLabel(status)}</b><small>暂时没有可预览的视频</small></div>
        </div>
      ) : (
        <div className={`conversationVideoStage ${failed ? "failed" : "running"}`}>
          <span className="stageProgressBadge">{failed ? "生成失败" : `${Math.round(progress)}% 生成中`}</span>
          <div className="stageStatus">
            {failed ? <CircleAlert size={30} /> : <LoaderCircle size={32} className="spin" />}
            <b>{taskLabel(status)}</b>
            <small>{failed ? videoTaskErrorMessage(task?.error) : "正在生成视频，完成后会自动显示"}</small>
          </div>
          {!failed ? <div className="stageProgressTrack"><span style={{ width: `${progress}%` }} /></div> : null}
        </div>
      )}
      <div className="conversationTaskActions">
        <StatusBadge status={status} />
        <button type="button" disabled={busy === "query"} onClick={onRefresh}><RefreshCw size={14} />刷新</button>
        {active ? <button type="button" className="cancelInline" disabled={busy === "cancel"} onClick={onCancel}><PauseCircle size={14} />取消</button> : null}
        {videoUrl ? <a href={videoUrl} download target="_blank" rel="noreferrer"><Download size={14} />下载</a> : null}
      </div>
    </article>
  );
}

function ResultVideo({ url, poster, autoPlay }: { url: string; poster?: string; autoPlay?: boolean }) {
  const [failed, setFailed] = useState("");
  return <>
    <video src={url} controls autoPlay={autoPlay} playsInline preload="metadata" poster={poster || undefined}
      onError={() => setFailed(url)} onLoadedData={() => setFailed("")} />
    {failed === url && <p role="alert">视频加载失败，链接可能已过期。请刷新任务状态后重试。</p>}
  </>;
}

function VideoDetailView({ record, task, onBack, onRegenerate, onEdit, onRemove }: {
  record: TaskRecord;
  task?: VideoTask;
  onBack: () => void;
  onRegenerate: () => void;
  onEdit: () => void;
  onRemove: () => void;
}) {
  const videoUrl = getVideoUrl(task || null) || record.videoUrl || "";
  const poster = getLastFrameUrl(task || null) || record.lastFrameUrl || "";
  const status = task?.status || record.status;
  return (
    <section className="videoDetailShell" aria-label="视频详情">
      <div className="videoDetailCanvas">
        <div className="videoDetailToolbar">
          <button type="button" onClick={onBack}><ArrowLeft size={18} />返回</button>
          <div>
            {videoUrl ? <a href={videoUrl} download target="_blank" rel="noreferrer" aria-label="下载视频"><Download size={18} /></a> : null}
            <button type="button" onClick={onRemove} aria-label="从记录中移除"><Trash2 size={18} /></button>
          </div>
        </div>
        <div className="videoDetailPlayer">
          {videoUrl ? <ResultVideo url={videoUrl} poster={poster} autoPlay /> : <div className="officialPreviewEmpty"><LoaderCircle size={34} className="spin" /><b>{taskLabel(status)}</b><span>视频生成完成后将在这里播放</span></div>}
        </div>
      </div>
      <aside className="videoDetailSidebar">
        <div className="detailModel"><span><Video size={19} /></span><div><b>{modelLabel(record.model)}</b><small>{formatTaskTime(record.createdAt, true)}</small></div><StatusBadge status={status} /></div>
        <div className="detailSection"><h2>创意描述（Prompt）</h2><p><PromptWithMentions text={record.prompt} /></p></div>
        {record.assets?.length ? <div className="detailAssets">{record.assets.map((asset) => <div key={asset.id}><AssetReferencePreview asset={asset} /><span>{assetReferenceLabel(asset, record.assets || [])}</span></div>)}</div> : null}
        <div className="detailTags"><span>{(record.resolution || "720p").toUpperCase()}</span><span>{record.ratio === "adaptive" ? "智能比例" : record.ratio || "16:9"}</span><span>{record.durationMode === "smart" ? "智能时长" : `${record.duration || 5}秒`}</span><span>{record.generateAudio === false ? "无声" : "有声"}</span></div>
        <div className="detailSection detailInvocation"><h2>调用说明</h2><dl><dt>任务状态</dt><dd>{taskLabel(status)}</dd><dt>Task ID</dt><dd>{record.id}</dd></dl></div>
        <div className="detailBottomActions"><button type="button" onClick={onRegenerate}><RotateCcw size={15} />重新生成</button><button type="button" onClick={onEdit}><Pencil size={15} />重新编辑</button></div>
      </aside>
    </section>
  );
}

function currentView(): Workspace {
  if (LOCAL_LAB) return "models";
  const view = new URLSearchParams(window.location.search).get("view");
  return workspaceItems.find(item => item.id === view)?.id ?? "create";
}

function App() {
  const session = useStudioConnection();
  const { connected, workspace: owner, disconnect } = session;
  const [requested, setView] = useState<Workspace>(currentView);
  const videoEnabled = Boolean(connected?.videos.length);
  const view = !videoEnabled && (requested === "create" || requested === "tasks") ? "models" : requested;
  const [navigation, setNavigation] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  useEffect(() => {
    const restore = () => {
      setView(currentView());
      setNavigation(n => n + 1);
    };
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, []);
  function changeView(next: Workspace) {
    if (!LOCAL_LAB && next !== view) window.history.pushState(null, "", "?view=" + next);
    setView(next);
    setNavigation(n => n + 1);
  }
  const destination = workspaceItems.find(item => item.id === view)!.label;
  const choice = connected?.choice;
  return <div className={connected ? "officialShell" : "loginShell"}>
    <header className="officialHeader">
      <a className="officialBrand" href={embedded || LOCAL_LAB ? "/workspace/" : "#main"}
        onClick={() => { if (!embedded && !LOCAL_LAB && connected) changeView("create"); }}>
        <img width="32" height="32" src={import.meta.env.BASE_URL + "star-proxy.svg"} alt="" />
        <b>{site.name}<small lang="en">{site.alternateName}</small></b>
      </a>
      {(connected || embedded) && <nav className="officialNav" aria-label="创作空间功能">
        {workspaceItems.filter(({ id }) => LOCAL_LAB ? id === "models" : videoEnabled || (id !== "create" && id !== "tasks")).map(({ id, label, icon: Icon }) => (
          <button key={id} type="button" aria-current={view === id ? "page" : undefined} onClick={() => changeView(id)}>
            {!embedded && <Icon size={18} />}{label}
          </button>
        ))}
      </nav>}
      <div className="sessionControl">
        {embedded && <a href="/workspace/app/" title={owner?.name}>
          {owner && <span className="accountMark" aria-label={"已登录 " + owner.name}>{owner.name[0].toUpperCase()}</span>}返回工作台</a>}
        {connected && (choice
          ? <button type="button" disabled={submitting} onClick={disconnect} aria-label={"切换业务 Key，当前为" + choice.name} title={choice.name + " · " + choice.keyPrefix}>
              <KeyRound size={15} /><span className="keyLabel">{choice.name}</span><span>切换<span className="keySwitchSuffix"> Key</span></span></button>
          : <button type="button" disabled={submitting} onClick={disconnect} aria-label="退出创作空间"><LogOut size={15} />断开</button>)}
      </div>
    </header>
    {connected ? <Tools key={connected.access.requestScope} connected={connected} setSubmitting={setSubmitting}
      workspace={view} navigation={navigation} changeView={changeView} /> :
      <main id="login" className="loginMain"><StudioKeyPicker session={session} destination={destination} view={view} /></main>}
    <footer className="officialFooter"><span>{site.name} · 创作空间</span><p>项目数据按权限隔离</p></footer>
  </div>;
}

function Tools({ workspace, navigation, changeView, connected, setSubmitting }: {
  setSubmitting: (value: boolean) => void;
  workspace: Workspace;
  navigation: number;
  changeView: (view: Workspace) => void;
  connected: NonNullable<ReturnType<typeof useStudioConnection>["connected"]>;
}) {
  const normalizedKey = connected.access;
  const { pending } = connected;
  const { entries, warning } = useSyncExternalStore(pending.subscribe, pending.snapshot);
  const recovery = connected.videos.length && entries.create?.restored ? entries.create : undefined;
  const draft = recovery?.draft.kind === "create" ? recovery.draft : undefined;
  const [previousNavigation, setPreviousNavigation] = useState(navigation);
  const [prompt, setPrompt] = useState(draft?.prompt ?? "");
  const [promptDocument, setPromptDocument] = useState(draft?.promptDocument ?? "");
  const [mentionedAssetIds, setMentionedAssetIds] = useState<string[]>([]);
  const [selectedAssets, setSelectedAssets] = useState<Asset[]>(draft?.assets ?? []);
  const [assetPickerOpen, setAssetPickerOpen] = useState(false);
  const videos = connected.videos;
  const defaultModel = videos[0]?.id ?? "";
  const [model, setModel] = useState(draft?.model || defaultModel);
  const [arkVideoSafetyRequired, setArkVideoSafetyRequired] = useState(
    connected.safetyRequired || !!draft?.needsIdentifier ||
      (entries.video?.draft.kind === "video" && entries.video.draft.needsIdentifier),
  );
  const [safetyIdentifier, setSafetyIdentifier] = useState("");
  const [identifierIssue, setIdentifierIssue] = useState<VideoIdentifierInputError | null>(null);
  const [ratio, setRatio] = useState(draft?.ratio ?? "16:9");
  const [resolution, setResolution] = useState(draft?.resolution ?? "720p");
  const [duration, setDuration] = useState(String(draft?.duration ?? 5));
  const [durationMode, setDurationMode] = useState<"seconds" | "smart">(draft && draft.duration == null ? "smart" : "seconds");
  const [generateAudio, setGenerateAudio] = useState(draft?.generateAudio ?? true);
  const [generationCount, setGenerationCount] = useState(recovery?.remaining ?? 1);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [currentTask, setCurrentTask] = useState<VideoTask | null>(null);
  const [taskHistory, setTaskHistory] = useState(() => videos.length ? readTaskHistory(normalizedKey) : []);
  const [taskSnapshots, setTaskSnapshots] = useState<Record<string, VideoTask>>({});
  const [conversationTaskIds, setConversationTaskIds] = useState(() => readConversation(normalizedKey.scope, taskHistory));
  const [conversationVersion, setConversationVersion] = useState(0);
  const [detailTaskId, setDetailTaskId] = useState<string | null>(null);
  const [historyRefreshing, setHistoryRefreshing] = useState(false);
  const [historyRefreshToken, setHistoryRefreshToken] = useState(0);
  const [busy, setBusy] = useState<BusyAction>(null);
  useEffect(() => {
    if (busy !== "generate") return;
    setSubmitting(true);
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => {
      setSubmitting(false);
      window.removeEventListener("beforeunload", warn);
    };
  }, [busy, setSubmitting]);
  const [error, setError] = useState("");
  const [risk, setRisk] = useState(normalizedKey.riskMessage ?? "");
  useEffect(() => {
    normalizedKey.onRisk = setRisk;
    return () => { delete normalizedKey.onRisk; };
  }, [normalizedKey]);
  const [notice, setNotice] = useState(connected.warning ?? "");
  const errorBanner = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (error) errorBanner.current?.scrollIntoView?.({ block: "nearest" });
  }, [error]);

  const hasPrompt = prompt.trim().length >= 2;
  const identifierProblem = identifierIssue?.message || videoIdentifierError(safetyIdentifier);
  const videoSafety = {
    required: arkVideoSafetyRequired,
    value: safetyIdentifier,
    issue: identifierIssue,
    problem: identifierProblem,
    correctionLabel: identifierProblem ? (safetyIdentifier.trim() ? "核对脱敏 ID" : "补填脱敏 ID") : "",
    onChange: (value: string) => {
      setSafetyIdentifier(value);
      setIdentifierIssue(null);
    },
    onIssue: (issue = new VideoIdentifierInputError(identifierProblem)) => {
      setArkVideoSafetyRequired(true);
      setIdentifierIssue(issue);
    },
  };
  const needsIdentifier = requiresVideoIdentifier(model, arkVideoSafetyRequired, videos);
  const correctionLabel = needsIdentifier ? videoSafety.correctionLabel : "";
  const promptEditorRef = useRef<AssetPromptEditorHandle>(null);
  const composerRef = useRef<HTMLElement>(null);
  const selectedAssetsReady = selectedAssets.every(isAssetActive);
  const unusedAssetCount = selectedAssets.filter((asset) => !mentionedAssetIds.includes(asset.id)).length;
  const historyIds = useMemo(() => taskHistory.map((item) => item.id).join("\u0000"), [taskHistory]);
  const conversationIds = useMemo(() => conversationTaskIds.join("\u0000"), [conversationTaskIds]);
  const recordsById = useMemo(() => new Map(taskHistory.map((record) => [record.id, record])), [taskHistory]);
  const conversationRecords = useMemo(() => conversationTaskIds.flatMap((id) => {
    const record = recordsById.get(id);
    return record ? [record] : [];
  }), [conversationTaskIds, recordsById]);
  const detailRecord = detailTaskId ? recordsById.get(detailTaskId) : undefined;
  const [videoSubmissions] = useState(() => new VideoSubmissions(pending));
  useEffect(() => () => videoSubmissions.detach(), [videoSubmissions]);
  const detailReturnTop = useRef(0);
  const showingDetail = Boolean(detailRecord);
  if (navigation !== previousNavigation) {
    setPreviousNavigation(navigation);
    setDetailTaskId(null);
    setError("");
    setNotice("");
  }

  useEffect(() => {
    try {
      const key = "star-studio:conversation:" + normalizedKey.scope;
      if (conversationTaskIds.length) sessionStorage.setItem(key, JSON.stringify(conversationTaskIds.slice(-20)));
      else sessionStorage.removeItem(key);
    } catch { /* The active conversation remains available in memory. */ }
  }, [conversationTaskIds, normalizedKey]);

  useLayoutEffect(() => {
    // 确保切换后立即显示新页面，返回视频列表时保留进入详情前的位置。
    window.scrollTo({ top: showingDetail ? 0 : detailReturnTop.current, behavior: "instant" });
    if (!showingDetail) detailReturnTop.current = 0;
  }, [showingDetail, workspace]);

  function openDetail(id: string) {
    detailReturnTop.current = window.scrollY;
    setDetailTaskId(id);
  }

  const persistTaskHistory = useCallback((updater: TaskRecord[] | ((current: TaskRecord[]) => TaskRecord[])) => {
    setTaskHistory((current) => {
      const next = typeof updater === "function" ? updater(current) : updater;
      try { localStorage.setItem(taskHistoryKey(normalizedKey), JSON.stringify({ version: 6, items: next })); }
      catch { /* A denied or full storage must not interrupt polling. */ }
      return next;
    });
  }, [normalizedKey]);

  const updateRecordFromTask = useCallback((task: VideoTask, metadata?: Partial<TaskRecord>) => {
    if (!task.id) return;
    persistTaskHistory((current) => {
      const previous = current.find((item) => item.id === task.id);
      const record: TaskRecord = {
        id: task.id,
        createdAt: metadata?.createdAt || previous?.createdAt || (task.created_at ? task.created_at * 1000 : Date.now()),
        prompt: metadata?.prompt || previous?.prompt || "视频生成任务",
        promptDocument: metadata?.promptDocument ?? previous?.promptDocument,
        assetName: metadata?.assetName ?? previous?.assetName,
        assetNames: metadata?.assetNames ?? previous?.assetNames,
        assets: metadata?.assets ?? previous?.assets,
        model: metadata?.model ?? previous?.model ?? task.model,
        ratio: metadata?.ratio ?? previous?.ratio,
        duration: metadata?.duration ?? previous?.duration,
        durationMode: metadata?.durationMode ?? previous?.durationMode,
        resolution: metadata?.resolution ?? previous?.resolution,
        generationCount: metadata?.generationCount ?? previous?.generationCount,
        generateAudio: metadata?.generateAudio ?? previous?.generateAudio,
        status: task.status || previous?.status,
        videoUrl: getVideoUrl(task) || previous?.videoUrl,
        lastFrameUrl: getLastFrameUrl(task) || previous?.lastFrameUrl,
      };
      return [record, ...current.filter((item) => item.id !== task.id)].slice(0, 20);
    });
  }, [persistTaskHistory]);

  const applyTask = useCallback((task: VideoTask, fallbackId?: string, metadata?: Partial<TaskRecord>) => {
    const normalized = { ...task, id: task.id || fallbackId || "", status: task.status || "queued" };
    if (!normalized.id) return normalized;
    setCurrentTask(normalized);
    setTaskSnapshots((current) => ({ ...current, [normalized.id]: normalized }));
    updateRecordFromTask(normalized, metadata);
    return normalized;
  }, [updateRecordFromTask]);

  useEffect(() => {
    if (workspace !== "create" || !conversationIds) return undefined;
    let disposed = false;
    let timer: number | undefined;
    const ids = conversationIds.split("\u0000").filter(Boolean);
    let retries = 0;
    async function refreshConversation() {
      const activeIds = ids.filter((id) => {
        const status = taskSnapshots[id]?.status || recordsById.get(id)?.status;
        return !status || ACTIVE_STATUSES.has(status.toLowerCase());
      });
      if (!activeIds.length) return;
      const results = await fetchTaskStatuses(activeIds, normalizedKey);
      if (disposed) return;
      let hasActive = false;
      for (const result of results) {
        if (result.status !== "fulfilled") continue;
        const task = result.value;
        setTaskSnapshots((current) => ({ ...current, [task.id]: task }));
        updateRecordFromTask(task);
        if (currentTask?.id === task.id) setCurrentTask(task);
        if (ACTIVE_STATUSES.has(task.status.toLowerCase())) hasActive = true;
      }
      if (hasActive) timer = window.setTimeout(refreshConversation, 6000);
      else if (needsReadRetry(results)) {
        if (retries++ < 3) timer = window.setTimeout(refreshConversation, 6000 * retries);
        else setError("暂时无法更新视频进度，请稍后在任务记录中刷新。无需重新生成。");
      }
    }
    timer = window.setTimeout(refreshConversation, 4000);
    return () => {
      disposed = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [conversationIds, currentTask?.id, normalizedKey, recordsById, taskSnapshots, updateRecordFromTask, workspace]);

  useEffect(() => {
    if (workspace !== "tasks" || !historyIds) return undefined;
    let disposed = false;
    let timer: number | undefined;
    const ids = historyIds.split("\u0000").filter(Boolean);
    let retries = 0;
    async function refreshAll() {
      await Promise.resolve();
      if (!disposed) setHistoryRefreshing(true);
      const results = await fetchTaskStatuses(ids, normalizedKey);
      if (disposed) return;
      const snapshots: Record<string, VideoTask> = {};
      let hasActive = false;
      const successful: VideoTask[] = [];
      for (const result of results) {
        if (result.status !== "fulfilled") continue;
        const task = result.value;
        snapshots[task.id] = task;
        successful.push(task);
        if (ACTIVE_STATUSES.has(task.status.toLowerCase())) hasActive = true;
      }
      setTaskSnapshots((current) => ({ ...current, ...snapshots }));
      if (successful.length) {
        const successfulById = new Map(successful.map((task) => [task.id, task]));
        persistTaskHistory((current) => current.map((record) => {
          const task = successfulById.get(record.id);
          return task ? { ...record, status: task.status, videoUrl: getVideoUrl(task) || record.videoUrl, lastFrameUrl: getLastFrameUrl(task) || record.lastFrameUrl } : record;
        }));
      }
      setHistoryRefreshing(false);
      if (hasActive) timer = window.setTimeout(refreshAll, 10_000);
      else if (needsReadRetry(results)) {
        if (retries++ < 3) timer = window.setTimeout(refreshAll, 10_000 * retries);
        else setError("暂时无法更新任务记录，请稍后刷新。无需重新生成。");
      }
    }
    void refreshAll();
    return () => {
      disposed = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [historyIds, historyRefreshToken, normalizedKey, persistTaskHistory, workspace]);

  const handleLibraryMessage = useCallback((message: string, tone: "notice" | "error") => {
    if (tone === "error") { setError(message); setNotice(""); }
    else { setNotice(message); setError(""); }
  }, []);

  function changeWorkspace(next: Workspace) {
    detailReturnTop.current = 0;
    changeView(next);
  }

  function startNewConversation() {
    if (recovery && !window.confirm("新对话会放弃上次视频生成的恢复信息，已提交的任务仍会继续。确认新建对话？")) return;
    videoSubmissions.clear();
    setConversationTaskIds([]);
    setCurrentTask(null);
    setPrompt("");
    setPromptDocument("");
    setMentionedAssetIds([]);
    setSelectedAssets([]);
    setAssetPickerOpen(false);
    setSettingsOpen(false);
    setDetailTaskId(null);
    setConversationVersion((value) => value + 1);
    setError("");
    setNotice("");
  }

  const handlePromptChange = useCallback((value: AssetPromptValue) => {
    setPrompt(value.text);
    setPromptDocument(value.serialized);
    setMentionedAssetIds(value.mentionedAssetIds);
  }, []);

  function removeSelectedAsset(assetId: string) {
    setSelectedAssets((current) => current.filter((asset) => asset.id !== assetId));
  }

  function moveSelectedAsset(assetId: string, offset: -1 | 1) {
    setSelectedAssets((current) => {
      const index = current.findIndex((asset) => asset.id === assetId);
      const target = index + offset;
      if (index < 0 || target < 0 || target >= current.length) return current;
      const next = [...current];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  function taskMetadata(overrides: Partial<TaskRecord> = {}): Partial<TaskRecord> {
    return {
      createdAt: Date.now(), prompt: prompt.trim(), promptDocument,
      assetName: selectedAssets[0]?.name, assetNames: selectedAssets.map((asset) => asset.name),
      assets: selectedAssets.map((asset) => ({ id: asset.id, groupId: asset.groupId, name: asset.name, status: asset.status, assetType: assetTypeOf(asset), previewUrl: asset.previewUrl })),
      model, ratio, resolution, duration: durationMode === "smart" ? undefined : Number(duration), durationMode,
      generationCount, generateAudio, ...overrides,
    };
  }

  async function submitVideoTasks(
    metadata: Partial<TaskRecord>, sourceAssets: TaskAsset[], action: string, onCreated?: () => void,
  ) {
    const modelId = metadata.model || defaultModel;
    const identifier = requiresVideoIdentifier(modelId, arkVideoSafetyRequired, videos) ? safetyIdentifier : undefined;
    if (identifier !== undefined && identifierProblem) throw new VideoIdentifierInputError(identifierProblem);
    const content: Array<Record<string, unknown>> = [{ type: "text", text: metadata.prompt?.trim() || "" }];
    for (const asset of sourceAssets) content.push(assetContentItem(asset));
    const payload = {
      model: modelId,
      safety_identifier: identifier,
      content,
      ratio: metadata.ratio === "adaptive" ? undefined : metadata.ratio || "16:9",
      duration: metadata.durationMode === "smart" ? undefined : metadata.duration || 5,
      resolution: metadata.resolution || "720p",
      generateAudio: metadata.generateAudio !== false,
      returnLastFrame: false,
      metadata: { prompt: metadata.prompt?.trim() || "", promptDocument: metadata.promptDocument, assets: metadata.assets ?? [] },
    };
    return videoSubmissions.submit(payload, normalizedKey, metadata.generationCount ?? 1, action, (task) => {
      applyTask(task, undefined, metadata);
      setConversationTaskIds((current) => current.includes(task.id) ? current : [...current, task.id]);
      onCreated?.();
    });
  }

  async function createTask() {
    if (busy === "generate") return;
    setError("");
    if (correctionLabel) return videoSafety.onIssue();
    setNotice("");
    if (!hasPrompt) return setError("请至少输入两个字描述要生成的视频");
    if (!selectedAssetsReady) return setError("所选素材中有暂不可用的内容，请重新选择");
    if (selectedAssets.some((asset) => assetTypeOf(asset) !== "Image") && !videos.find(video => video.id === model)?.mediaReferences) {
      return setError("当前模型不支持所选音视频参考素材，请先切换模型");
    }
    setBusy("generate");
    let createdCount = 0;
    try {
      const completed = await submitVideoTasks(taskMetadata(), selectedAssets, draft?.action ?? "create", () => { createdCount += 1; });
      if (!completed) return;
      setSettingsOpen(false);
      setNotice(`${createdCount} 个视频任务已加入当前对话，生成状态会自动更新`);
    } catch (caught) {
      if (createdCount) {
        const remaining = generationCount - createdCount;
        setGenerationCount(remaining);
        if (caught instanceof VideoIdentifierInputError || caught instanceof VideoIdentifierRateLimitError) {
          setNotice(`已成功创建 ${createdCount} 个任务，下次仅提交剩余 ${remaining} 个任务`);
        } else setNotice(`已成功创建 ${createdCount} 个任务，请先核对其余任务的状态。保持当前参数和剩余数量重试可复用原请求。`);
      }
      if (caught instanceof VideoIdentifierInputError) {
        setSettingsOpen(false);
        videoSafety.onIssue(caught);
      } else setError(caught instanceof Error ? caught.message : "创建视频任务失败");
    } finally {
      setBusy(null);
    }
  }

  async function regenerateTask(record: TaskRecord) {
    if (busy === "generate") return;
    if ((record.assetNames?.length || record.assetName) && !record.assets?.length) {
      return setError("这条旧任务没有保存素材引用，请使用“重新编辑”重新选择素材");
    }
    setBusy("generate"); setError(""); setNotice("");
    try {
      const completed = await submitVideoTasks({
        ...record, id: undefined, createdAt: Date.now(), status: "queued", videoUrl: undefined, lastFrameUrl: undefined,
        model: record.model || defaultModel,
        ratio: record.ratio || "16:9",
        resolution: record.resolution || "720p",
        duration: record.durationMode === "smart" ? undefined : record.duration || 5,
        durationMode: record.durationMode || "seconds",
        generationCount: 1,
      }, record.assets || [], `regenerate:${record.id}`);
      if (!completed) return;
      detailReturnTop.current = 0;
      setDetailTaskId(null);
      changeWorkspace("create");
      setNotice("已按原参数创建新的生成任务");
    } catch (caught) {
      if (caught instanceof VideoIdentifierInputError) {
        editTask(record);
        return videoSafety.onIssue(caught);
      }
      setError(caught instanceof Error ? caught.message : "重新生成失败");
    } finally {
      setBusy(null);
    }
  }

  async function queryTask(taskId: string, select = true) {
    setBusy("query"); setError("");
    try {
      const task = await getVideoTask(taskId, normalizedKey);
      if (select) applyTask(task, taskId); else updateRecordFromTask(task);
      setTaskSnapshots((current) => ({ ...current, [taskId]: task }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "任务刷新失败");
    } finally {
      setBusy(null);
    }
  }

  async function cancelTask(task = currentTask) {
    if (!task?.id) return;
    setBusy("cancel"); setError("");
    try {
      await cancelVideoTask(task.id, normalizedKey);
      const cancelled = { ...task, status: "cancelled" };
      applyTask(cancelled, task.id);
      setNotice("任务已取消");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "取消任务失败");
    } finally {
      setBusy(null);
    }
  }

  function selectVideoModel(id: string, size = resolution, seconds = Number(duration)) {
    const limits = videoLimits(id, videos);
    setModel(id);
    setResolution(limits.resolutions.includes(size) ? size : "720p");
    setDuration(String(Math.min(limits.durationMax, Math.max(4, seconds))));
  }

  function editTask(record: Partial<TaskRecord> & { prompt: string }, count = 1) {
    detailReturnTop.current = 0;
    selectVideoModel(record.model || defaultModel, record.resolution || "720p", record.duration || 5);
    setRatio(record.ratio || "16:9");
    setDurationMode(record.durationMode || "seconds");
    setGenerationCount(count);
    setGenerateAudio(record.generateAudio !== false);
    setSelectedAssets((record.assets || []) as Asset[]);
    setPrompt(record.prompt);
    setPromptDocument(record.promptDocument || "");
    setMentionedAssetIds([]);
    setAssetPickerOpen(false);
    setSettingsOpen(false);
    setDetailTaskId(null);
    changeWorkspace("create");
    setConversationVersion((value) => value + 1);
  }

  async function openTask(record: TaskRecord) {
    const snapshot = taskSnapshots[record.id];
    if (snapshot) setCurrentTask(snapshot);
    else await queryTask(record.id);
    if (window.matchMedia("(max-width: 920px)").matches) {
      requestAnimationFrame(() => {
        const result = document.getElementById("task-result");
        result?.focus({ preventScroll: true });
        result?.scrollIntoView({ block: "start" });
      });
    }
  }

  function removeTask(record: TaskRecord) {
    if (!window.confirm("从任务记录中移除这条视频？已生成的视频文件不会被删除。")) return;
    persistTaskHistory((current) => current.filter((item) => item.id !== record.id));
    setConversationTaskIds((current) => current.filter((id) => id !== record.id));
    setDetailTaskId(null);
  }

  function clearTaskHistory() {
    const warning = recovery ? "同时会放弃上次视频生成的恢复信息。" : "";
    if (!window.confirm(`清空当前 API Key 的全部任务记录？${warning}已生成的视频文件不会被删除。`)) return;
    videoSubmissions.clear();
    persistTaskHistory([]);
    setConversationTaskIds([]);
    setCurrentTask(null);
    setDetailTaskId(null);
  }

  const recoveryNotice = recovery && draft && <RecoveryNotice attempt={recovery} disabled={busy === "generate"}
    submitLabel={workspace === "create" ? "生成视频" : undefined}
    onRestore={() => {
      editTask({ ...draft, durationMode: draft.duration == null ? "smart" : "seconds" }, recovery.remaining);
      setError("");
      window.requestAnimationFrame(() => composerRef.current?.scrollIntoView?.({ block: "nearest" }));
    }}
    onDiscard={() => { videoSubmissions.clear(); setError(""); }} />;
  const messages = <>
    {risk && <div className="officialMessage error" role="alert"><CircleAlert size={19} /><span>{risk}</span><button type="button" aria-label="关闭风险告警" onClick={() => setRisk("")}><X size={18} /></button></div>}
    {warning && <div className="officialMessage" role="status"><CircleAlert size={18} /><span>{warning}</span></div>}
    {error ? <div ref={errorBanner} className="officialMessage error" role="alert"><CircleAlert size={19} /><span>{error}</span><button type="button" aria-label="关闭错误提示" onClick={() => setError("")}><X size={18} /></button></div> : null}
    {notice ? <div className="officialMessage success" role="status"><CircleCheck size={19} /><span>{notice}</span><button type="button" aria-label="关闭通知" onClick={() => setNotice("")}><X size={18} /></button></div> : null}
  </>;

  return (
      <main id="main" className={`officialMain ${detailRecord ? "detailMain" : ""}`}>
        {!assetPickerOpen && messages}

        {detailRecord ? <VideoDetailView
          record={detailRecord}
          task={taskSnapshots[detailRecord.id]}
          onBack={() => setDetailTaskId(null)}
          onRegenerate={() => void regenerateTask(detailRecord)}
          onEdit={() => editTask(detailRecord)}
          onRemove={() => removeTask(detailRecord)}
        /> : null}

        {workspace === "create" && !detailRecord ? (
          <div className={`createWorkspace ${conversationRecords.length ? "hasConversation" : ""}`}>
            <div className="sectionTitleRow">
              <div>
                <h1>{conversationRecords.length ? "创作会话" : "视频生成"}</h1>
                {!conversationRecords.length && <p>描述画面与动作，或输入 @ 引用素材库中的图片、视频和音频。</p>}
              </div>
              <button className="secondaryButton" type="button" disabled={busy === "generate"} onClick={startNewConversation}><MessageCirclePlus size={18} />新对话</button>
            </div>
            {recoveryNotice}
            {conversationRecords.length ? <div className="conversationFeed">{conversationRecords.map((record) => {
              const task = taskSnapshots[record.id];
              return <ConversationTaskCard key={record.id} record={record} task={task} busy={busy} onOpen={() => openDetail(record.id)} onRefresh={() => void queryTask(record.id, false)} onCancel={() => void cancelTask(task || { id: record.id, status: record.status || "running" })} />;
            })}</div> : null}

            <section ref={composerRef} className="generatorCard conversationComposer" aria-label="视频生成输入">
              <div className="generatorInputArea">
                <div className="selectedAssetRail" aria-label="已选参考素材">
                  {selectedAssets.map((asset, index) => {
                    const referenceLabel = assetReferenceLabel(asset, selectedAssets);
                    return (
                      <article className={`selectedAssetTile ${assetTypeOf(asset).toLowerCase()}`} key={asset.id}>
                        <button type="button" className="selectedAssetInsert" onClick={() => promptEditorRef.current?.insertAsset(asset.id)} aria-label={`在描述中引用${referenceLabel}`}><AssetReferencePreview asset={asset} /><span>{referenceLabel}</span></button>
                        <div className="selectedAssetControls"><button type="button" disabled={index === 0} onClick={() => moveSelectedAsset(asset.id, -1)} aria-label={`将${referenceLabel}前移`}><ChevronLeft size={12} /></button><button type="button" disabled={index === selectedAssets.length - 1} onClick={() => moveSelectedAsset(asset.id, 1)} aria-label={`将${referenceLabel}后移`}><ChevronRight size={12} /></button><button type="button" onClick={() => removeSelectedAsset(asset.id)} aria-label={`移除${referenceLabel}`}><X size={12} /></button></div>
                      </article>
                    );
                  })}
                  {selectedAssets.length < 9 ? <button type="button" className="referenceSlot" aria-haspopup="dialog" onClick={() => setAssetPickerOpen(true)}><span>+</span><small>{selectedAssets.length ? "继续添加" : "参考素材"}</small></button> : null}
                </div>
                <Suspense fallback={<div className="assetPromptLoading"><LoaderCircle size={18} className="spin" />正在准备创作输入框</div>}>
                  <AssetPromptEditor key={conversationVersion} ref={promptEditorRef} selectedAssets={selectedAssets} initialState={promptDocument} initialText={promptDocument ? undefined : prompt} onChange={handlePromptChange} placeholder="例如，让 @图片1 中的人物沿海岸漫步，镜头跟随 @音频1 的节奏缓慢推进。" />
                </Suspense>
                <span className="promptCount">{prompt.length}/2000</span>
                {needsIdentifier && <VideoSafetyField input={videoSafety} disabled={busy === "generate"} submitLabel="生成视频" />}
              </div>
              <div className="generatorToolbar">
                <label className="modelPicker">
                  <Video size={18} />
                  <select aria-label="选择视频模型" title={model} value={model} onChange={(event) => selectVideoModel(event.target.value)}>
                    {!videos.some(({ id }) => id === model) && <option value={model} disabled>{model}</option>}
                    {videos.map(({ id, label }) => <option key={id} value={id} title={id}>{label}</option>)}
                  </select>
                  <ChevronDown size={16} />
                </label>
                <button type="button" className="referenceMenuButton" aria-haspopup="dialog" onClick={() => setAssetPickerOpen(true)}><Layers3 size={18} />{selectedAssets.length ? `${selectedAssets.length} 个参考素材` : "选择参考素材"}</button>
                {selectedAssets.length ? <button type="button" className="mentionHintButton" onClick={() => promptEditorRef.current?.focus()}><AtSign size={17} />引用</button> : null}
                {selectedAssets.length ? <button type="button" className="clearReference" onClick={() => setSelectedAssets([])}><X size={13} />清除</button> : null}
                <button type="button" className="videoSettingsTrigger" aria-expanded={settingsOpen} aria-haspopup="dialog" onClick={() => setSettingsOpen(true)}>
                  <span className="triggerRatioIcon" />
                  <b>{ratio === "adaptive" ? "智能比例" : ratio}</b><i />
                  <span>{resolution.toUpperCase()}</span><i />
                  <Clock3 size={14} /><span>{durationMode === "smart" ? "智能时长" : `${duration}秒`}</span><i />
                  <span>{generateAudio ? "有声" : "无声"}</span><i /><span>{generationCount}条</span>
                  <ChevronDown size={13} className="settingsChevron" />
                </button>
                {selectedAssets.length && unusedAssetCount ? <span className="unusedAssetNotice">{unusedAssetCount} 个未在描述中点名</span> : null}
                <button type="button" className="generateButton" onClick={() => void createTask()}
                  disabled={busy === "generate" || (!correctionLabel && (!hasPrompt || !selectedAssetsReady || prompt.length > 2000))}>
                  {busy === "generate" ? <LoaderCircle size={19} className="spin" /> : <ArrowUp size={20} />}
                  {correctionLabel || "生成视频"}
                </button>
              </div>
              {settingsOpen ? <VideoSettingsPanel videos={videos}
                model={model}
                ratio={ratio}
                resolution={resolution}
                duration={Number(duration)}
                durationMode={durationMode}
                generateAudio={generateAudio}
                generationCount={generationCount}
                onRatioChange={setRatio}
                onResolutionChange={setResolution}
                onDurationChange={(value) => setDuration(String(value))}
                onDurationModeChange={setDurationMode}
                onAudioChange={setGenerateAudio}
                onGenerationCountChange={setGenerationCount}
                onClose={() => setSettingsOpen(false)}
              /> : null}
            </section>

            {assetPickerOpen && (
              <StudioDialog className="officialPicker" title="选择参考素材" action={`完成 (${selectedAssets.length}/9)`} onClose={() => setAssetPickerOpen(false)}>
                {messages}
                <AssetLibrary apiKey={normalizedKey} apiKeyValid mode="select" selectedAssets={selectedAssets} maxSelection={9} onSelectionChange={setSelectedAssets} onMessage={handleLibraryMessage} />
              </StudioDialog>
            )}
          </div>
        ) : null}

        {workspace === "library" ? <section className="officialSection" aria-labelledby="library-title"><div className="sectionTitleRow"><div><h1 id="library-title">项目素材库</h1><p>按照方舟素材规范上传并管理图片、视频和音频，处理状态以方舟返回结果为准。</p></div></div><AssetLibrary apiKey={normalizedKey} apiKeyValid mode="manage" selectedAssets={selectedAssets} onSelectionChange={setSelectedAssets} onMessage={handleLibraryMessage} /></section> : null}

        {workspace === "models" ? <ModelPlayground apiKey={normalizedKey} apiKeyValid videoSafety={videoSafety} videos={videos} pending={pending} /> : null}

        {workspace === "tasks" && !detailRecord ? <section className="officialSection taskSection" aria-labelledby="tasks-title">
          <div className="sectionTitleRow"><div><h1 id="tasks-title">任务记录</h1><p>任务索引保存在当前浏览器，任务状态通过中转站实时查询。</p></div><div className="taskHeaderActions"><button type="button" className="secondaryButton" disabled={historyRefreshing} onClick={() => setHistoryRefreshToken((value) => value + 1)}>{historyRefreshing ? <LoaderCircle size={15} className="spin" /> : <RefreshCw size={15} />}刷新状态</button>{taskHistory.length ? <button type="button" className="quietDanger" disabled={historyRefreshing} onClick={clearTaskHistory}><Trash2 size={14} />清空</button> : null}</div></div>
          {recoveryNotice}
          {!taskHistory.length ? <div className="officialEmpty"><Video size={30} /><b>还没有视频任务</b><p>创建的视频会自动出现在这里。</p><button type="button" className="primaryButton" onClick={() => changeWorkspace("create")}><Play size={15} />创建视频</button></div> : null}
          {taskHistory.length ? <div className="taskListLayout"><div className="officialTaskList">{taskHistory.map((record) => {
            const snapshot = taskSnapshots[record.id]; const status = snapshot?.status || record.status; const preview = getLastFrameUrl(snapshot || null) || record.lastFrameUrl; const videoUrl = getVideoUrl(snapshot || null) || record.videoUrl; const assetSummary = record.assetNames?.length ? record.assetNames.join("、") : record.assetName;
            return <article key={record.id} className={`officialTaskCard ${currentTask?.id === record.id ? "selected" : ""}`}><button type="button" className="taskMainButton" aria-pressed={currentTask?.id === record.id} onClick={() => openTask(record)}><span className="taskThumb">{preview ? <img src={preview} alt="" /> : <Video size={22} />}</span><span className="taskSummary"><b>{record.prompt}</b><small>{formatTaskTime(record.createdAt)} · {record.ratio === "adaptive" ? "智能比例" : record.ratio || "16:9"} · {record.durationMode === "smart" ? "智能时长" : `${record.duration || 5}秒`}{assetSummary ? ` · ${assetSummary}` : ""}</small></span><StatusBadge status={status} /></button><div className="taskCardActions"><button type="button" onClick={() => void queryTask(record.id)}><RefreshCw size={14} />刷新</button>{videoUrl ? <button type="button" onClick={() => openDetail(record.id)}><Play size={14} />详情</button> : null}{videoUrl ? <a href={videoUrl} download target="_blank" rel="noreferrer"><Download size={14} />下载</a> : null}<button type="button" className="removeTask" onClick={() => removeTask(record)}><Trash2 size={14} />移除</button></div></article>;
          })}</div><ResultPanel task={currentTask} busy={busy} onRefresh={(id) => void queryTask(id)} onCancel={() => void cancelTask()} /></div> : null}
        </section> : null}

      </main>
  );
}

export default App;
