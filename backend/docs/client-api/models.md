# 模型目录与价格

[文档首页](../../CLIENT_API.md) · [鉴权与通用约定](basics.md) · [错误与安全重试](errors.md)

## 查询可用模型

```bash
curl "$BASE_URL/v1/models" \
  -H "Authorization: Bearer $API_KEY"
```

只返回当前项目已启用且至少有一个可用兼容渠道的模型。`manufacturer` 表示模型品牌，`capabilities` 表示平台对外开放的能力；目录不返回渠道或供应商信息。同一项目的有效业务 Key 共享模型授权；任务访问仍按创建任务的 Key 隔离。请求中的 `model` 必须原样使用返回的 `id`，不能拼接版本号或真实上游模型 ID。目录查询不会发起付费推理。若首次推理返回 model_request_rejected，请保留 request_id，供管理员核对具体版本和渠道权限。

ModelTop 渠道当前只接入 `gpt-image-2`、`gpt-image-2.5-flare` 和 `gpt-image-2.5-sunburst` 三款图片模型；Seedance 视频型号不再通过 ModelTop 路由。

MaxModel 按核对日接入完整的 113 模型静态目录，包含全部 9 个厂商组和 7 类 endpoint；[MaxModel 完整模型 ID、endpoint 和阿里百炼同名模型能力](../../MAXMODEL_MODEL_CATALOG.md)。阿里百炼只开放当前官方仍可调用的 11 个同名模型，不开放已下线的 Qwen ID。渠道可用性不等于项目授权，实际可调用目录仍以当前业务 Key 的 `/v1/models` 返回为准。

响应示例：

```json
{
  "object": "list",
  "data": [
    {
      "id": "doubao-seed-2.0-lite",
      "object": "model",
      "created": 0,
      "owned_by": "richbest",
      "manufacturer": "bytedance",
      "display_name": "Doubao Seed 2.0 Lite",
      "modality": "text",
      "capabilities": {
        "chat": true,
        "responses": true,
        "stream": true,
        "imageInput": true,
        "vision": true
      }
    }
  ]
}
```

`data` 为空不代表业务 Key 无效，而是该 Key 所属项目尚未开通可用模型。客户端应使用返回的 `id` 作为后续请求的 `model`，不要缓存或猜测未返回的模型。如需使用其他模型，请联系管理员为当前项目开通；开通后项目下现有业务 Key 可直接使用，无需重新签发。

### DeepSeek V4.1 Flash 版本选择

需要固定标准版时，使用项目已开通的完整 ID。2026 年 10 月 17 日版为 `deepseek-v4.1-flash-1017`，2026 年 12 月 14 日版为 `deepseek-v4.1-flash-1214`。两个版本分别授权、限流和计价。模型广场可以按 `1017`、`1214` 或完整日期搜索。

原有 `deepseek-v4.1-flash` 是兼容 ID，沿用原配置，无法保证固定版本。开通兼容 ID 不会自动获得两个固定版的权限。切换前请先核对 `/v1/models` 和 `/v1/pricing` 中完全匹配的 ID。

## 模型与接口对照表

此表列出当前渠道目录中可路由的公开模型。实际能力由本次请求选中的兼容渠道决定；项目是否已开通以 `/v1/models` 为准，模型别名不代表默认项目授权或销售价格。

