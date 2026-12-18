# 按供应商和模型接入

[文档首页](../../CLIENT_API.md) · [模型目录与价格](models.md) · [素材接口](assets.md)

## Anthropic

### `claude-fable-5`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5-1`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5-1`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5-1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5-1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-fable-5-2`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-fable-5-2`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-fable-5-2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-fable-5-2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-haiku-4-5-20251001`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-haiku-4-5-20251001`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-haiku-4-5-20251001" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-haiku-4-5-20251001` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-haiku-5-5`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-haiku-5-5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-haiku-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-haiku-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-5-20251101`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-5-20251101`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-5-20251101" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-5-20251101` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-6`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-6`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-7`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-7`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-7" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-7` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-4-8`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-4-8`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-4-8" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-4-8` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-5`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-opus-5-5`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-opus-5-5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-opus-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-opus-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-4-5-20250929`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-4-5-20250929`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-4-5-20250929" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-4-5-20250929` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-4-6`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-4-6`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-4-6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-4-6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-5`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `claude-sonnet-5-5`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `claude-sonnet-5-5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=claude-sonnet-5-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `claude-sonnet-5-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## DeepSeek

### `deepseek-v4.1-flash`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4.1-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4.1-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4.1-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4.1-flash`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4.1-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4.1-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4.1-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4.1-flash`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4.1-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4.1-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4.1-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-pro`

文本对话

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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-pro`

文本对话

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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-pro`

文本对话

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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-pro`

文本对话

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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-chat`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-chat`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-chat" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-chat` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-reasoner`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-reasoner`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-reasoner" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-reasoner` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `deepseek-v4-flash`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `deepseek-v4-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=deepseek-v4-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `deepseek-v4-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## Google

### `gemini-2.5-flash`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-2.5-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-2.5-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-2.5-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-2.5-flash-lite`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-2.5-flash-lite`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-2.5-flash-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-2.5-flash-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-2.5-pro`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-2.5-pro`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-2.5-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-2.5-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.1-flash-lite`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.1-flash-lite`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.1-flash-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.1-flash-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.1-pro-preview`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.1-pro-preview`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.1-pro-preview" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.1-pro-preview` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.5-flash`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.5-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.5-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.5-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.5-flash-lite`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.5-flash-lite`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.5-flash-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.5-flash-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.6-flash`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.6-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.6-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.6-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.7-flash`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.7-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.7-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.7-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3.8-flash`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3.8-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3.8-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3.8-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-3-pro-image-preview`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-3-pro-image-preview`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-3-pro-image-preview" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-3-pro-image-preview` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-4-argon`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-4-argon`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-4-argon" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-4-argon` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-4-carbon`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-4-carbon`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-4-carbon" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-4-carbon` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gemini-embedding-001`

文本向量化

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gemini-embedding-001`，最长 128 个字符 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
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

成功用量由平台按固定规则计算；未知供应商用量保持未知，不代表零用量或免费。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gemini-embedding-001" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gemini-embedding-001` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## OpenAI

### `gpt-image-2`

同步文生图；最多 10 张，原生返回 Base64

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

不接受 image、watermark、style、seed、tools、moderation 等其他渠道字段。原生返回 Base64，usage 使用平台本地计量，不依赖供应商 Token 细分。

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-2`

生图；ModelTop最多10张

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-2.5-flare`

文生图；最多 10 张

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

不接受 image、watermark、style、seed、tools、moderation 等其他渠道字段。原生返回 Base64，usage 使用平台本地计量，不依赖供应商 Token 细分。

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-2.5-flare" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-2.5-flare` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-2.5-sunburst`

文生图；最多 10 张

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

不接受 image、watermark、style、seed、tools、moderation 等其他渠道字段。原生返回 Base64，usage 使用平台本地计量，不依赖供应商 Token 细分。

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-2.5-sunburst" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-2.5-sunburst` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4.1`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4.1`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4.1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4.1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4.1-mini`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4.1-mini`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4.1-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4.1-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4o`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4o`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4o" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4o` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4o-mini`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4o-mini`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-4o-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-4o-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-4o-mini-tts`

语音合成

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/audio/speech`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-4o-mini-tts`，最长 128 个字符 |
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

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.1`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.1`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.2`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.2`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.2-pro`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.2-pro`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.2-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.2-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.3-codex`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.3-codex`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.3-codex" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.3-codex` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.4`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.4`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.4" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.4` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.4-mini`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.4-mini`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.4-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.4-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.4-nano`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.4-nano`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.4-nano" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.4-nano` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.4-pro`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.4-pro`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.4-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.4-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.5`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.5-pro`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.5-pro`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.5-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.5-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-luna`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-luna`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-luna" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-luna` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-sol`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-sol`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5.6-terra`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5.6-terra`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5.6-terra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5.6-terra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5-mini`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5-mini`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5-nano`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5-nano`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5-nano" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5-nano` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-5-pro`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-5-pro`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-5-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-5-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6.1-sol`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6.1-sol`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6.1-sol" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6.1-sol` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-6-astra`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `gpt-6-astra`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-6-astra" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-6-astra` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-1.5`

