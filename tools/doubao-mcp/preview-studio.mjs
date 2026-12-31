/** Generate an offline, credential-free instance of the same sandbox UI used in MCP. */
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

export function studioHTML(page = "create") {
  const asset = (name) => readFileSync(new URL("../../backend/app/mcp/studio/" + name, import.meta.url));
  const file = (name) => asset(name).toString("utf8").replace(/\r\n?/g, "\n");
  return file("index.html")
    .replace("{{start}}", page)
    .replace("{{style}}", () => file("studio.css"))
    .replace("{{artwork}}", () => asset("inspiration.avif").toString("base64"))
    .replace("{{assistant}}", () => file("assistant.js"))
    .replace("{{script}}", () => file("studio.js"));
}

export function mockTools() {
  const video = {
    durationMin: 4,
    durationMax: 12,
    resolutions: ["480p", "720p", "1080p"],
    generateAudio: true,
    image: true,
    video: true,
    audio: true,
    maxImages: 9,
    maxVideos: 3,
    maxAudios: 3,
    maxContent: 13,
  };
  const models = [
    ["video", "Seedance 2.0 Mini", "generate_video", video],
    ["video", "Seedance 2.0 Fast", "generate_video", { ...video, durationMax: 10 }],
    [
      "image",
      "Seedream 4.0",
      "generate_image",
      { imageInput: true, maxInputImages: 4, maxN: 4, sizes: ["2K", "4K"] },
    ],
    ["text", "GLM-5.2", "chat_model", {}],
    ["text", "翻译模型", "chat_model", { translation: true }],
  ].map(([modality, id, generation_tool, capabilities]) => ({
    modality,
    id,
    generation_tool,
    capabilities,
    available: true,
  }));
  const tasks = [
    {
      task_id: "vid_" + "1".repeat(32),
      model: models[0].id,
      operation: "video",
      created_at: Math.floor(Date.now() / 1000) - 60,
      status: "running",
      progress_percent: 60,
    },
  ];
  const past = {
    model: models[2].id,
    task_id: "img_" + "a".repeat(32),
    operation: "image",
    status: "succeeded",
    created_at: Math.floor(Date.now() / 1000) - 3600,
    result_urls: ["https://example.invalid/cover.jpg", "https://example.invalid/still.jpg"],
  };
  const uploads = [
    {
      url: "https://example.invalid/upload.jpg",
      size: 812000,
      created: "2026-01-15 10:20:30",
      suffix: "DEMO01",
    },
  ];
  const assistant = {
    revision: 0, preference: "", history: [], summary: "", shared: false,
    standard: models[3].id, models: [models[3].id], pass_remaining: 0,
    allowance: { today: 0, remaining: 60, sponsored_today: 0, successful: 0, free_left: 2, tokens: null },
  };
  let count = 1,
    transfer;
  return function call(name, args) {
    switch (name) {
      case "studio_assistant": {
        const a = assistant;
        let suggestion;
        if (args.action === "ask") {
          if (!args.sponsored && !args.confirm_quote && !args.use_pass)
            return { status: "awaiting_confirmation", quote_id: "preview", model: a.standard, max_tokens: 1536,
              allow_pass: true, prices: [{ metric: "input_tokens", unit_size: 1000, effective_price_yuan: "0.002" }] };
          const view = args.workspace;
          const seconds = args.message.match(/(\d+)\s*秒/);
          const original = view.prompt || a.history.at(-1)?.user || args.message;
          const prompt = original + "。清晨的侧逆光，镜头从局部细节缓缓推进，背景柔和虚化。";
          const parameters = view.model?.includes("Seedance") ? { duration: Number(seconds?.[1] || 5) } : {};
          suggestion = /账单|用量/.test(args.message) ? { page: "billing" }
            : /任务/.test(args.message) ? { page: "tasks" }
            : { page: "create", model: view.model, prompt, parameters, quote: /报价|价格|多少钱/.test(args.message) };
          const answer = suggestion.page === "create" ? "我准备了一版柔和的晨光镜头，保留了原有创意。可以先应用到左侧查看效果。"
            : "可以打开对应页面核对记录。";
          a.history.push({ user: args.message, answer, model: a.standard, sponsored: args.sponsored });
          a.summary = "创作目标 · " + original + "。已讨论晨光镜头，下一步核对参数，尚未确认生成。";
          if (args.sponsored) { a.allowance.free_left--; a.allowance.sponsored_today++; }
          if (args.start_pass) a.pass_remaining = 4;
          if (args.use_pass) a.pass_remaining--;
          a.allowance.today++;
          a.allowance.successful++;
          a.allowance.remaining--;
        }
        if (args.action === "preference") a.preference = args.text;
        if (args.action === "share") a.shared = true;
        if (args.action === "revoke") a.shared = false;
        if (args.action === "stop") a.pass_remaining = 0;
        if (args.action === "clear") Object.assign(a, { history: [], summary: "", pass_remaining: 0, shared: false });
        if (args.action !== "read") a.revision++;
        return JSON.parse(JSON.stringify({ ...a, suggestion }));
      }
      case "get_account_status":
        return {
          account_type: "enterprise",
          connection_suffix: "DEMO",
          workspace_url: "https://example.invalid/workspace/",
          generation: { authorized: true, unavailable: {} },
          tools: [
            "studio_assistant",
            "upload_reference",
            "list_reference_uploads",
            "list_tasks",
            "get_task",
            "cancel_task",
            "get_usage",
            "export_bill",
            "generate_video",
            "chat_model",
            "generate_image",
          ],
        };
      case "list_models":
        return { items: models };
      case "generate_video":
      case "generate_image":
      case "chat_model": {
        if (!args.confirm_quote)
          return {
            model: args.model,
            status: "awaiting_confirmation",
            quote_id: "demo",
            expires_in: 300,
            estimated_cost_yuan:
              name === "chat_model"
                ? null
                : name === "generate_image"
                  ? (args.n * 0.15).toFixed(2)
                  : (args.duration * (args.model === models[0].id ? 0.24 : 0.38)).toFixed(2),
            prices:
              name === "chat_model"
                ? [{ metric: "input_token", unit_size: 1000, effective_price_yuan: "0.001000" }]
                : [],
          };
        if (name === "chat_model")
          return { status: "succeeded", model: args.model, content: "演示完成，未请求真实模型。" };
        const operation = name === "generate_video" ? "video" : "image";
        const task = {
          task_id: (operation === "video" ? "vid_" : "img_") + String(++count).padStart(32, "0"),
          operation,
          model: args.model,
          status: "queued",
          created_at: Math.floor(Date.now() / 1000),
          progress_percent: 0,
        };
        tasks.unshift(task);
        return task;
      }
      case "upload_reference": {
        if (args.abort) {
          transfer = null;
          return { aborted: true };
        }
        if (!args.transfer) {
          transfer = { size: args.size, type: args.content_type.split("/")[0], id: String(++count) };
          return { transfer: transfer.id, chunk_bytes: 147456, offset: 0 };
        }
        const offset =
          args.offset +
          (args.data.length * 3) / 4 -
          (args.data.endsWith("==") ? 2 : args.data.endsWith("=") ? 1 : 0);
        if (offset < transfer.size) return { offset };
        const url = "https://example.invalid/ref-" + transfer.id;
        if (transfer.type === "image")
          uploads.unshift({ url, size: transfer.size, created: "刚刚上传", suffix: transfer.id });
        return {
          url,
          size: transfer.size,
          asset_type: { image: "Image", audio: "Audio", video: "Video" }[transfer.type],
        };
      }
      case "list_reference_uploads":
        return { items: uploads };
      case "list_tasks":
        if (args.completed_images)
          return { items: [...tasks.filter((t) => t.operation === "image" && t.status === "succeeded"), past] };
        return {
          items: tasks.slice(args.offset, args.offset + args.limit),
          next_offset: tasks.length > args.offset + args.limit ? args.offset + args.limit : null,
        };
      case "cancel_task":
      case "get_task": {
        if (args.task_id === past.task_id) return past;
        const task = tasks.find((t) => t.task_id === args.task_id);
        if (name === "cancel_task") task.status = "cancelled";
        else if (task.status !== "cancelled") {
          task.progress_percent = Math.min(100, task.progress_percent + 40);
          task.status = task.progress_percent === 100 ? "succeeded" : "running";
          if (task.status === "succeeded" && task.operation === "image")
            task.result_urls = ["https://example.invalid/" + task.task_id];
          if (task.status === "succeeded") task.content = "这是本地演示，未生成真实文件。";
        }
        return task;
      }
      case "get_usage": {
        const today = new Date(Date.now() + 28800000).toISOString().slice(0, 10);
        const monthly = args.period.includes("-");
        const start = monthly
          ? args.period + "-01"
          : new Date(Date.parse(today) - { today: 0, "7d": 6, "30d": 29 }[args.period] * 86400000)
              .toISOString()
              .slice(0, 10);
        const rows = [
          [0, { videoSeconds: 5 }, "1.20"],
          [1, { videoSeconds: 10 }, "3.80"],
          [2, { images: 2 }, "0.30"],
          [3, { tokens: 1000 }, "0.01"],
        ].filter(([i]) => !args.model || models[i].id === args.model);
        const total = rows.reduce((s, r) => s + Number(r[2]), 0).toFixed(2);
        const end = monthly
          ? new Date(Date.UTC(+args.period.slice(0, 4), +args.period.slice(5), 0)).toISOString().slice(0, 10)
          : today;
        const date = (i) =>
          new Date(Math.min(Date.parse(end), Date.parse(start) + i * 86400000)).toISOString().slice(0, 10);
        const daily = new Map();
        const calls = [1, 2, 1, 5];
        const records = rows
          .flatMap(([i, usage, price]) =>
            Array.from({ length: calls[i] }, (_, index) => ({
              model: models[i].id,
              createdAt: date(i) + " 10:2" + i + ":0" + index,
              requestId: "demo-" + i + "-" + index,
              status: "succeeded",
              usage: Object.fromEntries(Object.entries(usage).map(([k, v]) => [k, v / calls[i]])),
              billedYuan: (Number(price) / calls[i]).toFixed(6),
            })),
          )
          .reverse();
        for (const [i, usage, price] of rows) {
          const day = date(i);
          const row = daily.get(day) || { day, records: 0, pending: 0, amountYuan: "0.00", usage: {} };
          row.records += calls[i];
          Object.assign(row.usage, usage);
          row.amountYuan = (Number(row.amountYuan) + Number(price)).toFixed(2);
          daily.set(day, row);
        }
        const groups =
          args.group_by === "day"
            ? [...daily.values()]
            : rows.map(([i, , amountYuan]) => ({
                model: models[i].id,
                records: calls[i],
                pending: 0,
                amountYuan,
              }));
        return {
          group_by: args.group_by,
          interval_hours: 24,
          series: Array.from({ length: 4 }, (_, i) => {
            const d = daily.get(date(i));
            return !d || (i > 0 && date(i) === date(i - 1))
              ? { requests: 0 }
              : { requests: d.records, calls: d.records, ...d.usage };
          }),
          start_date: start,
          end_date: end,
          billing_status: "estimated",
          total_cost_yuan: total,
          succeeded: records.length,
          request_count: records.length,
          unknown: 0,
          failed: 0,
          models:
            args.group_by === "model"
              ? rows.map(([i, usage]) => ({
                  model: models[i].id,
                  requests: calls[i],
                  calls: calls[i],
                  ...usage,
                }))
              : undefined,
          records,
          billing: [{ month: start.slice(0, 7), state: "预估", totalYuan: total, groups }],
        };
      }
      case "export_bill":
        return {
          download: {
            url: "https://example.invalid/workspace/#demo",
            expires_at: new Date(Date.now() + 600000).toISOString(),
            file_name: "demo-" + args.month + ".csv",
          },
        };
      default:
        throw new Error("Unsupported fixture");
    }
  };
}

