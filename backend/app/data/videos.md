# 异步视频生成

仅限获批企业在许可范围内使用。可用型号以当前 Key 的 GET /v1/models 为准。授权过期或撤销后，创建、查询和取消均返回 403 model_not_allowed。结果地址可能过期，请及时保存。

使用本企业已授权项目的业务 Key 请求 `GET /api/auth/me`，仅授权有效时返回 `videoAccess: true`。每次创建、查询和取消都重新校验。通过 `GET /v1/models` 查询该 Key 已开通的模型。`capabilities.supportsUserIdentifier` 为 true 时适用下文的用户标识设置。不得转售、分享密钥或向第三方开放接口。

## 视频任务流程

所有视频模型统一使用以下任务接口。创建后保存返回的任务 ID，用它查询结果，或在模型支持时取消任务。

```text
POST   /api/v3/contents/generations/tasks
GET    /api/v3/contents/generations/tasks/{taskId}
DELETE /api/v3/contents/generations/tasks/{taskId}
```

- **鉴权**　使用星辰平台业务 API Key，不提交供应商 API Key。
- **选择模型**　`model` 必须填写 `/v1/models` 返回的稳定别名，例如 `doubao-seedance-2.0`、`wan3.0-video` 或 `minimax-h3`。
- **渠道选择**　服务端把别名转换为固定的上游模型 ID，并使用项目绑定渠道的加密凭证请求供应商。客户端不能覆盖真实模型 ID、供应商、渠道、项目或 Base URL。

## 视频用户标识

**新建企业项目默认必填，已有项目沿用原设置。** 该规则只适用于国内 Seedance 的 `POST /api/v3/contents/generations/tasks`。查询、取消任务无需传入。海外 BytePlus、MaxModel 及其他视频渠道不接收此字段。

先用本次调用的业务 Key 查询 `GET /api/auth/me`。管理员可按项目调整要求，设置对该项目所有 Key 生效。已有项目增发或轮换 Key 时仍沿用原设置。

| 鉴权成功后的返回值 | 创建普通视频、样片和样片转成片 |
| --- | --- |
| `arkVideoSafetyRequired: true` | 每次在 JSON 顶层传入 `safety_identifier`。即使已配置 IP 白名单也必须传入。缺失时返回 `422 safety_identifier_required`，不会提交上游。 |
| 未返回 `arkVideoSafetyRequired` | 可省略整个字段，不要传空串或 `null`。企业 Key 传入有效脱敏 ID 时优先按用户识别，省略时才自动补齐。 |

**个人 Key 无权使用本服务。** 只有获批企业项目明确授权的业务 Key 可以调用。

### 企业如何按登录账号追溯

1. **核实账号。** 在企业服务端验证登录状态并保管业务 Key。根据已登录账号查找固定脱敏 ID，由服务端写入请求体。请勿直接采用终端用户提交的任意值。
2. **保存对应关系。** 企业自行维护登录账号与脱敏 ID 的对应关系。每次创建成功后，将返回的 `vid_…` 任务 ID、响应头 `X-Request-Id` 和提交时间关联到该账号，以便排查。无需向平台提交人员名单。
3. **核对来源。** 例如两名抽卡师共用同一把 Key 和公网出口，企业后端分别传入 `artist_17` 和 `artist_28`。前者再次创建任务时仍使用 `artist_17`，同时换用新的 `Idempotency-Key`。如果两人使用同一标识，平台无法凭该标识区分他们。

IP 白名单限制允许调用的服务器出口，`safety_identifier` 用于追踪与限流。平台会校验字段格式，无法据此核实实际操作者。企业仍须校验登录身份和任务访问权限。切换已有项目到必填前，请先为该项目下所有调用方接好账号映射，包括批量任务、样片和成片。

### 按出口 IP 自动补齐

企业 Key 始终校验单 IP 绑定和 IP 白名单。即使项目允许自动补齐，传入有效 `safety_identifier` 时也优先按用户识别。同一客户的同一用户轮换密钥并更换出口后，显式传入的标识保持不变。共用同一出口的不同用户应各自传入固定脱敏 ID。

仅当项目允许自动补齐且企业 Key 省略该字段时，平台才按以下顺序确定来源。

