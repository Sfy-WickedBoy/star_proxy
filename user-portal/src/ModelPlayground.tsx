import {
  AudioLines,
  Bot,
  CheckCircle2,
  Check,
  ChevronDown,
  Copy,
  Search,
  Clock3,
  Image as ImageIcon,
  KeyRound,
  LoaderCircle,
  MessageSquareText,
  Play,
  RefreshCw,
  Radio,
  Send,
  Square,
  Video,
  Network,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";

import {
  type ToolAccess,
  getRelayVideoTask,
  getRelayTranscription,
  listRelayModels,
  EMBEDDED,
  LOCAL_LAB,
  testRelayImage,
  testRelayEmbedding,
  testRelaySpeech,
  testRelayTranscription,
  testRelayAudioGeneration,
  testRelayTranslation,
  testRelayTextStream,
  testRelayText,
  testRelayVideo,
  type VideoModelOption,
  VideoIdentifierInputError,
  VideoIdentifierRateLimitError,
  type RelayApiResult,
  type RelayModel,
  type RelayPlatformUsage,
} from "./api";
import ModelPricing from "./ModelPricing";
import RecoveryNotice from "./RecoveryNotice";
import { attemptKey, type Attempt, type PendingRequests, type TestDraft } from "./pending-requests";
import VideoSafetyField, { type VideoSafetyInput } from "./VideoSafetyField";

type PlaygroundResult = RelayApiResult & {
  elapsedMs: number;
  modelId: string;
  mode: string;
  modality: RelayModel["modality"];
};

const ACTIVE_VIDEO_STATUSES = new Set([
  "queued",
  "pending",
  "running",
  "processing",
]);

function record(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function textValue(value: unknown): string {
  if (typeof value === "string") return value;
  if (Array.isArray(value)) {
    return value
      .map((item) => {
        if (typeof item === "string") return item;
        const part = record(item);
        return typeof part.text === "string" ? part.text : "";
      })
      .filter(Boolean)
      .join("\n");
  }
  return "";
}

function responseText(body: Record<string, unknown>) {
  const choice = record(
    Array.isArray(body.choices) ? body.choices[0] : undefined,
  );
  const message = record(choice.message);
  const output = Array.isArray(body.output) ? body.output : [];
  const outputText = output
    .map((item) => {
      const value = record(item);
      return textValue(value.content) || textValue(value.text);
    })
    .filter(Boolean)
    .join("\n");
  return (
    textValue(message.content) ||
    textValue(message.reasoning_content) ||
    textValue(body.output_text) ||
    outputText ||
    "模型已返回响应，但没有可显示的文本内容。"
  );
}

function imageSource(body: Record<string, unknown>) {
  const item = record(Array.isArray(body.data) ? body.data[0] : undefined);
  if (typeof item.url === "string" && item.url.trim()) return item.url;
  if (typeof item.b64_json === "string" && item.b64_json.trim())
    return `data:image/png;base64,${item.b64_json}`;
  return "";
}

function taskId(body: Record<string, unknown>) {
  const value = body.id ?? body.task_id ?? body.taskId;
  return typeof value === "string" ? value.trim() : "";
}

function taskStatus(body: Record<string, unknown>) {
  const value = body.status;
  return typeof value === "string" ? value : "";
}

function usageItems(body: Record<string, unknown>) {
  const usage = record(body.usage) as RelayPlatformUsage;
  const metrics = [
    ["输入 Token", usage.prompt_tokens ?? usage.input_tokens],
    ["输出 Token", usage.completion_tokens ?? usage.output_tokens],
    ["总 Token", usage.total_tokens],
    ["输入图片", usage.input_images],
    ["输出图片", usage.output_images],
    ["输入视频秒数", usage.input_video_seconds],
    ["输出视频秒数", usage.output_video_seconds],
    ["输入音频秒数", usage.input_audio_seconds],
    ["输出音频秒数", usage.output_audio_seconds],
    ["字符数", usage.characters],
    ["生成图片", usage.generated_images],
    ["视频秒数", usage.video_seconds],
  ] as const;
  return metrics.flatMap(([label, value]) => {
    return typeof value === "number" ? [{ label, value }] : [];
  });
}

function ModelIcon({ modality }: { modality: RelayModel["modality"] }) {
  if (modality === "image") return <ImageIcon size={19} />;
  if (modality === "video") return <Video size={19} />;
  if (modality === "embedding") return <Network size={19} />;
  if (modality === "audio") return <AudioLines size={19} />;
  return <MessageSquareText size={19} />;
}

const modelTypes = { text: "文本", image: "图片", video: "视频", embedding: "向量", audio: "音频" };

function modelFeatures(model: RelayModel) {
  const caps = model.capabilities;
  switch (model.modality) {
    case "text":
      if (caps.translation) return "翻译 · Responses";
      return [
        caps.chat && "Chat", caps.responses && "Responses",
        caps.vision || caps.imageInput ? "识图" : "", caps.stream && caps.chat && "流式",
      ].filter(Boolean).join(" · ") || "文本对话";
    case "image": return caps.imageInput ? "生图 · 改图" : "图片生成";
    case "video": return caps.imageRequired ? "图生视频" : caps.image ? "文生视频 · 图生视频" : "视频生成";
    case "embedding": return caps.multimodal ? "多模态向量" : "文本向量";
    case "audio": return caps.transcriptions ? "录音识别" : caps.speech ? "语音合成" : "音频生成";
  }
}

function CopyId({ value, label }: { value: string; label: string }) {
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(() => setMessage(""), 2000);
    return () => window.clearTimeout(timer);
  }, [message]);
  async function copy() {
    try { await navigator.clipboard.writeText(value); setMessage("已复制"); }
    catch { setMessage("请手动复制"); }
  }

  return <div className="modelLabCopy">
    <code>{value}</code>
    <button type="button" onClick={() => void copy()} aria-label={`复制${label}`} title={`复制${label}`}>
      {message === "已复制" ? <Check size={16} /> : <Copy size={16} />}{message}
    </button>
  </div>;
}

