// Generate examples only; the reader never executes requests or accepts API keys.
const videoIdentifierHints = {
  safety_identifier_required: '请在请求体顶层补充 safety_identifier，填入当前抽卡师的固定脱敏 ID。未获得时请联系平台管理员。',
  safety_identifier_invalid: '请核对 safety_identifier，使用平台分配的 1～64 位脱敏 ID，不要填写个人信息或密钥。',
  safety_identifier_rate_limited: '当前用户已被限流，请暂停提交，保留原脱敏 ID，稍后再试。',
};

export function curlSamples(text) {
  const shell = { language: 'shell', label: 'Shell', text };
  if (!text.trimStart().startsWith('curl') || text.includes('-F ') || text.match(/\bcurl\b/g)?.length !== 1) return [shell];
  const endpoint = text.match(/["']\$BASE_URL([^"']+)["']/)?.[1];
  if (!endpoint) return [shell];
  const raw = text.match(/-d '([\s\S]+)'/)?.[1]
    ?? text.match(/-d "([\s\S]+)"/)?.[1]?.replaceAll('\\"', '"');
  let payload;
  if (raw) { try { payload = JSON.parse(raw); } catch { return [shell]; } }
  const method = text.match(/-X (\w+)/)?.[1] || (payload ? 'POST' : 'GET');
  const headers = Object.fromEntries([...text.matchAll(/-H "([^:]+): ([^"]+)"/g)].map(m => [m[1], m[2]]));
  const output = text.match(/--output ([\w.-]+)/)?.[1];
  const stream = text.includes('stream": true');
  const jsHeaders = { ...headers, Authorization: 'Bearer REPLACE_API_KEY' };
  const draftReference = payload?.content?.[0]?.draft_task?.id === '$DRAFT_TASK_ID';
  const arkVideo = endpoint === '/api/v3/contents/generations/tasks' && method === 'POST' && !!payload?.safety_identifier;
  const hints = JSON.stringify(videoIdentifierHints, null, 2).replaceAll('\n', '\n  ');
  const js = [
    'const apiKey = process.env.API_KEY; // 仅在服务器保存',
    'const endpoint = ' + JSON.stringify(endpoint) + '.replace("$TASK_ID", process.env.TASK_ID ?? "task_id")' + (endpoint.includes('$DRAFT_TASK_ID') ? '.replace("$DRAFT_TASK_ID", process.env.DRAFT_TASK_ID ?? "vid_设置样片ID")' : '') + ';',
    'const headers = ' + JSON.stringify(jsHeaders, null, 2) + ';',
    'headers.Authorization = "Bearer " + apiKey;',
    ...(payload ? ['const body = ' + JSON.stringify(payload, null, 2) + ';'] : []),
    ...(draftReference ? ['if (!process.env.DRAFT_TASK_ID) throw new Error("请先设置DRAFT_TASK_ID为成功样片的本站ID");', 'body.content[0].draft_task.id = process.env.DRAFT_TASK_ID;'] : []),
    'const response = await fetch("https://api.richbest.cn" + endpoint, {',
    '  method: ' + JSON.stringify(method) + ', headers,',
    ...(payload ? ['  body: JSON.stringify(body),'] : []),
    '});',
    ...(arkVideo ? [
      'if (!response.ok) {',
      '  const error = (await response.json().catch(() => null))?.error;',
      '  const hints = ' + hints + ';',
      '  // 在客户端显示提示，等用户核对后手动提交。',
      '  throw new Error(hints[error?.code] || error?.message || "请先核对任务状态，避免重复提交。");',
      '}',
    ] : ['if (!response.ok) throw new Error(`${response.status}: ${await response.text()}`);']),
    ...(stream ? ['// 原始 SSE 数据；生产代码须解析事件并处理正常结束/错误。', 'for await (const chunk of response.body) process.stdout.write(chunk);'] :
      output ? ['const { writeFile } = await import("node:fs/promises");', 'await writeFile(' + JSON.stringify(output) + ', Buffer.from(await response.arrayBuffer()));'] :
        method === 'DELETE' ? ['console.log(response.status); // 204 时不要解析 JSON'] : ['console.log(await response.json());']),
  ].join('\n');
  const pythonHeaders = { ...headers, Authorization: 'Bearer REPLACE_API_KEY' };
  const python = [
    'import json', 'import os', 'import urllib.request',
    ...(arkVideo ? ['import urllib.error'] : []),
    'endpoint = ' + JSON.stringify(endpoint) + '.replace("$TASK_ID", os.environ.get("TASK_ID", "task_id"))' + (endpoint.includes('$DRAFT_TASK_ID') ? '.replace("$DRAFT_TASK_ID", os.environ["DRAFT_TASK_ID"])' : ''),
    'headers = json.loads(' + JSON.stringify(JSON.stringify(pythonHeaders)) + ')',
    'headers["Authorization"] = "Bearer " + os.environ["API_KEY"]',
    ...(payload ? ['payload = json.loads(' + JSON.stringify(JSON.stringify(payload)) + ')', ...(draftReference ? ['payload["content"][0]["draft_task"]["id"] = os.environ["DRAFT_TASK_ID"]'] : []), 'data = json.dumps(payload, ensure_ascii=False).encode("utf-8")'] : ['data = None']),
    'request = urllib.request.Request(',
    '    "https://api.richbest.cn" + endpoint, data=data, headers=headers, method=' + JSON.stringify(method),
    ')',
    ...(arkVideo ? [
      'try:',
      '    response = urllib.request.urlopen(request, timeout=1900)',
      'except urllib.error.HTTPError as exc:',
      '    try:',
      '        error = json.loads(exc.read()).get("error")',
      '    except (ValueError, AttributeError):',
      '        error = {}',
      '    if not isinstance(error, dict):',
      '        error = {}',
      '    hints = ' + hints.replaceAll('\n  ', '\n    '),
      '    # 在客户端显示提示，等用户核对后手动提交。',
      '    message = hints.get(str(error.get("code"))) or error.get("message")',
      '    raise RuntimeError(message or "请先核对任务状态，避免重复提交。") from None',
      'with response:',
    ] : ['with urllib.request.urlopen(request, timeout=1900) as response:']),
    ...(stream ? ['    # 原始 SSE；生产代码须处理事件与终态，不自动重发。', '    for line in response:', '        print(line.decode("utf-8"), end="", flush=True)'] :
      output ? ['    with open(' + JSON.stringify(output) + ', "wb") as file:', '        file.write(response.read())'] :
        method === 'DELETE' ? ['    print(response.status)  # 204 时无 JSON 响应体'] : ['    print(json.loads(response.read()))']),
  ].join('\n');
  return [shell, { language: 'javascript', label: 'JavaScript', text: js }, { language: 'python', label: 'Python', text: python }];
}