1. 管理员已为 Key 配置 IP 白名单时，按这把 Key 和实际出口 IP 区分。即使在同一网段，也只有已绑定的 IP 可以调用。轮换密钥后更换出口会改变后续标识。
2. 未配置管理员 IP 白名单时，优先按该项目内登记的客户编号归集。同一业务组可为多把 Key 登记同一编号。
3. 也未登记客户编号时，按业务 Key 的固定内部 ID 区分。轮换同一 Key 的密钥不会改变标识。

多人共用出口且都省略标识时，无法区分个人。多用户平台应完成账号映射后联系管理员将项目设为必填。查询和取消仍按业务 Key 授权。每次新建任务应使用唯一的 `Idempotency-Key`，同一请求重试沿用原值。

### 普通脱敏 ID 的取值与重试

1. 在接入方服务端根据已登录用户的稳定账号 ID 生成脱敏值。可为每个账号分配并保存一个无业务含义的随机编码，也可用固定的服务端专用密钥对内部账号 ID 计算 HMAC-SHA256，取 64 位十六进制字符串。请勿把密钥交给浏览器。
2. 使用 1～64 个英文字母、数字、下划线或连字符，至少包含一个字母或数字，区分大小写。禁止提交姓名、手机号、邮箱或 API Key 等敏感信息。空串、`null`、非字符串或格式错误会返回 `422 safety_identifier_invalid`。
3. 每个抽卡师使用独立的值，同一人跨会话、跨任务、切换同一客户的业务 Key 及重试时保持不变。下方 `userid-7f2a94bc51e8` 仅作示例，请替换成当前用户的值。不要用请求 ID、任务 ID、每次新生成的随机数或全平台共用的常量。
4. 每个新任务使用新的 `Idempotency-Key`。同一请求重试时，保留原幂等键和完整请求体，包括用户标识。已受理的幂等键改用其他标识会返回 `409 idempotency_key_conflict`。

平台结合已认证的客户或项目归属与企业传入的脱敏 ID 计算固定摘要后上送。多个客户共用同一项目时，请为每位客户登记独立的客户编号。未登记编号的企业 Key 在同一项目传入相同 ID 时，会被视为同一来源。客户无需自行拼接项目名或业务 Key。

### 客户端如何提醒用户补填

创建任务时若收到以下 `422` 错误，本次未创建任务。企业接入方应先重新核对项目设置及当前登录账号的脱敏 ID 映射，再由服务端补齐或修正。保留提示词、素材和视频参数，批量提交时只补交未创建的任务。

| 返回的错误码 | 客户端处理 |
| --- | --- |
| `safety_identifier_required` | 检查字段是否放在请求体顶层。使用手动接入工具时，请填写平台为当前账号分配的固定脱敏 ID，未获得时联系管理员。 |
| `safety_identifier_invalid` | 按 `error.message` 核对类型、长度和字符。请勿截断、随机换值或回显错误输入。 |

客户端可根据 `error.code` 和 `error.param` 提示用户联系管理员核对账号。不要要求用户提供明文账号或自行编造标识。

### 蒸馏流量的限流范围

| 上游识别情况 | 可能影响 |
| --- | --- |
| 异常流量集中于少数稳定标识 | 优先限制对应来源，其他正常来源可以继续使用。 |
| 标识缺失、传递异常，或多人共用一个标识 | 上游无法有效区分来源，可能限制整个一级账号或影响同组其他用户。 |
| 异常流量分散在多个标识 | 即使已传入标识，上游仍可能限制整个一级账号。 |

上表描述上游处置。平台另有账号异常告警与恢复机制。收到 `429 safety_identifier_rate_limited` 时，暂停该用户的提交并排查异常。请勿更换用户标识绕过限制。其他 `429` 请按错误码和重试规则处理。

## 创建任务

`POST /api/v3/contents/generations/tasks`

以下示例适用于新建企业项目。请将 `userid-7f2a94bc51e8` 替换为当前登录账号的固定脱敏 ID。允许自动补齐时，可省略该字段。

```bash
curl -X POST "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: video-order-20260903-001" \
  -d '{
    "model": "doubao-seedance-2.0",
    "safety_identifier": "userid-7f2a94bc51e8",
    "content": [
      {"type": "text", "text": "海边日出，镜头缓慢向前推进"},
      {
        "type": "image_url",
        "image_url": {"url": "asset://asset-example"},
        "role": "reference_image"
      }
    ],
    "task_type": "i2v",
    "ratio": "16:9",
    "resolution": "720p",
    "duration": 5,
    "generate_audio": true,
    "watermark": false
  }'
```

### Python 创建示例

