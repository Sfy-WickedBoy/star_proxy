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
  plugin.version = "1.3.0";
  plugin.description = "星辰 AI 助手可按授权模型和当前创作参数提供建议，确认报价后创作，支持查询任务和账单。";
  plugin.extensions["com.doubao"].displayDescription.zh = "用星辰 AI 助手规划创作，查看作品和用量，按需交接摘要。";
  layout.reconfig.home = {
    mode: "takeover",
    entrypoint: { type: "global", target: { type: "html", html: { path: entry } } },
    conversationOpenMode: "conversation-page",
  };
  const json = (value) => JSON.stringify(value, null, 2) + "\n";
  return {
    "plugin.json": json(plugin),
    "mcp.json": json(config("mcp.json")),
    [manifest]: json(layout),
    [directory + entry]: homeHTML(),
  };
}

export function homePreview() {
  const html = homeHTML();
  const src = html
    .replaceAll("&", "&amp;")
    .replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
  return `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Star Proxy · 大屏工作台预览</title>
<style>body{margin:0;background:#f5f7fa;font:13px system-ui;color:#57677f;display:flex;flex-direction:column;height:100dvh}p{margin:0;padding:7px 20px;text-align:center}iframe{border:0;width:100%;flex:1;min-height:0}</style>
<p id="status">本地演示 · 模拟模型与示例对话 · 不连接豆包，不上传文件，不计费</p>
<script>
const mock=(${mockTools.toString()})();
window.addEventListener("message",e=>{
 const iframe=document.querySelector("iframe");
 if(!iframe||e.source!==iframe.contentWindow)return;
 const {id,method,params}=e.data;
 let result;
 if(method==="ui/initialize")result={protocolVersion:"2026-01-26",hostCapabilities:{experimental:{"doubao/workbench":{serverRouting:true},"doubao/message":{version:1}},message:{text:{}},openLinks:{}},hostContext:{displayMode:"fullscreen",theme:"light","doubao/context":{version:1,session:{conversationRef:"demo"}}}};
 if(method==="doubao/callServerTool"&&params.server==="star")result={structuredContent:mock(params.name,params.arguments)};
 if(method==="ui/message"){
   document.getElementById("status").textContent="离线演示 · 已模拟"+(params._meta["doubao/message"].send?"发送":"写入草稿")+"，未连接豆包。";
   result={_meta:{"doubao/message":{status:params._meta["doubao/message"].send?"submitted":"drafted"}}};
 }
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
