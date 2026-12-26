const tools = new Set(["create", "library", "models", "tasks"]);
const wechatReturn = "star-studio:wechat-view";

export function studioDestination(path: string, search: string) {
  const route = path.replace(/\/+$/, "");
  let view = route === "/workspace/app" ? new URLSearchParams(search).get("studio") : null;
  if (route === "/workspace/wechat" && new URLSearchParams(search).get("client_state")?.startsWith("l")) {
    try { view = sessionStorage.getItem(wechatReturn); } catch { /* Standard sign-in still works. */ }
  }
  if (view === "home") return "/workspace/studio/";
  return view && tools.has(view) ? "/workspace/studio/tools/?view=" + view : null;
}

export function rememberWechatView(search: string, hash = "") {
  const params = new URLSearchParams(search);
  const view = params.get("studio");
  try {
    if (params.get("view") === "mcp") {
      // Only the public route ID may survive leaving the page. The browser
      // binding stays in an HttpOnly cookie. Never store a download ticket.
      const id = params.get("request") ?? "";
      const target = hash.startsWith("#bill=") ? "bill" : /^[0-9a-f]{32}$/.test(id) ? id : "";
      sessionStorage.setItem(wechatReturn, "mcp:" + target);
    } else if (view && (tools.has(view) || view === "home")) sessionStorage.setItem(wechatReturn, view);
    else sessionStorage.removeItem(wechatReturn);
  } catch { /* A blocked store only prevents returning to this view. */ }
}

export function mcpWechatDestination() {
  try {
    const route = sessionStorage.getItem(wechatReturn)?.match(/^mcp:([0-9a-f]{32}|bill)?$/);
    if (route) {
      const target = route[1];
      return "/workspace/app/?view=mcp" + (target === "bill" ? "&resume=bill" : target ? "&request=" + target : "");
    }
  } catch { /* A blocked store only prevents returning to this view. */ }
  return "/workspace/app/";
}

export function forgetStudioSelection() {
  try {
    sessionStorage.removeItem("star-studio:selection:v1");
    sessionStorage.removeItem("avatar-studio:api-key");
    // Match the customer tool's tab-access cleanup on logout or lost access.
    for (let i = sessionStorage.length - 1; i >= 0; i--) {
      const key = sessionStorage.key(i);
      if (key?.startsWith("star-studio:pending:v1:")) sessionStorage.removeItem(key);
    }
    sessionStorage.removeItem(wechatReturn);
  } catch { /* No browser storage available. */ }
}