图片生成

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-1.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-1.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `gpt-image-1-mini`

图片生成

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=gpt-image-1-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `gpt-image-1-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `o3`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `o3`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=o3" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `o3` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-3-large`

文本向量化

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-3-large`，最长 128 个字符 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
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

成功用量由平台按固定规则计算；未知供应商用量保持未知，不代表零用量或免费。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-3-large" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-3-large` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-3-small`

文本向量化

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-3-small`，最长 128 个字符 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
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

成功用量由平台按固定规则计算；未知供应商用量保持未知，不代表零用量或免费。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-3-small" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-3-small` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `tts-1`

语音合成

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/audio/speech`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `tts-1`，最长 128 个字符 |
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

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/audio/speech`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `tts-1-hd`，最长 128 个字符 |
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

## xAI

### `grok-4`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.20-0309-non-reasoning`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.20-0309-non-reasoning`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.20-0309-non-reasoning" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.20-0309-non-reasoning` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.20-0309-reasoning`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.20-0309-reasoning`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.20-0309-reasoning" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.20-0309-reasoning` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.3`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.3`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.3" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.3` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.5`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.6`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.6`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-4.7`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-4.7`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-4.7" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-4.7` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-code-fast-1`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `grok-code-fast-1`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-code-fast-1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-code-fast-1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `grok-imagine-image`

图片生成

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
  "model": "grok-imagine-image",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 undefined。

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=grok-imagine-image" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `grok-imagine-image` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## 字节跳动

### `doubao-seedream-5.0-pro`

生图、参考图改图；最多 10 张参考图，单次 1 张结果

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
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedream-5.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 10 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 1。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-5.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-5.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-5.0-pro`

生图、参考图改图；最多 10 张参考图，单次 1 张结果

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
| `prompt` | 是 | 1～600 个字符 |
| `image` | 否 | 参考图片 URL 或 Data URL，最多 10 张 |
| `size` | 否 | 1K、1.5K、2K 或符合限制的像素尺寸 |
| `response_format` | 否 | url 或 b64_json |

使用同一幂等键和请求体恢复结果；图片 URL 直接使用供应商 HTTPS 地址，有效期由供应商决定。usage 按平台本地计量规则返回，不读取 TokenHub usage。
#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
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

### `doubao-seedream-5.0-lite`

生图、参考图改图、组图；最多 10 张参考图、15 张结果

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
| `model` | 是 | 固定填写 `doubao-seedream-5.0-lite`，最长 128 个字符 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：15 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |
| `sequential_image_generation` / `sequential_image_generation_options` | 否 | 组图参数，结果数量不得超过 maxN |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedream-5.0-lite",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 10 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 15。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedream-5.0-lite",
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
  "model": "doubao-seedream-5.0-lite",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-5.0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-5.0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-5.0`

生图、参考图改图；最多 10 张参考图，单次 1 张结果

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
| `model` | 是 | 固定填写 `doubao-seedream-5.0`，最长 128 个字符 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：1 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedream-5.0",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 10 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 1。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedream-5.0",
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
  "model": "doubao-seedream-5.0",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-5.0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-5.0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-4.5`

生图、参考图改图、组图；最多 10 张参考图、15 张结果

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
| `model` | 是 | 固定填写 `doubao-seedream-4.5`，最长 128 个字符 |
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：15 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |
| `sequential_image_generation` / `sequential_image_generation_options` | 否 | 组图参数，结果数量不得超过 maxN |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedream-4.5",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 10 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 15。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedream-4.5",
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
  "model": "doubao-seedream-4.5",
  "data": [
    {
      "url": "https://media.example.com/generated/image.png"
    }
  ]
}
```

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-4.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-4.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-4.0`

生图、参考图改图、组图；最多 10 张参考图、15 张结果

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
| `prompt` | 是 | 字符串，1～32000 个字符 |
| `n` | 否 | 整数；该模型数量限制：15 |
| `size` | 否 | 本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制 |
| `response_format` | 否 | url 或 b64_json；默认 url |
| `image` | 否 | URL、Data URL 或数组；最多 10 张参考图 |
| `sequential_image_generation` / `sequential_image_generation_options` | 否 | 组图参数，结果数量不得超过 maxN |

#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedream-4.0",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 10 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 15。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedream-4.0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedream-4.0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `coze-2.2-turbo`

文本对话、图片理解。仅开放文本和图片输入。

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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=coze-2.2-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `coze-2.2-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.1-pro`

文本、识图

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.1-pro`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.1-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.1-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.1-turbo`

文本、识图

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.1-turbo`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.1-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.1-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.0-pro`

文本、识图

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.0-pro`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.0-lite`

文本、识图

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.0-lite`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.0-mini`

文本、识图

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.0-mini`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.0-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.0-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-evolving`

文本、识图、Coding 与 Agent

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-evolving`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-evolving" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-evolving` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-character`

文本对话、角色扮演

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-character`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-character" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-character` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2.0-code`

文本、识图、编程

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2.0-code`，最长 128 个字符 |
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
  "model": "doubao-seed-2.0-code",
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
  "model": "doubao-seed-2.0-code",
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
  "model": "doubao-seed-2.0-code",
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
  "model": "doubao-seed-2.0-code",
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
  "model": "doubao-seed-2.0-code",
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2.0-code" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2.0-code` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-translation`