在企业服务端准备业务 Key、当前用户的固定脱敏 ID 和唯一业务请求号。重试同一任务时保留请求号和原始请求体。下面的示例只发送一次，不自动重试。

```python
import json
import os
import urllib.error
import urllib.request

body = {
    "model": "doubao-seedance-2.0",
    "safety_identifier": os.environ["USER_IDENTIFIER"],
    "content": [{"type": "text", "text": "海边日出，镜头缓慢向前推进"}],
}
request = urllib.request.Request(
    "https://api.richbest.cn/api/v3/contents/generations/tasks",
    data=json.dumps(body).encode(),
    headers={"Authorization": "Bearer " + os.environ["API_KEY"],
             "Content-Type": "application/json",
             "Idempotency-Key": os.environ["REQUEST_ID"]},
)
try:
    with urllib.request.urlopen(request, timeout=1800) as response:
        print(json.load(response)["id"])
except urllib.error.HTTPError as exc:
    code = json.load(exc).get("error", {}).get("code")
    hints = {
        "safety_identifier_required": "请补充 safety_identifier 后手动提交",
        "safety_identifier_invalid": "请核对 safety_identifier 的字符和长度",
        "safety_identifier_rate_limited": "请保留原脱敏 ID 并暂停提交",
    }
    raise RuntimeError(hints.get(code, "请核对请求状态，避免重复提交")) from exc
```

### 选择参考素材

`content` 支持文本和模型允许的素材引用。可用素材类型、条目数量、分辨率和时长以 `/v1/models` 返回的能力为准。

| 素材类型 | `role` 取值 |
|---|---|
| 图片 | `first_frame`（首帧）、`last_frame`（末帧）或 `reference_image`（参考图） |
| 视频 | `reference_video` |
| 音频 | `reference_audio` |

- **国内 Seedance**　图片可使用 HTTP(S) URL、当前项目可访问的 `asset://` ID 或图片 Data URL。音视频须能安全测量时长，可使用公网 HTTPS 地址或本项目已登记的 `asset://` ID。音频也可使用音频 Data URL。
- **素材库中的音视频**　等待素材可用后，以正确类型和角色传入 `asset://<assetId>`。平台通过登记时的 HTTPS 地址测量时长，向模型提交原素材 ID。登记地址过期、不可访问、素材类型或归属不匹配时，生成请求会在提交前被拒绝。多渠道组仍须满足素材渠道归属要求。
- **阿里百炼和 MiniMax**　目前只接受 HTTP(S) 图片 URL。阿里 `wan3.0-video` 最多接受一张 `first_frame` 图片。

### 可选字段

- **画面与时长**　`duration`、`resolution`、`ratio`。
- **生成控制**　`generate_audio`、`draft`、`seed`、`camera_fixed`、`watermark`、`return_last_frame`。
- **任务与输出**　`service_tier`、`execution_expires_after`、`task_type`、`omni_reference_task_type`、`output_format`。请按型号选择支持的字段。

国内 Seedance 的 `capabilities.audio` 表示可传入参考音频。控制视频是否带声音，请查看 `/v1/models` 返回的 `capabilities.generateAudio`。该值为 `true` 时（含 `doubao-seedance-2.0-mini`），传 `"generate_audio": false` 生成无声视频，传 `true` 生成有声视频，省略时默认有声。未声明该能力的国内模型请省略此字段。

