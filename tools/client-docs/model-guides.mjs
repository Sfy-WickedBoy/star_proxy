const tick = String.fromCharCode(96);
const inline = value => tick + value + tick;
const fence = (language, body) => tick.repeat(3) + language + '\n' + body + '\n' + tick.repeat(3);
const json = body => fence('json', JSON.stringify(body, null, 2));
const table = rows => ['| 参数 | 必填 | 类型与说明 |', '|---|---|---|', ...rows.map(row => '| ' + row.join(' | ') + ' |')].join('\n');
export const modelPageId = alias => 'model-' + alias;
export function modelFamily(model) {
  if (model.id.startsWith('vega-') || model.id.startsWith('wand-vega-vl-')) return 'Vega';
  if (model.id.startsWith('gpt-image')) return 'GPT Image';
  if (model.id.startsWith('doubao-seedream')) return 'Doubao Seedream';
  if (model.id.startsWith('dola-seedream')) return 'Dola Seedream';
  if (model.id.startsWith('deepseek')) return 'DeepSeek';
  if (model.id.startsWith('coze-')) return 'Coze';
  if (model.id.startsWith('glm-')) return 'GLM';
  if (model.modality === 'text') return 'Doubao Seed';
  if (model.modality === 'audio') return '语音与音频模型';
  if (model.modality === 'embedding') return '向量模型';
  if (model.id.startsWith('wan')) return 'Wan';
  return 'MiniMax';
}
export function section(source, heading) {
  const lines = source.split('\n');
  const start = lines.findIndex(line => line === heading);
  if (start < 0) throw new Error('Missing reference section: ' + heading);
  const depth = heading.match(/^#+/)[0].length;
  let end = start + 1;
  while (end < lines.length && !new RegExp('^#{1,' + depth + '} ').test(lines[end])) end++;
  return lines.slice(start + 1, end).join('\n').trim();
}
const curl = (endpoint, body, { stream = false, idempotency = false, output = '' } = {}) =>
  fence('bash', [
    'curl ' + (stream ? '-N ' : '') + '"$BASE_URL' + endpoint + '" \\',
    '  -H "Authorization: Bearer $API_KEY" \\',
    '  -H "Content-Type: application/json" \\',
    ...(idempotency ? ['  -H "Idempotency-Key: ' + (typeof idempotency === 'string' ? idempotency : 'customer-order-unique-id') + '" \\'] : []),
    '  -d ' + (body.content?.[0]?.draft_task?.id === '$DRAFT_TASK_ID'
      ? '"' + JSON.stringify(body, null, 2).replaceAll('"', '\\"') + '"'
      : "'" + JSON.stringify({ safety_identifier: 'userid-7f2a94bc51e8', ...body }, null, 2) + "'") + (output ? ' \\\n  --output ' + output : ''),
  ].join('\n'));
const modelFields = alias => [
  [inline('model'), '是', '固定填写 ' + inline(alias) + '，最长 128 个字符'],
  [inline('safety_identifier'), '是', '当前用户的固定脱敏 ID，1～64 位'],
];

function textGuide(model) {
  const { id, capabilities: caps } = model;
  if (id.startsWith('wand-vega-vl-')) return [
    '### 接口', inline('POST /v1/chat/completions'),
    'Vega渠道的多模态理解模型，仅支持Chat Completions JSON和SSE；不支持Responses。' + (caps.textOnly ? '可输入纯文本或多模态内容。' : 'Pro必须输入至少一种图片、音频、视频或文件，不能只传纯文本。'),
    '### 请求示例', curl('/v1/chat/completions', { model: id, messages: [{ role: 'user', content: [
      { type: 'text', text: '请描述这个视频的内容' }, { type: 'video_url', video_url: { url: 'https://customer.example.com/video.mp4' } },
    ] }], stream: false, thinking_enabled: true }),
    '### 请求参数', table([...modelFields(id), [inline('messages'), '是', '消息数组，role支持system、developer、user、assistant、tool'],
      [inline('stream'), '否', '布尔值，省略按false；true返回SSE'],
      [inline('thinking_enabled'), '否', '布尔值，是否开启思考'],
      [inline('reasoning_effort'), '否', 'none/minimal/low/medium/high/xhigh；同时设置时优先于thinking_enabled'],
      [inline('reasoning_split'), '否', '布尔值，是否分离思考与正文'],
      [inline('temperature'), '否', '数字0～2'],
      [inline('max_tokens') + ' / ' + inline('max_completion_tokens'), '否', '正整数，按供应商文档包含输入和输出；同时设置时max_tokens优先'],
      [inline('tools') + ' / ' + inline('tool_choice') + ' / ' + inline('response_format'), '否', 'OpenAI工具和结构化输出参数'],
    ]),
    '### 多模态输入',
    'Part支持text、image_url、video_url、input_audio、file。音频使用input_audio.url，或data（裸Base64）+format（mp3/wav）；文件使用file.file_url，或file.file_data（Data URL）+file.file_name。不要把file_url放在Part顶层。视频每次最多10个；内联文件上限100 MiB，远程大小由供应商校验。',
    '### 流式调用', curl('/v1/chat/completions', { model: id, messages: [{ role: 'user', content: [
      { type: 'text', text: '请描述图片' }, { type: 'image_url', image_url: { url: 'https://customer.example.com/image.jpg' } },
    ] }], stream: true }, { stream: true }),
    '逐行读取choices[].delta；reasoning_content/reasoning_details原样保留。可选请求头Tx-User-Session-Id用于同一会话缓存，服务端会先按当前项目及业务Key隔离后再传给供应商。',
    '### 返回结果', json({ model: id, choices: [{ message: { role: 'assistant', content: '视频中是一片湖泊。' } }],
      usage: { prompt_tokens: 100, prompt_tokens_details: { cached_tokens: 30, video_tokens: 60 }, completion_tokens: 20, total_tokens: 120 } }),
    'Token 和细分字段仅在上游提供时出现，缓存、视频和推理等细分不要重复计入总量。详见[Vega生图与理解](vega-image-vl.md)。',
  ].join('\n\n');
  if (caps.translation) return [
    '### 接口', inline('POST /v1/responses'),
    '只支持非流式 Responses 翻译，不支持 Chat Completions。每个文本项必须提供目标语言。',
    '### 请求示例', curl('/v1/responses', { model: id, input: [{ role: 'user', content: [{
      type: 'input_text', text: '你好', translation_options: { source_language: 'zh', target_language: 'en' },
    }] }], stream: false }),
    '### 请求参数', table([...modelFields(id),
      [inline('input'), '是', '结构化消息数组，文本项使用 ' + inline('input_text')],
      [inline('translation_options.target_language'), '是', '字符串，目标语言，例如 en'],
      [inline('translation_options.source_language'), '否', '源语言；省略时自动识别'],
      [inline('stream'), '否', '仅支持 false'],
    ]),
    '### 返回结果', '按 Responses 的 ' + inline('output') + ' 消息读取 ' + inline('output_text') + ' 内容。usage 中的 Token 只取上游实报值，未提供的字段省略。',
  ].join('\n\n');
  const hasChat = caps.chat === true;
  const hasResponses = caps.responses === true;
  const endpoints = [hasChat && inline('POST /v1/chat/completions'), hasResponses && inline('POST /v1/responses')].filter(Boolean);
  const parts = ['### 接口', endpoints.join(' · ')];
  if (id === 'coze-2.2-turbo') {
    parts.push('Chat 只传 `messages`，Responses 只传 `input`。如需关闭思考，Chat 使用 `{"reasoning_effort":"minimal"}`，Responses 使用 `{"reasoning":{"effort":"minimal"}}`。');
  }
  if (hasChat) parts.push('### Chat 示例', curl('/v1/chat/completions', { model: id, messages: [{ role: 'user', content: '用一句话介绍你自己' }], stream: false }));
  if (hasResponses) parts.push('### Responses 示例', curl('/v1/responses', { model: id, input: '列出三条产品发布检查项', stream: false }));
  parts.push('### 请求参数', table([...modelFields(id),
    ...(hasChat ? [[inline('messages'), '是', '消息数组，包含 role 和 content']] : []),
    ...(hasResponses ? [[inline('input'), '是', '文本或结构化输入；不要同时套用 Chat 消息体']] : []),
    [inline('stream'), '否', caps.stream ? '布尔值；true 为 SSE，false 为同步 JSON' : '仅支持 false'],
    ...(hasChat ? [[inline('stream_options'), '否', 'Chat 流式用量可使用 ' + inline('{"include_usage":true}')]] : []),
    ...(hasChat ? [[inline('max_completion_tokens') + ' / ' + inline('max_tokens'), '否', 'Chat 输出上限，具体支持情况由模型决定']] : []),
    ...(hasResponses ? [[inline('max_output_tokens'), '否', 'Responses 输出上限，具体支持情况由模型决定']] : []),
    [inline('temperature') + ' / ' + inline('top_p'), '否', '采样参数，模型支持范围以实际能力为准'],
  ]));
  parts.push('顶层可接收字段完整列表见[文本通用参数](text.md#chat-completions)。未列入白名单的字段返回 422。');
  if (caps.stream) {
    const endpoint = hasChat ? '/v1/chat/completions' : '/v1/responses';
    const body = hasChat
      ? { model: id, messages: [{ role: 'user', content: '用一句话描述春天' }], stream: true, stream_options: { include_usage: true } }
      : { model: id, input: '用一句话描述春天', stream: true };
    parts.push('### 流式调用', curl(endpoint, body, { stream: true }),
      hasChat ? '逐段消费 ' + inline('choices[].delta') + '。不能等待整个响应完成后才解析，也不能将中断当作完整成功。'
        : '按 Responses SSE 事件逐段读取；不能等待整个响应完成后才解析，也不能将中断当作完整成功。');
  }
  if (caps.imageInput && hasChat) parts.push('### 图片理解', curl('/v1/chat/completions', { model: id, messages: [{ role: 'user', content: [
    { type: 'text', text: '描述图片中的商品' },
    { type: 'image_url', image_url: { url: 'https://customer.example.com/product.jpg' } },
  ] }], stream: false }));
  else if (caps.imageInput && hasResponses) parts.push('### 图片理解', curl('/v1/responses', { model: id, input: [{ role: 'user', content: [
    { type: 'input_text', text: '描述图片中的商品' },
    { type: 'input_image', image_url: 'https://customer.example.com/product.jpg' },
  ] }], stream: false }));
  else parts.push('### 输入限制', '该模型当前不接受图片输入；需要识图时选择 /v1/models 中 imageInput=true 的模型。');
  if (id === 'coze-2.2-turbo') {
    parts.push('### Responses 流式识图', curl('/v1/responses', {
      model: id, input: [{ role: 'user', content: [
        { type: 'input_text', text: '用一句话描述图片中的商品' },
        { type: 'input_image', image_url: 'https://customer.example.com/product.jpg' },
      ] }], stream: true, reasoning: { effort: 'minimal' }, store: false,
    }, { stream: true }), '从 `response.output_text.delta` 读取文本增量，收到 `response.completed` 后读取最终用量。');
  }
  parts.push('### 返回结果', hasChat ? json({ id: 'chatcmpl_example', object: 'chat.completion', model: id, choices: [
    { index: 0, message: { role: 'assistant', content: '你好。' }, finish_reason: 'stop' },
  ], usage: { prompt_tokens: 8, completion_tokens: 3, total_tokens: 11 } }) : json({
    id: 'resp_example', object: 'response', model: id,
    output: [{ type: 'message', content: [{ type: 'output_text', text: '你好。' }] }],
    usage: { input_tokens: 8, output_tokens: 3, total_tokens: 11 },
  }), '用量仅为示例。Token 字段按上游实报值返回，缺失表示未知。Responses 从 output 中读取文本，字段区别见[读取结果](text.md#读取结果)。');
  return parts.join('\n\n');
}

function imageGuide(model) {
  const { id, capabilities: caps } = model;
  if (model.provider === 'vega' && !id.startsWith('vega-')) return [
    '### 接口', inline('POST /v1/images/generations'),
    'TokenHub Seedream 支持文生图和参考图；每次最多生成一张，提示词不超过 600 字符。',
    '### 请求示例', curl('/v1/images/generations', { model: id, prompt: '白色背景上的蓝色陶瓷杯', size: '2K' }, { idempotency: true }),
    '### 请求参数', table([...modelFields(id), [inline('prompt'), '是', '1～600 个字符'], [inline('image'), '否', '参考图片 URL 或 Data URL，最多 10 张'], [inline('size'), '否', '1K、1.5K、2K 或符合限制的像素尺寸'], [inline('response_format'), '否', 'url 或 b64_json']]),
    '使用同一幂等键和请求体恢复结果。图片 URL 直接使用供应商 HTTPS 地址，有效期由供应商决定。若上游仅返回 total_tokens，usage 中只记录总 Token，不推算输入或输出。',
  ].join('\n\n');
  if (id.startsWith('vega-image-')) return [
    '### 接口', inline('POST /v1/images/tasks'),
    'TokenHub异步生图。提交后保存本站返回的id，使用相同业务Key轮询；必须发送Idempotency-Key。',
    '### 请求示例', curl('/v1/images/tasks', { model: id, prompt: '白色背景上的蓝色陶瓷杯', size: '2K', aspect_ratio: '16:9', n: 1 }, { idempotency: true }),
    '### 请求参数', table([...modelFields(id), [inline('prompt'), '是', '最多8192字符'],
      [inline('image'), '否', 'HTTP(S)参考图片URL或数组；最多10张'],
      [inline('size'), '否', '1K/2K/4K预设会转换为TokenHub像素尺寸'], [inline('aspect_ratio'), '否', '1:1、2:3、3:2、3:4、4:3、9:16、16:9、21:9，默认1:1'],
      [inline('n'), '否', '仅支持1张'],
      [inline('response_format'), '否', '仅url，结果为临时地址；watermark等未确认字段会被拒绝'],
    ]),
    '### 查询任务', fence('bash', 'curl "$BASE_URL/v1/images/tasks/$TASK_ID" \\\n  -H "Authorization: Bearer $API_KEY"'),
    '### 返回结果', json({ id: 'img_xxx', object: 'image_task', model: id, status: 'succeeded', progress: 100,
      result: { model: id, task_id: 'img_xxx', data: [{ url: 'https://media.example.com/generated/image.png' }] } }),
    'status为queued/running/succeeded/failed；完成后读取result.data[].url。不能使用其他Key读取任务。凭证轮换和渠道停用后，既有任务仍固定原凭证查询。',
    '### 同步兼容接口', curl('/v1/images/generations', { model: id, prompt: '白色背景上的蓝色陶瓷杯', size: '1K' }, { idempotency: true }),
    '同步兼容接口会等待同一异步任务完成，并返回OpenAI图片结构。长任务推荐直接使用异步接口；超时保留taskId，查询原任务，勿更换幂等键重复生成。',
    '### 素材和计费', '不接受Data URL。参考图格式和大小由TokenHub校验；像素预设会转换为宽x高，实际尺寸以返回结果为准。',
    'result.usage 返回平台确认的输出图片数和上游实报的 Token。客户收到供应商 HTTPS 图片地址，域名和签名参数可能可见，有效期由供应商决定。',
    '完整流程见[Vega生图与理解](vega-image-vl.md)。',
  ].join('\n\n');
  const layers = ['doubao-seedream-5.5', 'doubao-seedream-5.0-flash', 'doubao-seedream-5.0-pro'].includes(id);
  const gpt = id.startsWith('gpt-image');
  const overseas = id.startsWith('dola-');
  const modeltop = model.provider === 'modeltop' || id.startsWith('gpt-image-2.5');
  const n = String(caps.maxN || 1);
  const body = { model: id, prompt: '白色背景上的蓝色陶瓷杯', n: 1 };
  if (gpt) Object.assign(body, { size: '1024x1024', response_format: modeltop ? 'b64_json' : 'url' });
  else Object.assign(body, { response_format: 'url', size: '2K' });
  const rows = [...modelFields(id),
    [inline('prompt'), layers ? '拆分时选填' : '是', '字符串，1～32000 个字符'],
    [inline('n'), '否', '整数；该模型数量限制：' + n],
    [inline('size'), '否', gpt ? '像素尺寸，例如 1024x1024；不能使用 1K/2K 简写' : overseas ? '支持 ' + caps.sizes.join('、') + '，默认 2K' : '本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制'],
    [inline('response_format'), '否', modeltop ? 'url 或 b64_json；原生返回 Base64，此参数不传往上游，按 data[].b64_json 读取' : 'url 或 b64_json；默认 url'],
  ];
  if (caps.imageInput) rows.push([inline('image'), '否', 'URL、Data URL 或数组；最多 ' + caps.maxInputImages + ' 张参考图']);
  if (layers) rows.push(
    [inline('background'), '否', 'opaque 或 transparent，5.5 还支持 auto。透明输出用 png，5.0 需一张带透明通道的 PNG 参考图。'],
    [inline('layer_decomposition'), '否', '企业方舟渠道传 true 拆分单张图。含底图最多 ' + (caps.maxLayerImages || 17) + ' 张。详见[图片拆分](images.md#图层拆分)。']);
  if (id === 'doubao-seedream-5.5') rows.push([inline('layer_decomposition_options'), '否', 'max_images 取 2～100，默认 30。text_recognition 开启文字识别。']);
  if (modeltop) rows.push([inline('quality'), '否', caps.qualityLevels.join('、') + '；默认 auto']);
  if (caps.sequentialImages) rows.push([inline('sequential_image_generation') + ' / ' + inline('sequential_image_generation_options'), '否', '组图参数，结果数量不得超过 maxN']);
  const parts = ['### 接口', inline('POST /v1/images/generations'),
    '请求和响应均为 JSON；当前不支持流式图片输出。建议提前保存 Idempotency-Key 和原请求体。',
    '### 请求示例', curl('/v1/images/generations', body, { idempotency: true }),
    '### 请求参数', table(rows), '### 模型限制'];
  if (modeltop) parts.push(
    '当前只开放文生图，不提供参考图编辑、流式或 -gp 异步生图。',
    id === 'gpt-image-2' ? '最多 10 张，不支持自定义尺寸、透明背景或显式 output_format/output_compression。可选背景仅 auto、opaque。' : '支持透明背景、自定义尺寸、png/jpeg/webp 和输出压缩率。透明背景不能输出 JPEG。',
    'size 可选 auto、1024x1024、1536x1024、1024x1536、2048x2048、2048x1152、3840x2160、2160x3840。不能使用 1K/2K 简写。',
    ...(caps.customSizes ? ['自定义尺寸边长≤3840，均为16的倍数，宽高比≤3:1，总像素655360～8294400。background 为 auto/opaque/transparent；output_format 为 png/jpeg/webp；仅 JPEG/WebP 可设置整数 output_compression=0..100。'] : []),
    '不接受 image、watermark、style、seed、tools、moderation 等其他渠道字段。原生返回 Base64，usage 中的 Token 及细分字段由上游提供，缺失表示未知。');
  else if (gpt) parts.push('当前单次只能生成 1 张；不要套用其他渠道的多图、自定义尺寸、透明背景或图片 Token 能力。示例仅使用当前已接入的同步文生图字段。其他兼容选项由服务校验，不作为本页可用能力承诺。');
  else if (overseas) parts.push(
    '参考图单张 Data URL 解码后不超过 30 MiB。' + (caps.maxN > 1 ? '参考图与结果图合计不能超过 15。' : '每次只输出 1 张，不接受组图参数。'),
    'Pro/Flash 自定义尺寸总像素为 921,600～4,624,220；Lite 为 3,686,400～16,777,216，宽高比为 1/16～16。三款支持 png/jpeg，不接受 quality、style、background；Pro 的提示词优化额外支持 fast。',
    '完整型号差异见[海外 Seedream 参数](images.md#byteplus-seedream)。');
  else parts.push(
    '最多 ' + caps.maxInputImages + ' 张参考图，单张 Data URL 解码后不超过 10 MiB。普通生成数量上限为 ' + caps.maxN + '。',
    ...(caps.maxTotalImages ? ['参考图和生成图合计不超过 ' + caps.maxTotalImages + ' 张。可选尺寸为 ' + caps.sizes.join('、') + ' 或符合模型要求的像素尺寸。'] : []),
    'quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。');
  if (caps.imageInput) parts.push('### 参考图示例', curl('/v1/images/generations', { ...body, image: 'https://customer.example.com/reference.jpg' }, { idempotency: true }));
  parts.push('### 返回结果', json({ created: 1792108800, model: id, data: [modeltop ? { b64_json: 'BASE64_IMAGE_DATA' } : { url: 'https://media.example.com/generated/image.png' }] }),
    'URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。usage 返回平台确认的图片数和上游实报的 Token。',
    '完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。');
  return parts.join('\n\n');
}

function embeddingGuide(model) {
  const id = model.id;
  return [
    '### 接口', inline('POST /v1/embeddings'),
    '### 请求示例', curl('/v1/embeddings', { model: id, input: '星辰平台模型目录' }),
    '### 请求参数', table([...modelFields(id), [inline('input'), '是', '待向量化的文本字符串或文本数组'],
      [inline('encoding_format'), '否', 'float 或 base64；默认 float'],
      [inline('dimensions'), '否', '仅当当前渠道模型支持时设置向量维度'],
    ]),
    '### 返回结果', json({ object: 'list', model: id, data: [{ object: 'embedding', index: 0, embedding: [0.01, -0.02] }],
      usage: { prompt_tokens: 4, total_tokens: 4 } }),
    'usage 中的 Token 来自上游。未提供的字段省略，不默认返回零输出 Token。',
  ].join('\n\n');
}

function maxmodelAudioGuide(model) {
  const id = model.id;
  if (model.capabilities.speech) return [
    '### 接口', inline('POST /v1/audio/speech'),
    '### 请求示例', curl('/v1/audio/speech', { model: id, input: '你好，欢迎使用星辰平台。', voice: 'alloy', response_format: 'mp3' }),
    '### 请求参数', table([...modelFields(id), [inline('input'), '是', '待合成文本'], [inline('voice'), '是', '供应商支持的音色 ID'],
      [inline('response_format'), '否', '音频格式，默认 mp3'], [inline('speed'), '否', '语速参数，按当前模型能力设置']]),
    '成功时响应为音频二进制。供应商没有返回的音频用量保持未知；平台不会估算为零。',
  ].join('\n\n');
  if (model.capabilities.transcriptions) return [
    '### 接口与请求参数', inline('POST /v1/audio/transcriptions'),
    '请求参数：模型 ID 与可访问的 HTTPS 音频 URL。',
    '后端会安全下载 HTTPS 音频 URL，再以标准 multipart 文件上传 MaxModel。',
    '### 请求示例', curl('/v1/audio/transcriptions', { model: id, url: 'https://customer.example.com/audio.mp3' }, { idempotency: true }),
    '### 查询任务', fence('bash', 'curl "$BASE_URL/v1/audio/transcriptions/$TASK_ID" \\\n  -H "Authorization: Bearer $API_KEY"'),
    '### 查询结果', '使用同一业务 Key 查询创建的任务；只在终态成功后读取识别文本。任务幂等键与请求体保持不变。',
    '### 响应结果', '成功查询返回归一化的识别文本；供应商没有返回的 usage 保持未知。',
  ].join('\n\n');
  return [
    '### 接口', inline('POST /v1/audio/generations'),
    '### 请求示例', curl('/v1/audio/generations', { model: id, prompt: '轻柔的雨声与远处的雷声' }, { idempotency: true }),
    '### 请求参数', table([...modelFields(id), [inline('prompt'), '是', '音频生成描述'], [inline('duration'), '否', '按模型能力支持的时长设置'],
      [inline('format'), '否', '供应商支持的输出格式']]),
    '成功时返回平台能确认的媒体时长和上游实报的 Token，缺失的字段保持未知。',
  ].join('\n\n');
}

export function modelGuide(model, refs) {
  let body;
  if (model.modality === 'text') body = textGuide(model);
  else if (model.modality === 'image') body = imageGuide(model);
  else if (model.modality === 'video') throw new Error('Restricted model in public guide');
  else if (model.modality === 'embedding') body = embeddingGuide(model);
  else if (model.provider === 'maxmodel') body = maxmodelAudioGuide(model);
  else {
    const heading = model.id === 'doubao-seed-audio-1.5' ? '## Seed Audio 1.5' : model.capabilities.speech ? '## 语音合成' : model.capabilities.transcriptions ? '## 创建录音识别任务' : '## 音频生成';
    body = '### 接口与参数\n\n' + section(refs.audio, heading);
    if (model.capabilities.transcriptions) body += '\n\n### 查询结果\n\n' + section(refs.audio, '## 查询录音识别任务');
  }
  // Endpoint references put fields before examples, while task query/cancel flows keep their order.
  const parameters = body.match(/### 请求参数\n[\s\S]*?(?=\n### |$)/)?.[0];
  if (parameters && body.startsWith('### 接口\n')) {
    body = body.replace(parameters, '').replace(/\n{3,}/g, '\n\n');
    const nextSection = body.indexOf('\n### ', 1);
    if (nextSection > 0) body = body.slice(0, nextSection) + '\n\n' + parameters + body.slice(nextSection);
  }
  return [
    '## ' + inline(model.id), model.summary, '每次调用必填 [`safety_identifier`](basics.md#模型用户标识)。请替换为当前用户的固定脱敏 ID。',
    ...(model.id === 'deepseek-v4-pro' ? ['支持配置火山引擎或 DeepSeek 官方接入类型；具体操作和流式能力以本次请求可用渠道的共同能力为准。模型销售单价由平台统一设置，不随渠道变化。DeepSeek 官方 Responses 为无状态接口，不支持 previous_response_id、conversation、store 等参数；提交不支持的参数返回 422。'] : []),
    '[鉴权](basics.md) · [示例约定](basics.md#地址与示例约定) · [错误与安全重试](errors.md)',
    [
      '- **确认权限**　用 [`/v1/models`](models.md#查询可用模型) 核对模型和可用能力。未开通时请联系管理员。',
      '- **准备示例**　先设置 `BASE_URL` 和 `API_KEY`。' + (/example\.com|\$TASK_ID/.test(body) ? '请替换示例里的媒体地址或任务 ID。' : '') + '调用模型会产生真实用量。',
      ...(body.includes('Idempotency-Key') ? ['- **防止重复提交**　用本次操作的唯一业务 ID 替换示例中的 `Idempotency-Key`。断线恢复时保留原键和请求体。'] : []),
    ].join('\n'),
    body,
    '### 查询模型价格',
    fence('bash', 'curl "$BASE_URL/v1/pricing?model=' + model.id + '" \\\n  -H "Authorization: Bearer $API_KEY"'),
    '价格查询按名称包含匹配，请从 data 中选择 id 完全等于 ' + inline(model.id) + ' 的项目。金额为人民币十进制字符串，未配置价格和未知用量不代表免费。',
  ].join('\n\n') + '\n';
}
