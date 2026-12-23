# MaxModel 与阿里百炼模型目录

## 目录快照

本目录按 MaxModel 官方机器目录在 2026-12-04 核对；上游 `updated_at` 为 `1796313611`（UTC 秒），即 2026-12-03 16:00:11 UTC。快照含 113 个模型、9 个厂商组和 7 类 endpoint。运行时使用版本化静态文件 `backend/app/model_catalog/maxmodel-2026-12-04.json`，不在服务启动时联网同步。

新加入的 MaxModel 模型只写入全局目录，不会自动启用项目模型、渠道组或销售价。只有项目管理员显式启用模型并绑定可用渠道后，客户业务 Key 才能调用。渠道目录表示有协议映射，不保证供应商账号已获模型授权。

MaxModel 新渠道固定使用 `https://api.maxmodel.com/v1`。客户端只能传公开模型别名，不能指定供应商、渠道、Base URL 或真实上游模型 ID。图片任务遵循现有幂等规则；结果 URL 直接透传，可能过期。上游缺失的 token、图片数、音频 usage 保持未知。

## endpoint 与客户接口

| 目录 endpoint | MaxModel 官方路径 | 客户接口 |
|---|---|---|
| `chat` | `POST /v1/chat/completions` | `POST /v1/chat/completions`（含 SSE） |
| `responses` | `POST /v1/responses` | `POST /v1/responses` |
| `image` | `POST /v1/images/generations` | `POST /v1/images/generations` |
| `embedding` | `POST /v1/embeddings` | `POST /v1/embeddings` |
| `tts` | `POST /v1/audio/speech` | `POST /v1/audio/speech` |
| `transcription` | `POST /v1/audio/transcriptions` | `POST /v1/audio/transcriptions`；后端安全下载客户 HTTPS 音频 URL 后 multipart 上传 |


## MaxModel 当前完整快照

### Anthropic

| 对外模型 ID | endpoint | 目录能力 |
|---|---|---|
| `claude-fable-5` | `chat` | vision |
| `claude-fable-5-1` | `chat` | vision |
| `claude-fable-5-2` | `chat` | vision |
| `claude-haiku-4-5-20251001` | `chat` | vision |
| `claude-haiku-5-5` | `chat` | vision |
| `claude-opus-4-5-20251101` | `chat` | vision |
| `claude-opus-4-6` | `chat` | vision |
| `claude-opus-4-7` | `chat` | vision |
| `claude-opus-4-8` | `chat` | vision |
| `claude-opus-5` | `chat` | vision |
| `claude-opus-5-5` | `chat` | vision |
| `claude-sonnet-4-5-20250929` | `chat` | vision |
| `claude-sonnet-4-6` | `chat` | vision |
| `claude-sonnet-5` | `chat` | vision |
| `claude-sonnet-5-5` | `chat` | vision |

### DeepSeek

| 对外模型 ID | endpoint | 目录能力 |
|---|---|---|
| `deepseek-chat` | `chat` | — |
| `deepseek-reasoner` | `chat` | reasoning |
| `deepseek-v4-flash` | `chat` | — |
| `deepseek-v4-pro` | `chat` | — |

### Google

| 对外模型 ID | endpoint | 目录能力 |
|---|---|---|
| `gemini-2.5-flash` | `chat` | vision |
| `gemini-2.5-flash-lite` | `chat` | vision |
| `gemini-2.5-pro` | `chat` | vision |
| `gemini-3.1-flash-lite` | `chat` | vision |
| `gemini-3.1-pro-preview` | `chat` | vision |
| `gemini-3.5-flash` | `chat` | vision |
| `gemini-3.5-flash-lite` | `chat` | vision |
| `gemini-3.6-flash` | `chat` | vision |
| `gemini-3.7-flash` | `chat` | vision |
| `gemini-3.8-flash` | `chat` | vision |
| `gemini-3-pro-image-preview` | `chat` | image-generation |
| `gemini-4-argon` | `chat` | vision |
| `gemini-4-carbon` | `chat` | vision |
| `gemini-embedding-001` | `embedding` | embedding |

