import { useEffect, useState } from "react";
import { Alert, Button, ConfigProvider, Form, Input } from "antd";
import zhCN from "antd/locale/zh_CN";
import { CheckCircle2, Eye, EyeOff, KeyRound, Mail, ShieldCheck } from "./icons";

import { CustomerApiError, customerApi, type CustomerAccount } from "./api";
import { OtpCodeInput } from "./otp-code-input";
import { friendlyError } from "./portal-utils";
import { Brand } from "./portal-brand";
import { PhoneForm } from "./phone-form";
import { useCustomerData } from "./use-customer-data";

export type AuthView = "checking" | "login" | "register" | "verify" | "forgot" | "reset" | "authenticated";
export type CustomerSession = { authenticated: true; account: CustomerAccount; csrfToken: string };

function PasswordField({
  id,
  label,
  value,
  onChange,
  autoComplete,
  describedBy,
  invalid = false,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
  describedBy?: string;
  invalid?: boolean;
}) {
  return (
    <Form.Item label={label} htmlFor={id} className="authFieldItem" validateStatus={invalid ? "error" : undefined}>
      <Input.Password
        id={id}
        name={id}
        autoComplete={autoComplete}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        maxLength={256}
        required
        aria-describedby={describedBy}
        aria-invalid={invalid || undefined}
        prefix={<KeyRound size={16} />}
        iconRender={(visible) => visible ? <EyeOff size={16} /> : <Eye size={16} />}
        size="large"
      />
    </Form.Item>
  );
}

const AUTH_THEME = {
  token: {
    colorPrimary: "#155eef",
    colorPrimaryHover: "#104bcc",
    colorBgContainer: "#fff",
    colorBgContainerDisabled: "#fff",
    colorText: "#000",
    colorTextPlaceholder: "#000",
    colorTextLabel: "#000",
    colorTextDisabled: "#000",
    colorBorder: "#bfc4cc",
    colorError: "#000",
    colorSuccess: "#000",
    borderRadius: 8,
    controlHeightLG: 46,
    fontFamily: "inherit",
    fontSize: 16,
    fontSizeSM: 16,
    fontSizeLG: 16,
  },
};

function PasswordRule({ valid, children }: { valid: boolean; children: string }) {
  return (
    <li className={valid ? "passwordRule valid" : "passwordRule"}>
      <span className="passwordRuleIcon" aria-hidden="true">{valid ? <CheckCircle2 size={15} /> : <span />}</span>
      <span>{children}</span>
    </li>
  );
}

function authErrorMessage(error: unknown, fallback: string) {
  if (error instanceof CustomerApiError && error.code === "toc_workbench_unavailable") {
    return "账户服务暂未就绪，请联系平台管理员完成工作台配置。";
  }
  return friendlyError(error, fallback);
}

