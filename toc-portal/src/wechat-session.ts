import { CustomerApiError, customerApi, setCustomerCsrfToken } from "./api";
import type { CustomerSession } from "./auth-page";
import { friendlyError } from "./portal-utils";
import { mcpWechatDestination, rememberWechatView } from "./studio-navigation";

export const wechatEndpoint = "/api/customer/auth/wechat";

export function wechatDestination(url: string) {
  const target = new URL(url);
  if (target.origin !== "https://auth.aikelaidev.cn" || target.pathname !== "/oauth/authorize"
    || target.username || target.password || target.hash) throw new Error("微信授权地址无效");
  return target.href;
}

export async function completeWechat(): Promise<{ session: CustomerSession; bindingError?: string }> {
  const params = new URLSearchParams(window.location.search);
  const clientState = params.get("client_state") ?? "";
  const ticket = params.get("ticket") ?? "";
  const binding = /^b[0-9a-f]{48}$/.test(clientState);
  const destination = binding ? "/workspace/app/?view=security" : mcpWechatDestination();
  rememberWechatView("");
  window.history.replaceState(null, "", destination);
  const invalid = !ticket || !/^[bl][0-9a-f]{48}$/.test(clientState) || params.has("error")
    || params.getAll("ticket").length !== 1 || params.getAll("client_state").length !== 1;
  if (invalid && !binding) throw new Error("微信授权已取消或链接无效，请重新发起。");
  const init = { method: "POST", body: JSON.stringify({ ticket, clientState }) };
  if (!binding) return { session: await customerApi<CustomerSession>(wechatEndpoint + "/complete", init) };
  const session = await customerApi<CustomerSession>("/api/customer/auth/session");
  if (invalid) return { session, bindingError: "微信绑定已取消或链接无效，请重新发起。" };
  setCustomerCsrfToken(session.csrfToken);
  try {
    await customerApi(wechatEndpoint + "/bind/complete", init);
    return { session: { ...session, account: { ...session.account, wechatBound: true } } };
  } catch (error) {
    if (error instanceof CustomerApiError && error.status === 401) throw error;
    return { session, bindingError: friendlyError(error, "微信绑定未完成，请重新发起。") };
  }
}