### OpenAI

| 对外模型 ID | endpoint | 目录能力 |
|---|---|---|
| `gpt-4.1` | `chat` | vision |
| `gpt-4.1-mini` | `chat` | vision |
| `gpt-4o` | `chat` | vision |
| `gpt-4o-mini` | `chat` | vision |
| `gpt-4o-mini-tts` | `tts` | tts |
| `gpt-4o-transcribe` | `transcription` | transcription |
| `gpt-5` | `chat` | vision |
| `gpt-5.1` | `chat` | vision |
| `gpt-5.2` | `chat` | vision |
| `gpt-5.2-pro` | `responses` | vision |
| `gpt-5.3-codex` | `responses` | vision |
| `gpt-5.4` | `chat` | vision |
| `gpt-5.4-mini` | `chat` | vision |
| `gpt-5.4-nano` | `chat` | vision |
| `gpt-5.4-pro` | `responses` | vision |
| `gpt-5.5` | `chat` | vision |
| `gpt-5.5-pro` | `responses` | vision |
| `gpt-5.6-luna` | `chat` | vision |
| `gpt-5.6-sol` | `chat` | vision |
| `gpt-5.6-terra` | `chat` | vision |
| `gpt-5-mini` | `chat` | vision |
| `gpt-5-nano` | `chat` | vision |
| `gpt-5-pro` | `responses` | vision |
| `gpt-6.1-sol` | `chat` | — |
| `gpt-6-astra` | `chat` | — |
| `gpt-image-1.5` | `image` | image-generation |
| `gpt-image-1-mini` | `image` | image-generation |
| `gpt-image-2` | `image` | image-generation |
| `o3` | `chat` | reasoning |
| `text-embedding-3-large` | `embedding` | embedding |
| `text-embedding-3-small` | `embedding` | embedding |
| `tts-1` | `tts` | tts |
| `tts-1-hd` | `tts` | tts |
| `whisper-1` | `transcription` | transcription |

### xAI

| 对外模型 ID | endpoint | 目录能力 |
|---|---|---|
| `grok-4` | `chat` | vision |
| `grok-4.20-0309-non-reasoning` | `chat` | vision |
| `grok-4.20-0309-reasoning` | `chat` | vision |
| `grok-4.3` | `chat` | vision |
| `grok-4.5` | `chat` | vision |
| `grok-4.6` | `chat` | vision |
| `grok-4.7` | `chat` | vision |
| `grok-code-fast-1` | `chat` | — |
| `grok-imagine-image` | `image` | image-generation |

### 字节跳动

| 对外模型 ID | endpoint | 目录能力 |
|---|---|---|
| `doubao-1-5-pro-32k` | `chat` | — |
| `doubao-seed-1-6` | `chat` | vision |
| `doubao-seed-1-8` | `chat` | vision |
| `doubao-seed-2-0-lite` | `chat` | vision |
| `doubao-seed-2-0-mini` | `chat` | vision |
| `doubao-seed-2-0-pro` | `chat` | vision |
| `doubao-seedream-4-0` | `image` | image-generation |

### 智谱

| 对外模型 ID | endpoint | 目录能力 |
|---|---|---|
| `glm-4.5` | `chat` | — |
| `glm-4.5-air` | `chat` | — |
| `glm-4.5v` | `chat` | — |
| `glm-4.6` | `chat` | — |
| `glm-4.6v` | `chat` | — |
| `glm-4.7` | `chat` | — |
| `glm-4.7-flashx` | `chat` | — |
| `glm-5` | `chat` | — |
| `glm-5.1` | `chat` | — |
| `glm-5.2` | `chat` | — |
| `glm-5-turbo` | `chat` | — |
| `glm-5v-turbo` | `chat` | — |

### 百度

| 对外模型 ID | endpoint | 目录能力 |
|---|---|---|
| `ernie-5.1` | `chat` | — |
| `ernie-x1-32k` | `chat` | reasoning |

