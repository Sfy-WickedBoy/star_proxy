# 星辰平台 API 文档

版本：6.7.0 · 更新日期：2026-12-12

统一调用文本、图片、视频、向量和音频模型，并管理项目素材。正式地址：`https://api.richbest.cn`；ToC 客户工作台位于同源 `/workspace/`。

调用当前模型和素材业务接口需要业务 API Key。现有 ToB 项目继续由管理员签发 Key 并开通模型；ToC 用户注册工作台账户后可创建多个业务 Key，这些 Key 共享一个平台专用火山项目及账户余额。账户免费余额由管理员手动发放，不开放在线充值；ToC 项目不能关联 ToB Key 或启用 B2B 月结。工作台账户会话不能替代业务 Key。可用型号及能力以 `/v1/models` 为准，人民币税前价目以 `/v1/pricing` 为准。

模型接口默认启用按 Key、模型和操作分别计数的 QPS 限流。文本和向量模型默认 5 QPS，模型名含 Lite、Mini、Flash 或 Fast 的文本/向量模型默认 10 QPS；图片和语音默认 2 QPS；视频创建默认 1 QPS；异步查询默认 5 QPS，取消任务默认 2 QPS。管理员可在控制台按 Key 调整，不能超过文本/向量 50、图片/语音/查询/取消 20、视频创建 10 QPS 的硬上限。超过本地速率时返回 `429 model_rate_limited` 和整数秒 `Retry-After`，等待后再重试；该拒绝发生在供应商调用、模型额度预占和任务创建之前。图片、视频重试仍须沿用原 `Idempotency-Key` 和请求体。

超级管理员还可为供应商渠道配置共享 QPS 和并发上限；限额按渠道跨模型、跨同项目业务 Key 生效。若请求通过 Key/模型限流但项目内所有兼容且健康的渠道均已满载，平台返回 `429 provider_channel_capacity_limited` 和整数秒 `Retry-After`，不会调用上游；这是平台渠道容量拒绝，与供应商返回的 `429` 不同。未配置的渠道容量维度不设渠道级上限。

