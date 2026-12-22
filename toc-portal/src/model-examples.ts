import type { TocModel } from "./api";

export const endpoints = {
  chat: { title: "Chat", path: "/v1/chat/completions" },
  responses: { title: "Responses", path: "/v1/responses" },
  image: { title: "图片生成", path: "/v1/images/generations" },
  video: { title: "视频任务", path: "/api/v3/contents/generations/tasks" },
  models: { title: "查询可用模型", path: "/v1/models" },
};
export type Endpoint = keyof typeof endpoints;
export const languages = ["Python", "cURL", "PowerShell"] as const;
export type Language = typeof languages[number];

export function supportsVideoIdentifier(model?: TocModel) {
  return model?.modality === "video" && /^doubao-seedance-(?:2\.6|2\.5(?:-flash)?|2\.0(?:-fast|-mini)?|1\.0-pro(?:-fast)?)$/.test(model.id);
}

export function exampleEndpoints(model?: TocModel): Endpoint[] {
  const modes: Endpoint[] = [];
  if (model && (model.prices.length || model.projectAccess)) {
    const { capabilities: caps, modality, requestLimits } = model;
    if (modality === "text" && caps.chat) modes.push("chat");
    if (modality === "text" && caps.responses) modes.push("responses");
    if (modality === "image" && (caps.generations || caps.imageGeneration)) modes.push("image");
    if (modality === "video" && (caps.videoGeneration || caps.asyncTasks) &&
      requestLimits?.minDurationSeconds && requestLimits.supportedResolutions?.length) modes.push("video");
  }
  return [...modes, "models"];
}

function bodyFor(model: TocModel, mode: Endpoint, includeIdentifier: boolean) {
  const id = model.id;
  switch (mode) {
    case "chat":
      return { model: id, messages: [{ role: "user", content: "你好" }] };
    case "responses":
      if (id === "doubao-seed-translation") {
        return {
          model: id,
          input: [{
            role: "user",
            content: [{ type: "input_text", text: "你好", translation_options: { target_language: "en" } }],
          }],
        };
      }
      return { model: id, input: "你好" };
    case "image":
      return { model: id, prompt: "一座雪山，日出时分", n: 1 };
    case "video":
      return {
        model: id,
        ...(includeIdentifier && supportsVideoIdentifier(model) ? { safety_identifier: "<MASKED_USER_ID>" } : {}),
        duration: model.requestLimits?.minDurationSeconds,
        resolution: model.requestLimits?.supportedResolutions?.[0],
        content: [{ type: "text", text: "晨光照亮雪山，镜头缓缓推进" }],
      };
    case "models":
      return null;
  }
}

// POSIX shell single quote escaping for arbitrary catalog IDs.
function quote(value: string) {
  return "'" + value.replaceAll("'", "'\"'\"'") + "'";
}

export function requestExample(origin: string, model: TocModel | undefined, mode: Endpoint, language: Language, includeIdentifier = false) {
  const url = origin + endpoints[mode].path;
  const body = model ? bodyFor(model, mode, includeIdentifier) : null;
  const media = mode === "image" || mode === "video";
  if (language === "PowerShell") {
    const lines = ["$headers = @{", "  Authorization = 'Bearer <YOUR_API_KEY>'", "}"];
    if (media) lines.push(
      "$requestId = [guid]::NewGuid().ToString()",
      "$headers['Idempotency-Key'] = $requestId",
      'Write-Host "Idempotency-Key: $requestId"',
    );
    if (body) lines.push("$body = @'", JSON.stringify(body, null, 2), "'@");
    const uri = url.replace(/['‘’‚‛]/g, (char) => "'" + char);
    lines.push(`Invoke-RestMethod -Uri '${uri}' -Headers $headers` + (body
      ? " -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))"
      : " -Method Get") + " | ConvertTo-Json -Depth 32");
    return lines.join("\n");
  }
  if (language === "cURL") {
    const lines = [
      `curl ${body ? "-X POST " : ""}${quote(url)}`,
      `-H 'Authorization: Bearer <YOUR_API_KEY>'`,
    ];
    if (body) {
      lines.push("-H 'Content-Type: application/json'");
      if (media) lines.push('-H "Idempotency-Key: ${REQUEST_ID:?}"');
      lines.push(`-d ${quote(JSON.stringify(body, null, 2))}`);
    }
    const setup = media ? 'REQUEST_ID=$(openssl rand -hex 16) &&\necho "Idempotency-Key: $REQUEST_ID" &&\n' : "";
    return setup + lines.join(" \\\n  ");
  }

  if (mode === "video") {
    const guidance = supportsVideoIdentifier(model) ? `
if response.status_code in (422, 429):
    try:
        error = response.json().get("error", {})
    except (ValueError, AttributeError):
        error = {}
    if isinstance(error, dict):
        code = error.get("code")
        if response.status_code == 422 and code in ("safety_identifier_required", "safety_identifier_invalid"):
            raise ValueError("请在请求体顶层补充或核对 safety_identifier，使用当前用户的固定脱敏 ID。未获得时请联系平台管理员。")
        if response.status_code == 429 and code == "safety_identifier_rate_limited":
            raise RuntimeError("请暂停提交，保留原脱敏 ID，稍后再试。")` : "";
    return `import requests
from uuid import uuid4

request_id = str(uuid4())
print("Idempotency-Key:", request_id, flush=True)
response = requests.post(
    ${JSON.stringify(url)},
    headers={
        "Authorization": "Bearer <YOUR_API_KEY>",
        "Idempotency-Key": request_id,
    },
    json=${JSON.stringify(body, null, 4).replaceAll("\n", "\n    ")},
    timeout=60,
)${guidance}
response.raise_for_status()
print(response.json())`;
  }
  const prefix = `${media ? "from uuid import uuid4\n" : ""}from openai import OpenAI

client = OpenAI(
    base_url=${JSON.stringify(origin + "/v1")},
    api_key="<YOUR_API_KEY>",
)

`;
  if (!body || mode === "models") return prefix + "for model in client.models.list():\n    print(model.id)";
  const [method, output] = {
    chat: ["chat.completions.create", "response.choices[0].message.content"],
    responses: ["responses.create", "response.output_text"],
    image: ["images.generate", "response.data[0]"],
  }[mode];
  const args = Object.entries(body).map(([key, value]) => `    ${key}=${JSON.stringify(value)},`);
  if (media) args.push('    extra_headers={"Idempotency-Key": request_id},');
  return prefix + `${media ? 'request_id = str(uuid4())\nprint("Idempotency-Key:", request_id, flush=True)\n' : ""}response = client.${method}(
${args.join("\n")}
)
print(${output})`;
}
