# 火山方舟模型目录维护与验收记录

更新日期：2026-12-24

## 2026-12-25 国内 Seedream 5.5 与 5.0 Flash

| 别名 | 固定上游 ID | 真实验收 |
|---|---|---|
| `doubao-seedream-5.5` | `doubao-seedream-5-5-261028` | 1K 单张静物图成功 |
| `doubao-seedream-5.0-flash` | `doubao-seedream-5-0-flash-260915` | 1K 单张静物图成功 |

经授权在已有生产渠道直连 `POST /images/generations`，每款一次，无重试。两款都返回匹配 ID、1024×1024 图片、1 张用量，下载链接的文件头通过验证。海外 `dola-seedream-5-5-261028` 同次单独请求返回 403 AccessDenied，未加入目录。参考图、拆分和计费边界使用模拟测试。详见[官方接口](https://docs.volcengine.com/docs/ark/image-generation-api?lang=zh)与[官方价格](https://docs.volcengine.com/docs/ark/model-pricing?lang=zh)。

## 2026-12-24 国内 Seedance 2.6 Flash

公开别名 `doubao-seedance-2.6-flash`，默认上游 ID `doubao-seedance-2-6-flash-261215`，仅适用于国内方舟。项目须独立开通该型号并绑定兼容渠道，业务 Key 仍须具备视频权限。升级不复制已有 2.6 或 2.5 Flash 的渠道、权限、接入点或销售价。

经授权，从生产 API 容器只读选取一个已有 Seedance 绑定的渠道，直连方舟提交一次文生视频任务，按原任务 ID 查询至 `succeeded`。返回的任务和模型 ID 均匹配，720p、4 秒、关闭声音，结果含 HTTPS 地址，`completion_tokens` 与 `total_tokens` 均为 87,300。未重提，未下载或转存媒体，结果地址可能过期。未创建平台任务或账单。该次实测只覆盖此渠道与上述请求。

按[官方型号说明](https://console.volcengine.com/ark/region%3Acn-beijing/docs/seedance-2-5-and-2-6)和[创建任务接口](https://console.volcengine.com/ark/region%3Acn-beijing/docs/create-video-generation-task-api)配置 480p、720p（默认）、1080p，支持 4–30 秒及智能时长、首尾帧、全模态参考、编辑和延长。参考素材最多 10 张图片、5 个视频和 5 段音频。不开放 4K 或 Draft。其他参数边界使用 MockTransport 回归。

2026-12 起按[官方刊例价](https://console.volcengine.com/ark/region%3Acn-beijing/docs/model-pricing)记录供应商参考价。下表单位为人民币元 / 百万输出 Token。

| 分辨率 | 无视频输入 | 有视频输入 |
| --- | ---: | ---: |
| 480p | 31 | 19 |
| 720p | 28 | 17 |
| 1080p | 25 | 15 |

官方限时八折自北京时间 2026-12-22 21:00 开始，个人用户截至 2027-01-14 当日结束，企业用户截至 2027-01-31 当日结束。参考价不自动套用活动折扣，采购时按账号与合同核对。

## 国内 Seedance 自定义接入点

下表中的国内 Seedance 上游模型 ID 是默认目标。仅国内 `volcengine_ark` 渠道支持按公开模型别名指定自定义 Endpoint ID。接入点须在方舟绑定到目录中对应的型号和版本。渠道选择、限额、计费和客户可见模型仍按公开别名处理。任务记录固定提交时选中的渠道、凭证版本和实际提交的 `model`，渠道配置变化不会重定向历史任务。详见[渠道接入点设置](DEPLOYMENT.md#国内-seedance-渠道接入点)。

2026-12-22 经授权对一个自定义接入点直连验证一次，文生视频 480p、4 秒、关闭音频，查询返回 `doubao-seedance-2-0-mini-260615`、`succeeded`，用量 40,594 Token。仅验证该接入点。平台先前以默认 Model ID 发出的同型号请求被方舟拒绝访问，不能据接入点成功推断默认 Model ID 已获授权。平台映射、幂等、隔离和改配后的查询使用 MockTransport 验证。

## 2026-12-22 DeepSeek V4.1 Flash 两个标准版

按[方舟版本说明](https://console.volcengine.com/ark/region%3Acn-beijing/docs/deepseek-v4-1-flash)和[模型列表](https://console.volcengine.com/ark/region%3Acn-beijing/docs/model-list)核对两个标准版。仅带日期的公开 ID 固定版本，只能绑定国内方舟渠道。

| 标准版日期 | 公开 ID | 固定上游 ID | 真实验收 |
|---|---|---|---|
| 2026-10-17 | `deepseek-v4.1-flash-1017` | `deepseek-v4-1-flash-261017` | 12 月 18 日已通过同一上游版本的纯文本 Chat 验收，本次未重发 |
| 2026-12-14 | `deepseek-v4.1-flash-1214` | `deepseek-v4-1-flash-261214` | 12 月 22 日纯文本 Chat 返回 HTTP 200，模型 ID 和回答均匹配，输入 8、输出 1、合计 9 Token |

1214 经授权从生产 API 容器只读选取一个已绑定 1017 的有效方舟渠道，直连官方 Chat API 一次。使用非流式纯文本、`reasoning_effort=none` 和 `max_tokens=16`，关闭重试和重定向。未创建平台任务、用量或账单，未部署。真实验收仅覆盖对应渠道的该种请求。Chat、Responses、SSE 和图片理解沿用已接入的协议范围，其余组合使用本地模拟验证。

原 `deepseek-v4.1-flash` 保留为兼容 ID。它在方舟继续指向 1017，在 DeepSeek 直连和 TokenHub 沿用各自不带日期的 ID。[DeepSeek 更新公告](https://api-docs.deepseek.com/zh-cn/news/news261214/)说明直连服务已更新到 1214，不能将兼容 ID 统一视作固定版本。新旧 ID 的授权、限流、价格和用量相互独立，不自动复制。版本定义位于 `backend/app/deepseek_flash.py`。

## 2026-12-22 国内 Seedance 2.6 与 2.5 Flash

经授权，在同一个已有 Seedance 绑定的国内方舟渠道上，分别直连上游创建 1 次纯文本视频，按原任务 ID 查询至成功。均为 4 秒、16:9、24 fps、关闭声音、无参考素材。两次查询返回的模型与任务 ID 均匹配，均返回 HTTPS 结果地址。未重提，未创建平台任务或本地账单。

| 公开别名 | 固定上游 ID | 实测分辨率 | 终态 | completion_tokens / total_tokens |
|---|---|---|---|---|
| `doubao-seedance-2.6` | `doubao-seedance-2-6-261215` | 720p | succeeded | 87300 / 87300 |
| `doubao-seedance-2.5-flash` | `doubao-seedance-2-5-flash-261115` | 480p | succeeded | 38830 / 38830 |

真实验收仅覆盖上述模式和该渠道。分辨率、参考素材上限、智能时长与编辑模式按[官方型号说明](https://console.volcengine.com/ark/region%3Acn-beijing/docs/seedance-2-5-and-2-6)及[任务接口](https://console.volcengine.com/ark/region%3Acn-beijing/docs/create-video-generation-task-api)配置，参数边界由 MockTransport 覆盖。两款不继承 2.5 的 Draft 能力。

按[官方刊例价](https://docs.volcengine.com/docs/ark/model-pricing?lang=zh)写入 2026-12 起的供应商参考价，单位为人民币元 / 百万输出 Token。依次列出无视频输入和有视频输入的单价。2.6 的 720p 为 70 / 42，1080p 为 77 / 46，4k 为 31 / 19。2.5 Flash 的 480p 与 720p 均为 46 / 28。升级不会分配项目权限、绑定渠道或设置客户销售价。

## 2026-12-18 国内方舟版本核对

本次核对覆盖原目录的 25 个国内方舟型号。按[第十批下线公告](https://docs.volcengine.com/docs/ark/model-deprecation-notice?lang=zh)和[当前模型列表](https://docs.volcengine.com/docs/ark/model-list?lang=zh)核对版本，并从同一生产容器通过一个已授权渠道按型号手动验证。验证直接请求方舟，不创建平台任务和本地计费记录。结果只说明当次账号、版本和请求模式的情况，不代表已发布或已为其他项目开通。

### 同型号更新

| 客户别名 | 已下线版本 | 本次固定上游 ID | 真实验证 |
|---|---|---|---|
| `doubao-seedream-4.0` | `doubao-seedream-4-0-250828` | `doubao-seedream-4-0-260415` | 单张文生图成功，返回图片地址及用量 |
| `doubao-seed-2.0-mini` | `doubao-seed-2-0-mini-260215` | `doubao-seed-2-0-mini-260428` | Chat 返回文本和用量 |

Seedream 4.0 的两个官方版本写法为 `260415` 和 `20260415`，代码固定使用实测请求中的短写。首次直连验证的响应模型字段未与请求值完全匹配，未留存原值。按[图片生成教程](https://console.volcengine.com/ark/region%3Acn-beijing/docs/image-generation-tutorial)校验 4.0 参考图最多 14 张，参考图与生成图总计最多 15 张。单张 Data URL 仍限 10 MiB。多图边界使用 MockTransport 覆盖。Seed 2.0 Mini 的新版属于[长期支持版本](https://docs.volcengine.com/docs/ark/lts-mechanism?lang=zh)。

### 其余现行型号的实测结果

| 客户别名 | 上游 ID | 实测模式与结果 |
|---|---|---|
| `doubao-seedream-5.0-pro` | `doubao-seedream-5-0-pro-260628` | 1K 单张文生图成功 |
| `doubao-seedance-2.5` | `doubao-seedance-2-5-260628` | 480p、4 秒，成功 |
| `doubao-seedance-2.0` | `doubao-seedance-2-0-260128` | 480p、4 秒，成功 |
| `doubao-seedance-2.0-fast` | `doubao-seedance-2-0-fast-260128` | 480p、4 秒，成功 |
| `doubao-seedance-2.0-mini` | `doubao-seedance-2-0-mini-260615` | 480p、4 秒，成功 |
| `doubao-embedding-vision` | `doubao-embedding-vision-251215` | 文本向量成功，2048 维 |
| `doubao-seed-translation` | `doubao-seed-translation-250915` | Responses 同步中译英成功 |
| `doubao-seed-2.1-pro` | `doubao-seed-2-1-pro-260628` | Chat 成功 |
| `doubao-seed-2.1-turbo` | `doubao-seed-2-1-turbo-260628` | Chat 成功 |
| `doubao-seed-2.0-lite` | `doubao-seed-2-0-lite-260428` | Chat 成功 |
| `doubao-seed-character` | `doubao-seed-character-260628` | Chat 成功 |
| `coze-2.2-turbo` | `coze-2-2-turbo-261215` | Chat 成功 |
| `deepseek-v4-pro` | `deepseek-v4-pro-ga-260813` | Chat 成功 |
| `deepseek-v4.1-flash` | `deepseek-v4-1-flash-261017` | Chat 成功 |
| `glm-5.2` | `glm-5-2-260617` | Chat 成功 |
| `doubao-seed-2.0-pro` | `doubao-seed-2-0-pro-260215` | 404，InvalidEndpointOrModel.NotFound，当前渠道无法访问 |
| `doubao-seed-evolving` | `doubao-seed-evolving` | 404，ModelNotOpen，当前账号未开通 |

合计 17 个成功，2 个受限。四个视频均已查询到 `succeeded`，结果含 HTTPS 地址、时长和用量。媒体未下载或转存，供应商地址可能过期。除翻译外的文本请求只验证了非流式纯文本 Chat。没有据此推断 SSE、视觉输入、其他渠道或多个协议均可用。

两个受限型号均有历史用量，未全局移除。当前渠道开通并重新验证前不要绑定它们。Seed 2.0 Pro 的服务下线时间单独延期至 2027-01-22 14:00（北京时间），届时需再次核对。Seed Evolving 需要在对应方舟账号开通模型并检查 Key 的资源授权。

### 已关停且无同型号后继版本

以下型号于 2026-11-24 14:00（北京时间）停止服务。旧 ID 即使还在供应商枚举列表里出现，也不再发起新推理。

| 退出目录的别名 | 旧上游 ID | 官方建议评估的现有别名 |
|---|---|---|
| `doubao-seedream-4.5` | `doubao-seedream-4-5-251128` | `doubao-seedream-5.0-pro` |
| `doubao-seedream-5.0` | `doubao-seedream-5-0-260128` | `doubao-seedream-5.0-pro` |
| `doubao-seedream-5.0-lite` | `doubao-seedream-5-0-lite-260128` | `doubao-seedream-5.0-pro` |
| `doubao-seedance-1.0-pro` | `doubao-seedance-1-0-pro-250528` | `doubao-seedance-2.0-mini` |
| `doubao-seedance-1.0-pro-fast` | `doubao-seedance-1-0-pro-fast-251015` | `doubao-seedance-2.0-mini` |
| `doubao-seed-2.0-code` | `doubao-seed-2-0-code-preview-260215` | `doubao-seed-evolving`（本次渠道未开通） |

迁移时不自动新增模型权限、不复制销售价、不改写历史任务或账单。替代型号需要独立授权并核对销售价。5.0 Pro 每次只生成一张图，需要组图时可评估 4.0。视频替代型号使用时长参数，不能原样沿用旧版的帧数或固定镜头控制项。详见[升级与回滚](DEPLOYMENT.md#6-数据库升级和回滚准备)。

## Coze 2.2 Turbo

从现有生产版本恢复的 `coze-2.2-turbo` 固定映射至方舟 `coze-2-2-turbo-261215`。支持 Chat、Responses、流式、文本和图片输入，拒绝音视频输入。使用已有方舟渠道权限，不自动开通项目。生产代码和费率来自恢复分支 `805ea59`，本次只验证纯文本 Chat。如需进一步验证其余能力，须获明确费用授权后再手动运行 `backend/scripts/verify_coze.py` 核验真实渠道。

本文档供项目维护人员使用，记录方舟模型进入 Star Proxy 内置目录的判定标准、固定映射和验收方法。模型厂商与渠道接入类型独立：例如方舟渠道可提供已验证的智谱和 DeepSeek 模型；项目模型可配置多个渠道，新请求先筛选可用且能力兼容的渠道，再按相对权重随机分配。客户可见的实时模型清单始终以业务 Key 请求 `GET /v1/models` 的结果为准，完整调用契约以 [CLIENT_API.md](CLIENT_API.md) 为准。

## 国内 Seedance 2.0 Mini 输出声音

`doubao-seedance-2.0-mini` 对应 `doubao-seedance-2-0-mini-260615`。按方舟[创建视频生成任务 API](https://docs.volcengine.com/docs/ark/create-video-generation-task-api?lang=zh)，目录中的 `audio` 表示允许参考音频输入，`generateAudio` 表示可控制输出声音。创建任务时，`generate_audio` 传布尔值 `false` 生成无声视频，传 `true` 生成有声视频。省略时平台不补写该字段，沿用上游默认值。

已有项目随目录初始化刷新能力，无需重建渠道或业务 Key。输出声音开关的专项测试使用 MockTransport 核对请求体、重试幂等、用户标识及重复初始化后的模型列表。12 月 18 日的单次视频验收未覆盖声音开关的所有组合。

## 国内视频用户标识

所有模型调用均须提供终端用户脱敏 ID，IP 白名单不能替代此字段。上游不接收原始 IP 或出口编号。`tests/test_video_ip_attribution.py` 通过模拟请求验证白名单、可信代理、IPv4 与 IPv6、出口归属、重试和限流追溯。

按[创建视频生成任务 API](https://docs.volcengine.com/docs/ark/create-video-generation-task-api?lang=zh)，`safety_identifier` 标记固定的终端用户，最多 64 个字符。本站所有 `volcengine_ark` 视频创建请求，包括普通视频、Draft 样片和成片，均在请求体顶层注入 64 位十六进制摘要。缺失时返回 422。不改变模型别名、真实模型、凭证选择或计量方式，海外 BytePlus 及其他渠道不携带此字段。

用户标识的请求体、重试、错误处理及渠道隔离使用本地 MockTransport 验证。上游实际限流范围由其风控决定。

## 国内 Seedance 2.5 Draft 本地适配

2026-10-23 为现有 `doubao-seedance-2.5`（固定 `doubao-seedance-2-5-260628`）增加 `draft` / `draftToFinal` 能力，不新增模型或渠道。`draft=true` 必须明确480p，成片引用本站 `content.draft_task.id`、明确1080p，不能再次传提示词、参考素材、duration、ratio、seed等继承字段。源任务必须由同一Key在相同项目、渠道、真实模型下创建，成功且供应商确认样片，并在本站创建时间起7天内；凭证固定源版本，当前禁用/切换渠道不能绕过。

任务关联、模式和输入视频计费条件保存在现有任务JSON字段，无需新增表或环境变量；查询只返回本站父任务ID，不暴露上游ID。两次任务各按真实输出Token及480p/1080p价格结算，成片继承原输入视频条件，不把Draft本身当参考视频。价目金额保持管理员已有配置，不新增营销折扣。

此适配仅本地开发并使用MockTransport验证参数、权限、幂等、升级、用量与日志，不代表真实付费验收或生产上线；BytePlus、ModelTop与Vega仍不开放该Draft流程。官方依据：[Seedance 2.5](https://docs.volcengine.com/docs/ark/seedance-2-5?lang=zh)、[创建视频任务](https://docs.volcengine.com/docs/ark/create-video-generation-task-api?lang=zh)。

## 海外 BytePlus 接入范围

第三方 ModelTop 渠道保留标准公开模型名，不增加渠道前缀；实际选中的渠道决定上游，模型发现展示可用渠道的共同能力，销售价按模型统一设置。它不能作为国内方舟或BytePlus已验证模型的替代记录；凭证、上游ID和验收状态独立维护，见 [MODELTOP_RELAY.md](MODELTOP_RELAY.md)。已完成用户授权的本地11/11最小参数付费验收；生产发布状态见该文档，不把本地配置或结果视为生产授权。

海外渠道使用独立供应商 `byteplus_modelark`、`dreamina-seedance-*` 与 `dola-seedream-*` 别名；本地实现仅加入用户指定的 4 款视频和 3 款图片模型，未扩展海外文本、语音或向量目录。固定映射和测试状态见 [BYTEPLUS_MODELARK.md](BYTEPLUS_MODELARK.md)。它们使用独立 BytePlus 区域 Key，不能与国内方舟渠道交叉绑定。

截至 2026-10-14，7 个海外模型已用 `test_hb` 项目在本地完成真实付费验收：每个模型各 1 次成功调用，视频持续查询到 `succeeded`，结果链接范围读取返回 `206`；同时把官方美元公示价按冻结汇率折算为人民币写入全局价目（生效账期 `2026-10`），并于同日部署到生产环境，部署与核对明细见 [BYTEPLUS_MODELARK.md](BYTEPLUS_MODELARK.md) 的“生产部署记录”。未覆盖的验收项、价目来源和官方遗留档位见同一文档。生产环境仍需先录入 BytePlus 渠道凭证并为项目开通后才能调用；目录存在不代表账号授权，也不代表全部参考素材组合已验证。

## 其他能力与接入约定

| 对外别名 | 固定上游模型 ID | 支持接口 | 响应方式 |
|---|---|---|---|
| `deepseek-v4.1-flash-1017`、兼容 ID `deepseek-v4.1-flash` 在方舟的路由 | `deepseek-v4-1-flash-261017` | `/v1/chat/completions`、`/v1/responses` | JSON、SSE、图片输入（仅实测方舟纯文本 Chat） |
| `deepseek-v4.1-flash-1214` | `deepseek-v4-1-flash-261214` | `/v1/chat/completions`、`/v1/responses` | JSON、SSE、图片输入（仅实测方舟纯文本 Chat） |
| `deepseek-v4-pro` | `deepseek-v4-pro-ga-260813` | `/v1/chat/completions`、`/v1/responses` | JSON、SSE |
| `doubao-seed-evolving` | `doubao-seed-evolving` | `/v1/chat/completions`、`/v1/responses` | JSON、SSE |
| `doubao-seed-character` | `doubao-seed-character-260628` | `/v1/chat/completions`、`/v1/responses` | JSON、SSE |
| `doubao-seed-translation` | `doubao-seed-translation-250915` | `/v1/responses` | 同步 JSON |
| `doubao-embedding-vision` | `doubao-embedding-vision-251215` | `/v1/embeddings`、`/v1/embeddings/multimodal` | 同步 JSON |
| `doubao-seed-tts-2.0` | `seed-tts-2.0` | `/v1/audio/speech` | 音频二进制 |
| `doubao-seedasr-2.0` | `volc.seedasr.auc` | `/v1/audio/transcriptions` | 异步任务 |
| `doubao-seed-audio-1.5` | `doubao-seed-audio-1-5-261128` | `/v1/audio/generations` | 国内方舟，同步 JSON |
| `doubao-seed-audio-1.0` | `seed-audio-1.0` | `/v1/audio/generations` | 同步 JSON |

方舟的固定映射由 `backend/app/database.py` 汇总。管理员只为项目选择供应商渠道并启用模型，客户和管理员都不能在请求中改写上游模型 ID。

向量模型复用项目的火山方舟渠道。后三个语音模型属于豆包语音产品线，必须创建独立的 `volcengine_speech` 渠道并填写语音技术控制台新建的 API Key；方舟 Key 与语音 Key 不可混用。语音渠道没有免费的鉴权探测接口，控制台“测试”只提示需要真实模型调用，不会为了探测凭证自动产生费用。

## 对外别名命名规范与 5.5 迁移

Star Proxy 对外模型别名是稳定的客户接口契约，不等同于火山方舟带日期的上游模型 ID。豆包产品线统一保留 `doubao-` 前缀：

| 旧别名（停止接受） | 标准别名 |
|---|---|
| `seedance-2.0` | `doubao-seedance-2.0` |
| `seedance-2.0-fast` | `doubao-seedance-2.0-fast` |
| `seedance-2.5` | `doubao-seedance-2.5` |

2026-12-25 使用国内方舟渠道对 Seed Audio 1.5 进行一次真实雨声音效验收，返回单轨 WAV、模型 ID 匹配、`usage.duration_ms=5000`，已验证 RIFF/WAVE 文件头。视频参考、分轨和翻配只做模拟测试。供应商总时长与平台各轨实测时长独立记录。四类参考价见 [官方计价说明](https://docs.volcengine.com/docs/doubao-voice/billing-instructions?lang=zh)。

Seedream 4.0、Seedream 5.0 Pro 与 Seedance 2.0 Mini 采用相同规则。公开别名统一采用产品品牌前缀，例如 `doubao-seed-audio-1.0`；真实供应商模型 ID 仍由目录固定映射。

以下规则只适用于仍在目录中的型号。已关停型号按上文下线规则处理。平台不提供旧请求别名兼容层：客户端必须先通过 `GET /v1/models` 获取可用模型，并将静态配置更新为标准别名；继续传旧别名会返回 `model_not_allowed`。服务启动时只对已有数据库引用执行一次原子迁移，覆盖项目模型绑定、API Key 模型权限、推理任务、用量、费率与账单记录，避免历史数据和权限断裂。上游固定 ID 继续由中转站维护，客户不得直接传入或依赖它。

## 2026-09-04 验收记录

使用本地 `test_hb` 项目及其业务 Key 从客户视角发起真实请求，文本模型新增项均返回 HTTP 200。真实用量合计 307 Tokens，供应商请求 ID 和分项用量保存在本地 `inference_usage` 中；文档、测试输出和 Git 变更均不保存业务 Key 或供应商凭证明文。向量和语音模型需使用对应产品渠道另行验收，自动测试不会产生真实调用费用。

翻译模型必须使用 Responses 结构化输入：

```json
{
  "model": "doubao-seed-translation",
  "input": [
    {
      "role": "user",
      "content": [
        {
          "type": "input_text",
          "text": "你好",
          "translation_options": {
            "source_language": "zh",
            "target_language": "en"
          }
        }
      ]
    }
  ]
}
```

该模型不支持 Chat Completions 和 SSE。服务端会在请求上游前返回明确的 `422 model_operation_unsupported`，客户工具则自动切换到非流式 Responses 请求。

## 模型进入目录的条件

新增模型必须同时满足：

1. 官方模型列表仍处于可调用状态，并取得完整、稳定的上游模型 ID；
2. 当前项目渠道能够访问该模型；
3. 使用供应商官方请求结构完成至少一次真实端到端调用；
4. 明确验证支持的接口、流式能力、多模态输入和用量字段；
5. 使用 MockTransport 补齐 URL、请求头、请求体、响应和错误转换测试；
6. 更新 `BUILTIN_MODEL_CATALOG`、客户接口文档、图标映射及必要的客户工具表单；
7. 运行后端测试、客户工具 lint、TypeScript 检查和生产构建；
8. 扫描工作树，确认业务 Key、供应商凭证和管理员密码没有进入 Git。

仅出现在供应商模型枚举中，不代表能够通过当前中转接口调用。未经端到端验证的候选模型不得作为禁用占位保留在内置目录中。

## 下线与删除规则

确认不可调用且没有任务、用量或账单历史的模型，应删除项目绑定、Key 权限、价目和模型目录记录，不在控制台或 `/v1/models` 中保留隐藏占位。

若模型已有成功用量、异步任务或冻结账单，必须先保留历史对账数据并制定迁移方案，不能为了清理目录破坏既有账单。公开客户文档只维护当前支持清单，不展示内部候选或下架模型列表。

真实供应商验证会产生费用，只能在用户明确授权后手动执行；自动测试不得连接真实方舟服务。