各模型支持的字段见[渠道与模型参数](#渠道与模型参数)。不支持或不属于兼容契约的字段会返回 `422`，不会直接转发。

### 保存任务 ID

创建成功只返回中转站任务 ID。

```json
{"id": "vid_0123456789abcdef"}
```

相同业务 Key 使用相同 `Idempotency-Key` 和相同请求体会复用同一任务；同一个键对应不同请求体时返回 `409 idempotency_key_conflict`。

提交后如果没有收到响应，按幂等与断线恢复找回任务 ID。服务重启时，已有上游任务 ID 的任务仍可查询。中断时未保存上游 ID 的任务会显示 `failed` 并提示核对提交结果。此时不能确认上游是否已受理，请勿重新生成。

## Seedance 2.6 与 2.5 Flash

国内两个型号使用相同的创建、查询和取消接口。请用业务 Key 查询 `GET /v1/models`，按返回的型号和能力选择参数。视频 URL 可能过期，成功后请及时保存。

| 公开模型 ID | `resolution` | 参考图片上限 | 参考视频上限 | 参考音频上限 |
|---|---|---|---|---|
| `doubao-seedance-2.6` | `720p`、`1080p`、`4k` | 30 张 | 10 个 | 10 段 |
| `doubao-seedance-2.5-flash` | `480p`、`720p` | 10 张 | 5 个 | 5 段 |

- 两款默认分辨率均为 `720p`。建议明确指定 `duration` 为 4～30 的整数秒。省略或传 `-1` 由模型决定时长。
- 可传 `generate_audio`、`watermark`、`return_last_frame`、`output_format`（`mp4` 或 `mov`）和 `execution_expires_after`。请省略 `frames`、`draft`、`draft_task`、`seed`、`camera_fixed`、`task_type` 和 `service_tier=flex`。
- 首帧或首尾帧生视频时，省略 `ratio` 或传 `adaptive`。首帧和尾帧各限一张，尾帧需要首帧，不能混用参考素材。参考模式可单独使用音频。
- 参考视频和参考音频每段至少 2 秒。所有参考视频合计最多 30 秒，所有参考音频另计，合计最多 30 秒。待编辑的目标视频须为 4～30 秒。请提供平台能安全读取并测量的素材，远程音视频建议使用公网 HTTPS 地址。
- 参考模式可在顶层设置 `omni_reference_task_type`。省略或传 `auto` 表示自动判断。`reference` 至少需要一个参考素材。`extend` 和 `edit` 至少需要一个 `reference_video`，且仅支持自适应比例。`edit` 还需省略 `duration` 或传 `-1`。模型仍会根据提示词核对任务意图。

## Seedance 2.5 Draft样片转成片

仅适用于国内火山渠道的 `doubao-seedance-2.5`；以 `/v1/models` 返回 `draft=true`、`draftToFinal=true` 为准。不新增渠道或模型别名，继续使用本页的创建和查询接口。海外 BytePlus、ModelTop、Vega 不支持此流程。

### 第一步：创建480p样片

普通 `resolution=480p` 并不是样片，必须显式传 `draft=true`，且明确指定 `resolution=480p`。

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: seedance-draft-001" \
  -d '{
    "model": "doubao-seedance-2.5",
    "safety_identifier": "userid-7f2a94bc51e8",
    "content": [{"type":"text","text":"一只纸船缓缓漂过池塘，镜头平稳推进"}],
    "duration": 4,
    "resolution": "480p",
    "draft": true
  }'
```

创建响应仅包含 `{"id":"vid_…"}`。保存这个本站 ID，使用创建时的同一枚业务 Key 查询至 `succeeded`，不另建任务来轮询：

```bash
export DRAFT_TASK_ID="替换为创建样片返回的vid_任务ID"
curl "$BASE_URL/api/v3/contents/generations/tasks/$DRAFT_TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

- **查询结果**　样片查询包含 `draft=true`、`draft_expires_at`（Unix 秒），成功后还会返回 `content.video_url`。
- **有效期**　从本站 `created_at` 起算 7 天，含排队和生成时间。本站按提交时间校验，不延长上游有效期。
- **成片条件**　只接受已成功且供应商确认的 480p 样片。状态未知、失败或取消的任务不能生成成片。

### 第二步：引用样片生成1080p成片

确认效果后，仍使用相同模型和 Key，传本站样片 ID。不要传上游任务 ID，也不要把样片当作 `video_url` 参考视频。

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: seedance-final-001" \
  -d "{
    \"model\": \"doubao-seedance-2.5\",
    \"safety_identifier\": \"userid-7f2a94bc51e8\",
    \"content\": [{\"type\":\"draft_task\",\"draft_task\":{\"id\":\"$DRAFT_TASK_ID\"}}],
    \"resolution\": \"1080p\"
  }"
