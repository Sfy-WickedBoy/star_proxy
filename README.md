# Star Proxy · 星辰模型开放平台

Star Proxy 将多家供应商的文本、图片、向量和音频接口接入同一套网关。开发者可以先比较模型价格与能力，再用一把业务 Key 调用项目已开通的模型。运营团队在控制台管理渠道、额度、用量和账单，供应商凭证只保存在服务端。

[本地试用](#快速开始) · [界面预览](#界面预览) · [核心能力](#核心能力) · [客户接入](#客户接入) · [系统架构](#系统架构) · [本地开发](#本地开发) · [安全与运维](#安全与运维) · [生产部署](#生产部署) · [文档导航](#文档导航)

| 我想做什么 | 从哪里开始 |
|---|---|
| 选模型、比价格和能力 | 游客打开 `/workspace/models/`，勾选 2–3 个模型并排比较。`/workspace/docs/` 提供公开接入文档。 |
| 申请 Key 和试用额度 | 在 [工作台](toc-portal/README.md) 的「API Keys」提交申请。企业首次接入可直接使用负责人邮箱。普通管理员在[开通申请](#开通申请)审核。 |
| 给企业项目开通模型 | 管理员按[企业接入流程](#接入第一个企业客户)创建项目、配置渠道、签发 Key，交付前可预览客户能看到的模型。 |
| 企业登录和对账 | 负责人用获授权的邮箱登录[企业工作台](#企业工作台)，查看项目用量和账单，并在创作空间使用已授权的业务 Key。 |
| 已有 Key，准备接入 | 先[查询权限与单价](#查询权限与单价)，再用 SDK 或[客户工具](user-portal/README.md)调用模型。 |

> **模型广场展示平台目录。** 使用业务 Key 请求 `GET /v1/models` 可确认所属项目的可用模型和能力。`GET /v1/pricing` 返回所属项目的价目。

## 界面预览

以下截图来自本地构建，账号、项目、价格和用量均为模拟数据。点击图片查看原图，更多页面见[完整截图库](docs/screenshots/README.md)。

### 选模型与接入

在模型广场切换卡片或列表，按类型、厂商、能力和定价状态筛选。用空格分隔多个关键词，添加对比后可以继续切换筛选条件。打开模型详情可查看分档价格、单次请求限制和代码示例。

[![模型广场中的厂商、能力、价格筛选和模型卡片](docs/screenshots/workspace-models.jpg)](docs/screenshots/workspace-models.jpg)

| 比较模型 | 快速接入 |
|---|---|
| [![三款文本模型的单价、能力和单次限制对比](docs/screenshots/model-comparison.jpg)](docs/screenshots/model-comparison.jpg) | [![按模型选择接口并复制 Python、cURL（Bash）或 PowerShell 示例](docs/screenshots/workspace-quickstart.jpg)](docs/screenshots/workspace-quickstart.jpg) |
| 对照输入和输出的计价单位，点模型名称查看详情。 | 复制 Python、cURL（Bash）或 PowerShell 示例，示例保留密钥占位符。图片示例自动生成并显示幂等键，Bash 生成示例需要 OpenSSL。重试时保留原键和请求体，避免整段重跑。 |

在[个人 API Keys](docs/screenshots/workspace-keys.jpg) 中可设置来源 IP 和到期时间、轮换或停用密钥。从 Key 列表或模型详情打开[额度与用量](docs/screenshots/workspace-usage.jpg)，可按日期、Key 和模型筛选，再用请求 ID 或任务 ID 搜索当前返回的记录。

### 运营控制台

| 概览 | 项目模型 |
|---|---|
| [![业务累计统计和最近请求](docs/screenshots/overview.jpg)](docs/screenshots/overview.jpg) | [![项目模型按厂商、类型和启用状态筛选](docs/screenshots/project-models.jpg)](docs/screenshots/project-models.jpg) |
| 从最近请求中的 Key 名称直接进入[调用日志](docs/screenshots/call-logs.jpg)。 | 点击模型查看能力、价格和接入示例，选择兼容渠道后「保存并启用」。 |

| 客户视角预览 | 风险告警 |
|---|---|
| [![按项目内有效 Key 核对客户可用模型](docs/screenshots/customer-preview.jpg)](docs/screenshots/customer-preview.jpg) | [![密钥使用监测与异常共用告警](docs/screenshots/key-risks.jpg)](docs/screenshots/key-risks.jpg) |
| 按项目预览已开通的模型，无需先签发 Key，预览不会发起推理。 | 查看命中请求、密钥版本和来源网段，核对授权后再处置。 |

[模型价格](docs/screenshots/model-prices.jpg) · [模型限流](docs/screenshots/model-rate-limits.jpg) · [项目与 Key 额度](docs/screenshots/quotas.jpg) · [月度账单](docs/screenshots/billing.jpg) · [ToC 额度](docs/screenshots/toc-wallet.jpg) · [超级管理员](docs/screenshots/README.md#超级管理员)

<details>
<summary>查看超级管理员的渠道与价目设置</summary>

| 供应商渠道 | 全局模型价目 |
|---|---|
| [![选择项目后设置渠道容量、测试或轮换凭证](docs/screenshots/provider-channels.jpg)](docs/screenshots/provider-channels.jpg) | [![按生效月份维护模型销售单价](docs/screenshots/global-rates.jpg)](docs/screenshots/global-rates.jpg) |

更多页面见[安全管理](docs/screenshots/admin-security.jpg)、[管理员账号](docs/screenshots/admin-users.jpg)、[磁盘与邮件](docs/screenshots/disk-email.jpg)、[备份与恢复](docs/screenshots/backups.jpg)和[安全审计](docs/screenshots/admin-audits.jpg)。

</details>

### 客户工具与开发文档

| 模型测试 | API 接入说明 |
|---|---|
| [![本机模拟 Chat 的响应、Token 用量和请求 ID](docs/screenshots/model-test.jpg)](docs/screenshots/model-test.jpg) | [![控制台内嵌的 API 文档与快速开始](docs/screenshots/api-docs.jpg)](docs/screenshots/api-docs.jpg) |
| 本机 `/lab/` 使用模拟 Chat。独立部署的客户工具点击「发送真实测试」会产生实际用量。 | 可搜索模型和接口，随滚动定位当前章节，也可独立打开或下载 HTML。 |

从官网或工作台点击「创作空间」进入 `/workspace/studio/`。选择「素材库」或「模型测试」后，已登录的用户可直接选择业务 Key。个人自建和企业授权的业务 Key 在同一列表，按名称、来源、项目及脱敏前缀区分。当前标签页记住选择，切换工具或刷新后继续查询原任务。未登录时可以登录工作台，也可手动验证业务 Key。提交生成或真实测试会消耗所选 Key 对应的额度。

[项目素材库](docs/screenshots/studio-assets.jpg)支持从本地上传或用公网 URL 登记。可用的参考类型和数量取决于模型及账户权限。

## 核心能力

| 模块 | 使用方式 |
|---|---|
| 项目与密钥 | 每个火山资源项目可绑定一个专属 IAM 用户。同名项目按主账号隔离。项目下多把业务 Key 共享模型权限，可分别设置访问策略、子额度和速率。个人账户通过独立会话管理自己的 Key。 |
| 多供应商路由 | 支持火山方舟、DeepSeek、BytePlus ModelArk、豆包语音、MaxModel、阿里百炼、MiniMax、ModelTop、腾讯云 TokenHub 等渠道。按模型能力、渠道健康与可用容量选路。 |
| 模型价格 | 普通管理员可按账期、厂商、类型、定价状态、名称或 ID 筛选完整目录。默认展示前 20 个匹配项，底部「展开全部」可查看余下结果。 |
| 额度与用量 | 可选常用档位或自定义数值。项目可选「不限额」，Key 可选「继承项目」。Key 子额度不能超过项目上限。查询 RPM 超量告警，写入 RPM 和文本与向量 TPM 超限返回 429。另可在「模型限流 → 调整 → 分钟限额」设置项目共享模型与单 Key 模型的 RPM 和 TPM，留空不限。 |
| 请求排查 | 按 Key 查看最近 24 小时的放行、本地拒绝和上游 429。调用日志可按路径、请求 ID、IP、模型、结果和时间筛选。CSV 导出该 Key 近 30 天的全部日志。 |
| 计费与结算 | 企业项目支持月结、调整、确认、支付登记、CSV 与打印。个人账户在请求前预占额度，成功后按用量结算，结果不明时保留预占等待核对。 |
| 安全与运维 | 超级管理员维护 TOTP、管理员账号、渠道凭证、全局价目、磁盘告警、备份与审计。普通管理员负责日常项目运营、风险复核和个人额度发放。 |

只读价目按全平台近 7 天成功的模型请求次数降序排列，排除任务轮询和上游重试。次数相同时，所选账期已定价的模型优先，明确设置为零元也算已定价。

### 渠道与任务

模型厂商和渠道接入类型分别展示。普通管理员在「项目模型」中按「可启用」或「缺少渠道」筛选。只有一个可用渠道时，首次启用会预选它，多个候选渠道需要手动选择。选择「仅保存配置」可先保存渠道组，准备好后再启用。

- **请求分配**　一个项目模型可绑定多个兼容渠道。手动模式按相对权重随机分配请求。自动模式以手动权重为基准，参考最近 60 分钟的成功率和响应耗时调整，系数范围为 0.5–2 倍。样本不足时沿用手动权重。详见[项目模型渠道组](backend/ADMIN_MODEL_CHANNELS.md)。
- **故障切换**　默认连续 3 次渠道故障后冷却 60 秒，再由一个业务请求试探恢复。供应商凭证被拒绝（HTTP 401）计入故障。只有能确认上游尚未受理的连接故障才会自动切换。读取或写入超时、HTTP 401/429/5xx、已输出内容的流式请求都不会因此重复发送。
- **共享容量**　超级管理员可以为每个渠道设置跨模型和同项目 Key 共享的 QPS 与最大并发。所有健康兼容渠道满载时，网关返回 `429 provider_channel_capacity_limited` 和 `Retry-After`。详见[渠道容量管理](backend/ADMIN_PROVIDER_CHANNELS.md)。
- **凭证与异步任务**　服务端用独立主密钥加密凭证，客户不能覆盖项目、供应商、渠道、Base URL 或真实上游模型 ID。异步任务固定提交时的渠道、凭证版本和模型，凭证轮换后仍可查询旧任务。
- **方舟模型版本**　服务启动时刷新固定模型映射。升级前请核对[方舟模型目录与迁移记录](backend/VOLCENGINE_MODEL_CATALOG.md)，特别是已停止服务的模型、替代型号的渠道权限和销售价。查询模型列表不验证上游推理权限。
- `doubao-seedance-2.6-flash` 与 `doubao-seedance-2.6` 分别授权。Flash 支持 480p、720p、1080p，时长 4–30 秒。使用默认模型 ID 时无需填写接入点。详见[方舟目录与验收记录](backend/VOLCENGINE_MODEL_CATALOG.md)。
- **DeepSeek V4.1 Flash**　在客户开通单或模型广场搜索 `1017`、`1214` 或完整日期。两个标准版分别使用 `deepseek-v4.1-flash-1017` 和 `deepseek-v4.1-flash-1214`，可单独开通或同时开通。旧单中的 `deepseek-v4.1-flash` 保留原渠道与价格。导入旧单时如需固定版本，请取消勾选兼容 ID，再选择对应版本。
- **媒体结果**　新生成的图片和音频直接返回供应商 HTTPS URL，链接可能含签名参数并会过期，请及时保存。系统不会自动转存到 TOS。

### 素材与计费

素材按真实内容校验。本地文件先上传到 TOS，再用 `uploadId` 登记。服务端核对项目、Key、URL、类型和消费状态。公网 URL 也可直接登记。拿到 `assetId` 后轮询至 `Active` 再用于生成，使用 `asset://` 前请确认渠道支持。

模型接口的 `usage` 和语音合成响应头只返回本次上游实报的 Token。输入、输出和总量可分别缺省，明确的零值会保留。平台单独记录图片数、媒体时长和字符数。详见[客户用量字段](backend/CLIENT_API.md#平台用量)。

企业项目默认关闭月结。用量和调用记录始终可查。月结优先使用模型当期的人工售价，明确的零元有效。未设置售价时，按适用的上游官方原价计算折前金额，再应用项目结算比例。两种价格都缺失、旧价冲突或缺少真实用量时，保留调用并标为待核算，金额留空。下一次归集或重算会更新草稿，已确认及已支付账单保持冻结。切换到独立平台计量后使用平台价目。个人钱包仍需显式配置售价。

只归集成功调用的真实用量。缺少用量或有效单价时保留待核算状态。金额采用整数微元和十进制运算。确认后的账单明细冻结，迟到用量进入下一开放账期。支付登记只记录结算状态，发票和收款另行处理。详见[账单接口](backend/ADMIN_BILLING_API.md)。

## 系统架构

| 入口 | 身份与权限 | 代码 |
|---|---|---|
| 公开首页、模型广场、接入文档 | 游客可访问 `/`、`/workspace/models/` 和 `/workspace/docs/`，目录来自 `/api/public/models` | [toc-portal/](toc-portal/) |
| 个人与企业工作台 | `/workspace/app/` 使用独立客户会话，写操作校验 CSRF。个人管理 Key 和余额，企业查看获授权的项目和账单。 | [toc-portal/](toc-portal/README.md) |
| 内部控制台 | 管理员使用同源 HttpOnly 会话和 CSRF 访问 `/api/internal/*` | [app/](app/) |
| 企业或个人应用、可选客户工具 | 使用 `Authorization: Bearer <业务 Key>` 请求业务 API。关闭客户工具不影响 API | [user-portal/](user-portal/README.md) |
| 后端与网关 | Nginx 负责 TLS 与路由，FastAPI 处理认证、模型转发、素材、计量和后台任务，SQLite 保存业务数据 | [backend/](backend/) · [部署配置](deploy/volcengine/) |

控制台使用 Vinext、React 和 TypeScript，个人与企业工作台和客户工具使用 Vite、React 和 TypeScript。三个前端各自构建。外部业务 API 仍要求 Bearer 业务 Key。创作空间通过同源的 `/api/customer/studio/` 使用客户会话、CSRF 和已授权的业务 Key ID，只开放四项工具用到的操作。管理员会话没有调用权限。

## 快速开始

### 一条命令试用全站

准备 Node.js 22.13+、npm、Python 3.11+ 和 uv。在仓库根目录的交互终端执行以下命令。Windows PowerShell 也可使用 `npm.cmd run local`。

```bash
npm run local
```

首次运行会安装依赖并构建三个前端。演示服务仅监听 `127.0.0.1:3818`。短信、邮件和模型请求均在本机模拟，无需准备供应商密钥。初始密码和验证码仅在启动终端显示，请勿重定向到日志。

| 步骤 | 打开页面 | 操作与预期结果 |
|---|---|---|
| 1. 浏览 | [公开首页](http://127.0.0.1:3818/workspace/) · [模型广场](http://127.0.0.1:3818/workspace/models/) · [接入文档](http://127.0.0.1:3818/workspace/docs/) | 游客可以比较模型和复制示例，无需登录。 |
| 2. 登录 | [个人工作台](http://127.0.0.1:3818/workspace/app/) | 用测试号码 `13800000000` 申请验证码，从启动终端取码。首次登录建立零余额账户。 |
| 3. 准备管理员 | [管理控制台](http://127.0.0.1:3818/) | 首次用 `owner` 和终端生成的初始密码登录，改密并绑定 TOTP。在「管理员账号」创建普通管理员，然后切换到该账号并完成首次改密。 |
| 4. 发放额度 | [管理控制台](http://127.0.0.1:3818/) · [界面示例](docs/screenshots/toc-wallet.jpg) | 普通管理员进入「计费账单 → ToC 额度」，选中刚创建的个人账户，填写金额、原因和当前管理员密码，点击「发放额度」。 |
| 5. 发送模拟请求 | [个人工作台](http://127.0.0.1:3818/workspace/app/?view=keys) · [本机模型测试](http://127.0.0.1:3818/lab/) | 在「API Keys」新建并保存本机密钥，用它登录测试工具。选择 `glm-5.2`，输入提示词并点击「发送模拟测试」。本机仅模拟 Chat 和流式 Chat。 |
| 6. 核对结果 | [额度与用量](http://127.0.0.1:3818/workspace/app/?view=usage) | 以模型、Key 或请求 ID 定位本次调用，核对用量和余额。在「账号安全」可查看登录、绑定和密钥事件。 |

按 `Ctrl+C` 停止服务。`npm run local` 保留模拟数据，Windows 位置为 `%LOCALAPPDATA%\StarProxy\sandbox`，其他平台为 `~/.local/share/star-proxy/sandbox`。再次启动时沿用已有账号和改过的密码。

| 其他操作 | 在仓库根目录执行 |
|---|---|
| 使用临时库，退出后清除当次数据 | `npm run demo` |
| 切换到其他本地端口 | `npm run local -- --port 3918` |
| 复用相同版本已构建的前端 | `npm run local -- --skip-build` |
| 用临时库自动检查主要流程与重启 | `npm run verify:local` |

用 `npm run demo` 体验项目专属凭证时，无需输入真实密钥。普通管理员在「项目 → 新建项目」可选择两个同名的 `demo_studio`，模拟主账号尾号分别为 1001 和 2002。要体验迁移，先由超级管理员在「火山项目凭证」确认 `demo_business` 的待启用版本，再由普通管理员在原项目上点击「绑定专属凭证」。这些模拟凭证只存在于本次临时演示中。

本机演示还可以验证企业客户开通。以超级管理员身份打开「客户开通中心」，下载模板再导入。演示环境已经配置 `example-account` 和模拟项目 `example-film`。使用两个独立的浏览器会话分别登录超级管理员和普通管理员，在每一步之后刷新另一侧的开通单。在本机测试白名单时可填 `127.0.0.1`。同一演示库中已开通过的项目不能重复创建。`npm run verify:local` 会在临时库自动验证示例开通单、等待 IP、签发及模拟对话。

## 本地开发

以下步骤用于分别启动各个服务。只体验模拟站点时，运行上面的 `npm run local` 即可。

### 1. 环境准备

- Node.js `>=22.13.0`、npm、Python `>=3.11` 和 uv。后端容器使用 Python 3.12。
- 音视频校验及相关测试依赖 `ffprobe` 和 `ffmpeg`，后端 Docker 镜像已安装 FFmpeg。
- 对接真实服务时，按使用范围准备火山 AK/SK、TOS 和供应商权限。

以下命令使用 PowerShell，每个服务从仓库根目录另开终端。已有配置请保留，并对照[后端配置样例](backend/.env.example)补充所需字段。

### 2. 启动后端

```powershell
cd backend
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
uv sync --extra test
```

根据要启用的功能填写 `backend/.env`。

| 配置 | 用途 |
|---|---|
| `DATABASE_PATH` | SQLite 持久化位置 |
| `ADMIN_COOKIE_SECURE / TOC_COOKIE_SECURE` | 本机 HTTP 设为 false，生产 HTTPS 必须为 true |
| `ADMIN_IP_ALLOWLIST` | 管理 API 的来源 IP 或 CIDR 白名单，空值沿用原来的开放来源策略 |
| `CORS_ORIGINS` | 允许访问业务 API 的前端来源。单独运行客户工具时加入 `http://127.0.0.1:3002` |
| `TRUSTED_PROXY_CIDRS` | 允许覆盖来源地址的直连网关，直连开发时留空 |
| `TOC_SHARED_PROJECT_NAME / TOC_PUBLIC_BASE_URL` | 个人工作台专用资源项目和实际同源根地址 |
| `TOC_USERNAME_ENABLED` | 启用用户名注册和密码登录，默认关闭，无需外部服务 |
| `TOC_WECHAT_* / TOC_SMS_* / TOC_EMAIL_*` | 托管微信登录、火山短信或独立的注册邮箱，按需配置 |
| `toc_login.key` | 超级管理员首次保存登录配置时在数据库同目录生成，须单独安全备份 |
| `VOLCENGINE_PROJECT_ENCRYPTION_KEY` | 独立的 Fernet 主密钥。启用后，新项目必须选择已确认的专属用户。详见[登记与迁移](backend/DEPLOYMENT.md#火山项目专属凭证) |
| `VOLCENGINE_ONBOARDING_ACCOUNTS_JSON` | 手工开通与 JSON 导入使用的服务端凭证引用。TXT 导入无需配置此映射，见[开通配置](backend/DEPLOYMENT.md#客户开通中心) |
| `VOLCENGINE_ACCESS_KEY / VOLCENGINE_SECRET_KEY` | 老项目和未单独配置凭证的 TOS 使用。迁移期间保留原值 |
| `TOS_*` | 文件中转 |
| `MODEL_CHANNEL_FAILURE_THRESHOLD` | 项目模型渠道连续故障阈值，默认 3，范围 1～100 |
| `MODEL_CHANNEL_COOLDOWN_SECONDS` | 渠道故障冷却秒数，默认 60，范围 1～86400 |
| `PROVIDER_CREDENTIAL_ENCRYPTION_KEY` | 供应商凭证的独立主密钥，留空时使用持久化密钥文件 |

模型中转始终开启，旧配置 `MULTI_PROVIDER_ENABLED` 不再控制访问。曾依赖该开关关闭中转的项目，升级后可能允许有效业务 Key 调用已启用的模型。升级前请复核项目模型和渠道，回滚到旧版本前也要核对开关和项目权限。供应商凭证主密钥需单独保存，详见[部署说明](backend/DEPLOYMENT.md)。

新环境先准备数据库，再创建唯一的超级管理员。初始密码只显示一次，首次登录需改密并绑定 TOTP。已有超级管理员的环境跳过创建命令。

```powershell
uv run python -m scripts.platform_setup --prepare
uv run python -m app.admin_cli create --username admin --display-name "系统管理员"
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

### 3. 启动内部控制台

```powershell
if (-not (Test-Path -LiteralPath .env.local)) { Copy-Item -LiteralPath .env.example -Destination .env.local }
npm ci
npm run dev -- --host 127.0.0.1 --port 3001
```

打开 [管理控制台](http://127.0.0.1:3001/)。管理请求固定使用同源 `/api/internal/*`，开发代理默认指向 `http://127.0.0.1:8000`，可通过 `CONSOLE_API_PROXY_TARGET` 调整。`NEXT_PUBLIC_API_BASE_URL` 仅用于业务接口调试与接入示例。

控制台登录页的「忘记密码？」会按角色说明恢复步骤。普通管理员请联系超级管理员核实身份，在「管理员账号 → 重置密码」获取一次性初始密码。超级管理员遗忘密码时，由运维人员在原后端环境执行[服务器恢复命令](backend/DEPLOYMENT.md)。重置会撤销旧会话，下次登录需修改初始密码。验证器恢复码只能用于二次验证。

### 4. 启动个人工作台

```powershell
cd toc-portal
npm ci
npm run dev
```

在 [本地首页](http://127.0.0.1:3003/) 可以直接访问[模型广场](http://127.0.0.1:3003/workspace/models/)和[公开文档](http://127.0.0.1:3003/workspace/docs/)。[个人工作台](http://127.0.0.1:3003/workspace/app/)的登录方式取决于服务端配置。

1. 在后端设置 `TOC_SHARED_PROJECT_NAME` 和 `TOC_PUBLIC_BASE_URL`。单独开发时，后者填 `http://127.0.0.1:3003`。按[前置条件](backend/DEPLOYMENT.md#toc-自助工作台前置条件)准备工作台环境。超级管理员可在「登录与注册」中单独启用账号密码、微信、短信或邮箱。费用、开通步骤及回调地址见[个人工作台登录开通指南](docs/个人工作台登录开通指南.md)。
2. 普通管理员创建个人工作台专用项目。超级管理员准备渠道和模型销售价，普通管理员再启用项目模型。此项目不能绑定企业 Key 或启用企业月结。
3. 个人用户登录后，普通管理员在「计费账单 → ToC 额度」发放余额。已有邮箱账户建议在「账号安全」中绑定手机号，直接用未绑定的手机号登录会创建独立账户。

生产环境的公开首页为 `/`，网关直接返回首页。旧地址 `/workspace/` 仍可访问，规范网址和站点地图统一使用 `/`。邮箱验证和密码重置分别使用 `/workspace/verify-email` 和 `/workspace/reset-password`。详见[工作台说明](toc-portal/README.md)与[账户、Key 和用量契约](backend/docs/client-api/toc-workspace.md)。

忘记工作台密码时，在原登录方式下选择「忘记密码？」。邮箱账号使用一小时内有效的邮件链接。用户名账号使用注册时保存的一次性恢复码。已有用户名账号可在「账号安全 → 生成恢复码」验证当前密码后补设，生成新码会立即作废旧码。重置密码后所有工作台会话失效。使用恢复码的用户请重新登录并生成新码。

#### 连接豆包工作

支持 MCP Apps 的客户端可使用「星辰创作」和「用量账单」交互界面。创作可引用当前 Key 的历史图片任务。上传和查看已上传图片还需单独授权 `reference_upload`，依赖现有 HTTPS 对象存储。豆包定制工作台的侧栏配置位于 [tools/doubao-workbench](tools/doubao-workbench)，通过 OAuth 接入。仅添加自定义连接器时，客户端可能只显示工具对话。详见[工作台接入和本地验证](docs/DOUBAO_WORK_MCP_PLAN.md#交互工作台)。

在[连接豆包](https://api.richbest.cn/workspace/app/?view=mcp)选择一把独立业务 Key，通过 OAuth 授权或复制一次性展示的专用凭证。客户端接入地址为 `https://api.richbest.cn/mcp`，传输方式为 Streamable HTTP。默认只读目录，生成、用量和账单分别选择。首次鉴权将绑定连接器的出口 IP，多个出口需要不同的 Key。

勾选「生成与任务」后可在豆包直接使用 `generate` 选型、询价和提交，沿用该业务 Key 的模型授权、限额、计费及幂等逻辑。已有专用 Key 可在「已连接应用」单独开启或关闭生成，OAuth 需由客户端重新授权。`get_account_status` 会说明没有可用模型的原因。专用生成工具列出当前 Key 可选的完整模型 ID。若遇到 `mcp_model_unavailable`，请核对 `available_models` 并重新选型询价。详见[接入说明](backend/docs/client-api/toc-workspace.md#远程-mcp-连接)、[范围及验收方案](docs/DOUBAO_WORK_MCP_PLAN.md)和[部署开关](backend/DEPLOYMENT.md#远程-mcp)。本次不涉及商店提审或支付。

星辰工作台 1.3.0 的右侧「星辰 AI 助手」通过 `studio_assistant` 使用平台模型。需授权「生成与任务」，普通对话不会发起豆包原生聊天。推理和作品生成分别确认。会话按连接恢复，交接摘要由用户审核后写入豆包草稿、发送或限时共享。工作台包与 API 要分别更新。见[助手配置与回退](backend/DEPLOYMENT.md#星辰-ai-助手)及[离线预览](docs/DOUBAO_WORK_MCP_PLAN.md#大屏首页与星辰助手)。

[Windows 本地连接器和模拟服务](tools/doubao-mcp/README.md)只监听本机。运行 `uv run --no-env-file tools/doubao-mcp/doubao_catalog.py` 启动连接器，使用独立业务 Key。运行 `uv run --no-env-file tools/doubao-mcp/doubao_mcp_demo.py --self-test` 可免凭证验证演示流程。两个脚本都不随生产服务启动。

### 5. 启动独立客户工具

```powershell
cd user-portal
if (-not (Test-Path -LiteralPath .env.local)) { Copy-Item -LiteralPath .env.example -Destination .env.local }
npm ci
npm run dev -- --host 127.0.0.1
```

打开 [客户工具](http://127.0.0.1:3002/)，使用目标服务签发的业务 Key 登录。`VITE_API_BASE_URL` 指向业务后端，复制后端样例后，请在 `CORS_ORIGINS` 中加入 `http://127.0.0.1:3002`，再启动或重启后端。默认生产网关未挂载本机演示专用的 `/lab/`。详见[客户工具说明](user-portal/README.md)。

## 客户接入

### 开通申请

1. 个人在 `API Keys` 申请 Key 和试用额度。两项独立审批，可同时提交。默认保留原有自助创建，`TOC_KEY_CREATION_MODE=approval` 会对个人新建启用审批。仅账户模式支持预申请，个人专用共享项目就绪后才能批准 Key。
2. 企业首次接入从 `/workspace/app/` 选择「企业首次接入」，完成邮箱验证后填写企业全称、用途、服务器出口 IP 和有效天数。已有企业在授权项目选择「申请增发」。新申请不会自动开启计费、增加钱包余额或改变其他项目授权。
3. 普通管理员在「资源管理 → 开通申请」查看待办。用可信的合同或既有商务联系方式独立核验企业及负责人，核对已有 Key、用量、风险、模型、素材范围、计费和速率。需要时退回补充或标记待配置。所有审批操作均需当前密码和 CSRF 校验。给客户的回复不要包含凭据、内部备注或链接。
4. 企业首把 Key 须选择未分配、无业务历史的独立项目。走客户开通中心时，普通管理员确认项目、超级管理员授权渠道，停在等待签发阶段。回到「开通申请」核对该开通单的客户、IP、模型、额度和到期时间。获批后项目会被预留，申请人领取时才完成原开通单的配置和签发。已准备好的独立项目沿用当前配置。企业增发须核实当前项目所有 Key 及历史账单用量均属本企业，混用项目先拆分。
5. 按实际需求核准有效期或额度并确认。审批本身不生成密钥。客户从「我的申请」重验身份，最迟 24 小时内领取，完整密钥仅返回一次。按 Key 授权，首次领取不授予整项目账单。授权变化或超时需重新申请。普通管理员可在领取前撤销，已领取后按现有流程停用或轮换。

站内提醒只显示数量，后台查询不续期。申请及领取都使用客户会话，模型与素材接口仍要求业务 Bearer Key。字段、状态和重试规则见[客户契约](backend/docs/client-api/toc-workspace.md#开通申请与领取)。

### 企业工作台

个人与企业工作台的请求明细、趋势和模型排行按同一授权范围统计。同步推理失败、图片和转写提交被拒均计入请求数和失败数。同一任务只计一次。只有成功请求的上游实报用量参与合计。升级时会从现存 HTTP 日志补录可识别的同步和视频失败记录。旧版图片和转写日志缺少任务 ID，仅按留存的失败任务补录。已清理且没有留存任务的历史失败无法恢复。该升级不改写用量账本和已确认账单。

企业和个人共用 `toc-portal`、登录页、邮箱验证、找回密码和客户会话。只开放企业访问时，无需设置个人专用项目 `TOC_SHARED_PROJECT_NAME`。保留站点根地址 `TOC_PUBLIC_BASE_URL`，生产环境使用 HTTPS 和 `TOC_COOKIE_SECURE=true`。

1. 超级管理员在「登录与注册 → 邮箱注册」启用发件邮箱。普通管理员在「资源管理 → 企业客户 → 新增企业」填写企业名称和负责人邮箱，按项目勾选已签发的业务 Key。一个企业绑定一个负责人邮箱，多个项目可有各自的 Key。旧项目和相同客户编号都不会自动授权。
2. 授权列表显示每把未注销 Key 当前授权的企业，可按企业名称搜索。同一项目可同时勾选不同客户编号和未登记编号的 Key。每把 Key 只能授权给一家企业。删除后，Key 从候选列表和已选数量中移除，不能重新分配。原企业可保留历史用量查询权限，撤销后无法重新授权这些记录。整项目授权要求该企业独占项目、选中全部未注销 Key、保留该项目全部历史注销记录的原授权，且所有 Key 的客户编号一致。通过历史账单归属校验后，才能开放项目额度和整张月度账单。用当前普通管理员密码保存，系统记录审计。
3. 通知负责人打开 `/workspace/app/`，首次使用指定邮箱注册并输入邮件验证码。已有验证账号可直接登录。保存授权本身不会发邮件。两种身份进入同一套工作台。企业在模型广场可浏览、对比公开目录，按项目筛选可用模型并查看快速接入示例。切换项目后可查看授权 Key、额度、按日期和模型筛选的请求明细、月度用量、近 30 天调用记录和可见账单合计。负责人可在创作空间使用已授权的有效 Key 管理素材、调用项目模型、查询或取消任务，用量计入对应项目和 Key。企业 Key 由普通管理员管理。企业查询和申请权限与个人钱包、个人 Key 管理相互独立。详见[使用说明](toc-portal/README.md#企业登录与项目查询)。
4. 负责人在「API Keys → 申请新项目」为下游申请独立项目和首把 Key。平台审核并分配空项目，负责人领取后项目归入原企业并开放整项目授权。已有项目可选「申请增发」。不同下游需要分别对账时，请分配不同项目。
5. 负责人在工作台顶部「管理子用户」填写独立邮箱、勾选项目并验证当前密码，无需平台审批。新成员使用未注册的邮箱自行注册验证。子用户可查看所选项目的全部企业授权 Key、用量、可见账单和逐笔明细，并在创作空间使用这些有效 Key。不能开通或领取 Key、管理其他成员或进入个人空间。调整或移除授权会撤销该子用户会话，不影响已交付的 Bearer Key。
6. 更换负责人邮箱会清除原有子用户授权。撤销项目会同步撤销该项目的成员授权。在「编辑授权」调整范围、更换邮箱或暂停访问。保存会撤销相关客户会话和未使用的验证、重置令牌，不会停用业务 Key。管理员直接签发的新 Key 须另行勾选。经申请领取的 Key 会自动授权给申请企业。转移项目或补登客户编号会撤销这把 Key 的原授权和该项目的整张账单访问权限，核对后请重新授权。轮换密钥保留原授权。需要停止模型调用时请在「API Keys」另行停用。

个人在「额度与用量」、获整项目授权的企业在「企业账单」打开「查看逐笔账单与导出」。选择「昨日账单」查看北京时间 T+1 明细。可按日期、项目、Key、模型、计费项、金额、用量、状态和批量编号筛选，按日、Key、模型或项目汇总。点开任意行核对单价和分项金额。「表格设置」支持搜索、分组勾选、排序、冻结和换行。

给下游交付整月账单时，打开「导出账单」，确认账期和授权项目，选择「完整对账包」和「整期全部记录」。ZIP 包含分账汇总、逐笔账单、计费项明细及对账说明。也可单独修改导出条件、预览合计，选择全部字段、当前可见列或自选列导出 CSV。两种方式都覆盖全部匹配行。

个人金额取钱包实际扣款。企业按后台归集结果展示，本月和上月未确认账单标为预估，待核对金额不计入合计。企业后台归集每轮完成后等待 60 秒再执行，失败会重试。无需打开页面或由管理员手动出账。

在「额度与用量」查看请求趋势和模型排行。个人和企业工作台都按 UTC 日期、Key 和模型汇总全部匹配请求，明细默认展示最近 100 条。企业「月度用量与调用记录」可按北京时间自然月对比各模型的成功调用和已知用量。详见[用量统计](backend/docs/client-api/toc-workspace.md#用量统计)。

### 接入第一个企业客户

**新建方舟项目可使用「客户开通中心」。** 先在火山侧创建项目并授权。超级管理员进入「平台运维 → 客户开通中心 → 导入 TXT」，选择一份已有的客户文件，或先点「下载 TXT 模板」填写。每行填一项，支持中文或英文冒号、UTF-8 和 GBK，最大 64 KiB。

```text
项目名：example-film
用户名：example-user
api-key：
ak：
sk：
模型：glm-5.2
```

客户名称和业务 Key 名称默认取项目名，客户编号自动生成，都可修改。已有客户可填回原编号。文件里留空的 AK、SK 和方舟 API Key 可在页面补齐。模型行可省略，按客户实际权限勾选模型。单独的 `ep-…` 接入点不能确定平台模型，系统不会据此开通权限。已启用火山项目专属凭证的部署还会核对 AK/SK，须与该项目已登记并启用的凭证一致。

**提交成功后平台会加密保留 TXT 原件。** 本机文件不变。火山登录地址和登录密码均无需提供，文件中已有这两行时会随原件加密保存，不用于登录或开通。页面不回显原件或密钥。仍可使用手工表单或[开通单 JSON 模板](app/customer-onboarding.example.json)，这两种方式只填[服务端凭证引用](backend/DEPLOYMENT.md#客户开通中心)，禁止把凭证写进 JSON。

1. 超级管理员核对客户、模型、限额和来源策略。使用 TXT 时输入当前超级管理员密码，点击「校验并提交开通单」。
2. 普通管理员在「资源管理 → 客户开通中心」核对客户和项目，确认创建本地项目。
3. 超级管理员使用当前密码和验证器动态码授权创建方舟渠道。
4. 普通管理员核对来源 IP、模型和额度，输入当前管理员密码确认签发。完整业务 Key 只显示一次，可复制客户交付信息。客户用 `GET /api/auth/me` 验证来源 IP，用 `GET /v1/models` 核对权限。

每个出口单独签发业务 Key。客户编号用于归属和审计，调用凭证是这把 Key。白名单建议只填客户调用服务器的**公网出口 IP**。默认等待客户提供 IP，未确认来源前不能签发。选择「不设白名单，首次验证绑定」时，普通管理员须确认允许任意 IP 抢先绑定。后续可在「API Keys → 设置」查看绑定 IP 和修改白名单。

若火山侧另设来源限制，在火山控制台登记代理服务器的公网出口 IP。两边的名单分别维护。开通中心不修改火山侧设置，不发起付费试调用，也不自动启用计费。

**手动接入或使用其他供应商** 时，可依次执行以下操作。

1. 在火山为客户项目创建并授权对应 IAM 用户。在服务器执行 `python3 deploy/volcengine/station.py project-key`，依次输入真实的 `ProjectName`、AK 和 SK。超级管理员在「火山项目凭证」确认启用，普通管理员在「项目」选择该用户对应的资源项目。老项目用「绑定专属凭证」原地迁移，保留业务 Key 和账单。未配置专属主密钥且没有登记记录的旧部署仍可按名称校验。
2. 超级管理员在「供应商渠道」选中项目，录入上游凭证，按需设置共享 QPS 和最大并发。在「全局模型价目」维护销售价。
3. 普通管理员进入「项目模型」，筛选「可启用」，确认渠道组、权重及能力后点击「保存并启用」。若显示「缺少渠道」，先核查项目和渠道接入类型。
4. 在「API Keys」按应用签发业务 Key，填写调用服务器的公网出口 IP 或 CIDR，输入当前管理员密码确认。每把 Key 只绑定首个通过鉴权的 IP。客户编号和有效期可按需设置。在「额度与用量」和「模型限流」设置项目及 Key 的限制。有月结需求时再启用项目计费。
5. 在「项目模型 → 客户视角预览」核对当前项目的可见模型和公开 ID。同一项目的所有有效业务 Key 共享模型权限。完整密钥仅在创建或轮换时显示一次，请安全保存并交付给客户。
6. 客户先查询可用模型与单价，再按授权范围发起真实请求。请求仍受来源 IP、有效期、额度、渠道健康和实时容量限制。

### 查询权限与单价

以下 Bash 命令只查询鉴权、模型和价目。将 `BASE_URL` 设为自己的服务根地址。测试本机演示站时使用 `http://127.0.0.1:3818` 和本机密钥。请勿将生产密钥填入演示站。

```bash
BASE_URL="http://127.0.0.1:3818"
read -rsp "API Key: " API_KEY
printf '\n'

curl -fsS "$BASE_URL/api/auth/me" -H "Authorization: Bearer $API_KEY"
curl -fsS "$BASE_URL/v1/models"   -H "Authorization: Bearer $API_KEY"
curl -fsS "$BASE_URL/v1/pricing"  -H "Authorization: Bearer $API_KEY"
unset API_KEY
```

使用模型列表返回的公开 `id` 和 `capabilities` 选择接口。OpenAI 兼容 SDK 的基础地址为服务根地址加 `/v1`。素材接口使用下表中的完整路径。更多示例见[客户 API](backend/CLIENT_API.md)和[独立 HTML 阅读版](backend/CLIENT_API.html)。

| 能力 | 入口 |
|---|---|
| [文本与翻译](backend/docs/client-api/text.md) | `POST /v1/chat/completions`、`POST /v1/responses`。专用翻译模型需按其能力选择接口和参数。 |
| [图片生成](backend/docs/client-api/images.md) | `POST /v1/images/generations`。Vega-Image 还可用 `POST /v1/images/tasks` 创建异步任务，用 `GET /v1/images/tasks/{taskId}` 查询。 |
| [文本与多模态向量](backend/docs/client-api/embeddings.md) | `POST /v1/embeddings`、`POST /v1/embeddings/multimodal` |
| [语音与音频](backend/docs/client-api/audio.md) | `/v1/audio/*` 支持语音合成、异步识别和音频生成。 |
| [素材管理](backend/docs/client-api/assets.md) | `/api/asset/*`、`/api/asset-group/*` |

### 请求限制与重试

- 个人 Key 创建图片任务时必须发送 `Idempotency-Key`。Vega-Image 的同步和异步入口也都要求幂等键。同一 Key、同一接口和同一幂等键对应不同请求体时返回 `409`。
- 长耗时生成应按接口设置超时。断线后请保留业务 Key、原请求体和原幂等键。已有任务 ID 时先查任务状态，避免重复生成或扣费。见[错误与安全重试](backend/docs/client-api/errors.md)。
- 模型 QPS 按项目、业务 Key、模型和操作分别限制。普通管理员可在「模型限流」按 Key 调整，文本与向量最高 200 QPS，并可查看中转运行指标。遇到本地 `429` 时按 `Retry-After` 等待。监控按分钟聚合保留 30 天，重启后瞬时桶从满额开始。详见[限流规则](backend/docs/client-api/errors.md#模型-qps-限流)和[部署影响](backend/DEPLOYMENT.md#模型-qps-限流)。

| 操作 | 默认 QPS | 可设上限 |
|---|---:|---:|
| 文本、向量 | 5，Lite / Mini / Flash / Fast 变体为 10 | 50 |
| 图片、语音 | 2 | 20 |
| 异步查询 | 5 | 20 |
| 任务取消 | 2 | 20 |

### 渠道与模型差异

- [BytePlus](backend/BYTEPLUS_MODELARK.md) 和 [ModelTop](backend/MODELTOP_RELAY.md) 各自使用独立的供应商凭证。ModelTop 当前接入三款 GPT Image 图片模型。MaxModel 静态目录收录 113 个模型，阿里百炼接入其中 11 个同名模型，渠道能力见[模型目录](backend/MAXMODEL_MODEL_CATALOG.md)。

### Vega 统一渠道

超级管理员在「供应商渠道」选择 Vega 并填写腾讯云 TokenHub API Key。普通管理员为项目绑定渠道并启用模型。支持三款 Vega-Image，以及已映射的 DeepSeek、GLM 和 Seedream 模型。请保留现有的 `PROVIDER_CREDENTIAL_ENCRYPTION_KEY` 或 `provider_credentials.key`。

- 旧云点播素材和活体接口、未完成的旧云点播任务查询返回 `410`。历史任务、资源、账单和已配置的客户销售价保留原归属，TokenHub 成本单独核算。详见 [Vega 接入与迁移说明](backend/VEGA_RELAY.md)。

## 安全与运维

### 认证与角色

- 管理员使用 HttpOnly 会话和 CSRF，业务接口使用 Bearer Key。旧共享管理员令牌不具备权限。
- 超级管理员由命令行初始化，控制台只能创建普通管理员。禁用、改密、重置和换绑会按规则撤销相关会话。
- 在手机上准备可信验证器。换绑 TOTP 时，确认新验证码之前原验证器仍可使用。确认后原验证器和旧恢复码失效，新恢复码只显示一次。
- 免 TOTP 登录默认关闭，开启时需提供管理员密码、新动态码并确认风险。敏感操作仍需再次验证身份。
- `ADMIN_IP_ALLOWLIST` 作用于全部管理接口，包括登录。超级管理员可在「安全管理」查看当前来源和生效规则，白名单由服务器端配置。
- 企业 Key 由普通管理员签发和轮换，个人 Key 由用户自行管理。管理员可叠加访问限制。双方的 IP 白名单同时生效，有效期取较早时间。轮换后旧密钥立即失效，Key ID、权限、配额与用量保留。
- 供应商凭证与 SMTP 授权码不会回显。请勿把密码、二维码、恢复码或密钥写入文档、日志和 Git。

### 下游密钥与异常使用

**一把业务 Key 只能从一个出口 IP 调用。** 新 Key 和升级时已有的 Key 首次通过鉴权后自动绑定。请从实际调用服务器执行 `GET /api/auth/me`，在创作空间验证也会绑定当前网络。项目下多把 Key 可共用一个出口。多个出口请分别签发 Key，共用同一 NAT 出口的设备无法按 IP 区分。

- 白名单和绑定同时生效。即使白名单为空或包含多个网段，其余地址也会在扣额度、计费和转发前收到 `403 api_key_ip_denied`。首次鉴权后的业务失败不会解除绑定。
- 修改白名单、切换项目、停用再启用或重启服务均保留绑定。更换出口时先核对新 IP 符合白名单，再轮换密钥并从新出口验证。旧密钥立即失效，Key ID、权限、额度及历史用量保留。

普通管理员打开 **风险告警** 可查看异常 IP 地区、短时相似请求、多网段共用、反复被拒和批量生成。新请求完成后由后台检测，默认每 5 分钟复查近 24 小时的用量趋势。每个客户、环境、应用应单独签发 Key。企业客户在同一项目中使用相同的客户编号，例如 `C-1001`。旧 Key 可以在访问设置中补登一次。没有编号时只能按单把 Key 追踪。个人 Key 自动关联账户 ID。

默认 10 分钟内累计 240 次成功文本调用会触发批量生成告警，警告后仍持续触发可能暂停该客户的新请求。管理员在「模型限流」可查看每把 Key 的次数阈值。对核准的大客户，运维可通过 `KEY_RISK_VOLUME_OVERRIDES` 单独设置次数，默认空对象。调整 QPS 不会改变风控阈值。详见[中转容量与离线验证](backend/DEPLOYMENT.md#中转容量与离线验证)。

以下两类高优先级告警只提醒管理员，不会给客户返回警告或暂停调用。在「巡检记录」可查看当前配置。

- **异常 IP 地区**　默认将中国大陆（`CN`）视为正常出口。已识别的业务 Key 首次从美国等其他已知地区的公网出口访问即告警，包括白名单拒绝。按实际业务设置 `KEY_RISK_NORMAL_COUNTRIES`。地区通过[本地 DB-IP 索引](backend/app/data/DBIP-NOTICE.md)识别，代理、云主机和企业网关会影响结果。
- **短时相似请求**　同一项目内按客户合并多把 Key，不同模型类型分别统计。默认 10 分钟内含最新请求共 20 次、与最新输入相似度至少 85% 时提醒。比较本地文本片段向量，不另调模型，风险记录不保存提示词或向量。可发现反复改编号、少量改词等现象，可能漏掉大幅改写或纯媒体请求。请核对客户批量制作计划，不能据此认定蒸馏。

升级后，旧 Key 轮换或注销即失效。日志模块在 30 天内可通过单独的不可逆标记将被拒的调用关联到旧版本。运营人员能区分旧应用未更新和新 Key 的使用记录，旧告警无法停用新版本。

1. 发放前确认项目开通的模型，按应用分别设置 Key 的出口网段、有效期和限额。对标有「无白名单」的 Key，先跟客户确认固定出口再收紧白名单。客户编号只用于归属和检测，不授予模型权限。
2. 收到提醒时，先看命中请求、Key 版本、网段与真实用量，再核对客户授权。代理、云服务出口和正常评测都会影响判断，网络和流量特征无法单独证明转售、训练用途或最终操作者身份。
3. 发现泄露可重新验证管理员密码并停用对应版本。个人密钥由用户自行轮换，已停用时需签发新 Key。未确认前可先核实白名单。处理后记录结果，超级管理员可在安全审计中查看处置操作。

默认仅站内提醒。需要无人值守通知时，配置专用的 HTTPS 接收端和独立签名密钥。规则、通知重试、保留期限、升级与回滚见[风险排查运维说明](backend/DEPLOYMENT.md#业务-key-风险排查)。

高风险告警不会自动停用 Key。多网段共用或批量生成规则命中后，平台以 `X-Account-Risk: warning` 提醒下游，继续命中时暂停该项目内同一账号的新模型调用。方舟明确限制的视频来源单独处理。普通管理员在「风险告警」复核并关闭相关限流事件后恢复。在「额度与用量」先启用项目额度，再设置 Key 子额度。项目额度关闭时，Key 子额度也不生效。可用[企业 Key 异常消耗演练](backend/DEPLOYMENT.md#企业-key-异常消耗演练)在本地验证异常来源、相似请求、批量生成、日志故障和视频重复提交的影响。

### 企业月结与垫付上限

**仅企业 Key 可以使用授信。** 普通管理员在「计费账单 → 企业授信 → 新增授信」单独启用。按实际承担付款责任的企业合并多个项目，也可只纳入共享项目中的指定客户编号。整项目覆盖当前和以后签发的企业 Key。仅开通月结不会开启金额拦截。

同一人持有个人 Key 和企业 Key 时，API 和创作空间都按本次选择的 Key 分开结算。个人钱包余额不足不能借用企业授信，企业授信用尽也不会扣个人余额。素材、存储费用不计入企业授信。

1. 先核实采购合同、历史未回款和已提交任务。填写期初占用、能承担的垫付上限、正常日成本及正常 10 分钟峰值。表单金额是试算示例。国内方舟部分模型支持参考价，其余模型和混合供应商需填写采购价与单次预占，缺价时会拒绝对应新调用。
2. 勾选「启用授信保护」并验证密码。提交前预占，超出可用金额时拒绝新增模型调用，保留原有任务查询和取消。采购成本按供应商真实用量和提交时的价格核算。结果未知保留预占，实际超出预占会全额计入并提醒。采购价、用量误差及已受理任务都可能使最终垫付超过上限。
3. 在「风险告警」查看日计划 130%、短时峰值 3 倍、总授信 80% 的提醒。短时超限拦截可单独开启。按「查看明细 → 查看近 14 天成本和峰值」核对正常生产日。未回款跨月保留，账单登记支付后仅释放该账单对应的成本。操作细节见[企业授信运维说明](backend/DEPLOYMENT.md#企业授信与垫付上限)和[管理 API](backend/ADMIN_BILLING_API.md#10-企业授信)。

### 备份、邮件与日志

- **数据恢复**　SQLite 和管理员审计默认每 24 小时备份，保留 30 组。恢复前校验备份并建立回滚点和维护锁，成功后撤销全部管理员会话。
- **密钥备份**　单独保管 `admin_totp.key`、`provider_credentials.key`、`smtp_settings.key` 或对应的部署密钥。恢复数据库时还需要匹配的密钥。
- **磁盘监控**　后端独立采样，预警、严重、紧急的默认阈值分别为 80%、90%、95%，恢复线为 75%。后台负责去重、升级、恢复和重试。
- **邮件通知**　「磁盘与邮件」支持 QQ、163、126、Yeah 和自定义 SMTP。最多配置 10 套发件账号，一次启用一套，收件人最多 50 个。编辑已有账号时，授权码留空可沿用原值。输入超级管理员当前密码并保存后生效。测试邮件会真实发送。详见[邮件配置](backend/DEPLOYMENT.md#5-控制台连接)。
- **停用通知**　清空发件账号或收件人并保存后，系统停用邮件通知，磁盘监控继续运行。重新绑定后需主动开启通知。此处的 SMTP 配置仅用于磁盘告警，个人账户邮件单独配置。
- **日志隐私**　近 30 天调用明细可按请求 ID 和 Key 查询。新记录不保存提示词、模型回复、原始 User-Agent、查询参数或动态路径。历史正文在列表和导出中隐藏，旧库和备份仍需按敏感数据保管。明细过期不影响累计统计。

### 控制台加载

项目、Key、概览和额度区域独立加载，等待响应时显示占位符。退出或重新登录后，旧请求不会覆盖新会话的内容。概览展示累计统计和最近 8 条请求。

## 生产部署

按 [火山引擎单机部署指南](deploy/volcengine/README.md) 核对 [Compose](deploy/volcengine/compose.yaml)、持久卷、密钥及 TLS。详细运维要求见 [后端部署说明](backend/DEPLOYMENT.md)。按部署环境核对域名与证书。公网 HTTPS 使用 443 端口，辅助入口 8088 默认只绑定本机。

### 游客访问与 SEO

构建工作台时，将 `TOC_SITE_ORIGIN` 设为实际 HTTPS 站点根地址。Compose 从 `PUBLIC_BASE_URL` 注入该值。构建脚本为 `/`、`/workspace/models/` 和 `/workspace/docs/` 预渲染 HTML，写入独立标题、摘要、规范链接、Open Graph 和 JSON-LD，并生成 `/robots.txt` 与 `/sitemap.xml`。实时价格由公开目录接口提供。

管理控制台、登录与个人工作台标记为 `noindex`，访问权限由后端校验。部署时请使用[工作台静态站点配置](deploy/volcengine/toc-workspace-nginx.conf)，确保刷新工作台或模型详情时仍能打开对应页面。

### 发布与回滚

先完成本地测试和一致性备份，单独保护密钥。构建新版本并隔离预检，只替换有变更的服务。发布后检查健康状态与鉴权，必要时平滑重载网关，并保留回滚点。

- **服务边界**　HTTPS 网关提供控制台、个人工作台、业务 API 及健康检查。管理端保持同源，生产 Cookie 必须启用 `Secure`。控制台、个人工作台和客户工具分别构建，仅更新控制台时无需重建其他服务。
- **单实例部署**　SQLite 文件与独立密钥需挂载持久卷。模型限流、渠道容量与动态权重快照保存在进程内，部署需保持单 worker、单 API 副本。详见[容量运维说明](backend/ADMIN_PROVIDER_CHANNELS.md)。
- **自动权重**　按项目、模型、操作和响应模式分别评分。流式使用首字耗时，非流式使用完整响应耗时，异步任务使用提交耗时。最近 60 分钟内，至少两个渠道各有 20 条已知结果和 20 条有效耗时才会调整。通常每 60 秒刷新一次，系数单次最多变动 20%。样本不足、统计失败或进程重启时回到手动基准。旧控制台需与后端同步升级，详见[渠道组管理接口](backend/ADMIN_MODEL_CHANNELS.md)。
- **API 更新**　先排空在途生成和后台生图任务。前端断线后供应商可能仍在处理请求。保留已有项目、Key、渠道、邮件和历史账单，新增项目需手动配置渠道和模型。
- **支付回调**　网关将 `POST /minidrama/payments/callbacks/wechat` 透明转发至 LocalMiniDrama，验签、解密和订单处理均由对方完成。该路径无需控制台登录。详见[回调契约](deploy/volcengine/MINIDRAMA_WECHAT_CALLBACK_PLAN.md)。

旧版镜像和切换记录见[历史发布记录](docs/DEPLOYMENT_HISTORY.md)。

## 测试与开发

下列命令从仓库根目录执行。先按[本地开发](#本地开发)安装相关依赖。

| 检查范围 | 命令 |
|---|---|
| 本机模拟站点、身份隔离、Key、风险复核、计量与重启 | `npm run verify:local` |
| 后端覆盖率、控制台单测、SSR 和 lint | `npm run test:all` |
| 控制台分项检查 | `npm run test:unit`、`npm run test:ssr`、`npm run lint`、`npm run build` |
| 个人工作台 | `npm --prefix toc-portal test` |
| 客户工具 | `npm --prefix user-portal test` |
| API 文档同步、链接与阅读器 | `npm ci --prefix tools/client-docs`，再执行 `npm run docs:check` 和 `npm run docs:test` |

只检查后端时，在 `backend/` 中执行以下命令。覆盖率门槛为 90%，音视频测试需安装 FFmpeg。

```powershell
uv run --extra test pytest --cov=app --cov-branch --cov-report=term-missing --cov-fail-under=90
```

自动测试使用临时 SQLite、MockTransport、模拟 TOS 和 SMTP，禁止连接生产服务或发送真实邮件。更新客户 API 文档后，使用 `npm run docs:build` 重新生成独立 HTML 和控制台静态文档，详见[文档工具](tools/client-docs/README.md)。

## 文档导航

| 我需要… | 文档 |
|---|---|
| 选择界面、查看截图 | [界面截图](docs/screenshots/README.md) · [个人工作台](toc-portal/README.md) · [客户工具](user-portal/README.md) |
| 客户字段、示例与错误码 | [客户 API](backend/CLIENT_API.md) · [HTML](backend/CLIENT_API.html) · [逐模型参考](backend/docs/client-api/model-reference.md) · [错误与重试](backend/docs/client-api/errors.md) |
| 个人账户、Key、余额与用量 | [个人工作台接口](backend/docs/client-api/toc-workspace.md) · [启用条件](backend/DEPLOYMENT.md#toc-自助工作台前置条件) |
| 管理渠道和模型 | [项目模型与客户视角预览](backend/ADMIN_MODEL_CHANNELS.md) · [供应商渠道容量](backend/ADMIN_PROVIDER_CHANNELS.md) · [模型中转](backend/MODEL_RELAY_API.md) |
| 模型映射与验收 | [方舟](backend/VOLCENGINE_MODEL_CATALOG.md) · [BytePlus](backend/BYTEPLUS_MODELARK.md) · [ModelTop](backend/MODELTOP_RELAY.md) · [MaxModel 与阿里百炼](backend/MAXMODEL_MODEL_CATALOG.md) · [Vega](backend/VEGA_RELAY.md) |
| 项目计费与风险排查 | [计费 API](backend/ADMIN_BILLING_API.md) · [Key 风险排查](backend/DEPLOYMENT.md#业务-key-风险排查) |
| 部署、配置与回滚 | [单机部署包](deploy/volcengine/README.md) · [后端运维](backend/DEPLOYMENT.md) · [配置样例](backend/.env.example) |
| 漫剧及回调对接 | [RichiDrama](backend/RICHIDRAMA_RELAY_ALIGNMENT.md) · [回调网关](deploy/volcengine/MINIDRAMA_WECHAT_CALLBACK_PLAN.md) |
| 开发与维护 | [文档工具](tools/client-docs/README.md) · [发布记录](docs/DEPLOYMENT_HISTORY.md) · [开发约定](AGENTS.md) |

[额度与素材账本](backend/RISK_CONTROL_PLAN.md)和[多供应商设计](backend/MULTI_PROVIDER_RELAY_PLAN.md)保留了早期设计思路。当前行为以实现、测试和客户 API 契约为准。

页面结构参考了 [New API](https://github.com/QuantumNous/new-api)、[One API](https://github.com/songquanpeng/one-api) 和 [Portkey Gateway](https://github.com/Portkey-AI/gateway) 的项目文档。

## 生产兼容设置

HTTPS 网关在 `/` 直接返回公开首页，管理控制台入口为 `/admin`。已有部署的 `VOLCENGINE_ASSET_ACCOUNTS_JSON` 仅兼容旧 Key 的素材账号与私有素材归属校验。新推理请求统一按项目渠道组选路，迁移前请核对账号归属。`TOC_ACCOUNT_ONLY_ENABLED` 默认关闭。详见[部署与迁移说明](backend/DEPLOYMENT.md#兼容已有账号映射)。

## 企业专项服务授权（内部操作说明）

所有新旧项目的视频生成权限默认关闭。企业负责人登录工作台，选择项目后，在「账号安全 → 权限升级」核对企业和项目并阅读《企业专项服务使用责任书》。填写营业执照上的统一社会信用代码、负责人姓名、联系电话、服务名称、用途及使用范围，勾选代表企业签署的确认项后提交。审核进度和获批后的「接入文档」均在「账号安全」查看。申请内容仅供审批使用，不要填入密码、密钥或许可原件。

普通管理员在「企业客户 → 企业视频授权」核对申请人、主体、用途及上游许可。只有许可覆盖项目实际开放的全部视频模型和使用方式时才能批准。填写许可编号、本地截止时间并验证当前密码。系统保存审批记录，许可真实性由审批人线下核验。如范围变化，应先撤销并重新审批。承诺书不替代上游许可。

同一企业在该项目已绑定的有效业务 Key 生效，未分配的 Key、个人 Key 和其他企业不继承。到期、撤销、解绑或企业停用会阻断后续创建、查询和取消，后台仍可结算已受理任务，历史记录保留。重新连接创作工具刷新权限。专属文档经企业会话校验后按项目读取，按[部署说明](backend/DEPLOYMENT.md#独立维护专属说明)在私有持久卷单独维护，禁止放入源码或静态站点。发布时同步更新三个前端、后端和静态文档，清除旧目录、站点地图、HTML 和 CDN 缓存。

上线使用幂等建表和索引，不回填授权。回滚至不支持专项授权的旧服务会恢复旧调用规则，需先在网关限制专项入口并暂停受影响模型的渠道组。保留只读历史和审批审计记录。

## 国内 Seedream 图片生成

项目管理员可为 `doubao-seedream-5.5`、`doubao-seedream-5.0-flash` 绑定已开通相应模型的国内方舟渠道，按项目配置销售价。升级不默认授权。5.5 逐张按返回尺寸核算参考成本，5.0 Flash 按输出张数核算。5.0 Pro 新增拆分参考价。企业 API 的标记编辑、透明图片和图层拆分见[图片文档](backend/docs/client-api/images.md#图层拆分)。

## Seed Audio 1.5

普通管理员在项目中为 `doubao-seed-audio-1.5` 绑定已开通该模型的国内方舟渠道，按需配置普通生成、视频参考、分轨和翻配的销售单价。升级只添加目录和参考价，不自动授权项目或配置销售价。通过 `/v1/audio/generations` 调用，参数和临时下载链接说明见[音频接入文档](backend/docs/client-api/audio.md)。

## 模型用户标识

所有模型调用都必须在 JSON 顶层传入 `safety_identifier`，包括流式请求。每位用户使用稳定、唯一的脱敏 ID，长度 1～64 位，仅限英文字母、数字、下划线和连字符，至少含一个字母或数字。请勿传入个人信息或密钥。缺失返回 `422 safety_identifier_required`，格式错误返回 `422 safety_identifier_invalid`。查询和取消无需传入。

LinkCredit 文本渠道的站点选择、模型绑定和采购折扣见 [模型中转管理说明](backend/MODEL_RELAY_API.md#linkcredit-文本渠道)。

## 方舟 T+2 自动对账

普通管理员在计费页面选择“火山对账”，按费用日期查看国内方舟渠道的本地参考价、火山原价、折后价、应付额和客户已计价金额。北京时间每天中午自动拉取前 2 至 5 天的分账，覆盖同日快照。T+2 结果可能仍待出账。只读核对，保留客户结算和调整记录。

默认关闭。开通火山分账后，超级管理员进入「平台运维 → 火山分账配置」，添加只读 IAM 账号、选择国内方舟渠道并填写 API Key 资源 ID。可测试连接、更新凭证、启停或删除账号，操作需要当前密码和 TOTP。保存后立即生效，无需重启。已有环境变量的接管和备份方式见[部署说明](backend/DEPLOYMENT.md#方舟分账同步)。管理员接口和差异口径见[计费说明](backend/ADMIN_BILLING_API.md#11-方舟分账核对)。

## 火山官 Key、客户分账和批量开户

[需求差距与实施方案](docs/ARK_OFFICIAL_OPERATIONS.md) · [运维步骤](backend/DEPLOYMENT.md#火山批量开户) · [管理 API](backend/ADMIN_BILLING_API.md#12-官-key-与客户查账) · [企业查账](backend/docs/client-api/toc-workspace.md#火山官-key-分账)

| 经办人 | 入口 | 操作 |
| --- | --- | --- |
| 运维 | 后端 Secret | 先开通火山分账。只读账号优先通过「火山分账配置」保存，首次保存前兼容 `VOLCENGINE_BILL_ACCOUNTS_JSON`。直连客户可以使用空渠道映射。需创建云资源时另行设置 `VOLCENGINE_PROVISION_ACCOUNTS_JSON`。两者默认均关闭。 |
| 超级管理员 | 平台运维 → 火山批量开户 | 新建或复制模板配置，预览跨主账号的项目与 IAM 用户清单，核对权限和模型后以密码及动态码确认。可核实状态、继续未完成步骤或收回和恢复指定项目权限。 |
| 交付人员 | 方舟官网 | 核实项目与模型许可，签发独立 API Key，限定允许的资源，通过安全渠道交付。请保留资源 ID，勿向星辰提交官 Key 原文。 |
| 普通管理员 | 企业客户 → 官 Key 与分账 | 直连客户可先选「仅开通官 Key 独立查账」。登记资源 ID、企业、方舟项目和费用归属起日。补拉、核对后，在台账中单独授权客户查看原价、折后、应付和用量。 |
| 企业客户 | 企业账单 → 火山官 Key 分账 | 选择月份、查看单把 Key 按日和配置的明细、导出 CSV。可与星辰的项目账单并列查看，两类金额分别汇总。 |

DeepSeek 与 Seedance 都使用国内火山方舟账号。直接在方舟产生的费用无需平台推理记录。账单同步、云端开户、官网发 Key 和星辰中转各自独立。撤回查账不会停用官 Key。费用归属账号和资源 ID 决定唯一归属，企业名称、负责人邮箱变更、企业停用或整项目授权丢失会中断相应披露。

客户可从[企业操作手册的官 Key 查账说明](https://api.richbest.cn/workspace/guide/#ark-bills)查看操作步骤。

### 本机查看两条流程

执行 `npm run demo` 启动一次性模拟库，按终端提示登录并设置超级管理员，再创建普通管理员。临时演示专用的火山模拟器不会连接外网。`npm run local` 的持久库不注入这些模拟账号。

- 超级管理员选「火山批量开户」，使用 `demo` 模板，输入 `demo_film,studio_one,40004004,demo` 和 `demo_film,studio_two,50005005,demo` 两行，预览并确认。等待状态变成「已开通」，可再试复制、核实与撤权。
- 普通管理员用虚构邮箱创建独立查账企业。登记主账号 `40004004`、方舟项目 `demo_film`、资源 ID `demo-direct`，起日选北京时间前天。只补拉这一天，查看两条模拟分账。核对应付输入 `4.000000`。授权后从工作台用同一邮箱完成验证，原价、折后、应付分别为 `5.950000`、`4.400000` 和 `4.000000` 元。撤回授权后再次导出应被拒绝。
- `npm run verify:local` 使用临时库和模拟上游自动检查两个角色、两个主账号的预览和批量执行、云资源回读、独立企业登录、同步、金额与授权撤回。再认证会等待下一轮验证器动态码。所有演示数字只用于本地验收。
