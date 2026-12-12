import type { TocModel } from "./api";

export const endpoints = {
  chat: { title: "Chat", path: "/v1/chat/completions" },
  responses: { title: "Responses", path: "/v1/responses" },
  image: { title: "图片生成", path: "/v1/images/generations" },
  video: { title: "视频任务", path: "/api/v3/contents/generations/tasks" },
  models: { title: "查询可用模型", path: "/v1/models" },
};
export type Endpoint = keyof typeof endpoints;
export type Language = "Python" | "cURL";

export function exampleEndpoints(model?: TocModel): Endpoint[] {
  const modes: Endpoint[] = [];
  if (model?.prices.length) {
    const { capabilities: caps, modality, requestLimits } = model;
    if (modality === "text" && caps.chat) modes.push("chat");
    if (modality === "text" && caps.responses) modes.push("responses");
    if (modality === "image" && (caps.generations || caps.imageGeneration)) modes.push("image");
    if (modality === "video" && (caps.videoGeneration || caps.asyncTasks) &&
      requestLimits?.minDurationSeconds && requestLimits.supportedResolutions?.length) modes.push("video");
  }
  return [...modes, "models"];
}

function bodyFor(model: TocModel, mode: Endpoint) {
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

export function requestExample(origin: string, model: TocModel | undefined, mode: Endpoint, language: Language) {
  const url = origin + endpoints[mode].path;
  const body = model ? bodyFor(model, mode) : null;
  const media = mode === "image" || mode === "video";
  if (language === "cURL") {
    const lines = [
      `curl ${body ? "-X POST " : ""}${quote(url)}`,
      `-H 'Authorization: Bearer <YOUR_API_KEY>'`,
    ];
    if (body) {
      lines.push("-H 'Content-Type: application/json'");
      if (media) lines.push("-H 'Idempotency-Key: <UNIQUE_REQUEST_ID>'");
      lines.push(`-d ${quote(JSON.stringify(body, null, 2))}`);
    }
    return lines.join(" \\\n  ");
  }

  if (mode === "video") {
    return `import requests
from uuid import uuid4

request_id = str(uuid4())
response = requests.post(
    ${JSON.stringify(url)},
    headers={
        "Authorization": "Bearer <YOUR_API_KEY>",
        "Idempotency-Key": request_id,
    },
    json=${JSON.stringify(body, null, 4).replaceAll("\n", "\n    ")},
    timeout=60,
)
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
  return prefix + `${media ? "request_id = str(uuid4())\n" : ""}response = client.${method}(
${args.join("\n")}
)
print(${output})`;
}
