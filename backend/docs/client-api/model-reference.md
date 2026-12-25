# 按供应商和模型接入

[文档首页](../../CLIENT_API.md) · [模型目录与价格](models.md) · [素材接口](assets.md)

## Anthropic

### `claude-fable-5`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-fable-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-fable-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-fable-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5-1`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5-1`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-1",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-fable-5-1",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5-1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5-1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5-1`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5-1`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-fable-5-1",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5-1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5-1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5-1`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5-1`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-fable-5-1",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5-1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5-1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5-2`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5-2`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-2",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-fable-5-2",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5-2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5-2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5-2`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5-2`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-fable-5-2",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5-2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5-2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5-2`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5-2`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-fable-5-2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-fable-5-2",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5-2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5-2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-haiku-4-5-20251001`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-haiku-4-5-20251001`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-4-5-20251001",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-4-5-20251001",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-4-5-20251001",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-haiku-4-5-20251001",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-haiku-4-5-20251001" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-haiku-4-5-20251001` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-haiku-5-5`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-haiku-5-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-5-5",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-haiku-5-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-haiku-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-haiku-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-haiku-5-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-haiku-5-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-haiku-5-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-haiku-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-haiku-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-haiku-5-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-haiku-5-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-haiku-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-haiku-5-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-haiku-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-haiku-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-5-20251101`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-5-20251101`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-5-20251101",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-5-20251101",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-5-20251101",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-4-5-20251101",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-5-20251101" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-5-20251101` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-6`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-6`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-6",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-4-6",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-7`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-7`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-7",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-7",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-7",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-4-7",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-7" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-7` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-8`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-8`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-8",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-8",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-8",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-4-8",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-8" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-8` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-8`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-8`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-8",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-8",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-4-8",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-8" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-8` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-8`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-8`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-8",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-4-8",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-4-8",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-8" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-8` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-5`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-5-5`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-5-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5-5",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-5-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-5-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-5-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-5-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-5-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-5-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-opus-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-opus-5-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-4-5-20250929`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-4-5-20250929`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-4-5-20250929",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-4-5-20250929",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-4-5-20250929",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-sonnet-4-5-20250929",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-4-5-20250929" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-4-5-20250929` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-4-6`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-4-6`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-4-6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-4-6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-4-6",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-sonnet-4-6",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-4-6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-4-6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-5`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-sonnet-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-sonnet-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-sonnet-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-5-5`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-5-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5-5",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-sonnet-5-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-5-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-5-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-sonnet-5-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-5-5`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-5-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "claude-sonnet-5-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "claude-sonnet-5-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## DeepSeek

### `deepseek-v4.1-flash-1017`

2026-10-17 标准版，支持文本对话和图片理解。此 ID 固定使用 1017 版本，项目需单独开通。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4.1-flash-1017`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash-1017",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash-1017",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash-1017",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash-1017",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4.1-flash-1017",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4.1-flash-1017" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4.1-flash-1017` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4.1-flash-1214`

2026-12-14 标准版，支持文本对话和图片理解。此 ID 固定使用 1214 版本，项目需单独开通。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4.1-flash-1214`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash-1214",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash-1214",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash-1214",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash-1214",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4.1-flash-1214",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4.1-flash-1214" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4.1-flash-1214` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4.1-flash`

兼容 ID，沿用项目已有配置，无法保证固定版本。需要指定日期时，请先在 /v1/models 中核对带 1017 或 1214 后缀的 ID。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4.1-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4.1-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4.1-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4.1-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4.1-flash`

兼容 ID，沿用项目已有配置，无法保证固定版本。需要指定日期时，请先在 /v1/models 中核对带 1017 或 1214 后缀的 ID。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4.1-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4.1-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4.1-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4.1-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4.1-flash`

兼容 ID，沿用项目已有配置，无法保证固定版本。需要指定日期时，请先在 /v1/models 中核对带 1017 或 1214 后缀的 ID。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4.1-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4.1-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4.1-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4.1-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4.1-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-pro`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

支持配置火山引擎或 DeepSeek 官方接入类型；具体操作和流式能力以本次请求可用渠道的共同能力为准。模型销售单价由平台统一设置，不随渠道变化。DeepSeek 官方 Responses 为无状态接口，不支持 previous_response_id、conversation、store 等参数；提交不支持的参数返回 422。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-pro`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

支持配置火山引擎或 DeepSeek 官方接入类型；具体操作和流式能力以本次请求可用渠道的共同能力为准。模型销售单价由平台统一设置，不随渠道变化。DeepSeek 官方 Responses 为无状态接口，不支持 previous_response_id、conversation、store 等参数；提交不支持的参数返回 422。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-pro`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

支持配置火山引擎或 DeepSeek 官方接入类型；具体操作和流式能力以本次请求可用渠道的共同能力为准。模型销售单价由平台统一设置，不随渠道变化。DeepSeek 官方 Responses 为无状态接口，不支持 previous_response_id、conversation、store 等参数；提交不支持的参数返回 422。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-pro`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

支持配置火山引擎或 DeepSeek 官方接入类型；具体操作和流式能力以本次请求可用渠道的共同能力为准。模型销售单价由平台统一设置，不随渠道变化。DeepSeek 官方 Responses 为无状态接口，不支持 previous_response_id、conversation、store 等参数；提交不支持的参数返回 422。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-chat`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-chat`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-chat",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-chat",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-chat",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-chat" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-chat` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-reasoner`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-reasoner`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-reasoner",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-reasoner",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-reasoner",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-reasoner" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-reasoner` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-flash`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "deepseek-v4-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "deepseek-v4-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## Google

### `gemini-2.5-flash`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-2.5-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-2.5-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-2.5-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-2.5-flash",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-2.5-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-2.5-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-2.5-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-2.5-flash-lite`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-2.5-flash-lite`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-2.5-flash-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-2.5-flash-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-2.5-flash-lite",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-2.5-flash-lite",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-2.5-flash-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-2.5-flash-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-2.5-pro`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-2.5-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-2.5-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-2.5-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-2.5-pro",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-2.5-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-2.5-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-2.5-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.1-flash-lite`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.1-flash-lite`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-flash-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-flash-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-flash-lite",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.1-flash-lite",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.1-flash-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.1-flash-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.1-pro-preview`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.1-pro-preview`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-pro-preview",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-pro-preview",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-pro-preview",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.1-pro-preview",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.1-pro-preview" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.1-pro-preview` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.5-flash`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.5-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.5-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.5-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.5-flash",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.5-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.5-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.5-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.5-flash-lite`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.5-flash-lite`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.5-flash-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.5-flash-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.5-flash-lite",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.5-flash-lite",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.5-flash-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.5-flash-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.6-flash`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.6-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.6-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.6-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.6-flash",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.6-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.6-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.6-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.7-flash`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.7-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.7-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.7-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.7-flash",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.7-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.7-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.7-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.8-flash`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.8-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.8-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.8-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.8-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.8-flash`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.8-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.8-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.8-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.8-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.8-flash`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.8-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.8-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.8-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.8-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3-pro-image-preview`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3-pro-image-preview`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3-pro-image-preview",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3-pro-image-preview",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3-pro-image-preview",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3-pro-image-preview" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3-pro-image-preview` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-4-argon`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-4-argon`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-argon",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-argon",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-argon",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-4-argon",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-4-argon" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-4-argon` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-4-argon`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-4-argon`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-argon",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-argon",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-4-argon",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-4-argon" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-4-argon` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-4-argon`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-4-argon`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-argon",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-argon",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-4-argon",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-4-argon" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-4-argon` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-4-carbon`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-4-carbon`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-carbon",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-carbon",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-carbon",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-4-carbon",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-4-carbon" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-4-carbon` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-embedding-001`

文本向量化

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-embedding-001`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-embedding-001",
  "input": "星辰平台模型目录"
}'
```

