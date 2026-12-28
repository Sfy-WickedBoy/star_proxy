# 项目模型渠道组管理接口

仅普通管理员会话可调用；写操作必须通过同源 Cookie 和 CSRF 校验。渠道属于项目，由超级管理员管理凭证；本接口不返回凭证明文。

## 在控制台开通模型

1. 打开「项目模型」，核对当前客户项目。点击模型名称可以查看支持的渠道、能力、当月税前基础价、参数限制和调用示例。切换详情中的渠道只切换说明，不改变路由。未定价与零元价格分开展示。
2. 「可启用」筛选未启用且有兼容渠道可选的模型。「缺少渠道」包括没有可选渠道的模型，以及已启用但绑定渠道均不可用的模型。计数会随厂商、类型和搜索条件变化。
3. 首次点击启用开关会打开渠道配置。只有一个可选渠道且尚无绑定时会预选该渠道。确认「保存并启用」一次提交渠道、权重与启用状态。「仅保存配置」保留未启用状态。已有可用绑定时，开关直接复用原配置。
4. 如果渠道缺失、停用、缺少凭证或地域不符，请超级管理员在「供应商渠道」中处理当前项目的对应渠道，再刷新模型。已绑定的渠道失效时，也可以改选当前项目的其他兼容渠道。
5. 打开「客户视角预览」查看已开放的模型和公共能力。客户使用返回的模型 ID 发起请求，系统按能力和渠道权重选路。

## 客户视角预览

`GET /api/internal/project/{projectName}/models/preview` 返回 `projectName` 和 `models`。列表复用 `GET /v1/models` 的模型发现逻辑，含渠道共同能力和生效的计量检查，不含渠道配置、凭证或上游模型 ID。

预览只需选择项目，尚未签发业务 Key 的项目也能使用。项目中所有有效业务 Key 共享模型权限。兼容旧调用方的可选参数 `keyId` 仅校验 Key 状态和归属，不改变模型或渠道。不存在、跨项目、已停用或已过期的 Key 统一返回 `404 preview_key_unavailable`。禁止传入业务密钥原文。

预览不发起推理、不占用客户额度、不更新业务 Key 最近使用时间。实际调用还受访问网络、余额、限流、实时渠道健康和容量约束。客户接口仍须使用业务 Key 鉴权。

## 渠道组

`GET /api/internal/project/{projectName}/models` 返回每个模型的 `manufacturer`（模型厂商）、`provider`（目录默认接入类型）、`channels`（渠道成员）和 `version`。未配置模型的版本为 0。成员包括 `channelId`、名称、接入类型、状态和 `weight`。

有地域要求的模型还会返回 `channelRegions`，按接入类型列出允许的地域。首次启用或重新启用时，服务端在同一写事务中检查所选渠道，至少一条须启用且具备活动凭证。全部失效时返回 `409 model_channel_unavailable`，不修改原配置或版本。管理员应刷新后重新选择。

`routingMode` 为 `manual` 或 `automatic`，旧数据和新绑定默认为 `manual`。自动模式返回 `scoreProfiles`，每项包含分类 `id`、`operation`、`responseMode`、`latencyKind`、`updatedAt`、`error` 和以渠道 ID 为键的 `channels`。响应模式包括 `sync`、`stream`、`async_submit`，耗时口径分别为完整响应、首个实际文本或推理文本、异步提交。每渠道的 `factor` 为平滑后系数，`targetFactor` 为评分目标，`effectivePercent` 为完整渠道组比例；`sampleCount` 为已知结果数，`durationCount` 为可用耗时数，`successRate`、`averageResponseMs` 和 `status` 解释近 60 分钟的评分。状态包括 `ready`、`insufficient`、`comparison_insufficient`、`error`；失败时按手动基准分配。实际请求筛选可用和能力兼容的候选后，对剩余有效权重归一化。

旧字段 `weightUpdatedAt`、`weightError` 和各成员 `dynamicWeight` 保留为 `defaultScoreProfile` 所标识分类的快照。文本模型优先选择 `chat:sync`，否则按受支持类型的固定顺序选择。旧控制台不区分请求类型，应与后端同步升级后查看自动比例。旧历史记录没有可靠的分类和首字耗时，继续用于既有渠道表现统计，不参与分类评分。

