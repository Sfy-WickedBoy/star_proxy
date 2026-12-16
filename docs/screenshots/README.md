# Star Proxy 界面截图

[返回项目首页](../../README.md) · [公开页面与个人工作台](#公开页面与个人工作台) · [客户工具](#客户工具) · [普通管理员](#普通管理员) · [超级管理员](#超级管理员)

这 29 张截图于 2026 年 12 月 16 日从本地构建的前端截取，使用模拟接口和虚构数据。示例中的项目、账号、价格、用量、地址和密钥前缀仅用于说明界面。点击任意截图可查看大图。

## 公开页面与个人工作台

游客可直接查看目录与价格。登录后可管理多把 Key、查看共享余额和用量，并从「快速接入」复制示例。

| 公开首页 | 模型广场 |
|---|---|
| [![从首页进入模型广场、接入文档或工作台](workspace-home.jpg)](workspace-home.jpg) | [![按类型、厂商、能力和定价状态筛选模型](workspace-models.jpg)](workspace-models.jpg) |
| 从首页进入模型广场、接入文档或工作台。 | 按类型、厂商、能力和定价状态筛选模型。 |

| 模型对比 | 快速接入 |
|---|---|
| [![并排查看三款模型的输入输出单价和请求上限](model-comparison.jpg)](model-comparison.jpg) | [![切换接口和示例语言，复制含占位符的代码](workspace-quickstart.jpg)](workspace-quickstart.jpg) |
| 并排查看三款模型的输入输出单价和请求上限。 | 切换接口和示例语言，复制含占位符的代码。 |

| 个人 API Keys | 额度与用量 |
|---|---|
| [![按应用创建密钥，检查访问限制或查看用量](workspace-keys.jpg)](workspace-keys.jpg) | [![按日期、Key 和模型查找请求并核对余额](workspace-usage.jpg)](workspace-usage.jpg) |
| 按应用创建密钥，检查访问限制或查看用量。 | 按日期、Key 和模型查找请求并核对余额。 |

## 客户工具

独立部署的客户工具使用业务 Key 登录。下方模型测试取自本机演示环境，响应和用量均来自模拟调用。

| 项目素材库 | 视频生成 |
|---|---|
| [![上传图片、视频或音频，或通过 URL 登记素材](studio-assets.jpg)](studio-assets.jpg) | [![在提示词中引用素材并调整视频参数](studio-create.jpg)](studio-create.jpg) |
| 上传图片、视频或音频，或通过 URL 登记素材。 | 在提示词中引用素材并调整视频参数。 |

**本机模型测试**　查看模拟 Chat 的响应、Token 用量和请求 ID。

[![查看模拟 Chat 的响应、Token 用量和请求 ID](model-test.jpg)](model-test.jpg)

## 普通管理员

从项目和 API Keys 管理客户权限。在「项目模型」配置可用渠道，通过「客户视角预览」核对模型列表。排查单次请求时，从概览、Key 列表或风险告警进入调用日志。

| 概览 | 风险告警 |
|---|---|
| [![查看累计指标并从最近请求打开 Key 的调用日志](overview.jpg)](overview.jpg) | [![查看密钥共用或批量生成的告警与巡检状态](key-risks.jpg)](key-risks.jpg) |
| 查看累计指标并从最近请求打开 Key 的调用日志。 | 查看密钥共用或批量生成的告警与巡检状态。 |

| 项目 | 企业 API Keys |
|---|---|
| [![查看项目名称、标识与关联 Key 数量](projects.jpg)](projects.jpg) | [![按项目或状态筛选密钥，设置访问策略](api-keys.jpg)](api-keys.jpg) |
| 查看项目名称、标识与关联 Key 数量。 | 按项目或状态筛选密钥，设置访问策略。 |

| 项目模型 | 客户视角预览 |
|---|---|
| [![筛选可启用或缺少渠道的模型，配置渠道组](project-models.jpg)](project-models.jpg) | [![按项目或具体 Key 预览客户可见模型](customer-preview.jpg)](customer-preview.jpg) |
| 筛选可启用或缺少渠道的模型，配置渠道组。 | 按项目或具体 Key 预览客户可见模型。 |

| 模型价格 | 模型限流 |
|---|---|
| [![按账期、厂商、类型和定价状态查找模型单价](model-prices.jpg)](model-prices.jpg) | [![按 Key 调整 QPS，区分本地拒绝与上游 429](model-rate-limits.jpg)](model-rate-limits.jpg) |
| 按账期、厂商、类型和定价状态查找模型单价。 | 按 Key 调整 QPS，区分本地拒绝与上游 429。 |

| 计费账单 | ToC 额度 |
|---|---|
| [![按项目和月份核对账单与结算状态](billing.jpg)](billing.jpg) | [![向个人账户发放免费额度，核对余额与更正记录](toc-wallet.jpg)](toc-wallet.jpg) |
| 按项目和月份核对账单与结算状态。 | 向个人账户发放免费额度，核对余额与更正记录。 |

| 额度与用量 | 调用日志 |
|---|---|
| [![设置项目总额度和 Key 子额度](quotas.jpg)](quotas.jpg) | [![按 Key、请求 ID、模型和结果定位调用](call-logs.jpg)](call-logs.jpg) |
| 设置项目总额度和 Key 子额度。 | 按 Key、请求 ID、模型和结果定位调用。 |

**接入说明**　搜索接口、查看快速开始或下载 HTML 文档。

[![搜索接口、查看快速开始或下载 HTML 文档](api-docs.jpg)](api-docs.jpg)

## 超级管理员

超级管理员管理平台安全、供应商渠道和全局销售价。项目模型的启用、客户额度发放与账单处理由普通管理员执行。

| 安全管理 | 管理员账号 |
|---|---|
| [![检查登录告警、TOTP、来源 IP 与会话](admin-security.jpg)](admin-security.jpg) | [![管理普通管理员和 ToC 账户状态](admin-users.jpg)](admin-users.jpg) |
| 检查登录告警、TOTP、来源 IP 与会话。 | 管理普通管理员和 ToC 账户状态。 |

| 供应商渠道 | 全局模型价目 |
|---|---|
| [![按项目管理渠道、容量、凭证轮换和启停](provider-channels.jpg)](provider-channels.jpg) | [![维护销售价与生效账期](global-rates.jpg)](global-rates.jpg) |
| 按项目管理渠道、容量、凭证轮换和启停。 | 维护销售价与生效账期。 |

| 磁盘与邮件 | 备份与恢复 |
|---|---|
| [![设置磁盘阈值、发件账号和收件人](disk-email.jpg)](disk-email.jpg) | [![查看自动备份记录和完整性校验入口](backups.jpg)](backups.jpg) |
| 设置磁盘阈值、发件账号和收件人。 | 查看自动备份记录和完整性校验入口。 |

**安全审计**　追溯密钥操作和风险告警复核。

[![追溯密钥操作和风险告警复核](admin-audits.jpg)](admin-audits.jpg)

## 更新规则

- 使用仓库中的真实组件和本地模拟接口。管理端示例参考 [控制台测试](../../tests/console.test.tsx) 和 [风险告警测试](../../tests/key-risk-center.test.tsx)，个人工作台参考[工作台测试](../../toc-portal/src/App.test.tsx)。模型名称和能力来自[文档目录](../../tools/client-docs/models.json)。
- 仅使用演示数据，不访问生产 API，不发送真实短信、邮件或付费生成请求。禁止出现可用密钥、Cookie、CSRF、二维码、恢复码、真实客户日志或带有效签名的媒体 URL。
- 等待页面完成加载，检查错误提示、遮挡、表格可读性与敏感信息。保持界面原貌，不改写截图中的数字或按钮。
- 同步检查[项目首页](../../README.md#界面预览)、相关前端 README 及本页的文件路径、说明和替代文本。
