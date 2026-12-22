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
  if (model.id.startsWith('doubao-seedance')) return 'Doubao Seedance';
  if (model.id.startsWith('dreamina-seedance')) return 'Dreamina Seedance';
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
      : "'" + JSON.stringify(body, null, 2) + "'") + (output ? ' \\\n  --output ' + output : ''),
  ].join('\n'));
const modelField = alias => [inline('model'), '是', '固定填写 ' + inline(alias) + '，最长 128 个字符'];

function textGuide(model) {
  const { id, capabilities: caps } = model;
  if (id.startsWith('wand-vega-vl-')) return [
    '### 接口', inline('POST /v1/chat/completions'),
    'Vega渠道的多模态理解模型，仅支持Chat Completions JSON和SSE；不支持Responses。' + (caps.textOnly ? '可输入纯文本或多模态内容。' : 'Pro必须输入至少一种图片、音频、视频或文件，不能只传纯文本。'),
    '### 请求示例', curl('/v1/chat/completions', { model: id, messages: [{ role: 'user', content: [
      { type: 'text', text: '请描述这个视频的内容' }, { type: 'video_url', video_url: { url: 'https://customer.example.com/video.mp4' } },
    ] }], stream: false, thinking_enabled: true }),
    '### 请求参数', table([modelField(id), [inline('messages'), '是', '消息数组，role支持system、developer、user、assistant、tool'],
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
    '成功响应中的 Token 用量由平台固定版本的本地规则从规范化请求和公开输出计算，并用于客户销售账单；供应商返回的缓存、视频 Token 或思考 Token 细分仅作诊断，不影响客户用量或价格。无法完成平台计量时会标记待核算。详见[Vega生图与理解](vega-image-vl.md)。',
  ].join('\n\n');
  if (caps.translation) return [
    '### 接口', inline('POST /v1/responses'),
    '只支持非流式 Responses 翻译，不支持 Chat Completions。每个文本项必须提供目标语言。',
    '### 请求示例', curl('/v1/responses', { model: id, input: [{ role: 'user', content: [{
      type: 'input_text', text: '你好', translation_options: { source_language: 'zh', target_language: 'en' },
    }] }], stream: false }),
    '### 请求参数', table([modelField(id),
      [inline('input'), '是', '结构化消息数组，文本项使用 ' + inline('input_text')],
      [inline('translation_options.target_language'), '是', '字符串，目标语言，例如 en'],
      [inline('translation_options.source_language'), '否', '源语言；省略时自动识别'],
      [inline('stream'), '否', '仅支持 false'],
    ]),
    '### 返回结果', '按 Responses 的 ' + inline('output') + ' 消息读取 ' + inline('output_text') + ' 内容，不使用 Chat 的 choices 结构。成功响应中的 usage 由平台本地规则生成，不直接透传供应商 usage。',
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
  parts.push('### 请求参数', table([modelField(id),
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
  }), '以上内容与用量为结构示例，不是价格或实际计费承诺。Responses 从 output 中读取文本；字段区别见[读取结果](text.md#读取结果)。');
  return parts.join('\n\n');
}

function imageGuide(model) {
  const { id, capabilities: caps } = model;
  if (model.provider === 'vega' && !id.startsWith('vega-')) return [
    '### 接口', inline('POST /v1/images/generations'),
    'TokenHub Seedream 支持文生图和参考图；每次最多生成一张，提示词不超过 600 字符。',
    '### 请求示例', curl('/v1/images/generations', { model: id, prompt: '白色背景上的蓝色陶瓷杯', size: '2K' }, { idempotency: true }),
    '### 请求参数', table([modelField(id), [inline('prompt'), '是', '1～600 个字符'], [inline('image'), '否', '参考图片 URL 或 Data URL，最多 10 张'], [inline('size'), '否', '1K、1.5K、2K 或符合限制的像素尺寸'], [inline('response_format'), '否', 'url 或 b64_json']]),
    '使用同一幂等键和请求体恢复结果；图片 URL 直接使用供应商 HTTPS 地址，有效期由供应商决定。usage 按平台本地计量规则返回，不读取 TokenHub usage。',
  ].join('\n\n');
  if (id.startsWith('vega-image-')) return [
    '### 接口', inline('POST /v1/images/tasks'),
    'TokenHub异步生图。提交后保存本站返回的id，使用相同业务Key轮询；必须发送Idempotency-Key。',
    '### 请求示例', curl('/v1/images/tasks', { model: id, prompt: '白色背景上的蓝色陶瓷杯', size: '2K', aspect_ratio: '16:9', n: 1 }, { idempotency: true }),
    '### 请求参数', table([modelField(id), [inline('prompt'), '是', '最多8192字符'],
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
    '输出张数按平台本地规则计量。客户收到供应商 HTTPS 图片地址；域名和签名参数可能可见，有效期由供应商决定。本站保留已配置的客户销售价；TokenHub供应商成本不沿用云点播价格。',
    '完整流程见[Vega生图与理解](vega-image-vl.md)。',
  ].join('\n\n');
  const gpt = id.startsWith('gpt-image');
  const overseas = id.startsWith('dola-');
  const modeltop = model.provider === 'modeltop' || id.startsWith('gpt-image-2.5');
  const n = String(caps.maxN || 1);
  const body = { model: id, prompt: '白色背景上的蓝色陶瓷杯', n: 1 };
  if (gpt) Object.assign(body, { size: '1024x1024', response_format: modeltop ? 'b64_json' : 'url' });
  else Object.assign(body, { response_format: 'url', size: '2K' });
  const rows = [modelField(id),
    [inline('prompt'), '是', '字符串，1～32000 个字符'],
    [inline('n'), '否', '整数；该模型数量限制：' + n],
    [inline('size'), '否', gpt ? '像素尺寸，例如 1024x1024；不能使用 1K/2K 简写' : overseas ? '支持 ' + caps.sizes.join('、') + '，默认 2K' : '本页示例使用 2K；其他尺寸等级或像素尺寸须符合该型号限制'],
    [inline('response_format'), '否', modeltop ? 'url 或 b64_json；原生返回 Base64，此参数不传往上游，按 data[].b64_json 读取' : 'url 或 b64_json；默认 url'],
  ];
  if (caps.imageInput) rows.push([inline('image'), '否', 'URL、Data URL 或数组；最多 ' + caps.maxInputImages + ' 张参考图']);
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
    '不接受 image、watermark、style、seed、tools、moderation 等其他渠道字段。原生返回 Base64，usage 使用平台本地计量，不依赖供应商 Token 细分。');
  else if (gpt) parts.push('当前单次只能生成 1 张；不要套用其他渠道的多图、自定义尺寸、透明背景或图片 Token 能力。示例仅使用当前已接入的同步文生图字段。其他兼容选项由服务校验，不作为本页可用能力承诺。');
  else if (overseas) parts.push(
    '参考图单张 Data URL 解码后不超过 30 MiB。' + (caps.maxN > 1 ? '参考图与结果图合计不能超过 15。' : '每次只输出 1 张，不接受组图参数。'),
    'Pro/Flash 自定义尺寸总像素为 921,600～4,624,220；Lite 为 3,686,400～16,777,216，宽高比为 1/16～16。三款支持 png/jpeg，不接受 quality、style、background；Pro 的提示词优化额外支持 fast。',
    '完整型号差异见[海外 Seedream 参数](images.md#byteplus-seedream)。');
  else parts.push(
    '最多 ' + caps.maxInputImages + ' 张参考图，单张 Data URL 解码后不超过 10 MiB。结果数量上限为 ' + caps.maxN + '。',
    ...(caps.maxTotalImages ? ['参考图和生成图合计不超过 ' + caps.maxTotalImages + ' 张。可选尺寸为 ' + caps.sizes.join('、') + ' 或符合模型要求的像素尺寸。'] : []),
    'quality、style、user 不向该模型转发；negative_prompt 不属于公开字段，负向要求应写入 prompt。其他选项仅在 /v1/models 的能力声明支持时使用。');
  if (caps.imageInput) parts.push('### 参考图示例', curl('/v1/images/generations', { ...body, image: 'https://customer.example.com/reference.jpg' }, { idempotency: true }));
  parts.push('### 返回结果', json({ created: 1792108800, model: id, data: [modeltop ? { b64_json: 'BASE64_IMAGE_DATA' } : { url: 'https://media.example.com/generated/image.png' }] }),
    'URL 输出直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；usage 由平台本地规则生成，不直接透传供应商 usage。',
    '完整可选字段见[图片参数速查](images.md#请求字段速查)。断线后使用同一 Key、同一幂等键及原始请求恢复，不要换键重发。');
  return parts.join('\n\n');
}

function vegaGuide({ id }) {
  const path = '/api/v3/contents/generations/tasks';
  const body = { model: id, content: [{ type: 'text', text: '晨光下的海面，镜头缓慢推进' }], duration: 5,
    ratio: '16:9' };
  return [
    '### 接口', inline('POST ' + path) + '\n\n' + inline('GET ' + path + '/{taskId}'),
    '由腾讯云 TokenHub 异步生成，不支持取消。仅使用星辰平台业务 Key；TokenHub API Key 由后台渠道加密保管。',
    '### 请求参数', table([modelField(id),
      [inline('content'), '是', '必须包含text；图片/视频/音频使用TokenHub定义的type、role和HTTP(S) URL'],
      [inline('duration'), '否', '4～15秒整数，默认5秒'],
      [inline('resolution'), '否', '768P、1080P、2K或4K'],
      [inline('ratio'), '否', '21:9、16:9、4:3、1:1、3:4、9:16或adaptive'],
      [inline('return_last_frame'), '否', '布尔值；为true时查询结果可能包含content.last_frame_url'],
    ]),
    '### 创建示例', curl(path, body, { idempotency: true }),
    '### 素材限制',
    '图片role为first_frame、last_frame或reference_image；视频为reference_video；音频为reference_audio。首帧和尾帧各最多一张。只接受HTTP(S) URL，不接受Data URL、VOD asset://或素材组ID。仅接受TokenHub官方文档列出的字段；generate_audio、seed、watermark等字段会被拒绝。',
    '### 创建响应', json({ id: 'vid_example' }),
    '### 查询结果', fence('bash', 'curl "$BASE_URL' + path + '/$TASK_ID" -H "Authorization: Bearer $API_KEY"'),
    '使用创建任务的同一枚业务Key轮询；queued/running为未完成，succeeded/failed为终态。供应商错误不会自动切换渠道或重复提交。',
    '### 成功结果示例', json({ id: 'vid_example', model: id, status: 'succeeded',
      content: { video_url: 'https://media.example.com/generated/video.mp4', last_frame_url: 'https://media.example.com/generated/frame.png' },
      usage: { input_tokens: 12, output_video_seconds: 5 } }),
    '视频输出时长由平台本地读取成功媒体后测量；无法安全读取时任务仍成功，但 usage 标为 pending 并待核算。客户收到供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定；媒体不会自动保存到 TOS。',
  ].join('\n\n');
}
function videoGuide(model) {
  const { id, capabilities: caps } = model;
  if (id.startsWith('vega-')) return vegaGuide(model);
  if (model.provider === 'maxmodel') return [
    '### 接口', inline('POST /api/v3/contents/generations/tasks') + '\n\n' + inline('GET /api/v3/contents/generations/tasks/{taskId}'),
    'MaxModel 视频目录当前仅接入文生视频；创建请求只接受文本提示词，不支持上游取消。',
    '### 创建示例', curl('/api/v3/contents/generations/tasks', { model: id, content: [{ type: 'text', text: '晨光下的海面，镜头缓慢推进' }] }, { idempotency: true }),
    '### 请求参数', table([modelField(id), [inline('prompt'), '是', '视频生成的文本提示词']]),
    '### 查询任务', fence('bash', 'curl "$BASE_URL/api/v3/contents/generations/tasks/$TASK_ID" \\\n  -H "Authorization: Bearer $API_KEY"'),
    '使用创建任务的同一枚业务 Key 轮询；任务状态和视频 URL 按 MaxModel 返回字段归一化。供应商没有返回的 usage 保持未知。',
    '### 成功结果', json({ id: 'vid_example', model: id, status: 'succeeded',
      content: { video_url: 'https://media.example.com/generated/video.mp4' } }),
    '### 取消限制', 'MaxModel 文档未定义视频取消接口；平台不会尝试未确认的上游路径。',
  ].join('\n\n');
  const seedance = id.includes('seedance');
  const domesticArk = (model.provider ?? model.defaultProvider) === 'volcengine_ark';
  let audioOption = id.startsWith('minimax') ? '不支持该字段' : '按模型能力决定是否接受，示例中省略';
  if (domesticArk) {
    audioOption = caps.generateAudio
      ? '布尔值，false 生成无声视频，true 生成有声视频，省略时默认有声'
      : '不支持该字段，请省略';
  }
  const identity = domesticArk ? { safety_identifier: 'userid-7f2a94bc51e8' } : {};
  const overseas = id.startsWith('dreamina');
  const cancellable = caps.cancelSupported !== false && seedance;
  const path = '/api/v3/contents/generations/tasks';
  const body = { model: id, ...identity, content: [{ type: 'text', text: '晨光下的海面，镜头缓慢推进' }],
    duration: seedance ? 4 : id.startsWith('wan') ? 8 : 6,
    resolution: seedance ? caps.resolutions[0] : id.startsWith('wan') ? '1080P' : '768P', ratio: '16:9' };
  const parts = ['### 接口', [inline('POST ' + path), inline('GET ' + path + '/{taskId}'), ...(cancellable ? [inline('DELETE ' + path + '/{taskId}')] : [])].join('\n\n'),
    '创建为异步操作。' + (cancellable ? '支持取消；排队任务可取消，运行中任务可能被拒绝。' : '当前模型渠道不支持取消任务；调用 DELETE 会返回 422 video_cancel_unsupported。'),
    '### 创建示例', curl(path, body, { idempotency: true }),
    '### 请求参数', table([modelField(id),
      [inline('content'), '是', '内容数组，包含文本及模型支持的参考素材'],
      ...(domesticArk ? [[inline('safety_identifier'), '新建企业项目默认必填', '个人工作台默认自动补齐，始终按个人账号识别。已有项目沿用原设置，以 GET /api/auth/me 返回的 arkVideoSafetyRequired 为准。企业服务端传入当前账号的固定脱敏 ID（1～64 位）时，用户标识优先于出口 IP。必填项目配置了 IP 白名单也要传。详见[视频用户标识](videos.md#视频用户标识)']] : []),
      [inline('duration'), '否', seedance ? caps.durationMin + '～' + caps.durationMax + ' 秒' + (caps.smartDuration ? '；支持 -1 智能时长' : '') : '模型支持的时长，按当前能力和返回校验结果设置'],
      [inline('resolution'), '否', seedance ? caps.resolutions.join('、') : id.startsWith('wan') ? '当前默认 1080P' : '当前默认 768P'],
      [inline('ratio'), '否', '画幅比例，例如 16:9；不使用 aspect_ratio'],
      [inline('generate_audio'), '否', audioOption],
      [inline('watermark'), '否', '布尔值，按模型能力决定是否支持'],
      ...(caps.draft ? [[inline('draft'), '否', '布尔值；true 开启样片，必须明确指定 resolution=480p；成片须省略或为 false']] : []),
      ...(overseas && caps.seed ? [[inline('seed'), '否', '随机种子；当前渠道接受，具体范围由服务端校验']] : []),
      ...(caps.returnLastFrame ? [[inline('return_last_frame'), '否', '传 true 请求返回末帧，结果从 content.last_frame_url 读取']] : []),
      ...(caps.omniReferenceTaskTypes ? [[inline('omni_reference_task_type'), '否', caps.omniReferenceTaskTypes.join('、')]] : []),
      ...(overseas ? [[inline('service_tier'), '否', '仅 default'], [inline('execution_expires_after'), '否', '3600～259200 的整数秒'], [inline('task_type'), '否', 't2v 或 i2v']] : []),
      ...(caps.outputFormats ? [[inline('output_format'), '否', caps.outputFormats.join('、')]] : []),
    ]), '### 模型与素材限制'];
  if (seedance) parts.push('ratio 仅允许 16:9、4:3、1:1、3:4、9:16、21:9、adaptive。请用整数 duration 指定时长，当前型号不支持 frames。execution_expires_after 为 3600～259200 的整数秒。其他可选参数见[视频参数](videos.md#参数与轮询注意事项)。');
  if (caps.omniReferenceTaskTypes) parts.push(
    '最多参考 ' + caps.maxImages + ' 张图片、' + caps.maxVideos + ' 个视频、' + caps.maxAudios + ' 段音频。参考视频和音频每段至少 ' + caps.referenceClipMinSeconds + ' 秒，各类分别合计最多 ' + caps.referenceTotalMaxSeconds + ' 秒。',
    '首末帧与参考素材不能混用。首帧、首尾帧、编辑和延长使用自适应比例。编辑还需智能时长，目标视频至少 ' + caps.editSourceMinSeconds + ' 秒。',
    '默认 720p，省略时长时由模型决定，最长 30 秒。不支持 Draft、seed、camera_fixed、task_type 和离线推理。详见[参考模式与参数限制](videos.md#seedance-26-与-25-flash)。');
  else if (overseas) parts.push(
    '图片最多 ' + caps.maxImages + ' 张，视频最多 ' + caps.maxVideos + ' 个，音频最多 ' + caps.maxAudios + ' 段。首末帧不能与全能参考混用；2.0 系列音频需搭配图片或视频。',
    '不接受 seed、camera_fixed、frames、draft 或 service_tier=flex。' + (caps.returnLastFrame ? '支持 return_last_frame。' : '不支持 return_last_frame=true。'),
    '素材 ID 不能保证跨渠道复用，优先使用目标模型可访问的 HTTP(S) URL 或允许的 Data URL。');
  else if (id.startsWith('wan')) parts.push('最多一张 HTTP(S) 首帧图片，role 必须为 first_frame。只支持 duration、resolution、ratio、generate_audio、watermark，不支持 seed 等额外参数。');
  else if (id.startsWith('minimax')) parts.push('只接受 HTTP(S) 图片，内容总计不超过 20 项。支持 duration、resolution、ratio、seed、watermark，不支持 generate_audio 与取消任务。');
  else parts.push('参考图片、视频、音频及特殊参数须符合该模型 /v1/models 的能力。图片角色为 first_frame、last_frame 或 reference_image，视频使用 reference_video，音频使用 reference_audio。');
  if (caps.draft) parts.push(
    '### Draft 样片与高清成片',
    '仅当前国内火山渠道的本型号支持。普通480p生成不等于样片：必须设置draft=true。先创建样片，使用同一枚业务Key查询至succeeded，再引用本站vid_任务ID生成1080p成片。',
    curl(path, {model:id, ...identity, content:[{type:'text',text:'一只纸船缓缓漂过池塘，镜头平稳推进'}], draft:true, resolution:'480p', duration:4}, {idempotency:'seedance-draft-001'}),
    '保存上述返回的id作为样片ID；查询接口与普通视频相同。成功样片查询返回draft=true、draft_expires_at（Unix秒）。7天有效期从created_at开始，包含排队和生成耗时；供应商未确认样片模式时不能升格。',
    '把第一步返回的本站样片ID保存为DRAFT_TASK_ID环境变量（Shell中执行export DRAFT_TASK_ID="vid_实际样片ID"），再创建成片：',
    curl(path, {model:id, ...identity, content:[{type:'draft_task',draft_task:{id:'$DRAFT_TASK_ID'}}], resolution:'1080p'}, {idempotency:'seedance-final-001'}),
    '两步必须使用不同Idempotency-Key；同一步请求重放保持相同键和完全相同的请求体。成片返回新的任务ID，查询返回draft=false及draft_task_id，后者仍是本站样片ID，不是上游ID。',
    '样片和成片均须按项目要求传入同一抽卡师的 safety_identifier。成片 content 只能包含一个 draft_task。禁止重复提供文本、图片/视频/音频、duration、ratio、seed、generate_audio、frames、camera_fixed 或 task_type。draft 须省略或为 false。可重新指定 watermark、return_last_frame、output_format（mp4/mov）、service_tier 和 execution_expires_after，不能假定它们继承样片。本站不开放 callback_url 和 priority。',
    '仅能引用当前项目和业务Key下成功且未过期的样片。更换渠道或真实模型后须恢复原绑定或重做样片，渠道禁用时不能新建成片；沿用样片原凭证版本，原凭证已失效时需核对供应商，不自动换渠道重提。',
    '样片与成片分别按平台本地测得的实际输出视频秒数计入客户用量，并按对应分辨率价目结算；成片是否包含输入视频沿用样片最初的参考素材，Draft 本身不另算参考视频。供应商 Token 与费用仅作诊断，不影响客户账单。完整可复制的分步curl见[样片流程](videos.md#seedance-25-draft样片转成片)。');
  parts.push('### 创建响应', json({ id: 'vid_example' }),
    '### 查询结果', fence('bash', 'curl "$BASE_URL' + path + '/$TASK_ID" \\\n  -H "Authorization: Bearer $API_KEY"'),
    '必须使用创建任务的同一枚业务 Key，每 5～10 秒查询一次。queued / running 未完成，succeeded / failed / cancelled 为终态。',
    '### 成功结果示例', json({ id: 'vid_example', model: id, status: 'succeeded', resolution: body.resolution, ratio: '16:9', duration: body.duration, content: { video_url: 'https://media.example.com/generated/video.mp4' }, usage: { output_video_seconds: body.duration } }),
    'usage 由平台本地规则生成，并用于销售账单；计价指标和维度以 /v1/pricing 为准。媒体 URL 有效期由供应商决定，成功后请及时下载。无法安全测量的媒体会保留成功结果并待核算。resolution、ratio、duration 等维度仅在响应中提供时出现，尤其 Wan 不保证返回全部维度。');
  if (cancellable) parts.push('### 取消任务', fence('bash', 'curl -X DELETE "$BASE_URL' + path + '/$TASK_ID" \\\n  -H "Authorization: Bearer $API_KEY"'),
    '仅在项目绑定渠道支持取消时执行。成功返回 204，无响应体。');
  parts.push('公共可选参数及渠道限制见[视频参考](videos.md#渠道与模型参数)。');
  return parts.join('\n\n');
}

function embeddingGuide(model) {
  const id = model.id;
  return [
    '### 接口', inline('POST /v1/embeddings'),
    '### 请求示例', curl('/v1/embeddings', { model: id, input: '星辰平台模型目录' }),
    '### 请求参数', table([modelField(id), [inline('input'), '是', '待向量化的文本字符串或文本数组'],
      [inline('encoding_format'), '否', 'float 或 base64；默认 float'],
      [inline('dimensions'), '否', '仅当当前渠道模型支持时设置向量维度'],
    ]),
    '### 返回结果', json({ object: 'list', model: id, data: [{ object: 'embedding', index: 0, embedding: [0.01, -0.02] }],
      usage: { prompt_tokens: 4, total_tokens: 4 } }),
    '成功用量由平台按固定规则计算；未知供应商用量保持未知，不代表零用量或免费。',
  ].join('\n\n');
}

function maxmodelAudioGuide(model) {
  const id = model.id;
  if (model.capabilities.speech) return [
    '### 接口', inline('POST /v1/audio/speech'),
    '### 请求示例', curl('/v1/audio/speech', { model: id, input: '你好，欢迎使用星辰平台。', voice: 'alloy', response_format: 'mp3' }),
    '### 请求参数', table([modelField(id), [inline('input'), '是', '待合成文本'], [inline('voice'), '是', '供应商支持的音色 ID'],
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
    '### 请求参数', table([modelField(id), [inline('prompt'), '是', '音频生成描述'], [inline('duration'), '否', '按模型能力支持的时长设置'],
      [inline('format'), '否', '供应商支持的输出格式']]),
    '成功用量只记录平台能够确认的真实媒体时长；未知 usage 保持未知。',
  ].join('\n\n');
}

export function modelGuide(model, refs) {
  let body;
  if (model.modality === 'text') body = textGuide(model);
  else if (model.modality === 'image') body = imageGuide(model);
  else if (model.modality === 'video') body = videoGuide(model);
  else if (model.modality === 'embedding') body = embeddingGuide(model);
  else if (model.provider === 'maxmodel') body = maxmodelAudioGuide(model);
  else {
    const heading = model.capabilities.speech ? '## 语音合成' : model.capabilities.transcriptions ? '## 创建录音识别任务' : '## 音频生成';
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
    '## ' + inline(model.id), model.summary,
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
