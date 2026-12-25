# 语音与音频

请求体顶层必填 [`safety_identifier`](basics.md#模型用户标识)。请将示例值替换为当前用户的固定脱敏 ID。

[文档首页](../../CLIENT_API.md) · [鉴权与通用约定](basics.md) · [错误与安全重试](errors.md)

所有音频接口使用星辰平台业务 Key 与公开模型别名，不提交语音 AppID、Access Token、Cluster 或资源 ID。需要音色或模型时请联系管理员开通。

## 语音合成

`POST /v1/audio/speech`

请求：JSON。成功响应：音频二进制。

语音合成字段：

| 字段 | 必填 | 默认值与约束 |
|---|---:|---|
| `model` | 是 | 必须为可用的 `doubao-seed-tts-2.0` 别名 |
| `input` | 是 | 1～10000 个字符 |
| `voice` | 是 | 当前语音项目已开通的 TTS 2.0 音色 ID，最长 128 个字符 |
| `response_format` | 否 | 默认 `mp3`；可选 `mp3`、`pcm`、`ogg_opus` |
| `sample_rate` | 否 | 默认 `24000`；可选 `8000`、`16000`、`22050`、`24000`、`32000`、`44100`、`48000` |
| `speed` | 否 | 默认 `0`；范围 `-50`～`100` 的整数 |

语音合成成功时直接返回音频二进制，Content-Type 分别为 `audio/mpeg`、`audio/L16` 或 `audio/ogg`，响应头包含 `X-Request-Id`，不要把响应体按 JSON 解析。

输入、输出和总 Token 分别通过 `X-Platform-Usage-Input-Tokens`、`X-Platform-Usage-Output-Tokens` 和 `X-Platform-Usage-Total-Tokens` 返回。每个响应头只在上游报告对应数字时出现。平台统计的文本字符数单独放在 `X-Platform-Usage-Characters`，不会转换为 Token。

语音合成示例（`voice` 必须是当前语音项目已开通的 TTS 2.0 音色 ID）：

```bash
curl "$BASE_URL/v1/audio/speech" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model":"doubao-seed-tts-2.0",
    "safety_identifier": "userid-7f2a94bc51e8",
    "input":"欢迎使用星辰平台创作空间",
    "voice":"zh_female_vv_uranus_bigtts",
    "response_format":"mp3"
  }' \
  --output speech.mp3
```

## 创建录音识别任务

`POST /v1/audio/transcriptions`

请求：JSON（音频 URL），不是文件 multipart。成功返回 `202`，然后查询任务。

录音识别字段：

| 字段 | 必填 | 默认值与约束 |
|---|---:|---|
| `model` | 是 | 必须为可用的 `doubao-seedasr-2.0` 别名 |
| `url` | 是 | 公网可访问的 HTTPS 音频 URL，最长 2048 个字符 |
| `language` | 否 | 语言提示；省略时由供应商处理 |
| `enable_speaker_info` | 否 | 默认 `false`，是否返回说话人信息 |

录音识别创建成功返回 `202`。创建和查询都必须使用同一枚业务 Key；`Idempotency-Key` 可选，见[幂等与断线恢复](errors.md#幂等与断线恢复)。任务响应固定包含 `id`、`object=audio.transcription`、`model`、`status` 和 `created_at`；成功后增加 `text` 和可用时的 `duration`，失败时增加 `error.code` 与 `error.message`。

录音识别只接受公网可访问的 HTTPS 音频 URL，并使用异步任务：

```bash
curl "$BASE_URL/v1/audio/transcriptions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: asr-order-001" \
  -d '{"safety_identifier":"userid-7f2a94bc51e8","model":"doubao-seedasr-2.0","url":"https://example.com/meeting.mp3"}'
```

保存 `202` 响应中的 `id`，作为下文的 `TASK_ID`；不要使用示例 ID 查询自己的任务。

## 查询录音识别任务

`GET /v1/audio/transcriptions/{taskId}`

任务状态为 `queued`、`running`、`succeeded` 或 `failed`。成功时读取 `text`、可用时的 `duration` 和 `usage`。其中 `input_audio_seconds` 来自平台对提交文件的测量，Token 字段仅在上游提供时出现。创建返回 `202` 后请检查任务状态，轮询到 `succeeded` 时读取一次最终用量。重复查询不会重复记账，失败任务不产生成功用量。

将创建返回的 `id` 设置为环境变量 `TASK_ID`，使用创建时的同一枚业务 Key 每 5～10 秒查询，直到终态：

```bash
curl "$BASE_URL/v1/audio/transcriptions/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

```json
{
  "id": "asr_example",
  "object": "audio.transcription",
  "model": "doubao-seedasr-2.0",
  "status": "succeeded",
  "created_at": 1792108800,
  "text": "欢迎使用星辰平台。",
  "duration": 2.5
}
```

## 音频生成

`POST /v1/audio/generations`

请求、响应：JSON。

音频生成字段：

| 字段 | 必填 | 说明 |
|---|---:|---|
| `model` | 是 | 必须为可用的 `doubao-seed-audio-1.0` 别名 |
| `prompt` | 是 | 1～4000 个字符 |
| `speaker` | 否 | 供应商支持的音色或说话人参数 |
| `audio_url` / `audio_data` | 否 | 可选音频参考输入 |
| `image_url` / `image_data` | 否 | 可选图片参考输入 |
| `duration` | 否 | 期望时长，由供应商校验 |
| `format` | 否 | 期望输出格式，由供应商校验 |

音频生成成功响应包含 `created`、公开模型别名 `model` 和 `data` 数组；`data[0]` 可能包含 `url`、`audio`、`duration`、`original_duration` 或 `subtitle`，只返回供应商实际提供的字段，响应头包含 `X-Request-Id`。

音频生成示例：

```bash
curl "$BASE_URL/v1/audio/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"safety_identifier":"userid-7f2a94bc51e8","model":"doubao-seed-audio-1.0","prompt":"雨夜咖啡馆，轻柔爵士乐与窗外雨声","format":"mp3"}'
```

响应可能包含供应商 HTTPS `url` 或音频 Base64。URL 的有效期由供应商决定，域名和签名参数可能可见；请及时下载保存。计量读取失败不会影响结果返回，用量可能待核算。音频 Base64 可按原格式解码。本系统不会自动归档媒体。

音频生成成功时，`usage.output_audio_seconds` 表示平台实测的输出音频时长。无法测量时保留生成结果并返回 `platform_usage_status: "pending"`。无论时长是否可用，Token 字段都只取上游实际返回的数值。

## Seed Audio 1.5

`POST /v1/audio/generations` 同步返回 JSON。先用项目业务 Key 查询 `GET /v1/models` 核对授权。所有模式均需传入当前终端用户的稳定脱敏标识。只使用已获授权的声音、肖像和视频素材。

### 请求参数

| 字段 | 必填 | 说明 |
|---|---|---|
| `model` | 是 | `doubao-seed-audio-1.5` |
| `safety_identifier` | 是 | 同一终端用户固定使用同一个脱敏 ID |
| `mode` | 否 | 默认 `generate`。分轨用 `separate`，翻配用 `dub` |
| `prompt` | 生成、分轨必填 | 1～10000 字符。可描述期望时长，省略 `duration`。翻配时不传 |
| `format` | 否 | 默认 `wav`，也支持 `mp3`、`ogg_opus` |
| `audio_url` | 否 | 公网 HTTPS 音频地址或地址数组。生成时每段 2～30 秒，分轨仅一段 2～360 秒的 WAV 或 MP3 |
| `speaker` | 否 | 预置音色 ID。仅生成可用，与参考音频合计最多 6 个 |
| `image_url` | 否 | 一张人物图片的公网 HTTPS 地址，用于匹配音色，不能和其他参考素材混用 |
| `video_url` | 否 | 一段 4～360 秒的 MP4 或 MOV 的公网 HTTPS 地址。生成模式作为配音参考，翻配模式为必填且不传其他素材 |
| `target_language` | 翻配必填 | 如 `zh`、`en`、`ja`、`fr`。仅翻配可用 |
| `include` | 否 | 字符串数组，可选 `subtitles.srt`、`subtitles.jsonl`。含视频时可选 `video_url`。翻配另支持 `subtitles_source.srt` 和 `subtitles_source.jsonl`。分轨不支持附加产物 |

### 请求示例

```bash
curl "$BASE_URL/v1/audio/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"safety_identifier":"userid-7f2a94bc51e8","model":"doubao-seed-audio-1.5","prompt":"窗外轻柔的雨声，约 5 秒，无人声和音乐","format":"wav"}'
```

分轨时将模式设为 `separate`，传入 `audio_url` 并在提示中说明要拆出的音轨。翻配时改为以下请求体。请替换示例网址。

```json
{"model":"doubao-seed-audio-1.5","safety_identifier":"userid-7f2a94bc51e8","mode":"dub","video_url":"https://example.com/clip.mp4","target_language":"en","include":["video_url","subtitles.srt"]}
```

### 响应结果

从 `data[].url` 读取音轨，分轨可能返回多条，`type` 标明音轨类型。按需返回顶层 `video_url` 和 `subtitles`、`subtitles_source` 数组，字幕项包含 `format` 和 `url`。链接可能过期，请及时保存，平台不自动归档。翻配可能耗时数分钟，超时后请通过请求记录核实结果，避免重复计费。

`data[].duration` 为单轨实测秒数，`usage.output_audio_seconds` 为累计实测音频秒数。任一音轨无法测量时返回 `platform_usage_status=pending`，缺失用量不按零计算。价格维度依次为 `output:standard`（无视频的生成）、`output:video`（以视频为参考的音频生成）、`output:separation`（分轨）和 `output:dubbing`（翻配）。实际销售价以项目价目和合同为准。