export default function ModelPlayground({
  apiKey,
  apiKeyValid,
  videoSafety,
  videos,
  pending,
}: {
  apiKey: ToolAccess;
  apiKeyValid: boolean;
  videoSafety: VideoSafetyInput;
  videos: VideoModelOption[];
  pending: PendingRequests;
}) {
  const { entries } = useSyncExternalStore(pending.subscribe, pending.snapshot);
  const recovered = [entries.image, videos.length ? entries.video : undefined, entries.asr]
    .filter((entry): entry is Attempt & { draft: TestDraft } => !!entry?.restored && entry.draft.kind !== "create")
    .sort((a, b) => b.startedAt - a.startedAt);
  const initial = recovered[0]?.draft;
  const [models, setModels] = useState<RelayModel[]>([]);
  const [modelId, setModelId] = useState(initial?.model ?? "");
  const [pickerOpen, setPickerOpen] = useState(!initial);
  const pickerToggle = useRef<HTMLButtonElement>(null);
  const [query, setQuery] = useState("");
  const [modality, setModality] = useState("");
  const [revision, setRevision] = useState(0);
  const [textMode, setTextMode] = useState("");
  const [prompt, setPrompt] = useState(initial && initial.kind !== "asr" ? initial.prompt : "");
  const [referenceImage, setReferenceImage] = useState(initial && initial.kind !== "asr" ? initial.image ?? "" : "");
  const [duration, setDuration] = useState(String(initial?.kind === "video" ? initial.duration ?? 5 : 5));
  const [sourceLanguage, setSourceLanguage] = useState("");
  const [targetLanguage, setTargetLanguage] = useState("en");
  const [audioUrl, setAudioUrl] = useState(initial?.kind === "asr" ? initial.url : "");
  const [voice, setVoice] = useState("zh_female_vv_uranus_bigtts");
  const [loadingModels, setLoadingModels] = useState(false);
  const [running, setRunning] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const errorBanner = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (error) errorBanner.current?.scrollIntoView?.({ block: "nearest" });
  }, [error]);
  const [result, setResult] = useState<PlaygroundResult | null>(null);
  const [streamingText, setStreamingText] = useState("");
  const streamController = useRef<AbortController | null>(null);
  const requestInFlight = useRef(false);

  function restoreTest(draft: TestDraft) {
    setQuery("");
    setModality("");
    setModelId(draft.model);
    setPrompt(draft.kind === "asr" ? "" : draft.prompt);
    setReferenceImage(draft.kind === "asr" ? "" : draft.image ?? "");
    setAudioUrl(draft.kind === "asr" ? draft.url : "");
    setDuration(String(draft.kind === "video" ? draft.duration ?? 5 : 5));
    setResult(null);
    setStreamingText("");
    setError("");
    setPickerOpen(false);
  }

  const selectedModel = useMemo(
    () => models.find((item) => item.id === modelId) ?? models[0],
    [modelId, models],
  );
  const needsIdentifier = Boolean(selectedModel);
  const correctionLabel = needsIdentifier ? videoSafety.correctionLabel : "";
  const submitLabel = LOCAL_LAB ? "发送模拟测试" : "发送真实测试";
  const filteredModels = useMemo(() => {
    const terms = query.trim().toLocaleLowerCase().split(/\s+/);
    return models.filter((model) => {
      if (modality && model.modality !== modality) return false;
      const text = [model.displayName, model.id, model.manufacturer, modelTypes[model.modality], modelFeatures(model)]
        .join(" ").toLocaleLowerCase();
      return terms.every((term) => text.includes(term));
    });
  }, [models, modality, query]);
  const operationChanged = selectedModel && recovered.some(({ draft }) =>
    draft.model === selectedModel.id && (draft.kind === "asr"
      ? selectedModel.modality !== "audio" || !selectedModel.capabilities.transcriptions || selectedModel.capabilities.speech
      : selectedModel.modality !== draft.kind));
  const selectionChanged = operationChanged || Boolean(modelId && selectedModel && selectedModel.id !== modelId);
  const selectionVisible = filteredModels.some((model) => model.id === selectedModel?.id);
  const isTranslation = selectedModel?.capabilities.translation === true;
  const modes = selectedModel?.modality === "text" && !isTranslation ? [
    ...(selectedModel.capabilities.chat && selectedModel.capabilities.stream ? ["流式 Chat"] : []),
    ...(selectedModel.capabilities.chat ? ["Chat"] : []),
    ...(selectedModel.capabilities.responses && !LOCAL_LAB ? ["Responses"] : []),
  ] : [];
  const mode = modes.includes(textMode) ? textMode : modes[0];
  const supportsTextStream = mode === "流式 Chat";
  const unsupported = selectedModel?.modality === "text" && !isTranslation && !mode;

  useEffect(() => {
    if (!apiKeyValid) return undefined;
    let disposed = false;
    async function load() {
      await Promise.resolve();
      if (disposed) return;
      setLoadingModels(true);
      setError("");
      try {
        const items = (await listRelayModels(apiKey)).filter(item =>
          item.modality !== "video" || videos.some(video => video.id === item.id));
        if (disposed) return;
        setModels(items);
        setModelId((current) => current || items[0]?.id || "");
      } catch (caught) {
        if (!disposed)
          setError(
            caught instanceof Error ? caught.message : "模型列表加载失败",
          );
      } finally {
        if (!disposed) setLoadingModels(false);
      }
    }
    void load();
    return () => {
      disposed = true;
    };
  }, [apiKey, apiKeyValid, revision, videos]);

  useEffect(() => () => streamController.current?.abort(), []);

  async function runTest() {
    if (requestInFlight.current || loadingModels || refreshing || selectionChanged || !selectionVisible || unsupported) return;
    if (!selectedModel) return setError("当前项目没有已启用的可用模型");
    if (correctionLabel) {
      setError("");
      return videoSafety.onIssue();
    }
    const isTranscription = selectedModel.capabilities.transcriptions === true;
    if (!isTranscription && prompt.trim().length < 2)
      return setError("请输入至少两个字的测试提示词");
    if (isTranscription && !audioUrl.trim())
      return setError("请填写公网可访问的 HTTPS 音频 URL");
    if (
      selectedModel.modality === "video" &&
      selectedModel.capabilities.imageRequired === true &&
      !referenceImage.trim()
    ) {
      return setError("当前视频模型必须填写参考图片 URL");
    }
    requestInFlight.current = true;
    setRunning(true);
    setError("");
    setResult(null);
    setStreamingText("");
    const startedAt = performance.now();
    const model = selectedModel;
    let attempt: Attempt | undefined;
    try {
      let response: RelayApiResult;
      if (model.modality === "text") {
        if (model.capabilities.translation === true) {
          response = await testRelayTranslation(
            apiKey,
            videoSafety.value,
            model.id,
            prompt.trim(),
            targetLanguage,
            sourceLanguage || undefined,
          );
        } else if (!supportsTextStream) {
          response = await testRelayText(apiKey, videoSafety.value, model.id, prompt.trim(), {
            responses: mode === "Responses",
            image: model.capabilities.imageInput === true ? referenceImage.trim() || undefined : undefined,
          });
        } else {
          const controller = new AbortController();
          streamController.current = controller;
          response = await testRelayTextStream(
            apiKey,
            videoSafety.value,
            model.id,
            prompt.trim(),
            {
              signal: controller.signal,
              image:
                model.capabilities.imageInput === true
                  ? referenceImage.trim() || undefined
                  : undefined,
              onDelta: (_delta, accumulated) => setStreamingText(accumulated),
            },
          );
        }
      } else if (model.modality === "image") {
        const image = model.capabilities.imageInput === true ? referenceImage.trim() || undefined : undefined;
        const input = { model: model.id, prompt: prompt.trim(), image };
        attempt = await pending.prepare({ kind: "image", ...input }, JSON.stringify({ ...input, safety_identifier: videoSafety.value }));
        if (!pending.current(attempt)) return;
        response = await testRelayImage(apiKey, videoSafety.value, model.id, input.prompt, attemptKey(attempt), image);
      } else if (model.modality === "embedding") {
        response = await testRelayEmbedding(apiKey, videoSafety.value, model.id, prompt.trim());
      } else if (model.modality === "audio") {
        if (model.capabilities.speech === true) {
          response = await testRelaySpeech(
            apiKey,
            videoSafety.value,
            model.id,
            prompt.trim(),
            voice.trim(),
          );
        } else if (model.capabilities.transcriptions === true) {
          const input = { model: model.id, url: audioUrl.trim() };
          attempt = await pending.prepare({ kind: "asr", ...input }, JSON.stringify({ ...input, safety_identifier: videoSafety.value }));
          if (!pending.current(attempt)) return;
          response = await testRelayTranscription(apiKey, videoSafety.value, model.id, input.url, attemptKey(attempt));
        } else {
          response = await testRelayAudioGeneration(
            apiKey,
            videoSafety.value,
            model.id,
            prompt.trim(),
          );
        }
      } else {
        const parsedDuration = Number(duration);
        const identifier = needsIdentifier ? videoSafety.value : undefined;
        const input = {
          model: model.id, prompt: prompt.trim(),
          image: model.capabilities.image === true ? referenceImage.trim() || undefined : undefined,
          duration: Number.isFinite(parsedDuration) ? parsedDuration : undefined,
        };
        const payload = { ...input, safety_identifier: identifier };
        attempt = await pending.prepare(
          { kind: "video", ...input, needsIdentifier: identifier !== undefined }, JSON.stringify(payload),
        );
        if (!pending.current(attempt)) return;
        response = await testRelayVideo(apiKey, payload, attemptKey(attempt));
      }
      if (attempt) {
        if (!pending.current(attempt)) return;
        if (attempt.draft.kind === "image" ? !imageSource(response.body) : !taskId(response.body))
          throw new Error("未收到完整结果，请先核对用量。保留原参数重试可沿用同一请求。");
        await pending.acknowledge(attempt);
      }
      setResult({
        ...response,
        elapsedMs: Math.round(performance.now() - startedAt),
        modality: model.modality,
        modelId: model.id,
        mode: mode || modelFeatures(model),
      });
    } catch (caught) {
      if (attempt && pending.current(attempt) &&
          (caught instanceof VideoIdentifierInputError || caught instanceof VideoIdentifierRateLimitError))
        pending.clear(attempt.draft.kind);
      if (caught instanceof VideoIdentifierInputError) {
        videoSafety.onIssue(caught);
      } else if (caught instanceof VideoIdentifierRateLimitError) {
        setError(caught.message);
      } else if (caught instanceof DOMException && caught.name === "AbortError") {
        setError("已停止本次流式生成");
      } else {
        setError(caught instanceof Error ? caught.message : "模型测试失败");
      }
    } finally {
      requestInFlight.current = false;
      streamController.current = null;
      setRunning(false);
    }
  }

  function stopStream() {
    streamController.current?.abort();
  }

  async function refreshVideo() {
    const id = result ? taskId(result.body) : "";
    if (!id || !result) return;
    setRefreshing(true);
    setError("");
    const startedAt = performance.now();
    try {
      const response = await getRelayVideoTask(apiKey, id);
      setResult({
        ...response,
        elapsedMs: Math.round(performance.now() - startedAt),
        modality: "video", modelId: result.modelId, mode: result.mode,
      });
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "视频任务状态刷新失败",
      );
    } finally {
      setRefreshing(false);
    }
  }

  async function refreshTranscription() {
    const id = result ? taskId(result.body) : "";
    if (!id || !result) return;
    setRefreshing(true);
    setError("");
    const startedAt = performance.now();
    try {
      const response = await getRelayTranscription(apiKey, id);
      setResult({
        ...response,
        elapsedMs: Math.round(performance.now() - startedAt),
        modality: "audio", modelId: result.modelId, mode: result.mode,
      });
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "转写任务状态刷新失败",
      );
    } finally {
      setRefreshing(false);
    }
  }

  if (!apiKeyValid) {
    return (
      <section className="officialSection modelLabSection">
        <div className="officialEmpty">
          <KeyRound size={30} />
          <b>请先连接服务</b>
          <p>登录后即可用当前业务 Key 测试项目已启用的文本、图片和视频模型。</p>
        </div>
      </section>
    );
  }

  const usage = result ? usageItems(result.body) : [];
  const videoId = result ? taskId(result.body) : "";
  const videoStatus = result ? taskStatus(result.body) : "";
  const image = result?.modality === "image" ? imageSource(result.body) : "";
  const videoSupportsImage =
    selectedModel?.modality === "video" &&
    selectedModel.capabilities.image === true;
  const videoRequiresImage =
    videoSupportsImage && selectedModel.capabilities.imageRequired === true;
  const supportsReferenceImage =
    videoSupportsImage || selectedModel?.capabilities.imageInput === true;
  const isTranscription = selectedModel?.capabilities.transcriptions === true;
  const isSpeech = selectedModel?.capabilities.speech === true;
  const audioResultUrl =
    result?.modality === "audio"
      ? typeof result.body.audio_url === "string"
        ? result.body.audio_url
        : typeof record(
              Array.isArray(result.body.data) ? result.body.data[0] : undefined,
            ).url === "string"
          ? String(
              record(
                Array.isArray(result.body.data)
                  ? result.body.data[0]
                  : undefined,
              ).url,
            )
          : ""
      : "";
  const embeddingItem =
    result?.modality === "embedding"
      ? record(
          Array.isArray(result.body.data) ? result.body.data[0] : undefined,
        )
      : {};
  const embeddingVector = Array.isArray(embeddingItem.embedding)
    ? embeddingItem.embedding
    : [];

  return (
    <section
      className="officialSection modelLabSection"
      aria-labelledby="model-lab-title"
    >
      <div className="sectionTitleRow modelLabHeader">
        <div>
          <h1 id="model-lab-title">模型在线测试</h1>
          <p>
            {LOCAL_LAB ? "使用本机模拟上游，调用会记入本机用量。个人密钥需要先发放测试额度。"
              : "使用当前登录的业务 Key 发起真实中转请求，测试结果会计入该 Key 的实际用量。"}
          </p>
        </div>
        <button
          type="button"
          className="secondaryButton"
          disabled={loadingModels || running || refreshing}
          onClick={() => {
            setPickerOpen(true);
            setRevision((current) => current + 1);
          }}
        >
          {loadingModels ? (
            <LoaderCircle size={15} className="spin" />
          ) : (
            <RefreshCw size={15} />
          )}
          刷新模型
        </button>
      </div>

      {recovered.map(attempt => <RecoveryNotice key={attempt.batchId} attempt={attempt}
        disabled={running || refreshing || loadingModels} submitLabel={submitLabel}
        onRestore={() => restoreTest(attempt.draft)}
        onDiscard={() => { pending.clear(attempt.draft.kind); setError(""); }} />)}
      {error ? (
        <div ref={errorBanner} className="modelLabError" role="alert">
          {error}
        </div>
      ) : null}
      {loadingModels && !models.length && <p className="officialEmpty" role="status">正在读取可用模型…</p>}
      {!loadingModels && !error && !models.length ? (
        <div className="officialEmpty modelLabEmpty">
          <Bot size={30} />
          <b>当前项目暂无可测试模型</b>
          <p>请先在控制台为项目绑定可用渠道并启用模型。</p>
        </div>
      ) : null}

      {models.length ? (
        <div className="modelLabWorkbench">
          <div className="modelLabComposer">
            <section className="modelLabSelector" aria-label="选择测试模型">
              <div className="modelLabSelection">
                <b>当前模型</b>
                {selectionChanged ? <span>请重新选择模型</span> :
                  <CopyId key={selectedModel.id} value={selectedModel.id} label="模型 ID" />}
                <button type="button" ref={pickerToggle} onClick={() => setPickerOpen((open) => !open)}
                  aria-expanded={pickerOpen} aria-controls="lab-model-picker">
                  {pickerOpen ? "收起列表" : "更换模型"}<ChevronDown size={17} />
                </button>
              </div>
              <div id="lab-model-picker" hidden={!pickerOpen}>
                <div className="modelLabFilters">
                  <label>
                    <Search size={18} />
                    <input type="search" value={query} aria-label="搜索可用模型" placeholder="搜索名称、ID、厂商或能力"
                      onChange={(event) => setQuery(event.target.value)} />
                  </label>
                  <select value={modality} aria-label="模型类型" onChange={(event) => setModality(event.target.value)}>
                    <option value="">全部类型</option>
                    {[...new Set(models.map((model) => model.modality))].map((type) =>
                      <option key={type} value={type}>{modelTypes[type]}</option>)}
                  </select>
                </div>
                <div className="modelLabMatch">
                  <span aria-live="polite">{filteredModels.length} / {models.length} 个模型</span>
                  {(query || modality) && <button type="button" onClick={() => { setQuery(""); setModality(""); }}>清除筛选</button>}
                </div>
                <div className="modelLabModelGrid" role="group" aria-label="可测试模型">
                  {filteredModels.map((model) => (
                    <button
                      type="button"
                      disabled={running || refreshing || loadingModels}
                      key={model.id}
                      aria-pressed={modelId === model.id}
                      className={modelId === model.id ? "selected" : ""}
                      onClick={() => {
                        setPickerOpen(false);
                        pickerToggle.current?.focus();
                        if (model.id === modelId) return;
                        setModelId(model.id);
                        setTextMode("");
                        setResult(null);
                        setStreamingText("");
                        setError("");
                      }}
                    >
                      <span className={model.modality}><ModelIcon modality={model.modality} /></span>
                      <b>{model.id}</b>
                      <small>{modelFeatures(model)}</small>
                      {modelId === model.id && <CheckCircle2 size={16} />}
                    </button>
                  ))}
                  {!filteredModels.length && <p role="status">没有匹配的模型，请更换关键词或清除筛选。</p>}
                </div>
              </div>
              {selectionChanged && <p role="status">{operationChanged
                ? "原模型的调用方式已变更，暂时无法恢复。请先核对用量。"
                : "原模型已不在可用列表中，请重新选定测试模型。"}</p>}
              {!selectionChanged && (!pickerOpen || filteredModels.length > 0) && !selectionVisible && <p role="status">当前模型不在筛选结果中。请重新选择模型或清除筛选后再发送。</p>}
              {!selectionChanged && unsupported && <p role="status">该模型没有可用于测试的文本接口。</p>}
              {!selectionChanged && modes.length > 1 && <div className="modelLabModes" role="group" aria-label="文本请求方式">
                {modes.map((item) => <button type="button" key={item} disabled={running || loadingModels || refreshing}
                  aria-pressed={mode === item} onClick={() => setTextMode(item)}>{item}</button>)}
              </div>}
            </section>

            {!selectionChanged && <>
              {!isTranscription ? (
                <div className="modelLabPrompt">
                  <label htmlFor="model-test-prompt">测试提示词</label>
                  <textarea
                    id="model-test-prompt"
                    value={prompt}
                    onChange={(event) => setPrompt(event.target.value)}
                    maxLength={4000}
                    rows={6}
                    placeholder={
                      isTranslation
                        ? "输入需要翻译的文本"
                        : selectedModel?.capabilities.vision === true
                          ? "例如：请详细描述参考图片中的人物、场景和文字"
                          : selectedModel?.modality === "text"
                            ? "例如：用三句话介绍人工智能的实际用途"
                            : selectedModel?.modality === "embedding"
                              ? "输入需要向量化的文本"
                              : selectedModel?.modality === "audio"
                                ? isSpeech
                                  ? "输入需要合成语音的文本"
                                  : "描述想要生成的音乐、音效或声音"
                                : selectedModel?.modality === "image"
                                  ? "例如：电影感产品摄影，暖色灯光，精致细节"
                                  : "例如：海边日出，镜头缓慢向前推进"
                    }
                  />
                  <span>{prompt.length}/4000</span>
                </div>
              ) : null}

              {isTranscription ? (
                <div className="modelLabVideoFields">
                  <label>
                    公网音频 URL（必填）
                    <input
                      type="url"
                      required
                      value={audioUrl}
                      onChange={(event) => setAudioUrl(event.target.value)}
                      placeholder="https://example.com/audio.mp3"
                    />
                  </label>
                </div>
              ) : null}
              {isSpeech ? (
                <div className="modelLabVideoFields">
                  <label>
                    TTS 2.0 音色 ID
                    <input
                      required
                      value={voice}
                      onChange={(event) => setVoice(event.target.value)}
                      placeholder="zh_female_vv_uranus_bigtts"
                    />
                  </label>
                </div>
              ) : null}

              {isTranslation ? (
                <div className="modelLabVideoFields">
                  <label>
                    源语言
                    <select
                      value={sourceLanguage}
                      onChange={(event) => setSourceLanguage(event.target.value)}
                    >
                      <option value="">自动识别</option>
                      <option value="zh">中文</option>
                      <option value="en">英语</option>
                      <option value="ja">日语</option>
                      <option value="ko">韩语</option>
                      <option value="fr">法语</option>
                      <option value="de">德语</option>
                      <option value="es">西班牙语</option>
                    </select>
                  </label>
                  <label>
                    目标语言
                    <select
                      value={targetLanguage}
                      onChange={(event) => setTargetLanguage(event.target.value)}
                    >
                      <option value="en">英语</option>
                      <option value="zh">中文</option>
                      <option value="ja">日语</option>
                      <option value="ko">韩语</option>
                      <option value="fr">法语</option>
                      <option value="de">德语</option>
                      <option value="es">西班牙语</option>
                    </select>
                  </label>
                </div>
              ) : null}

              {supportsReferenceImage || selectedModel?.modality === "video" ? (
                <div className="modelLabVideoFields">
                  {supportsReferenceImage ? (
                    <label>
                      参考图片 URL{videoRequiresImage ? "（必填）" : "（可选）"}
                      <input
                        type="url"
                        required={videoRequiresImage}
                        value={referenceImage}
                        onChange={(event) =>
                          setReferenceImage(event.target.value)
                        }
                        placeholder="https://..."
                      />
                    </label>
                  ) : null}
                  {selectedModel?.modality === "video" ? (
                    <label>
                      视频时长
                      <select
                        value={duration}
                        onChange={(event) => setDuration(event.target.value)}
                      >
                        <option value="5">5 秒</option>
                        <option value="8">8 秒</option>
                        <option value="10">10 秒</option>
                      </select>
                    </label>
                  ) : null}
                </div>
              ) : null}

              {needsIdentifier && <VideoSafetyField input={videoSafety} disabled={running} submitLabel={submitLabel} />}
              {!EMBEDDED && <ModelPricing key={revision} apiKey={apiKey} modelId={selectedModel.id} />}
              <div className="modelLabSubmitRow">
                <span>
                  <KeyRound size={14} />
                  使用当前业务 Key，页面仅显示脱敏信息
                  {supportsTextStream ? (
                    <em>
                      <Radio size={12} />
                      流式输出
                    </em>
                  ) : isTranslation ? (
                    <em>Responses 翻译</em>
                  ) : null}
                </span>
                <div className="modelLabActions">
                  {running && supportsTextStream ? (
                    <button
                      type="button"
                      className="modelLabStopButton"
                      onClick={stopStream}
                    >
                      <Square size={13} fill="currentColor" />
                      停止生成
                    </button>
                  ) : null}
                  <button
                    type="button"
                    className="modelLabRunButton"
                    disabled={
                      running || refreshing || loadingModels || selectionChanged || !selectionVisible || unsupported ||
                      !selectedModel || (!correctionLabel && (
                        (!isTranscription && prompt.trim().length < 2) ||
                        (isTranscription && !audioUrl.trim()) ||
                        (isSpeech && !voice.trim()) ||
                        Boolean(videoRequiresImage && !referenceImage.trim())
                      ))
                    }
                    onClick={() => void runTest()}
                  >
                    {running ? (
                      <LoaderCircle size={17} className="spin" />
                    ) : (
                      <Send size={17} />
                    )}
                    {running
                      ? supportsTextStream
                        ? "正在流式生成"
                        : "正在调用模型"
                      : correctionLabel || submitLabel}
                  </button>
                </div>
              </div>
            </>}
          </div>

          <aside
            className={`modelLabResult ${result ? "hasResult" : ""}`}
            aria-live="polite"
          >
            {!result && !running ? (
              <div className="modelLabResultEmpty">
                <Play size={26} />
                <b>等待测试</b>
                <p>选择模型并输入提示词，响应会显示在这里。</p>
              </div>
            ) : null}
            {running && supportsTextStream ? (
              <>
                <header className="modelLabStreamingHeader">
                  <span>
                    <Radio size={16} />
                    实时生成中
                  </span>
                  <small>
                    {streamingText.length.toLocaleString("zh-CN")} 字符
                  </small>
                </header>
                <div className="modelLabTextResult streaming">
                  <MessageSquareText size={18} />
                  <p>
                    {streamingText || "正在等待模型返回首个内容片段…"}
                    <i className="modelLabTypingCursor" aria-hidden="true" />
                  </p>
                </div>
              </>
            ) : null}
            {running && !supportsTextStream ? (
              <div className="modelLabResultEmpty">
                <LoaderCircle size={28} className="spin" />
                <b>模型处理中</b>
                <p>
                  {isTranslation
                    ? "正在翻译文本，请稍候。"
                    : "请等待模型返回结果，避免重复提交。"}
                </p>
              </div>
            ) : null}
            {result ? (
              <>
                <header>
                  <span>
                    <CheckCircle2 size={16} />
                    HTTP {result.status}
                  </span>
                  <small>{result.modelId} · {result.mode}</small>
                  <small>
                    <Clock3 size={13} />
                    {result.elapsedMs.toLocaleString("zh-CN")} ms
                  </small>
                </header>
                {result.modality === "text" ? (
                  <div className="modelLabTextResult">
                    <MessageSquareText size={18} />
                    <p>{responseText(result.body)}</p>
                  </div>
                ) : null}
                {result.modality === "image" ? (
                  image ? (
                    <figure className="modelLabImageResult">
                      <img
                        src={image}
                        alt="模型生成结果"
                        referrerPolicy="no-referrer"
                      />
                      <figcaption>图片生成成功</figcaption>
                    </figure>
                  ) : (
                    <div className="modelLabTextResult">
                      <ImageIcon size={18} />
                      <p>请求成功，但响应中没有可显示的图片。</p>
                    </div>
                  )
                ) : null}
                {result.modality === "video" ? (
                  <div className="modelLabVideoResult">
                    <Video size={22} />
                    <div>
                      <b>{videoStatus || "任务已创建"}</b>
                      <code>{videoId || "未返回任务 ID"}</code>
                    </div>
                    {videoId &&
                    ACTIVE_VIDEO_STATUSES.has(videoStatus.toLowerCase()) ? (
                      <button
                        type="button"
                        className="secondaryButton"
                        disabled={refreshing}
                        onClick={() => void refreshVideo()}
                      >
                        {refreshing ? (
                          <LoaderCircle size={14} className="spin" />
                        ) : (
                          <RefreshCw size={14} />
                        )}
                        刷新状态
                      </button>
                    ) : null}
                  </div>
                ) : null}
                {result.modality === "embedding" ? (
                  <div className="modelLabTextResult">
                    <Network size={18} />
                    <p>
                      向量生成成功：
                      {embeddingVector.length.toLocaleString("zh-CN")} 维<br />
                      前 8 项：
                      {embeddingVector
                        .slice(0, 8)
                        .map((value) => Number(value).toFixed(6))
                        .join(", ")}
                    </p>
                  </div>
                ) : null}
                {result.modality === "audio" ? (
                  <div className="modelLabVideoResult">
                    <AudioLines size={22} />
                    <div>
                      <b>
                        {typeof result.body.text === "string"
                          ? result.body.text
                          : videoStatus || "音频处理成功"}
                      </b>
                      <code>{videoId || result.requestId || "同步结果"}</code>
                    </div>
                    {audioResultUrl ? (
                      <audio controls src={audioResultUrl} />
                    ) : null}
                    {videoId &&
                    ACTIVE_VIDEO_STATUSES.has(videoStatus.toLowerCase()) ? (
                      <button
                        type="button"
                        className="secondaryButton"
                        disabled={refreshing}
                        onClick={() => void refreshTranscription()}
                      >
                        {refreshing ? (
                          <LoaderCircle size={14} className="spin" />
                        ) : (
                          <RefreshCw size={14} />
                        )}
                        刷新状态
                      </button>
                    ) : null}
                  </div>
                ) : null}
                {usage.length ? (
                  <dl className="modelLabUsage">
                    {usage.map((item) => (
                      <div key={item.label}>
                        <dt>{item.label}</dt>
                        <dd>{item.value.toLocaleString("zh-CN")}</dd>
                      </div>
                    ))}
                  </dl>
                ) : null}
                {result.body.platform_usage_status === "pending" ? (
                  <p className="modelLabUsagePending" role="status">
                    结果已返回，平台计量待核算。仅显示已确认的用量，未返回的 Token 表示未知。
                  </p>
                ) : null}
                {result.requestId ? (
                  <div className="modelLabRequestId">
                    <span>Request ID</span>
                    <CopyId key={result.requestId} value={result.requestId} label="请求 ID" />
                  </div>
                ) : null}
              </>
            ) : null}
          </aside>
        </div>
      ) : null}
    </section>
  );
}
