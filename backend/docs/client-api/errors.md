# 错误处理、幂等与安全重试

[文档首页](../../CLIENT_API.md) · [鉴权与通用约定](basics.md) · [模型目录](models.md)

## 错误格式

`/v1/*` 使用 OpenAI 风格错误并附带请求 ID：

```json
{
  "error": {
    "message": "当前项目未启用该模型或渠道不可用",
    "type": "invalid_request_error",
    "param": null,
    "code": "model_not_allowed"
  },
  "request_id": "req_0123456789abcdef"
}
```

常见错误：

| HTTP | 错误码 | 说明 |
|---:|---|---|
| `401` | `missing_api_key` / `invalid_api_key` | 业务 Key 缺失、无效或已禁用 |
| `401` | `api_key_expired` | 已到期，请查询该 Key 的有效期并核对双方的访问限制 |
| `403` | `api_key_ip_denied` | 来源无法识别、与已绑定 IP 不符或不在白名单内。请核对服务器实际出口与访问设置。更换出口须轮换密钥 |
| `403` | `model_not_allowed` | 项目未开通模型、未绑定渠道或渠道已禁用 |
| `503` | `asset_account_scope_mismatch` | 素材账号与项目不匹配，请联系管理员核对归属 |
| `422` | `provider_resource_route_ambiguous` | 无法确定私有资源所属渠道，请联系管理员核对资源和项目渠道，或改用可访问的 HTTPS 素材链接 |
| `409` | `idempotency_key_conflict` | 幂等键被用于不同请求体 |
| `409` | `idempotency_request_in_progress` | 原请求仍在处理。请稍后用原键查询，视频提交完成后才能取消 |
| `409` | `idempotency_outcome_unknown` | 提交结果待核对。请联系管理员，不要换键重发 |
| `429` | `model_rate_limited` | Key 的该模型/操作已达到本地 QPS，稍后按 `Retry-After` 重试 |
| `429` | `account_risk_limited` | 已暂停新调用，请停止重试并联系管理员复核 |
| `429` | `safety_identifier_rate_limited` | 国内视频上游明确对用户标识限流，请暂停该用户的提交并排查异常，保持原标识 |
| `429` | `provider_channel_capacity_limited` | 所有兼容且健康的渠道达到渠道级 QPS 或并发上限；未调用上游，按 `Retry-After` 等待后重试 |
| `422` | `model_modality_mismatch` | 模型与文本、图片或视频接口不匹配 |
| `422` | `model_image_input_unsupported` | 当前文本或生图模型不接受参考图片 |
| `422` | `image_input_required` | 当前图片编辑模型缺少必需的参考图片 |
| `422` | `image_input_invalid` / `image_input_count_invalid` | 参考图片格式或数量不符合模型能力 |
| `422` | `image_input_too_large` | Base64 参考图解码后的真实大小超过当前模型限制 |
| `422` | `image_count_unsupported` / `image_sequence_unsupported` | 当前图片模型不支持请求的单次数量或组图参数 |
| `422` | `image_stream_unsupported` | 当前中转图片接口不提供流式响应 |
| `422` | `text_parameter_unsupported` / `image_parameter_unsupported` | 请求包含当前接口未开放的字段 |
| `422` | `stream_parameter_invalid` | `stream` 不是布尔值 |
| `422` | `idempotency_key_invalid` | 幂等键为空或超过 128 个字符 |
| `422` | `video_input_required` / `video_content_invalid` | 视频请求缺少 `content` 或条目格式无效 |
| `422` | `video_content_limit` / `video_task_type_invalid` | 参考素材数量超限或任务类型无效，核对[型号与参考模式](videos.md#seedance-26-与-25-flash) |
| `422` | `video_input_measurement_failed` | 无法安全读取或测量参考音视频，请检查媒体地址和格式 |
| `422` | `safety_identifier_required` | 未创建视频任务。请由服务端[核对账号映射](videos.md#客户端如何提醒用户补填)，在请求体顶层补充 `safety_identifier`。IP 白名单不能免除此要求 |
| `422` | `safety_identifier_invalid` | 请按照 `error.message` 核对用户标识的类型、长度、字符和敏感信息。修正后再提交，本次未创建视频任务 |
| `409` | `video_source_changed` | 视频预检期间来源配置已变更，本次未创建视频任务。请先核对访问设置和项目要求 |
| `422` | `video_parameter_unsupported` / `video_duration_invalid` / `video_resolution_invalid` | 当前视频模型不支持请求参数，请核对输出时长、参考音视频时长和分辨率 |
| `422` | `video_cancel_unsupported` | 当前视频供应商未开放经过验证的任务取消适配 |
| `422` | `route_override_forbidden` | 请求试图覆盖内部路由字段 |
| `404` | `video_task_not_found` | 任务不存在，或任务不属于当前业务 Key |
| `404` | `video_draft_not_found` | 样片不存在，或不属于当前项目和业务 Key |
| `409` | `video_draft_not_ready` / `video_draft_unverified` | 样片未成功，或供应商未确认其为480p样片 |
| `409` | `video_draft_source_invalid` | 样片创建时间缺失、无效或异常晚于当前时间，不能安全升格 |
| `409` | `video_draft_route_changed` | 当前渠道或真实模型与样片不一致，不能跨渠道升格 |
| `409` | `video_draft_usage_unknown` | 样片缺少原始输入计费信息，不能安全升格 |
| `410` | `video_draft_expired` | 样片创建已满7天，不再能生成成片；已创建成片的同键重放不会重复提交 |
| `422` | `video_draft_unsupported` / `video_draft_invalid` / `video_draft_source_invalid` | 当前渠道不支持Draft、开关类型错误或引用的不是合格样片 |
| `422` | `video_draft_resolution_invalid` / `video_draft_final_invalid` | 样片必须480p，成片必须1080p且不能再次开启draft |
| `422` | `video_draft_reference_invalid` / `video_draft_parameter_conflict` | 引用格式错误或重复提交应继承的参数 |
| `502` | `provider_unreachable` / `provider_request_failed` | 供应商不可达或拒绝请求 |

排查 `/v1/*` 时请保留响应体中的 `request_id`；排查 `/api/v3/*` 时请保留响应头 `X-Request-Id`。不要提供业务 Key、供应商 Key 或完整图片/视频私有 URL。

## 企业授信限制

平台为企业设置共享额度后，多枚 Key、多个项目可能共用同一额度。以下响应表示本次提交没有新增已受理的付费任务。请暂停队列，保留请求 ID、原请求体和原幂等键，等待管理员核实后再手动提交。换 Key 或拆分批次不能解决额度不足。

| HTTP | 错误码 | 建议处理 |
|---|---|---|
| `402` | `enterprise_credit_exceeded` | 剩余额度不足以容纳本次任务，请联系管理员核对在途任务和回款 |
| `403` | `enterprise_cost_unconfigured` | 当前模型的企业配置未完成，请联系管理员核对模型配置 |
| `429` | `enterprise_credit_peak_limited` | 近 10 分钟的用量达到企业限制，暂停批量提交并核对计划 |
| `503` | `enterprise_credit_unavailable` | 当前无法确认企业额度，请联系管理员 |

这四种错误均带有 `automaticRetry=false` 与 `outcomeUnknown=false`。`/v1/*` 将标志放在 `error.details`，视频兼容接口放在 `error`。即使 SDK 默认重试 429 或 503，也应按错误码暂停。授信不阻止已受理任务的查询和取消，原鉴权、任务状态及速率限制仍然适用。

取消视频时若收到 `409 idempotency_request_in_progress`，平台仍在确认原任务的提交结果。请按原任务 ID 查询，暂勿重新创建。断线、普通 5xx 或 `outcomeUnknown=true` 不能视为已拒绝。

## 账号异常告警与恢复

请检查模型响应头 `X-Account-Risk`，包括成功和流式响应。收到 `warning` 时，接入方应立即提醒对应用户，暂停自动批量提交，保留请求 ID 并核查调用来源。警告不改变原响应结果，已成功的请求不要重发。后台检测在请求结束后执行，告警通过后续新模型请求或 `GET /api/auth/me` 的响应头返回。后者在限流期间仍可用于验证 Key，返回 `limited` 表示新模型调用暂停。方舟明确限制视频来源时，当次响应即携带告警。

告警后继续命中异常规则，平台会暂停同一项目内该账号所有 Key 的新模型调用。方舟针对用户标识的异常仅限制对应视频来源。收到 `limited` 和 `429 account_risk_limited` 时停止重试，联系管理员复核。已有任务仍可查询、取消。请勿更换 Key 或用户标识规避限制。

## 模型 QPS 限流

模型接口默认启用本地限流，按项目、业务 Key、规范模型和操作分别计数；同一项目下的不同 Key 各有独立速率。令牌桶允许容量范围内的短时突发，之后按配置 QPS 逐秒补充。管理员可以在控制台查看 24 小时请求趋势，并单独调整某个 Key 的模型/操作速率或恢复默认值；客户 Key 无法修改限流配置。

| 模型/操作 | 默认 QPS | 管理员可设上限 |
|---|---:|---:|
| 文本与向量模型 | 5 | 50 |
| 名称含 Lite、Mini、Flash 或 Fast 的文本与向量变体 | 10 | 50 |
| 图片、语音及无法识别类型的模型 | 2 | 20 |
| 视频创建 | 1 | 10 |
| 异步查询 | 5 | 20 |
| 任务取消 | 2 | 20 |

本地限流返回 `429 model_rate_limited`，并附带整数秒 `Retry-After` 响应头；在等待时间后再发起请求。拒绝发生在上游渠道选择、供应商请求和模型额度预占之前，不会新建任务或重复结算已有幂等任务。流式请求也会在响应头发送前完成限流判断。图片或视频请求仍应保留原 `Idempotency-Key` 和请求体。

限流器在单 API 进程内运行，服务重启后令牌桶会从满桶开始；该 QPS 是本地保护阈值，不代表供应商账号配额。控制台的监控从功能启用后开始按分钟聚合，不会补造历史数据；监控显示不完整时应以实时限流结果和供应商侧记录为准。

## 上传与额度错误

本系统校验错误示例：

```json
{
  "error": {
    "code": "upload_asset_type_mismatch",
    "message": "assetType 与已上传文件的真实类型不匹配"
  }
}
```

| HTTP 状态 | 错误码 | 说明 |
|---:|---|---|
| 400 | `empty_file` | 文件为空 |
| 400 | `invalid_file_extension` | 扩展名与声明格式不匹配 |
| 400 | `invalid_media_content` | 文件损坏或不是真实的受支持媒体 |
| 400 | `media_type_mismatch` | 真实内容与声明 MIME 不一致 |
| 400 | `invalid_image_dimensions` / `invalid_image_ratio` | 图片规格不符合要求 |
| 400 | `invalid_video_dimensions` / `invalid_video_ratio` / `invalid_video_pixels` | 视频画面规格不符合要求 |
| 400 | `invalid_video_duration` / `invalid_video_fps` | 视频时长或帧率不符合要求 |
| 400 | `invalid_audio_duration` | 音频时长不符合要求 |
| 401 | `missing_api_key` / `invalid_api_key` | API Key 缺失或无效 |
| 404 | `upload_not_found` | `uploadId` 不存在或不属于当前 API Key |
| 409 | `upload_url_mismatch` | `uploadId` 与 `url` 不一致 |
| 409 | `upload_asset_type_mismatch` | `assetType` 与真实上传类型不一致 |
| 413 | `file_too_large` | 文件超过对应类型的大小上限 |
| 415 | `unsupported_media_type` | 不支持该 MIME 类型 |
| 429 | `quota_exceeded` / `rate_limit_exceeded` | 项目或 API Key 额度不足 |

额度错误分为两种客户可见格式：

- `/api/*` 与 `/api/v3/*` 会在 `error` 中返回 `metric`、`scope`、`limit`、`used`、`resetAt` 和 `requestId`；
- `/v1/*` 保持 OpenAI 风格错误，返回 `error.code=quota_exceeded` 和顶层 `request_id`，不返回上述额度明细。

`scope` 为 `project` 或 `api_key`。按分钟或按日自动恢复的限制会同时返回 `Retry-After` 响应头；素材总量、存储总量等没有固定恢复时间的限制不会返回该响应头，`resetAt` 为 `null`。所有接口还会返回 `X-Request-Id` 响应头，联系支持时应优先提供该值。

`/api/*` 或 `/api/v3/*` 的额度错误示例：

```json
{
  "error": {
    "code": "quota_exceeded",
    "message": "额度已用尽",
    "metric": "writeQpm",
    "scope": "project",
    "limit": 100,
    "used": 100,
    "resetAt": "2026-09-11T10:31:00+08:00",
    "requestId": "req_0123456789abcdef"
  }
}
```

素材服务的错误可能使用 `ResponseMetadata` 结构，包括 `ResponseMetadata.Error.Code`、`ResponseMetadata.Error.Message` 和 `RequestId`。排查问题时请保留完整响应以及 `RequestId`，但不要提供业务 API Key。

## 幂等与断线恢复

图片、视频和录音识别任务创建支持 `Idempotency-Key`，长度为 1～128 个字符。聊天生成和创建素材组等接口没有此项保证，即使携带相同的键，也可能再次执行。请按接口配置重试策略，避免对所有 POST 请求统一重试。

- 同一业务 Key、同一操作、相同 Idempotency-Key 和相同请求体：返回已有结果或任务，不重复创建；
- 相同 Idempotency-Key 但请求体不同：返回 `409 idempotency_key_conflict`；
- 已有相同图片请求仍在处理中或此前失败：返回 `409`，避免不确定地重复计费。

保留原始请求最可靠。新任务比对 JSON 对象时忽略字段顺序，数组顺序仍需保持一致。旧任务可能仍需原来的字段顺序。不要在重试时补填首次请求省略的可选字段。

个人工作台的图片和视频请求必须带幂等键。已有任务的重试被限流或提示仍在处理时，原任务的预占继续有效。首次请求在创建任务前被限流，稍后重试时会重新校验余额。视频重放返回的任务 ID 只用于查询，请以查询结果为准。若提示提交结果未确认，请保留请求 ID、任务 ID 和调用时间，联系管理员核对。

### 渠道故障隔离与自动切换

渠道连续发生可归因于上游的故障时会暂时退出选路；默认连续 3 次后冷却 60 秒，这两项可由服务方配置。冷却到期后，至多一个正常业务请求会试探该渠道，成功后恢复参与加权选路。客户参数、权限和业务校验错误不会计入渠道故障。

服务端仅在连接阶段且能确认上游尚未受理时，才会在同一逻辑请求内选择另一个同项目、能力兼容且健康的渠道，一次最多尝试 3 个不同渠道。供应商返回的 HTTP 401、429、5xx 通常计入渠道故障，但不会据此重发。明确针对视频用户标识的 `429 safety_identifier_rate_limited` 及客户业务 Key 鉴权失败不计入渠道故障。读取或写入超时、供应商已可能处理、结果未知、流式响应已向客户端输出内容时均不会切换，避免重复创建任务或计费。已绑定样片、渠道专属资源和历史任务仍使用其原渠道及凭证版本。

### 等待时间

同步生图、非流式文本/音频及视频提交不再套用普通查询的 30 秒响应等待。默认模型连接等待 10 秒，生成响应的读取等待 1800 秒；流式响应默认允许连续 300 秒没有数据，持续有输出时不限制总生成时长。客户端应分别配置连接和读取等待，不能仍用 30 秒总超时。具体等待上限可由服务方配置；更长等待不保证供应商必定成功。

图片生成请求务必在发起前保存唯一 `Idempotency-Key`、原始请求体及业务 Key 对应关系。服务端的安全切换只覆盖可证明上游未受理的连接阶段故障；不要用 SDK 的自动重试或换一个幂等键重发超时请求。示例：

```bash
curl --connect-timeout 10 --max-time 1900 "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-image-order-001" \
  -d '{"model":"gpt-image-2","prompt":"白色背景上的蓝色杯子","n":1}'
```

浏览器或客户端断线不代表已提交的生图被取消。在当前服务进程仍正常运行时，中转站会继续等待上游，保存成功结果和真实用量。使用**同一业务 Key、同一幂等键、完全相同请求体**再次调用图片接口时：

- 已完成：返回缓存的原结果，不重新调用供应商，也不重复登记用量。
- 仍在执行：返回 `409 idempotency_request_in_progress`；稍后手动查询原请求，不能换键创建另一份。
- 结果不确定：返回 `409 idempotency_outcome_unknown`；请联系管理员核对供应商记录，不能假设没有扣费。
- 同一幂等键配不同请求体：返回 `409 idempotency_key_conflict`。

服务重启无法恢复供应商的同步 HTTP 连接。未完成的生图会保留为结果待核对，不自动重放；未知用量不会按零元处理。没有提供幂等键的请求无法通过上述方式找回，请联系管理员并提供响应中的 `request_id` 或 `X-Request-Id`。

错误区分如下：

| HTTP / 错误码 | 含义与处理 |
|---|---|
| `504 provider_connect_timeout` | 未能及时连接供应商，不等同于模型权限不足 |
| `504 provider_response_timeout` | 响应或请求传输等待超时；检查 `error.details.outcomeUnknown`，为 `true` 时上游可能仍在执行 |
| `502 provider_unreachable` | 连接或响应传输故障；同样检查结果是否未知，不能自动重放 |
| `502 provider_tls_error` | TLS 安全连接失败；检查 `outcomeUnknown`，为 `true` 时需先核对上游结果，不能自动重放 |
| `503 model_capacity_exceeded` | 中转站生图并发已满，本次尚未调用供应商，可按 `Retry-After` 使用原幂等键稍后重试 |

`/v1/*` 错误的 `error.details` 可包含 `phase`（connect/read/write/pool/unknown）、`outcomeUnknown` 和 `automaticRetry=false`，不会包含供应商 Key。该标志表示客户端不要自动重放失败请求；服务端可能已在响应前尝试过其他渠道。视频兼容接口的同类错误详情直接位于 `error` 内。网关断开时也可能返回非 JSON 的 502/504；此时按结果未知处理，保留原请求信息，不自动重试。

## 流式错误

流式响应在 HTTP 头发送后发生上游异常，会通过 SSE `data:` 发送含 `error.code`、`error.message` 的事件。客户端必须处理该错误；未收到正常结束标记而连接断开时，仅视为收到部分内容，不能当作完整成功。

## 排查顺序

| 现象 | 首先检查 | 是否直接重试 |
|---|---|---|
| `401` | Key 是否有效，Bearer 格式是否正确 | 先修正鉴权 |
| `403 model_not_allowed` | `/v1/models` 是否包含该模型，联系管理员检查项目 | 不重试未开通模型 |
| `422` | 字段白名单、格式和当前模型能力 | 修正请求后再发起 |
| `402` 或 `enterprise_*` 授信错误 | 在途任务、企业额度和管理员通知 | 暂停批处理，不自动重试 |
| 其他 `429` | 额度、`Retry-After` | 按恢复时间处理 |
| `409` | 幂等键对应请求及结果状态 | 不换键盲目重发 |
| `502/504` 或连接断开 | 请求 ID、结果是否未知；服务端仅对确定未受理的连接故障做过有限安全切换 | 结果未知时先核对，不能自动重放付费请求 |

联系管理员时提供时间、模型别名、HTTP 状态、错误码和请求 ID。不要发送完整业务 Key、供应商凭证、私有媒体 URL 或 Data URL。
