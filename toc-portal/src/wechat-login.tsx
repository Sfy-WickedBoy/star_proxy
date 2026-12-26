import { useState, type FormEvent } from "react";
import { customerApi } from "./api";
import wechat from "./assets/wechat.svg";
import { friendlyError } from "./portal-utils";
import { rememberWechatView } from "./studio-navigation";
import { wechatDestination, wechatEndpoint } from "./wechat-session";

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
      const result = await customerApi<{ url: string }>(wechatEndpoint + (bind ? "/bind/start" : "/start"), {
        method: "POST", body: bind ? JSON.stringify({ currentPassword: password }) : undefined,
      });
      const destination = wechatDestination(result.url);
      if (!bind) rememberWechatView(window.location.search, window.location.hash);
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
