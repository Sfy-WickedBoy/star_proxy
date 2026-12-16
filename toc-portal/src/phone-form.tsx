import { useEffect, useRef, useState, type FormEvent } from "react";
import { customerApi } from "./api";
import type { CustomerSession } from "./auth-page";
import { friendlyError } from "./portal-utils";

type Props = { onLogin: (session: CustomerSession) => void; onBound?: never }
  | { onBound: (masked: string) => void; onLogin?: never };

export function PhoneForm({ onLogin, onBound, onBusy, register }: Props & { onBusy?: (active: boolean) => void; register?: boolean }) {
  const [phone, setPhone] = useState("");
  const [sentTo, setSentTo] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [busy, setBusy] = useState<"send" | "verify" | "">("");
  const [error, setError] = useState("");
  const codeField = useRef<HTMLInputElement>(null);
  const number = phone.replace(/[\s-]/g, "").replace(/^\+86/, "");
  const valid = /^1[3-9]\d{9}$/.test(number);
  const sent = valid && sentTo === number;

  useEffect(() => {
    if (!cooldown) return;
    const timer = window.setTimeout(() => setCooldown((previous) => previous - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  async function send() {
    if (!valid || busy || cooldown) return;
    setError(""); setBusy("send"); onBusy?.(true);
    try {
      const body = await customerApi<{ resendAfterSeconds: number }>(
        onBound ? "/api/customer/auth/phone/bind/request" : "/api/customer/auth/phone/request",
        { method: "POST", body: JSON.stringify({ phone: number }) },
      );
      setSentTo(number); setCode(""); setCooldown(body.resendAfterSeconds);
      window.requestAnimationFrame(() => codeField.current?.focus());
    } catch (caught) {
      setError(friendlyError(caught, "发送失败，请稍后再试。"));
    } finally { setBusy(""); onBusy?.(false); }
  }

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sent || code.length !== 6 || busy) return;
    setBusy("verify"); setError(""); onBusy?.(true);
    try {
      const input = { phone: number, code };
      if (onBound) {
        const result = await customerApi<{ phoneMasked: string }>("/api/customer/auth/phone/bind", {
          method: "POST", body: JSON.stringify({ ...input, currentPassword: password }),
        });
        onBound(result.phoneMasked);
      } else {
        const session = await customerApi<CustomerSession>("/api/customer/auth/phone/login", {
          method: "POST", body: JSON.stringify(input),
        });
        onLogin(session);
      }
    } catch (caught) {
      setError(friendlyError(caught, "验证未通过，请检查后重试。"));
      setPassword("");
    } finally { setBusy(""); onBusy?.(false); }
  }

  return (
    <form className="phoneForm" onSubmit={(event) => void verify(event)}>
      <label>中国大陆手机号
        <input type="tel" inputMode="tel" autoComplete="tel" placeholder="输入 11 位手机号" required
          maxLength={24} disabled={!!busy} value={phone} onChange={(event) => {
            setPhone(event.target.value); setCode(""); setError("");
          }} />
      </label>
      <div>
        <label htmlFor="phone-code">短信验证码</label>
        <div className="phoneCodeLine">
          <input id="phone-code" ref={codeField} type="text" inputMode="numeric" autoComplete="one-time-code"
            maxLength={6} placeholder="6 位数字" required disabled={!!busy} value={code}
            onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))} />
          <button className="button" type="button" disabled={!valid || !!busy || cooldown > 0} onClick={() => void send()}>
            {busy === "send" ? "正在发送…" : cooldown > 0 ? `${cooldown} 秒后重发` : sent ? "重新发送" : "获取验证码"}
          </button>
        </div>
      </div>
      {sent && <p role="status">验证码已发送，5 分钟内有效。</p>}
      {onBound ? <label>当前账号密码
        <input type="password" autoComplete="current-password" value={password} required maxLength={128}
          disabled={!!busy} onChange={(event) => setPassword(event.target.value)} />
      </label> : <p>首次验证自动注册，已注册手机号直接登录。已有用户名或邮箱账号请先登录，再到「账号安全」绑定手机号。</p>}
      {error && <div className="inlineError pageAlert" role="alert">{error}</div>}
      <button className="button primary" type="submit" disabled={!!busy || !sent || code.length !== 6 || (!!onBound && !password)}>
        {busy === "verify" ? "正在验证…" : onBound ? "确认绑定" : register ? "短信注册并登录" : "验证并登录"}
      </button>
    </form>
  );
}