文本翻译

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

按 Responses 的 `output` 消息读取 `output_text` 内容，不使用 Chat 的 choices 结构。成功响应中的 usage 由平台本地规则生成，不直接透传供应商 usage。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-translation" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-translation` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedance-2.5`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedance-2.5`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `safety_identifier` | 按项目和 Key 要求 | 必填项目使用当前抽卡师的固定脱敏 ID，1～64 位。企业 Key 在自动补齐且有白名单时按实际出口 IP 绑定，可省略。详见[视频用户标识](videos.md#视频用户标识) |
| `duration` | 否 | 4～30 秒；支持 -1 智能时长 |
| `resolution` | 否 | 480p、720p、1080p |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 布尔值，false 生成无声视频，true 生成有声视频，省略时默认有声 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |
| `draft` | 否 | 布尔值；true 开启样片，必须明确指定 resolution=480p；成片须省略或为 false |
| `output_format` | 否 | mp4、mov |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedance-2.5",
  "safety_identifier": "userid-7f2a94bc51e8",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

参考图片、视频、音频及特殊参数须符合该模型 /v1/models 的能力。图片角色为 first_frame、last_frame 或 reference_image，视频使用 reference_video，音频使用 reference_audio。

#### Draft 样片与高清成片

仅当前国内火山渠道的本型号支持。普通480p生成不等于样片：必须设置draft=true。先创建样片，使用同一枚业务Key查询至succeeded，再引用本站vid_任务ID生成1080p成片。

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: seedance-draft-001" \
  -d '{
  "model": "doubao-seedance-2.5",
  "safety_identifier": "userid-7f2a94bc51e8",
  "content": [
    {
      "type": "text",
      "text": "一只纸船缓缓漂过池塘，镜头平稳推进"
    }
  ],
  "draft": true,
  "resolution": "480p",
  "duration": 4
}'
```

保存上述返回的id作为样片ID；查询接口与普通视频相同。成功样片查询返回draft=true、draft_expires_at（Unix秒）。7天有效期从created_at开始，包含排队和生成耗时；供应商未确认样片模式时不能升格。

把第一步返回的本站样片ID保存为DRAFT_TASK_ID环境变量（Shell中执行export DRAFT_TASK_ID="vid_实际样片ID"），再创建成片：

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: seedance-final-001" \
  -d "{
  \"model\": \"doubao-seedance-2.5\",
  \"safety_identifier\": \"userid-7f2a94bc51e8\",
  \"content\": [
    {
      \"type\": \"draft_task\",
      \"draft_task\": {
        \"id\": \"$DRAFT_TASK_ID\"
      }
    }
  ],
  \"resolution\": \"1080p\"
}"
```

两步必须使用不同Idempotency-Key；同一步请求重放保持相同键和完全相同的请求体。成片返回新的任务ID，查询返回draft=false及draft_task_id，后者仍是本站样片ID，不是上游ID。

样片和成片均须按项目要求传入同一抽卡师的 safety_identifier。成片 content 只能包含一个 draft_task。禁止重复提供文本、图片/视频/音频、duration、ratio、seed、generate_audio、frames、camera_fixed 或 task_type。draft 须省略或为 false。可重新指定 watermark、return_last_frame、output_format（mp4/mov）、service_tier 和 execution_expires_after，不能假定它们继承样片。本站不开放 callback_url 和 priority。

仅能引用当前项目和业务Key下成功且未过期的样片。更换渠道或真实模型后须恢复原绑定或重做样片，渠道禁用时不能新建成片；沿用样片原凭证版本，原凭证已失效时需核对供应商，不自动换渠道重提。