```

成片返回新的本站任务 ID，使用相同查询接口查询这个新 ID。成片结果包含 `draft=false` 和 `draft_task_id`；后者是原本站样片 ID。成功结果直接返回供应商 HTTPS URL，有效期由供应商决定，请及时下载。

**成片参数**

- `content` 只能包含一个 `draft_task`，`resolution` 必须明确为 `1080p`，`draft` 须省略或为 `false`。
- 文本提示词和图片/视频/音频参考、时长、比例、种子、音频开关由上游复用，不得再次传入 `duration`、`ratio`、`seed`、`generate_audio`、`frames`、`camera_fixed`、`task_type`，即使值相同也不允许。
- 样片和成片是两次创建请求，使用不同的幂等键。企业按用户接入时，两次均传入同一抽卡师的 `safety_identifier`。省略字段并按 IP 自动补齐时，两次均按实际提交地址绑定。成片不会自动继承样片的标识。
- 可以重新指定 `watermark`、`return_last_frame`、`output_format`（`mp4`/`mov`）、`service_tier` 和 `execution_expires_after`，未指定时使用本次调用的上游默认值，不承诺继承样片。本站仍不开放 `callback_url` 和 `priority`。

**重试与渠道**

- 样片和成片使用不同的 `Idempotency-Key`；同一步不确定是否成功时，保持同一幂等键和原请求体重放，不能更换键反复付费提交。已创建成片的同键重放不会因其父样片随后过期而重复创建。
- 样片必须属于同一项目和业务 Key，使用同一渠道和真实模型。切换渠道后须恢复原绑定或重新做样片，禁用渠道后不能新建成片。沿用样片原凭证版本；原凭证失效时需人工核对，不自动切换供应商账号。

**计量规则**

- 样片和成片分别记录各次上游实报的 Token 和平台测得的输出视频秒数。普通 480p 与 Draft 480p 使用相同的平台计量规则。
- 成片的“有/无输入视频”条件取决于样片最初的参考素材，Draft 本身不额外算作参考视频。
- 媒体无法安全读取或计量时，平台保留成功结果并标记待核算，不按请求时长代替实际输出。

**常见错误**　下列本地校验失败时均不会创建供应商任务。

- `404 video_draft_not_found` 表示样片不存在或不属于当前业务 Key。
- `409 video_draft_not_ready` 或 `409 video_draft_unverified` 表示样片还未就绪或未经确认。
- `409 video_draft_route_changed` 表示样片原有渠道配置已改变。
- `410 video_draft_expired` 表示样片已过期。
- `422 video_draft_resolution_invalid`、`422 video_draft_reference_invalid`、`422 video_draft_parameter_conflict` 分别对应分辨率无效、样片引用无效和参数冲突。

## 渠道与模型参数

对外路径保持一致，但不同供应商实际支持的素材和参数不同。客户端应先调用 `/v1/models`，只使用当前项目实际返回的模型。

| 模型 | `content` | 支持的创建参数 | 当前默认值 |
|---|---|---|---|
| 国内 [Seedance 2.6 与 2.5 Flash](#seedance-26-与-25-flash) | 文本、图片、视频、音频 | [`safety_identifier`](#视频用户标识)、`duration`（4～30 或 -1）、`resolution`、`ratio`、`generate_audio`、`watermark`、`return_last_frame`、`service_tier=default`、`execution_expires_after`、`omni_reference_task_type`、`output_format`（mp4/mov） | 720p、智能时长 |
| 国内 Seedance 2.5 和 2.0 系列 | 文本及能力允许的图片、视频、音频 | [`safety_identifier`](#视频用户标识)、`duration`、`resolution`、`ratio`、`generate_audio`、`draft`、`seed`、`camera_fixed`、`watermark`、`return_last_frame`、`service_tier`、`execution_expires_after`、`task_type`，具体以模型能力为准 | 由对应 Seedance 模型决定 |
| `dreamina-seedance-2.5` | 文本、图片、视频、音频 | `duration`（4～30 或 -1）、`resolution`（480p/720p/1080p/4k）、`ratio`、`generate_audio`、`watermark`、`return_last_frame`、`service_tier=default`、`execution_expires_after`、`output_format`（mp4/mov） | 默认由上游决定；可省略时长 |
| `dreamina-seedance-2.0` | 文本、图片、视频；参考音频需搭配参考图或视频 | `duration`（4～15 或 -1）、`resolution`（480p/720p/1080p/4k）、`ratio`、`generate_audio`、`watermark`、`return_last_frame`、`output_format=mp4`、`service_tier=default`、`execution_expires_after` | 默认由上游决定 |
| `dreamina-seedance-2.0-fast`、`dreamina-seedance-2.0-mini` | 同海外 2.0 | 同海外 2.0，但分辨率仅 480p/720p，输出格式为 mp4 | 默认由上游决定 |
| `wan3.0-video` | 文本；最多一张 HTTP(S) 首帧图片，角色必须为 `first_frame` | `duration`、`resolution`、`ratio`、`generate_audio`、`watermark` | `resolution=1080P`、`ratio=adaptive`、`generate_audio=true`；服务端固定启用提示词扩写 |
| `minimax-h3` | 文本和 HTTP(S) 图片；总计不超过 20 项 | `duration`、`resolution`、`ratio`、`seed`、`watermark` | `resolution=768P`、`ratio=adaptive` |

公共字段不代表所有模型都支持。比如给 `wan3.0-video` 传 `seed`，或给 `minimax-h3` 传 `generate_audio`，会返回 `422 video_parameter_unsupported`，不会把未知参数直接传给供应商。

### BytePlus 海外视频

- **参数**　不接受 `seed`、`camera_fixed`、`frames`、`draft` 或 `service_tier=flex`。2.0 系列和 2.5 均支持 `return_last_frame`。
- **分辨率**　4k 仅适用于 2.5 与 2.0 基础版，不适用于 2.0 Fast/Mini。
- **全能参考**　2.5 最多接受 30 张图片、10 个视频、10 段音频。2.0 系列最多接受 9 张图片、3 个视频、3 段音频。
- **首末帧**　首末帧不能与全能参考混用。仅填写末帧而缺少首帧会返回 `422`。
- **素材地址**　国内素材库的 `asset://` ID 不能直接用于海外模型。请传海外服务可访问的 HTTP(S) 地址、合法的图片或音频 Data URL，或海外同一账号可用的素材 ID。