[HTML 阅读版](CLIENT_API.html) · [模型与接口对照表](docs/client-api/models.md#模型与接口对照表) · [错误与安全重试](docs/client-api/errors.md)

国内 `doubao-seedance-2.5` 新增 [Draft 样片转成片](docs/client-api/videos.md#seedance-25-draft样片转成片)：通过同一创建接口先生成 480p 样片，选定后引用本站样片 ID 生成 1080p 成片；两次任务分别按平台本地测得的输出视频秒数计量。是否已开通以 `/v1/models` 的 `draft` 能力为准，BytePlus、ModelTop 和 Vega 不自动支持此流程。

腾讯云 TokenHub 当前仅支持 Vega Video Lite 和三款 Vega-Image，见 [TokenHub Vega视频](docs/client-api/vega.md) 与 [TokenHub Vega图片](docs/client-api/vega-image-vl.md)。其余四款Vega视频及三款Vega-VL已停止新请求。云点播渠道、TC3 适配及 `/v1/vega/{action}` 素材/活体接口已退役；旧路径经业务 Key 鉴权后返回 HTTP 410 `legacy_vod_retired`，不会调用云点播或 TokenHub。切换前任务、资源和计量仍保留原归属。

Vega-Image 使用 TokenHub API Key，支持异步任务及同步兼容入口；输出URL为12小时临时地址。TokenHub没有确认视频计费秒数，系统不按请求时长估算。

## 快速开始

### 准备业务 Key

以下 curl 示例使用 Bash，在你自己的服务器执行。不要将 Key 放进浏览器、公开仓库或 URL。

每个应用使用独立的业务 Key。请在获授权的范围内调用，不得擅自转售、转交密钥或将输出用于未经授权的模型蒸馏。开始大规模评测或批处理前，请与服务方核对用途、出口网段和配额。如果密钥可能泄露，立即停用并提供请求 ID 和时间协助排查，切勿发送完整密钥。

为定位异常使用，平台按 Key 记录请求 ID、接口、时间、来源 IP、客户端类型、模型和结果状态等调用元数据，调用明细滚动保留 30 天。新调用日志不保存提示词或模型回复正文。异常事件、账单、任务与安全审计另行管理。

```bash
export BASE_URL="https://api.richbest.cn"
export API_KEY="替换为管理员签发的业务Key"

curl "$BASE_URL/api/auth/me" \
  -H "Authorization: Bearer $API_KEY"
```

成功返回 `authenticated=true` 和 `apiKeyId`。完整约定见[鉴权与通用约定](docs/client-api/basics.md)。

### 查询可用模型和价格

查询不会触发模型生成，先确认项目已开通，再选择接口：

```bash
curl "$BASE_URL/v1/models" \
  -H "Authorization: Bearer $API_KEY"

curl "$BASE_URL/v1/pricing?model=glm-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

使用 `data[].id` 作为 `model`，使用 `display_name` 展示名称。目录为空表示项目暂无可用模型，不代表 Key 无效。价格字段是十进制字符串，未配置价格不代表免费。

### 发起第一次模型调用

下面的对话会产生真实用量；项目已开通 `glm-5.2` 才能使用。换模型前先检查 `modality` 和 `capabilities`。

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "glm-5.2",
    "messages": [{"role": "user", "content": "用一句话介绍你自己"}],
    "stream": false
  }'
```

从 `choices[0].message.content` 读取回答。需要流式输出时设置 `stream=true`，逐段读取 SSE，见[文本流式示例](docs/client-api/text.md#chat-completions)。

## ToC 自助工作台账户与会话

无需登录即可浏览 模型广场 `/workspace/models/` 和接入文档 `/workspace/docs/`。`GET /api/public/models` 展示公开目录和已发布的标价。具体业务 Key 可用的模型和实际项目价格分别以 `/v1/models` 和 `/v1/pricing` 为准。

在个人工作台 `/workspace/app/` 使用站点已启用的邮箱或中国大陆手机验证码登录。首次用未绑定的手机号验证登录会创建独立账户。已有邮箱账户请先用邮箱登录，到「账号安全」绑定手机号，保留原账户、余额和密钥。

每把 Key 可设置 IPv4、IPv6 或 CIDR 白名单、到期时间和密钥轮换。管理员与用户的限制同时生效。轮换后旧密钥立即失效，新的完整密钥只显示一次。请在「账号安全」核对登录和密钥操作。工作台 Cookie 不能替代业务 Key。

真实模型费用超过该请求预占时，账户会被冻结并返回 HTTP 423 `toc_wallet_frozen`。获授权普通管理员可在控制台按系统成功用量和请求受理时价目快照核对结算；余额不足时先发放免费额度后重试。结算需要当前密码，追加不可变账本和审计，账户全部待核对用量结清后才恢复调用。完整注册、会话与 CSRF、模型广场、Key 生命周期、钱包/用量字段和错误响应见[ToC 工作台客户 API](docs/client-api/toc-workspace.md)。


## 按模型查阅

左侧按模型厂商展示模型；同一模型不同渠道的参数和能力可能不同。实际接入类型以 `/v1/models` 的 `providers` 为准，`/v1/models` 的 `manufacturer` 表示模型厂商。销售价按模型和账期统一配置，切换渠道不改变单价；项目折扣另行应用。管理员可为项目模型配置多个渠道和权重；每个请求只在能力兼容且健康可用的候选中按相对权重随机选择。确定上游尚未受理的连接故障时，服务端会在同一请求内尝试其他渠道；结果未知或上游可能已受理时不会重试。所有模型仍通过星辰平台业务 Key 调用。

| 模型系列 | 接口文档 |
|---|---|
| GPT Image | [gpt-image-2](docs/client-api/model-reference.md#gpt-image-2) · [2.5 Flare](docs/client-api/model-reference.md#gpt-image-25-flare) · [2.5 Sunburst](docs/client-api/model-reference.md#gpt-image-25-sunburst) |
| DeepSeek | [V4.1 Flash](docs/client-api/model-reference.md#deepseek-v41-flash) · [V4 Pro](docs/client-api/model-reference.md#deepseek-v4-pro) |
| GLM | [GLM 5.2](docs/client-api/model-reference.md#glm-52) |
| Doubao Seed | [2.1 Pro](docs/client-api/model-reference.md#doubao-seed-21-pro) · [2.1 Turbo](docs/client-api/model-reference.md#doubao-seed-21-turbo) · [完整模型目录](docs/client-api/models.md#模型与接口对照表) |
| Seedream 图片 | [5.0 Pro](docs/client-api/model-reference.md#doubao-seedream-50-pro) · [5.0 Lite](docs/client-api/model-reference.md#doubao-seedream-50-lite) · [Dola 5.0 Flash](docs/client-api/model-reference.md#dola-seedream-50-flash) |
| Seedance 视频 | [2.5](docs/client-api/model-reference.md#doubao-seedance-25) · [2.0](docs/client-api/model-reference.md#doubao-seedance-20) · [Dreamina 2.5](docs/client-api/model-reference.md#dreamina-seedance-25) |
| Wan / MiniMax 视频 | [wan3.0-video](docs/client-api/model-reference.md#wan30-video) · [minimax-h3](docs/client-api/model-reference.md#minimax-h3) |
| 向量 | [doubao-embedding-vision](docs/client-api/model-reference.md#doubao-embedding-vision) |
| 语音与音频 | [语音合成](docs/client-api/model-reference.md#doubao-seed-tts-20) · [录音识别](docs/client-api/model-reference.md#doubao-seedasr-20) · [音频生成](docs/client-api/model-reference.md#doubao-seed-audio-10) |
| 腾讯云 TokenHub Vega模型 | [Vega-Image 参数](docs/client-api/vega-image-vl.md) · [Vega Video Lite](docs/client-api/vega.md) |
| MaxModel | [当前 113 个模型目录、厂商组与 endpoint 对照](MAXMODEL_MODEL_CATALOG.md) |
| 阿里百炼 Qwen 同名模型 | `qwen3.7-max`、`qwen3.7-plus`、`qwen3.8-flash`、`qwen3.8-max`、`qwen3-coder-flash`、`qwen3-vl-plus`、`qwen-flash`、`qwen-max`、`qwen-plus`、`text-embedding-v3`、`text-embedding-v4`；仅当前官方可调用地域开放，详见[目录和能力](MAXMODEL_MODEL_CATALOG.md#阿里百炼当前可直连的同名模型) |

[查看全部模型的独立接口参考](docs/client-api/model-reference.md) · [查询可用模型与价格](docs/client-api/models.md)

## 素材接口

素材按供应商分别查阅，均使用星辰平台业务 Key，不能跨供应商混用资源ID：

- [火山素材](docs/client-api/assets.md)：位于“字节跳动 → 素材接口”，原有11项操作不变。上传与登记分两步，素材状态为 `Active` 后才可用于任务。
- 云点播素材与活体写操作已停用；迁移前资源和任务记录保留原渠道归属。

| 操作 | 文档 |
|---|---|
| 上传图片、视频、音频 | [上传文件](docs/client-api/assets.md#上传本地素材) |
| 火山素材组管理 | [创建](docs/client-api/assets.md#创建素材组) · [列表](docs/client-api/assets.md#查询素材组列表) · [详情](docs/client-api/assets.md#查询单个素材组) · [修改](docs/client-api/assets.md#修改素材组) · [删除](docs/client-api/assets.md#删除素材组) |
| 火山素材管理 | [登记](docs/client-api/assets.md#登记素材) · [列表](docs/client-api/assets.md#查询素材列表) · [状态](docs/client-api/assets.md#查询单个素材) · [修改名称](docs/client-api/assets.md#修改素材名称) · [删除](docs/client-api/assets.md#删除素材) |
| TokenHub视频及图片任务 | [Vega Video Lite](docs/client-api/vega.md) · [Vega-Image](docs/client-api/vega-image-vl.md) |
| 流程与媒体限制 | [素材规格及处理流程](docs/client-api/assets.md#素材接口概览) |

## 接口总览

以下表格列出健康检查、素材和模型业务接口，路径相对正式 API 根地址；除 `GET /health` 外均使用业务 Bearer Key。ToC 账户认证接口使用上一节所述的独立账户会话，不属于此表格。JSON 请求携带 `Content-Type: application/json`。

| 方法 | 路径 | 用途 |
|---|---|---|
| `GET` | `/health` | 健康检查 |
| `GET` | `/api/auth/me` | 验证 API Key |
| `POST` | `/api/asset/upload-file` | 上传图片、视频或音频 |
| `POST` | `/api/asset-group/create` | 创建素材组 |
| `GET` | `/api/asset-group/list` | 查询素材组列表 |
| `GET` | `/api/asset-group/get` | 查询单个素材组 |
| `PUT` | `/api/asset-group/update` | 修改素材组 |
| `DELETE` | `/api/asset-group/delete` | 删除素材组 |
| `POST` | `/api/asset/create` | 登记图片、视频或音频 |
| `GET` | `/api/asset/list` | 查询素材列表和状态 |
| `GET` | `/api/asset/get` | 查询单个素材和状态 |
| `PUT` | `/api/asset/update` | 修改素材名称 |
| `DELETE` | `/api/asset/delete` | 删除素材 |
| `GET` | `/v1/models` | 查询当前业务 Key 可用模型 |
| `GET` | `/v1/pricing` | 查询当前项目可用模型的税前价目 |
| `POST` | `/v1/chat/completions` | OpenAI 兼容文本对话，支持 JSON/SSE |
| `POST` | `/v1/responses` | OpenAI 兼容 Responses，支持 JSON/SSE |
| `POST` | `/v1/images/generations` | OpenAI 兼容图片生成 |
| `POST` | `/v1/images/tasks` | Vega异步图片生成，必须提供幂等键 |
| `GET` | `/v1/images/tasks/{taskId}` | 查询Vega图片任务 |
| `POST` | `/v1/embeddings` | OpenAI 兼容文本向量化 |
| `POST` | `/v1/embeddings/multimodal` | 多模态向量化 |
| `POST` | `/v1/audio/speech` | 文本转语音，直接返回音频二进制 |
| `POST` | `/v1/audio/transcriptions` | 创建异步录音识别任务 |
| `GET` | `/v1/audio/transcriptions/{taskId}` | 查询录音识别任务 |
| `POST` | `/v1/audio/generations` | 根据提示词生成音频 |
| `GET` | `/v1/media/{token}` | 读取成功模型结果关联的短期媒体 |
| `POST` | `/api/v3/contents/generations/tasks` | 创建统一异步视频任务 |
| `GET` | `/api/v3/contents/generations/tasks/{taskId}` | 查询异步视频任务 |
| `DELETE` | `/api/v3/contents/generations/tasks/{taskId}` | 取消支持取消的视频任务 |

## 平台用量

成功响应的 `usage` 由平台固定版本的本地计量规则生成，不直接透传供应商 usage 或供应商费用。Chat 返回 `prompt_tokens`、`completion_tokens`、`total_tokens`；Responses 返回 `input_tokens`、`output_tokens`、`total_tokens`；Embeddings 返回输入/输出/总 Token；图片、视频和音频操作返回对应图片数、媒体秒数或字符数。媒体维度可能与 Token 同时出现。

流式 Chat 和 Responses 在正常终止事件中带最终平台 `usage`；异常或断流不会被当作成功完成。图片、视频和录音识别异步任务只在最终查询状态为 `succeeded` 时返回 `usage`。平台无法安全读取或计量的媒体会返回 `platform_usage_status: "pending"`，省略不完整的 `usage`，并进入后台待核算记录。失败或取消的操作不产生客户账单用量。

新生成的图片、视频与音频结果直接返回供应商提供的 HTTPS URL，不通过本站代理或自动保存到 TOS。URL 有效期由供应商决定，域名及签名参数可能可见；请及时下载并自行保存。服务器只对计量允许列表中的域名读取媒体，读取失败不会影响结果 URL，相关用量可能保持待核算。`/v1/media/{token}` 仅用于兼容此前已发出的短期媒体链接。

语音合成返回音频二进制，响应头提供 `X-Platform-Request-Id`、`X-Platform-Usage-Status`、`X-Platform-Meter-Version`；计量完成时按规则提供 `X-Platform-Usage-Characters` 和 Token 用量头。音频正文与 `Content-Type` 保持原格式。

新平台单位的价目由管理员按模型和账期配置。切换只从指定完整账期生效；之前确认的账单金额保持不变，缺失计量或价目进入待核算，不视为免费。客户接口不返回渠道名称或实际供应商用量字段。

云点播VOD素材/活体路由已停用新请求；切换前任务与资源保留原归属。旧素材任务仅可按其原任务凭证路径查询。

## 调用前必须知道

- 模型授权按项目管理，但图片幂等、视频和录音识别任务访问按业务 Key 隔离。同项目另一枚 Key 也不能查询原 Key 的任务。
- 同名模型可绑定不同渠道，实际能力由本次请求选中的兼容渠道决定；平台销售价按模型统一配置。请求不能指定供应商、渠道、Base URL、项目或真实上游模型 ID。缺失真实用量或销售价时该用量待核算，不代表免费。
- 文本支持流式；图片支持同步 JSON，Vega另提供异步创建/查询。异步图片及视频创建成功只返回任务 ID，必须轮询至 `succeeded`。
- 图片、视频创建应提前保存 `Idempotency-Key` 和原始请求。超时或断线不代表没有生成、没有扣费；不要换键或开启 SDK 自动重试。
- 长耗时生成不能套用 30 秒总超时，见[等待时间与断线恢复](docs/client-api/errors.md#等待时间)。媒体结果 URL 可能过期，成功后及时下载并保存到自己的媒体存储。

## 客户系统对接检查表

| 用途 | 接口 | 客户端要求 |
|---|---|---|
| 同步模型目录 | `GET /v1/models` | 使用 `data[].id` 发起请求，使用 `display_name` 展示，不猜测或自行拼接模型名 |
| 查询价格 | `GET /v1/pricing` | 金额按十进制字符串处理；`configured=false` 或价格为空不表示免费 |
| 文本生成 | `POST /v1/chat/completions` 或 `/v1/responses` | 根据模型能力选择接口和流式模式，不把公开别名转换成供应商 Model ID |
| 图片生成 | `POST /v1/images/generations` | Seedream 不发送 `negative_prompt`；只展示当前模型真正支持的参数 |
| 异步视频 | `/api/v3/contents/generations/tasks*` | 只发送 `ratio`，不发送 `aspect_ratio`；保存返回的 `vid_*`，并使用创建任务的同一枚业务 Key 查询或取消 |
| 素材库 | `/api/asset*`、`/api/asset-group*` | 上传与登记分两步；素材变为 `Active` 后再用于生成任务 |

业务 Key 只能保存在客户自己的服务端，不应下发给浏览器或终端用户。请求不得包含 `provider`、供应商 Key、供应商项目名、渠道 ID、Base URL 覆盖值或真实上游模型 ID。图片和视频创建建议使用客户自己的业务记录 ID 构造唯一 `Idempotency-Key`；供应商结果 URL 可能过期或包含签名参数，请及时下载并转存到客户自己的媒体存储，也不要把完整 URL 写入访问日志。
