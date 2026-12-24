# 模型中转接入入口

客户公开接口统一见 [CLIENT_API.md](CLIENT_API.md)，或直接打开 [HTML 完整文档](CLIENT_API.html)。本页不再重复维护参数、模型清单和价格规则。

| 内容 | 入口 |
|---|---|
| 首次接入 | [快速开始](CLIENT_API.md#快速开始) |
| 全部模型对应接口 | [模型目录](docs/client-api/models.md#模型与接口对照表) |
| 模型价格与名称过滤 | [价格查询](docs/client-api/models.md#查询模型价格) |
| Chat / Responses / 视觉 / 翻译 | [文本接口](docs/client-api/text.md) |
| Seedream / GPT Image | [图片接口](docs/client-api/images.md) |
| 向量 | [向量接口](docs/client-api/embeddings.md) |
| TTS / ASR / 音频生成 | [音频接口](docs/client-api/audio.md) |
| 幂等、超时与错误 | [安全重试](docs/client-api/errors.md) |

特定调用方 RichiDrama 的改造说明仍见 [RICHIDRAMA_RELAY_ALIGNMENT.md](RICHIDRAMA_RELAY_ALIGNMENT.md)，不得覆盖客户公开契约。

## LinkCredit 文本渠道

超级管理员在项目下选择 LinkCredit 广州或硅谷，录入对应站点的 Key。两地账户权限、余额和凭证独立。普通管理员按上游账户已开通的模型配置渠道组。客户通过项目的业务 Key 调用 `POST /v1/chat/completions`，以 `GET /v1/models` 查看已绑定的模型别名。服务端将模型别名转换为固定引擎编号。渠道连通性检查查询目录，推理权限需另行验收。

Google、GPT、Claude 采购价包含跨境专线，支持人民币结算，开具 6% 技术服务费发票。月消费不足 30,000 元按原价 85% 结算，30,000 至 50,000 元（含两端）按 80%，超过 50,000 元按 78%。GPT-6.3 Astra 至 2027-01-31 限时按 70%。按商务提供的 25% 税收影响假设，常规三档税后成本分别为原价的 63.75%、60%、58.5%。这些百分比仅供采购测算，客户收费沿用项目计费条款。