向量接口的 `embeddings:sync` 和 `embeddings_multimodal:sync` 分别评分；它们的原始渠道表现统计仍保留既有 `embeddings` 操作名。同步图片若由异步供应商任务实现，评分使用提交到最终完成的耗时，原始渠道统计仍保留提交耗时。

渠道成员还包含脱敏的 `health` 摘要：`state` 为 `healthy`、`open`（冷却中）或 `half_open`（单个真实请求试探中）；`failureCount` 为连续故障数；`lastErrorClass`、`lastFailureAt`、`cooldownUntil` 和 `probeExpiresAt` 用于查看最近故障及试探时间。渠道 `status` 仍表示超级管理员的手动启停，手动停用优先于健康恢复；摘要不包含供应商凭证或上游响应正文。

供应商返回 HTTP 401 时，`lastErrorClass` 记录为 `authentication`，默认连续三次进入冷却；客户业务 Key 的鉴权失败不会计入渠道故障。401 不触发同一请求的自动重发。

每个模型的 `channelMetering` 按接入类型返回 `status`（`compatible`、`unknown` 或 `incompatible`）、`message` 和 `missingMetrics`，仅表示配置时的保守判断。实际请求缺少真实用量时仍会待核算。企业月结优先使用模型的统一售价，未设置时使用适用的上游原价，再应用项目折扣。

普通管理员可在草稿账单详情查看 `pendingItems` 中的来源、原因和 `requiredRules`。对可补录的真实用量，`POST /api/internal/billing/statements/{statementId}/pending/{itemId}/resolve` 接受 `currentPassword`、非空 `evidence` 和 `measurements` 数组（每项为 `metric`、`dimension`、十进制字符串 `quantity`）。指标和维度必须属于用量发生账期的销售规则，且每类指标至少填写一项；结果未知的上游操作和价格冲突不能通过补录绕过。操作需要管理员会话、CSRF 和当前密码，原子保存依据及审计；账单随后重新核算，已确认账单不允许修改。

模型用量记录通过 `GET /api/internal/inference/usage` 查询。`provider` 与 `channelName` 标识实际渠道。核对客户接口的 Token 时，请查看顶层 `inputTokens`、`outputTokens` 和 `totalTokens`。这些字段记录上游实报值，未知为 `null`。`platformMeasurement` 单独保存 `status`、`metrics`、`meterVersion`、`tokenizerVersion`、`method` 和 `pendingReason`。平台计量切换生效后，销售账单使用 `platformMeasurement.metrics`。`pending` 表示仍需核对平台计量，详情见[计费 API 的平台计量说明](ADMIN_BILLING_API.md#23-平台计量切换与新价目)。

`PUT /api/internal/project/{projectName}/models/{model}/channels` 使用读取到的版本更新单个模型：

```json
{
  "version": 1,
  "enabled": true,
  "routingMode": "automatic",
  "channels": [
    {"channelId": "channel-id-a", "weight": 70},
    {"channelId": "channel-id-b", "weight": 30}
  ]
}
```

渠道必须属于当前项目、支持该模型且不重复，权重为 1–10000 的整数。新请求先筛选可用且能力兼容的渠道，再按候选权重的相对比例随机分配；权重不是请求上限。成功返回 `projectName` 和更新后的 `model`。版本过期返回 `409 model_binding_conflict`，客户端应重新读取后由管理员确认更改。跨项目、无效权重和不兼容组合均拒绝整次更新。

`routingMode` 可省略，省略时保留既有模式。自动模式每 60 秒按需刷新同类请求的整组评分；未知结果不参与评分，渠道须同时有至少 20 条已知结果和 20 条有效耗时，且至少两个渠道达标，否则相关渠道或整组回退基准。系数限定在 0.5–2 倍，正常刷新单次相对上次不超过 ±20%；首次访问和重启后先使用基准。样本过期、统计失败或切回手动时立即回退。评分不修改保存的 `weight`；进程内快照遵循单实例、单 worker 部署假设。

旧的 `PUT /api/internal/project/{projectName}/models` 以及包含主渠道字段的渠道组写入返回 `409 channel_group_update_required`，客户端须升级后使用渠道组接口。删除仍被渠道组引用的渠道会被拒绝。

供应商渠道的共享 QPS 与并发限制由超级管理员在[供应商渠道容量管理](ADMIN_PROVIDER_CHANNELS.md)中配置；运行时限额跨渠道所绑定的模型和该项目有效 Key 共享。
