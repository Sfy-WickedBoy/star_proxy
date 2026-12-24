import { useEffect, useState } from "react";
import { Alert, Button, ConfigProvider, Form, Input } from "antd";
import zhCN from "antd/locale/zh_CN";
import { CheckCircle2, Eye, EyeOff, KeyRound, Mail, ShieldCheck, UserIcon } from "./icons";

import { CustomerApiError, customerApi, type CustomerAccount, type LoginMethods } from "./api";
import { OtpCodeInput } from "./otp-code-input";
import { friendlyError } from "./portal-utils";
import { Brand } from "./portal-brand";
import { PhoneForm } from "./phone-form";
import { useCustomerData } from "./use-customer-data";
import { SaveRecoveryCode } from "./username-recovery";
import { WechatLogin } from "./wechat-login";

export type AuthView = "checking" | "login" | "register" | "verify" | "forgot" | "reset" | "recover" | "authenticated";
export type CustomerSession = { authenticated: true; account: CustomerAccount; csrfToken: string };

const modes = [
  { id: "username", login: "账号密码", register: "用户名注册" },
  { id: "email", login: "邮箱密码", register: "邮箱注册" },
  { id: "phone", login: "手机验证码", register: "短信注册" },
] as const;
type Mode = typeof modes[number]["id"];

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
        maxLength={autoComplete === "one-time-code" ? 64 : 256}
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
  wechatReturn = false,
  initialEmail = "",
  initialApplication = false,
  onNotice,
  onResetComplete,
  onLogin,
}: {
  view: Exclude<AuthView, "checking" | "authenticated">;
  setView: (view: AuthView) => void;
  resetToken: string;
  notice: string;
  wechatReturn?: boolean;
  initialEmail?: string;
  initialApplication?: boolean;
  onNotice: (notice: string) => void;
  onResetComplete: () => void;
  onLogin: (session: CustomerSession) => void;
}) {
  const [email, setEmail] = useState(initialEmail);
  const [username, setUsername] = useState("");
  const [selected, setSelected] = useState<Mode | null>(null);
  const [application, setApplication] = useState(initialApplication);
  const suffix = application ? "?application=enterprise" : "";
  const methods = useCustomerData<LoginMethods>("/api/customer/auth/methods" + suffix);
  const enterpriseOnly = methods.data?.enterpriseOnly;
  const choices = modes.filter((item) => methods.data?.[item.id]);
  const showUserTypes = enterpriseOnly && choices.length === 2 && methods.data?.username && methods.data.email;
  const choosing = view === "login" || view === "register";
  const mode = choosing ? (selected && methods.data?.[selected] ? selected : choices[0]?.id)
    : view === "recover" ? "username" : "email";
  const useUsername = mode === "username";
  const resetting = view === "reset" || view === "recover";
  const missingResetLink = view === "reset" && !resetToken;
  const locating = choosing && methods.loading;
  const unavailable = choosing && !locating && !mode && !methods.data?.wechat;
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [recoveryCode, setRecoveryCode] = useState("");
  const [registered, setRegistered] = useState<{ session: CustomerSession; code: string } | null>(null);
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
    login: application ? "企业申请登录" : "登录工作台",
    register: application ? "企业首次接入" : "创建账户",
    verify: "验证邮箱",
    forgot: "找回密码",
    recover: "找回密码",
    reset: "设置新密码",
  }[view];
  const visibleMessage = notice || message;
  const candidatePassword = resetting ? newPassword : password;
  const passwordLength = Array.from(candidatePassword).length;
  const passwordLengthValid = passwordLength >= 14 && passwordLength <= 128;
  const passwordDiffers = candidatePassword.length > 0
    && candidatePassword.toLowerCase() !== (useUsername ? username : email).trim().toLowerCase();
  const passwordsMatch = confirmPassword.length > 0 && confirmPassword === candidatePassword;
  const nameValid = !useUsername || /^[a-zA-Z][a-zA-Z0-9_-]{3,31}$/.test(username.trim());
  const registrationReady = nameValid && passwordLengthValid && passwordDiffers && passwordsMatch;
  const resetReady = passwordLengthValid && passwordsMatch && (useUsername
    ? nameValid && passwordDiffers && Boolean(recoveryCode.trim()) : Boolean(resetToken));
  const submitLabel = {
    login: application ? "进入申请页" : "登录工作台", register: useUsername ? "注册并登录" : "发送验证码",
    verify: application ? "验证并进入申请页" : "验证并登录", forgot: "发送重置邮件", reset: "保存新密码", recover: "保存新密码",
  }[view];
  const submitDisabled = busy
    || (resetting && !resetReady)
    || (view === "register" && !registrationReady)
    || (view === "verify" && verificationCode.length !== 6);

  function choose(next: Mode, nextView: AuthView = view) {
    setSelected(next);
    setError("");
    setMessage("");
    onNotice("");
    setPassword("");
    setConfirmPassword("");
    setNewPassword("");
    setRecoveryCode("");
    setVerificationCode("");
    setView(nextView);
  }

  const submit = async () => {
    if (busy || registered) return;
    if (view === "register" && !registrationReady) {
      setError("请按密码要求填写，并确认两次输入一致。");
      return;
    }
    if (resetting && !resetReady) {
      setError("请按密码要求填写，并确认两次输入一致。");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    onNotice("");
    try {
      if (resetting) {
        const path = useUsername ? "/api/customer/auth/username/password-reset"
          : "/api/customer/auth/password-reset/complete" + suffix;
        const body = useUsername ? { username: username.trim(), recoveryCode: recoveryCode.trim(), newPassword }
          : { token: resetToken, newPassword };
        const data = await customerApi<{ message: string }>(path, { method: "POST", body: JSON.stringify(body) });
        if (!useUsername) onResetComplete();
        choose(useUsername ? "username" : "email", "login");
        onNotice(data.message);
      } else if (useUsername) {
        const { recoveryCode: code, ...session } = await customerApi<CustomerSession & { recoveryCode?: string }>("/api/customer/auth/username/" + view, {
          method: "POST", body: JSON.stringify({ username: username.trim(), password }),
        });
        setPassword("");
        setConfirmPassword("");
        if (view === "register" && code) setRegistered({ session, code });
        else onLogin(session);
      } else if (view === "login") {
        const data = await customerApi<CustomerSession>("/api/customer/auth/login" + suffix, {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setPassword("");
        onLogin(data);
      } else if (view === "register") {
        const data = await customerApi<{ message: string; resendAfterSeconds?: number }>("/api/customer/auth/register" + suffix, {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setMessage(data.message);
        setConfirmPassword("");
        setVerificationCode("");
        setResendCooldown(data.resendAfterSeconds ?? 60);
        setView("verify");
      } else if (view === "verify") {
        const data = await customerApi<CustomerSession>("/api/customer/auth/verify-email-code" + suffix, {
          method: "POST",
          body: JSON.stringify({ email, code: verificationCode, password }),
        });
        setPassword("");
        setVerificationCode("");
        onLogin(data);
      } else if (view === "forgot") {
        const data = await customerApi<{ message: string }>("/api/customer/auth/password-reset/request" + suffix, {
          method: "POST",
          body: JSON.stringify({ email }),
        });
        setMessage(data.message);
      }
    } catch (caught) {
      if (view === "reset" && caught instanceof CustomerApiError && caught.code === "invalid_password_reset_token") {
        onResetComplete();
        choose("email", "forgot");
      }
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
      const data = await customerApi<{ message: string; resendAfterSeconds?: number }>("/api/customer/auth/resend-verification" + suffix, {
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
        <header className="authBrand"><a href="/workspace/" aria-label="返回首页"><Brand /></a><a href="/workspace/docs/">API 文档</a></header>
        <div className="authLayout">
          <section className="authStory" aria-label="工作台简介">
            <h1>管理模型调用，<br />从这里开始。</h1>
            <p>个人用户可管理 API Key，企业用户可查看多个项目的用量和账单。</p>
            <a className="textButton authExplore" href="/workspace/models/">先浏览模型广场 →</a>
          </section>
          <section className="authCard" aria-labelledby="auth-title">
          <div className="authCardHead" key={view}><div className="authCardMark"><KeyRound size={20} /></div><div><h2 id="auth-title">{title}</h2><p className="authIntro">
            {locating && <span role="status">正在获取登录方式…</span>}
            {choosing && !locating && (methods.error ? "暂时无法获取登录方式。"
              : application ? (unavailable ? "企业邮箱验证服务暂未开放，请联系平台管理员。"
                : view === "register" ? "使用企业负责人邮箱注册。验证后即可申请首把 Key，无需预先获得项目授权。"
                : "使用已验证邮箱查询进度、补充资料或领取首把 Key。")
              : unavailable ? "个人工作台暂未开放。"
              : enterpriseOnly && mode === "email" ? (view === "register" ? "请用管理员授权的企业邮箱注册，验证后即可查看项目。"
                : choices.length === 1 ? "仅开放企业工作台。请用已授权的邮箱登录，首次使用请先注册。" : "请用已授权的企业邮箱登录，首次使用请先注册。")
              : !mode ? "使用微信授权进入工作台。"
              : mode === "phone" ? (view === "register" ? "用短信验证码注册并登录。" : "使用短信验证码登录。")
              : useUsername ? (view === "register" ? "设置用户名和密码即可进入工作台。" : "使用用户名和密码登录。")
              : view === "register" ? "设置账户密码后，验证邮箱即可进入工作台。" : "使用注册邮箱登录。")}
            {view === "verify" && (application ? "输入邮件中的 6 位验证码，进入企业申请页。" : "输入邮件中的 6 位验证码，验证后即可进入工作台。")}
            {view === "forgot" && "输入注册邮箱，查收一小时内有效的重置链接。"}
            {view === "recover" && "输入用户名和之前保存的一次性恢复码。重置后，所有设备都需要重新登录。"}
            {view === "reset" && (resetToken ? "密码长度需为 14 至 128 个字符。" : "重置链接缺少凭证，请重新申请重置邮件。")}
          </p></div></div>
          {visibleMessage && <Alert className="authAlert" type={wechatReturn && notice ? "warning" : "success"} showIcon title={visibleMessage} role="status" />}
          {choosing && choices.length > 1 &&
            <div className="segmentGroup loginMethods" role="group" aria-label={view === "register" ? "注册方式" : "登录方式"}>
              {choices.map((item) => <button key={item.id} type="button" disabled={busy} aria-pressed={mode === item.id}
                onClick={() => { if (mode !== item.id) choose(item.id); }}>
                {showUserTypes ? (item.id === "username" ? "个人用户" : "企业用户")
                  : enterpriseOnly && item.id === "email" ? (view === "login" ? "企业邮箱" : "企业邮箱注册") : item[view]}
              </button>)}
            </div>}
          {locating ? null : unavailable ? <div className="phoneForm">
            <p role="status">你仍然可以浏览公开模型、比较价格和阅读接入文档。</p>
            <a className="button primary" href="/workspace/models/">前往模型广场</a>
            <button type="button" className="textButton" onClick={methods.reload}>重新检查登录方式</button>
          </div> : <>
          {mode === "phone" ? <PhoneForm register={view === "register"} onLogin={onLogin} onBusy={setBusy} /> : mode && <>
          {error && <Alert className="authAlert" type="error" showIcon title={error} role="alert" />}
          {missingResetLink ? (
            <button className="button primary" type="button" onClick={() => choose("email", "forgot")}>重发密码重置邮件</button>
          ) : <Form component="form" className="authForm" layout="vertical" onFinish={() => void submit()} autoComplete="on">
            {useUsername ? (
              <Form.Item label="用户名" htmlFor="auth-username" className="authFieldItem"
                extra={view === "register" || (view === "recover" && username && !nameValid)
                  ? "4 至 32 位，字母开头，可含数字、下划线和短横线。用户名不区分大小写。" : undefined}>
                <Input id="auth-username" name="username" autoComplete="username" autoCapitalize="none" spellCheck={false}
                  value={username} onChange={(event) => setUsername(event.target.value)} required maxLength={32}
                  prefix={<UserIcon size={16} />} size="large" />
              </Form.Item>
            ) : (view === "login" || view === "register" || view === "forgot") && (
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
                invalid={view === "register" && password.length > 0 && (!passwordLengthValid || !passwordDiffers)}
              />
            )}
            {view === "recover" && (
              <PasswordField id="auth-recovery-code" label="一次性恢复码" value={recoveryCode}
                onChange={setRecoveryCode} autoComplete="one-time-code" />
            )}
            {resetting && (
              <PasswordField
                id="auth-new-password"
                label="新密码"
                value={newPassword}
                onChange={setNewPassword}
                autoComplete="new-password"
                describedBy="auth-password-rules"
                invalid={newPassword.length > 0 && (!passwordLengthValid || (useUsername && !passwordDiffers))}
              />
            )}
            {(view === "register" || resetting) && (
              <>
                <PasswordField
                  id={resetting ? "auth-confirm-new-password" : "auth-confirm-password"}
                  label={resetting ? "确认新密码" : "确认密码"}
                  value={confirmPassword}
                  onChange={setConfirmPassword}
                  autoComplete="new-password"
                  describedBy="auth-password-rules"
                  invalid={confirmPassword.length > 0 && !passwordsMatch}
                />
                <ul className="authPasswordRules" id="auth-password-rules" aria-label="密码要求" aria-live="polite">
                  <li className="authPasswordRulesTitle">密码要求</li>
                  <PasswordRule valid={passwordLengthValid}>长度为 14 至 128 个字符</PasswordRule>
                  {(view === "register" || useUsername) && <PasswordRule valid={passwordDiffers}>{useUsername ? "不能与用户名相同" : "不能与邮箱地址相同"}</PasswordRule>}
                  <PasswordRule valid={passwordsMatch}>两次输入一致</PasswordRule>
                </ul>
              </>
            )}
            <Button key={view} htmlType="submit" type="primary" size="large" className="authSubmit"
              aria-label={submitLabel} aria-busy={busy} loading={busy} disabled={submitDisabled}>
              {submitLabel}
            </Button>
          </Form>}
          </>}
          {mode &&
          <div className="authLinks">
            {view === "login" && <>{mode !== "phone" && <button disabled={busy} onClick={() => choose(mode, useUsername ? "recover" : "forgot")}>忘记密码？</button>}<span>还没有账户？ <button disabled={busy} onClick={() => choose(mode, "register")}>立即注册</button></span></>}
            {view === "register" && <span>已有账户？ <button disabled={busy} onClick={() => choose(mode, "login")}>返回登录</button></span>}
            {view === "verify" && <><span>没有收到验证码？</span><button disabled={busy || resendCooldown > 0} onClick={() => void resendVerification()}>{resendCooldown > 0 ? `${resendCooldown} 秒后可重新发送` : "重新发送验证码"}</button><button disabled={busy} onClick={() => choose("email", "register")}>更换邮箱</button><span>已经注册？ <button disabled={busy} onClick={() => choose("email", "login")}>返回登录</button></span></>}
            {(view === "forgot" || resetting) && <button disabled={busy} onClick={() => choose(mode, "login")}>返回登录</button>}
            {view === "recover" && methods.data?.email && <button disabled={busy} onClick={() => choose("email", "forgot")}>找回邮箱账号密码</button>}
          </div>}
          {view === "recover" && <p>没有恢复码？{(methods.data?.wechat || methods.data?.phone) &&
            "可以用事先绑定的其他方式登录。"}仅凭用户名无法重置密码。如需帮助，请联系平台管理员。</p>}
          {choosing && methods.data?.wechat && <WechatLogin key={view} register={view === "register"} disabled={busy} />}
          </>}
          {choosing && <div className="applicationSwitch">
            {application ? <button className="textButton" disabled={busy} onClick={() => {
              setApplication(false); choose("email", "login");
            }}>返回工作台登录</button> : <>
              <button className="textButton" disabled={busy} onClick={() => {
                setApplication(true); choose("email", "register");
              }}>企业首次接入</button>
              <button className="textButton" disabled={busy} onClick={() => {
                setApplication(true); choose("email", "login");
              }}>查询企业申请</button>
            </>}
          </div>}
          {view === "login" && !application && (
            <div className="authSwitch">
              <a className="textButton" href={import.meta.env.MODE === "development" ? "http://127.0.0.1:3001/admin" : "/admin"}>切换为管理员登录</a>
            </div>
          )}
          <p className="authFoot"><ShieldCheck size={15} />工作台登录态与模型调用 Key 分开管理。</p>
          {registered && <SaveRecoveryCode code={registered.code} onClose={() => {
            setRegistered(null);
            onLogin(registered.session);
          }} />}
          </section>
        </div>
      </main>
    </ConfigProvider>
  );
}
