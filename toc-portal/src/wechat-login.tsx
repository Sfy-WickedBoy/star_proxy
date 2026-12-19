import { useState, type FormEvent } from "react";
import { CustomerApiError, customerApi, setCustomerCsrfToken } from "./api";
import type { CustomerSession } from "./auth-page";
import wechat from "./assets/wechat.svg";
import { friendlyError } from "./portal-utils";
import { rememberWechatView } from "./studio-navigation";

const endpoint = "/api/customer/auth/wechat";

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
  rememberWechatView("");
  window.history.replaceState(null, "", binding ? "/workspace/app/?view=security" : "/workspace/app/");
  const invalid = !ticket || !/^[bl][0-9a-f]{48}$/.test(clientState) || params.has("error")
    || params.getAll("ticket").length !== 1 || params.getAll("client_state").length !== 1;
  if (invalid && !binding) throw new Error("微信授权已取消或链接无效，请重新发起。");
  const init = { method: "POST", body: JSON.stringify({ ticket, clientState }) };
  if (!binding) return { session: await customerApi<CustomerSession>(endpoint + "/complete", init) };
  const session = await customerApi<CustomerSession>("/api/customer/auth/session");
  if (invalid) return { session, bindingError: "微信绑定已取消或链接无效，请重新发起。" };
  setCustomerCsrfToken(session.csrfToken);
  try {
    await customerApi(endpoint + "/bind/complete", init);
    return { session: { ...session, account: { ...session.account, wechatBound: true } } };
  } catch (error) {
    if (error instanceof CustomerApiError && error.status === 401) throw error;
    return { session, bindingError: friendlyError(error, "微信绑定未完成，请重新发起。") };
  }
}

export function WechatLogin({ register = false, bind = false, disabled = false }: {
  register?: boolean; bind?: boolean; disabled?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [password, setPassword] = useState("");
  async function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled || busy || (bind && !password)) return;
    setBusy(true);
    setError("");
    try {
      const result = await customerApi<{ url: string }>(endpoint + (bind ? "/bind/start" : "/start"), {
        method: "POST", body: bind ? JSON.stringify({ currentPassword: password }) : undefined,
      });
      const destination = wechatDestination(result.url);
      if (!bind) rememberWechatView(window.location.search);
      window.location.assign(destination);
    } catch (caught) {
      setError(friendlyError(caught, "暂时无法连接微信登录服务，请重新尝试。"));
    } finally {
      setPassword("");
      setBusy(false);
    }
  }
  return <form className={bind ? "wechatAction phoneForm" : "wechatAction"} onSubmit={(event) => void start(event)}>
    {bind && <label>当前账号密码<input type="password" autoComplete="current-password" maxLength={128}
      required value={password} disabled={busy} onChange={(event) => setPassword(event.target.value)} /></label>}
    <button type="submit" disabled={disabled || busy || (bind && !password)} className="wechatButton">
      <span><img width="24" height="20" src={wechat} alt="" /></span>
      {busy ? "正在前往微信…" : bind ? "前往微信授权绑定" : register ? "微信快捷注册" : "微信快捷登录"}
    </button>
    {error && <p role="alert">{error}</p>}
    {!bind && <p>首次授权将创建账号。已有用户名或邮箱账号请先登录，再到「账号安全」绑定微信。</p>}
  </form>;
}
