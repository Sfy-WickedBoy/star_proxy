# 公网 API 服务器部署

此目录是可独立部署的 FastAPI 服务。使用火山引擎单机部署包时，请先看 [发布、检查与回滚流程](../deploy/volcengine/README.md)。部署包从发布目录之外的 `shared/backend.env` 加载配置。

## 1. 配置

仓库根目录及后端目录的独立 Compose 默认仅将 API 发布至 `127.0.0.1:8000`。如需外部代理接入，请核对防火墙与可信代理后指定 `API_BIND_ADDRESS`。火山部署包通过网关转发，不发布 8000。

独立开发环境可从 `.env.example` 创建 `.env`，保留已有配置并按需填写下列参数。

- `VOLCENGINE_PROJECT_ENCRYPTION_KEY` 用于项目专属凭证。迁移期间保留 `VOLCENGINE_ACCESS_KEY`、`VOLCENGINE_SECRET_KEY` 的旧值。
- `TOS_BUCKET`、`TOS_PUBLIC_BASE_URL`（需要文件中转时）
- `ADMIN_COOKIE_SECURE=true`
- `CORS_ORIGINS=https://你的用户门户域名`

### 火山项目专属凭证

每个资源项目使用一个专属 IAM 子用户。本站按火山主账号 ID 和真实 `ProjectName` 区分资源，同时限制同一主账号下的用户 ID 只能对应一个项目。火山端仍要将用户的权限限制到对应资源。禁止使用主账号密钥。方舟模型调用继续使用「供应商渠道」里的项目 API Key，不能把 IAM 的 AK/SK 填进渠道。

**首次启用**