样片与成片分别按平台本地测得的实际输出视频秒数计入客户用量，并按对应分辨率价目结算；成片是否包含输入视频沿用样片最初的参考素材，Draft 本身不另算参考视频。供应商 Token 与费用仅作诊断，不影响客户账单。完整可复制的分步curl见[样片流程](videos.md#seedance-25-draft样片转成片)。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "doubao-seedance-2.5",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedance-2.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedance-2.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedance-2.0`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedance-2.0`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `safety_identifier` | 按项目和 Key 要求 | 必填项目使用当前抽卡师的固定脱敏 ID，1～64 位。企业 Key 在自动补齐且有白名单时按实际出口 IP 绑定，可省略。详见[视频用户标识](videos.md#视频用户标识) |
| `duration` | 否 | 4～15 秒；支持 -1 智能时长 |
| `resolution` | 否 | 480p、720p、1080p |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 布尔值，false 生成无声视频，true 生成有声视频，省略时默认有声 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedance-2.0",
  "safety_identifier": "userid-7f2a94bc51e8",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

参考图片、视频、音频及特殊参数须符合该模型 /v1/models 的能力。图片角色为 first_frame、last_frame 或 reference_image，视频使用 reference_video，音频使用 reference_audio。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "doubao-seedance-2.0",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedance-2.0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedance-2.0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedance-2.0-fast`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedance-2.0-fast`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `safety_identifier` | 按项目和 Key 要求 | 必填项目使用当前抽卡师的固定脱敏 ID，1～64 位。企业 Key 在自动补齐且有白名单时按实际出口 IP 绑定，可省略。详见[视频用户标识](videos.md#视频用户标识) |
| `duration` | 否 | 4～15 秒；支持 -1 智能时长 |
| `resolution` | 否 | 480p、720p |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 布尔值，false 生成无声视频，true 生成有声视频，省略时默认有声 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedance-2.0-fast",
  "safety_identifier": "userid-7f2a94bc51e8",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

参考图片、视频、音频及特殊参数须符合该模型 /v1/models 的能力。图片角色为 first_frame、last_frame 或 reference_image，视频使用 reference_video，音频使用 reference_audio。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "doubao-seedance-2.0-fast",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedance-2.0-fast" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedance-2.0-fast` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedance-2.0-mini`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedance-2.0-mini`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `safety_identifier` | 按项目和 Key 要求 | 必填项目使用当前抽卡师的固定脱敏 ID，1～64 位。企业 Key 在自动补齐且有白名单时按实际出口 IP 绑定，可省略。详见[视频用户标识](videos.md#视频用户标识) |
| `duration` | 否 | 4～15 秒；支持 -1 智能时长 |
| `resolution` | 否 | 480p、720p |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 布尔值，false 生成无声视频，true 生成有声视频，省略时默认有声 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedance-2.0-mini",
  "safety_identifier": "userid-7f2a94bc51e8",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

参考图片、视频、音频及特殊参数须符合该模型 /v1/models 的能力。图片角色为 first_frame、last_frame 或 reference_image，视频使用 reference_video，音频使用 reference_audio。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "doubao-seedance-2.0-mini",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedance-2.0-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedance-2.0-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedance-1.0-pro`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedance-1.0-pro`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `safety_identifier` | 按项目和 Key 要求 | 必填项目使用当前抽卡师的固定脱敏 ID，1～64 位。企业 Key 在自动补齐且有白名单时按实际出口 IP 绑定，可省略。详见[视频用户标识](videos.md#视频用户标识) |
| `duration` | 否 | 2～12 秒 |
| `resolution` | 否 | 480p、720p、1080p |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 不支持该字段，请省略 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedance-1.0-pro",
  "safety_identifier": "userid-7f2a94bc51e8",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

参考图片、视频、音频及特殊参数须符合该模型 /v1/models 的能力。图片角色为 first_frame、last_frame 或 reference_image，视频使用 reference_video，音频使用 reference_audio。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "doubao-seedance-1.0-pro",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedance-1.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedance-1.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedance-1.0-pro-fast`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedance-1.0-pro-fast`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `safety_identifier` | 按项目和 Key 要求 | 必填项目使用当前抽卡师的固定脱敏 ID，1～64 位。企业 Key 在自动补齐且有白名单时按实际出口 IP 绑定，可省略。详见[视频用户标识](videos.md#视频用户标识) |
| `duration` | 否 | 2～12 秒 |
| `resolution` | 否 | 480p、720p、1080p |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 不支持该字段，请省略 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedance-1.0-pro-fast",
  "safety_identifier": "userid-7f2a94bc51e8",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

参考图片、视频、音频及特殊参数须符合该模型 /v1/models 的能力。图片角色为 first_frame、last_frame 或 reference_image，视频使用 reference_video，音频使用 reference_audio。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "doubao-seedance-1.0-pro-fast",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedance-1.0-pro-fast" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedance-1.0-pro-fast` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dreamina-seedance-2.5`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `dreamina-seedance-2.5`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `duration` | 否 | 4～30 秒；支持 -1 智能时长 |
| `resolution` | 否 | 480p、720p、1080p、4k |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 按模型能力决定是否接受，示例中省略 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |
| `return_last_frame` | 否 | 布尔值；true 请求返回末帧，结果从 content.last_frame_url 读取 |
| `service_tier` | 否 | 仅 default |
| `execution_expires_after` | 否 | 3600～259200 的整数秒 |
| `task_type` | 否 | t2v 或 i2v |
| `output_format` | 否 | mp4、mov |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "dreamina-seedance-2.5",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

图片最多 30 张，视频最多 10 个，音频最多 10 段。首末帧不能与全能参考混用；2.0 系列音频需搭配图片或视频。

不接受 seed、camera_fixed、frames、draft 或 service_tier=flex。支持 return_last_frame。

素材 ID 不能保证跨渠道复用，优先使用目标模型可访问的 HTTP(S) URL 或允许的 Data URL。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "dreamina-seedance-2.5",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dreamina-seedance-2.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dreamina-seedance-2.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dreamina-seedance-2.0`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `dreamina-seedance-2.0`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `duration` | 否 | 4～15 秒；支持 -1 智能时长 |
| `resolution` | 否 | 480p、720p、1080p、4k |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 按模型能力决定是否接受，示例中省略 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |
| `return_last_frame` | 否 | 布尔值；true 请求返回末帧，结果从 content.last_frame_url 读取 |
| `service_tier` | 否 | 仅 default |
| `execution_expires_after` | 否 | 3600～259200 的整数秒 |
| `task_type` | 否 | t2v 或 i2v |
| `output_format` | 否 | mp4 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "dreamina-seedance-2.0",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

图片最多 9 张，视频最多 3 个，音频最多 3 段。首末帧不能与全能参考混用；2.0 系列音频需搭配图片或视频。

不接受 seed、camera_fixed、frames、draft 或 service_tier=flex。支持 return_last_frame。

素材 ID 不能保证跨渠道复用，优先使用目标模型可访问的 HTTP(S) URL 或允许的 Data URL。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "dreamina-seedance-2.0",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dreamina-seedance-2.0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dreamina-seedance-2.0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dreamina-seedance-2.0-fast`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `dreamina-seedance-2.0-fast`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `duration` | 否 | 4～15 秒；支持 -1 智能时长 |
| `resolution` | 否 | 480p、720p |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 按模型能力决定是否接受，示例中省略 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |
| `return_last_frame` | 否 | 布尔值；true 请求返回末帧，结果从 content.last_frame_url 读取 |
| `service_tier` | 否 | 仅 default |
| `execution_expires_after` | 否 | 3600～259200 的整数秒 |
| `task_type` | 否 | t2v 或 i2v |
| `output_format` | 否 | mp4 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "dreamina-seedance-2.0-fast",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

图片最多 9 张，视频最多 3 个，音频最多 3 段。首末帧不能与全能参考混用；2.0 系列音频需搭配图片或视频。

不接受 seed、camera_fixed、frames、draft 或 service_tier=flex。支持 return_last_frame。

素材 ID 不能保证跨渠道复用，优先使用目标模型可访问的 HTTP(S) URL 或允许的 Data URL。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "dreamina-seedance-2.0-fast",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dreamina-seedance-2.0-fast" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dreamina-seedance-2.0-fast` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dreamina-seedance-2.0-mini`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

`DELETE /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。支持取消；排队任务可取消，运行中任务可能被拒绝。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `dreamina-seedance-2.0-mini`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `duration` | 否 | 4～15 秒；支持 -1 智能时长 |
| `resolution` | 否 | 480p、720p |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 按模型能力决定是否接受，示例中省略 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |
| `return_last_frame` | 否 | 布尔值；true 请求返回末帧，结果从 content.last_frame_url 读取 |
| `service_tier` | 否 | 仅 default |
| `execution_expires_after` | 否 | 3600～259200 的整数秒 |
| `task_type` | 否 | t2v 或 i2v |
| `output_format` | 否 | mp4 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "dreamina-seedance-2.0-mini",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 4,
  "resolution": "480p",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive；duration 必须为整数，不能与 frames 同时设置。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。

图片最多 9 张，视频最多 3 个，音频最多 3 段。首末帧不能与全能参考混用；2.0 系列音频需搭配图片或视频。

不接受 seed、camera_fixed、frames、draft 或 service_tier=flex。支持 return_last_frame。

素材 ID 不能保证跨渠道复用，优先使用目标模型可访问的 HTTP(S) URL 或允许的 Data URL。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "dreamina-seedance-2.0-mini",
  "status": "succeeded",
  "resolution": "480p",
  "ratio": "16:9",
  "duration": 4,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

#### 取消任务

```bash
curl -X DELETE "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dreamina-seedance-2.0-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dreamina-seedance-2.0-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dola-seedream-5.0-pro`

生图、参考图改图；单次 1 张结果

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dola-seedream-5.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dola-seedream-5.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dola-seedream-5.0-pro`

生图、参考图改图；单次 1 张结果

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
| `prompt` | 是 | 1～600 个字符 |
| `image` | 否 | 参考图片 URL 或 Data URL，最多 10 张 |
| `size` | 否 | 1K、1.5K、2K 或符合限制的像素尺寸 |
| `response_format` | 否 | url 或 b64_json |

使用同一幂等键和请求体恢复结果；图片 URL 直接使用供应商 HTTPS 地址，有效期由供应商决定。usage 按平台本地计量规则返回，不读取 TokenHub usage。
#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dola-seedream-5.0-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dola-seedream-5.0-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `dola-seedream-5.0-flash`

生图、参考图改图；单次 1 张结果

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
| `prompt` | 是 | 1～600 个字符 |
| `image` | 否 | 参考图片 URL 或 Data URL，最多 10 张 |
| `size` | 否 | 1K、1.5K、2K 或符合限制的像素尺寸 |
| `response_format` | 否 | url 或 b64_json |

使用同一幂等键和请求体恢复结果；图片 URL 直接使用供应商 HTTPS 地址，有效期由供应商决定。usage 按平台本地计量规则返回，不读取 TokenHub usage。
#### 请求示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=dola-seedream-5.0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `dola-seedream-5.0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-embedding-vision`

文本、图片和视频多模态向量化

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-embedding-vision`，最长 128 个字符 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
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

成功用量由平台按固定规则计算；未知供应商用量保持未知，不代表零用量或免费。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-embedding-vision" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-embedding-vision` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-tts-2.0`

语音合成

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

语音合成示例（`voice` 必须是当前语音项目已开通的 TTS 2.0 音色 ID）：

```bash
curl "$BASE_URL/v1/audio/speech" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model":"doubao-seed-tts-2.0",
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
  -d '{"model":"doubao-seedasr-2.0","url":"https://example.com/meeting.mp3"}'
```

保存 `202` 响应中的 `id`，作为下文的 `TASK_ID`；不要使用示例 ID 查询自己的任务。

#### 查询结果

`GET /v1/audio/transcriptions/{taskId}`

任务状态为 `queued`、`running`、`succeeded` 或 `failed`；成功时响应包含 `text`、可用时的 `duration`，以及平台本地测得的 `usage`。`usage.input_audio_seconds` 是平台按提交时的音频文件测得的时长，不依赖供应商 usage；若平台规则无法完成最终计量，返回 `platform_usage_status: "pending"` 并省略不完整的 `usage`。轮询到 `succeeded` 后读取一次最终用量即可，重复查询不会重复记账；失败任务不产生成功用量。不要将创建返回 `202` 当成识别完成。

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

### `doubao-seed-audio-1.0`

音频生成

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
  -d '{"model":"doubao-seed-audio-1.0","prompt":"雨夜咖啡馆，轻柔爵士乐与窗外雨声","format":"mp3"}'
```

响应可能包含供应商 HTTPS `url` 或音频 Base64。URL 的有效期由供应商决定，域名和签名参数可能可见；请及时下载保存。计量读取失败不会影响结果返回，用量可能待核算。音频 Base64 可按原格式解码。本系统不会自动归档媒体。

成功响应的 `usage` 由平台本地规则生成，不透传供应商 usage 或供应商费用。音频生成在可测得输出时长时返回 `usage.input_tokens` 和 `usage.output_audio_seconds`；无法测量时保留生成结果并返回 `platform_usage_status: "pending"`，不返回不完整用量。语音合成 `/v1/audio/speech` 返回原始音频二进制，平台用量和请求 ID 通过 `X-Platform-Usage-*`、`X-Platform-Usage-Status`、`X-Platform-Meter-Version` 和 `X-Platform-Request-Id` 响应头提供；`Content-Type` 与音频格式保持一致。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-audio-1.0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-audio-1.0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-1-5-pro-32k`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-1-5-pro-32k`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-1-5-pro-32k" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-1-5-pro-32k` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-1-6`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-1-6`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-1-6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-1-6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-1-8`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-1-8`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-1-8" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-1-8` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2-0-lite`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2-0-lite`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2-0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2-0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2-0-mini`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2-0-mini`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2-0-mini" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2-0-mini` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seed-2-0-pro`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seed-2-0-pro`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seed-2-0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seed-2-0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedance-2-0`

异步视频生成

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

MaxModel 视频目录当前仅接入文生视频；创建请求只接受文本提示词，不支持上游取消。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `doubao-seedance-2-0`，最长 128 个字符 |
| `prompt` | 是 | 视频生成的文本提示词 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "doubao-seedance-2-0",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ]
}'
```

#### 查询任务

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

使用创建任务的同一枚业务 Key 轮询；任务状态和视频 URL 按 MaxModel 返回字段归一化。供应商没有返回的 usage 保持未知。

#### 成功结果

```json
{
  "id": "vid_example",
  "model": "doubao-seedance-2-0",
  "status": "succeeded",
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  }
}
```

#### 取消限制

MaxModel 文档未定义视频取消接口；平台不会尝试未确认的上游路径。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=doubao-seedance-2-0" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `doubao-seedance-2-0` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `doubao-seedream-4-0`

图片生成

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
  "model": "doubao-seedream-4-0",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 undefined。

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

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

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5.2`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5.2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5.2`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5.2`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5.2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5.2`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5.2`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5.2" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5.2` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.5`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.5-air`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.5-air`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.5-air" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.5-air` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.5v`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.5v`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.5v" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.5v` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.6`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.6`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.6" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.6` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.6v`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.6v`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.6v" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.6v` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.7`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.7`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.7" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.7` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-4.7-flashx`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-4.7-flashx`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-4.7-flashx" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-4.7-flashx` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5.1`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5.1`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5.1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5.1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5-turbo`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5-turbo`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `glm-5v-turbo`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `glm-5v-turbo`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=glm-5v-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `glm-5v-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## 百度

### `ernie-5.1`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `ernie-5.1`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=ernie-5.1" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `ernie-5.1` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `ernie-x1-32k`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `ernie-x1-32k`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=ernie-x1-32k" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `ernie-x1-32k` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## 阿里巴巴

### `wan3.0-video`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。当前模型渠道不支持取消任务；调用 DELETE 会返回 422 video_cancel_unsupported。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `wan3.0-video`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `duration` | 否 | 模型支持的时长，按当前能力和返回校验结果设置 |
| `resolution` | 否 | 当前默认 1080P |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 按模型能力决定是否接受，示例中省略 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "wan3.0-video",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 8,
  "resolution": "1080P",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

最多一张 HTTP(S) 首帧图片，role 必须为 first_frame。只支持 duration、resolution、ratio、generate_audio、watermark，不支持 seed 等额外参数。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "wan3.0-video",
  "status": "succeeded",
  "resolution": "1080P",
  "ratio": "16:9",
  "duration": 8,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=wan3.0-video" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `wan3.0-video` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.7-max`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.7-max`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.7-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.7-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.7-max`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.7-max`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.7-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.7-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.7-plus`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.7-plus`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.7-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.7-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.7-plus`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.7-plus`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.7-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.7-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.8-flash`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.8-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.8-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.8-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.8-flash`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.8-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.8-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.8-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.8-max`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.8-max`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.8-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.8-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3.8-max`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions` · `POST /v1/responses`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3.8-max`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3.8-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3.8-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3-coder-flash`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3-coder-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3-coder-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3-coder-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3-coder-flash`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3-coder-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3-coder-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3-coder-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3-vl-plus`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3-vl-plus`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3-vl-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3-vl-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen3-vl-plus`

文本对话、图片理解

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen3-vl-plus`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen3-vl-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen3-vl-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-flash`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-flash`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-flash`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-image-edit`

图片生成、参考图输入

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
  "model": "qwen-image-edit",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 undefined。

quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。

#### 参考图示例

```bash
curl "$BASE_URL/v1/images/generations" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-image-edit" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-image-edit` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-image-max`

图片生成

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
  "model": "qwen-image-max",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 undefined。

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-image-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-image-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-image-plus`

图片生成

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
  "model": "qwen-image-plus",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "n": 1,
  "response_format": "url",
  "size": "2K"
}'
```

#### 模型限制

最多 undefined 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 undefined。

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

URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。

完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-image-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-image-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-max`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-max`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-max`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-max`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-max" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-max` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-plus`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-plus`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-plus`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-plus`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-plus" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-plus` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `qwen-turbo`

文本对话

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/chat/completions`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `qwen-turbo`，最长 128 个字符 |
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

以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=qwen-turbo" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `qwen-turbo` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-v3`

文本向量化

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-v3`，最长 128 个字符 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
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

成功用量由平台按固定规则计算；未知供应商用量保持未知，不代表零用量或免费。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-v3" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-v3` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-v3`

文本向量化

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-v3`，最长 128 个字符 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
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

成功用量由平台按固定规则计算；未知供应商用量保持未知，不代表零用量或免费。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-v3" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-v3` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-v4`

文本向量化

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-v4`，最长 128 个字符 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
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

成功用量由平台按固定规则计算；未知供应商用量保持未知，不代表零用量或免费。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-v4" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-v4` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `text-embedding-v4`

文本向量化

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。调用模型会产生真实用量。

#### 接口

`POST /v1/embeddings`


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `text-embedding-v4`，最长 128 个字符 |
| `input` | 是 | 待向量化的文本字符串或文本数组 |
| `encoding_format` | 否 | float 或 base64；默认 float |
| `dimensions` | 否 | 仅当当前渠道模型支持时设置向量维度 |

#### 请求示例

```bash
curl "$BASE_URL/v1/embeddings" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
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

成功用量由平台按固定规则计算；未知供应商用量保持未知，不代表零用量或免费。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=text-embedding-v4" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `text-embedding-v4` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## 腾讯

### `vega-1.0-lite`

TokenHub异步视频；Vega Video Lite

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

由腾讯云 TokenHub 异步生成，不支持取消。仅使用星辰平台业务 Key；TokenHub API Key 由后台渠道加密保管。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `vega-1.0-lite`，最长 128 个字符 |
| `content` | 是 | 必须包含text；图片/视频/音频使用TokenHub定义的type、role和HTTP(S) URL |
| `duration` | 否 | 4～15秒整数，默认5秒 |
| `resolution` | 否 | 768P、1080P、2K或4K |
| `ratio` | 否 | 21:9、16:9、4:3、1:1、3:4、9:16或adaptive |
| `return_last_frame` | 否 | 布尔值；为true时查询结果可能包含content.last_frame_url |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "vega-1.0-lite",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 5,
  "ratio": "16:9"
}'
```

#### 素材限制

图片role为first_frame、last_frame或reference_image；视频为reference_video；音频为reference_audio。首帧和尾帧各最多一张。只接受HTTP(S) URL，不接受Data URL、VOD asset://或素材组ID。仅接受TokenHub官方文档列出的字段；generate_audio、seed、watermark等字段会被拒绝。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" -H "Authorization: Bearer $API_KEY"
```

使用创建任务的同一枚业务Key轮询；queued/running为未完成，succeeded/failed为终态。供应商错误不会自动切换渠道或重复提交。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "vega-1.0-lite",
  "status": "succeeded",
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4",
    "last_frame_url": "https://media.example.com/generated/frame.png"
  },
  "usage": {
    "input_tokens": 12,
    "output_video_seconds": 5
  }
}
```

视频输出时长由平台本地读取成功媒体后测量；无法安全读取时任务仍成功，但 usage 标为 pending 并待核算。客户收到供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；媒体不会自动保存到 TOS。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=vega-1.0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `vega-1.0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `vega-image-1.0-lite`

TokenHub异步文生图与参考生图；临时URL有效期12小时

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
  "model": "vega-image-1.0-lite",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "1K"
}'
```

同步兼容接口会等待同一异步任务完成，并返回OpenAI图片结构。长任务推荐直接使用异步接口；超时保留taskId，查询原任务，勿更换幂等键重复生成。

#### 素材和计费

不接受Data URL。参考图格式和大小由TokenHub校验；像素预设会转换为宽x高，实际尺寸以返回结果为准。

输出张数按平台本地规则计量。客户收到供应商 HTTPS 图片地址；域名和签名参数可能可见，有效期由供应商决定。本站保留已配置的客户销售价；TokenHub供应商成本不沿用云点播价格。

完整流程见[Vega生图与理解](vega-image-vl.md)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=vega-image-1.0-lite" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `vega-image-1.0-lite` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `vega-image-1.0-flash`

TokenHub异步文生图与参考生图；临时URL有效期12小时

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
  "model": "vega-image-1.0-flash",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "1K"
}'
```

同步兼容接口会等待同一异步任务完成，并返回OpenAI图片结构。长任务推荐直接使用异步接口；超时保留taskId，查询原任务，勿更换幂等键重复生成。

#### 素材和计费

不接受Data URL。参考图格式和大小由TokenHub校验；像素预设会转换为宽x高，实际尺寸以返回结果为准。

输出张数按平台本地规则计量。客户收到供应商 HTTPS 图片地址；域名和签名参数可能可见，有效期由供应商决定。本站保留已配置的客户销售价；TokenHub供应商成本不沿用云点播价格。

完整流程见[Vega生图与理解](vega-image-vl.md)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=vega-image-1.0-flash" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `vega-image-1.0-flash` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

### `vega-image-1.0-pro`

TokenHub异步文生图与参考生图；临时URL有效期12小时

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
  "model": "vega-image-1.0-pro",
  "prompt": "白色背景上的蓝色陶瓷杯",
  "size": "1K"
}'
```

