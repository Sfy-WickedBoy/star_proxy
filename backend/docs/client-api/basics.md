# 鉴权与通用约定

[文档首页](../../CLIENT_API.md) · [鉴权与通用约定](basics.md) · [错误与安全重试](errors.md)

## 鉴权

模型和素材请求必须携带星辰平台签发的业务 API Key。`/health` 和 `/api/public/models` 可匿名读取，工作台账户接口使用独立会话。业务接口请求头格式如下：

```http
Authorization: Bearer vap_live_xxx
Accept: application/json
```

JSON 请求还需携带 `Content-Type: application/json`。

- **单 IP 绑定**　首次鉴权成功时绑定一个出口 IP，包括验证 Key、查询模型、读取素材和创作空间调用。即使后续业务参数错误或上游失败，绑定也会保留。白名单为空或包含多个地址、网段时同样只绑定一个 IP。同网段内的其他地址、不同 IPv6 地址以及无法识别来源的请求均返回 `403 api_key_ip_denied`。同一出口可使用多把 Key。
- **更换出口**　请先确认新地址符合所有白名单，再轮换密钥，从新服务器验证。企业 Key 由普通管理员轮换，个人 Key 由持有人在工作台轮换。原密钥立即失效。仅修改白名单不会更换绑定。
- **项目范围**　同一项目的有效业务 Key 共享已开通的模型，每把 Key 单独校验 IP 白名单、有效期和额度。私有素材还会校验素材账号归属。请勿在请求中指定 `projectName`、供应商、渠道、Base URL 或供应商 API Key。
- **密钥安全**　只在服务端保存业务 Key，不要写入网页代码、公开仓库、日志或 URL。

## 基础接口

### 健康检查

```bash
curl "https://api.richbest.cn/health"
```

该接口无需鉴权。

### 验证 API Key

```bash
export BASE_URL="https://api.richbest.cn"
export API_KEY="vap_live_xxx"

curl "$BASE_URL/api/auth/me" \
  -H "Authorization: Bearer $API_KEY"
```

新建企业项目的默认响应示例

```json
{
  "authenticated": true,
  "apiKeyId": "3ee92a25-4dd8-42c6-9af5-b8d74891f870",
  "arkVideoSafetyRequired": true
}
```

该接口不会返回客户项目名、供应商凭证或模型渠道信息。

创建国内 Seedance 视频前，用实际发起请求的 Key 检查返回值。切换项目、换用 Key 或管理员调整设置后请重新查询。

| 成功响应 | 创建视频时怎么填 |
| --- | --- |
| `"arkVideoSafetyRequired": true` | 在请求体顶层传入 [`safety_identifier`](videos.md#视频用户标识)。新建企业项目默认必填，配置 IP 白名单后仍须传入。 |
| 响应中没有 `arkVideoSafetyRequired` | 可省略标识。个人 Key 始终按所属账号识别。企业 Key 传入有效标识时按用户识别，省略时才按[自动补齐规则](videos.md#视频用户标识)处理。 |

已有项目保留原设置，增发或轮换 Key 不会改变项目要求。鉴权失败时请先处理错误，不能据此判断标识可省略。

## 地址与示例约定

正式 API 根地址为 `https://api.richbest.cn`。本文的 curl 示例使用 Bash 语法，并复用以下环境变量：

```bash
export BASE_URL="https://api.richbest.cn"
export API_KEY="替换为管理员签发的业务Key"
```

### 拼接请求地址

- **curl 请求**　示例路径已包含 `/v1` 或 `/api`，拼接根地址时不要重复添加前缀。
- **OpenAI 兼容客户端**　模型接口的 Base URL 通常填写 `https://api.richbest.cn/v1`。视频和素材接口使用完整的 `/api/...` 路径。

### 选择模型和接口

1. 调用 [`GET /v1/models`](models.md#查询可用模型)，将返回的 `id` 原样填入请求的 `model`。
2. 按 `manufacturer` 在目录中找到对应厂商。对照 `capabilities` 选用接口和参数。同名模型的不同渠道可能支持不同能力，平台为每次请求选择兼容渠道。
3. 用 [`GET /v1/pricing`](models.md#查询模型价格) 核对单价。价格按模型统一配置，切换渠道不改变单价。

模型和价格查询均不返回供应商信息。阅读不同渠道的示例不会切换项目渠道，请勿在请求体中添加 `provider` 或 `channel`。

### 替换示例值

- **媒体地址**　将 `customer.example.com`、`cdn.example.com`、`provider.example.com` 和 `example.com` 等占位地址换成可公开访问的真实地址。本地上传时准备同名文件。
- **资源 ID**　将 `group-xxxxxxxx`、`asset-xxxxxxxx`、`upload_*` 和 `$TASK_ID` 换成创建或上传接口返回的 ID。
- **幂等键**　每次新的生图、视频或识别操作使用新的幂等键。关闭 SDK 自动重试。需要恢复同一请求时保留原键，按[安全重试规则](errors.md#幂等与断线恢复)处理。

## 响应与请求标识

- JSON 接口按 HTTP 状态和响应正文共同判断结果；异步任务提交成功不代表生成成功。
- 文本流式响应为 `text/event-stream`；语音合成成功为音频二进制，不能统一按 JSON 解析。
- 响应头 `X-Request-Id` 用于排查；`/v1/*` 错误还包含顶层 `request_id`。
- 保留未知的扩展字段兼容性：只依赖本文承诺字段，不因供应商增加字段而报错。

### 保存媒体结果

图片、视频和音频生成结果直接返回供应商提供的 HTTPS URL。链接可能过期或含有签名参数，请及时下载保存，避免将完整 URL 写入日志。平台不会自动保存到 TOS 或登记为素材。

服务端无法读取媒体用于计量时，生成结果仍正常返回，用量可能显示待核算。旧版 `/v1/media/{token}` 链接继续兼容。