1. 火山部署工具的新机 `init` 自动生成独立的 `VOLCENGINE_PROJECT_ENCRYPTION_KEY`。已有服务器使用部署平台 Secret 或受保护的 `shared/backend.env` 设置一次，用独立的 32 个随机字节做 URL 安全 Base64 编码，保留末尾的填充符。可使用 `cryptography.fernet.Fernet.generate_key()` 的结果直接写入密钥管理器。请勿复用 TOTP 或供应商凭证加密密钥。按升级流程备份、迁移、重建 API 容器。旧机不要重跑 `init`。
2. 原有项目保留原本地标识及全局凭证。开启专属模式后，新增项目必须通过已确认的凭证创建。配置为空且库中没有登记记录时，旧版按名称创建入口继续可用。不要覆盖全局 AK/SK。TOS 仍按存储桶配置取用凭证，`TOS_ACCESS_KEY` 和 `TOS_SECRET_KEY` 为空时会复用原全局凭证，建议成对配置独立的存储凭证。
3. 为对应 IAM 用户授权 `iam:GetProject` 和目标项目所需的素材权限。服务端通过 [GetCallerIdentity](https://docs.volcengine.com/docs/IAM/GetCallerIdentity-Getrequestoridentityinformation?lang=zh) 获取用户和主账号 ID，通过 [GetProject](https://docs.volcengine.com/docs/resource-management/get-project?lang=zh) 校验主账号及区分大小写的项目名，通过 [ListAssetGroups](https://docs.volcengine.com/docs/ark/list-asset-groups-api?lang=zh) 只读检查 AIGC 素材组。检测不创建素材，不能证明写权限或方舟模型可用。

**登记和轮换**

在火山控制台的「访问控制 → 用户管理 → 用户」中打开该项目对应的用户，在用户详情的「密钥」页生成 AK/SK。每次只登记当前用户的一对密钥。核实该用户已获得目标项目的权限，保留原项目使用中的密钥，直到新版本启用并验证成功。

在已升级的服务器发布目录执行 `python3 deploy/volcengine/station.py project-key`。独立后端在 `backend/` 执行 `uv run python -m app.volcengine_cli`。命令需要交互终端，在输入提示中依次填写 ProjectName、对应子用户的 AK 和 SK。后两项无回显。不要通过命令行参数、管道或工单传递密钥。数据库恢复、离线升级时不要运行登记工具。

1. 校验通过会得到登记编号。用其前 12 位在超级管理员「火山项目凭证」中核对用户、主账号尾号和项目。输入当前密码和新一组 TOTP 确认启用。普通管理员在「项目 → 新建项目」选取该记录。校验失败或未启用的记录不能用于新项目。
2. 旧项目点「绑定专属凭证」，用当前普通管理员密码确认。后台必须能用原凭证核实相同的主账号和真实项目名，才会更新关联。原项目、业务 Key、额度、素材和账单不改名。不同账号的同名项目走新建流程，本地标识冲突时自动追加唯一后缀。后续发 Key、配模型、计费、配置 `TOC_SHARED_PROJECT_NAME` 均使用本地标识。上游素材请求始终使用真实项目名。
3. 更换密钥时，使用原 IAM 用户的新 AK/SK 再次登记，核对编号后由超级管理员「确认轮换」。待确认期间原版本继续工作。错误的候选可撤回，校验失败保留旧版本。确认后新请求立即切换，已发出的请求不会重发。确认新版本可用后再在火山撤销旧密钥。停用期间轮换仍保持停用。权限检测、版本确认和启停都有审计记录，记录页展示最近 30 条。
4. 停用仅拒绝项目的火山素材库请求，不影响独立 TOS 上传和模型渠道。已绑定的凭证失效、密文丢失或身份不符时，禁止自动改用全局凭证或其他项目凭证。读取授权变化后可由超级管理员重新检测。删除空的本地项目会释放绑定，服务器上的凭证仍需单独管理。

**保管与恢复**

每个版本独立加密，文件在数据库旁的 `volcengine-projects/` 目录，火山部署对应 `$PROXY_HOME/data/volcengine-projects/`。目录和文件在 Linux 上以 0700 / 0600 创建，确保只有 API 运行账户可以访问。SQLite 只保存版本引用和身份信息，确认和绑定以短事务检查版本并写入审计。登记进程崩溃最多留下未引用的密文，重复登记前先检查待确认列表。

单独备份加密主密钥、SQLite 和密文目录。先完成 SQLite 快照，再复制不可变的版本文件。保留历史快照引用的全部版本，包括当时的待确认版本。恢复前先还原配套目录和独立主密钥，预检和备份校验会拒绝缺失、被调换或无法解密的文件。恢复后先复核启停状态并重新检测，已在火山撤销的密钥不会因恢复而重新生效。回滚到不支持专属绑定的旧程序时必须配套恢复升级前的数据库和配置，禁止让旧程序读取已绑定新账号的数据库。保留迁移后产生的增量数据，必要时停止写入并先核对账单。

### 客户开通中心

适用于已经在火山侧创建、尚未在本系统登记的 ToB 项目。已有项目仍可使用原来的项目、渠道和 Key 管理页面。操作入口和交付步骤见[接入第一个企业客户](../README.md#接入第一个企业客户)。

**服务端准备**

通过部署平台的 Secret 向 API 服务注入 `VOLCENGINE_ONBOARDING_ACCOUNTS_JSON`。默认留空，旧项目不受影响。下方为服务端配置格式示意，不能作为开通单上传。使用环境文件时，将 JSON 压缩到单行，重新创建 API 容器或重启本机 API 进程使变更生效。

启用专属凭证的部署先完成[登记和确认](#火山项目专属凭证)。用登记工具给出的完整 32 位小写十六进制编号替换下面的占位符。

```json
{
  "example-account": {
    "project_name": "example-film",
    "credential_id": "<已启用的专属凭证完整编号>",
    "ark_api_key": "<bootstrap-ark-api-key>"
  }
}
```

只有未配置专属主密钥且没有登记记录的旧部署可以使用兼容配置。在服务端用 `"access_key_id": "<专用用户 AK>", "secret_access_key": "<专用用户 SK>"` 两项替换 `credential_id`。两种配置不能混用在同一条记录。升级时保留旧项目仍在使用的引用，按原账号迁移并验证后再清理。

- 每个引用对应一个火山项目。引用是可展示的非敏感名称，使用 1 至 64 位字母、数字、点、短横线或下划线。不要把任何密钥用作引用、用户名、项目名或 Key 名称。火山登录密码由密码管理器保管。
- 专用 AK/SK 需要对应项目的 `iam:GetProject` 和实际使用的素材权限。校验预览、提交、普通管理员确认项目都会按该引用读取火山项目，项目名须大小写完全一致。项目校验不代表所有模型都具备推理权限。按实际开通的方舟模型填写开通单。
- 超级管理员用当前密码和 TOTP 授权后，后端用独立供应商主密钥加密保存渠道凭证。确认渠道已创建后，可从该条服务端配置移除 `ark_api_key`，保留引用、项目名和对应的凭证编号或兼容配置。移除后此引用不再出现在新建选择器中。后续轮换方舟凭证使用「供应商渠道」。修改环境变量中的初始方舟密钥不会轮换已创建的渠道。
- 专属模式核对主账号、IAM 用户、项目和素材读取权限，在确认项目时绑定已核实的凭证版本。后续轮换按「火山项目凭证」流程处理。兼容模式下项目的业务 Key 按引用读取专用素材身份，引用缺失或项目不符时拒绝访问。TOS 上传仍使用原有独立配置。首把 Key 固定在该项目，其他业务 Key 的来源限制单独管理。
- 已存在同名本地项目时，请按手动流程选择专属用户，创建对应的唯一项目标识，避免不同主账号的同名项目混淆。
- 独立备份服务端 Secret 和供应商加密主密钥。恢复 SQLite 后需核对引用、项目名及账号归属。不要把凭证文件写入镜像、仓库、发布包、审计或客户交付材料。

**导入和白名单**

在超级管理员控制台下载[单张 JSON 模板](../app/customer-onboarding.example.json)。浏览器按 UTF-8 读取，最大 64 KiB，识别后回填表单。非模板字段将被拒绝。普通管理员可以查看客户、项目、模型、额度和 IP，无法从开通单读取火山用户名或凭证引用。

| 开通单字段 | 填写方式 |
| --- | --- |
| `customerName`、`customerRef`、`keyName` | 客户名称作为项目显示名称。客户编号用 `C-` 加 2 至 24 位大写字母或数字。按应用命名业务 Key |
| `credentialRef`、`projectName`、`volcengineUsername` | 填服务端配置的引用和对应项目。可选火山用户名仅供核对 |
| `models`、`qps` | 选择至少一个可用方舟模型别名。可为首把 Key 的每个所选模型设置同一个推理 QPS，不能超过所选模型中最低的上限。留空沿用平台设置。限流总开关关闭时不接受指定 QPS |
| `quotas` | 可选项目额度。支持 `readQpm`、`writeQpm`、`maxConcurrency`、`dailyAssetCreates`、`dailyUploadFiles`、`dailyUploadBytes`、`totalAssets`、`totalStorageBytes`。正整数，字节字段按字节填写。全部留空时不启用项目额度 |
| `expiresAt` | ISO 8601 带时区时间或 `null`。等候期间过期仍能确认项目和授权渠道，签发前必须补填未来时间 |
| `access.mode`、`access.allowedIps` | 见下表。仅控制这把客户 Key 的调用来源，不改变管理端或火山侧名单 |

| `access.mode` | `allowedIps` | 签发时的处理 |
| --- | --- | --- |
| `pending` | `[]` | 暂不签发。普通管理员收到出口 IP 后补录，或明确确认不限来源 |
| `allowlist` | 例如 `["203.0.113.8","2001:db8::/48"]` | 1 至 64 个 IPv4、IPv6 或严格 CIDR。网段须从网络地址开始，不能使用 `/0`。任一匹配即可 |
| `unrestricted` | `[]` | 即使开通单已指定不限来源，普通管理员仍需勾选确认。后端校验确认标记后才签发，调用时仍要求有效的 Bearer Key |

**异常处理**

- 各阶段使用 SQLite 短事务记录进度与审计。重复提交或其他会话已完成同一步时返回 409，先刷新核对。开通中请在同一张单继续，首次签发前普通入口不能另发 Key、迁入 Key、删除项目或覆盖模型及额度。服务重启后从最后一次已提交的阶段继续。
- 签发在同一事务中完成模型渠道绑定、项目额度、推理 QPS、来源限制和密钥哈希写入。任一步失败均回滚该次签发。渠道停用时请超级管理员核对后再启用。提交成功但网络中断导致未收到密钥时，刷新后若已开通，请在「API Keys → 设置」轮换，无法找回旧密钥。
- 超级管理员可以用密码与 TOTP 撤销未完成的开通单。已创建的项目、渠道仍保留。前者可继续按原有管理流程处理，后者如需停用应单独操作。已完成的记录是签发时快照，后续权限和状态以当前项目及 Key 设置为准。

### 企业工作台

配套更新后端、控制台和 `toc-portal`，沿用 `/workspace/app/` 和同源 `/api/customer/`。配置 `TOC_PUBLIC_BASE_URL`、生产 HTTPS 和 `TOC_COOKIE_SECURE=true`，沿用工作台的邮箱注册、验证和找回密码配置。只开企业访问时可留空 `TOC_SHARED_PROJECT_NAME`。现有 `--require-workspace` 仍检查个人专用项目，企业访问按下述流程单独核对。

升级前备份 SQLite、数据目录和独立加密密钥。初始化会幂等创建 `enterprise_workspaces`、`enterprise_projects`、`enterprise_key_grants` 和 Key 归属变更撤权触发器。离线预检 `python -m scripts.platform_setup` 会检查这些结构。`enterpriseInvitations` 是启用的企业授权数，`enterpriseEmailLogin` 表示已启用企业授权且邮箱配置就绪，仍需实际验证邮件投递和可见项目。旧项目、同编号 Key 和已有个人账户都不会自动获得授权。使用普通管理员在「资源管理 → 企业客户」维护授权，操作需 Session、CSRF、当前密码及版本校验，事务内写入审计。详见[企业工作台开通](../README.md#企业工作台)。

使用已授权的测试邮箱验证同一账号能切换两个项目，未选 Key 不可见。确认新增 Key 后整张账单自动隐藏，暂停授权后旧会话失效。回滚前暂停企业授权，再切回配套旧版本，保留扩展表和原始计费数据。恢复备份后需复核邮箱和 Key 的授权范围。试运行使用模拟邮箱和测试库。

### ToC 自助工作台前置条件

个人工作台使用 `TOC_SHARED_PROJECT_NAME` 和 `TOC_PUBLIC_BASE_URL`，并至少启用一种登录方式。地址应填写 HTTPS 根地址，不含 `/workspace/` 路径。生产环境使用 `TOC_COOKIE_SECURE=true`。`GET /api/customer/auth/methods` 返回四个开关。邮箱登录仅对已授权企业开放时还会返回 `enterpriseOnly=true`。公开首页、文档、模型广场和 `GET /api/public/models` 不要求登录。

配置入口为超级管理员「登录与注册」。保存需要当前管理员密码和验证器动态码，按登录方式即时生效，优先于对应的环境配置。修改微信、短信或邮箱配置会使相应的未完成授权或验证码失效。保存时不会发短信、发邮件或申请付费服务。操作步骤和预算见[开通指南](../docs/个人工作台登录开通指南.md)。

后台首次保存会在 SQLite 文件同目录生成独立的 `toc_login.key`。挂载整个数据目录并限制其访问权限，另行安全备份这份文件，数据库备份不含解密密钥。恢复到新主机前先恢复配套密钥及独立配置的身份 HMAC 密钥。后台新配短信或微信时，若无原有身份密钥则自动生成并加密保存。丢失密钥时应从备份恢复，切勿生成替代品。

- 用户名和密码可在后台单独启用，或设置 `TOC_USERNAME_ENABLED=true`，无需第三方服务。只用用户名的账号没有邮箱找回通道，建议再绑定手机或微信。
- 微信登录使用[托管授权服务](https://auth.aikelaidev.cn/api-docs)。登记 `<TOC_PUBLIC_BASE_URL>/workspace/wechat` 为精确业务回调，确保网关不记录查询参数，后端可通过 HTTPS 访问 `auth.aikelaidev.cn` 并同步系统时钟。该路径与漫剧支付回调独立。若用环境配置，设置 `TOC_WECHAT_ENABLED=true`、`TOC_WECHAT_SITE_KEY`、`TOC_WECHAT_SITE_SECRET` 及独立且固定的 `TOC_WECHAT_HMAC_KEY`（至少 32 个随机字符）。已有微信用户后请保持站点标识和身份 HMAC 密钥不变，站点密钥可轮换。
- 邮箱登录可选择 QQ 或 163 发件邮箱及 SMTP 授权码（SSL 465），或单独设置 `TOC_EMAIL_SMTP_*` 和 `TOC_EMAIL_FROM`。注册验证和密码找回与磁盘告警邮件使用独立配置。
- 中国大陆手机号登录需要 `TOC_SMS_ENABLED=true`、`TOC_SMS_ACCESS_KEY`、`TOC_SMS_SECRET_KEY`、`TOC_SMS_ACCOUNT`（消息组 ID）、`TOC_SMS_SIGN`、`TOC_SMS_TEMPLATE_ID`、`TOC_SMS_TEMPLATE_VARIABLE` 和 `TOC_SMS_HMAC_KEY`。变量名默认 `code`。专用短信密钥只授予发送所需权限，签名和模板必须在同一消息组下审核可用。参见 [火山引擎 SendSms](https://docs.volcengine.com/docs/sms-service/send-sms-send-sms-1?lang=zh) 和 [签名说明](https://docs.volcengine.com/docs/sms-service/call-method?lang=zh)。
- 短信验证码为 6 位数字，5 分钟有效，最多尝试 5 次。单号间隔 60 秒，每小时 5 次、滚动 24 小时 10 次。每个来源地址每小时 20 次，站点滚动 24 小时上限由 `TOC_SMS_DAILY_LIMIT` 指定，默认 500。发送失败占用频控额度，避免超时重复发送。
- 未绑定手机号或微信首次登录会创建零余额账户。已有用户名或邮箱用户应从账号安全页绑定，提交当前密码和单独的绑定验证码或微信授权，成功后其他设备会话失效。不同账户不会自动合并。数据库保留脱敏号码及手机号、微信身份的 HMAC 摘要，切勿替换、丢失或复用至少 32 个随机字符的身份密钥。

`TOC_SHARED_PROJECT_NAME` 必须指向已在本地控制台创建并验证过的**平台专用项目**。该项目不得关联任何 ToB API Key，也不得在当前或未来账期启用 B2B 月结，否则 ToC 启动就绪检查会关闭工作台；已有 ToB 项目和调用不受影响。平台管理员仍通过现有项目模型渠道组统一控制 ToC 可用模型。

个人工作台未就绪时不接受未授权邮箱注册、登录或个人 Key 申请。已有账户和 Key 保留，关停登录不会自动吊销已签发的密钥。要停止账户的访问，由超级管理员执行账户停用，或由运营管理员禁用相关 Key。账户体验额度由普通管理员手动发放。

多供应商模型中转始终开启，旧配置 `MULTI_PROVIDER_ENABLED` 不再控制功能。升级后，原先依靠该开关关闭中转的环境中，已启用且有可用渠道的项目模型将可由有效业务 Key 调用；升级前应检查项目权限。回滚到旧版本前需重新核对旧开关及模型访问状态。如果没有通过部署 Secret 提供 `PROVIDER_CREDENTIAL_ENCRYPTION_KEY`，服务会在 SQLite 同目录自动生成 `provider_credentials.key` 并在后续启动时自动加载。该密钥不得复用 `ADMIN_TOTP_ENCRYPTION_KEY`，不得写入仓库、镜像或日志。生产环境仍推荐使用部署 Secret；使用自动密钥文件时必须确认数据库目录位于持久卷。SQLite 备份只包含供应商凭证密文，不包含主密钥；灾备时必须分开保管并同时恢复，否则已有渠道凭证无法解密。

新增静态服务 `toc-workspace` 发布 `toc-portal/` 的生产构建。HTTPS 网关将 `/workspace/` 转发到该服务，将 `/api/customer/*` 同源转发到 API 并强制禁止缓存；管理员接口、业务 API、控制台根路径和微信支付回调仍走各自原路由。Compose 启动顺序会等待该静态服务启动后再启动 `api-gateway`。ToC 浏览器会话不承担模型鉴权，客户模型请求仍使用独立业务 Key。

供应商渠道的 QPS/并发上限按渠道凭证跨模型和同项目有效业务 Key 共享。容量状态仅由当前 API 进程维护，不持久化；生产部署必须使用单个 API 副本和单个 Uvicorn worker。若所有健康且兼容渠道满载，客户请求收到本地 `429 provider_channel_capacity_limited` 和 `Retry-After`；管理字段、权限与降低上限后的行为见[供应商渠道容量管理](ADMIN_PROVIDER_CHANNELS.md)。

生产环境保持 `ENABLE_API_DOCS=false`。火山项目凭证只在服务器端使用。管理员不再使用共享万能令牌，环境中不应继续配置 `CONSOLE_ADMIN_TOKEN`。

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
- 应用以直接连接地址为准，仅从 `TRUSTED_PROXY_CIDRS` 内的直连网关接受一条 `X-Real-IP`。网关必须覆盖该头。使用 `uvicorn app.main:app --no-proxy-headers --no-access-log`，后端 8000 端口不对外发布。多级代理需先在入口核实来源和地址重写，避免将所有客户识别为负载均衡器。
- 普通管理员通过 `GET/PUT /api/internal/apikey/{id}/access` 查询和更新 `allowedIps`、`expiresAt`，写入须附 `revision` 和 `currentPassword`。`POST /api/internal/apikey/{id}/rotate` 仅对启用的企业 Key 开放，要求同样的版本与口令。版本冲突返回 409，刷新后重试。个人 Key 只由本人轮换，用户侧规则无法覆盖管理限制。详见 [客户接口](docs/client-api/toc-workspace.md)。
- 超级管理员可按 `GET /api/internal/admin/audits?keysOnly=true&limit=100` 查看密钥操作，带上本页末项 ID 作为 `before` 继续。账户安全事件只向本人公开。密钥轮换保留 ID 与历史用量，明文仅在创建和轮换成功时返回一次。
- Cookie 的 `Secure` 属性在生产必须开启。本地纯 HTTP 验收时才临时设置 `ADMIN_COOKIE_SECURE=false`。
- `toc-workspace` 只提供静态资源，不保存账户或 API Key。`/api/customer/*` 的客户 Session Cookie 与 `/api/internal/*` 管理员 Cookie 相互隔离，工作台前端不会把完整业务 Key 写入浏览器持久存储。

### ToC 发布与回滚

- 发布前检查工作台专用项目、销售价、项目渠道、至少一种可用的登录方式及登录配置密钥备份。共享项目不得包含 ToB Key 或启用 B2B 月结。生产开启 `TOC_COOKIE_SECURE=true`，`TOC_PUBLIC_BASE_URL` 必须是工作台实际访问的 HTTPS 根地址。
- 先用 `tools/verify_platform_local.py` 做本地联合验证，再按部署包步骤发布。验证同源响应、缓存头、静态资源和网关。支付路径的回归只用本地模拟上游。
- 静态页面异常时回到兼容的 `toc-workspace` 镜像并重载网关。暂停个人注册与登录可在后台关闭全部四种方式，或清空 `TOC_SHARED_PROJECT_NAME` 后重启 API。旧版 API 不读取后台登录开关，回滚前先核对环境配置及仍有效的会话与密钥，按需撤销。保留 SQLite 账户、密钥、钱包和历史。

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

### 业务 Key 风险排查

**发放与归属**

- 离线执行 `python -m scripts.platform_setup` 的只读检查，查看 `keyRisk`。`unassignedEnterpriseKeys` 表示活跃企业 Key 中缺少客户编号的数量。`webhookConfigured` 只表示通知参数已配置，不能证明接收端可达。预检核对必要表、版本、处理进度和触发器，不发送通知或推进检测进度。
- 每个客户的每个应用独立签发，分开生产、测试和批处理。为企业客户登记非敏感内部编号，如 `C-1001`，同一项目里同一客户使用相同编号。格式为 `C-` 加 2 到 24 位大写字母或数字。禁止将手机、邮箱或密钥作为名称、编号或搜索条件。
- 运营管理员在签发时提交可选 `customerRef`，或在“访问设置”中通过原有的版本检查、密码再认证和 CSRF 校验补登一次。客户编号由管理员维护，不从业务请求体或请求头获取。客户编号不能代替鉴权。错误分配时停用旧 Key，重新签发并核对归属。
- 企业 Key 没有编号时以 Key ID 作为独立统计对象。个人 Key 按个人账户 ID 归集，不按整个个人共享项目归集。调用时快照保留项目、归属、Key ID、版本及掩码。轮换、改绑项目、补登客户编号或重新启用会更换统计版本。旧告警不能停用新版本。
- 升级后轮换、注销或删除的 Key 会留下限时识别标记。系统使用独立前缀对原校验摘要再次散列，连同原归属、掩码和代次保留 30 天。只有在鉴权返回 `401 invalid_api_key` 且没有当前身份时，日志模块才查标记。命中的拒绝请求记在旧版本名下，不改变认证结果，也不能用来停用新版本。标记过期立即停止匹配，巡检时清理。升级前已轮换或无法匹配的凭证无法追溯。
- 先记录授权用途、允许的出口及批量任务时段。能固定出口时设置白名单，按客户授权设置有效期、额度和模型 QPS。鉴权只采用可信入口解析后的地址。来自公网的 `X-Forwarded-For` 和自报设备信息不作为身份凭证。

**检测口径**

单实例 API 在完成已识别业务 Key 的请求后写入 SQLite。后台合并约 150 毫秒内的唤醒信号，按日志 ID 递增读取，每批最多 256 条。处理进度、分钟统计和告警在同一个事务提交。启动时补读仍在窗口内的待处理记录。空闲时至多每 10 秒检查一次队列。任务与数据库恢复共用维护锁，页面是否打开不影响检测。长流式请求需结束后才计入日志。

| 告警 | 默认触发条件 | 服务器环境变量 |
|---|---|---|
| 多网段共用 | 同一版本近 10 分钟至少 12 次 HTTP 2xx 成功调用，涉及至少 5 个网段。IPv4 按 /24、IPv6 按 /48 合并 | `KEY_RISK_NETWORK_CALLS`、`KEY_RISK_NETWORKS` |
| 反复被拒 | 同一版本近 10 分钟因白名单、过期或已知失效 Key 被拒至少 8 次 | `KEY_RISK_DENIALS` |
| 短时批量生成 | 近 10 分钟单把 Key 至少 60 次符合条件的单轮生成，实际输出合计至少 60,000 Token，且占成功文本调用至少 80%。或成功文本调用总数达到 240 次 | `KEY_RISK_BURST_CALLS`、`KEY_RISK_BURST_TOKENS`、`KEY_RISK_VOLUME_CALLS` |
| 跨 Key 批量生成 | 同一项目、同一客户的多把 Key 各自未达短时阈值，合并后命中短时规则 | 沿用短时阈值 |
| 持续批量生成 | 同一项目、同一客户近 24 小时至少 300 次符合条件的单轮生成，占比至少 80%，实际输出合计至少 300,000 Token，涉及至少 6 个不同 UTC 小时时段 | `KEY_RISK_DAILY_CALLS`、`KEY_RISK_DAILY_TOKENS`、`KEY_RISK_DAILY_HOURS` |

窗口按 UTC 自然分钟计算，包含当前分钟。成功文本调用仅含成功返回的 Chat Completions 和 Responses，不含流式错误、断线、图片、视频和向量请求。单轮特征只记录一个布尔值，要求没有续接会话，输入为一个用户轮次或 Responses 的独立字符串。仅在 `inference_usage` 中能按服务器请求 ID、项目、业务 Key 匹配真实成功用量，输入不超过 1,024 Token 且有正输出时，才计入单轮样本。缺失用量单独标记，纯次数规则仍能提醒。模型计费和限额不受这些统计影响。

`KEY_RISK_SCAN_SECONDS` 默认 300，允许 30 到 3,600 秒。启动、定时和手动排查会复核短窗口及全天趋势。站内页面每 10 秒读取摘要，查看详情暂停列表自动刷新，自动轮询不会延长管理员会话空闲时间。告警为复核线索，不自动封禁。共享云出口、异地办公、正常的标注、翻译、评测与批处理可能命中。单一代理后面的最终操作者、低量分销和离线训练目的无法从请求元数据可靠判定。请按合同、客户确认与业务记录交叉核实。先观察完整业务周期，再由运营方调节阈值并重启单实例服务。

**运营复核**

1. 普通管理员进入“风险告警”，按类型、项目、客户编号、账户 ID、Key 名称或事件序号查询。先确认巡检状态、待发送和失败通知。在“巡检记录”查看最近 8 条运行结果及近 24 小时巡检、手动排查和故障统计。日志缺口指本次服务启动后写入失败的累计次数，不表示发生了零调用。最早的待处理日志超过 60 秒，或上次巡检超过规定间隔 60 秒仍未更新，系统会提示异常。
2. 展开告警，核实触发时的阈值、真实输出、样本网段和最近命中请求。跨 Key 的详情最多列出 8 个主要贡献版本，可逐一查看日志。详情中的停用按钮只针对最近命中且仍有效的那把 Key。其他 Key 必须单独核对。
3. 确认异常时可收紧来源和有效期、轮换企业 Key 或停用对应版本。管理员还可对个人 Key 添加限制或停用，不能代持有人轮换。停用仅阻止后续认证，不会取消已受理任务或抹掉用量。停用与审计同一事务写入，个人账户有相应安全事件。并发处置、轮换和改绑冲突返回 HTTP 409，须刷新复核。
4. 已处理或误报由管理员输入当前密码关闭。同一规则、项目与统计对象只保留一条未关闭事件，持续命中更新最近证据。关闭时标记已处理日志位置，10 分钟内不再开同类事件。冷却结束后有新增命中才会重新告警。历史审计和账单不被改写。
5. 业务日志可用请求 ID、来源 IP、公开模型、接口、结果和时间检索。CSV 按 Key 导出全部近 30 天调用，附带导出审计。来源地址、客户编号和请求元数据仍需限制访问。严禁要求客户发送 Key 原文。

| 普通管理员同源接口 | 行为 |
|---|---|
| `GET /api/internal/key-risks/summary` | 未处理数量、告警发送、自上次启动的日志缺口、积压秒数 `lagSeconds`、最近巡检和 `checksLastDay` 汇总 |
| `GET /api/internal/key-risks` | 支持 `status=open/closed/all/failed`、`rule`、`search`、`offset` 和 `limit`，每页上限 100 |
| `POST /api/internal/key-risks/scan` | 立即消费待处理日志并复核，记录发起人 |
| `POST /api/internal/key-risks/{id}/decision` | 提交 `action`、`apiKeyId`、`generation` 和 `currentPassword`。动作可取 `resolve`、`dismiss`、`suspend`、`retry`。前三项可附固定原因代码 `reason` |

复核原因由操作人选择，随处置记录写入审计。只在业务证据已经核实后选择“未经授权转售”或“未经授权训练”。需要先止损时可选择“暂时停用，待客户核实”。禁止录入客户对话或凭证。各动作支持的代码如下。

| 处置 | 可选原因 |
|---|---|
| `dismiss` | `authorized_usage`、`shared_gateway`、`outdated_client` |
| `resolve` | `access_tightened`、`rotated`、`client_updated`、`retired` |
| `suspend` | `possible_leak`、`unauthorized_resale`、`unapproved_training`、`pending_review` |

管理接口要求有效管理员 Session，写操作校验 CSRF。仅普通业务管理员可访问此列表和处置接口。超级管理员在管理安全审计中追溯操作，无需读取客户正文或直接操作业务 Key。游客、个人会话、Bearer Key 均不能访问。写操作不得自动重放。

**可选外部通知**

默认关闭。仅由服务器环境配置 `KEY_RISK_WEBHOOK_URL` 和 `KEY_RISK_WEBHOOK_SECRET`，两者一起启用或一起留空。使用自有 HTTPS 443 接收端，地址中禁止凭证、查询串与片段，不跟随重定向。用独立安全随机源生成至少 32 个字符的专用签名密钥，在受保护配置中分别提供给两端。不要使用带令牌的机器人 URL。无接收端时，仅站内列表和服务日志可查看新告警，管理员关掉页面后不会收到站外提醒。不会借用磁盘告警 SMTP。

新事件产生一条待发送记录。POST 正文为 UTF-8 JSON，仅有 `eventId`、`incidentId`、`rule`、`severity`、`openedAt`。`X-Star-Timestamp` 是十进制 Unix 秒。`X-Star-Signature` 为 `sha256=` 加上 HMAC-SHA256 的小写十六进制结果，消息为时间戳 ASCII 字节、一个英文句点与未经重编码的原始正文拼接。接收方应校验时间偏差，例如不超过 5 分钟，用常量时间比较签名，再按 `eventId` 持久化去重，持久化后返回 2xx。不要记录签名、Secret 或业务请求正文。

交付为至少一次尝试。非 2xx、连接错误或超时后按 15 秒、60 秒、5 分钟、30 分钟退避，五次失败后显示“通知失败”。恢复后可手动重试。后台约每 5 秒查看待发任务，崩溃或网络中断可能重复投递。关闭事件会取消尚未投递的重试，已在发送中的请求仍可能送达。未开启通知时产生的事件不会自动补发。

**持久化与隐私**

- 新调用日志只保存允许的元数据，包括受控路由模板、来源 IP、客户端类型、公开模型别名、耗时、状态、错误码和请求 ID。既不缓存整段流，也不保存提示词、模型回复、请求查询值、动态路径、原始 User-Agent、认证头、文件或幂等键原文。媒体短链不入调用日志。旧版正文在查询及导出时隐藏，原记录沿用 30 天保留期。旧备份或历史导出仍可能包含正文，需要单独控制访问和销毁。此约束只描述调用日志，供应商、业务任务、素材和账单有各自的数据处理规则。
- 近 10 分钟来源网段和近 24 小时统计在巡检时回收。调用明细与巡检记录保留 30 天，关闭的事件保留 90 天，未结事件持续保留。事件中保留最近命中摘要，30 天后对应请求详情可能已不可查。累计计数、操作审计和冻结账单不随调用明细清理。若数据库不可写，后台只能报告故障，不能保证补回从未落盘的请求。请同时监控磁盘空间、巡检时间与进程健康。
- 升级前先做加密备份并在隔离副本演练。幂等迁移给现有 Key 初始化版本，不把旧记录推断为当前版本的客户流量。新检查从带归属快照的调用开始。所有表和检测进度使用同一持久卷。恢复可能重放历史待发事件，接收端需保持去重。回滚必须考虑旧版再次记录正文的风险，保留现场并按下文恢复匹配版本的数据库与镜像。
- 设计参考 [OWASP 日志安全指南](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) 和 [OWASP API6 业务流程滥用](https://owasp.org/API-Security/editions/2023/en/0xa6-unrestricted-access-to-sensitive-business-flows/)。以上阈值是本项目的初始运营参数。

### SQLite 与审计备份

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

国内方舟视频用户标识的升级会为 `projects` 幂等增加 `ark_video_safety_required` 布尔列，默认值为 0，无需新增环境变量。更新前备份数据库，更新后先用普通管理员检查项目列表中的“自动补齐”。在客户完成[用户标识接入](docs/client-api/videos.md#视频用户标识)并核对客户编号后，仅将对应项目改为“必填”。同时更新客户工具，避免旧页面无法填写标识。可用业务 Key 访问 `GET /api/auth/me` 检查 `arkVideoSafetyRequired`，该操作不产生视频任务。

客户切换期间如需恢复兼容，可先改回“自动补齐”，保留来源监测和变更审计。若要回滚旧版程序，须协调客户暂停传入新字段，旧版会拒绝该参数，且不再自动上送标识。不要手动删除迁移列或历史日志。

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