| 对外模型别名 | 能力 | 发起请求接口 | 响应方式或结果接口 | 独立参考 |
|---|---|---|---|---|
| `deepseek-v4.1-flash-1017` | 1017 标准版，文本对话、图片输入 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#deepseek-v41-flash-1017) |
| `deepseek-v4.1-flash-1214` | 1214 标准版，文本对话、图片输入 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#deepseek-v41-flash-1214) |
| `deepseek-v4.1-flash` | 兼容 ID，能力以项目为准 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#deepseek-v41-flash) |
| `deepseek-v4-pro` | 文本对话 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#deepseek-v4-pro) |
| `glm-5.2` | 文本对话 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-52) |
| `doubao-seedream-5.0-pro` | 图片生成、参考图输入 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#doubao-seedream-50-pro) |
| `doubao-seedream-4.0` | 图片生成、参考图输入 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#doubao-seedream-40) |
| `coze-2.2-turbo` | 文本对话、图片输入 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#coze-22-turbo) |
| `doubao-seed-2.1-pro` | 文本对话、图片输入 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-21-pro) |
| `doubao-seed-2.1-turbo` | 文本对话、图片输入 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-21-turbo) |
| `doubao-seed-2.0-pro` | 文本对话、图片输入 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-20-pro) |
| `doubao-seed-2.0-lite` | 文本对话、图片输入 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-20-lite) |
| `doubao-seed-2.0-mini` | 文本对话、图片输入 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-20-mini) |
| `doubao-seed-evolving` | 文本对话、图片输入 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-evolving) |
| `doubao-seed-character` | 文本对话 | `POST /v1/chat/completions`<br>`POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-character) |
| `doubao-seed-translation` | 文本对话 | `POST /v1/responses` | JSON | [查看接口](model-reference.md#doubao-seed-translation) |
| `doubao-seedance-2.6` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#doubao-seedance-26) |
| `doubao-seedance-2.5-flash` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#doubao-seedance-25-flash) |
| `doubao-seedance-2.5` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#doubao-seedance-25) |
| `doubao-seedance-2.0` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#doubao-seedance-20) |
| `doubao-seedance-2.0-fast` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#doubao-seedance-20-fast) |
| `doubao-seedance-2.0-mini` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#doubao-seedance-20-mini) |
| `dreamina-seedance-2.5` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#dreamina-seedance-25) |
| `dreamina-seedance-2.0` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#dreamina-seedance-20) |
| `dreamina-seedance-2.0-fast` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#dreamina-seedance-20-fast) |
| `dreamina-seedance-2.0-mini` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#dreamina-seedance-20-mini) |
| `dola-seedream-5.0-pro` | 图片生成、参考图输入 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#dola-seedream-50-pro) |
| `dola-seedream-5.0-flash` | 图片生成、参考图输入 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#dola-seedream-50-flash) |
| `dola-seedream-5.0-lite` | 图片生成、参考图输入 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#dola-seedream-50-lite) |
| `wan3.0-video` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#wan30-video) |
| `minimax-h3` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#minimax-h3) |
| `doubao-embedding-vision` | 文本向量化 | `POST /v1/embeddings` | 同步 JSON 向量 | [查看接口](model-reference.md#doubao-embedding-vision) |
| `doubao-seed-tts-2.0` | 语音合成 | `POST /v1/audio/speech` | 音频二进制响应 | [查看接口](model-reference.md#doubao-seed-tts-20) |
| `doubao-seedasr-2.0` | 异步录音识别 | `POST /v1/audio/transcriptions` | `GET /v1/audio/transcriptions/{taskId}` | [查看接口](model-reference.md#doubao-seedasr-20) |
| `doubao-seed-audio-1.0` | 音频生成 | `POST /v1/audio/generations` | 同步 JSON 或异步结果（按渠道能力） | [查看接口](model-reference.md#doubao-seed-audio-10) |
| `gpt-image-2` | 图片生成 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#gpt-image-2) |
| `gpt-image-2.5-flare` | 图片生成 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#gpt-image-25-flare) |
| `gpt-image-2.5-sunburst` | 图片生成 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#gpt-image-25-sunburst) |
| `vega-1.0-lite` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#vega-10-lite) |
| `vega-image-1.0-lite` | 图片生成、参考图输入 | `POST /v1/images/generations`<br>`POST /v1/images/tasks` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#vega-image-10-lite) |
| `vega-image-1.0-flash` | 图片生成、参考图输入 | `POST /v1/images/generations`<br>`POST /v1/images/tasks` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#vega-image-10-flash) |
| `vega-image-1.0-pro` | 图片生成、参考图输入 | `POST /v1/images/generations`<br>`POST /v1/images/tasks` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#vega-image-10-pro) |
| `claude-fable-5` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-fable-5) |
| `claude-fable-5-1` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-fable-5-1) |
| `claude-fable-5-2` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-fable-5-2) |
| `claude-haiku-4-5-20251001` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-haiku-4-5-20251001) |
| `claude-haiku-5-5` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-haiku-5-5) |
| `claude-opus-4-5-20251101` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-opus-4-5-20251101) |
| `claude-opus-4-6` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-opus-4-6) |
| `claude-opus-4-7` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-opus-4-7) |
| `claude-opus-4-8` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-opus-4-8) |
| `claude-opus-5` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-opus-5) |
| `claude-opus-5-5` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-opus-5-5) |
| `claude-sonnet-4-5-20250929` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-sonnet-4-5-20250929) |
| `claude-sonnet-4-6` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-sonnet-4-6) |
| `claude-sonnet-5` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-sonnet-5) |
| `claude-sonnet-5-5` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#claude-sonnet-5-5) |
| `deepseek-chat` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#deepseek-chat) |
| `deepseek-reasoner` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#deepseek-reasoner) |
| `deepseek-v4-flash` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#deepseek-v4-flash) |
| `doubao-1-5-pro-32k` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-1-5-pro-32k) |
| `doubao-seed-1-6` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-1-6) |
| `doubao-seed-1-8` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-1-8) |
| `doubao-seed-2-0-lite` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-2-0-lite) |
| `doubao-seed-2-0-mini` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-2-0-mini) |
| `doubao-seed-2-0-pro` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#doubao-seed-2-0-pro) |
| `doubao-seedance-2-0` | 异步视频生成 | `POST /api/v3/contents/generations/tasks` | `GET /api/v3/contents/generations/tasks/{taskId}` | [查看接口](model-reference.md#doubao-seedance-2-0) |
| `doubao-seedream-4-0` | 图片生成 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#doubao-seedream-4-0) |
| `ernie-5.1` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#ernie-51) |
| `ernie-x1-32k` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#ernie-x1-32k) |
| `gemini-2.5-flash` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-25-flash) |
| `gemini-2.5-flash-lite` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-25-flash-lite) |
| `gemini-2.5-pro` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-25-pro) |
| `gemini-3.1-flash-lite` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-31-flash-lite) |
| `gemini-3.1-pro-preview` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-31-pro-preview) |
| `gemini-3.5-flash` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-35-flash) |
| `gemini-3.5-flash-lite` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-35-flash-lite) |
| `gemini-3.6-flash` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-36-flash) |
| `gemini-3.7-flash` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-37-flash) |
| `gemini-3.8-flash` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-38-flash) |
| `gemini-3-pro-image-preview` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-3-pro-image-preview) |
| `gemini-4-argon` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-4-argon) |
| `gemini-4-carbon` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gemini-4-carbon) |
| `gemini-embedding-001` | 文本向量化 | `POST /v1/embeddings` | 同步 JSON 向量 | [查看接口](model-reference.md#gemini-embedding-001) |
| `glm-4.5` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-45) |
| `glm-4.5-air` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-45-air) |
| `glm-4.5v` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-45v) |
| `glm-4.6` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-46) |
| `glm-4.6v` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-46v) |
| `glm-4.7` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-47) |
| `glm-4.7-flashx` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-47-flashx) |
| `glm-5` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-5) |
| `glm-5.1` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-51) |
| `glm-5-turbo` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-5-turbo) |
| `glm-5v-turbo` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#glm-5v-turbo) |
| `gpt-4.1` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-41) |
| `gpt-4.1-mini` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-41-mini) |
| `gpt-4o` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-4o) |
| `gpt-4o-mini` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-4o-mini) |
| `gpt-4o-mini-tts` | 语音合成 | `POST /v1/audio/speech` | 音频二进制响应 | [查看接口](model-reference.md#gpt-4o-mini-tts) |
| `gpt-4o-transcribe` | 异步录音识别 | `POST /v1/audio/transcriptions` | `GET /v1/audio/transcriptions/{taskId}` | [查看接口](model-reference.md#gpt-4o-transcribe) |
| `gpt-5` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-5) |
| `gpt-5.1` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-51) |
| `gpt-5.2` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-52) |
| `gpt-5.2-pro` | 文本对话、图片输入 | `POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-52-pro) |
| `gpt-5.3-codex` | 文本对话、图片输入 | `POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-53-codex) |
| `gpt-5.4` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-54) |
| `gpt-5.4-mini` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-54-mini) |
| `gpt-5.4-nano` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-54-nano) |
| `gpt-5.4-pro` | 文本对话、图片输入 | `POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-54-pro) |
| `gpt-5.5` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-55) |
| `gpt-5.5-pro` | 文本对话、图片输入 | `POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-55-pro) |
| `gpt-5.6-luna` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-56-luna) |
| `gpt-5.6-sol` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-56-sol) |
| `gpt-5.6-terra` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-56-terra) |
| `gpt-5-mini` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-5-mini) |
| `gpt-5-nano` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-5-nano) |
| `gpt-5-pro` | 文本对话、图片输入 | `POST /v1/responses` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-5-pro) |
| `gpt-6.1-sol` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-61-sol) |
| `gpt-6-astra` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#gpt-6-astra) |
| `gpt-image-1.5` | 图片生成 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#gpt-image-15) |
| `gpt-image-1-mini` | 图片生成 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#gpt-image-1-mini) |
| `grok-4` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#grok-4) |
| `grok-4.20-0309-non-reasoning` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#grok-420-0309-non-reasoning) |
| `grok-4.20-0309-reasoning` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#grok-420-0309-reasoning) |
| `grok-4.3` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#grok-43) |
| `grok-4.5` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#grok-45) |
| `grok-4.6` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#grok-46) |
| `grok-4.7` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#grok-47) |
| `grok-code-fast-1` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#grok-code-fast-1) |
| `grok-imagine-image` | 图片生成 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#grok-imagine-image) |
| `o3` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#o3) |
| `qwen3.7-max` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen37-max) |
| `qwen3.7-plus` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen37-plus) |
| `qwen3.8-flash` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen38-flash) |
| `qwen3.8-max` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen38-max) |
| `qwen3-coder-flash` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen3-coder-flash) |
| `qwen3-vl-plus` | 文本对话、图片输入 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen3-vl-plus) |
| `qwen-flash` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen-flash) |
| `qwen-image-edit` | 图片生成、参考图输入 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#qwen-image-edit) |
| `qwen-image-max` | 图片生成 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#qwen-image-max) |
| `qwen-image-plus` | 图片生成 | `POST /v1/images/generations` | 同步 JSON；结果为供应商 URL | [查看接口](model-reference.md#qwen-image-plus) |
| `qwen-max` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen-max) |
| `qwen-plus` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen-plus) |
| `qwen-turbo` | 文本对话 | `POST /v1/chat/completions` | JSON 或 SSE 流式响应 | [查看接口](model-reference.md#qwen-turbo) |
| `text-embedding-3-large` | 文本向量化 | `POST /v1/embeddings` | 同步 JSON 向量 | [查看接口](model-reference.md#text-embedding-3-large) |
| `text-embedding-3-small` | 文本向量化 | `POST /v1/embeddings` | 同步 JSON 向量 | [查看接口](model-reference.md#text-embedding-3-small) |
| `text-embedding-v3` | 文本向量化 | `POST /v1/embeddings` | 同步 JSON 向量 | [查看接口](model-reference.md#text-embedding-v3) |
| `text-embedding-v4` | 文本向量化 | `POST /v1/embeddings` | 同步 JSON 向量 | [查看接口](model-reference.md#text-embedding-v4) |
| `tts-1` | 语音合成 | `POST /v1/audio/speech` | 音频二进制响应 | [查看接口](model-reference.md#tts-1) |
| `tts-1-hd` | 语音合成 | `POST /v1/audio/speech` | 音频二进制响应 | [查看接口](model-reference.md#tts-1-hd) |
| `whisper-1` | 异步录音识别 | `POST /v1/audio/transcriptions` | `GET /v1/audio/transcriptions/{taskId}` | [查看接口](model-reference.md#whisper-1) |

## 平台用量与计量规则

模型接口的 `usage` 只展示上游实际提供的 Token 和平台能确认的媒体指标。输入、输出和总 Token 可能分别缺省，详见[用量字段](../../CLIENT_API.md#平台用量)。响应中的 Token 不随计量规则切换而改变。

下表列出平台独立记录的内部计量指标。项目启用月结后，切换前的账期仍按原规则结算，切换后使用对应版本的平台计量记录。平台分词结果和上游实报 Token 可能不同。

| 规则版本 | 操作 | 平台计量单位 |
|---|---|---|
| `text-v2` | Chat、Responses | 输入与公开输出 Token；支持图片输入的模型另计有效图片项 |
| `embedding-v1` | Embeddings | 输入 Token；多模态操作另计图片项及输入视频秒数 |
| `image-v1` | 同步/异步图片 | 成功输出图片数及有效输入图片数；公开提示文本使用平台 Token 规则 |
| `video-v1` | 视频任务 | 本地测得的输入/输出媒体秒数及有效图片项；文本提示按平台 Token 规则 |
| `tts-v1` | 语音合成 | 规范化输入字符数 |
| `asr-v1` | 录音识别 | 本地测得的输入音频秒数 |
| `audio-v1` | 音频生成 | 本地测得的输出音频秒数及公开文本输入 Token |

模型别名、公开操作、销售维度和规则版本的完整对照见[平台用量与计量规则](../platform-meter-inventory.md)。

## 查询模型价格

```bash
curl "$BASE_URL/v1/pricing" \
  -H "Authorization: Bearer $API_KEY"