将示例中的 `model` 改为另外三款中的任一型号时，参数须符合对应模型的能力。

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: dreamina-order-001" \
  -d '{
    "model": "dreamina-seedance-2.5",
    "content": [{"type": "text", "text": "晨光下的海面，镜头缓慢推进"}],
    "duration": 5,
    "resolution": "720p",
    "ratio": "16:9",
    "generate_audio": true
  }'
```

### 阿里百炼示例

```bash
curl -X POST "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: wan-video-order-001" \
  -d '{
    "model": "wan3.0-video",
    "content": [
      {"type": "text", "text": "海边日出，镜头缓慢推进"},
      {
        "type": "image_url",
        "image_url": {"url": "https://example.com/first-frame.jpg"},
        "role": "first_frame"
      }
    ],
    "resolution": "1080P",
    "ratio": "16:9",
    "duration": 8,
    "generate_audio": false,
    "watermark": false
  }'
```

### MiniMax 示例

```bash
curl -X POST "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: minimax-video-order-001" \
  -d '{
    "model": "minimax-h3",
    "content": [
      {"type": "text", "text": "人物向镜头走来，电影感运镜"}
    ],
    "resolution": "768P",
    "ratio": "adaptive",
    "duration": 6,
    "seed": 12,
    "watermark": false
  }'