#### 返回结果

```json
{
  "object": "list",
  "model": "gemini-embedding-001",
  "data": [
    {
      "object": "embedding",
      "index": 0,
      "embedding": [
        0.01,
        -0.02
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 4,
    "total_tokens": 4
  }
}
```

usage 中的 Token 来自上游。未提供的字段省略，不默认返回零输出 Token。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-embedding-001" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-embedding-001` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.1-pro`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.1-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.1-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.1-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.1-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.1-pro`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.1-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-3.1-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-3.1-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.1-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.1-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-4-hydrogen`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-4-hydrogen`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-hydrogen",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-hydrogen",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-4-hydrogen",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-4-hydrogen" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-4-hydrogen` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-4-hydrogen`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-4-hydrogen`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-hydrogen",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gemini-4-hydrogen",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gemini-4-hydrogen",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-4-hydrogen" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-4-hydrogen` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## OpenAI

### `gpt-image-2`

同步文生图；最多 10 张，原生返回 Base64

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-image-2`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：10 |
| `size` | 否 | 像素尺寸，例如 1024x1024；不能使用 1K/2K 简写 |
| `response_format` | 否 | url 或 b64_json；原生返回 Base64，此参数不传往上游，按 data[].b64_json 读取 |
| `quality` | 否 | auto、low、medium、high；默认 auto |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-image-2",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "size": "1024x1024",
  "response_format": "b64_json"
}'
```

#### 模型限制

当前只开放文生图，不提供参考图编辑、流式或 -gp 异步生图。

最多 10 张，不支持自定义尺寸、透明背景或显式 output_format/output_compression。可选背景仅 auto、opaque。

size 可选 auto、1024x1024、1536x1024、1024x1536、2048x2048、2048x1152、3840x2160、2160x3840。不能使用 1K/2K 简写。

