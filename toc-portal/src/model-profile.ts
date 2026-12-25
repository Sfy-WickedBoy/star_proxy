import type { TocModel } from "./api";
import { endpoints } from "./model-examples";

const media: Record<string, string> = { text: "文本", image: "图片", video: "视频", audio: "音频" };
const qualities: Record<string, string> = { auto: "自动", low: "低", medium: "中", high: "高" };

// The platform route describes the protocol. It does not assert that a Key can call it.
export function modelProfile(model: TocModel) {
  const { capabilities: caps, specifications: specs = {} } = model;
  const facts: [string, string][] = [];
  if (model.releaseDate) facts.push(["版本日期", model.releaseDate]);
  if (model.compatibilityOnly) facts.push(["版本", "兼容 ID，版本随项目配置而定"]);
  const routes: [string, string, string][] = [];
  const inputs = specs.inputTypes?.map(type => media[type]).join("、");
  const images = specs.maxInputImages ?? caps.maxInputImages;
  const bytes = specs.maxInputImageBytes ?? caps.maxInputImageBytes;
  const imageInput = specs.imageInput || caps.imageInput || specs.vision || caps.vision;
  let description = "";
  switch (model.modality) {
    case "text": {
      const translation = model.id === "doubao-seed-translation";
      description = translation ? "将文本翻译为指定语言。在 input_text 中用 translation_options.target_language 指定目标语言。"
        : imageInput ? "可以结合图片回答问题，例如提取截图中的信息、解读图表，或根据图片生成文字说明。"
          : "适合多轮问答、撰写文本和整理资料。可在同一请求中提供背景信息和期望的输出格式。";
      facts.push(["输入内容", imageInput ? "文本、图片" : "文本"], ["输出内容", translation ? "译文" : "文本"]);
      if (typeof caps.stream === "boolean") facts.push(["响应方式", caps.stream ? "完整响应或 SSE 流式输出" : "完整响应"]);
      if (specs.reasoning || caps.reasoning) facts.push(["推理能力", "支持推理"]);
      if (caps.chat) routes.push(["POST", endpoints.chat.path, "用 messages 传入对话"]);
      if (caps.responses) routes.push(["POST", endpoints.responses.path, translation ? "提交原文与目标语言" : "用 input 传入内容"]);
      break;
    }
    case "image": {
      const count = specs.maxN ?? caps.maxN;
      description = imageInput ? "用提示词生成图片，也可提供参考图来描述希望保留的主体、构图或风格。"
        : "用提示词描述主体、场景和构图，生成图片。";
      facts.push(["输入内容", imageInput ? "提示词、参考图" : "提示词"], ["输出内容", count ? `单次最多生成 ${count} 张` : "图片"]);
      if (["doubao-seedream-5.5", "doubao-seedream-5.0-flash", "doubao-seedream-5.0-pro"].includes(model.id)) {
        const latest = model.id === "doubao-seedream-5.5";
        description = latest
          ? "可直接生成透明 PNG，或在参考图上标记编辑区域。企业方舟渠道可拆分图层并提取文字。"
          : "支持标记参考图编辑。企业方舟渠道可拆分图层，生成透明图片需一张带透明通道的 PNG 参考图。";
        facts[facts.length - 1] = ["普通生成", "单次 1 张"];
        facts.push(["图层拆分", latest ? "1 张底图和最多 99 个图层" : "1 张底图和最多 16 个图层"]);
      }
      if (specs.sizes?.length) facts.push(["图片尺寸", specs.sizes.join(" / ")]);
      if (specs.maxPromptCharacters) facts.push(["提示词上限", `${specs.maxPromptCharacters.toLocaleString("zh-CN")} 字符`]);
      if (specs.qualityLevels?.length) facts.push(["画质选项", specs.qualityLevels.map(key => qualities[key]).join(" / ")]);
      if (specs.sequentialImages) facts.push(["组图", "支持连续生成"]);
      if (caps.generations || caps.imageGeneration) routes.push(["POST", endpoints.image.path, "提交图片生成请求"]);
      if (specs.asyncTasks || caps.asyncTasks) routes.push(
        ["POST", "/v1/images/tasks", "创建异步图片任务"], ["GET", "/v1/images/tasks/{taskId}", "查询图片任务"]);
      break;
    }
    case "video": {
      description = specs.draftToFinal ? "支持先生成样片，确认镜头和动作后再转为成片。生成过程异步执行，使用任务 ID 查询进度。"
        : "提交视频生成任务后，使用任务 ID 查询进度并获取成片。";
      if (inputs) facts.push([specs.inputTypes?.includes("text") ? "输入内容" : "参考素材", inputs]);
      if (specs.durationMin && specs.durationMax) facts.push(["视频时长",
        `${specs.durationMin}–${specs.durationMax} 秒${specs.smartDuration ? "，支持智能时长" : ""}`]);
      if (specs.resolutions?.length) facts.push(["分辨率", specs.resolutions.join(" / ")]);
      if (specs.generateAudio) facts.push(["声音", "支持生成音频"]);
      if (specs.maxContent) facts.push(["内容项上限", `${specs.maxContent} 项`]);
      const limits = [specs.maxImages && `${specs.maxImages} 张图片`, specs.maxVideos && `${specs.maxVideos} 段视频`,
        specs.maxAudios && `${specs.maxAudios} 段音频`].filter(Boolean);
      if (limits.length) facts.push(["参考素材上限", limits.join("、")]);
      facts.push(["任务方式", caps.cancelSupported ? "异步，支持取消" : "异步查询"]);
      break;
    }
    case "embedding":
      description = "将内容转换为数值向量，用于语义检索、相似度匹配和聚类。建库和检索时请使用相同模型与向量维度。";
      facts.push(["输入内容", inputs || "文本"], ["输出内容", "数值向量"]);
      if (specs.dimensions?.length) facts.push(["向量维度", specs.dimensions.join(" / ")]);
      if (caps.embeddings) routes.push(["POST", "/v1/embeddings", "计算文本向量"]);
      if (caps.multimodal) routes.push(["POST", "/v1/embeddings/multimodal", "计算多模态向量"]);
      break;
    case "audio":
      if (caps.speech) {
        description = "将文本合成为语音，适合旁白和播报。响应直接返回音频数据，请按音频格式保存。";
        facts.push(["输入内容", "文本、音色"], ["输出内容", "音频二进制"]);
        routes.push(["POST", "/v1/audio/speech", "合成语音"]);
      } else if (caps.transcriptions) {
        description = "把录音转为文字，适合整理访谈和会议记录。提交后保留任务 ID，按需查询识别结果。";
        facts.push(["输入内容", "录音"], ["输出内容", "转写文本"]);
        routes.push(["POST", "/v1/audio/transcriptions", "提交录音"], ["GET", "/v1/audio/transcriptions/{taskId}", "查询转写结果"]);
      } else if (specs.audioGenerations) {
        const arkAudio = model.id === "doubao-seed-audio-1.5";
        description = arkAudio ? "支持文本生成音频、参考素材配音、音频分轨与视频翻配。分轨按各条音轨累计时长计量。"
          : "通过文本描述生成音频。返回内容可能包含音频链接、音频数据和时长。";
        facts.push(["输入内容", arkAudio ? "文本、音频、图片或视频" : "文本"], ["输出内容", arkAudio ? "音频、可选字幕与配音视频" : "音频"]);
        if (specs.maxDuration) facts.push(["时长上限", `${specs.maxDuration} 秒`]);
        routes.push(["POST", "/v1/audio/generations", "生成音频"]);
      }
  }
  if (imageInput && images) facts.push(["图片输入上限", `${images} 张`]);
  if (imageInput && typeof bytes === "number") facts.push(["单张图片上限", `${bytes / 1024 / 1024} MB`]);
  const formats = specs.outputFormats ?? specs.formats;
  if (formats?.length) facts.push(["输出格式", formats.join(" / ")]);
  return { description, facts, routes };
}
