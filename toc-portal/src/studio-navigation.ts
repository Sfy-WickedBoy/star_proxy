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

export function rememberWechatView(search: string) {
  const view = new URLSearchParams(search).get("studio");
  try {
    if (view && (tools.has(view) || view === "home")) sessionStorage.setItem(wechatReturn, view);
    else sessionStorage.removeItem(wechatReturn);
  } catch { /* A blocked store only prevents returning to this view. */ }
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