```

该接口使用与其他客户接口相同的业务 Key 鉴权，只返回当前业务 Key 所属项目已启用且渠道可用的模型，不会返回其他项目或尚未开通的模型。可使用可选查询参数 `model` 按模型别名或展示名称进行不区分大小写的包含匹配：

```bash
curl "$BASE_URL/v1/pricing?model=glm-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

`model` 长度为 1～128 个字符，包含空格或其他特殊字符时应进行 URL 编码。不传该参数时返回当前项目的完整可用模型价格表；未匹配到模型时仍返回 `200`，但 `data` 为空数组。

完整响应示例：

```json
{
  "object": "list",
  "month": "2026-09",
  "currency": "CNY",
  "tax_inclusive": false,
  "billing_enabled": true,
  "discount_bps": 8000,
  "data": [
    {
      "id": "glm-5.2",
      "object": "model_price",
      "display_name": "GLM 5.2",
      "modality": "text",
      "currency": "CNY",
      "tax_inclusive": false,
      "configured": true,
      "price_source": "sales",
      "prices": [
        {
          "metric": "input_tokens",
          "dimension": null,
          "unit_size": 1000000,
          "list_price_yuan": "8.000000",
          "effective_price_yuan": "6.400000"
        },
        {
          "metric": "output_tokens",
          "dimension": null,
          "unit_size": 1000000,
          "list_price_yuan": "28.000000",
          "effective_price_yuan": "22.400000"
        }
      ]
    }
  ]
}
```

