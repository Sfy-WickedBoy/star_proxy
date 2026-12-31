# 瑞池管理端计费账单 API 文档

版本：1.2
更新日期：2026-12-21
默认本地地址：`http://127.0.0.1:8000`

本文档面向内部管理控制台及受信任的运维工具，描述项目计费、模型价目、月度账单和[企业授信](#10-企业授信)。这里的接口使用管理员会话，不能使用 `vap_live_*` 业务 API Key 调用。客户查询已开通模型价格应使用公开的 `GET /v1/pricing`。

模型销售价按模型、计量维度和账期统一维护，与接入渠道无关。企业月结优先采用生效的人工售价，包括零元。没有人工售价时，采用该模型目录主供应商在计价月份已生效的最新官方刊例价，按真实用量算出折前金额，再按项目折扣结算一次。系统不写入人工售价，不叠加采购折扣。已保存部分售价的模型只使用该套规则，不混入另一套计量维度。旧价冲突、找不到适用的单价或缺少必要的真实用量时，保留调用并标为待核算。

销售价修改需密码再认证及审计。真实用量缺失时普通管理员可在草稿账单中补录已核实的数量和依据，接口及权限见 [项目模型渠道组](ADMIN_MODEL_CHANNELS.md)。平台计量切换后的请求仍须使用对应的平台价目，不套用上游 Token 价格。个人钱包不使用月结默认价。

## 1. 权限与鉴权

全部计费接口位于：

```text
/api/internal/billing/*
```

访问规则：

- `GET /rates` 可由普通管理员和超级管理员查看；普通管理员控制台的独立“模型价格”页面使用该接口完整只读展示价格。
- `PUT /rates/{modelAlias}` 仅允许超级管理员，用于维护全局统一价目；普通管理员调用返回 `403 super_admin_required`。
- 项目启停、项目折扣、账单、调整项和支付登记仅允许普通管理员；超级管理员访问这些日常财务接口返回 `403 super_admin_security_only`。
- 管理员先通过 `POST /api/internal/auth/login` 登录，服务端设置 `avatar_admin_session` 和 `avatar_admin_csrf` Cookie。
- `GET`、`HEAD`、`OPTIONS` 不要求 CSRF 请求头。
- `POST`、`PUT`、`DELETE` 必须同时携带 Session Cookie、CSRF Cookie 和 `X-CSRF-Token` 请求头。
- 修改全局价目必须重新验证超级管理员密码；修改项目计费、增删调整项、确认账单和标记支付必须重新验证当前普通管理员密码。
- 密码仅用于当次验证，不能记录到日志、审计或客户端存储。

登录示例：

```bash
export BASE_URL="http://127.0.0.1:8000"

curl -c admin-cookies.txt "$BASE_URL/api/internal/auth/login" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "billing-admin",
    "password": "<管理员密码>"
  }'
```

登录响应中的 `csrfToken` 只保存在内存中。以下写请求示例用 `<CSRF_TOKEN>` 表示该值。

## 2. 通用约定

### 2.1 时间、金额和折扣

- 账期和生效月份使用北京时间自然月，格式为 `YYYY-MM`。
- 币种固定为 `CNY`，当前金额为税前内部对账口径。
- 请求和响应金额都使用十进制字符串，例如 `"1.200000"`，不能使用浮点数处理金额。
- `null` 表示未配置单价；`"0"` 才表示明确免费。
- `discountBps` 使用基点：`10000` 为原价，`8000` 为八折，`0` 为全免。
- 已结束账期不能修改价目或项目计费规则。

### 2.2 计价指标

下表中的 `cached_input_tokens` 等旧维度仅用于平台计量切换前的历史价目和用量记录。新平台规则不拆分缓存输入 Token；不得将旧价目自动换算成新规则价格。

| `metric` | 含义 | 单位 |
|---|---|---|
| `input_tokens` | 输入 Token | 每 100 万 Token |
| `cached_input_tokens` | 缓存命中的输入 Token | 每 100 万 Token |
| `output_tokens` | 输出 Token | 每 100 万 Token |
| `image` | 成功生成图片 | 每张 |
| `video_second` | 成功生成视频时长 | 每秒，按分辨率 |
| `characters` | 文本字符 | 按规则中的 `unitSize` |
| `audio_second` | 音频时长 | 按分钟或小时 |

旧版火山 Seedance 2.x 价目按供应商 `completion_tokens` 记录，价格维度区分分辨率和是否包含视频输入；这只适用于平台计量切换前的历史用量。切换后的新销售维度以本地平台计量规则为准。

### 2.3 平台计量切换与新价目

客户接口中的 Token 始终取自上游实报值，缺失字段省略。切换后，销售账单使用独立的 `platform_usage_measurements` 记录。该记录保存模型操作、平台测量指标、计量方法、`meterVersion`、可选的 `tokenizerVersion` 和成功渠道关联。上游实报 Token 与平台分词结果可能不同，不能用响应中的 Token 覆盖平台指标或重算已确认账单。

- 文本和 Embedding 使用本地固定 tokenizer 计数：输入、公开输出及总 Token；缓存 Token 不另行拆价。规则版本和完整模型/操作对应关系见[平台计量盘点](docs/platform-meter-inventory.md)。
- 图片按输入/成功输出图片项数计量；视频按本地测得的输入/输出实际媒体秒数计量，并按模型规则区分必要的分辨率或输入类型；音频按操作计为输入/输出秒数或规范化字符数。
- 媒体无法完成本地测量时保留成功结果，但相关账单进入待核算；缺失指标或销售价不表示免费，也不能以供应商费用或请求参数代替。
- `GET /api/internal/billing/platform-rates/{modelAlias}?month=YYYY-MM` 查询平台价目草稿；`PUT` 到同一路径保存草稿。写入需要管理员会话、CSRF、当前密码和审计。草稿价目使用平台计量指标；`"0"` 是明确免费，未填写是未配置。
- `GET /api/internal/billing/platform-rates/cutover?month=YYYY-MM` 检查指定账期的全部启用模型/操作是否具备计量规则和完整价目。
- `POST /api/internal/billing/platform-rates/cutover` 只允许排期到下一个完整账期或更晚；成功排期后切点不可修改或删除。该账期价目会提升为销售价目。
- `POST /api/internal/billing/platform-rates/operations/{modelAlias}/{operation}/pause` 和 `/resume` 只暂停或恢复指定模型操作，写入原因并审计。暂停用于切换后的局部回滚；不会删除记录、修改全局切点、把模型改走旧规则或重算已确认账单。

切点按请求开始时刻所属的北京时间自然月判定；异步任务按任务创建时刻判定，即使任务在切点后才完成也沿用创建时锁定的计量策略。切点之前的请求和任务继续使用旧账期规则，切点之后使用平台测量指标和对应有效价目。待核算记录保留原始请求/任务关联，不会因切换而重释；已确认或已支付账单保持冻结。

### 2.4 错误响应

业务错误统一返回：

```json
{
  "error": {
    "code": "billing_statement_locked",
    "message": "账单已锁定，不能修改"
  }
}
```

常见 HTTP 状态：

| 状态码 | 含义 |
|---|---|
| `401` | 未登录、会话失效或当前密码再认证失败 |
| `403` | CSRF 校验失败、首次改密未完成或角色无权访问 |
| `404` | 项目、模型、账单或调整项不存在 |
| `409` | 账期已关闭、账单已锁定或确认条件不满足 |
| `422` | 月份、金额、分辨率或请求字段格式错误 |

## 3. 全局模型价目（超级管理员配置）

模型价目不属于项目。系统只有一份按月份版本化的全局价目，所有已启用计费的项目共用同一价格，再分别应用项目折扣。修改某个模型的全局价目后，所有未确认的项目草稿账单会在下一次归集或重新计算时使用新价格；已确认账单保持冻结。

### 3.1 查询指定月份的全部价目

```http
GET /api/internal/billing/rates?month=2026-09
```

```bash
curl -b admin-cookies.txt \
  "$BASE_URL/api/internal/billing/rates?month=2026-09"
```

成功响应：

```json
{
  "month": "2026-09",
  "rates": [
    {
      "model": "glm-5.2",
      "displayName": "GLM 5.2",
      "provider": "volcengine_ark",
      "modality": "text",
      "month": "2026-09",
      "scope": "global",
      "configured": true,
      "sourceMonths": ["2026-09"],
      "prices": {
        "inputPerMillionYuan": "8.000000",
        "outputPerMillionYuan": "28.000000"
      },
      "rules": [
        {"metric": "input_tokens", "dimension": "", "unitSize": 1000000, "unitPriceYuan": "8.000000", "sourceMonth": "2026-09"},
        {"metric": "cached_input_tokens", "dimension": "", "unitSize": 1000000, "unitPriceYuan": "2.000000", "sourceMonth": "2026-09"},
        {"metric": "output_tokens", "dimension": "", "unitSize": 1000000, "unitPriceYuan": "28.000000", "sourceMonth": "2026-09"}
      ],
      "officialSource": {"version": "2026-09-04", "url": "https://www.volcengine.com/docs/82379/1544106"}
    }
  ]
}
```

`sourceMonths` 表示本月实际沿用的价格版本月份；未在本月改价时，可能来自更早月份。

`configured` 和 `rules` 仅表示手动配置的售价，`editableRules` 是控制台可编辑模板。`effectiveRules` 是月结实际采用的规则，`priceSource` 为 `sales`（人工售价）、`official`（上游原价）或 `null`（暂无适用规则）。`dimension` 可表示文本上下文档位、图片像素档位、Embedding 输入类型，或视频的 `720p:no_video` / `720p:video` 等组合维度。

`officialSource` 在模型来自内置官方价目时返回来源文档与价目版本；海外模型额外返回折算信息，例如：

```json
"officialSource": {"version": "2026-10-14", "url": "https://docs.byteplus.com/en/docs/ModelArk/model-pricing", "currency": "USD", "fxRateToCny": "6.705025"}
```

`currency` 为 `USD` 表示官方按美元公示。`referenceRates` 中的金额按 `fxRateToCny` 折算成人民币，不随市场汇率自动变化。月结只采用匹配模型及计量口径的单一版本。历史云点播站点价不适用于 TokenHub。超级管理员可在“全局模型价目”设置售价。

普通管理员控制台不会在“项目模型”启停列表中混排价格，而是通过独立的“模型价格”页面读取本接口。该页面：

- 完整展示 `effectiveRules` 中的每条价格，标明上游原价；
- 支持按账期、厂商、模型类型、定价状态以及模型名称筛选；
- 将文本模型的 `output_tokens` 显示为“输出 Token”，将视频模型的同一指标显示为“视频 Token”；
- 不展示保存按钮、超级管理员密码输入或其他写操作；
- `effectiveRules` 为空时显示“待定价”，不能解释为免费。

### 3.2 设置任意模型的全局价目

```http
PUT /api/internal/billing/rates/{modelAlias}
```

```bash
curl -b admin-cookies.txt -X PUT \
  "$BASE_URL/api/internal/billing/rates/glm-5.2" \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <CSRF_TOKEN>" \
  -d '{
    "effectiveMonth": "2026-09",
    "prices": {
      "rules": [
        {"metric": "input_tokens", "dimension": "", "unitSize": 1000000, "unitPriceYuan": "8.00"},
        {"metric": "cached_input_tokens", "dimension": "", "unitSize": 1000000, "unitPriceYuan": "2.00"},
        {"metric": "output_tokens", "dimension": "", "unitSize": 1000000, "unitPriceYuan": "28.00"}
      ]
    },
    "currentPassword": "<当前管理员密码>"
  }'
```

以下国内型号从 2026-12 起提供供应商参考价，按每百万输出 Token 区分 `no_video` 与 `video`。升级不写入客户销售价。平台按秒计量的价目需单独配置，不能直接套用 Token 单价。

| 型号 | 支持的分辨率 |
| --- | --- |
| `doubao-seedance-2.6` | 720p、1080p、4k |
| `doubao-seedance-2.6-flash` | 480p、720p、1080p |
| `doubao-seedance-2.5-flash` | 480p、720p |

2.6 Flash 参考价采用[方舟刊例价](https://console.volcengine.com/ark/region%3Acn-beijing/docs/model-pricing)，未计入限时八折。实际采购折扣按渠道合同核对。

火山 Seedance 2.5 示例（价格单位为人民币 / 百万输出 Token）：

```bash
curl -b admin-cookies.txt -X PUT \
  "$BASE_URL/api/internal/billing/rates/doubao-seedance-2.5" \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <CSRF_TOKEN>" \
  -d '{
    "effectiveMonth": "2026-09",
    "prices": {
      "rules": [
        {"metric": "output_tokens", "dimension": "720p:no_video", "unitSize": 1000000, "unitPriceYuan": "70.00"},
        {"metric": "output_tokens", "dimension": "720p:video", "unitSize": 1000000, "unitPriceYuan": "42.00"}
      ]
    },
    "currentPassword": "<当前管理员密码>"
  }'
```

成功响应均为：

```json
{
  "rate": {
    "model": "doubao-seedance-2.5",
    "scope": "global",
    "configured": true,
    "month": "2026-09",
    "rules": [
      {"metric": "output_tokens", "dimension": "720p:no_video", "unitSize": 1000000, "unitPriceYuan": "70.000000"},
      {"metric": "output_tokens", "dimension": "720p:video", "unitSize": 1000000, "unitPriceYuan": "42.000000"}
    ]
  }
}
```

`null` 或空字符串会删除该条计价规则；只有明确填写 `"0"` 才表示免费。当前控制台由超级管理员逐模型保存，不能按项目覆盖单价。

## 4. 项目计费规则

### 4.1 查询项目规则

```http
GET /api/internal/billing/projects/{projectName}?month=2026-09
```

```json
{
  "billing": {
    "projectName": "customer_project",
    "month": "2026-09",
    "enabled": false,
    "discountBps": 10000,
    "sourceMonth": null
  }
}
```

没有配置过的项目默认 `enabled: false`，不会因升级自动出账。

### 4.2 启用、停用或调整折扣

```http
PUT /api/internal/billing/projects/{projectName}
```

```bash
curl -b admin-cookies.txt -X PUT \
  "$BASE_URL/api/internal/billing/projects/customer_project" \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <CSRF_TOKEN>" \
  -d '{
    "effectiveMonth": "2026-09",
    "enabled": true,
    "discountBps": 8000,
    "currentPassword": "<当前管理员密码>"
  }'
```

本月启用会从当月 1 日开始归集本系统内的真实成功用量；不会追溯更早月份。停用时将 `enabled` 设为 `false`。

## 5. 实时预估和账单列表

### 5.1 获取项目月度预估

```http
GET /api/internal/billing/preview?projectName={projectName}&month=YYYY-MM
```

打开预估时会先执行一次幂等用量归集和重新计算。升级后，原先缺少售价且能匹配上游原价的草稿调用会随归集重新计价，无需重新提交模型任务。

`GET /api/internal/billing/calls?projectName={projectName}&month=YYYY-MM` 直接读取调用和任务，未启用月结、未归集或价格缺失时也返回记录和已知用量。已计价项带有 `priceSource`、`listAmountYuan`、`discountBps` 和 `netAmountYuan`，待核算项金额为 `null`，另有 `pendingReason`。同一前缀的 `usage-trend` 按日（`days`）和模型（`models`）汇总整月成功调用，与 `usage.csv` 一样包含待核算用量，不受调用列表分页影响。

```json
{
  "terms": {
    "projectName": "customer_project",
    "month": "2026-09",
    "enabled": true,
    "discountBps": 8000,
    "sourceMonth": "2026-09"
  },
  "statement": {
    "id": "bstmt_xxx",
    "number": "RB-202609-CUSTOMER_PROJECT",
    "projectName": "customer_project",
    "month": "2026-09",
    "status": "draft",
    "currency": "CNY",
    "subtotalYuan": "100.000000",
    "discountYuan": "20.000000",
    "adjustmentYuan": "0.000000",
    "totalYuan": "80.000000",
    "pendingCount": 0,
    "generatedAt": "2026-09-01 00:00:00",
    "updatedAt": "2026-09-03 10:00:00",
    "confirmedAt": null,
    "paidAt": null,
    "paymentReference": null,
    "paymentNote": null
  }
}
```

项目未启用或该月没有账单时，`statement` 可能为 `null`。

### 5.2 查询账单列表

```http
GET /api/internal/billing/statements
```

可选查询参数：

| 参数 | 含义 |
|---|---|
| `projectName` | 按客户项目筛选 |
| `month` | 按 `YYYY-MM` 账期筛选 |
| `status` | `draft`、`confirmed` 或 `paid` |

响应：

```json
{
  "statements": [
    {
      "id": "bstmt_xxx",
      "number": "RB-202609-CUSTOMER_PROJECT",
      "projectName": "customer_project",
      "month": "2026-09",
      "status": "draft",
      "currency": "CNY",
      "totalYuan": "80.000000",
      "pendingCount": 0
    }
  ]
}
```

## 6. 账单详情与操作

### 6.1 查询账单详情

```http
GET /api/internal/billing/statements/{statementId}
```

除账单汇总字段外，详情包含：

```json
{
  "statement": {
    "id": "bstmt_xxx",
    "status": "draft",
    "lines": [
      {
        "id": "bline_xxx",
        "model": "glm-5.2",
        "metric": "input_tokens",
        "resolution": null,
        "quantity": "500000",
        "unitSize": 1000000,
        "unitPriceYuan": "1.200000",
        "listAmountYuan": "0.600000",
        "netAmountYuan": "0.480000"
      }
    ],
    "adjustments": [],
    "pending": []
  }
}
```

`lines` 仅汇总已计价用量，`priceSource` 标明价格来源（合并不同来源的同价项为 `mixed`，无来源快照的历史行可为 `null`）。`pending` 按模型和原因汇总待核算用量。`pendingItems` 逐笔返回任务或请求 ID、已知 Token、视频秒数、图片张数、音频秒数及字符数，未返回的指标为 `null`。只要 `pendingCount` 大于 0，账单就不能确认。

### 6.2 重新归集和计算草稿

```http
POST /api/internal/billing/statements/{statementId}/recalculate
```

该操作要求 Session 和 CSRF，但不要求再次输入密码：

```bash
curl -b admin-cookies.txt -X POST \
  "$BASE_URL/api/internal/billing/statements/bstmt_xxx/recalculate" \
  -H "X-CSRF-Token: <CSRF_TOKEN>"
```

响应为 `{"statement": {...}}`。

### 6.3 添加补收或减免

```http
POST /api/internal/billing/statements/{statementId}/adjustments
```

正数表示补收，负数表示减免，金额不能为零：

```json
{
  "amountYuan": "-12.50",
  "reason": "服务异常减免",
  "currentPassword": "<当前管理员密码>"
}
```

只有 `draft` 账单可以增加或删除调整项。

### 6.4 删除调整项

```http
DELETE /api/internal/billing/statements/{statementId}/adjustments/{adjustmentId}
```

请求体：

```json
{
  "currentPassword": "<当前管理员密码>"
}
```

### 6.5 确认账单

```http
POST /api/internal/billing/statements/{statementId}/confirm
```

请求体：

```json
{
  "currentPassword": "<当前管理员密码>"
}
```

确认条件：

- 账期必须早于当前自然月；当前月只能预览。
- `pendingCount` 必须为 `0`。
- 账期内不能存在 `queued` 或 `running` 的视频/推理任务。
- 账单必须仍为 `draft`。

确认后价目、明细、折扣、调整项和总金额被冻结，不能重新计算或修改。

### 6.6 标记全额已支付

```http
POST /api/internal/billing/statements/{statementId}/mark-paid
```

```json
{
  "paidAt": "2026-10-03T08:00:00+08:00",
  "reference": "BANK-20261003-001",
  "note": "线下转账，全额到账",
  "currentPassword": "<当前管理员密码>"
}
```

`paidAt`、`reference` 和 `note` 可选；省略 `paidAt` 时使用服务器当前时间。第一阶段只支持将 `confirmed` 账单标记为全额 `paid`，不支持部分付款或撤销。

### 6.7 导出 CSV

```http
GET /api/internal/billing/statements/{statementId}/export.csv
```

```bash
curl -b admin-cookies.txt \
  "$BASE_URL/api/internal/billing/statements/bstmt_xxx/export.csv" \
  -o billing.csv
```

CSV 为 UTF-8 BOM，包含账单概要、模型明细、价格来源、调整项和金额合计。草稿另列待核算调用及已知用量，不计入合计。

## 7. 账单状态与自动处理

```text
实时归集成功用量
        ↓
draft（草稿，可重算、可调整）
        ↓ 确认
confirmed（已确认，金额冻结）
        ↓ 标记支付
paid（已支付）
```

- 后端每分钟异步归集一次成功用量，模型调用主链路不会因计费计算失败而中断。
- 打开预估或手动重新计算会立即补做一次归集。
- 失败、取消和未完成任务不计费。
- 缺少真实用量或价目时进入待计价，不会按 `0` 元处理。
- 重复轮询、应用重启和重复重算不会重复收费。
- 已确认账单收到迟到用量时不会被修改；迟到金额进入下一开放账期的系统调整项。
- 账单按客户项目汇总，API Key 仅保留在底层用量明细中用于核对，不单独配置价格或折扣。

## 8. 主要错误码

| 错误码 | 说明 |
|---|---|
| `admin_reauthentication_failed` | 当前管理员密码不正确 |
| `super_admin_security_only` | 超级管理员不能处理日常计费业务 |
| `project_not_found` | 客户项目不存在 |
| `billing_model_not_found` | 模型不存在或已下架 |
| `billing_month_invalid` | 月份格式无效 |
| `billing_amount_invalid` | 单价格式或范围无效 |
| `billing_adjustment_invalid` | 调整金额为零、格式无效或超出范围 |
| `billing_adjustment_reason_required` | 未填写调整原因 |
| `billing_resolution_invalid` | 视频分辨率不受支持 |
| `billing_period_closed` | 尝试修改已结束或已关闭账期 |
| `billing_statement_not_found` | 账单不存在 |
| `billing_statement_locked` | 账单已确认或已支付，不能修改 |
| `billing_current_month_open` | 尝试提前确认当前月账单 |
| `billing_usage_pending` | 仍有缺价格或缺真实用量的待计价项目 |
| `billing_tasks_active` | 账期内仍有未完成任务 |
| `billing_statement_not_confirmed` | 账单尚未确认，不能标记支付 |
| `billing_paid_at_invalid` | 支付时间不是有效 ISO 8601 时间 |

## 9. 与客户 API 的边界

- 客户继续使用 `Authorization: Bearer vap_live_*` 调用 `/api/*` 和 `/v1/*`。
- 客户 API 不接受管理员 Cookie。客户可通过 `/v1/pricing` 查询当前项目已启用且渠道可用模型的全局税前销售价和折扣后销售价，但不能读取月度账单、调整项、支付状态或内部计费配置。
- `/v1/pricing` 可使用 `model` 查询参数按模型别名或展示名称过滤；完整公开响应契约以 [CLIENT_API.md](docs/client-api/models.md#查询模型价格) 为准。
- 本地账单只统计经过本系统且能够归属到项目的真实成功用量；绕过本系统直接调用供应商的消耗不在账单中。
- 已删除的旧方舟 Key 聚合查询不作为本地收费来源；视频计费只使用中转站记录的供应商真实成功用量。
- 本文档描述内部对账凭证，不代表税务发票，也不包含在线支付或余额扣费能力。

## 10. 企业授信

路径前缀为 `/api/internal/billing/credits`。仅普通管理员可访问。每次写入需要会话、CSRF 和 JSON 中的 `currentPassword`，写入和审计在同一事务内完成。以下示例略去真实密码。金额单位为元，使用十进制字符串，最多 6 位小数，单个金额不超过 1 亿元。占用和销售账单分开核算。

| 操作 | 相对路径 | 返回内容 |
|---|---|---|
| GET | 根路径 | `projects` 列出可选项目、月结状态、客户编号及在用 Key 数量、模型及其计价单位和能否自动估价。另含 `accounts` 和通知是否已配置的 `webhook` |
| POST | 根路径 | 创建账户，成功返回 201 和含 `id`、`revision` 的账户摘要 |
| PUT | `/{id}` | 全量替换配置并递增版本，保留原账本和在途快照 |
| GET | `/{id}/entries?state=all&offset=0&limit=25` | `account`、`total`、`items`。按提交时间倒序，单页 1 至 100 条 |
| GET | `/{id}/days` | `items` 按北京时间列出含今天在内近 14 天有活动的日期，含 `date`、`requests`、`costYuan`、`pendingYuan` 和 `peakTenMinutesYuan` |
| POST | `/{id}/entries/{requestId}/resolve` | 处理一笔待核对或线下回款，返回新 `state` |

创建或编辑时使用以下字段。创建传 `revision: 0`，编辑传最近一次查询的版本。账户摘要还返回 `reservedYuan`（含待核对）、`unpaidYuan`、`usedYuan`（含期初）、`availableYuan`、`todayYuan`、`lastTenMinutesYuan`、`reviewCount`。编辑时只提交配置字段。

```json
{
  "name": "示例企业",
  "enabled": false,
  "limitYuan": "5000",
  "openingYuan": "0",
  "dailyPlanYuan": "557",
  "peakTenMinutesYuan": "50",
  "throttle": false,
  "costBps": 10000,
  "scopes": [{"projectName": "demo", "customerRef": "C-1001"}],
  "rules": [],
  "revision": 0,
  "currentPassword": "<当前管理员密码>"
}
```

- `scopes` 最多 200 项。省略 `customerRef` 或传 null 表示整项目，仅覆盖企业 Key。启用时至少选一项，范围不得与其他账户或自身重叠。重叠返回 `409 credit_scope_conflict`，旧版本返回 `409 credit_revision_conflict`。账户名称唯一。
- 个人工作台的当前共享项目，以及含个人 Key 且没有未注销企业 Key 的历史项目，不列入 `projects`。创建和编辑时指定这些项目均返回 `422 credit_project_invalid`，包括按客户编号指定的范围。尚未签发 Key 的企业项目可预先配置。历史混合项目只统计有效企业 Key，个人 Key 不占用授信。
- `limitYuan` 允许 0，表示启用后停止新增模型调用。期初金额 `openingYuan` 由运营核实后填写和调整。日计划和峰值须为正，`throttle` 控制预计超过三倍峰值时是否拒绝新请求。提醒线、窗口和采购口径见[部署说明](DEPLOYMENT.md#企业授信与垫付上限)。
- `costBps` 为 1 至 10000 的整数，仅影响自动参考价。每个自定义 `rules` 项包含 `model`、`unit`、`reserveYuan` 和 `unitPriceYuan`，同一模型只能配置一次。单位以模型返回的 `units` 为准。可按 `image`、`video_second`、`audio_second`、`characters`、`request` 或每百万 `input_tokens`、`output_tokens` 配置。选 `tokens` 时另填 `inputPriceYuan` 作为每百万输入 Token 的单价，可显式为 0，主单价按每百万输出 Token 计。单次预占和主单价须为正。按次计价时预占须覆盖单价，按张计价时系统至少预占请求的最大图片数乘单价。输入输出数量缺失时进入人工核对。
- 按视频秒计价时预占至少覆盖已知的请求秒数，自动时长或含行内参数时采用可知的模型最大时长。渠道另收的附加费用仍需在单次预占中预留。
- 明细 `state` 可按 `reserved`、`review`、`unpaid`、`paid`、`released` 筛选。`requestId` 对异步任务为本地任务 ID，`createdAt` 为 Unix 秒。`costYuan` 未核实时为 null。仅对 `review` 可提交 `action: no_charge` 释放或 `action: confirm_cost` 并传正值 `costYuan`。仅在 `canRegisterPayment` 为真且确认到账后可提交 `action: external_payment`。重复或不适用的操作返回 `409 credit_entry_conflict`。这些操作不修改用量或客户账单。
- 月结通过账单 `mark-paid` 释放其中已计价来源对应的采购成本。按用量关联，跨月或迟到记录沿用实际归属账单。退款、期初占用和未核实的预占不会随月初重置。

## 11. 方舟分账核对

### 分账账号配置

仅超级管理员通过同源会话访问。配置与下方普通管理员的对账接口分离。详见[部署说明](DEPLOYMENT.md#方舟分账同步)。

- `GET /api/internal/volcengine/bill-accounts` 返回配置版本 `revision`、来源 `origin`（none、environment、console）、`configuration`、国内方舟渠道 `channels` 和 `accounts`。账号仅返回 `ownerId`、`enabled` 和 `mappings`，不回显 AK/SK。
- `POST /api/internal/volcengine/bill-accounts` 携带 CSRF。每次提交 `revision`、数字字符串 `ownerId`、`action`、`currentPassword`、`totpCode`。版本过期返回 `409 ark_bill_conflict`，刷新核对后再操作。配置修改与审计同事务提交。
- `create` 和 `update` 需传布尔值 `enabled`、数组 `mappings`（仅查直连官 Key 时为空数组），每项包含 `channelId` 和非空字符串数组 `resourceIds`。新增必填 `ak` 和 `sk`，编辑时同时省略表示保留。账号 ID 不可修改。
- `enable`、`disable`、`delete` 无需额外参数。修改成功返回最新配置。删除最后一个账号仍保留控制台的空配置。
- `test` 使用已保存凭证，或同时提供 `ak`、`sk` 测试草稿。仅查询前天最多一行，返回布尔字段 `hasData`。不保存配置、映射或账单，不保证其他日期或资源有数据。网络或上游错误返回脱敏的 502。

### 分账查询与同步

仅普通管理员使用同源会话访问。按北京时间、国内方舟渠道汇总，独立于客户账单生成、确认与支付。

- `GET /api/internal/billing/ark-reconciliation?day=YYYY-MM-DD` 查询已保存的日期，默认前天。返回 `configuration`（disabled、invalid、ready）、`day`、`latest`、`state`（none、queued、running、done、failed）、`error`、`syncedAt`（上次成功的 Unix 秒）、`mappingChanged`、`unmappedLines`（未匹配的上游分账条数）、`rows` 及最近 31 个费用日期的 `history`。同步失败时仍返回上次成功结果。
- `POST /api/internal/billing/ark-reconciliation?day=YYYY-MM-DD` 携带 CSRF 和 JSON 字段 `currentPassword`，校验当前管理员密码后异步入队，审计动作 `billing.ark.sync`。返回 `state`，同日已排队或运行中不重复入队。仅允许前天及以前、与本月相距至多 24 个月的日期。未配置或配置有误返回 `409 ark_sync_unavailable`，超范围返回 `422 ark_sync_date_invalid`。后台自动同步无需保持登录。

每行包含项目和渠道标识、火山明细数 `lines`、本地成功或用量未知记录数 `calls`、无法计算参考金额的数量 `missing`。上游以 ExpenseDate 归集，本地以 inference_usage.created_at 转北京时间归集。跨日入账和异步任务可能产生时间差。分账条数与推理调用次数不能逐条对应。

金额为六位小数的元字符串，缺失为 null。原价差额 `delta` 等于火山原价 `original` 减去按真实用量与当月适用的本地火山参考价计算的 `reference`。按渠道日汇总后四舍五入至微元。火山折后 `discounted`、应付 `payable` 和客户计价 `sales` 各自列示。仅全部本地记录都已计价时展示对应净额，未包含手工或跨月调整。

`equal` 和 `different` 分别表示原价一致和有差异。其余状态分别为 `awaiting` 待出账、`incomplete` 用量或参考价不全、`upstream_only` 仅火山有记录、`unmapped` 渠道未映射、`empty` 双方无记录。未匹配的上游分账单独计数，无法据此判断所有费用已核清。

## 12. 官 Key 与客户查账

普通管理员使用同源 Session。所有写入携带 CSRF 头与 JSON `currentPassword`，重新验证当前管理员并写审计。发给客户的官 Key 在方舟官网生成，以下接口不接受推理密钥。`keyId` 为星辰台账记录号，`resourceId` 为官网资源 ID。

| 方法和路径 | 字段与结果 |
| --- | --- |
| `GET /api/internal/ark-keys?month=YYYY-MM` | 默认本月。返回 `latest`、`configuration`、已配置的归属账号 `accounts`、可关联企业 `companies`、进行中和当月失败的按日任务 `jobs`、台账 `keys` 和三列合计 `totals`。`keyId` 选取单把时返回 `calendar` 与 `details`，不再返回企业清单。`export=true` 导出整月数据。 |
| `POST /api/internal/ark-keys` | 传数字字符串 `ownerId`、`resourceId`、`cloudProject`、客户可见的 `label`、`enterpriseId`、`enterpriseRevision` 和自然日 `start`，可选 `projectName`。日期从 2026-05-01 到今天。成功返回 201 和 `id`、`shared=false`。数据库仅保存资源 ID 摘要与脱敏提示。同一主账号下资源 ID 唯一，同一企业显示名唯一。 |
| `POST /api/internal/ark-keys/sync` | `start`、`end` 均含当天。连续 1 至 31 天，最晚 T+2，最早不超过 24 个月。按所有已配置的归属账号补拉，同时刷新渠道对账。`days` 是请求天数，已有排队或执行中的日期不会重复入队。 |
| `POST /api/internal/ark-keys/{keyId}/change` | `revision` 加 `operation`。`share` 要求 `confirmAmounts=true` 及当前 `enterpriseRevision`，一次授权原价、折后、应付及用量。`hide` 立即撤回网站查账。`rename` 接受 `label`。`close` 要求 `end`，归属结束日含当天，不得覆盖历史明细。归档保留既有授权，不会在官网停用 Key。成功返回新 `revision`。 |
| `POST /api/internal/ark-keys/{keyId}/review` | `revision`、`month`、`snapshot` 与 `expected`。只核对已同步完整的到期范围，提交火山控制台独立核实的应付金额，单位为元，最多六位小数。`delta` 为同步应付减去核对值。月份延展、明细修订、日期失败后需复核。成功返回新版本。 |

若首次登记填错，只有 `canDiscard=true` 时才能向 `change` 提交 `operation=discard` 和初始 `revision`，成功返回 `discarded=true` 并保留审计。提交时再次检查未改动、未授权、所有账期从未收到分账且无核对记录。不满足时返回 `409 ark_key_not_discardable`。零元行同样受保护。不能用它删除火山资源或转移历史。管理员 CSV 另带企业、主账号 ID 及资源提示，企业版不含这些字段。

建立仅查账企业时，`POST /api/internal/enterprises` 或 `PUT /api/internal/enterprises/{id}` 使用 `billsOnly=true` 与 `projects=[]`，保留原有密码、版本等要求。修改授权是全量替换，切勿误清已授权项目。关联本地项目要求当前企业有整项目授权，渠道映射指向同一项目。独立查账仅限企业负责人。企业名称、负责人邮箱变化、停用或关联项目失去整项目授权时自动收回相关披露，不随恢复自动开放。客户查询与导出契约见[工作台 API](docs/client-api/toc-workspace.md#火山官-key-分账)。

`409 ark_key_conflict`、`ark_key_exists`、`ark_key_name_taken`、`ark_key_channel_conflict`、`ark_key_project_denied`、`ark_key_end_invalid` 或 `ark_bill_changed` 表示版本、唯一性、归属或快照不满足要求。应刷新核实，禁止自动重放。`422 ark_key_consent` 表示未明确确认完整的披露范围或已授权。`422 ark_sync_range_invalid` 表示范围超限。其他日期、配置错误沿用第 11 节。

## 13. 火山云端开户

本组接口仅允许超级管理员。使用同源 Session 和写入 CSRF。账号授权与业务计费相互独立，不生成平台项目、客户登录口令、API Key、管理员或费用。

- `GET /api/internal/ark-cloud` 返回 `configuration`、主账号及其可用模板 `accounts` 和任务 `jobs`。模板仅含名称、项目策略、模型映射与是否允许缺失模型开通，账号密钥不在响应内。
- `POST /api/internal/ark-cloud/preview` 接受 `targets` 数组，每批 1 至 20 项。每项含 `ownerId`、`template`、`project` 和 `username`。同一主账号的项目和用户名不能冲突。预览仅本地校验，返回 `plan`、`batchId` 和 `expiresIn`。每个会话只保留最新预览，10 分钟过期。
- `POST /api/internal/ark-cloud/submit` 提交 `batchId`。`POST /api/internal/ark-cloud/manage` 提交 `action` 与 `jobs`，每项含 `id` 和 `revision`。两者均需 `confirmCloudChanges=true`、`currentPassword` 和 `totpCode`。HTTP 202 表示入队，需回查结果。重复批次只返回原计数和 `duplicate=true`。同一批管理操作要么全部入队，要么全部拒绝，云端执行结果逐项记录。
- `cancel` 仅允许尚未开始写入、处于预检的排队或失败开户任务。`inspect` 只读核实。`retry` 仅继续明确失败的操作。`suspend` 仅撤回指定项目自定义策略。`resume` 恢复该项目授权前检查已有用户和模型。退出会话、系统重启或备份恢复不会自动撤销火山已完成的操作。
- `queued`、`running`、`active`、`suspended`、`failed`、`review`、`cancelled` 分别表示排队、执行、已核验开通、已收回项目权限、未完成、需先核实、已取消。`step` 是当前步骤，`error` 只返回固定错误码。`409 cloud_conflict` 时请刷新或重新预览。`cloud_duplicate`、`cloud_catalog`、`cloud_configuration` 表示已有资源、型号不可用或服务端配置缺失。详见[运维处理](DEPLOYMENT.md#火山批量开户)。
