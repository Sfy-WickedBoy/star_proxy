# Star Proxy 火山引擎单机部署

本目录适用于一台 Linux 云服务器。部署包包含源代码、依赖锁文件、四个镜像构建文件、Nginx 配置、数据库工具和本地验证脚本。域名沿用 `api.richbest.cn`，只部署一个 API 实例和一个 Uvicorn worker。解压、配置检查和镜像构建均不会自动上线。

## 远程 MCP 发布

1. 同步构建 API、控制台文档、工作台和两份 Nginx 配置。保留原有创作工具及已核准的离线资料包。工作台私有页面禁止嵌入和缓存。用 `verify_gateway_local.py` 验证 HTTPS、回调透传和认证头。工作台登录域名、客户回调域名与 `TOC_PUBLIC_BASE_URL` 必须指向同一个 HTTPS 站点。
2. 记录旧版镜像和配置，检查持久卷、可用空间与备份完整性。启动会在 SQLite 新增六张 `mcp_*` 表、索引及撤销触发器，无业务数据回填。在隔离副本上执行新版本两次及旧版本一次，校验外键、完整性、业务量与金额。生产切换时保持单实例，确认无正在提交的计费任务。
3. 网关仅将精确的 `/mcp`、OAuth 端点及发现地址送往 API。保留 Authorization 和协议头，清除浏览器 Cookie，禁用缓冲、缓存及上游重试。确认可信代理来源、网关限流、原支付配置与其他站点未变化。检查 Nginx 语法后平滑重载。
4. 核对健康、工作台、客户文档、旧接口和 OAuth 发现。未携带凭证的 POST 应返回 401 与资源元数据地址，GET 应为 405。线上验收不执行计费请求。紧急停用见[后端开关](../../backend/DEPLOYMENT.md#远程-mcp)。整体回退恢复原镜像、模板和网关，保留新增表及其后写入的业务数据，勿直接用旧库覆盖在线库。

## 先在本机试用

在解压后的 `star-proxy` 根目录或 Git 仓库根目录操作。准备 Node.js 22.13+、npm、Python 3.11+ 和 uv。首次运行要下载依赖，安装和构建完成后，模拟程序只监听本机。Windows PowerShell 可把命令里的 `npm` 写为 `npm.cmd`。

| 命令 | 用途 |
| --- | --- |
| `npm run local` | 本机模拟，重启后保留测试账户、Key 设置、账本与审计 |
| `npm run demo` | 独立的临时模拟，正常退出后清理本次数据 |
| `npm run verify:local` | 构建并自动验证本地业务流程与重启，不使用以上两份数据库 |

以上命令均不需要服务器配置或云密钥。首次启动后可追加 `-- --skip-build` 复用同一版本的本机构建。端口冲突时可使用 `npm run local -- --port 3918`。请从交互终端运行，将一次性密码和验证码留在本机。模拟数据位于 Windows 的 `%LOCALAPPDATA%\StarProxy\sandbox` 或 Linux 的 `~/.local/share/star-proxy/sandbox`。模拟数据、密钥文件与正式库相互独立，禁止把模拟库迁入生产。

1. 打开 [游客首页](http://127.0.0.1:3818/workspace/)，进入模型广场，搜索 `glm-5.2`，试用价格对比和示例复制。
2. 在 [工作台](http://127.0.0.1:3818/workspace/app/) 选择手机验证码，用 `13800000000` 这样的虚构号码申请验证码，在启动终端查看。也可以走模拟邮箱注册。新账户余额为零。
3. 在 [控制台](http://127.0.0.1:3818/) 用 `owner` 和首次启动的随机密码登录，改密、绑定验证器并保存恢复码。创建普通管理员，退出后用新账号登录并完成改密。
4. 普通管理员给测试账户手动发放体验额度。用户从工作台创建个人 Key，复制后到 [本机模型测试](http://127.0.0.1:3818/lab/) 登录。使用 `glm-5.2` 发送 Chat 或流式 Chat 测试，在工作台核对用量与余额。登录模型测试只用本次模拟库的 Key，切勿输入生产密钥。
5. 给 Key 设置 `127.0.0.1` 允许本机使用，改成 `192.0.2.0/24` 可验证来源拒绝。清除自己设定的限制，轮换密钥后原密钥应失效。在账号安全页查看记录。系统管理员设置的约束仍然生效。

本机模型目录可以浏览多种能力，模拟器只返回固定的 Chat 响应。它不会向供应商购买推理、发送真实短信或邮件，也不提供真实支付。用户门户的 `/lab/` 只在本机模拟程序提供。线上模板继续关闭旧的 `/video/` 页面。

### 创作空间发布

`toc-workspace` 镜像分别构建 `toc-portal` 和 `user-portal`。官网与工作台入口指向 `/workspace/studio/`，工具由 `/workspace/studio/tools/` 提供，已登录用户使用同源 `/api/customer/studio/` 选择已授权业务 Key，手工输入仍走原 Bearer API。网关对创作空间禁止缓存、响应缓冲和上游重试，保留模型流式超时及生图断开处理。必须同步更新 API 和网关。工具页面禁止收录与缓存。保持 `/workspace/assets/showcase/` 比普通静态资源更具体，确保媒体重新验证，缺失时返回 404。

发布前保存当前镜像 ID、编排、静态站点配置和已发布页面清单。核对 API 配置与持久卷不变，无数据库迁移。核对旧企业授权范围和调用提示，测试网关配置并刷新上游解析。未携带工作台会话访问 `/api/customer/studio/keys` 应返回 401。验收首页导航、公开效果空态、四个工具深链、图标、静态资源、旧目录详情和健康检查。回退时恢复原 API、控制台、工作台镜像与网关配置，无需还原数据库。已撤销授权的媒体不得随旧镜像恢复。

### 企业接入指南

`toc-workspace` 在 `/workspace/guide/` 提供独立静态手册。工作台镜像需同时包含 `dist/guide/` 和更新后的 `toc-workspace-nginx.conf`。无需改动 API、环境变量或数据库。部署后核对文档页入口、章节锚点、截图、缺失文件的 404 和原有创作工具。回滚时恢复上一个工作台镜像并平滑重载网关。

如需随版本提供下载，将审核过的公开资料包放在构建机仓库根目录的 `output/Enterprise-Onboarding.zip`，在 `toc-portal` 运行 `npm run build`，发布生成的 `dist/`。可复用上一版 `dist/guide/enterprise-onboarding.zip`。构建脚本仅在 SHA-256 与 `scripts/build-public.mjs` 的批准值一致时加入下载链接。资料包缺失或不一致时仍可在线阅读和打印。更新资料包时先人工核对脱敏截图、模拟账单和公开范围，再更新摘要。禁止提交压缩包或挂载整个 `output/`。

## 核对交付物

在仓库根目录可使用 `python tools/package_volcengine.py --output ../releases` 导出已提交的 HEAD 版本。工具只取指定路径并拒绝敏感文件、构建目录和符号链接。修改但未提交的文件不会打包。部署包不包含 Docker 镜像，需要在目标架构构建。从包内 `RELEASE.txt` 核对完整提交号。Linux 上可在 ZIP 和对应校验文件所在目录执行以下命令。

```bash
sha256sum -c star-proxy-volcengine-*.zip.sha256
```

将每个版本解压至独立目录，例如 `/opt/avatar-proxy/releases/<版本>/star-proxy`。以下命令从该目录运行。`PROXY_HOME` 默认是 `/opt/avatar-proxy`，持久配置和数据库必须留在版本目录之外。升级与回滚都沿用同一个数据根目录。

## 部署前准备

- 准备一台有 Python 3.11+、Docker Engine 和支持 `up --wait` 的 Docker Compose v2 的 Linux 主机。核对镜像源、PyPI、npm 和系统包镜像在目标网络可用。给首轮构建、数据库、模型临时文件、日志、备份和升级快照预留空间。
- 确认域名与 TLS 证书匹配。网关从 `/etc/letsencrypt/live/api.richbest.cn/` 读取 `fullchain.pem` 和 `privkey.pem`，挂载整个 `/etc/letsencrypt` 供证书链接解析。需要独立配置 DNS 与续期。新域名必须同步修改网关、部署检查、构建地址、同源校验与证书。
- 安全组对用户开放 HTTPS 443。SSH 只允许运维出口。Compose 不发布 API 8000、控制台 3000 或静态服务 8080。辅助 HTTP 端口 8088 默认绑定 `127.0.0.1`。升级前先核对现有反向代理是否依赖其他地址。
- 默认 Docker 网络是 `172.29.226.0/24`。确认与 VPC、其他网桥和 VPN 不重叠。如有冲突，在每次运行部署工具前导出同一个空闲的 `PROXY_NET_PREFIX`，例如 `172.29.227`。Compose 为两个网关固定分配 `.2` 和 `.3`，并自动把精确地址传给后端。切换已有网段需要维护窗口，先确认是否有连接依赖。
- 当前 HTTPS 网关同时转发已有业务的微信支付回调。保留精确路径 `/minidrama/payments/callbacks/wechat`、原始正文、查询参数与签名头。默认从主机访问 `host.docker.internal:10588`，上游 Host 默认 `drama.richbest.cn`。若有自定义 `PAYMENT_ORIGIN` 和 `PAYMENT_ORIGIN_HOST`，部署时沿用核实过的值。不要加入其他业务的 Docker 网络。此路径不处理本站充值。只使用本机模拟上游做自动化验证。

## 新主机

先核实办公出口 IP 和专用资源项目名。下例使用文档保留地址，必须换成实际管理出口，否则无法登录。多条 IP 或 CIDR 用英文逗号分隔。`--project` 使用已存在于火山引擎的专用项目，后续还需在控制台校验并创建同名本地记录。若暂不开放个人工作台，可省略项目名。

```bash
export PROXY_HOME=/opt/avatar-proxy
python3 deploy/volcengine/station.py init --admin-ips 192.0.2.11 --project personal_workspace
```

`init` 仅用于新机。它创建 `shared/backend.env` 与 `data/`，生成相互独立的 TOTP 加密密钥、供应商凭证加密密钥、手机身份和微信身份 HMAC 密钥。环境文件权限为 0600。已有配置或非空数据目录时会停止。用受控的配置管理工具或服务器编辑器补齐外部服务参数，并单独加密备份。禁止用 `docker compose config` 直接打印展开后的生产配置，`station.py config` 使用静默检查。

| 配置 | 上线前核对 |
| --- | --- |
| `DATABASE_PATH` | 保持 `/app/data/avatar_proxy.db`，容器外对应 `$PROXY_HOME/data/avatar_proxy.db` |
| `ADMIN_IP_ALLOWLIST` | 管理端登录和全部管理 API 来源限制，留空则不增加 IP 限制。最多 64 条 IPv4、IPv6 或 CIDR |
| `VOLCENGINE_PROJECT_ENCRYPTION_KEY` | 新机自动生成，已有服务器首次启用时添加独立 Fernet 主密钥，必须与数据库及密文目录分开备份 |
| `VOLCENGINE_ONBOARDING_ACCOUNTS_JSON` | 可选。客户开通中心使用的服务端 Secret，独立于 SQLite 备份。核对[凭证引用和轮换步骤](../../backend/DEPLOYMENT.md#客户开通中心) |
| `VOLCENGINE_ACCESS_KEY`、`VOLCENGINE_SECRET_KEY` | 旧项目校验、素材和 TOS 备用凭证。保留原值，不要用新用户的密钥覆盖 |
| `TOS_*` | 如需上传中转，配置 TOS 区域、存储桶、可用域名和最小权限身份 |
| `TOC_SHARED_PROJECT_NAME`、`TOC_PUBLIC_BASE_URL` | 工作台专用项目和同源根地址 `https://api.richbest.cn` |
| `TOC_USERNAME_ENABLED` | 用户名和密码，默认关闭，无需外部服务 |
| `TOC_WECHAT_*` | 默认关闭。使用统一授权站点的标识、站点密钥和独立的微信身份 HMAC 密钥 |
| `TOC_SMS_*` | 默认关闭，需短信专用凭据、消息组 ID、已审核签名、验证码模板和独立的手机身份 HMAC 密钥 |
| `TOC_EMAIL_*` | 注册验证与找回密码邮件。支持 QQ 或 163 发件，和磁盘告警 SMTP 配置隔离 |
| `ADMIN_COOKIE_SECURE`、`TOC_COOKIE_SECURE`、`ENABLE_API_DOCS` | 前两项为 true，文档开关为 false。后台与工作台的会话独立 |

### 开通登录方式

先按[公司开通指南与费用](../../docs/个人工作台登录开通指南.md)准备服务，在超级管理员「登录与注册」中按需开启。保存需要当前管理员密码和验证器动态码，按方式即时生效，已保存的后台设置优先于同一方式的环境配置。只开用户名和密码即可先测试工作台。

微信使用[统一授权服务](https://auth.aikelaidev.cn/api-docs)，在站点白名单登记 `https://api.richbest.cn/workspace/wechat`。保留同源 HTTPS、安全 Cookie、时间同步和服务端 HTTPS 出站访问。请勿复用支付回调。首次通过后台保存登录设置时会在持久卷创建 `data/toc_login.key`。此密钥不包含在 SQLite 备份中，需独立安全备份。已有用户后不要更换微信站点标识或手机、微信的身份 HMAC 密钥。

### 火山引擎短信

参考 [SendSms 说明](https://docs.volcengine.com/docs/sms-service/send-sms-send-sms-1?lang=zh) 和 [签名说明](https://docs.volcengine.com/docs/sms-service/call-method?lang=zh)。使用已审核的国内验证码业务。如需通过环境配置，在服务器侧填写 `TOC_SMS_ACCESS_KEY`、`TOC_SMS_SECRET_KEY`、`TOC_SMS_ACCOUNT`（消息组 ID）、`TOC_SMS_SIGN`、`TOC_SMS_TEMPLATE_ID` 和模板参数名 `TOC_SMS_TEMPLATE_VARIABLE`（默认 `code`）。保留初次生成的 `TOC_SMS_HMAC_KEY`。确认短信预算、服务商限额和模板后，将 `TOC_SMS_ENABLED` 设为 true 并重建 API 容器。此后通过正式入口请求验证码会产生真实发送费用。

手机登录支持中国大陆号码。验证码 5 分钟内单次有效，最多尝试 5 次，重新发送间隔 60 秒。每号每小时最多 5 次、滚动 24 小时 10 次，每个来源每小时 20 次。全站滚动 24 小时上限由 `TOC_SMS_DAILY_LIMIT` 控制，默认 500。发送失败也计入限额。数据库保存脱敏显示号码和独立 HMAC 摘要。丢失身份密钥会影响原账号登录，即使临时关闭了短信也要保留原密钥。

### 构建、初始化和显式启动

```bash
python3 deploy/volcengine/station.py config
python3 deploy/volcengine/station.py build
python3 deploy/volcengine/station.py prepare
python3 deploy/volcengine/station.py check
```

空数据卷首次准备会把数据目录交给容器内的 `appuser`。`check` 是只读预检，输出完整性、外键、已有账号数和工作台就绪情况，不发送验证消息。新库此时应有零位管理员。以下命令会实际启动网关并占用 443，请确认主机和端口可用再执行。

```bash
python3 deploy/volcengine/station.py start
python3 deploy/volcengine/station.py owner
python3 deploy/volcengine/station.py status
```

`owner` 只在交互终端显示一次初始密码，已有超级管理员时不要再次执行。改密并绑定 TOTP，离线保存恢复码。按下表配置实际业务。

| 身份 | 工作范围 |
| --- | --- |
| 超级管理员 | 管理账号和登录方式、二次认证、安全审计、备份恢复、供应商渠道凭据和全局模型销售价 |
| 普通管理员 | 校验创建资源项目，配置模型渠道组、Key、额度、用量与客户余额 |
| 个人用户 | 登录自己的工作台，签发、设置、轮换和停用本人的密钥，检查个人用量与安全记录 |
| 游客 | 浏览首页、公开模型及开发文档，比较价格，复制示例。无权查看客户数据或调用收费接口 |

先创建普通管理员。项目专属凭证在服务器交互终端执行 `python3 deploy/volcengine/station.py project-key` 登记，按提示输入项目名、AK 和 SK。超级管理员在「火山项目凭证」核验并确认，普通管理员选择项目或迁移旧项目。后续登记和轮换无需重启。务必保留 `$PROXY_HOME/data/volcengine-projects/` 及配套密钥，SQLite 备份不包含它们。详见[凭证登记、轮换和恢复](../../backend/DEPLOYMENT.md#火山项目专属凭证)。

再配置对应渠道与模型价格，最后由普通管理员启用渠道组。专用项目禁止关联企业 Key 和启用 B2B 月结。至少配置一种登录方式后，用 `python3 deploy/volcengine/station.py check --require-workspace` 核对账号与工作台前提。此命令不调用外部供应商。模型实际可用性、授信额度和价格还需单独核对。关闭登录方式不会吊销已签发的 Key。

### 白名单与 SEO

- 管理白名单在登录前执行。管理员在安全管理页查看服务识别的来源和生效配置，规则通过服务器环境维护。保留服务器控制台作为恢复通道。若前方还有 CDN 或负载均衡器，先核实直连来源和可信地址重写。Uvicorn 禁用自动代理头处理，Nginx 覆盖 `X-Real-IP`。
- Key 白名单和到期时间分别由运营方与个人持有人维护。两个来源范围同时生效，以更早的到期时间为准。轮换保留用量、权限、配额和历史，旧密钥立即失效。管理员写入要求当前密码。详细接口见 [部署与安全说明](../../backend/DEPLOYMENT.md)。
- SEO 是搜索引擎优化，让搜索引擎理解公开页面，帮助用户通过搜索找到站点。网关将 `/` 内部代理到 `toc-workspace` 的 `/workspace/`，两个地址都直接返回首页，规范网址和站点地图只使用根地址。`/`、`/workspace/models/`、`/workspace/studio/`、`/workspace/docs/` 预渲染 HTML，并输出标题、摘要、规范链接、结构化数据、`/robots.txt` 和 `/sitemap.xml`。控制台、登录和个人工作台使用 `noindex`。访问权限由服务端校验。收录和排名由搜索引擎决定，详见 [Google 搜索中心](https://developers.google.com/search/docs/fundamentals/seo-starter-guide?hl=zh-cn)。

### 下游业务 Key 风险排查

在 `station.py check` 的 `keyRisk` 一栏核对巡检间隔、是否配置站外通知、待核查事件数，以及尚未登记客户编号的活跃企业 Key 数量 `unassignedEnterpriseKeys`。预检只读取数据库。缺少检测表、版本触发器或处理进度会阻止预检通过。未登记编号不会阻断原有调用，请按签发记录补齐客户对应关系。

单实例 API 启动时自动恢复检测并定期巡检，无需浏览器、系统定时器或外部队列。普通管理员在 **风险告警** 查看待核查事件和巡检记录。上线前为每位企业客户的不同应用分别发 Key，并登记统一客户编号。在隔离环境运行 `python tools/verify_platform_local.py --nginx <nginx路径>`，检查可信来源、白名单被拒、请求定位和轮换后拒绝旧告警停用新密钥。

默认站外通知关闭。需要通知时，将 `KEY_RISK_WEBHOOK_URL` 和 `KEY_RISK_WEBHOOK_SECRET` 一起放到受保护的 `shared/backend.env` 或部署平台 Secret。接收端由运营方控制，地址仅使用 HTTPS 443，地址中不得包含密钥。签名密钥单独随机生成。接收端按事件编号去重，须先完成模拟验收。磁盘告警邮箱用途不变。变量、验签、阈值和恢复步骤见[排查手册](../../backend/DEPLOYMENT.md#业务-key-风险排查)。

网关的常规访问日志只写服务分类、方法、状态、耗时和网关请求编号等字段，不复制动态请求路径。Uvicorn 镜像禁用原始访问日志。支付回调保持独立的固定路径日志，转发契约不变。切勿把鉴权数据写入路径或查询串，错误日志、导出和旧备份仍按敏感数据管理。

### 客户开通申请

发布 API、控制台和 `toc-workspace` 后，在 `station.py check` 输出中核对 `personalKeyCreationMode`、`enterpriseApplications` 与 `personalWorkspace`。`enterpriseApplications` 只反映邮箱配置，不能证明邮件已实际投递。既有个人自助默认保留，首次企业申请无需预先有项目或 Key。工作台仅账户模式可以先收集个人申请，专用共享项目未就绪时无法批准个人 Key。

检查申请表、授权失效触发器和唯一索引后再恢复流量。回退至旧版前须处理待领取的开通单并撤销受限会话，详见[开通申请与回滚](../../backend/DEPLOYMENT.md#开通申请和一次性领取)。线上只做无副作用的健康、路由和匿名权限核对，模拟审批与领取由本机验证脚本完成。

## 已有服务器升级与回滚

1. 不运行 `init`。确认原 Compose 项目名、环境变量、域名、端口、网段和数据位置。工具沿用项目名 `avatar-proxy`。确认备份可恢复，保留上一版发布目录、镜像标识、数据库和原配置中的所有加密密钥。首次升级若沿用已有 `admin_totp.key`、`provider_credentials.key` 或 `toc_login.key`，保留文件及权限，切勿重新生成。
2. 在隔离副本上核对旧库迁移。将新增变量合入受保护配置，短信默认关闭。先执行 `config`、`build`。镜像标签可能重用，构建前务必为旧镜像保留独立回滚标识。
3. 在维护窗口排空模型创建、长请求和结算任务，暂停写入并停止旧 API。保留独立支付入口，避免直接停止整组服务。确认没有其他进程持有数据卷。
4. 执行 `python3 deploy/volcengine/station.py prepare --existing`。它会检查挂载、原数据库和密钥，创建 `data/preflight/` 一致性回滚点，然后执行幂等迁移和外键检查。检查报告中的 `rollbackFile`。现有卷不会递归改写属主。遇到异常保留原文件与快照，查明原因再继续。
5. 执行 `check`，确认原有项目、用户、密钥、账本和工作台就绪状态符合预期。确认网络变更对支付入口的影响后执行 `start`，再用 `status` 查看状态。检查健康、公开页、私有页、同源登录、权限边界和日志，核准后恢复流量。
6. 若需回滚，暂停写入并保存失败现场。只涉及静态资源时恢复配套前端镜像并重载网关。数据库不兼容时，先核对迁移后新增订单、用量与异步任务，再在隔离目录恢复同一时间点的数据库、独立密钥和旧镜像。不要带着其他版本的 WAL 或 SHM 打开备份，不要直接覆盖有新增业务的库。完成完整性、外键、角色和账本检查后再切换。升级快照和自动备份均要有异机副本及单独的保留策略。

## 离线验收

在包根目录执行 `npm run verify:local`。以下检查还需 Python 3.11+，后两项需已构建前端和支持 TLS、HTTP/2 的 Nginx 1.27+ 可执行文件。非 PATH 安装可将 `nginx` 改为完整路径。

```bash
python3 deploy/volcengine/test_station.py
uv run --directory backend --frozen python ../deploy/volcengine/verify_gateway_local.py --nginx nginx
uv run --directory backend --frozen python ../tools/verify_platform_local.py --nginx nginx
```

部署命令测试使用模拟进程。网关检查只使用回环端口、临时证书和模拟上游，验证静态路由、索引与缓存、回调方法、超时配置、正文哈希和签名头。联合验证覆盖管理员首次改密与 TOTP、角色边界、手机号登录、密钥访问限制与轮换、模拟推理、结算和审计。它们不会验证真实云账号的授权、短信送达或生产证书。

### 方舟分账和批量开户发布检查

先核对 [API 运维说明](../../backend/DEPLOYMENT.md#方舟分账同步)。两个功能分别使用后端 Secret `VOLCENGINE_BILL_ACCOUNTS_JSON` 和 `VOLCENGINE_PROVISION_ACCOUNTS_JSON`。均可留空。分账身份仅允许读账，云端开户使用独立的受限 IAM 身份。不要将它们传给 Docker build、前端、网关模板或调试输出。新页面沿用现有 `/api/internal/` 和 `/api/customer/` 路由。更新 API、控制台和企业工作台，保留现有域名、证书、API 数据持久卷与支付回调转发配置。

发布前保存数据库一致性备份、旧版本镜像标识和配置引用。用备份副本验证初始化、二次初始化与完整性。切换后检查健康状态、控制台、工作台、未登录的台账和企业 API 均需要正确身份。云写队列中断后只允许先核实结果。回滚保留新增业务表，旧版无法处理披露失效，回滚期间冻结企业授权修改，重上新版前核对授权。切勿通过回滚重放云端写请求。