顶层字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `month` | string | 当前价格账期，格式为 `YYYY-MM` |
| `currency` | string | 固定为人民币 `CNY` |
| `tax_inclusive` | boolean | 当前固定为 `false`，表示税前价格 |
| `billing_enabled` | boolean | 当前项目是否已启用账单归集；为 `false` 时仍可查询参考价 |
| `discount_bps` | integer | 当前项目价格系数，`10000` 为原价、`8000` 为八折 |
| `data` | array | 当前项目可用模型的价格列表 |

模型及价格字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 请求模型接口时使用的公开模型名称 |
| `display_name` | string | 用于界面展示的模型名称 |
| `modality` | string | `text`、`image`、`video`、`embedding` 或 `audio` |
| `configured` | boolean | 是否已有可用价格；为 `false` 时 `prices` 为空且不代表免费 |
| `price_source` | string/null | `sales` 表示平台售价，`official` 表示上游原价，没有适用价格时为 `null` |
| `prices[].metric` | string | 生效价目的平台计量指标，例如输入/输出 Token、图片张数、视频/音频秒数或字符数 |
| `prices[].dimension` | string/null | 上下文档位、图片规格、分辨率和是否包含视频输入等计价维度 |
| `prices[].unit_size` | integer | 对应单价所覆盖的计量单位数量，例如 `1000000` 表示每百万 Token |
| `prices[].list_price_yuan` | string | 平台公开税前单价，使用十进制字符串返回 |
| `prices[].effective_price_yuan` | string | 应用当前项目价格系数后的税前单价 |