同步兼容接口会等待同一异步任务完成，并返回OpenAI图片结构。长任务推荐直接使用异步接口；超时保留taskId，查询原任务，勿更换幂等键重复生成。

#### 素材和计费

不接受Data URL。参考图格式和大小由TokenHub校验；像素预设会转换为宽x高，实际尺寸以返回结果为准。

输出张数按平台本地规则计量。客户收到供应商 HTTPS 图片地址；域名和签名参数可能可见，有效期由供应商决定。本站保留已配置的客户销售价；TokenHub供应商成本不沿用云点播价格。

完整流程见[Vega生图与理解](vega-image-vl.md)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=vega-image-1.0-pro" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `vega-image-1.0-pro` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。

## MiniMax

### `minimax-h3`

异步视频

[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)

- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。
- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。请替换示例里的媒体地址或任务 ID。调用模型会产生真实用量。
- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。

#### 接口

`POST /api/v3/contents/generations/tasks`

`GET /api/v3/contents/generations/tasks/{taskId}`

创建为异步操作。当前模型渠道不支持取消任务；调用 DELETE 会返回 422 video_cancel_unsupported。


#### 请求参数

| 参数 | 必填 | 类型与说明 |
|---|---|---|
| `model` | 是 | 固定填写 `minimax-h3`，最长 128 个字符 |
| `content` | 是 | 内容数组，包含文本及模型支持的参考素材 |
| `duration` | 否 | 模型支持的时长，按当前能力和返回校验结果设置 |
| `resolution` | 否 | 当前默认 768P |
| `ratio` | 否 | 画幅比例，例如 16:9；不使用 aspect_ratio |
| `generate_audio` | 否 | 不支持该字段 |
| `watermark` | 否 | 布尔值，按模型能力决定是否支持 |

