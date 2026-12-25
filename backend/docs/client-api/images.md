# 图片生成

请求体顶层必填 [`safety_identifier`](basics.md#模型用户标识)。请将示例值替换为当前用户的固定脱敏 ID。

[文档首页](../../CLIENT_API.md) · [鉴权与通用约定](basics.md) · [错误与安全重试](errors.md)

## 创建图片

`POST /v1/images/generations`

提交 JSON 请求，同步接收 JSON 结果。建议发送 `Idempotency-Key`，长耗时调用与断线处理见[安全重试](errors.md#幂等与断线恢复)。

**TokenHub Vega-Image** 的同步和异步入口都必须传幂等键。异步任务用 `POST /v1/images/tasks` 创建，用 `GET /v1/images/tasks/{taskId}` 查询。提示词最多 8192 个字符，参考图只接受 HTTP(S) URL，每次仅生成一张。详见 [Vega-Image TokenHub说明](vega-image-vl.md)。

### Seedream 参考图示例

国内 Seedream 4.0 最多接受 14 张参考图，参考图与请求生成的图片合计不超过 15 张。Seedream 5.5、5.0 Flash 和 5.0 Pro 最多接受 10 张参考图，普通生成每次输出 1 张。单张 Data URL 上限为 10 MiB。

- 使用 HTTP(S) URL 时，图片还需通过最终的格式、尺寸和内容校验。
- 使用 `data:image/*;base64,...` 时，按解码后的真实文件大小校验，不按编码字符串长度估算。

素材库上传另有规则。除通过 `/api/asset/upload-file` 上传本地文件外，也可直接登记符合素材规格的公网 HTTP(S) URL。

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: image-order-20260902-001" \
  -d '{
    "model": "doubao-seedream-4.0",
    "safety_identifier": "userid-7f2a94bc51e8",
    "prompt": "白色背景上的东方瓷器产品摄影",
    "image": "https://customer.example.com/reference.jpg",
    "n": 1,
    "response_format": "url"
  }'
```

### 请求参数与限制

先查询 `/v1/models` 确认能力。请求使用模型不支持的能力时，平台会返回 `422`，不会直接转发。

- **必填字段**　`model` 最长 128 个字符，`prompt` 为 1～32000 个字符。
- **参考图**　`image` 可填写单个 HTTP(S) 图片 URL、图片 Data URL 或 URL 数组。数量上限见 `maxInputImages`。
- **生成数量**　`n` 必须是 1～15 的整数，且不能超过 `maxN`。仅支持组图的 Seedream 型号可使用 `n>1`，服务端按所选模型生成组图。
- **返回格式**　`response_format` 只允许 `url` 或 `b64_json`，默认 `url`。

其他选项按模型能力使用，详见[请求字段速查](#请求字段速查)。国内 Seedream 不使用 `quality`、`style`、`user` 等 OpenAI 兼容字段，客户端不应将它们展示为有效控制项。

**常见错误**

- `negative_prompt` 不属于当前公开图片契约，传入会返回 `422 image_parameter_unsupported`。请将负向要求直接写入 `prompt`。
- 接口仅提供非流式 JSON 响应，传入 `stream=true` 会返回 `image_stream_unsupported`。

### 读取图片结果

```json
{
  "created": 1788336000,
  "model": "doubao-seedream-4.0",
  "data": [
    {"url": "https://media.example.com/generated/image.png"}
  ],
  "usage": {
    "completion_tokens": 4096,
    "total_tokens": 4096,
    "input_images": 0,
    "output_images": 1
  }
}
```

- **保存结果**　`url` 是供应商提供的临时 HTTPS 地址，有效期由供应商决定。平台不会自动归档，请及时下载。选择 `b64_json` 时响应体可能明显增大。
- **核对用量**　`input_images` 和 `output_images` 分别记录输入和成功输出的图片数。Token 字段只在上游提供时出现。示例中上游仅报告输出和总量，输入 Token 未知。同步响应、异步成功结果和幂等重查遵循同一规则。

## BytePlus Seedream

这三个模型统一调用 `POST /v1/images/generations`，仍填写星辰平台业务 Key；需要哪个模型，请联系管理员为项目开通。

| 模型别名 | 单次结果数量 | 参考图片 | `size` 等级 | `output_format` |
|---|---|---|---|---|
| `dola-seedream-5.0-pro` | 1 张 | 最多 10 张 | 1K、1.5K、2K | png、jpeg |
| `dola-seedream-5.0-flash` | 1 张 | 最多 10 张 | 1K、1.5K、2K | png、jpeg |
| `dola-seedream-5.0-lite` | 最多 15 张，参考图与结果图合计 ≤15 | 最多 14 张 | 2K、3K、4K | png、jpeg |

**参考图**　单张海外参考图的 Data URL 解码后不得超过 30 MiB。海外供应商读取 URL 并执行最终媒体校验。

**尺寸**　三款模型默认 `size=2K`，也接受 `宽x高`，宽高比均须在 1/16～16 之间。Pro/Flash 的总像素须为 921,600～4,624,220，Lite 须为 3,686,400～16,777,216。

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: dola-image-order-001" \
  -d '{
    "model": "dola-seedream-5.0-flash",
    "safety_identifier": "userid-7f2a94bc51e8",
    "prompt": "白色背景上的东方瓷器产品摄影",
    "n": 1,
    "size": "2K",
    "output_format": "png",
    "response_format": "url",
    "watermark": false
  }'
```

将 `model` 替换为表中的其他别名即可切换模型。添加 `image` 可使用参考图改图。

- **组图**　Pro/Flash 不接受组图参数。Lite 的 `n>1` 自动转换为上游组图参数。
- **提示词优化**　三款模型的 `optimize_prompt_options.mode` 均接受 `standard`，只有 Pro 还接受 `fast`。
- **能力限制**　当前仅支持非流式生图和参考图改图，暂未开放分层分解、透明背景、联网搜索或图片流式输出。三款模型均不接受 OpenAI 的 `quality`、`style`、`background` 等专有参数。
- **结果保存**　图片 URL 有效期通常为 24 小时，请及时下载。

平台按成功生成的图片数量计量；具体计费单位及生效规则见[平台计量与价目生效](models.md#平台计量与价目生效)，单价可用 `/v1/pricing` 核对。

## GPT Image 与渠道差异

`gpt-image-2` 使用 ModelTop 渠道，请求中只填写标准别名；先查询 `/v1/models` 的能力。

| 渠道 | 模型 | 数量与输入 | 结果 |
|---|---|---|---|
| ModelTop | `gpt-image-2`、`gpt-image-2.5-flare`、`gpt-image-2.5-sunburst` | 最多 10 张；当前只开放文生图 | 同步 JSON，优先读取 `data[].b64_json` |

### ModelTop 请求参数

对 `gpt-image-2`、`gpt-image-2.5-flare`、`gpt-image-2.5-sunburst`，调用 `POST /v1/images/generations`，分别替换以下 `model`：

```json
{"safety_identifier":"userid-7f2a94bc51e8","model":"gpt-image-2","prompt":"白色背景上的蓝色陶瓷杯","n":1,"size":"1024x1024","quality":"medium","response_format":"b64_json"}
```

**三款模型的通用选项**

- `size` 支持 `auto`、`1024x1024`、`1536x1024`、`1024x1536`、`2048x2048`、`2048x1152`、`3840x2160`、`2160x3840`，不能用 `1K` 或 `2K` 简写。
- `quality` 支持 `auto`、`low`、`medium`、`high`。

**两个 2.5 模型的额外选项**

- `quality` 还支持 `xhigh` 和 `max`。
- 自定义尺寸的两条边长均须是 16 的倍数且不超过 3840，宽高比 ≤3:1，总像素为 655360～8294400。
- `output_format` 支持 `png`、`jpeg`、`webp`。JPEG 和 WebP 可以设置 `output_compression=0..100`。透明背景 `background=transparent` 不能配合 JPEG 使用。

**返回结果**　ModelTop 原生返回 Base64，请优先读取 `data[].b64_json`。即使请求 `url` 也不保证返回 URL。当前不提供 ModelTop 参考图编辑、流式或 `-gp` 异步生图。

## 请求字段速查

| 字段 | 必填 | 类型与限制 |
|---|---|---|
| `model` | 是 | 字符串，最长 128 个字符；项目可用的图片别名 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数，1～15；不得超过 `capabilities.maxN` |
| `image` | 否 | URL、Data URL 或数组；仅支持参考图的模型可用 |
| `size` | 否 | 字符串；格式、尺寸和默认值按型号/渠道区分 |
| `response_format` | 否 | `url`（默认）或 `b64_json`；ModelTop 可能只返回 Base64 |
| `quality` / `style` / `user` | 否 | 兼容字段；不会向国内 Seedream 转发 |
| `output_format` / `background` / `output_compression` | 否 | 仅模型支持时使用；具体组合见渠道说明 |
| `watermark` / `sequential_image_generation` / `sequential_image_generation_options` | 否 | 水印和组图，按模型能力使用 |
| `optimize_prompt_options` / `tools` | 否 | 提示词优化、工具；按模型能力使用 |
| `moderation` / `guidance_scale` / `seed` | 否 | 供应商适配字段，是否生效取决于 `/v1/models` 返回的模型能力 |
| `stream` | 否 | 只支持非流式；传 `true` 会拒绝 |

国内方舟 5.5、5.0 Flash 和 5.0 Pro 另支持 `background`、`layer_decomposition`，仅 5.5 可用 `layer_decomposition_options`。

未列出的顶层字段返回 `422 image_parameter_unsupported`。不要套用其他平台的图片编辑路径或上传规则。

## 图层拆分

企业项目的国内方舟渠道支持 `doubao-seedream-5.5`、`doubao-seedream-5.0-flash` 和 `doubao-seedream-5.0-pro`。向 `POST /v1/images/generations` 提交单张 PNG 或 JPEG，附上业务 Key 和独立的 `Idempotency-Key`。个人钱包暂不支持拆分。

```json
{
  "model": "doubao-seedream-5.5",
  "safety_identifier": "user-123",
  "image": "https://example.com/poster.png",
  "layer_decomposition": true,
  "layer_decomposition_options": {"max_images": 8, "text_recognition": true}
}
```

替换示例图片地址。拆分时 `prompt` 可选，`size` 可选 auto、1K、1.5K、2K。5.5 输出上限包含底图，默认 30 张，可设 2～100。5.0 Flash 和 Pro 最多 17 张，请去掉整个 `layer_decomposition_options`。不传 `background`，不要请求 JPEG 输出。

读取 `data[].url` 或 `data[].b64_json`。按 `z_index` 从小到大叠放，底图为 0，位置见 `bounding_box.absolute`。若返回文字识别结果，读取 `text_recognition.text` 获取全文，`text_recognition.lines[].runs[]` 提供文字片段及识别出的字体、颜色、粗体等样式。识别样式可能有偏差。链接可能过期，请及时保存。底图和每个成功图层分别计量。5.5 按实际输出像素分档，参考图从第一张计量。最终销售价以项目价目为准。

### 参考图标记编辑与透明背景

在参考图上圈出要调整的区域，通过 `image` 传入，在 `prompt` 描述改动。下一轮将上轮结果作为参考图重新提交，使用新幂等键。普通生成时 `background` 可选 opaque 或 transparent，5.5 还支持 auto，透明输出请设 `output_format` 为 png。5.5 支持直接文生透明图，5.0 Flash 和 Pro 需一张带透明通道的 PNG 参考图。
