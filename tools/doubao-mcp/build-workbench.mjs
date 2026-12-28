/** Produce a self-contained Doubao homepage. Only the host can call the named MCP server. */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { mockTools, studioHTML } from "./preview-studio.mjs";

const config = (file) =>
  JSON.parse(readFileSync(new URL("../doubao-workbench/" + file, import.meta.url), "utf8"));
const directory = "com.doubao/workbench/";
const manifest = directory + "manifest.json";
const entry = "web/home.html";

export function homeHTML() {
  return studioHTML().replace("<body data-start=", "<body data-home data-start=");
}

export function workbenchFiles() {
  const plugin = config("plugin.json");
  const layout = config(manifest);
  plugin.version = "1.1.0";
  layout.reconfig.home = {
    mode: "takeover",
    entrypoint: { type: "global", target: { type: "html", html: { path: entry } } },
    conversationOpenMode: "right-workspace",
  };
  const json = (value) => JSON.stringify(value, null, 2) + "\n";
  return {
    "plugin.json": json(plugin),
    "mcp.json": json(config("mcp.json")),
    [manifest]: json(layout),
    [directory + entry]: homeHTML(),
  };
}

// Only the offline host owns the example conversation. It is absent from the plugin.
function demoChat() {
  const byId = (id) => document.getElementById(id);
  const history = byId("demoChat");
  function append(text, user) {
    const bubble = document.createElement("p");
    bubble.className = user ? "outgoing" : "incoming";
    bubble.textContent = text;
    history.append(bubble);
    byId("assistantBody").scrollTop = byId("assistantBody").scrollHeight;
  }
  append("想用一张海边照片做五秒的视频，镜头怎么走？", true);
  append("试试缓慢向前推进。前两秒让海浪进入画面，后三秒把焦点移到远处的帆船。", false);
  byId("ask").textContent = "模拟发送";
  byId("ask").onclick = () => {
    const value = byId("question").value.trim();
    if (!value) return;
    append(value, true);
    byId("question").value = "";
    append("这是离线演示。实机回复由豆包展示。", false);
  };
  byId("answerStatus").textContent = "仅在当前页面演示";
}

export function homePreview() {
  const html = homeHTML()
    .replace(
      '<div id="topics" hidden>',
      '<div id="demoChat"><small>示例对话</small></div><div id="topics" hidden>',
    )
    .replace(
      "</style>",
      `#demoChat p{border-radius:13px;padding:12px 16px;max-width:90%;white-space:pre-wrap}
    .incoming{background:var(--bg)}.outgoing{background:var(--tint);margin-left:auto}#topics{display:none}</style>`,
    )
    .replace("</body>", () => "<script>(" + demoChat.toString() + ")()</script></body>");
  const src = html
    .replaceAll("&", "&amp;")
    .replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
  return `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Star Proxy · 大屏工作台预览</title>
<style>body{margin:0;background:#f5f7fa;font:13px system-ui;color:#57677f;display:flex;flex-direction:column;height:100dvh}p{margin:0;padding:7px 20px;text-align:center}iframe{border:0;width:100%;flex:1;min-height:0}</style>
<p id="status">本地演示 · 模拟数据与示例对话 · 不连接豆包，不上传文件，不计费</p>
<script>
const mock=(${mockTools.toString()})();
window.addEventListener("message",e=>{
 const iframe=document.querySelector("iframe");
 if(!iframe||e.source!==iframe.contentWindow)return;
 const {id,method,params}=e.data;
 let result;
 if(method==="ui/initialize")result={protocolVersion:"2026-01-26",hostCapabilities:{experimental:{"doubao/workbench":{serverRouting:true},"doubao/message":{version:1}},message:{text:{}},openLinks:{}},hostContext:{displayMode:"fullscreen",theme:"light","doubao/context":{version:1,session:{conversationRef:"demo"}}}};
 if(method==="doubao/callServerTool"&&params.server==="star")result={structuredContent:mock(params.name,params.arguments)};
 if(method==="ui/open-link"){
   document.getElementById("status").textContent="离线预览不会打开外部链接或下载文件。";
   result={};
 }
 if(result)e.source.postMessage({jsonrpc:"2.0",id,result},"*");
});
</script>
<iframe title="星辰工作台" sandbox="allow-scripts" srcdoc="${src}"></iframe></html>`;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [dir, preview] = process.argv.slice(2);
  if (!dir) throw new Error("Specify a new output directory outside the repository");
  mkdirSync(dir);
  mkdirSync(join(dir, directory, "web"), { recursive: true });
  for (const [path, body] of Object.entries(workbenchFiles()))
    writeFileSync(join(dir, path), body, { flag: "wx" });
  if (preview) writeFileSync(preview, homePreview(), { flag: "wx" });
}