export function preview(page = "create") {
  const src = studioHTML(page)
    .replaceAll("&", "&amp;")
    .replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
  return `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>星辰工作台 · 本地预览</title>
<style>body{background:#f3f5f9;font:14px system-ui;color:#4c596f;margin:clamp(8px,3vw,42px) auto;max-width:950px}p{padding:0 16px}iframe{border:0;border-radius:18px;width:100%;background:white;min-height:280px}</style>
<p id="status">本地预览 · 模拟数据 · 不联网、不计费，请勿输入真实凭证</p>
<script>
const mock = (${mockTools.toString()})();
window.addEventListener("message", event => {
  const frame = document.querySelector("iframe");
  if (!frame || event.source !== frame.contentWindow) return;
  const {method,id,params} = event.data;
  let result;
  if (method === "ui/initialize") result = {protocolVersion:"2026-01-26",hostCapabilities:{serverTools:{},openLinks:{}},hostContext:{theme:"light"}};
  if (method === "ui/notifications/size-changed") frame.style.height = params.height + "px";
  if (method === "tools/call") result = {structuredContent:mock(params.name,params.arguments)};
  if (method === "ui/open-link") {
    document.getElementById("status").textContent = "本地预览 · 正式版将在星辰工作台登录并确认下载。演示没有访问外部链接。";
    result = {};
  }
  if (result) event.source.postMessage({jsonrpc:"2.0",id,result},"*");
});
</script>
<iframe title="星辰工作台" sandbox="allow-scripts" srcdoc="${src}"></iframe></html>`;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  if (!process.argv[2]) throw new Error("Provide the output HTML path");
  writeFileSync(process.argv[2], preview(process.argv[3] === "billing" ? "billing" : "create"), { flag: "wx" });
}
