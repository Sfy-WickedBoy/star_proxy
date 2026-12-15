# Star Proxy · 星辰平台

**面向 ToB 与 ToC 客户的多供应商 AI 网关、火山素材管理和工作台。**

游客可在 [模型广场](toc-portal/README.md) 查找、对比模型并查看接入示例。个人用户用手机号或邮箱登录后自行创建 API Key，多把密钥共享该账户的余额。企业客户由运营管理员开通项目并签发业务密钥。调用模型使用 `vap_live_*` Bearer Key，供应商凭据只保存在服务端。个人余额由运营管理员发放，当前未开放在线充值。

[界面预览](#界面预览) · [核心能力](#核心能力) · [系统架构](#系统架构) · [快速开始](#快速开始) · [客户接入](#客户接入) · [安全与运维](#安全与运维) · [生产部署](#生产部署) · [文档导航](#文档导航)

> 本页描述当前源码能力，不代表每个生产项目均已开通全部模型。可用模型及能力以业务 Key 查询 `/v1/models` 的结果为准。客户工具与控制台独立部署，关闭客户工具不影响 API。

国内 Seedance 2.5 支持 [Draft 两阶段 API](backend/docs/client-api/videos.md#seedance-25-draft样片转成片)：先用 `draft=true` 生成480p样片，再引用本站任务ID生成1080p成片。校验业务Key归属、成功状态、原渠道和7天有效期；两阶段独立记录真实Token，成片继承样片原始视频输入计价条件。海外渠道不自动开放，不新增环境变量；本地实现及模拟测试不代表已完成生产发布或付费验收。客户工具当前没有样片选择/升格按钮，可通过API调用。

![普通管理员概览](docs/screenshots/overview.jpg)

## 为什么使用 Star Proxy

- **一套客户 Key**：客户无需获取上游凭证，通过统一地址调用所属项目已开通的模型。
- **项目级隔离**：一个项目可签发多枚业务 Key，上游渠道按客户项目加密保存。
- **运营有据可查**：按 Key 查询调用日志，按项目控制额度、核对账单；未知用量不会被当作零成本。
- **分工清晰**：超级管理员管理安全、渠道和全局价目；普通管理员处理项目及日常业务。
- **素材完整闭环**：图片、视频、音频支持上传、登记、轮询、删除与失败清理。

技术栈：**Vinext / React / TypeScript · FastAPI / Python · SQLite · TOS · Docker Compose / Nginx**。

## 界面预览

以下 **16张截图**来自当前控制台真实组件的本地演示环境，使用虚构测试数据。账号、项目、邮箱、IP、价格和用量均不是生产数据或报价；掩码不是可用凭证。点击图片可查看大图。

### 普通管理员：业务运营

上方概览展示累计统计；初次加载使用占位符，不把未返回的数据显示为 0。

| 项目隔离 | 业务 API Keys |
|---|---|
| [![项目列表](docs/screenshots/projects.jpg)](docs/screenshots/projects.jpg) | [![业务密钥管理](docs/screenshots/api-keys.jpg)](docs/screenshots/api-keys.jpg) |
| 绑定真实ProjectName，区分显示名称与标识。 | 一项目多Key，支持绑定、启停及注销。 |

| 项目模型 | 模型价格 |
|---|---|
| [![模型与渠道绑定](docs/screenshots/project-models.jpg)](docs/screenshots/project-models.jpg) | [![只读模型价目](docs/screenshots/model-prices.jpg)](docs/screenshots/model-prices.jpg) |
| 为项目选择可用渠道、启用模型，查看任务与用量。 | 在整个目录中筛选价格，滚动时筛选栏保持可见。默认显示前 20 个模型，点击底部「展开全部」可一次查看所有匹配的模型。 |

只读价目按全平台近 7 天成功的模型请求次数降序排列，不计任务轮询和上游重试。次数相同时，所选账期已定价的模型优先，明确设置为零元也算已定价。

| 计费账单 | 额度与用量 |
|---|---|
| [![项目计费和月度账单](docs/screenshots/billing.jpg)](docs/screenshots/billing.jpg) | [![项目总额度与Key子额度](docs/screenshots/quotas.jpg)](docs/screenshots/quotas.jpg) |
| 月度结算比例、调整、确认、支付登记与导出。 | 限额、事件和TOS待清理对象；空值表示不限额。 |

| 调用日志 | 客户文档 |
|---|---|
| [![逐Key调用日志](docs/screenshots/call-logs.jpg)](docs/screenshots/call-logs.jpg) | [![内嵌接口文档](docs/screenshots/api-docs.jpg)](docs/screenshots/api-docs.jpg) |
| 从概览或 Key 目录定位调用日志，按路径、模型、结果和时间筛选。CSV 导出该 Key 近 30 天的全部日志。 | 按供应商和模型分类，支持独立阅读、搜索和下载HTML。 |

### 超级管理员：七个独立目录

安全功能不再堆在一个长页面；各菜单按需读取自身数据，切换页面不会自动保存草稿。

| 安全管理 | 管理员账号 |
|---|---|
| [![TOTP和登录会话](docs/screenshots/admin-security.jpg)](docs/screenshots/admin-security.jpg) | [![管理员账号管理](docs/screenshots/admin-users.jpg)](docs/screenshots/admin-users.jpg) |
| TOTP换绑、登录策略、告警和会话撤销。 | 创建普通管理员，交付一次性密码，管理账号状态。 |

| 供应商渠道 | 全局模型价目 |
|---|---|
| [![供应商渠道](docs/screenshots/provider-channels.jpg)](docs/screenshots/provider-channels.jpg) | [![全局价目维护](docs/screenshots/global-rates.jpg)](docs/screenshots/global-rates.jpg) |
| 项目级凭证加密、名称修改、测试、轮换与启停。 | 按账期维护价格档位，区分未定价与零元。 |

| 磁盘与邮件 | 备份与恢复 |
|---|---|
| [![磁盘规则与多邮箱配置](docs/screenshots/disk-email.jpg)](docs/screenshots/disk-email.jpg) | [![SQLite备份与恢复](docs/screenshots/backups.jpg)](docs/screenshots/backups.jpg) |
| QQ、163等预设，多套发件账号与多个收件人。 | 自动备份、完整性校验、回滚点与安全确认。 |

<details>
<summary>安全审计截图</summary>

![管理员安全审计](docs/screenshots/admin-audits.jpg)

记录登录、账号变更和敏感操作，用于追溯，不向普通管理员开放。

</details>

截图来源及隐私规范见 [截图说明](docs/screenshots/README.md)。

## 核心能力

| 模块 | 能力 | 边界 |
|---|---|---|
| 客户与Key | 火山ProjectName校验、项目隔离、多Key、启停和子额度 | Bearer Key与管理员Session不能互相替代 |
| ToC 自助工作台 | 邮箱账户、模型比价与接入示例、多个业务 Key、按模型或 Key 查询用量 | 独立客户Session仅访问 `/api/customer/*`；余额由管理员手动发放 |
| 模型中转 | 火山方舟、DeepSeek 官方、BytePlus ModelArk、豆包语音、MaxModel、阿里百炼、MiniMax、ModelTop等适配 | MaxModel 有 113 个静态目录模型；阿里百炼开放当前可调用的 11 个同名模型；未绑定可用渠道的项目模型不可调用 |
| 多模态API | Chat、Responses、图片、异步视频、向量、语音合成/识别和音频生成 | 按模型能力选接口，不是全模型全协议兼容 |
| 素材 | 图片/视频/音频、URL登记、素材组、TOS中转及清理 | 上传与登记分两步，assetId不代表已可用 |
| 风控 | QPM、写并发、每日上传量、素材数、存储及项目/Key额度 | 查询QPM超量告警，写QPM可拒绝；空额度默认不限额 |
| 账单 | 真实成功用量、月度价格、结算比例、调整、确认、CSV与打印 | 不是充值钱包，支付登记不是支付交易，账单不是发票 |
| 运维 | TOTP、角色分离、审计、会话、备份、磁盘告警与邮件重试 | 单实例SQLite，不宣称共享SQLite多实例安全 |

### 渠道与任务

模型厂商和渠道接入类型分别展示。管理接口见 [项目模型渠道组](backend/ADMIN_MODEL_CHANNELS.md) 和 [供应商渠道容量管理](backend/ADMIN_PROVIDER_CHANNELS.md)。

普通管理员在「项目模型」中可点击模型名称查看能力、价格和接入示例，按「可启用」或「缺少渠道」筛选，选择兼容渠道后点「保存并启用」。使用「客户视角预览」可按项目默认渠道或项目内的业务 Key 核对可见模型，无需输入密钥或发起推理。

- 同一项目模型可配置多个兼容渠道和权重；每个请求仅在可用且能力兼容的渠道中按相对权重随机选择。连续渠道故障会触发临时冷却，默认三次故障、冷却 60 秒，届时由一个真实业务请求试探恢复；供应商凭证被拒绝（HTTP 401）计入故障。仅能确定上游尚未受理的连接故障会自动切换其他渠道，结果未知、读取/写入超时、HTTP 401/429/5xx 和已输出内容的流式请求不会因此重复发送。
- 渠道组默认手动权重；普通管理员可选择自动模式，以手动权重为基准，按最近 60 分钟的已知成功率和响应时长调整，按需每 60 秒刷新。少于 20 次已知结果或统计失败时使用基准，调整系数限制为 0.5–2 倍；界面显示评分与当前配置比例。
- 超级管理员可按供应商渠道配置共享 QPS 与最大并发，限制跨该渠道所有模型和同项目业务 Key 生效；空值表示不限制。选路会在有容量的健康兼容渠道之间沿用现有权重，全部满载时立即返回 `429 provider_channel_capacity_limited` 与 `Retry-After`。容量状态仅在单进程内共享，不能通过增加 worker 或 API 副本扩容。
- 销售价按模型、计量维度和生效账期设置，项目折扣另行应用；官方渠道价格仅供参考。旧价目存在多套候选时需由管理员选择，确认前用量待核算。
- 平台计量切换生效后，客户 usage 与销售账单共用固定版本的本地 Token/媒体计量结果；供应商 usage 仅作后台诊断。平台无法测量或缺少有效销售价时进入待核算；已确认账单不修改。
- 凭证使用独立主密钥加密；客户不能覆盖供应商、渠道、Base URL、项目或真实上游模型ID。
- 异步任务固定提交时的渠道、凭证版本及模型，轮换凭证不破坏旧任务查询。
- 图片和视频支持 `Idempotency-Key`：同Key同请求复用结果，同幂等键不同请求体返回 `409`。
- 新生成的图片、视频和音频结果直接返回供应商 HTTPS URL，不自动转存 TOS；URL 域名和签名参数可能可见，有效期由供应商决定。服务端计量读取失败不会删除结果 URL，相关用量保持待核算。历史 `/v1/media/{token}` 链接仍可访问至过期。

### 素材与用量

素材支持 `Image / Video / Audio`，按真实内容校验，不只信任扩展名或MIME。`uploadId`登记检查项目、Key、URL、类型和消费状态。素材需轮询至 `Active` 再用于生成；`asset://` 不应假定可跨供应商复用。

计费默认关闭，只归集本地真实成功用量。缺少用量或单价时保留“待计价”，不会按0元结算。金额采用整数微元和十进制运算；确认后冻结明细，迟到用量进入下一开放账期。详见 [账单接口](backend/ADMIN_BILLING_API.md)。

## 系统架构

```text
内部管理员 ─> 管理控制台 ─ Session + CSRF ─┐
ToB客户程序 ───────────── Bearer业务Key ──┐
ToC工作台   ── 客户Session ─ /api/customer ─┼─> HTTPS网关 ─> FastAPI
ToC客户程序 ───────────── Bearer业务Key ──┘                  ├─ 项目 / Key / 额度 / 日志
                                                         ├─ 渠道 / 模型 / 任务 / 计费
                                                         ├─ 火山素材库 / TOS
                                                         └─ SQLite / 备份 / 磁盘告警

微信支付 ─ POST /minidrama/payments/callbacks/wechat
         └─ 网关透明代理 ─> LocalMiniDrama（验签、解密与订单）
```

| 运行单元 | 位置 | 职责 |
|---|---|---|
| 内部控制台 | `app/` | 超管和普通管理员的独立工作台 |
| 后端API | `backend/` | 接口、管理认证、数据和后台维护 |
| 可选客户工具 | `user-portal/` | 使用业务Key的素材、视频和模型调试界面 |
| ToC 自助工作台 | `toc-portal/` | 用户注册、模型广场、Key 与余额管理 |
| HTTPS网关 | `deploy/volcengine/` | TLS、同源代理和外部支付回调转发 |

客户可以直接用API批量接入，不需要打开客户工具。内部控制台用于管理，不能把管理员Cookie交给客户调用业务接口。

## 快速开始

### 一条命令试用全站

安装 Node.js 22.13 或更高版本、npm、uv 和 Python 3.11+。在仓库根目录的交互终端执行以下命令，Windows PowerShell 可用 `npm.cmd run local`。

```bash
npm run local
```

首次运行会安装依赖并构建前端。服务只监听 `127.0.0.1:3818`，需要换端口时使用 `npm run local -- --port 3918`。同一版本构建完成后可用 `npm run local -- --skip-build`。模拟库在 Windows 的 `%LOCALAPPDATA%\StarProxy\sandbox` 或 Linux 的 `~/.local/share/star-proxy/sandbox`。本机模式不向云端发送短信、邮件或生成请求。不要把终端重定向到文件。

1. 打开 [公开首页](http://127.0.0.1:3818/workspace/)，浏览模型并比较价格。在 [个人工作台](http://127.0.0.1:3818/workspace/app/) 选择手机验证码，使用测试号码 `13800000000`。每次验证码只显示在启动终端。
2. 打开 [管理控制台](http://127.0.0.1:3818/)，使用 `owner` 和终端随机生成的初始密码。首次改密、设置 TOTP 后创建普通管理员，再用该账号登录并完成改密。
3. 普通管理员在客户余额页面给刚才的测试账户发放体验额度。回到个人工作台创建密钥，在安全设置中检查来源 IP 和到期时间。用本机密钥登录 [模型测试](http://127.0.0.1:3818/lab/) 发送模拟对话，或使用快速接入示例向本地 `/v1/chat/completions` 调用 `glm-5.2`，查看用量和余额。模拟上游仅提供 Chat 响应，目录中的其他型号供浏览。
4. 在密钥设置里轮换，再检查账号安全记录。按 Ctrl+C 停止。再次执行 `npm run local` 可继续使用同一份模拟数据。需要临时体验可改用 `npm run demo`，退出后会清除当次数据。`npm run verify:local` 能在临时库自动验收主要流程。正式服务的配置见下文，[火山引擎部署包说明](deploy/volcengine/README.md) 涵盖初始化、发布和回滚。

### 1. 环境准备

- Node.js `>=22.13.0`，npm。
- Python `>=3.11`，推荐使用 `uv`；后端容器使用Python 3.12。
- `ffprobe`和`ffmpeg`：音视频校验及相关测试所需，后端Docker镜像已安装FFmpeg。
- 按使用范围准备火山AK/SK、TOS及供应商服务权限。

以下本地命令使用PowerShell。已有配置时不要重复复制覆盖；完整字段见 [后端配置样例](backend/.env.example)。

### 2. 启动后端

```powershell
cd backend
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
uv sync --extra test
```

按需求编辑本地配置：

| 配置 | 用途 |
|---|---|
| `DATABASE_PATH` | SQLite持久化位置 |
| `ADMIN_COOKIE_SECURE / TOC_COOKIE_SECURE` | 本机 HTTP 设为 false，生产 HTTPS 必须为 true |
| `ADMIN_IP_ALLOWLIST` | 管理 API 的来源 IP 或 CIDR 白名单，空值沿用原来的开放来源策略 |
| `TRUSTED_PROXY_CIDRS` | 允许覆盖来源地址的直连网关，直连开发时留空 |
| `TOC_SHARED_PROJECT_NAME / TOC_PUBLIC_BASE_URL` | 个人工作台专用资源项目和实际同源根地址 |
| `TOC_SMS_* / TOC_EMAIL_*` | 火山引擎短信或独立事务邮件。启用任一种后才开放对应登录方式 |
| `VOLCENGINE_ACCESS_KEY / VOLCENGINE_SECRET_KEY` | 素材和真实项目校验，仅服务端使用 |
| `TOS_*` | 文件中转 |
| `MODEL_CHANNEL_FAILURE_THRESHOLD` | 项目模型渠道连续故障阈值，默认 3，范围 1～100 |
| `MODEL_CHANNEL_COOLDOWN_SECONDS` | 渠道故障冷却秒数，默认 60，范围 1～86400 |
| `PROVIDER_CREDENTIAL_ENCRYPTION_KEY` | 凭证独立主密钥；留空使用持久化密钥文件 |

模型中转始终开启，旧配置 `MULTI_PROVIDER_ENABLED` 不再控制访问。升级前请检查已启用项目的模型和渠道：此前依靠旧开关关闭中转的项目，在升级后可能允许有效业务 Key 调用已启用的模型。回滚到旧版本前请核对旧开关及项目权限；供应商凭证主密钥必须继续单独保存，详见 [部署说明](backend/DEPLOYMENT.md)。

首次初始化唯一超级管理员，再启动服务：

```powershell
uv run python -m scripts.platform_setup --prepare
uv run python -m app.admin_cli create --username admin --display-name "系统管理员"
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

初始密码只显示一次；首次登录需改密并绑定TOTP，不要把密码、二维码或恢复码写入README或Git。

### 3. 启动内部控制台

另开终端，在仓库根目录执行：

```powershell
Copy-Item .env.example .env.local
npm ci
npm run dev -- --host 127.0.0.1 --port 3001
```

打开 `http://localhost:3001`。管理请求固定访问同源 `/api/internal/*`；开发代理默认指向 `http://127.0.0.1:8000`，可用 `CONSOLE_API_PROXY_TARGET` 调整。`NEXT_PUBLIC_API_BASE_URL` 只是业务接口调试地址，不用于管理员跨域认证。

### 4. 启动 ToC 工作台（可选）

无需登录即可访问首页、公开模型和接入文档。开放账户功能时，先配置 `TOC_SHARED_PROJECT_NAME` 和 `TOC_PUBLIC_BASE_URL`（本地开发填 `http://127.0.0.1:3003`），并按 [后端部署指南](backend/DEPLOYMENT.md) 准备独立事务邮件或火山短信。普通管理员创建专用项目，超级管理员准备渠道和模型销售价，普通管理员再配置模型渠道组并发放账户余额。此项目不能绑定企业 Key 或启用 B2B 月结。

```powershell
cd toc-portal
npm ci
npm run dev
```

本地根路径 `http://127.0.0.1:3003/` 是公开产品首页；登录和工作台位于 `http://127.0.0.1:3003/workspace/app/`，开发文档位于 `http://127.0.0.1:3003/workspace/docs/`。生产公开首页为 `https://api.example.com/workspace/`，工作台为 `/workspace/app/`，文档为 `/workspace/docs/`。邮箱验证和密码重置仍使用 `/workspace/verify-email` 与 `/workspace/reset-password`。用户创建的完整 Key 只展示一次。启用条件、邮件与回滚步骤见 [部署说明](backend/DEPLOYMENT.md#toc-自助工作台前置条件) 和 [工作台 README](toc-portal/README.md)。

### 5. 接入第一个 ToB 客户

1. 在火山创建客户项目，取得真实ProjectName，并开通对应上游权限。
2. 普通管理员在本系统创建项目，服务端校验该火山项目确实存在。
3. 超级管理员进入“供应商渠道”，为该客户录入上游凭证。
4. 普通管理员在“项目模型”配置渠道组及权重并启用模型，设置约定额度和可选计费规则。
5. 生成并安全交付业务Key、API地址和接口文档。项目下现有有效Key共享已开通模型权限。
6. 客户先查询模型再调用；真实生成会消耗上游额度，必须经过授权。

BytePlus和ModelTop使用各自平台的独立Key，不复用国内方舟Key。ModelTop当前只接入三款GPT Image图片模型；Seedance视频使用其他已支持渠道。映射、权限及计价见 [BytePlus](backend/BYTEPLUS_MODELARK.md)、[ModelTop](backend/MODELTOP_RELAY.md) 和 [方舟目录](backend/VOLCENGINE_MODEL_CATALOG.md)。

<details>
<summary>可选：启动客户工具</summary>

```powershell
cd user-portal
Copy-Item .env.example .env.local
npm ci
npm run dev
```

默认地址 `http://localhost:3002`，只使用业务Key。详见 [客户工具说明](user-portal/README.md)。生产客户工具当前关闭，不应为更新控制台而重新启用。

</details>

## 客户接入

完整契约见 [客户API](backend/CLIENT_API.md) 或 [HTML阅读版](backend/CLIENT_API.html)。以下Bash示例只查询目录和价格，不生成媒体：

```bash
export BASE_URL="https://api.richbest.cn"
export API_KEY="替换为管理员签发的业务Key"

curl "$BASE_URL/api/auth/me" -H "Authorization: Bearer $API_KEY"
curl "$BASE_URL/v1/models" -H "Authorization: Bearer $API_KEY"
curl "$BASE_URL/v1/pricing" -H "Authorization: Bearer $API_KEY"
```

| 能力 | 入口 |
|---|---|
| 对话 / Responses | `POST /v1/chat/completions`、`POST /v1/responses` |
| 图片 | `POST /v1/images/generations` |
| 视频创建、查询、取消 | `/api/v3/contents/generations/tasks*` |
| 文本与多模态向量 | `/v1/embeddings`、`/v1/embeddings/multimodal` |
| 语音合成、异步识别、音频生成 | `/v1/audio/*` |
| 素材上传、登记与管理 | `/api/asset/*`、`/api/asset-group/*` |

使用 `/v1/models` 返回的公开id，不猜测上游Model ID。专用翻译模型不能一律按流式Chat调用。

MaxModel 当前完整模型 ID、厂商组、endpoint 及阿里百炼同名模型能力见[模型目录](backend/MAXMODEL_MODEL_CATALOG.md)。

模型 QPS 限流默认开启，按项目、API Key、模型和操作隔离。文本/向量默认 5 QPS，Lite/Mini/Flash/Fast 变体 10，图片/语音 2，视频创建 1，异步查询 5，任务取消 2；普通管理员可在“模型限流”页面按 Key 调整，硬上限分别为文本/向量 50、图片/语音/查询/取消 20、视频创建 10 QPS。本地 429 会返回 `Retry-After`，客户端应按该值等待；限流不代表供应商账号配额。限流器只在一个 API 进程的内存中运行，监控按分钟聚合保留 30 天，进程重启后瞬时桶从满额开始。详细规则见[客户 API 错误说明](backend/docs/client-api/errors.md#模型-qps-限流)和[部署影响](backend/DEPLOYMENT.md#模型-qps-限流)。

长耗时生成不能套用30秒总超时。断线不代表未执行；图片/视频应保留业务Key、原请求体及原 `Idempotency-Key`，不要换键自动重试。见 [错误与安全重试](backend/docs/client-api/errors.md)。

## 安全与运维

### 认证与角色

- 管理员使用HttpOnly Session和CSRF；业务接口只接受Bearer业务Key。旧共享管理员令牌不具备权限。
- 超管由CLI初始化，控制台只能创建普通管理员。禁用、改密、重置和换绑按规则撤销相关会话。
- 手机先安装可信Authenticator。TOTP确认换绑前旧设备有效；确认后旧验证器和旧恢复码失效，新恢复码只显示一次。
- 免TOTP登录默认关闭，开启需密码、新动态码及风险确认，不取消敏感操作原有再认证。
- `ADMIN_IP_ALLOWLIST` 作用于全部管理接口，包括登录。超级管理员可查看服务识别的当前来源和生效规则，修改由服务器端完成。
- 个人用户管理自己的 Key，普通管理员为业务 Key 签发和轮换，可叠加个人 Key 的访问限制。两方白名单都配置时必须同时满足，有效期取较早时间。轮换立即废止旧密钥，保留 Key ID、权限、配额与用量。
- 供应商凭证和SMTP授权码不回显；浏览器不持久化管理Secret。

### 下游密钥与异常使用

普通管理员打开 **风险告警** 可查看多网段共用、反复被拒、短时批量生成、跨 Key 批量生成和持续批量生成。新请求完成后由后台检测，默认每 5 分钟复查近 24 小时。每个客户、环境、应用应单独签发 Key。企业客户在同一项目中使用相同的客户编号，例如 `C-1001`。旧 Key 可以在访问设置中补登一次。没有编号时只能按单把 Key 追踪。个人 Key 自动关联账户 ID。

升级后，旧 Key 轮换或注销即失效。日志模块在 30 天内可通过单独的不可逆标记将被拒的调用关联到旧版本。运营人员能区分旧应用未更新和新 Key 的使用记录，旧告警无法停用新版本。

1. 发放前确认允许使用的应用、模型、出口网段和批处理规模，按需设置白名单、有效期、QPS 与项目额度。客户编号只用于归属和检测，不授予模型权限。
2. 收到提醒时，先看命中请求、Key 版本、网段与真实用量，再核对客户授权。代理、云服务出口和正常评测都会影响判断，网络和流量特征无法单独证明转售、训练用途或最终操作者身份。
3. 发现泄露可重新验证管理员密码并停用对应版本。个人密钥由用户自行轮换，已停用时需签发新 Key。未确认前可先核实白名单。处理后记录结果，超级管理员可在安全审计中查看处置操作。

默认仅站内提醒。需要无人值守通知时，配置专用的 HTTPS 接收端和独立签名密钥。规则、通知重试、保留期限、升级与回滚见[风险排查运维说明](backend/DEPLOYMENT.md#业务-key-风险排查)。

### 备份、邮件与日志

- SQLite及管理员审计默认每24小时备份，保留30组。恢复前校验、建立回滚点和维护锁；恢复成功撤销全部管理Session。
- `admin_totp.key`、`provider_credentials.key`、`smtp_settings.key`或对应部署Secret需分别安全备份，数据库快照不能代替主密钥备份。
- 磁盘采样由后端独立运行；默认预警/严重/紧急80%/90%/95%、恢复线75%，告警去重、升级、恢复和失败重试均由后台执行。
- “磁盘与邮件”支持QQ、163、126、Yeah及自定义SMTP，最多10套发件账号、其中一套生效，最多50个混合服务收件人。SMTP授权码不是登录密码；原账号编辑留空可保留授权码。
- 邮箱编辑是草稿，保存后才生效。测试邮件会真实发送；旧配置迁移及密钥保护见 [部署说明](backend/DEPLOYMENT.md#5-控制台连接)。只发送磁盘告警，不发送登录邮件。
- 邮箱绑定可选：可删除所有发件邮箱或收件人并保存，系统自动停用邮件通知，磁盘监控继续运行。保存仍需超级管理员当前密码；重新绑定后需主动开启邮件通知。
- 近 30 天调用明细按请求 ID 和 Key 查询。新记录不存提示词、模型回复、原始 User-Agent、查询参数或动态路径。旧正文在列表和导出中隐藏，旧库和备份仍需按敏感数据保管。累计请求和异常不随明细过期归零。

### 控制台加载

项目、Key、概览和额度区域分别处理响应，慢接口不阻止已成功列表显示。退出或重新登录会阻止旧请求回填。最近请求按倒序rowid取8条，避免在大日志表上先排序全部命中记录；不改变累计口径与鉴权。

## 生产部署

按 [火山引擎单机部署指南](deploy/volcengine/README.md) 核对 [Compose](deploy/volcengine/compose.yaml)、持久卷、密钥及 TLS。详细运维要求见 [后端部署说明](backend/DEPLOYMENT.md)。域名沿用 `api.richbest.cn`，公网 HTTPS 走 443，辅助入口 8088 默认只绑定本机。

### 游客访问与 SEO

SEO（搜索引擎优化）帮助搜索引擎理解公开页面，让用户通过搜索找到模型和接入文档。构建时为 `/workspace/`、`/workspace/models/`、`/workspace/docs/` 输出完整 HTML、独立标题与摘要、规范链接、Open Graph 和 JSON-LD，并生成 `/robots.txt` 与 `/sitemap.xml`。实时价格仍由公开目录接口提供。管理控制台、登录与个人工作台标记为 `noindex`，访问控制由后端独立执行。收录时间与排名由搜索引擎决定。参见 [Google 搜索中心](https://developers.google.com/search/docs/fundamentals/seo-starter-guide?hl=zh-cn)。

发布顺序：**本地测试 → 一致性备份和密钥保护 → 新Release构建 → 隔离预检 → 只替换变更服务 → 健康与鉴权检查 → 必要时平滑reload网关 → 保留回滚点。**

- HTTPS网关提供控制台、业务API及健康检查；管理端保持同源，生产Cookie必须Secure。
- 模型中转始终开启，系统不会自动为客户创建渠道或绑定模型。
- 渠道组可选择手动或自动权重。自动模式按项目、模型、操作和响应模式分别评分：流式使用首字耗时，非流式使用完整响应耗时，异步任务使用提交耗时；最近 60 分钟内每个渠道须同时具备 20 条已知结果和 20 条有效耗时，且至少两个渠道达标。正常刷新每 60 秒最多变动上次系数的 20%；样本不足或统计失败立即回退手动基准。该快照仅在单进程内生效，重启后从基准开始，旧控制台需与后端同步升级；详情见 [渠道组管理接口](backend/ADMIN_MODEL_CHANNELS.md)。
- 供应商渠道可配置跨模型和同项目 Key 共享的 QPS/并发上限；全部健康兼容渠道满载时返回本地 429 与整数秒 `Retry-After`。容量协调器是单进程内存状态，部署必须保持单 worker、单 API 副本；详情见 [容量运维说明](backend/ADMIN_PROVIDER_CHANNELS.md)。
- 持久卷覆盖数据库及独立密钥；当前采用单实例SQLite，不能直接共享文件横向扩容。
- API发布前排空在途生成及后台生图；不能把前端断线当作供应商取消。
- 只更新控制台时不重建API或客户工具；API更新保留项目、Key、渠道、邮件和历史账单。
- 微信支付回调只透明代理到LocalMiniDrama，本系统不验签、不解密、不处理订单。回调不能要求控制台登录；见 [回调契约](deploy/volcengine/MINIDRAMA_WECHAT_CALLBACK_PLAN.md)。

旧版镜像和切换记录已移至 [历史发布记录](docs/DEPLOYMENT_HISTORY.md)，避免把某天版本误写成永久的生产现状。

## 测试与开发

```powershell
# 仓库根目录：后端覆盖率 + 控制台单测/SSR + lint
npm run test:all

# 分项检查（根目录）
npm test
npm run lint
npm run build

# 后端（独立终端）
cd backend
uv run --extra test pytest --cov=app --cov-branch --cov-report=term-missing --cov-fail-under=90
```

客户工具另在 `user-portal` 目录执行 `npm test`；ToC 工作台在 `toc-portal` 目录执行 `npm test`。自动测试必须使用临时SQLite、MockTransport、模拟TOS和SMTP，不能访问真实上游或发送真实邮件。覆盖率门槛90%，音视频测试需FFmpeg工具。

文档能力校验前运行 `npm ci --prefix tools/client-docs`。`npm run docs:build`生成HTML及控制台静态文档；`npm run docs:check`检查同步与链接，`npm run docs:test`验证阅读器。详见 [文档工具](tools/client-docs/README.md)。

## 文档导航

### Vega 统一渠道

同一个腾讯云 TokenHub 渠道使用 API Key，支持 Vega Video Lite、三款 Vega-Image，以及已映射的 DeepSeek、GLM 和 Seedream 模型。其余四款视频与三款Vega-VL停止新请求；切换前任务、资源及账单保留原渠道归属；未完成的云点播任务不再查询，返回410。图片和视频结果直接返回 TokenHub 的 HTTPS 地址，有效期由供应商决定；服务器无法读取媒体计量时任务仍成功、用量待核算。

- `.env` 无 Vega 专属新增项；超级管理员在“供应商渠道”选择 Vega 并填写 TokenHub API Key。不要重新生成已有的 `PROVIDER_CREDENTIAL_ENCRYPTION_KEY` 或 `provider_credentials.key`。
- 普通管理员为项目选择 Vega 渠道并启用模型，客户使用业务 Key。视频使用 `/api/v3/contents/generations/tasks`；图片推荐 `/v1/images/tasks` 创建和查询，也支持 `/v1/images/generations` 同步兼容。腾讯云点播渠道及其素材/活体接口已移除；旧路径返回410。
- 图片按实际返回张数计量；未返回计费所需用量时进入待核算。TokenHub 供应商成本不沿用旧云点播价格，已配置的客户销售价保留。
- 平台切换生效后，模型响应、后台用量和客户销售账单使用同一套本地 Token 与媒体计量；供应商 usage 只保留为诊断数据，不影响客户用量和价格。
- 腾讯云 TokenHub 渠道使用 API Key；可用模型及参数限制见渠道接入说明。渠道“测试”不会自动发起付费生成。成功视频按本地可访问媒体测量实际时长；不可安全测量时保留成功任务并待核算，不按请求时长替代；云点播请求入口已移除，旧路径统一返回410。

客户参数和示例见 [TokenHub Vega视频](backend/docs/client-api/vega.md)、[TokenHub Vega图片](backend/docs/client-api/vega-image-vl.md)，渠道配置与历史数据边界见 [Vega接入说明](backend/VEGA_RELAY.md)。已配置的客户销售价保留；视频真实秒数及TokenHub供应商成本不作估算。

| 我需要… | 文档 |
|---|---|
| 客户字段、示例与错误码 | [客户API](backend/CLIENT_API.md) · [HTML](backend/CLIENT_API.html) · [模型中转](backend/MODEL_RELAY_API.md) |
| 模型映射与验收 | [方舟目录](backend/VOLCENGINE_MODEL_CATALOG.md) · [BytePlus](backend/BYTEPLUS_MODELARK.md) · [ModelTop](backend/MODELTOP_RELAY.md) |
| 项目计费与账单 | [计费API](backend/ADMIN_BILLING_API.md) |
| 部署和配置 | [生产部署](backend/DEPLOYMENT.md) · [后端样例](backend/.env.example) |
| 漫剧及回调对接 | [RichiDrama](backend/RICHIDRAMA_RELAY_ALIGNMENT.md) · [回调网关](deploy/volcengine/MINIDRAMA_WECHAT_CALLBACK_PLAN.md) |
| 额度及设计方案 | [额度与素材账本](backend/RISK_CONTROL_PLAN.md) · [多供应商设计](backend/MULTI_PROVIDER_RELAY_PLAN.md) |
| 前端及截图维护 | [客户工具](user-portal/README.md) · [截图说明](docs/screenshots/README.md) |
| 发布历史与开发约定 | [发布记录](docs/DEPLOYMENT_HISTORY.md) · [AGENTS.md](AGENTS.md) |

设计计划只是历史方案，当前行为以代码、测试、示例配置及客户API契约为准。

---

结构调研参考：[New API](https://github.com/QuantumNous/new-api)的截图及能力分区、[One API](https://github.com/songquanpeng/one-api)的部署与使用导航、[Portkey Gateway](https://github.com/Portkey-AI/gateway)的最短接入路径。只借鉴信息组织，不移植其他项目的功能承诺或许可声明。