不接受 image、watermark、style、seed、tools、moderation 等其他渠道字段。原生返回 Base64，usage 中的 Token 及细分字段由上游提供，缺失表示未知。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "gpt-image-2",
  "data": [
    {
      "b64_json": "BASE64_IMAGE_DATA"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-2`

生图；ModelTop最多10张

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-image-2`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 像素尺寸，例如 1024x1024；不能使用 1K/2K 简写 |
| `response_format` | 否 | url 或 b64_json；默认 url |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-image-2",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "size": "1024x1024",
  "response_format": "url"
}'
```

#### 模型限制

当前单次只能生成 1 张；不要套用其他渠道的多图、自定义尺寸、透明背景或图片 Token 能力。示例仅使用当前已接入的同步文生图字段。其他兼容选项由服务校验，不作为本页可用能力承诺。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "gpt-image-2",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-2.5-flare`

文生图；最多 10 张

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-image-2.5-flare`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：10 |
| `size` | 否 | 像素尺寸，例如 1024x1024；不能使用 1K/2K 简写 |
| `response_format` | 否 | url 或 b64_json；原生返回 Base64，此参数不传往上游，按 data[].b64_json 读取 |
| `quality` | 否 | auto、low、medium、high、xhigh、max；默认 auto |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-image-2.5-flare",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "size": "1024x1024",
  "response_format": "b64_json"
}'
```

#### 模型限制

当前只开放文生图，不提供参考图编辑、流式或 -gp 异步生图。

支持透明背景、自定义尺寸、png/jpeg/webp 和输出压缩率。透明背景不能输出 JPEG。

size 可选 auto、1024x1024、1536x1024、1024x1536、2048x2048、2048x1152、3840x2160、2160x3840。不能使用 1K/2K 简写。

自定义尺寸边长≤3840，均为16的倍数，宽高比≤3:1，总像素655360～8294400。background 为 auto/opaque/transparent；output_format 为 png/jpeg/webp；仅 JPEG/WebP 可设置整数 output_compression=0..100。

不接受 image、watermark、style、seed、tools、moderation 等其他渠道字段。原生返回 Base64，usage 中的 Token 及细分字段由上游提供，缺失表示未知。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "gpt-image-2.5-flare",
  "data": [
    {
      "b64_json": "BASE64_IMAGE_DATA"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-2.5-flare" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-2.5-flare` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-2.5-sunburst`

文生图；最多 10 张

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-image-2.5-sunburst`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：10 |
| `size` | 否 | 像素尺寸，例如 1024x1024；不能使用 1K/2K 简写 |
| `response_format` | 否 | url 或 b64_json；原生返回 Base64，此参数不传往上游，按 data[].b64_json 读取 |
| `quality` | 否 | auto、low、medium、high、xhigh、max；默认 auto |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-image-2.5-sunburst",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "size": "1024x1024",
  "response_format": "b64_json"
}'
```

#### 模型限制

当前只开放文生图，不提供参考图编辑、流式或 -gp 异步生图。

支持透明背景、自定义尺寸、png/jpeg/webp 和输出压缩率。透明背景不能输出 JPEG。

size 可选 auto、1024x1024、1536x1024、1024x1536、2048x2048、2048x1152、3840x2160、2160x3840。不能使用 1K/2K 简写。

自定义尺寸边长≤3840，均为16的倍数，宽高比≤3:1，总像素655360～8294400。background 为 auto/opaque/transparent；output_format 为 png/jpeg/webp；仅 JPEG/WebP 可设置整数 output_compression=0..100。

不接受 image、watermark、style、seed、tools、moderation 等其他渠道字段。原生返回 Base64，usage 中的 Token 及细分字段由上游提供，缺失表示未知。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "gpt-image-2.5-sunburst",
  "data": [
    {
      "b64_json": "BASE64_IMAGE_DATA"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-2.5-sunburst" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-2.5-sunburst` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4.1`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4.1`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4.1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4.1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4.1",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-4.1",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4.1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4.1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4.1-mini`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4.1-mini`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4.1-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4.1-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4.1-mini",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-4.1-mini",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4.1-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4.1-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4o`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4o`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4o",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4o",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4o",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-4o",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4o" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4o` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4o-mini`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4o-mini`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4o-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4o-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4o-mini",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-4o-mini",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4o-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4o-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4o-mini-tts`

语音合成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/audio/speech`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4o-mini-tts`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待合成文本 |
| `voice` | 是 | 供应商支持的音色 ID |
| `response_format` | 否 | 音频格式，默认 mp3 |
| `speed` | 否 | 语速参数，按当前模型能力设置 |

成功时响应为音频二进制。供应商没有返回的音频用量保持未知；平台不会估算为零。
#### 请求示例

```bash
curl "$BASE_URL/v1/audio/speech" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4o-mini-tts",
  "input": "你好，欢迎使用星辰平台。",
  "voice": "alloy",
  "response_format": "mp3"
}'
```



#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4o-mini-tts" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4o-mini-tts` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4o-transcribe`

录音识别

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口与请求参数

`POST /v1/audio/transcriptions`

请求参数：模型 ID 与可访问的 HTTPS 音频 URL。

后端会安全下载 HTTPS 音频 URL，再以标准 multipart 文件上传 MaxModel。

#### 请求示例

```bash
curl "$BASE_URL/v1/audio/transcriptions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-4o-transcribe",
  "url": "https://customer.example.com/audio.mp3"
}'
```

#### 查询任务

```bash
curl "$BASE_URL/v1/audio/transcriptions/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

#### 查询结果

使用同一业务 Key 查询创建的任务；只在终态成功后读取识别文本。任务幂等键与请求体保持不变。

#### 响应结果

成功查询返回归一化的识别文本；供应商没有返回的 usage 保持未知。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4o-transcribe" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4o-transcribe` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.1`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.1`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.1",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.1",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.2`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.2`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.2",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.2",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.2-pro`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.2-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.2-pro",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.2-pro",
  "input": "用一句话描述春天",
  "stream": true
}'
```

按 Responses SSE 事件逐段读取；不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.2-pro",
  "input": [
    {
      "role": "user",
      "content": [
        {
          "type": "input_text",
          "text": "描述图片中的商品"
        },
        {
          "type": "input_image",
          "image_url": "https://customer.example.com/product.jpg"
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "resp_example",
  "object": "response",
  "model": "gpt-5.2-pro",
  "output": [
    {
      "type": "message",
      "content": [
        {
          "type": "output_text",
          "text": "你好。"
        }
      ]
    }
  ],
  "usage": {
    "input_tokens": 8,
    "output_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.2-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.2-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.3-codex`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.3-codex`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.3-codex",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.3-codex",
  "input": "用一句话描述春天",
  "stream": true
}'
```

按 Responses SSE 事件逐段读取；不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.3-codex",
  "input": [
    {
      "role": "user",
      "content": [
        {
          "type": "input_text",
          "text": "描述图片中的商品"
        },
        {
          "type": "input_image",
          "image_url": "https://customer.example.com/product.jpg"
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "resp_example",
  "object": "response",
  "model": "gpt-5.3-codex",
  "output": [
    {
      "type": "message",
      "content": [
        {
          "type": "output_text",
          "text": "你好。"
        }
      ]
    }
  ],
  "usage": {
    "input_tokens": 8,
    "output_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.3-codex" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.3-codex` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.4`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.4`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.4",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.4" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.4` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.4-mini`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.4-mini`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4-mini",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.4-mini",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.4-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.4-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.4-nano`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.4-nano`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4-nano",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4-nano",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4-nano",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.4-nano",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.4-nano" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.4-nano` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.4-pro`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.4-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4-pro",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4-pro",
  "input": "用一句话描述春天",
  "stream": true
}'
```

按 Responses SSE 事件逐段读取；不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.4-pro",
  "input": [
    {
      "role": "user",
      "content": [
        {
          "type": "input_text",
          "text": "描述图片中的商品"
        },
        {
          "type": "input_image",
          "image_url": "https://customer.example.com/product.jpg"
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "resp_example",
  "object": "response",
  "model": "gpt-5.4-pro",
  "output": [
    {
      "type": "message",
      "content": [
        {
          "type": "output_text",
          "text": "你好。"
        }
      ]
    }
  ],
  "usage": {
    "input_tokens": 8,
    "output_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.5`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.5",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.5-pro`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.5-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.5-pro",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.5-pro",
  "input": "用一句话描述春天",
  "stream": true
}'
```

按 Responses SSE 事件逐段读取；不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.5-pro",
  "input": [
    {
      "role": "user",
      "content": [
        {
          "type": "input_text",
          "text": "描述图片中的商品"
        },
        {
          "type": "input_image",
          "image_url": "https://customer.example.com/product.jpg"
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "resp_example",
  "object": "response",
  "model": "gpt-5.5-pro",
  "output": [
    {
      "type": "message",
      "content": [
        {
          "type": "output_text",
          "text": "你好。"
        }
      ]
    }
  ],
  "usage": {
    "input_tokens": 8,
    "output_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.5-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.5-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-luna`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-luna`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-luna",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.6-luna",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-luna" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-luna` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-luna`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-luna`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.6-luna",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-luna" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-luna` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-luna`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-luna`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.6-luna",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-luna" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-luna` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-sol`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-sol",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.6-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-sol`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.6-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-sol`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.6-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-terra`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-terra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-terra",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.6-terra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-terra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-terra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-terra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-terra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.6-terra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-terra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-terra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-terra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-terra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5.6-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5.6-terra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-terra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-terra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5-mini`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5-mini`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5-mini",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5-mini",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5-nano`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5-nano`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5-nano",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5-nano",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5-nano",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-5-nano",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5-nano" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5-nano` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5-pro`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5-pro",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5-pro",
  "input": "用一句话描述春天",
  "stream": true
}'
```

按 Responses SSE 事件逐段读取；不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-5-pro",
  "input": [
    {
      "role": "user",
      "content": [
        {
          "type": "input_text",
          "text": "描述图片中的商品"
        },
        {
          "type": "input_image",
          "image_url": "https://customer.example.com/product.jpg"
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "resp_example",
  "object": "response",
  "model": "gpt-5-pro",
  "output": [
    {
      "type": "message",
      "content": [
        {
          "type": "output_text",
          "text": "你好。"
        }
      ]
    }
  ],
  "usage": {
    "input_tokens": 8,
    "output_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.1-sol`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.1-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.1-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.1-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.1-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.1-sol`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.1-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.1-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.1-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.1-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.1-sol`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.1-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.1-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.1-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.1-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6-astra`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6-astra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6-astra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6-astra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6-astra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6-astra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6-astra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6-astra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6-astra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6-astra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6-astra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6-astra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6-astra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6-astra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6-astra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-1.5`

图片生成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-image-1.5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 像素尺寸，例如 1024x1024；不能使用 1K/2K 简写 |
| `response_format` | 否 | url 或 b64_json；默认 url |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-image-1.5",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "size": "1024x1024",
  "response_format": "url"
}'
```

#### 模型限制

当前单次只能生成 1 张；不要套用其他渠道的多图、自定义尺寸、透明背景或图片 Token 能力。示例仅使用当前已接入的同步文生图字段。其他兼容选项由服务校验，不作为本页可用能力承诺。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "gpt-image-1.5",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-1.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-1.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-1-mini`

图片生成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-image-1-mini`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 像素尺寸，例如 1024x1024；不能使用 1K/2K 简写 |
| `response_format` | 否 | url 或 b64_json；默认 url |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-image-1-mini",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "size": "1024x1024",
  "response_format": "url"
}'
```

#### 模型限制

当前单次只能生成 1 张；不要套用其他渠道的多图、自定义尺寸、透明背景或图片 Token 能力。示例仅使用当前已接入的同步文生图字段。其他兼容选项由服务校验，不作为本页可用能力承诺。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "gpt-image-1-mini",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-1-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-1-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `o3`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `o3`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "o3",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "o3",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "o3",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=o3" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `o3` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-3-large`

文本向量化

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-3-large`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "text-embedding-3-large",
  "input": "星辰平台模型目录"
}'
```

#### 返回结果

```json
{
  "object": "list",
  "model": "text-embedding-3-large",
  "data": [
    {
      "object": "embedding",
      "index": 0,
      "embedding": [
        0.01,
        -0.02
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 4,
    "total_tokens": 4
  }
}
```

usage 中的 Token 来自上游。未提供的字段省略，不默认返回零输出 Token。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-3-large" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-3-large` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-3-small`

文本向量化

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-3-small`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "text-embedding-3-small",
  "input": "星辰平台模型目录"
}'
```

#### 返回结果

```json
{
  "object": "list",
  "model": "text-embedding-3-small",
  "data": [
    {
      "object": "embedding",
      "index": 0,
      "embedding": [
        0.01,
        -0.02
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 4,
    "total_tokens": 4
  }
}
```

usage 中的 Token 来自上游。未提供的字段省略，不默认返回零输出 Token。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-3-small" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-3-small` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `tts-1`

语音合成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/audio/speech`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `tts-1`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待合成文本 |
| `voice` | 是 | 供应商支持的音色 ID |
| `response_format` | 否 | 音频格式，默认 mp3 |
| `speed` | 否 | 语速参数，按当前模型能力设置 |

成功时响应为音频二进制。供应商没有返回的音频用量保持未知；平台不会估算为零。
#### 请求示例

```bash
curl "$BASE_URL/v1/audio/speech" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "tts-1",
  "input": "你好，欢迎使用星辰平台。",
  "voice": "alloy",
  "response_format": "mp3"
}'
```



#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=tts-1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `tts-1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `tts-1-hd`

语音合成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/audio/speech`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `tts-1-hd`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待合成文本 |
| `voice` | 是 | 供应商支持的音色 ID |
| `response_format` | 否 | 音频格式，默认 mp3 |
| `speed` | 否 | 语速参数，按当前模型能力设置 |

成功时响应为音频二进制。供应商没有返回的音频用量保持未知；平台不会估算为零。
#### 请求示例

```bash
curl "$BASE_URL/v1/audio/speech" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "tts-1-hd",
  "input": "你好，欢迎使用星辰平台。",
  "voice": "alloy",
  "response_format": "mp3"
}'
```



#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=tts-1-hd" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `tts-1-hd` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `whisper-1`

录音识别

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口与请求参数

`POST /v1/audio/transcriptions`

请求参数：模型 ID 与可访问的 HTTPS 音频 URL。

后端会安全下载 HTTPS 音频 URL，再以标准 multipart 文件上传 MaxModel。

#### 请求示例

```bash
curl "$BASE_URL/v1/audio/transcriptions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "whisper-1",
  "url": "https://customer.example.com/audio.mp3"
}'
```

#### 查询任务

```bash
curl "$BASE_URL/v1/audio/transcriptions/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

#### 查询结果

使用同一业务 Key 查询创建的任务；只在终态成功后读取识别文本。任务幂等键与请求体保持不变。

#### 响应结果

成功查询返回归一化的识别文本；供应商没有返回的 usage 保持未知。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=whisper-1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `whisper-1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6-sol`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6-sol`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6-luna`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6-luna`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6-luna",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6-luna" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6-luna` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6-luna`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6-luna`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6-luna",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6-luna",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6-luna" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6-luna` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.1-terra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.1-terra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.1-terra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.1-terra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.1-terra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.1-terra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.1-terra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.1-terra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.1-terra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.1-terra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.1-terra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.2-astra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.2-astra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.2-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.2-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.2-astra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.2-astra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.2-astra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.2-astra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.2-astra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.2-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.2-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.2-astra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.2-astra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.2-astra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.2-sol`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.2-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.2-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.2-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.2-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.2-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.2-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.2-sol`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.2-sol`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.2-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.2-sol",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.2-sol",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.2-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.2-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.3-astra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.3-astra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.3-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.3-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.3-astra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.3-astra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.3-astra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.3-astra`

文本对话，支持流式输出。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.3-astra`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.3-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "gpt-6.3-astra",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "gpt-6.3-astra",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.3-astra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.3-astra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## xAI

### `grok-4`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "grok-4",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.20-0309-non-reasoning`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.20-0309-non-reasoning`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.20-0309-non-reasoning",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.20-0309-non-reasoning",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.20-0309-non-reasoning",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "grok-4.20-0309-non-reasoning",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.20-0309-non-reasoning" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.20-0309-non-reasoning` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.20-0309-reasoning`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.20-0309-reasoning`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.20-0309-reasoning",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.20-0309-reasoning",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.20-0309-reasoning",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "grok-4.20-0309-reasoning",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.20-0309-reasoning" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.20-0309-reasoning` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.3`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.3`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.3",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.3",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.3",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "grok-4.3",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.3" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.3` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.5`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.5",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "grok-4.5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.6`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.6`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.6",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "grok-4.6",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.7`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.7`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.7",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.7",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-4.7",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "grok-4.7",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.7" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.7` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-code-fast-1`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-code-fast-1`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-code-fast-1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-code-fast-1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "grok-code-fast-1",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-code-fast-1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-code-fast-1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-imagine-image`

图片生成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-imagine-image`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "grok-imagine-image",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 undefined。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "grok-imagine-image",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-imagine-image" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-imagine-image` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## 字节跳动

### `doubao-seedream-5.5`

文生图、参考图编辑、透明背景与图层拆分

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedream-5.5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 拆分时选填 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |
| `background` | 否 | opaque 或 transparent，5.5 还支持 auto。透明输出用 png，5.0 需一张带透明通道的 PNG 参考图。 |
| `layer_decomposition` | 否 | 企业方舟渠道传 true 拆分单张图。含底图最多 100 张。详见[图片拆分](images.md#图层拆分)。 |
| `layer_decomposition_options` | 否 | max_images 取 2～100，默认 30。text_recognition 开启文字识别。 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-5.5",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 10 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 1。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-5.5",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K",
  "image": "https://customer.example.com/reference.jpg"
}'
```

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "doubao-seedream-5.5",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-5.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-5.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-5.0-flash`

文生图、参考图编辑、透明背景与图层拆分

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedream-5.0-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 拆分时选填 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |
| `background` | 否 | opaque 或 transparent，5.5 还支持 auto。透明输出用 png，5.0 需一张带透明通道的 PNG 参考图。 |
| `layer_decomposition` | 否 | 企业方舟渠道传 true 拆分单张图。含底图最多 17 张。详见[图片拆分](images.md#图层拆分)。 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-5.0-flash",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 10 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 1。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-5.0-flash",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K",
  "image": "https://customer.example.com/reference.jpg"
}'
```

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "doubao-seedream-5.0-flash",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-5.0-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-5.0-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-5.0-pro`

生图、参考图改图；最多 10 张参考图，单次 1 张结果

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedream-5.0-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 拆分时选填 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |
| `background` | 否 | opaque 或 transparent，5.5 还支持 auto。透明输出用 png，5.0 需一张带透明通道的 PNG 参考图。 |
| `layer_decomposition` | 否 | 企业方舟渠道传 true 拆分单张图。含底图最多 17 张。详见[图片拆分](images.md#图层拆分)。 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-5.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 10 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 1。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-5.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K",
  "image": "https://customer.example.com/reference.jpg"
}'
```

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "doubao-seedream-5.0-pro",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-5.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-5.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-5.0-pro`

生图、参考图改图；最多 10 张参考图，单次 1 张结果

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

TokenHub Seedream 支持文生图和参考图；每次最多生成一张，提示词不超过 600 字符。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedream-5.0-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 1～600 个字符 |
| `image` | 否 | 参考图片 URL 或 Data URL，最多 10 张 |
| `size` | 否 | 1K、1.5K、2K 或符合限制的像素尺寸 |
| `response_format` | 否 | url 或 b64_json |

使用同一幂等键和请求体恢复结果。图片 URL 直接使用供应商 HTTPS 地址，有效期由供应商决定。若上游仅返回 total_tokens，usage 中只记录总 Token，不推算输入或输出。
#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-5.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "2K"
}'
```



#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-5.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-5.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-4.0`

支持文生图、参考图改图和组图。最多 14 张参考图，参考图和生成图合计不超过 15 张。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedream-4.0`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：15 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 14 张参考图 |
| `sequential_image_generation` / `sequential_image_generation_options` | 否 | 组图参数，结果数量不得超过 maxN |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-4.0",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 14 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 15。

参考图和生成图合计不超过 15 张。可选尺寸为 1K、2K、4K 或符合模型要求的像素尺寸。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-4.0",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K",
  "image": "https://customer.example.com/reference.jpg"
}'
```

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "doubao-seedream-4.0",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-4.0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-4.0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `coze-2.2-turbo`

文本对话、图片理解。仅开放文本和图片输入。

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`

Chat 只传 `messages`，Responses 只传 `input`。如需关闭思考，Chat 使用 `{"reasoning_effort":"minimal"}`，Responses 使用 `{"reasoning":{"effort":"minimal"}}`。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `coze-2.2-turbo`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "coze-2.2-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "coze-2.2-turbo",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "coze-2.2-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "coze-2.2-turbo",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### Responses 流式识图

```bash
curl -N "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "coze-2.2-turbo",
  "input": [
    {
      "role": "user",
      "content": [
        {
          "type": "input_text",
          "text": "用一句话描述图片中的商品"
        },
        {
          "type": "input_image",
          "image_url": "https://customer.example.com/product.jpg"
        }
      ]
    }
  ],
  "stream": true,
  "reasoning": {
    "effort": "minimal"
  },
  "store": false
}'
```

从 `response.output_text.delta` 读取文本增量，收到 `response.completed` 后读取最终用量。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "coze-2.2-turbo",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=coze-2.2-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `coze-2.2-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.1-pro`

文本、识图

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.1-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.1-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.1-pro",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.1-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.1-pro",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-2.1-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.1-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.1-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.1-turbo`

文本、识图

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.1-turbo`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.1-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.1-turbo",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.1-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.1-turbo",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-2.1-turbo",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.1-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.1-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.0-pro`

文本、识图

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.0-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-pro",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-pro",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-2.0-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.0-lite`

文本、识图

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.0-lite`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-lite",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-lite",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-2.0-lite",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.0-mini`

文本、识图

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.0-mini`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-mini",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2.0-mini",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-2.0-mini",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.0-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.0-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-evolving`

文本、识图、Coding 与 Agent

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-evolving`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-evolving",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-evolving",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-evolving",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-evolving",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-evolving",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-evolving" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-evolving` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-character`

文本对话、角色扮演

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-character`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-character",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-character",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-character",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-character",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-character" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-character` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-translation`

文本翻译

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`

只支持非流式 Responses 翻译，不支持 Chat Completions。每个文本项必须提供目标语言。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-translation`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 结构化消息数组，文本项使用 `input_text` |
| `translation_options.target_language` | 是 | 字符串，目标语言，例如 en |
| `translation_options.source_language` | 否 | 源语言；省略时自动识别 |
| `stream` | 否 | 仅支持 false |

#### 请求示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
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
  ],
  "stream": false
}'
```

#### 返回结果

按 Responses 的 `output` 消息读取 `output_text` 内容。usage 中的 Token 只取上游实报值，未提供的字段省略。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-translation" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-translation` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dola-seedream-5.0-pro`

生图、参考图改图；单次 1 张结果

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `dola-seedream-5.0-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 支持 1K、1.5K、2K，默认 2K |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "dola-seedream-5.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

参考图单张 Data URL 解码后不超过 30 MiB。每次只输出 1 张，不接受组图参数。

Pro/Flash 自定义尺寸总像素为 921,600～4,624,220；Lite 为 3,686,400～16,777,216，宽高比为 1/16～16。三款支持 png/jpeg，不接受 quality、style、background；Pro 的提示词优化额外支持 fast。

完整型号差异见[海外 Seedream 参数](images.md#byteplus-seedream)。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "dola-seedream-5.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K",
  "image": "https://customer.example.com/reference.jpg"
}'
```

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "dola-seedream-5.0-pro",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dola-seedream-5.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dola-seedream-5.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dola-seedream-5.0-pro`

生图、参考图改图；单次 1 张结果

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

TokenHub Seedream 支持文生图和参考图；每次最多生成一张，提示词不超过 600 字符。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `dola-seedream-5.0-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 1～600 个字符 |
| `image` | 否 | 参考图片 URL 或 Data URL，最多 10 张 |
| `size` | 否 | 1K、1.5K、2K 或符合限制的像素尺寸 |
| `response_format` | 否 | url 或 b64_json |

使用同一幂等键和请求体恢复结果。图片 URL 直接使用供应商 HTTPS 地址，有效期由供应商决定。若上游仅返回 total_tokens，usage 中只记录总 Token，不推算输入或输出。
#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "dola-seedream-5.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "2K"
}'
```



#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dola-seedream-5.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dola-seedream-5.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dola-seedream-5.0-flash`

生图、参考图改图；单次 1 张结果

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `dola-seedream-5.0-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 支持 1K、1.5K、2K，默认 2K |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "dola-seedream-5.0-flash",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

参考图单张 Data URL 解码后不超过 30 MiB。每次只输出 1 张，不接受组图参数。

Pro/Flash 自定义尺寸总像素为 921,600～4,624,220；Lite 为 3,686,400～16,777,216，宽高比为 1/16～16。三款支持 png/jpeg，不接受 quality、style、background；Pro 的提示词优化额外支持 fast。

完整型号差异见[海外 Seedream 参数](images.md#byteplus-seedream)。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "dola-seedream-5.0-flash",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K",
  "image": "https://customer.example.com/reference.jpg"
}'
```

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "dola-seedream-5.0-flash",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dola-seedream-5.0-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dola-seedream-5.0-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dola-seedream-5.0-flash`

生图、参考图改图；单次 1 张结果

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

TokenHub Seedream 支持文生图和参考图；每次最多生成一张，提示词不超过 600 字符。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `dola-seedream-5.0-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 1～600 个字符 |
| `image` | 否 | 参考图片 URL 或 Data URL，最多 10 张 |
| `size` | 否 | 1K、1.5K、2K 或符合限制的像素尺寸 |
| `response_format` | 否 | url 或 b64_json |

使用同一幂等键和请求体恢复结果。图片 URL 直接使用供应商 HTTPS 地址，有效期由供应商决定。若上游仅返回 total_tokens，usage 中只记录总 Token，不推算输入或输出。
#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "dola-seedream-5.0-flash",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "2K"
}'
```



#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dola-seedream-5.0-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dola-seedream-5.0-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dola-seedream-5.0-lite`

生图、参考图改图、组图；最多 15 张结果

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `dola-seedream-5.0-lite`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：15 |
| `size` | 否 | 支持 2K、3K、4K，默认 2K |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 14 张参考图 |
| `sequential_image_generation` / `sequential_image_generation_options` | 否 | 组图参数，结果数量不得超过 maxN |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "dola-seedream-5.0-lite",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

参考图单张 Data URL 解码后不超过 30 MiB。参考图与结果图合计不能超过 15。

Pro/Flash 自定义尺寸总像素为 921,600～4,624,220；Lite 为 3,686,400～16,777,216，宽高比为 1/16～16。三款支持 png/jpeg，不接受 quality、style、background；Pro 的提示词优化额外支持 fast。

完整型号差异见[海外 Seedream 参数](images.md#byteplus-seedream)。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "dola-seedream-5.0-lite",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K",
  "image": "https://customer.example.com/reference.jpg"
}'
```

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "dola-seedream-5.0-lite",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dola-seedream-5.0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dola-seedream-5.0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-embedding-vision`

文本、图片和视频多模态向量化

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-embedding-vision`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-embedding-vision",
  "input": "星辰平台模型目录"
}'
```

#### 返回结果

```json
{
  "object": "list",
  "model": "doubao-embedding-vision",
  "data": [
    {
      "object": "embedding",
      "index": 0,
      "embedding": [
        0.01,
        -0.02
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 4,
    "total_tokens": 4
  }
}
```

usage 中的 Token 来自上游。未提供的字段省略，不默认返回零输出 Token。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-embedding-vision" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-embedding-vision` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-tts-2.0`

语音合成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口与参数

`POST /v1/audio/speech`

请求：JSON。成功响应：音频二进制。

语音合成字段：

| 字段 | 必填 | 默认值与约束 |
|---|---:|---|
| `model` | 是 | 必须为可用的 `doubao-seed-tts-2.0` 别名 |
| `input` | 是 | 1～10000 个字符 |
| `voice` | 是 | 当前语音项目已开通的 TTS 2.0 音色 ID，最长 128 个字符 |
| `response_format` | 否 | 默认 `mp3`；可选 `mp3`、`pcm`、`ogg_opus` |
| `sample_rate` | 否 | 默认 `24000`；可选 `8000`、`16000`、`22050`、`24000`、`32000`、`44100`、`48000` |
| `speed` | 否 | 默认 `0`；范围 `-50`～`100` 的整数 |

语音合成成功时直接返回音频二进制，Content-Type 分别为 `audio/mpeg`、`audio/L16` 或 `audio/ogg`，响应头包含 `X-Request-Id`，不要把响应体按 JSON 解析。

输入、输出和总 Token 分别通过 `X-Platform-Usage-Input-Tokens`、`X-Platform-Usage-Output-Tokens` 和 `X-Platform-Usage-Total-Tokens` 返回。每个响应头只在上游报告对应数字时出现。平台统计的文本字符数单独放在 `X-Platform-Usage-Characters`，不会转换为 Token。

语音合成示例（`voice` 必须是当前语音项目已开通的 TTS 2.0 音色 ID）：

```bash
curl "$BASE_URL/v1/audio/speech" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model":"doubao-seed-tts-2.0",
    "safety_identifier": "userid-7f2a94bc51e8",
    "input":"欢迎使用星辰平台创作空间",
    "voice":"zh_female_vv_uranus_bigtts",
    "response_format":"mp3"
  }' \
  --output speech.mp3
```

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-tts-2.0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-tts-2.0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedasr-2.0`

异步录音识别

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口与参数

`POST /v1/audio/transcriptions`

请求：JSON（音频 URL），不是文件 multipart。成功返回 `202`，然后查询任务。

录音识别字段：

| 字段 | 必填 | 默认值与约束 |
|---|---:|---|
| `model` | 是 | 必须为可用的 `doubao-seedasr-2.0` 别名 |
| `url` | 是 | 公网可访问的 HTTPS 音频 URL，最长 2048 个字符 |
| `language` | 否 | 语言提示；省略时由供应商处理 |
| `enable_speaker_info` | 否 | 默认 `false`，是否返回说话人信息 |

录音识别创建成功返回 `202`。创建和查询都必须使用同一枚业务 Key；`Idempotency-Key` 可选，见[幂等与断线恢复](errors.md#幂等与断线恢复)。任务响应固定包含 `id`、`object=audio.transcription`、`model`、`status` 和 `created_at`；成功后增加 `text` 和可用时的 `duration`，失败时增加 `error.code` 与 `error.message`。

录音识别只接受公网可访问的 HTTPS 音频 URL，并使用异步任务：

```bash
curl "$BASE_URL/v1/audio/transcriptions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: asr-order-001" \
  -d '{"safety_identifier":"userid-7f2a94bc51e8","model":"doubao-seedasr-2.0","url":"https://example.com/meeting.mp3"}'
```

保存 `202` 响应中的 `id`，作为下文的 `TASK_ID`；不要使用示例 ID 查询自己的任务。

#### 查询结果

`GET /v1/audio/transcriptions/{taskId}`

任务状态为 `queued`、`running`、`succeeded` 或 `failed`。成功时读取 `text`、可用时的 `duration` 和 `usage`。其中 `input_audio_seconds` 来自平台对提交文件的测量，Token 字段仅在上游提供时出现。创建返回 `202` 后请检查任务状态，轮询到 `succeeded` 时读取一次最终用量。重复查询不会重复记账，失败任务不产生成功用量。

将创建返回的 `id` 设置为环境变量 `TASK_ID`，使用创建时的同一枚业务 Key 每 5～10 秒查询，直到终态：

```bash
curl "$BASE_URL/v1/audio/transcriptions/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

```json
{
  "id": "asr_example",
  "object": "audio.transcription",
  "model": "doubao-seedasr-2.0",
  "status": "succeeded",
  "created_at": 1792108800,
  "text": "欢迎使用星辰平台。",
  "duration": 2.5
}
```

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedasr-2.0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedasr-2.0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-audio-1.5`

多模态音频生成、音频分轨与视频翻配

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口与参数

`POST /v1/audio/generations` 同步返回 JSON。先用项目业务 Key 查询 `GET /v1/models` 核对授权。所有模式均需传入当前终端用户的稳定脱敏标识。只使用已获授权的声音、肖像和视频素材。

#### 请求参数

| 字段 | 必填 | 说明 |
|---|---|---|
| `model` | 是 | `doubao-seed-audio-1.5` |
| `safety_identifier` | 是 | 同一终端用户固定使用同一个脱敏 ID |
| `mode` | 否 | 默认 `generate`。分轨用 `separate`，翻配用 `dub` |
| `prompt` | 生成、分轨必填 | 1～10000 字符。可描述期望时长，省略 `duration`。翻配时不传 |
| `format` | 否 | 默认 `wav`，也支持 `mp3`、`ogg_opus` |
| `audio_url` | 否 | 公网 HTTPS 音频地址或地址数组。生成时每段 2～30 秒，分轨仅一段 2～360 秒的 WAV 或 MP3 |
| `speaker` | 否 | 预置音色 ID。仅生成可用，与参考音频合计最多 6 个 |
| `image_url` | 否 | 一张人物图片的公网 HTTPS 地址，用于匹配音色，不能和其他参考素材混用 |
| `video_url` | 否 | 一段 4～360 秒的 MP4 或 MOV 的公网 HTTPS 地址。生成模式作为配音参考，翻配模式为必填且不传其他素材 |
| `target_language` | 翻配必填 | 如 `zh`、`en`、`ja`、`fr`。仅翻配可用 |
| `include` | 否 | 字符串数组，可选 `subtitles.srt`、`subtitles.jsonl`。含视频时可选 `video_url`。翻配另支持 `subtitles_source.srt` 和 `subtitles_source.jsonl`。分轨不支持附加产物 |

#### 请求示例

```bash
curl "$BASE_URL/v1/audio/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"safety_identifier":"userid-7f2a94bc51e8","model":"doubao-seed-audio-1.5","prompt":"窗外轻柔的雨声，约 5 秒，无人声和音乐","format":"wav"}'
```

分轨时将模式设为 `separate`，传入 `audio_url` 并在提示中说明要拆出的音轨。翻配时改为以下请求体。请替换示例网址。

```json
{"model":"doubao-seed-audio-1.5","safety_identifier":"userid-7f2a94bc51e8","mode":"dub","video_url":"https://example.com/clip.mp4","target_language":"en","include":["video_url","subtitles.srt"]}
```

#### 响应结果

从 `data[].url` 读取音轨，分轨可能返回多条，`type` 标明音轨类型。按需返回顶层 `video_url` 和 `subtitles`、`subtitles_source` 数组，字幕项包含 `format` 和 `url`。链接可能过期，请及时保存，平台不自动归档。翻配可能耗时数分钟，超时后请通过请求记录核实结果，避免重复计费。

`data[].duration` 为单轨实测秒数，`usage.output_audio_seconds` 为累计实测音频秒数。任一音轨无法测量时返回 `platform_usage_status=pending`，缺失用量不按零计算。价格维度依次为 `output:standard`（无视频的生成）、`output:video`（以视频为参考的音频生成）、`output:separation`（分轨）和 `output:dubbing`（翻配）。实际销售价以项目价目和合同为准。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-audio-1.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-audio-1.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-audio-1.0`

音频生成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口与参数

`POST /v1/audio/generations`

请求、响应：JSON。

音频生成字段：

| 字段 | 必填 | 说明 |
|---|---:|---|
| `model` | 是 | 必须为可用的 `doubao-seed-audio-1.0` 别名 |
| `prompt` | 是 | 1～4000 个字符 |
| `speaker` | 否 | 供应商支持的音色或说话人参数 |
| `audio_url` / `audio_data` | 否 | 可选音频参考输入 |
| `image_url` / `image_data` | 否 | 可选图片参考输入 |
| `duration` | 否 | 期望时长，由供应商校验 |
| `format` | 否 | 期望输出格式，由供应商校验 |

音频生成成功响应包含 `created`、公开模型别名 `model` 和 `data` 数组；`data[0]` 可能包含 `url`、`audio`、`duration`、`original_duration` 或 `subtitle`，只返回供应商实际提供的字段，响应头包含 `X-Request-Id`。

音频生成示例：

```bash
curl "$BASE_URL/v1/audio/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"safety_identifier":"userid-7f2a94bc51e8","model":"doubao-seed-audio-1.0","prompt":"雨夜咖啡馆，轻柔爵士乐与窗外雨声","format":"mp3"}'
```

响应可能包含供应商 HTTPS `url` 或音频 Base64。URL 的有效期由供应商决定，域名和签名参数可能可见；请及时下载保存。计量读取失败不会影响结果返回，用量可能待核算。音频 Base64 可按原格式解码。本系统不会自动归档媒体。

音频生成成功时，`usage.output_audio_seconds` 表示平台实测的输出音频时长。无法测量时保留生成结果并返回 `platform_usage_status: "pending"`。无论时长是否可用，Token 字段都只取上游实际返回的数值。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-audio-1.0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-audio-1.0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-1-5-pro-32k`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-1-5-pro-32k`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-1-5-pro-32k",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-1-5-pro-32k",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-1-5-pro-32k",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-1-5-pro-32k" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-1-5-pro-32k` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-1-6`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-1-6`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-1-6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-1-6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-1-6",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-1-6",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-1-6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-1-6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-1-8`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-1-8`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-1-8",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-1-8",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-1-8",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-1-8",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-1-8" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-1-8` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2-0-lite`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2-0-lite`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2-0-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2-0-lite",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2-0-lite",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-2-0-lite",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2-0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2-0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2-0-mini`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2-0-mini`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2-0-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2-0-mini",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2-0-mini",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-2-0-mini",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2-0-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2-0-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2-0-pro`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2-0-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2-0-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2-0-pro",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seed-2-0-pro",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "doubao-seed-2-0-pro",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2-0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2-0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-4-0`

图片生成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedream-4-0`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "doubao-seedream-4-0",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 undefined。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "doubao-seedream-4-0",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-4-0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-4-0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## 智谱

### `glm-5.2`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5.2`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.2",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-5.2",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5.2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5.2`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5.2`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-5.2",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5.2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5.2`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5.2`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.2",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.2",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-5.2",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5.2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.5`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-4.5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.5-air`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.5-air`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.5-air",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.5-air",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-4.5-air",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.5-air" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.5-air` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.5v`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.5v`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.5v",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.5v",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-4.5v",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.5v" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.5v` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.6`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.6`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.6",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-4.6",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.6v`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.6v`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.6v",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.6v",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-4.6v",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.6v" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.6v` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.7`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.7`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.7",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.7",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-4.7",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.7" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.7` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.7-flashx`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.7-flashx`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.7-flashx",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-4.7-flashx",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-4.7-flashx",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.7-flashx" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.7-flashx` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-5",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5.1`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5.1`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5.1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-5.1",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5.1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5.1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5-turbo`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5-turbo`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-5-turbo",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5v-turbo`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5v-turbo`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5v-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "glm-5v-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "glm-5v-turbo",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5v-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5v-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## 百度

### `ernie-5.1`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `ernie-5.1`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "ernie-5.1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "ernie-5.1",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "ernie-5.1",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=ernie-5.1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `ernie-5.1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `ernie-x1-32k`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `ernie-x1-32k`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "ernie-x1-32k",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "ernie-x1-32k",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "ernie-x1-32k",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=ernie-x1-32k" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `ernie-x1-32k` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## 阿里巴巴

### `qwen3.7-max`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.7-max`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3.7-max",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.7-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.7-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.7-max`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.7-max`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-max",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3.7-max",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.7-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.7-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.7-plus`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.7-plus`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3.7-plus",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.7-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.7-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.7-plus`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.7-plus`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-plus",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.7-plus",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3.7-plus",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.7-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.7-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.8-flash`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.8-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3.8-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.8-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.8-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.8-flash`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.8-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-flash",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-flash",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3.8-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.8-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.8-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.8-max`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.8-max`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3.8-max",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.8-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.8-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.8-max`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.8-max`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `input` | 是 | 文本或结构化输入；不要同时套用 Chat 消息体 |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `max_output_tokens` | 否 | Responses 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### Responses 示例

```bash
curl "$BASE_URL/v1/responses" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-max",
  "input": "列出三条产品发布检查项",
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3.8-max",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3.8-max",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.8-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.8-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3-coder-flash`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3-coder-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-coder-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-coder-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3-coder-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3-coder-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3-coder-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3-coder-flash`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3-coder-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-coder-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-coder-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3-coder-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3-coder-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3-coder-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3-vl-plus`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3-vl-plus`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-vl-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-vl-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-vl-plus",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3-vl-plus",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3-vl-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3-vl-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3-vl-plus`

文本对话、图片理解

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3-vl-plus`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-vl-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-vl-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 图片理解

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen3-vl-plus",
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "描述图片中的商品"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://customer.example.com/product.jpg"
          }
        }
      ]
    }
  ],
  "stream": false
}'
```

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen3-vl-plus",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3-vl-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3-vl-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-flash`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-flash`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-flash",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-image-edit`

图片生成、参考图输入

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-image-edit`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 undefined 张参考图 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-image-edit",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 undefined。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-image-edit",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K",
  "image": "https://customer.example.com/reference.jpg"
}'
```

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "qwen-image-edit",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-image-edit" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-image-edit` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-image-max`

图片生成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-image-max`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-image-max",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 undefined。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "qwen-image-max",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-image-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-image-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-image-plus`

图片生成

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/generations`

请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-image-plus`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-image-plus",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 undefined。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 返回结果

```json
{
  "created": 1792108800,
  "model": "qwen-image-plus",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-image-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-image-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-max`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-max`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen-max",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-max`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-max`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-max",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen-max",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-plus`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-plus`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen-plus",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-plus`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-plus`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-plus",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen-plus",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-turbo`

文本对话

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-turbo`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `messages` | 是 | 消息数组，包含 role 和 content |
| `stream` | 否 | 布尔值；true 为 SSE，false 为同步 JSON |
| `stream_options` | 否 | Chat 流式用量可使用 `{"include_usage":true}` |
| `max_completion_tokens` / `max_tokens` | 否 | Chat 输出上限，具体支持情况由模型决定 |
| `temperature` / `top_p` | 否 | 采样参数，模型支持范围以实际能力为准 |

顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。

#### Chat 示例

```bash
curl "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话介绍你自己"
    }
  ],
  "stream": false
}'
```

#### 流式调用

```bash
curl -N "$BASE_URL/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "qwen-turbo",
  "messages": [
    {
      "role": "user",
      "content": "用一句话描述春天"
    }
  ],
  "stream": true,
  "stream_options": {
    "include_usage": true
  }
}'
```

逐段消费 `choices[].delta`。不能等待整个响应完成后才解析，也不能将中断当作完整成功。

#### 输入限制

该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。

#### 返回结果

```json
{
  "id": "chatcmpl_example",
  "object": "chat.completion",
  "model": "qwen-turbo",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "你好。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 8,
    "completion_tokens": 3,
    "total_tokens": 11
  }
}
```

用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-v3`

文本向量化

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-v3`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "text-embedding-v3",
  "input": "星辰平台模型目录"
}'
```

#### 返回结果

```json
{
  "object": "list",
  "model": "text-embedding-v3",
  "data": [
    {
      "object": "embedding",
      "index": 0,
      "embedding": [
        0.01,
        -0.02
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 4,
    "total_tokens": 4
  }
}
```

usage 中的 Token 来自上游。未提供的字段省略，不默认返回零输出 Token。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-v3" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-v3` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-v3`

文本向量化

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-v3`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "text-embedding-v3",
  "input": "星辰平台模型目录"
}'
```

#### 返回结果

```json
{
  "object": "list",
  "model": "text-embedding-v3",
  "data": [
    {
      "object": "embedding",
      "index": 0,
      "embedding": [
        0.01,
        -0.02
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 4,
    "total_tokens": 4
  }
}
```

usage 中的 Token 来自上游。未提供的字段省略，不默认返回零输出 Token。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-v3" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-v3` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-v4`

文本向量化

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-v4`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "text-embedding-v4",
  "input": "星辰平台模型目录"
}'
```

#### 返回结果

```json
{
  "object": "list",
  "model": "text-embedding-v4",
  "data": [
    {
      "object": "embedding",
      "index": 0,
      "embedding": [
        0.01,
        -0.02
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 4,
    "total_tokens": 4
  }
}
```

usage 中的 Token 来自上游。未提供的字段省略，不默认返回零输出 Token。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-v4" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-v4` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-v4`

文本向量化

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-v4`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "text-embedding-v4",
  "input": "星辰平台模型目录"
}'
```

#### 返回结果

```json
{
  "object": "list",
  "model": "text-embedding-v4",
  "data": [
    {
      "object": "embedding",
      "index": 0,
      "embedding": [
        0.01,
        -0.02
      ]
    }
  ],
  "usage": {
    "prompt_tokens": 4,
    "total_tokens": 4
  }
}
```

usage 中的 Token 来自上游。未提供的字段省略，不默认返回零输出 Token。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-v4" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-v4` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## 腾讯

### `vega-image-1.0-lite`

TokenHub异步文生图与参考生图；临时URL有效期12小时

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/tasks`

TokenHub异步生图。提交后保存本站返回的id，使用相同业务Key轮询；必须发送Idempotency-Key。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `vega-image-1.0-lite`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 最多8192字符 |
| `image` | 否 | HTTP(S)参考图片URL或数组；最多10张 |
| `size` | 否 | 1K/2K/4K预设会转换为TokenHub像素尺寸 |
| `aspect_ratio` | 否 | 1:1、2:3、3:2、3:4、4:3、9:16、16:9、21:9，默认1:1 |
| `n` | 否 | 仅支持1张 |
| `response_format` | 否 | 仅url，结果为临时地址；watermark等未确认字段会被拒绝 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "vega-image-1.0-lite",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "2K",
  "aspect_ratio": "16:9",
  "n": 1
}'
```

#### 查询任务

```bash
curl "$BASE_URL/v1/images/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

#### 返回结果

```json
{
  "id": "img_xxx",
  "object": "image_task",
  "model": "vega-image-1.0-lite",
  "status": "succeeded",
  "progress": 100,
  "result": {
    "model": "vega-image-1.0-lite",
    "task_id": "img_xxx",
    "data": [
      {
        "url": "https://media.example.com/generated/image.png"
      }
    ]
  }
}
```

status为queued/running/succeeded/failed；完成后读取result.data[].url。不能使用其他Key读取任务。凭证轮换和渠道停用后，既有任务仍固定原凭证查询。

#### 同步兼容接口

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "vega-image-1.0-lite",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "1K"
}'
```

同步兼容接口会等待同一异步任务完成，并返回OpenAI图片结构。长任务推荐直接使用异步接口；超时保留taskId，查询原任务，勿更换幂等键重复生成。

#### 素材和计费

不接受Data URL。参考图格式和大小由TokenHub校验；像素预设会转换为宽x高，实际尺寸以返回结果为准。

result.usage 返回平台确认的输出图片数和上游实报的 Token。客户收到供应商 HTTPS 图片地址，域名和签名参数可能可见，有效期由供应商决定。

完整流程见[Vega生图与理解](vega-image-vl.md)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=vega-image-1.0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `vega-image-1.0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `vega-image-1.0-flash`

TokenHub异步文生图与参考生图；临时URL有效期12小时

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/tasks`

TokenHub异步生图。提交后保存本站返回的id，使用相同业务Key轮询；必须发送Idempotency-Key。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `vega-image-1.0-flash`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 最多8192字符 |
| `image` | 否 | HTTP(S)参考图片URL或数组；最多10张 |
| `size` | 否 | 1K/2K/4K预设会转换为TokenHub像素尺寸 |
| `aspect_ratio` | 否 | 1:1、2:3、3:2、3:4、4:3、9:16、16:9、21:9，默认1:1 |
| `n` | 否 | 仅支持1张 |
| `response_format` | 否 | 仅url，结果为临时地址；watermark等未确认字段会被拒绝 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "vega-image-1.0-flash",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "2K",
  "aspect_ratio": "16:9",
  "n": 1
}'
```

#### 查询任务

```bash
curl "$BASE_URL/v1/images/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

#### 返回结果

```json
{
  "id": "img_xxx",
  "object": "image_task",
  "model": "vega-image-1.0-flash",
  "status": "succeeded",
  "progress": 100,
  "result": {
    "model": "vega-image-1.0-flash",
    "task_id": "img_xxx",
    "data": [
      {
        "url": "https://media.example.com/generated/image.png"
      }
    ]
  }
}
```

status为queued/running/succeeded/failed；完成后读取result.data[].url。不能使用其他Key读取任务。凭证轮换和渠道停用后，既有任务仍固定原凭证查询。

#### 同步兼容接口

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "vega-image-1.0-flash",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "1K"
}'
```

同步兼容接口会等待同一异步任务完成，并返回OpenAI图片结构。长任务推荐直接使用异步接口；超时保留taskId，查询原任务，勿更换幂等键重复生成。

#### 素材和计费

不接受Data URL。参考图格式和大小由TokenHub校验；像素预设会转换为宽x高，实际尺寸以返回结果为准。

result.usage 返回平台确认的输出图片数和上游实报的 Token。客户收到供应商 HTTPS 图片地址，域名和签名参数可能可见，有效期由供应商决定。

完整流程见[Vega生图与理解](vega-image-vl.md)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=vega-image-1.0-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `vega-image-1.0-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `vega-image-1.0-pro`

TokenHub异步文生图与参考生图；临时URL有效期12小时

每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /v1/images/tasks`

TokenHub异步生图。提交后保存本站返回的id，使用相同业务Key轮询；必须发送Idempotency-Key。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `vega-image-1.0-pro`，最长 128 个字符 |
| `safety_identifier` | 是 | 当前用户的固定脱敏 ID，1～64 位 |
| `prompt` | 是 | 最多8192字符 |
| `image` | 否 | HTTP(S)参考图片URL或数组；最多10张 |
| `size` | 否 | 1K/2K/4K预设会转换为TokenHub像素尺寸 |
| `aspect_ratio` | 否 | 1:1、2:3、3:2、3:4、4:3、9:16、16:9、21:9，默认1:1 |
| `n` | 否 | 仅支持1张 |
| `response_format` | 否 | 仅url，结果为临时地址；watermark等未确认字段会被拒绝 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "vega-image-1.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "2K",
  "aspect_ratio": "16:9",
  "n": 1
}'
```

#### 查询任务

```bash
curl "$BASE_URL/v1/images/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

#### 返回结果

```json
{
  "id": "img_xxx",
  "object": "image_task",
  "model": "vega-image-1.0-pro",
  "status": "succeeded",
  "progress": 100,
  "result": {
    "model": "vega-image-1.0-pro",
    "task_id": "img_xxx",
    "data": [
      {
        "url": "https://media.example.com/generated/image.png"
      }
    ]
  }
}
```

status为queued/running/succeeded/failed；完成后读取result.data[].url。不能使用其他Key读取任务。凭证轮换和渠道停用后，既有任务仍固定原凭证查询。

#### 同步兼容接口

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "safety_identifier": "userid-7f2a94bc51e8",
  "model": "vega-image-1.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "1K"
}'
```

同步兼容接口会等待同一异步任务完成，并返回OpenAI图片结构。长任务推荐直接使用异步接口；超时保留taskId，查询原任务，勿更换幂等键重复生成。

#### 素材和计费

不接受Data URL。参考图格式和大小由TokenHub校验；像素预设会转换为宽x高，实际尺寸以返回结果为准。

result.usage 返回平台确认的输出图片数和上游实报的 Token。客户收到供应商 HTTPS 图片地址，域名和签名参数可能可见，有效期由供应商决定。

完整流程见[Vega生图与理解](vega-image-vl.md)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=vega-image-1.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `vega-image-1.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## MiniMax
