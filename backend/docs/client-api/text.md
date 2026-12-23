# 文本对话、视觉理解与翻译

请求体顶层必填 [`safety_identifier`](basics.md#模型用户标识)。请将示例值替换为当前用户的固定脱敏 ID。

[文档首页](../../CLIENT_API.md) · [鉴权与通用约定](basics.md) · [错误与安全重试](errors.md)

## 文本接口概览

根据 `/v1/models` 返回的能力选择接口。Chat Completions 使用 `messages`，Responses 使用 `input`。

```text
POST /v1/chat/completions
POST /v1/responses
```

**模型名称**　`model` 必须填写 `/v1/models` 返回的别名。服务端将别名映射到固定的上游模型 ID，并在响应中还原为别名。请求不能覆盖上游 ID。

**Coze-2.2-Turbo**　项目开通后，使用 `coze-2.2-turbo` 调用 Chat 或 Responses，两者都支持 JSON、SSE 和图片理解。Chat 使用 `image_url`，Responses 使用 `input_image`。当前开放文本和图片输入，音视频输入会返回 `422 model_operation_unsupported`。如需关闭思考，Chat 传 `"reasoning_effort":"minimal"`，Responses 传 `"reasoning":{"effort":"minimal"}`。详见[调用示例](model-reference.md#coze-22-turbo)。

**腾讯模型**　Vega-VL 已停止接收新请求，历史调用记录保留。腾讯视觉和生图目前仅开放 [TokenHub Vega图片](vega-image-vl.md)。

## Chat Completions

`POST /v1/chat/completions`

接口兼容 OpenAI 的 JSON 和 SSE 格式。下面的请求一次性返回 JSON 结果。

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "glm-5.2",
    "safety_identifier": "userid-7f2a94bc51e8",
    "messages": [{"role": "user", "content": "请用三句话介绍产品"}],
    "stream": false
  }'
```

### 流式调用

将 `stream` 设置为 `true`，响应类型为 `text/event-stream`。使用 curl 时加上 `-N` 关闭输出缓冲。

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-v4.1-flash-1214",
    "safety_identifier": "userid-7f2a94bc51e8",
    "messages": [{"role": "user", "content": "用一句话介绍杭州"}],
    "stream": true,
    "stream_options": {"include_usage": true}
  }'
```

- **读取事件**　服务端逐段转发标准 SSE 数据。客户端应逐行处理 `data:` 事件，以正常终止事件判断完成。
- **处理中断**　只有在尚未送达任何流式内容且确认上游未受理时，服务端才可能安全切换渠道。开始输出后若连接中断，服务端不会自动重放写请求。
- **读取用量**　流式 Chat 可通过 `stream_options.include_usage=true` 请求用量。若上游返回 Token，在 `[DONE]` 前读取 `choices: []` 的用量事件。流式 Responses 从 `response.completed` 事件的 `response.usage` 读取。断流或异常不会记为成功用量。

### 两种接口的请求字段

`model` 必填且最长 128 个字符。`stream` 如提供必须为布尔值。以下是平台允许接收的字段，具体模型是否支持某项能力以 `/v1/models` 和供应商响应为准。

Chat Completions 当前接受的顶层字段为：

```text
model, safety_identifier, messages, stream, stream_options, frequency_penalty, function_call,
functions, logit_bias, logprobs, top_logprobs, max_completion_tokens,
max_tokens, n, parallel_tool_calls, presence_penalty, reasoning_effort,
response_format, seed, service_tier, stop, store, temperature, tool_choice,
tools, top_p, user, metadata, thinking_enabled, reasoning_split
```

Responses 当前接受的顶层字段为：

```text
model, input, stream, background, conversation, include, instructions,
max_output_tokens, max_tool_calls, metadata, parallel_tool_calls,
previous_response_id, prompt, reasoning, safety_identifier, service_tier,
store, stream_options, temperature, text, tool_choice, tools, top_logprobs,
top_p, truncation, user
```

- `422 text_parameter_unsupported` 表示请求含有兼容白名单之外的顶层字段。
- `422 route_override_forbidden` 表示请求含有 `provider`、`channel`、`base_url`、`api_key`、`project` 或 `project_name` 等内部路由字段。

## Responses

`POST /v1/responses`

Responses 示例：

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "glm-5.2",
    "safety_identifier": "userid-7f2a94bc51e8",
    "input": "列出三条新品发布检查项",
    "stream": false
  }'
```

## 翻译模型

`doubao-seed-translation` **只支持 Responses API**，不支持 Chat Completions 或 SSE。

每个待翻译文本都须在 `input_text` 中提供 `translation_options.target_language`。省略 `source_language` 时，模型会自动识别源语言。

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "doubao-seed-translation",
    "safety_identifier": "userid-7f2a94bc51e8",
    "input": [{
      "role": "user",
      "content": [{
        "type": "input_text",
        "text": "你好",
        "translation_options": {
          "source_language": "zh",
          "target_language": "en"
        }
      }]
    }],
    "stream": false
  }'
```

## 视觉理解

识图模型使用 OpenAI 兼容的图文消息，例如：

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "doubao-seed-2.0-lite",
    "safety_identifier": "userid-7f2a94bc51e8",
    "messages": [{
      "role": "user",
      "content": [
        {"type": "image_url", "image_url": {"url": "https://customer.example.com/product.jpg"}},
        {"type": "text", "text": "描述图片中的商品和可见文字"}
      ]
    }],
    "stream": false
  }'
```

只有 `/v1/models` 返回的 `capabilities.imageInput=true` 模型接受图片内容；其他文本模型传入图片会返回 `model_image_input_unsupported`。

## 读取结果

| 接口 | 非流式结果 | 流式结果 |
|---|---|---|
| Chat Completions | 从 `choices[].message.content` 读取文本 | 累加 `choices[].delta` 中的增量，通常以 `data: [DONE]` 结束 |
| Responses | 从 `output` 消息中的 `output_text` 内容项读取文本 | 按 Responses 的事件类型与终态事件解析 |

两种接口不能混用解析器。流中可能出现错误事件，见[流式错误](errors.md#流式错误)。

**Token 用量**　Chat 通常使用 `prompt_tokens` 和 `completion_tokens`，Responses 通常使用 `input_tokens` 和 `output_tokens`。平台保留上游实报的字段名和数值。总量 `total_tokens`、缓存和推理等细分字段均可缺省。上游未提供 Token 时不会用本地分词结果补齐。细分项不能重复加到总量上。

Chat 成功响应结构示例（内容和用量仅为示意）：

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "created": 1792108800,
  "model": "glm-5.2",
  "choices": [
    {"index": 0, "message": {"role": "assistant", "content": "你好。"}, "finish_reason": "stop"}
  ],
  "usage": {"prompt_tokens": 8, "completion_tokens": 3, "total_tokens": 11}
}
```
