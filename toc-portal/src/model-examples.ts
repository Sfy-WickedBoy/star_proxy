import type { TocModel } from "./api";

export const endpoints = {
  chat: { title: "Chat", path: "/v1/chat/completions" },
  responses: { title: "Responses", path: "/v1/responses" },
  image: { title: "图片生成", path: "/v1/images/generations" },
  models: { title: "查询可用模型", path: "/v1/models" },
};
export type Endpoint = keyof typeof endpoints;
export const languages = ["Python", "cURL", "PowerShell"] as const;
export type Language = typeof languages[number];

export function exampleEndpoints(model?: TocModel): Endpoint[] {
  const modes: Endpoint[] = [];
  if (model && (model.prices.length || model.projectAccess)) {
    const { capabilities: caps, modality } = model;
    if (modality === "text" && caps.chat) modes.push("chat");
    if (modality === "text" && caps.responses) modes.push("responses");
    if (modality === "image" && (caps.generations || caps.imageGeneration)) modes.push("image");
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
  const params = model ? bodyFor(model, mode) : null;
  const body = params ? { ...params, safety_identifier: "<MASKED_USER_ID>" } : null;
  const media = mode === "image";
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
  const args = Object.entries(body).map(([key, value]) => key === "safety_identifier" ? `    extra_body={"safety_identifier": ${JSON.stringify(value)}},` : `    ${key}=${JSON.stringify(value)},`);
  if (media) args.push('    extra_headers={"Idempotency-Key": request_id},');
  return prefix + `${media ? 'request_id = str(uuid4())\nprint("Idempotency-Key:", request_id, flush=True)\n' : ""}response = client.${method}(
${args.join("\n")}
)
print(${output})`;
}
