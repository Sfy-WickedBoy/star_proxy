# 公网 API 服务器部署

此目录是可独立部署的 FastAPI 服务。使用火山引擎单机部署包时，请先看 [发布、检查与回滚流程](../deploy/volcengine/README.md)。部署包从发布目录之外的 `shared/backend.env` 加载配置。

## 1. 配置

仓库根目录及后端目录的独立 Compose 默认仅将 API 发布至 `127.0.0.1:8000`。如需外部代理接入，请核对防火墙与可信代理后指定 `API_BIND_ADDRESS`。火山部署包通过网关转发，不发布 8000。

独立开发环境可从 `.env.example` 创建 `.env`，保留已有配置并按需填写下列参数。

- `VOLCENGINE_ACCESS_KEY`、`VOLCENGINE_SECRET_KEY`
- `TOS_BUCKET`、`TOS_PUBLIC_BASE_URL`（需要文件中转时）
- `ADMIN_COOKIE_SECURE=true`
- `CORS_ORIGINS=https://你的用户门户域名`

### ToC 自助工作台前置条件

个人工作台使用 `TOC_SHARED_PROJECT_NAME` 和 `TOC_PUBLIC_BASE_URL`，并至少启用一种登录方式。地址应填写 HTTPS 根地址，不含 `/workspace/` 路径。生产环境使用 `TOC_COOKIE_SECURE=true`。`GET /api/customer/auth/methods` 只返回当前可用的方式。公开首页、文档、模型广场和 `GET /api/public/models` 不要求登录。