只有单价明确返回 `"0.000000"` 才表示免费。金额字段必须作为十进制字符串处理，不要转换成二进制浮点数后用于最终金额计算。价格接口用于调用前查询，实际结算仍以服务端记录的成功用量和对应账期价格为准。

常见响应：

| HTTP 状态 | 说明 |
|---|---|
| `200` | 查询成功；未匹配模型时 `data` 为空 |
| `401` | 业务 Key 缺失、无效或已停用 |
| `422` | `model` 参数为空或长度超过限制 |
| `503` | 模型中转功能当前未启用 |

## 平台计量与价目生效

`list_price_yuan` 是折扣前的人民币单价，`effective_price_yuan` 是应用项目折扣后的单价。企业月结优先采用平台配置的当期售价，包括明确的零元。模型没有生效售价时，使用当期适用的上游原价。外币刊例价按价目生效时的汇率快照折算。下表列出可能的计价维度。

| 模型 | `metric` | `unit_size` | `dimension` | 含义 |
|---|---|---|---|---|
| 文本模型 | `input_tokens`、`output_tokens` | `1000000` | 空值 | 本地固定版本 tokenizer 对规范化输入和公开输出计数 |
| 图片模型 | `image` | `1` | `input`、`output` | 按实际输入图片项数与成功输出图片数计量 |
| 视频模型 | `video_second` | `1` | `input`、`output:<resolution>[:video]` | 输入素材和成功输出媒体的本地实测秒数；支持相应模型维度时按分辨率/视频输入区分 |
| 向量模型 | `input_tokens` | `1000000` | 空值 | 按固定版本 tokenizer 统计输入文本 |
| 语音模型 | `characters` 或 `audio_second` | `10000` 字符或 `1` 秒 | `input`、`output` | TTS 按请求文本字符数；识别和音频生成按实际媒体时长 |