export function AuthPanel({
  view,
  setView,
  resetToken,
  notice,
  initialEmail = "",
  onNotice,
  onResetComplete,
  onLogin,
}: {
  view: Exclude<AuthView, "checking" | "authenticated">;
  setView: (view: AuthView) => void;
  resetToken: string;
  notice: string;
  initialEmail?: string;
  onNotice: (notice: string) => void;
  onResetComplete: () => void;
  onLogin: (session: CustomerSession) => void;
}) {
  const [email, setEmail] = useState(initialEmail);
  const [phoneMode, setPhoneMode] = useState(false);
  const methods = useCustomerData<{ phone: boolean; email: boolean }>("/api/customer/auth/methods");
  const usePhone = view === "login" && methods.data?.phone && (phoneMode || !methods.data.email);
  const locating = view === "login" && methods.loading;
  const unavailable = view === "login" && !locating && !methods.data?.phone && !methods.data?.email;
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [verificationCode, setVerificationCode] = useState("");
  const [resendCooldown, setResendCooldown] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState(notice);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = window.setTimeout(() => setResendCooldown((seconds) => Math.max(0, seconds - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [resendCooldown]);

  const title = {
    login: "登录工作台",
    register: "创建账户",
    verify: "验证邮箱",
    forgot: "找回密码",
    reset: "设置新密码",
  }[view];
  const visibleMessage = notice || message;
  const passwordLength = Array.from(view === "reset" ? newPassword : password).length;
  const passwordLengthValid = passwordLength >= 14 && passwordLength <= 128;
  const passwordDiffersFromEmail = password.length > 0
    && password.toLocaleLowerCase() !== email.trim().toLocaleLowerCase();
  const passwordsMatch = confirmPassword.length > 0
    && confirmPassword === (view === "reset" ? newPassword : password);
  const registrationReady = passwordLengthValid && passwordDiffersFromEmail && passwordsMatch;
  const resetReady = passwordLengthValid && passwordsMatch;
  const submitDisabled = busy
    || (view === "reset" && (!resetToken || !resetReady))
    || (view === "register" && !registrationReady)
    || (view === "verify" && verificationCode.length !== 6);

  const submit = async () => {
    if (view === "register" && !registrationReady) {
      setError("请按密码要求填写，并确认两次输入一致。");
      return;
    }
    if (view === "reset" && !resetReady) {
      setError("请按密码要求填写，并确认两次输入一致。");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    onNotice("");
    try {
      if (view === "login") {
        const data = await customerApi<CustomerSession>("/api/customer/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setPassword("");
        onLogin(data);
      } else if (view === "register") {
        const data = await customerApi<{ message: string; resendAfterSeconds?: number }>("/api/customer/auth/register", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setMessage(data.message);
        setPassword("");
        setConfirmPassword("");
        setVerificationCode("");
        setResendCooldown(data.resendAfterSeconds ?? 60);
        setView("verify");
      } else if (view === "verify") {
        const data = await customerApi<CustomerSession>("/api/customer/auth/verify-email-code", {
          method: "POST",
          body: JSON.stringify({ email, code: verificationCode }),
        });
        setVerificationCode("");
        onLogin(data);
      } else if (view === "forgot") {
        const data = await customerApi<{ message: string }>("/api/customer/auth/password-reset/request", {
          method: "POST",
          body: JSON.stringify({ email }),
        });
        setMessage(data.message);
      } else {
        const data = await customerApi<{ message: string }>("/api/customer/auth/password-reset/complete", {
          method: "POST",
          body: JSON.stringify({ token: resetToken, newPassword }),
        });
        onNotice(data.message);
        onResetComplete();
        setPassword("");
        setConfirmPassword("");
        setNewPassword("");
        setView("login");
      }
    } catch (caught) {
      setError(authErrorMessage(caught, "操作失败，请稍后重试"));
    } finally {
      setBusy(false);
    }
  };

  async function resendVerification() {
    if (view !== "verify" || resendCooldown > 0 || busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    onNotice("");
    try {
      const data = await customerApi<{ message: string; resendAfterSeconds?: number }>("/api/customer/auth/resend-verification", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(data.message);
      setVerificationCode("");
      setResendCooldown(data.resendAfterSeconds ?? 60);
    } catch (caught) {
      setError(authErrorMessage(caught, "操作失败，请稍后重试"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <ConfigProvider locale={zhCN} theme={AUTH_THEME}>
      <main className="authScreen">
        <header className="authBrand"><Brand /><a href="/workspace/docs/">API 文档</a></header>
        <div className="authLayout">
          <section className="authStory" aria-label="工作台简介">
            <h1>管理模型调用，<br />从这里开始。</h1>
            <p>选择模型、管理 API Key，并查看每次请求的用量。</p>
            <a className="textButton authExplore" href="/workspace/models/">先浏览模型广场 →</a>
          </section>
          <section className="authCard" aria-labelledby="auth-title">
          <div className="authCardHead" key={view}><div className="authCardMark"><KeyRound size={20} /></div><div><h2 id="auth-title">{title}</h2><p className="authIntro">
            {locating && <span role="status">正在获取登录方式…</span>}
            {view === "login" && !locating && (methods.error ? "暂时无法获取登录方式。" : unavailable ? "个人工作台暂未开放。" : usePhone ? "使用短信验证码登录。" : "使用注册邮箱登录。")}
            {view === "register" && "设置账户密码后，验证邮箱即可进入工作台。"}
            {view === "verify" && "输入邮件中的 6 位验证码，验证后即可进入工作台。"}
            {view === "forgot" && "输入邮箱地址，我们会发送重置链接。"}
            {view === "reset" && "密码长度需为 14 至 128 个字符。"}
          </p></div></div>
          {visibleMessage && <Alert className="authAlert" type="success" showIcon title={visibleMessage} role="status" />}
          {view === "login" && methods.data?.phone && methods.data.email &&
            <div className="segmentGroup loginMethods" role="group" aria-label="登录方式">
              <button type="button" disabled={busy} aria-pressed={!usePhone} onClick={() => setPhoneMode(false)}>邮箱密码</button>
              <button type="button" disabled={busy} aria-pressed={!!usePhone} onClick={() => setPhoneMode(true)}>手机验证码</button>
            </div>}
          {locating ? null : unavailable ? <div className="phoneForm">
            <p role="status">你仍然可以浏览公开模型、比较价格和阅读接入文档。</p>
            <a className="button primary" href="/workspace/models/">前往模型广场</a>
            <button type="button" className="textButton" onClick={methods.reload}>重新检查登录方式</button>
          </div> : usePhone ? <PhoneForm onLogin={onLogin} onBusy={setBusy} /> : <>
          {error && <Alert className="authAlert" type="error" showIcon title={error} role="alert" />}
          <Form component="form" className="authForm" layout="vertical" onFinish={() => void submit()} autoComplete="on">
            {(view === "login" || view === "register" || view === "forgot") && (
              <Form.Item label="邮箱地址" htmlFor="auth-email" className="authFieldItem">
                <Input id="auth-email" name="email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required maxLength={254} prefix={<Mail size={16} />} size="large" />
              </Form.Item>
            )}
            {view === "verify" && (
              <div className="authVerifyBlock">
                <p id="auth-code-help">如果该邮箱可以注册，验证码会发送至</p>
                <strong>{email}</strong>
                <Form.Item label="邮箱验证码" className="authFieldItem authOtpField">
                  <OtpCodeInput value={verificationCode} onChange={setVerificationCode} invalid={Boolean(error)} />
                </Form.Item>
              </div>
            )}
            {(view === "login" || view === "register") && (
              <PasswordField
                id="auth-password"
                label="密码"
                value={password}
                onChange={setPassword}
                autoComplete={view === "login" ? "current-password" : "new-password"}
                describedBy={view === "register" ? "auth-password-rules" : undefined}
                invalid={view === "register" && password.length > 0 && (!passwordLengthValid || !passwordDiffersFromEmail)}
              />
            )}
            {view === "reset" && (
              <PasswordField
                id="auth-new-password"
                label="新密码"
                value={newPassword}
                onChange={setNewPassword}
                autoComplete="new-password"
                describedBy="auth-password-rules"
                invalid={newPassword.length > 0 && !passwordLengthValid}
              />
            )}
            {(view === "register" || view === "reset") && (
              <>
                <PasswordField
                  id={view === "reset" ? "auth-confirm-new-password" : "auth-confirm-password"}
                  label={view === "reset" ? "确认新密码" : "确认密码"}
                  value={confirmPassword}
                  onChange={setConfirmPassword}
                  autoComplete="new-password"
                  describedBy="auth-password-rules"
                  invalid={confirmPassword.length > 0 && !passwordsMatch}
                />
                <ul className="authPasswordRules" id="auth-password-rules" aria-label="密码要求" aria-live="polite">
                  <li className="authPasswordRulesTitle">密码要求</li>
                  <PasswordRule valid={passwordLengthValid}>长度为 14 至 128 个字符</PasswordRule>
                  {view === "register" && <PasswordRule valid={passwordDiffersFromEmail}>不能与邮箱地址相同</PasswordRule>}
                  <PasswordRule valid={passwordsMatch}>两次输入一致</PasswordRule>
                </ul>
              </>
            )}
            <Button htmlType="submit" type="primary" size="large" className="authSubmit" loading={busy} disabled={submitDisabled}>
              {view === "login" ? "登录工作台" : view === "register" ? "发送验证码" : view === "verify" ? "验证并登录" : view === "forgot" ? "发送重置邮件" : "保存新密码"}
            </Button>
          </Form>
          <div className="authLinks">
            {view === "login" && <><button onClick={() => setView("forgot")}>忘记密码？</button><span>还没有账户？ <button onClick={() => setView("register")}>立即注册</button></span></>}
            {view === "register" && <span>已有账户？ <button onClick={() => setView("login")}>返回登录</button></span>}
            {view === "verify" && <><span>没有收到验证码？</span><button disabled={busy || resendCooldown > 0} onClick={() => void resendVerification()}>{resendCooldown > 0 ? `${resendCooldown} 秒后可重新发送` : "重新发送验证码"}</button><button disabled={busy} onClick={() => { setError(""); setMessage(""); setVerificationCode(""); setView("register"); }}>更换邮箱</button><span>已经注册？ <button onClick={() => { setError(""); setMessage(""); setVerificationCode(""); setView("login"); }}>返回登录</button></span></>}
            {view === "forgot" && <button onClick={() => setView("login")}>返回登录</button>}
            {view === "reset" && !resetToken && <button onClick={() => setView("forgot")}>重发密码重置邮件</button>}
          </div>
          </>}
          <p className="authFoot"><ShieldCheck size={15} />工作台登录态与模型调用 Key 分开管理。</p>
          </section>
        </div>
      </main>
    </ConfigProvider>
  );
}
