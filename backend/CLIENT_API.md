# 星辰平台 API 文档

版本：6.11.0 · 更新日期：2026-12-23　[HTML 阅读版](CLIENT_API.html)

使用业务 API Key 调用文本、图片、视频、向量和音频模型，或管理项目素材。正式地址为 `https://api.richbest.cn`。在[创作空间](docs/client-api/toc-workspace.md#创作空间)中，登录后可直接选择本人创建或企业已授权的业务 Key，无需粘贴原文。用量计入所选 Key。

[按模型查阅](#按模型查阅) · [接口总览](#接口总览) · [错误与安全重试](docs/client-api/errors.md)

## 快速开始
### 准备业务 Key
- **企业项目（ToB）**　负责人可在登录页选择「企业首次接入」，用已验证邮箱[申请首把 Key](docs/client-api/toc-workspace.md#开通申请与领取)。已有授权的企业可在[工作台](docs/client-api/toc-workspace.md#企业工作台)切换项目、申请增发，也可联系管理员签发 Key 并开通模型。登录后使用 `GET /api/customer/enterprise/usage` 查询已授权项目和 Key 的请求明细，按月用量及账单通过企业项目与概览接口查询。个人和获整项目授权的企业可通过 [逐笔账单](docs/client-api/toc-workspace.md#逐笔账单) 查询昨日费用，并按条件导出 CSV。
- **个人用户（ToC）**　注册[自助工作台](#toc-自助工作台账户与会话)后，在「API Keys」申请开通或按平台设置自助创建 Key。工作台 Cookie 不能替代业务 Key。

**每把 Key 只能绑定一个出口 IP。** 企业和个人 Key 首次通过鉴权时自动绑定，包括下方的验证请求和创作空间里的验证。请直接从正式调用服务器执行验证，避免在个人电脑上先行绑定。多个出口请分别使用独立的 Key。更换出口需[轮换密钥](docs/client-api/toc-workspace.md#白名单到期与轮换)。

在自己的服务器上用 Bash 验证 Key。每个应用使用独立的 Key，请勿将它放进浏览器、公开仓库或 URL。

```bash
export BASE_URL="https://api.richbest.cn"
export API_KEY="替换为你的业务 Key"
curl "$BASE_URL/api/auth/me" \
  -H "Authorization: Bearer $API_KEY"
```

**验证成功**　响应包含 `authenticated=true` 和 `apiKeyId`。调用国内 Seedance 前，请同时检查 [`arkVideoSafetyRequired`](docs/client-api/basics.md#验证-api-key)。新建企业项目默认必填[视频用户标识](docs/client-api/videos.md#视频用户标识)，个人工作台默认自动补齐。已有项目沿用原设置。收到 `X-Account-Risk: warning` 时请立即提醒对应用户。遇到 `429 account_risk_limited` 请停止重试，详见[账号异常告警与恢复](docs/client-api/errors.md#账号异常告警与恢复)。

### 查询可用模型和价格
先用业务 Key 查询所属项目已开通的模型，再查看 `glm-5.2` 的人民币税前价目。这两次查询不会触发模型生成。

```bash
curl "$BASE_URL/v1/models" \
  -H "Authorization: Bearer $API_KEY"
curl "$BASE_URL/v1/pricing?model=glm-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

- **选模型**　把 `data[].id` 原样填入请求的 `model` 字段。`display_name` 仅供展示。目录为空表示项目暂无可用模型，Key 仍可能有效。
- **看价格**　`/v1/pricing` 返回十进制字符串。未配置价格不代表免费。

### 发起第一次模型调用
**这次请求会产生真实用量。** 确认上一步的列表中有 `glm-5.2` 后，发送一条对话消息。换模型前先核对 `modality` 和 `capabilities`。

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

从 `choices[0].message.content` 读取回答。需要流式输出时设置 `stream=true`，按[文本流式示例](docs/client-api/text.md#chat-completions)逐段读取 SSE。

## 按模型查阅
在左侧目录按厂商找模型，或从下表直接打开示例。`/v1/models` 中的 `manufacturer` 表示模型厂商，`capabilities` 列出可用能力。

| 模型系列 | 接口文档 |
|---|---|
| GPT Image | [gpt-image-2](docs/client-api/model-reference.md#gpt-image-2) · [2.5 Flare](docs/client-api/model-reference.md#gpt-image-25-flare) · [2.5 Sunburst](docs/client-api/model-reference.md#gpt-image-25-sunburst) |
| DeepSeek | [V4.1 Flash 1017](docs/client-api/model-reference.md#deepseek-v41-flash-1017) · [V4.1 Flash 1214](docs/client-api/model-reference.md#deepseek-v41-flash-1214) · [Flash 兼容 ID](docs/client-api/model-reference.md#deepseek-v41-flash) · [V4 Pro](docs/client-api/model-reference.md#deepseek-v4-pro) |
| GLM | [GLM 5.2](docs/client-api/model-reference.md#glm-52) |
| Coze | [Coze-2.2-Turbo](docs/client-api/model-reference.md#coze-22-turbo) |
| Doubao Seed | [2.1 Pro](docs/client-api/model-reference.md#doubao-seed-21-pro) · [2.1 Turbo](docs/client-api/model-reference.md#doubao-seed-21-turbo) · [完整模型目录](docs/client-api/models.md#模型与接口对照表) |
| Seedream 图片 | [5.0 Pro](docs/client-api/model-reference.md#doubao-seedream-50-pro) · [4.0](docs/client-api/model-reference.md#doubao-seedream-40) · [Dola 5.0 Flash](docs/client-api/model-reference.md#dola-seedream-50-flash) |
| Seedance 视频 | [2.6](docs/client-api/model-reference.md#doubao-seedance-26) · [2.5 Flash](docs/client-api/model-reference.md#doubao-seedance-25-flash) · [2.5](docs/client-api/model-reference.md#doubao-seedance-25) · [2.0](docs/client-api/model-reference.md#doubao-seedance-20) · [Dreamina 2.5](docs/client-api/model-reference.md#dreamina-seedance-25) |
| Wan / MiniMax 视频 | [wan3.0-video](docs/client-api/model-reference.md#wan30-video) · [minimax-h3](docs/client-api/model-reference.md#minimax-h3) |
| 向量 | [doubao-embedding-vision](docs/client-api/model-reference.md#doubao-embedding-vision) |
| 语音与音频 | [语音合成](docs/client-api/model-reference.md#doubao-seed-tts-20) · [录音识别](docs/client-api/model-reference.md#doubao-seedasr-20) · [音频生成](docs/client-api/model-reference.md#doubao-seed-audio-10) |
| 腾讯云 TokenHub Vega 模型 | [Vega-Image 参数](docs/client-api/vega-image-vl.md) · [Vega Video Lite](docs/client-api/vega.md) |
| MaxModel | [当前 113 个模型目录、厂商组与 endpoint 对照](MAXMODEL_MODEL_CATALOG.md) |
| 阿里百炼 Qwen 同名模型 | `qwen3.7-max`、`qwen3.7-plus`、`qwen3.8-flash`、`qwen3.8-max`、`qwen3-coder-flash`、`qwen3-vl-plus`、`qwen-flash`、`qwen-max`、`qwen-plus`、`text-embedding-v3`、`text-embedding-v4`。仅当前官方可调用地域开放，详见[目录和能力](MAXMODEL_MODEL_CATALOG.md#阿里百炼当前可直连的同名模型) |

[模型与接口对照表](docs/client-api/models.md#模型与接口对照表) · [查询可用模型与价格](docs/client-api/models.md)

- **参数与能力**　同一模型在不同渠道支持的参数可能不同。统一使用星辰平台业务 Key 调用，实际能力取决于本次请求选中的兼容渠道。
- **渠道选择**　管理员可为项目模型配置多个渠道及权重。平台从能力兼容、健康可用的渠道中按相对权重随机选择。
- **故障切换**　仅在连接失败且确认上游尚未受理时，平台才在同一请求内尝试其他渠道。若结果未知或上游可能已受理，平台不会重试。
- **销售价格**　管理员按模型和账期统一配置单价。切换渠道不改变单价，项目折扣另行计算。

## 素材接口
用星辰平台业务 Key 调用[火山素材](docs/client-api/assets.md)的 11 项操作，目录位于「字节跳动 → 素材接口」。先上传，再登记，等状态变为 `Active` 后再用于任务。请勿跨供应商混用资源 ID。

| 操作 | 文档 |
|---|---|
| 上传图片、视频、音频 | [上传文件](docs/client-api/assets.md#上传本地素材) |
| 火山素材组管理 | [创建](docs/client-api/assets.md#创建素材组) · [列表](docs/client-api/assets.md#查询素材组列表) · [详情](docs/client-api/assets.md#查询单个素材组) · [修改](docs/client-api/assets.md#修改素材组) · [删除](docs/client-api/assets.md#删除素材组) |
| 火山素材管理 | [登记](docs/client-api/assets.md#登记素材) · [列表](docs/client-api/assets.md#查询素材列表) · [状态](docs/client-api/assets.md#查询单个素材) · [修改名称](docs/client-api/assets.md#修改素材名称) · [删除](docs/client-api/assets.md#删除素材) |
| TokenHub 视频及图片任务 | [Vega Video Lite](docs/client-api/vega.md) · [Vega-Image](docs/client-api/vega-image-vl.md) |
| 流程与媒体限制 | [素材规格及处理流程](docs/client-api/assets.md#素材接口概览) |

同一项目的所有有效业务 Key 共享已开通的模型，各自校验 IP 白名单、有效期和额度。`safety_identifier` 用于视频用户追踪，不能替代来源校验。使用私有素材时，收到 `503 asset_account_scope_mismatch` 或 `422 provider_resource_route_ambiguous` 请联系管理员核对账号与渠道归属。请勿换用其他 Key 重试，避免跨账号使用素材或重复提交任务。

## 接口总览
素材访问范围取决于业务 Key 所属项目。无需传入火山账号、项目名或上游密钥。遇到 `503 volc_project_credentials_unavailable` 时，请联系管理员核查当前项目的素材访问凭证。收到 `502 volc_response_rejected` 时，请先核对写入结果，避免重复创建。

下表路径相对正式 API 根地址。除 `GET /health` 外，均需携带 `Authorization: Bearer <业务 Key>`。JSON 请求还需携带 `Content-Type: application/json`。使用独立会话的[个人与企业工作台接口](docs/client-api/toc-workspace.md)单独列出。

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
| `GET` | `/v1/models` | 查询业务 Key 所属项目的可用模型 |
| `GET` | `/v1/pricing` | 查询当前项目可用模型的税前价目 |
| `POST` | `/v1/chat/completions` | OpenAI 兼容文本对话，支持 JSON/SSE |
| `POST` | `/v1/responses` | OpenAI 兼容 Responses，支持 JSON/SSE |
| `POST` | `/v1/images/generations` | OpenAI 兼容图片生成 |
| `POST` | `/v1/images/tasks` | Vega 异步图片生成，必须提供幂等键 |
| `GET` | `/v1/images/tasks/{taskId}` | 查询 Vega 图片任务 |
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

## 调用前必须知道
- **密钥安全**　业务 Key 只保存在自己的服务器上，不下发给终端用户。如怀疑泄露，请立即停用，提供请求 ID 和时间协助排查，切勿发送完整密钥。
- **使用范围**　请在授权范围内调用，不得擅自转售、转交密钥或将输出用于未经授权的模型蒸馏。大规模评测或批处理前，请与服务方核对用途、出口网段和配额。
- **调用记录**　平台按 Key 记录请求 ID、接口、时间、来源 IP、客户端类型、模型和结果状态，滚动保留 30 天。新调用日志不保存提示词或模型回复正文。异常事件、账单、任务与安全审计另行管理。
- **请求参数**　使用 `/v1/models` 返回的公开模型 ID。不得在请求中指定 `provider`、供应商 Key、供应商项目名、渠道 ID、Base URL 覆盖值或真实上游模型 ID。
- **任务归属**　同一项目的 Key 共享模型授权，图片幂等、视频和录音识别任务访问按业务 Key 隔离。同项目的另一枚 Key 也不能查询原 Key 的任务。
- **国内 Seedance 视频**　若 `GET /api/auth/me` 返回 `arkVideoSafetyRequired: true`，企业后端须按登录账号在请求体顶层填入 [`safety_identifier`](docs/client-api/videos.md#视频用户标识)。普通视频、样片和样片转成片都要传，即使已配置 IP 白名单。每个账号使用独立、固定的脱敏 ID。即使允许自动补齐，企业传入的有效 ID 也优先于出口 IP。个人 Key 始终按所属账号识别。必填时漏传会返回 `422 safety_identifier_required`，请[核对账号映射后再提交](docs/client-api/videos.md#客户端如何提醒用户补填)。
- **国内 Seedance 输出声音**　先查看 `/v1/models` 中的 `capabilities.generateAudio`。支持此开关的模型（包括 2.0 Mini）默认生成有声视频。需要无声视频时，在[创建请求](docs/client-api/videos.md#可选字段)中传入 `"generate_audio": false`。
- **返回方式**　部分文本模型支持流式，图片支持同步 JSON，Vega 另有异步图片接口。异步图片和视频创建成功只返回任务 ID，请轮询至任务结束，`succeeded` 表示成功。
- **防止重复提交**　创建图片或视频前，请保存 `Idempotency-Key` 和原始请求。批量发起多个独立任务时，每个请求使用独立的键。恢复原请求时复用原业务 Key、幂等键和请求体。未传幂等键的请求可能重复生成并计费。
- **断线恢复**　超时或断线后仍可能生成并扣费，请勿换键或开启 SDK 自动重试。长耗时任务请勿设置 30 秒总超时，见[等待时间与断线恢复](docs/client-api/errors.md#等待时间)。

## 限流与重试
平台默认按业务 Key、模型和操作分别计算每秒请求数（QPS）。管理员可在控制台按 Key 调整，不能超过下表上限。

| 模型或操作 | 默认 QPS | 最高 QPS |
|---|---:|---:|
| 文本、向量 | 5 | 50 |
| 名称含 Lite、Mini、Flash 或 Fast 的文本、向量模型 | 10 | 50 |
| 图片、语音、取消任务 | 2 | 20 |
| 视频创建 | 1 | 10 |
| 异步查询 | 5 | 20 |

- `429 model_rate_limited` 表示超出本地速率，平台在预占模型额度和创建任务前拒绝请求。`429 provider_channel_capacity_limited` 表示项目内所有兼容且健康的渠道均已满载，同项目的模型及业务 Key 共享渠道 QPS 和并发上限。这两种本地拒绝均未调用上游。
- **重试时机**　这两种[平台限流](docs/client-api/errors.md#模型-qps-限流)有别于供应商返回的 `429`。请按 `Retry-After` 指定的整数秒数等待后再重试。图片和视频须沿用原 `Idempotency-Key` 和请求体。
- **企业授信**　收到 `402 enterprise_credit_exceeded`、`429 enterprise_credit_peak_limited`、`403 enterprise_cost_unconfigured` 或 `503 enterprise_credit_unavailable` 时，请暂停批处理并联系管理员，关闭自动重试。可继续查询或取消已受理的任务。详见[企业授信限制](docs/client-api/errors.md#企业授信限制)。

## 平台用量
**Token 只取本次上游实际返回的数值。** `usage` 中的输入、输出、总量和细分字段均可缺省。上游明确返回的 `0` 会保留，缺失值表示未知。平台不会用本地分词、字段求和或差值补齐 Token，也不会返回渠道名称、供应商费用或私有字段。

- **输入和输出**　Chat 常用 `prompt_tokens` 和 `completion_tokens`，Responses 常用 `input_tokens` 和 `output_tokens`。各接口均保留上游字段名，同一方向的字段不要相加。
- **总量**　Embeddings 常见 `prompt_tokens` 和 `total_tokens`。上游只提供 `total_tokens` 时只记总量。没有可返回的指标时，响应可省略整个 `usage`。
- **媒体指标**　图片、视频和音频可同时返回上游实报的 Token 和平台确认的图片数、媒体秒数或字符数。
- **读取时机**　流式 Chat 和 Responses 在正常终止事件中返回最终用量，异常或断流不算成功。图片、视频和录音识别异步任务仅在查询状态为 `succeeded` 时返回用量。失败或取消不产生客户账单用量。
- **待核算**　平台仅从允许列表中的域名读取媒体。无法安全读取或计量时，仍返回结果 URL 和已收到的 Token，省略未测得的指标并标记 `platform_usage_status: "pending"`。
- **媒体保存**　新生成的图片、视频和音频直接返回供应商 HTTPS URL，本站不代理，也不自动保存到 TOS。有效期由供应商决定，请及时下载转存。域名和签名参数可能可见，请勿将完整 URL 写入日志。`/v1/media/{token}` 仅兼容以前发出的短期链接。
- **语音合成**　音频二进制正文与 `Content-Type` 保持原格式。响应头含 `X-Platform-Request-Id`、`X-Platform-Usage-Status`、`X-Platform-Meter-Version`。字符数和上游实报的 Token 通过独立的[语音合成响应头](docs/client-api/audio.md#语音合成)提供。
- **账单**　新计量单位的价目由管理员按模型和账期配置，从指定的完整账期生效。已确认的账单金额保持不变。缺失计量或价目时，用量待核算，不视为免费。

## ToC 自助工作台账户与会话
- **请求统计**　个人和企业的[请求明细与统计](docs/client-api/toc-workspace.md#用量统计)包含已确认失败的模型请求。同一任务的幂等重放和轮询不增加请求数。只有成功请求的上游实报用量计入用量合计。
- **开通申请**　个人可申请 Key 和试用额度。企业首把 Key 用负责人邮箱申请，增发时选择授权项目。通过 `/api/customer/key-requests` 提交或查询，获批后最迟 24 小时内由本人重验身份并一次领取。仅账户模式（`accountOnly: true`）可预申请，直接创建仍返回 `503 toc_workbench_unavailable`。审批模式（`account.keyApprovalRequired=true`）下直接创建返回 `403 key_approval_required`。详见[申请与领取](docs/client-api/toc-workspace.md#开通申请与领取)。
- **公开目录**　工作台位于同源 `/workspace/`。模型广场 `/workspace/models/` 和接入文档 `/workspace/docs/` 无需登录。`GET /api/public/models` 提供模型规格和公开标价，缺少售价时可返回带月份的官方参考价。参考价仅供比较，不参与结算。实际可用模型和项目价格以 `/v1/models` 和 `/v1/pricing` 为准。
- **登录与绑定**　在 `/workspace/app/` 使用站点已启用的用户名和密码、邮箱和密码、中国大陆手机验证码或微信快捷登录。未绑定的手机号或微信首次登录会创建独立账户。已有用户名或邮箱账户请先登录，再到「账号安全」绑定手机号或微信，以保留原账户、余额和密钥。
- **管理 Key**　每把 Key 可设置 IPv4、IPv6 或 CIDR 白名单及到期时间，管理员和用户的限制同时生效。轮换后旧密钥立即失效，新的完整密钥只显示一次。请在「账号安全」核对登录和密钥操作。
- **共享余额**　一个账户可创建多把业务 Key，共享平台专用火山项目及账户余额。免费额度由管理员手动发放，暂不开放在线充值。ToC 项目不能关联 ToB Key 或启用 B2B 月结。
- **账户冻结**　真实费用超过该请求的预占金额时，平台冻结账户并返回 HTTP 423 `toc_wallet_frozen`。全部待核对用量结清后才能恢复调用。
- **核对结算**　获授权的普通管理员在控制台按成功用量与请求受理时的价目快照核对。余额不足时先发放免费额度再重试。结算需验证当前密码，并追加不可变账本及审计记录。

个人 `GET /api/customer/usage` 和企业 `GET /api/customer/enterprise/usage` 同时返回请求明细与[用量统计](docs/client-api/toc-workspace.md#用量统计)。`limit` 只限制明细条数。注册、会话与 CSRF、模型广场、Key 生命周期、钱包与错误响应见 [ToC 工作台客户 API](docs/client-api/toc-workspace.md)。

## Seedance、Vega 与旧接口
- **国内 Seedance**　`doubao-seedance-2.6` 和 `doubao-seedance-2.5-flash` 均支持 4～30 秒，分辨率和参考素材限制见[视频参数](docs/client-api/videos.md#seedance-26-与-25-flash)。仅 `doubao-seedance-2.5` 支持 [Draft 样片转成片](docs/client-api/videos.md#seedance-25-draft样片转成片)。先核对 `/v1/models` 的 `draft` 能力，通过同一接口生成 480p 样片，再引用本站样片 ID 生成 1080p 成片。两次任务分别按平台本地测得的输出视频秒数计量。
- **腾讯云 TokenHub**　当前仅支持 [Vega Video Lite](docs/client-api/vega.md) 和三款 [Vega-Image](docs/client-api/vega-image-vl.md)。其余四款 Vega 视频和三款 Vega-VL 已停止新请求。TokenHub 未确认视频计费秒数，平台不按请求时长估算。
- **Vega-Image**　平台通过 TokenHub API Key 对接，客户只提交星辰平台业务 Key。支持异步任务和同步兼容入口，结果 URL 有效期为 12 小时。
- **云点播（VOD）**　云点播渠道、TC3 适配和 `/v1/vega/{action}` 素材与活体接口已退役。旧路径经业务 Key 鉴权后返回 HTTP 410 `legacy_vod_retired`，不会调用云点播或 TokenHub。历史任务、资源与计量保留原归属，旧素材任务仅可按原任务凭证路径查询。

## 客户系统对接检查表
| 用途 | 接口 | 客户端要求 |
|---|---|---|
| 同步模型目录 | `GET /v1/models` | 使用 `data[].id` 发起请求，使用 `display_name` 展示，不猜测或自行拼接模型名 |
| 查询价格 | `GET /v1/pricing` | 金额按十进制字符串处理。`configured=false` 或价格为空不表示免费 |
| 文本生成 | `POST /v1/chat/completions` 或 `/v1/responses` | 根据模型能力选择接口和流式模式，不把公开别名转换成供应商 Model ID |
| 图片生成 | `POST /v1/images/generations` | Seedream 不发送 `negative_prompt`。Seedream 4.0 的参考图与生成图合计最多 15 张，详见[图片生成](docs/client-api/images.md) |
| 异步视频 | `/api/v3/contents/generations/tasks*` | 国内 Seedance 按项目要求传入[视频用户标识](docs/client-api/videos.md#视频用户标识)。画面比例只发送 `ratio`，不发送 `aspect_ratio`。保存返回的 `vid_*`，并使用创建任务的同一枚业务 Key 查询或取消 |
| 素材库 | `/api/asset*`、`/api/asset-group*` | 上传与登记分两步。素材变为 `Active` 后再用于生成任务 |