当价目使用 `video_second` 时，平台读取视频并测量输出时长。无法测量时保留成功结果，时长进入待核算，不用请求时长或 Token 数替代。以下示例仅展示秒数。

```json
{"model": "dreamina-seedance-2.0-mini", "usage": {"output_video_seconds": 4.125}}
```

`output_video_seconds` 对应 `/v1/pricing` 中 `video_second` 的视频输出时长价目。若单价按秒配置，则 4.125 秒的原价金额为 `4.125 × list_price_yuan`。视频输入时长（如适用）使用独立的输入维度计价。若当期价目按 `output_tokens` 计量，请核对上游实报的 `completion_tokens` 或 `output_tokens`，不要用输入或总 Token 代替。历史已确认账单不会重算。

项目价格系数（`discount_bps`）对全部模型统一生效，`/v1/pricing` 与企业月度账单使用同一份生效价目。实际计算先按真实用量和单价得到折前金额，再应用一次项目折扣。已设置部分售价的模型按该套规则结算，不混用其他价目。平台独立计量和个人钱包仍需对应的明确售价。

具体人民币单价以 `/v1/pricing` 为准。项目的 `billing_enabled` 表示是否已启用月结，返回用量本身不表示已经扣费。

找不到匹配单价时，系统保留调用记录和已知用量，金额待核算。缺失的真实细分用量不能按零补齐，也不能用总 Token 代替。渠道变化不会自动改变模型单价。

`billing_enabled=false` 只表示项目未启用本系统账单归集，不代表供应商调用免费。该公开接口不提供账单、调整项或支付状态。