- 邮箱登录需要单独的 `TOC_EMAIL_SMTP_*` 和 `TOC_EMAIL_FROM`。注册验证和密码找回与磁盘告警邮件使用独立配置。
- 中国大陆手机号登录需要 `TOC_SMS_ENABLED=true`、`TOC_SMS_ACCESS_KEY`、`TOC_SMS_SECRET_KEY`、`TOC_SMS_ACCOUNT`、`TOC_SMS_SIGN`、`TOC_SMS_TEMPLATE_ID`、`TOC_SMS_TEMPLATE_VARIABLE` 和 `TOC_SMS_HMAC_KEY`。变量名默认 `code`。专用短信密钥只授予发送所需权限，签名、模板和短信账号必须已审核可用。参见 [火山引擎 SendSms](https://docs.volcengine.com/docs/sms-service/send-sms-send-sms-1?lang=zh) 和 [签名说明](https://docs.volcengine.com/docs/sms-service/call-method?lang=zh)。
- 短信验证码为 6 位数字，5 分钟有效，最多尝试 5 次。单号间隔 60 秒，每小时 5 次、滚动 24 小时 10 次。每个来源地址每小时 20 次，站点滚动 24 小时上限由 `TOC_SMS_DAILY_LIMIT` 指定，默认 500。发送失败占用频控额度，避免超时重复发送。
- 手机号首次验证创建零余额账户。已有邮箱用户应从账号安全页绑定，提交当前密码和单独的绑定验证码，成功后其他设备会话失效。不同账户不会自动合并。数据库保留脱敏号码和 HMAC 摘要，切勿替换、丢失或复用至少 32 个随机字符的 HMAC 密钥。

`TOC_SHARED_PROJECT_NAME` 必须指向已在本地控制台创建并验证过的**平台专用项目**。该项目不得关联任何 ToB API Key，也不得在当前或未来账期启用 B2B 月结，否则 ToC 启动就绪检查会关闭工作台；已有 ToB 项目和调用不受影响。平台管理员仍通过现有项目模型渠道组统一控制 ToC 可用模型。

工作台未就绪时不接受新注册、登录或新 Key 申请。已有账户和 Key 保留，关停登录不会自动吊销已签发的密钥。要停止账户的访问，由超级管理员执行账户停用，或由运营管理员禁用相关 Key。账户体验额度由普通管理员手动发放。

多供应商模型中转始终开启，旧配置 `MULTI_PROVIDER_ENABLED` 不再控制功能。升级后，原先依靠该开关关闭中转的环境中，已启用且有可用渠道的项目模型将可由有效业务 Key 调用；升级前应检查项目权限。回滚到旧版本前需重新核对旧开关及模型访问状态。如果没有通过部署 Secret 提供 `PROVIDER_CREDENTIAL_ENCRYPTION_KEY`，服务会在 SQLite 同目录自动生成 `provider_credentials.key` 并在后续启动时自动加载。该密钥不得复用 `ADMIN_TOTP_ENCRYPTION_KEY`，不得写入仓库、镜像或日志。生产环境仍推荐使用部署 Secret；使用自动密钥文件时必须确认数据库目录位于持久卷。SQLite 备份只包含供应商凭证密文，不包含主密钥；灾备时必须分开保管并同时恢复，否则已有渠道凭证无法解密。

新增静态服务 `toc-workspace` 发布 `toc-portal/` 的生产构建。HTTPS 网关将 `/workspace/` 转发到该服务，将 `/api/customer/*` 同源转发到 API 并强制禁止缓存；管理员接口、业务 API、控制台根路径和微信支付回调仍走各自原路由。Compose 启动顺序会等待该静态服务启动后再启动 `api-gateway`。ToC 浏览器会话不承担模型鉴权，客户模型请求仍使用独立业务 Key。

供应商渠道的 QPS/并发上限按渠道凭证跨模型和同项目有效业务 Key 共享。容量状态仅由当前 API 进程维护，不持久化；生产部署必须使用单个 API 副本和单个 Uvicorn worker。若所有健康且兼容渠道满载，客户请求收到本地 `429 provider_channel_capacity_limited` 和 `Retry-After`；管理字段、权限与降低上限后的行为见[供应商渠道容量管理](ADMIN_PROVIDER_CHANNELS.md)。

生产环境保持 `ENABLE_API_DOCS=false`。所有火山凭证只存在此服务器的环境变量中。管理员不再使用共享万能令牌，环境中不应继续配置 `CONSOLE_ADMIN_TOKEN`。

对于火山部署包，`station.py init` 在首次安装时生成互相独立的密钥。旧库必须沿用配套密钥。API 启动后，在交互式服务器终端执行 `python3 deploy/volcengine/station.py owner`，仅新库需要。独立运行后端时，在 `backend/` 下使用以下命令。

```bash
uv run python -m app.admin_cli create --username admin --display-name "系统管理员"
```

命令仅显示一次随机初始密码。首次登录必须改密并绑定 TOTP，恢复码也只显示一次。系统只允许一个由 CLI 初始化的 `super_admin`，负责账号、安全、备份、渠道凭据和全局价目。超级管理员创建普通 `admin`，由普通管理员处理项目、API Key、额度与账务。

独立运行时如需显式设置 TOTP 加密密钥，首次创建管理员前使用 `python -m app.admin_cli generate-totp-key` 并将输出安全保存至 `ADMIN_TOTP_ENCRYPTION_KEY`。禁止记录到日志或仓库。留空时单机会在数据库同目录生成 `admin_totp.key`，须单独加密备份。超级管理员遗失密码时运行 `python -m app.admin_cli reset-password --username admin`，验证器和恢复码均遗失时运行 `python -m app.admin_cli reset-totp --username admin`。命令须在使用原数据库和密钥的后端环境内执行，用户名改为实际值。

两种恢复操作都会撤销该超级管理员的全部旧会话，下一次登录必须重新完成安全设置。

超级管理员可在“安全管理 → TOTP验证器”切换本人账号的免TOTP登录策略，默认关闭。GET/PUT `/api/internal/admin/security/login-policy` 只接受超级管理员Session，写入仍校验CSRF、当前密码和新TOTP验证码；不能替其他账号设置。开启后密码登录不会被标记为已完成MFA，敏感操作原有再认证要求不变。修改会撤销其他会话并记录安全审计，保留当前已重新验证的会话。CLI `reset-totp` 同时关闭此策略。

该策略只通过数据库保存，不增加环境变量。启动时为 `admin_users` 幂等增加 `login_totp_bypass` 字段，默认0，存量和新账号均不会自动开启；重新初始化不覆盖已保存选择。部署前按原流程备份数据库与TOTP密钥，验证旧账号仍要求TOTP，再由管理员自行选择是否开启；不涉及客户API或邮件配置迁移。

已有有效登录会话时，不需要服务器操作：在控制台“安全管理 → TOTP验证器”中输入当前密码，扫描 10 分钟有效的新二维码并输入新验证码即可完成换绑，无需旧验证器验证码。确认前旧密钥不变；确认后系统废弃旧恢复码、撤销其他会话并一次性生成新恢复码。修改密码也只需校验当前密码，成功后全部登录会话失效。无法登录且设备和恢复码均遗失时仍使用上述 CLI 应急恢复。

## 2. 启动

火山引擎发布包使用仓库根目录下的工具。完成环境初始化、备份、停写和离线迁移后，再启动已构建镜像。完整步骤见 [火山引擎部署指南](../deploy/volcengine/README.md)。

```bash
python3 deploy/volcengine/station.py check
python3 deploy/volcengine/station.py start
```

API 保持单进程、单副本。工作台和网关需要同步发布。检查 `/workspace/`、`/workspace/models/`、`/workspace/docs/`、`/health` 以及管理和客户接口的 `Cache-Control: no-store`。仅升级静态服务后也要检查网关是否解析了新容器地址。

健康检查：

```bash
curl https://api.example.com/health
```

## 3. 对外暴露

使用 Nginx、Caddy 或云负载均衡器终止 HTTPS，再转发到容器的 `8000` 端口。用户业务接口为 `/api/asset-*`、`/api/asset-group/*`、`/v1/*` 和 Seedance 的 `/api/v3/contents/generations/tasks*`。ToC 工作台通过 `/workspace/` 同源发布，其邮箱、模型目录、Key、钱包和用量会话接口位于 `/api/customer/*`；客户模型调用仍走原业务 API。

`/api/internal/*` 使用服务端 Session、`HttpOnly` Cookie 和 CSRF 校验。控制台必须通过 HTTPS 提供，并把 `/api/internal/*` 同源反向代理到 API 容器；当前火山部署由 `https://api.richbest.cn/` 同时提供控制台页面和客户 `/api/*`，管理 Cookie 仅作用于 `/api/internal`。

仓库内的火山部署配置遵循以下边界：

- `edge` 是控制台的同源代理，并对所有管理响应强制 `Cache-Control: no-store`；
- `api.richbest.cn` 的 `/api/internal/*` 仅接受管理员 Session 和 CSRF，响应强制禁止缓存；
- `ADMIN_IP_ALLOWLIST` 在管理登录和会话校验前生效，默认留空。最多 64 个 IPv4、IPv6 或严格 CIDR，英文逗号分隔。超级管理员可从安全管理查看当前来源和生效名单。请保留服务器控制台恢复通道。
- 应用以直接连接地址为准，仅从 `TRUSTED_PROXY_CIDRS` 内的直连网关接受一条 `X-Real-IP`。网关必须覆盖该头。使用 `uvicorn app.main:app --no-proxy-headers`，后端 8000 端口不对外发布。多级代理需先在入口核实来源和地址重写，避免将所有客户识别为负载均衡器。
- 普通管理员通过 `GET/PUT /api/internal/apikey/{id}/access` 查询和更新 `allowedIps`、`expiresAt`，写入须附 `revision` 和 `currentPassword`。`POST /api/internal/apikey/{id}/rotate` 仅对启用的企业 Key 开放，要求同样的版本与口令。版本冲突返回 409，刷新后重试。个人 Key 只由本人轮换，用户侧规则无法覆盖管理限制。详见 [客户接口](docs/client-api/toc-workspace.md)。
- 超级管理员可按 `GET /api/internal/admin/audits?keysOnly=true&limit=100` 查看密钥操作，带上本页末项 ID 作为 `before` 继续。账户安全事件只向本人公开。密钥轮换保留 ID 与历史用量，明文仅在创建和轮换成功时返回一次。
- Cookie 的 `Secure` 属性在生产必须开启。本地纯 HTTP 验收时才临时设置 `ADMIN_COOKIE_SECURE=false`。
- `toc-workspace` 只提供静态资源，不保存账户或 API Key。`/api/customer/*` 的客户 Session Cookie 与 `/api/internal/*` 管理员 Cookie 相互隔离，工作台前端不会把完整业务 Key 写入浏览器持久存储。

### ToC 发布与回滚

- 发布前检查工作台专用项目、销售价、项目渠道、短信或事务邮件。共享项目不得包含 ToB Key 或启用 B2B 月结。生产开启 `TOC_COOKIE_SECURE=true`，`TOC_PUBLIC_BASE_URL` 必须是工作台实际访问的 HTTPS 根地址。
- 先用 `tools/verify_platform_local.py` 做本地联合验证，再按部署包步骤发布。验证同源响应、缓存头、静态资源和网关。支付路径的回归只用本地模拟上游。
- 静态页面异常时回到上一版 `toc-workspace` 镜像并重载网关。暂停个人注册与登录可清空 `TOC_SHARED_PROJECT_NAME`，或同时关闭短信和事务邮件后重启 API。停用入口前先核对仍有效的会话与密钥，按需撤销。保留 SQLite 账户、密钥、钱包和历史。

## 4. 持久化与扩容

默认数据库为挂载在 `/app/data` 的 SQLite，适合单实例部署。不能让多个容器共享同一个 SQLite 文件；需要多实例高可用时，应先把 API Key、项目和日志存储迁移到 PostgreSQL 等共享数据库。

### 模型 QPS 限流

模型 QPS 限流随 SQLite 幂等迁移创建配置和分钟聚合表，默认开启，不新增环境变量。上线前应根据近期开销日志评估各项目/Key 的模型调用峰值并告知客户：旧日志粒度不足以精确还原每秒 QPS，因此不能保证完整预测默认限流影响。基础默认值为文本/向量 5 QPS、快速变体 10、图片/语音 2、视频创建 1、异步查询 5、任务取消 2；普通管理员可在控制台按 Key 调整，最大值分别为 50、20、10、20、20 QPS（详见客户文档）。

限流桶使用 API 进程内存，生产必须保持一个 API 实例、一个工作进程；禁止用多个 Uvicorn worker 分摊同一业务流量。进程重启会清空瞬时桶并从满桶启动，短时间内可能接受一个桶容量的突发请求。监控后台每分钟批量落库、保留 30 天；尚未落库的当前分钟在进程异常退出时会丢失，队列溢出或持久化异常会显示监控不完整，但不阻断客户请求。

默认开启会对存量客户生效。发布前应结合日志、渠道容量及客户峰值确认默认值，必要时预先配置 Key 覆盖。若观察到业务影响，普通管理员可在控制台关闭“模型限流”总开关，立即停止本地 QPS 拦截；项目模型权限、原 QPM/并发额度和账单流程不变。优先通过此开关回滚功能，保留新增配置和监控数据；若需回滚应用镜像，新表为追加式迁移，不要手工删除业务数据库中的限流数据。

#### 上线前影响核对清单

- 核对 `/opt/avatar-proxy` 当前只运行一个 API 容器。仓库 Compose 仅定义一个 `api` 服务；后端镜像默认启动单个 Uvicorn worker，没有 `--workers` 参数。不要在本次发布中增加副本或 worker。
- 用近 30 天调用日志按项目、Key、公开模型和操作检查峰值、突发和失败重试；旧日志不一定保留足够精度，无法还原时标记为未知并联系高流量客户确认，不把未知当作安全余量。
- 将各 Key 默认 QPS 与供应商账号级限制、现有渠道权重和熔断策略一起核对。权重只影响渠道选择，不扩大上游账号容量；必要时先给特定 Key 配置不超过硬上限的覆盖值。
- 备份持久卷中的 SQLite 数据库，确认限流配置表和指标表迁移后仍在同一持久卷；保存当前 API/控制台镜像版本和可用的应用回滚步骤。
- 发布后检查本地限流 429、上游 429、监控完整性和刷新时间。若客户请求受影响，普通管理员先关闭总开关；保留配置和历史聚合，不用删除数据库表的方式回滚。

业务接口会按可识别的业务 API Key 写入脱敏调用明细。完整 JSON 请求与 JSON/SSE 返回文本固定滚动保留近 30 天，过期明细清理后累计请求和累计异常计数仍保留；控制台可按已选 Key 流式导出保留窗口内的 CSV。日志不保存鉴权头、完整 Key、供应商凭证、Cookie、签名、幂等键原文、文件正文、Data URI、Base64 或媒体二进制，这些内容仅记录脱敏标记或体积元数据。`/v1/media/{token}` 路由在 API 调用日志和 Nginx access log 中关闭记录，因为短链本身是临时读取凭证。上线前应根据实际请求量评估 SQLite 持久卷增长，并将数据库备份和日志导出文件视为包含客户业务内容的敏感数据。

默认每 24 小时通过 SQLite 在线备份 API 生成一份一致性数据库快照和一份管理员审计 JSONL，并在落盘前执行 `PRAGMA integrity_check`，保留最近 30 组。使用 `ADMIN_BACKUP_INTERVAL_SECONDS`、`ADMIN_BACKUP_RETENTION` 和 `ADMIN_BACKUP_DIRECTORY` 调整策略。备份目录必须位于持久卷，并同步到独立磁盘或对象存储；同机备份不能替代异地灾备。控制台中的“立即备份”同样要求超级管理员再次输入当前密码。

恢复演练至少验证：数据库快照完整性、审计 JSONL 可读、显式 `ADMIN_TOTP_ENCRYPTION_KEY` 或 `admin_totp.key` 可用，以及超级管理员能够用 TOTP 登录。不要只恢复数据库而遗漏 TOTP 加密主密钥。

控制台支持恢复服务器自动生成的数据库快照，但不支持上传外部数据库。操作路径为“备份与恢复 → SQLite与审计自动备份”：先校验目标备份，再输入当前超级管理员密码、新一组 TOTP 和确认短语。服务会进入维护状态并排空在途请求，先生成当前数据库回滚快照，再使用 SQLite Backup API 覆盖并执行迁移、`PRAGMA integrity_check` 和 TOTP 密钥解密校验；失败时自动恢复回滚快照。成功或失败均写入恢复记录、审计和 Critical 安全告警，成功后撤销全部管理员 Session。

该在线恢复流程仅保证单进程、单实例部署。多实例环境必须在负载均衡层停止流量并确保所有实例停写后再恢复。备份文件和 `admin_totp.key` 必须来自同一套环境；恢复会同时恢复项目、API Key、管理员账号与密码等全库状态，恢复后要使用备份时间点有效的凭证登录。

## 5. 控制台连接

磁盘告警的邮件参数由超级管理员在监控面板中设置，无需重启。邮件配置整体加密保存在 `system_monitor_email_settings`，加密主密钥位于数据库同目录的 `smtp_settings.key`，需与TOTP和供应商密钥分别保管、单独备份。数据库快照仅包含邮件密文，不包含主密钥；恢复时必须保留同环境的密钥文件。

邮件配置v2支持10套发件账号、一个活动发件账号及最多50个混合服务收件人。QQ、163、126、Yeah预设参数由后端匹配，客户端不能覆盖预设服务器、端口或登录账号；企业邮箱继续使用自定义SMTP。旧单账号密文在读取时兼容转换，首次保存写入v2密文，不增加数据库表或重新生成密钥；旧配置及授权码保留。新面板需要同时发布新版API，不能只更新前端。旧版单账号写接口继续兼容并保留其他账号，但v2保存后不应回滚至不认识v2密文的旧镜像；需回滚时先安全备份当前配置并制定单账号恢复方案，不得直接覆盖线上数据库。

内部接口仍为 `PUT /api/internal/admin/system-monitor/email/settings`，新请求包含 `enabled`、`accounts[]`（`id/provider/fromEmail/password`，自定义账号另含SMTP参数）、`activeAccountId`、`recipients[]` 和 `currentPassword`。编辑账号按其原ID保留授权码，新增或更换身份不能复用其他账号的密钥。所有写入、账号切换和测试均保留超级管理员、CSRF及当前密码校验；客户素材、模型API与用户门户不使用这些内部接口，不需要修改客户API文档。

邮箱绑定可选。多账号接口允许 `accounts: []`、`activeAccountId: null` 或 `recipients: []` 保存未绑定状态，缺少发件账号或收件人时自动保存为 `enabled: false`，不修改磁盘监控开关。删除全部发件账号后密文配置仍保留为空的面板文档，重启不会重新导入旧SMTP环境变量。重新绑定后需主动启用通知；未绑定时测试邮件返回 `409 alert_email_not_configured`。如仍有账号却选择无效的活动账号，或提供无效邮箱/授权码，继续拒绝写入。此变更不需要迁移或修改服务器环境文件。

旧SMTP环境变量会在首次启动时幂等导入，但不会覆盖已保存的面板配置。升级时先备份数据库、密钥和旧环境文件，再通过 `python -m scripts.migrate_monitor_email --env-file <服务端环境文件> --remove-legacy` 验证导入并移除旧邮件变量，随后重新创建API容器以清除进程内旧变量。该命令不发送邮件、不输出配置值；面板的测试邮件按钮才会发送真实邮件。

内部控制台与用户门户分别构建和发布。控制台构建变量仍可设置为客户业务 API 的公开地址：

```dotenv
NEXT_PUBLIC_API_BASE_URL=https://api.example.com
```

该变量仅供视频调试与接入示例使用。管理员登录和管理请求固定访问同源 `/api/internal/*`，由控制台网关转发。

用户门户构建变量设置为：

```dotenv
VITE_API_BASE_URL=https://api.example.com
```

API 服务同时设置：

```dotenv
CORS_ORIGINS=https://video.example.com
```

同源控制台请求不依赖 CORS。只有确实跨域访问业务 API 的浏览器前端需要加入 `CORS_ORIGINS`。

## 6. 数据库升级和回滚准备

先排空请求并停止写入，同时保存旧镜像、配套独立密钥和数据库。不要单独复制正在写入的 SQLite 主文件。独立运行时，在 `backend/` 目录指定现有库的实际路径。下面的准备命令在路径不存在时会初始化新库，升级时要先确认路径和挂载点。

```bash
uv run python -m scripts.platform_setup --database /opt/avatar-proxy/data/avatar_proxy.db --prepare
uv run python -m scripts.platform_setup --database /opt/avatar-proxy/data/avatar_proxy.db
```

工具在迁移旧库前使用 SQLite 备份 API 创建一致性快照并检查完整性。生产部署包的 `station.py prepare` 同时核对加密密钥，迁移后检查外键。`preflight` 回滚点需要单独管理保留周期和磁盘空间。

应用启动会幂等创建管理员账号、TOTP、恢复码、会话、安全告警、备份状态和审计所需表，不会自动生成管理员，也不会把旧共享令牌转换为账号。创建首位 `super_admin`，完成首次改密与 TOTP 绑定，再由它创建普通管理员；使用普通管理员验证原有项目/API Key 数据后，再移除旧环境变量。

启动时还会幂等写入内置官方价目，各由一条 `app_migrations` 记录控制，只执行一次：

- `official-volcengine-rates-2026-09-04`：国内火山官方价目，生效账期 `2026-09`。
- `official-byteplus-rates-2026-10-14`：海外 BytePlus 官方美元公示价按冻结汇率 `1 USD = 6.705025 CNY` 折算后写入，生效账期 `2026-10`，不叠加加价。
- `official-modeltop-rates-2026-10-15`：ModelTop市场美元公示价按冻结汇率 `1 USD = 6.706494 CNY` 折算，生效账期 `2026-10`，55条规则使用 `modeltop:` 计价维度隔离，保留已有原厂与其他渠道价格。

ModelTop升级会幂等重建 `provider_channels` 的供应商CHECK约束，保留渠道及其凭证、绑定和任务外键；新增6条不重复模型目录行，不创建任何项目渠道或模型绑定。升级前必须保存一致性SQLite备份、独立加密密钥和原镜像，并在隔离的数据库副本上执行迁移与外键检查。本地供应商Key、项目绑定与测试数据库不得上传生产。

价目写入只新增 `billing_model_rates` 行，不改写、不删除既有行；某个别名不在 `model_catalog` 时会被跳过而不是报错。模型目录写入在价目写入之前完成，因此同一次启动内新增的模型和对应价目都会就位。汇率与官方价是代码中的常量，调整它们需要同时提升价目版本号，否则已升级过的库不会再次写入；超级管理员仍可在控制台按账期覆盖单价。

完成 HTTPS 和同源代理配置后，从仓库根目录执行安全冒烟：

```bash
python deploy/volcengine/verify_admin_auth.py \
  --base-url https://console.example.com --username admin --expect-no-store
```

密码由终端安全提示读取。脚本只登录并退出当前会话，不改动任何业务数据。

## 7. 模型长请求与发布排空

模型接口独立于 `UPSTREAM_TIMEOUT_SECONDS`（仍用于普通查询/轮询）。新增非敏感设置：

| 配置 | 默认 | 范围/作用 |
|---|---|---|
| `MODEL_CONNECT_TIMEOUT_SECONDS` | 10 | >0～60秒，建立供应商连接 |
| `MODEL_GENERATION_TIMEOUT_SECONDS` | 1800 | >0～3600秒，同步图片、非流式文本/音频及视频提交的读等待 |
| `MODEL_STREAM_IDLE_TIMEOUT_SECONDS` | 300 | >0～3600秒，流式响应连续无数据等待 |
| `MODEL_WRITE_TIMEOUT_SECONDS` | 120 | >0～300秒，向供应商发送请求数据 |
| `MODEL_IMAGE_MAX_INFLIGHT` | 16 | 1～128，单实例后台生图上限 |
| `MODEL_CHANNEL_FAILURE_THRESHOLD` | 3 | 1～100，项目模型渠道连续故障熔断阈值 |
| `MODEL_CHANNEL_COOLDOWN_SECONDS` | 60 | 1～86400 秒，渠道熔断冷却时间 |

HTTPX 的读取超时是两次接收数据之间的等待，不是整个请求的总秒数（[官方说明](https://www.python-httpx.org/advanced/timeouts/)）。不要简单把所有超时都关闭；保持短连接超时、较长生成读等待和有界后台并发。`httpx` 不自动重试，两个网关模型路由显式 `proxy_next_upstream off`。

HTTPS模板和8080入口的 `/v1/*` 及视频创建读等待为3660秒，超过允许的最大后端读等待。生图精确匹配路由额外设置 `proxy_ignore_client_abort on`；支付回调、管理员会话、健康检查和素材接口的超时与安全配置保持不变。客户的SDK、外层CDN/负载均衡也必须匹配，否则仍会先断线。

发布API前停止接收新生成请求，等当前请求与后台生图排空，再替换进程；不能把前端断线当作上游取消。正常客户端断开不会取消已提交生图；服务退出则中止后台等待并标记结果未知。单实例启动时幂等标记遗留生图、写入未知用量，但绝不重新提交。恢复后应凭任务和供应商记录人工核对，不能清空幂等记录再试；未知用量不应确认为免费账单。

本地回归仅使用临时SQLite、MockTransport和网关配置检查，不需要真实供应商调用，也不会产生生成费用。

## 8. 控制台初次加载与大日志表

2026-10-21的只读定位发现：概览最近请求查询被SQLite选到以`log_type`开头的过滤索引，随后对大量日志排序再取8条。生产数据上该查询超过8秒仍未完成；项目列表本身约29毫秒，却被前端等待全部请求的逻辑一同拖延。

修复使最近请求查询显式使用倒序rowid扫描，保持HTTP/历史HTTP过滤、原有顺序、Key名称关联及最多8条的语义。同一生产数据上的只读候选查询约0.71毫秒；该数字是单次诊断结果，不是端到端延迟承诺。无需新增索引、迁移表或删除日志。

前端各区域独立应用响应，失败区域不丢弃已成功列表；初次统计用占位符，不再显示假0。会话清理或重新登录使旧加载批次失效，拒绝迟到响应回填；不使用浏览器持久化缓存，不取消Session/CSRF检查。

该修复需要发布API和控制台；仍按上一节排空API在途生成。数据库、邮箱配置及独立密钥保持原样，不为此次发布执行邮箱迁移。回滚仅恢复旧应用镜像，不能覆盖持续写入的生产数据库。验证时检查查询计划没有大范围排序，并分别测量项目、Key和概览响应，不应把一次SQL耗时当作浏览器整页耗时。