```

供应商参数转换在中转站内部完成。客户不能也不需要提交阿里的 `input` / `parameters`、MiniMax 的真实任务路径或任何供应商 API Key。

## 查询任务

`GET /api/v3/contents/generations/tasks/{taskId}`

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

成功任务示例：

```json
{
  "id": "vid_0123456789abcdef",
  "model": "doubao-seedance-2.0",
  "status": "succeeded",
  "created_at": 1788422400,
  "resolution": "720p",
  "ratio": "16:9",
  "duration": 5,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "completion_tokens": 1200,
    "total_tokens": 1200,
    "output_video_seconds": 5
  }
}
```

- **查询凭据**　所有渠道都使用星辰平台返回的任务 ID 和创建任务的同一枚业务 Key。同项目的另一枚 Key 也不能读取该任务。不要用本站 ID 直接访问供应商。
- **任务状态**　`queued` 和 `running` 表示排队中或运行中。`succeeded`、`failed` 和 `cancelled` 分别表示成功、失败和已取消。
- **保存结果**　成功后的 `content.video_url` 是供应商的 HTTPS URL，域名及签名参数可能可见。有效期由供应商决定，系统不会自动归档到 TOS，请及时下载到自己的媒体存储。
- **核对 Token**　从 `succeeded` 任务的 `usage` 读取上游实报值。Seedance 常见的 `completion_tokens` 表示输出 Token。其他模型也可能使用 `output_tokens`。即使输出与总量相等，缺失的输入仍记为未知，不能相减推算。重复查询同一任务只读取已保存的结果。
- **核对时长**　`output_video_seconds` 是平台实测的视频时长，可能含小数。时长待核算时，`platform_usage_status` 为 `pending`，仍可读取上游已报告的 Token。请按任务 ID 去重，不要因缺少某项用量而重发生成请求。

各渠道使用上述统一响应结构。客户端只需解析文档列出的字段，忽略供应商可能额外返回的字段。

## 取消任务

`DELETE /api/v3/contents/generations/tasks/{taskId}`

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

- **国内 Seedance 和海外 BytePlus**　平台通过原任务的固定渠道取消，凭证轮换不会改变渠道。取消成功返回 `204 No Content`。平台已确认取消后，重复取消仍返回 `204`，不会再次请求上游。任务仍在提交时返回 `409 idempotency_request_in_progress`，请稍后查询任务再取消。海外上游只允许取消排队中的任务，运行中的任务可能被拒绝取消。
- **阿里百炼和 MiniMax**　当前未开放经过本系统验证的取消适配。接口返回 `422 video_cancel_unsupported`，仍可能在上游执行的任务不会被标记为已取消。

## 参数与轮询注意事项

- `model` 和 `content` 必填；`content` 是内容数组，至少包含模型允许的文本或参考素材。
- 画幅只使用 `ratio`，不使用 `aspect_ratio`。首帧、末帧、全能参考的角色不能随意混用。
- `duration=-1` 只适用于声明支持智能时长的模型；最终时长、Token 以任务结果为准。
- Seedance 使用整数 `duration` 指定时长，当前型号不支持 `frames`。国内 2.0 系列不支持 `camera_fixed`。
- Seedance 的 `ratio` 仅允许 `16:9`、`4:3`、`1:1`、`3:4`、`9:16`、`21:9`、`adaptive`。`watermark`、`generate_audio`、`draft`、`camera_fixed`、`return_last_frame` 必须为布尔值，并且模型须支持相应能力；不能用字符串 `"false"` 代替 `false`。
- `execution_expires_after` 为 3600～259200 的整数秒，`service_tier` 为 `default` 或模型支持的 `flex`，`task_type` 为 `t2v` 或 `i2v`。`output_format` 只在模型的 `outputFormats` 声明支持时使用。
- 国内 Seedance 2.0 系列为 4～15 秒，2.5 为 4～30 秒。可选分辨率以 `/v1/models` 的 `resolutions` 为准。
- 创建成功只表示收到任务 ID。保存 `vid_*`，使用创建任务的同一业务 Key，每 5～10 秒查询一次，直到终态。
- 视频没有 `/v1/videos` 接口。查询与取消使用中转站 ID，不使用上游 ID。
- 海外视频 URL 有效期通常为 24 小时，上游任务记录一般只能查询最近 7 天；请及时保存结果。
- 创建返回未知结果时不要自动提交第二个任务；见幂等与断线恢复。

## 专项错误码

| 状态码 | 错误码 | 处理方式 |
| --- | --- | --- |
| `429` | `safety_identifier_rate_limited` | 国内视频上游明确对用户标识限流，请暂停该用户的提交并排查异常，保持原标识 |
| `422` | `video_input_required` / `video_content_invalid` | 视频请求缺少 `content` 或条目格式无效 |
| `422` | `video_content_limit` / `video_task_type_invalid` | 参考素材数量超限或任务类型无效，核对型号与参考模式 |
| `422` | `video_input_measurement_failed` | 无法安全读取或测量参考音视频，请检查媒体地址和格式 |
| `422` | `safety_identifier_required` | 未创建视频任务。请由服务端核对账号映射，在请求体顶层补充 `safety_identifier`。IP 白名单不能免除此要求 |
| `422` | `safety_identifier_invalid` | 请按照 `error.message` 核对用户标识的类型、长度、字符和敏感信息。修正后再提交，本次未创建视频任务 |
| `409` | `video_source_changed` | 视频预检期间来源配置已变更，本次未创建视频任务。请先核对访问设置和项目要求 |
| `422` | `video_parameter_unsupported` / `video_duration_invalid` / `video_resolution_invalid` | 当前视频模型不支持请求参数，请核对输出时长、参考音视频时长和分辨率 |
| `422` | `video_cancel_unsupported` | 当前视频供应商未开放经过验证的任务取消适配 |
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
| 400 | `invalid_video_dimensions` / `invalid_video_ratio` / `invalid_video_pixels` | 视频画面规格不符合要求 |
| 400 | `invalid_video_duration` / `invalid_video_fps` | 视频时长或帧率不符合要求 |