#### 创建示例

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: customer-order-unique-id" \
  -d '{
  "model": "minimax-h3",
  "content": [
    {
      "type": "text",
      "text": "晨光下的海面，镜头缓慢推进"
    }
  ],
  "duration": 6,
  "resolution": "768P",
  "ratio": "16:9"
}'
```

#### 模型与素材限制

只接受 HTTP(S) 图片，内容总计不超过 20 项。支持 duration、resolution、ratio、seed、watermark，不支持 generate_audio 与取消任务。

#### 创建响应

```json
{
  "id": "vid_example"
}
```

#### 查询结果

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \
  -H "Authorization: Bearer $API_KEY"
```

必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。

#### 成功结果示例

```json
{
  "id": "vid_example",
  "model": "minimax-h3",
  "status": "succeeded",
  "resolution": "768P",
  "ratio": "16:9",
  "duration": 6,
  "content": {
    "video_url": "https://media.example.com/generated/video.mp4"
  },
  "usage": {
    "output_video_seconds": 5
  }
}
```

usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。

公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。

#### 查询模型价格

```bash
curl "$BASE_URL/v1/pricing?model=minimax-h3" \
  -H "Authorization: Bearer $API_KEY"
```

价格查询按名称包含匹配，请从 data 中选择 id 完全等于 `minimax-h3` 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。