### 阿里巴巴

| 对外模型 ID | endpoint | 目录能力 |
|---|---|---|
| `qwen3.7-max` | `chat` | — |
| `qwen3.7-plus` | `chat` | — |
| `qwen3.8-flash` | `chat` | — |
| `qwen3.8-max` | `chat` | — |
| `qwen3-coder-flash` | `chat` | — |
| `qwen3-vl-plus` | `chat` | vision |
| `qwen-flash` | `chat` | — |
| `qwen-image-edit` | `image` | image-generation |
| `qwen-image-max` | `image` | image-generation |
| `qwen-image-plus` | `image` | image-generation |
| `qwen-max` | `chat` | — |
| `qwen-plus` | `chat` | — |
| `qwen-turbo` | `chat` | — |
| `text-embedding-v3` | `embedding` | embedding |
| `text-embedding-v4` | `embedding` | embedding |

## 阿里百炼当前可直连的同名模型

只开放 MaxModel 阿里巴巴组中阿里官方当前支持且模型 ID 完全相同的项目。2026-12-04 核对出的交集为 11 个；`qwen-turbo`、`qwen-image-edit`、`qwen-image-max`、`qwen-image-plus` 已在阿里百炼官方下线名单中，因此不会成为阿里百炼候选，但仍保留在上方 MaxModel 历史快照中。以下模型没有默认销售价或项目绑定。

| 同名模型 ID | 阿里百炼接口能力 | 视觉输入 | 已登记可用地域 |
|---|---|---:|---|
| `qwen3.7-max` | Chat、Responses、流式 | 否 | 北京、新加坡、德国、美国、日本 |
| `qwen3.7-plus` | Chat、Responses、流式 | 是 | 北京、新加坡 |
| `qwen3.8-flash` | Chat、Responses、流式 | 是 | 北京、新加坡、德国、美国、日本 |
| `qwen3.8-max` | Chat、Responses、流式 | 是 | 北京、新加坡、德国、美国、日本 |
| `qwen3-coder-flash` | Chat、流式 | 否 | 北京、新加坡、德国 |
| `qwen3-vl-plus` | Chat、流式 | 是 | 北京、新加坡、德国 |
| `qwen-flash` | Chat、流式 | 否 | 北京、新加坡、德国 |
| `qwen-max` | Chat、流式 | 否 | 北京 |
| `qwen-plus` | Chat、流式 | 否 | 北京、新加坡、德国、美国 |
| `text-embedding-v3` | 文本 Embedding | — | 北京、新加坡 |
| `text-embedding-v4` | 文本 Embedding | — | 北京、新加坡 |

阿里百炼 Workspace 专属域名由固定 Workspace ID 与受支持地域组成：`https://{WorkspaceId}.{region}.maas.aliyuncs.com`。Chat、Responses 和 Embedding 分别使用 `/compatible-mode/v1/chat/completions`、`/compatible-mode/v1/responses` 和 `/compatible-mode/v1/embeddings`。当前路由不允许客户端覆盖域名。

截至核对日，官方计划于 2027-03-01（以实际变更时间为准）下线 `qwen-flash`、`qwen-max`、`qwen-plus`、`qwen3-coder-flash` 和 `qwen3-vl-plus`。代码只在仍可调用期间开放，届时应按官方公告重新审核。

## 官方资料

- [MaxModel 机器目录](https://www.maxmodel.com/models/list.json)
- [MaxModel API 协议](https://www.maxmodel.com/docs/)
- [阿里百炼模型下线机制](https://help.aliyun.com/zh/model-studio/model-depreciation)
- [阿里百炼 Workspace 地域域名](https://help.aliyun.com/zh/model-studio/regions/)
- [阿里百炼兼容 Chat](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions)
- [阿里百炼兼容 Responses](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-responses)
- [阿里百炼文本向量 API](https://help.aliyun.com/zh/model-studio/text-embedding-synchronous-api)
