"use client";

import { CheckCircle2, Copy, ExternalLink, KeyRound, LoaderCircle, Mail, MessagesSquare, RefreshCw, Save, ShieldCheck, Smartphone } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import type { AdminApi } from "./admin-api";
import "./customer-login-panel.css";

const endpoint = "/api/internal/admin/customer-login";
const options = {
  username: { name: "账号密码", icon: KeyRound, note: "凭用户名和密码注册，无需短信或邮箱。" },
  wechat: { name: "微信快捷登录", icon: MessagesSquare, note: "电脑端扫码，微信内网页授权，首次授权自动注册。" },
  phone: { name: "手机验证码", icon: Smartphone, note: "使用火山引擎国内短信，首次验证自动注册。" },
  email: { name: "邮箱注册", icon: Mail, note: "支持邮箱注册、密码登录和找回密码，发件账户与磁盘告警分开设置。" },
};
type Method = keyof typeof options;
export function loginMethod(section: string) {
  return (Object.keys(options) as Method[]).find((key) => section === "admin-login-" + key);
}
type Common = { enabled: boolean; configured: boolean; version: number; hasCredentials?: boolean };
type Settings = {
  callbackUrl: string | null;
  workspaceReady: boolean;
  enterpriseInvited?: boolean;
  issue: string | null;
  methods: {
    username: Common;
    wechat: Common & { siteKey: string };
    phone: Common & { account: string; sign: string; templateId: string; variable: string; dailyLimit: number };
    email: Common & { provider: "qq" | "163" | null; sender: string };
  };
};
const issues: Record<string, string> = {
  shared_project_not_configured: "请先配置个人工作台专用项目。",
  shared_project_not_found: "请检查工作台专用项目是否已创建。",
  shared_project_has_business_keys: "该项目已有企业 Key，请改用独立项目。",
  shared_project_billing_enabled: "该项目已配置企业月结，请改用独立项目。",
  transactional_email_not_configured: "请至少启用一种登录方式。",
};

const docs = (url: string, title: string) =>
    <a href={url} target="_blank" rel="noreferrer">{title}<ExternalLink size={14} aria-hidden="true" /></a>;

function WechatHelp({ settings }: { settings: Settings }) {
  const [copied, setCopied] = useState("");
  async function copyCallback() {
    if (!settings.callbackUrl) return;
    try {
      await navigator.clipboard.writeText(settings.callbackUrl);
      setCopied("已复制回调地址");
    } catch { setCopied("请选中地址手动复制"); }
  }

  return (
      <div className="loginFieldWide loginGuidance">
        <p>在 {docs("https://auth.aikelaidev.cn/api-docs", "微信授权服务")} 创建站点，把下方完整地址加入回调白名单。</p>
        <div className="loginCallback">
          <code>{settings.callbackUrl || "暂未配置工作台根地址"}</code>
          <button type="button" className="secondary" onClick={() => void copyCallback()} disabled={!settings.callbackUrl}>
            <Copy size={15} />复制回调地址
          </button>
        </div>
        {copied && <span role="status">{copied}</span>}
      </div>
  );
}

function SettingsFields({ settings, method }: { settings: Settings; method: Method }) {
  const { email, phone, wechat } = settings.methods;
  const [provider, setProvider] = useState(email.provider ?? "qq");
  const hint = settings.methods[method].hasCredentials ? "已保存，留空沿用" : "首次启用时填写";
  switch (method) {
    case "username": return <div className="loginFieldWide loginGuidance">
      <p>用户名为 4 至 32 位，以字母开头，不区分大小写。密码长度为 14 至 128 个字符。</p>
      <p>新账号初始额度为零。请提醒用户保存密码，登录后可在「账号安全」绑定手机或微信。</p>
    </div>;
    case "wechat": return <>
      <label>站点标识（site_key）<input name="siteKey" required defaultValue={wechat.siteKey} maxLength={128} autoComplete="off" /></label>
      <label>站点密钥（site_secret）<input name="siteSecret" type="password" placeholder={hint} maxLength={512} required={!wechat.hasCredentials} autoComplete="new-password" /></label>
      <p className="loginFieldWide">密钥由授权服务提供。站点已有微信用户时，请保留原站点标识。上线前确认服务方已配置电脑扫码。</p>
    </>;
    case "phone": return <>
      <p className="loginFieldWide loginGuidance">在 {docs("https://console.volcengine.com/", "火山引擎控制台")} 完成企业资质、签名报备和验证码模板审核。填写同一消息组下的签名和模板，使用仅有短信发送权限的专用凭据。</p>
      <label>短信账号（消息组 ID）<input name="account" required defaultValue={phone.account} maxLength={128} /></label>
      <label>短信签名<input name="sign" required defaultValue={phone.sign} maxLength={64} /></label>
      <label>验证码模板 ID<input name="templateId" required defaultValue={phone.templateId} maxLength={128} /></label>
      <label>模板变量名<input name="variable" required defaultValue={phone.variable} maxLength={64} /></label>
      <label>短信 Access Key<input name="accessKey" type="password" required={!phone.hasCredentials} autoComplete="new-password" placeholder={hint} maxLength={256} /></label>
      <label>短信 Secret Key<input name="secretKey" type="password" required={!phone.hasCredentials} autoComplete="new-password" placeholder={hint} maxLength={256} /></label>
      <label>滚动 24 小时发送上限（次）<input type="number" name="dailyLimit" min={1} max={100000} required defaultValue={phone.dailyLimit} /></label>
      <p className="loginFieldWide">上限按发送请求计算，失败也占用次数。长短信可能拆成多条计费，请核对{docs("https://docs.volcengine.com/docs/sms-service/chinese-sms-1?lang=zh", "短信价格和计费规则")}。</p>
      <p>AK 和 SK 须同时更换。每个手机号 60 秒后可重发，验证码 5 分钟内有效。</p>
    </>;
    case "email": return <>
      <div className="loginFieldWide loginGuidance">
        <p>在发件邮箱设置中打开 SMTP 服务，生成专用授权码。{docs("https://help.mail.qq.com/detail/106/985", "QQ 邮箱帮助")} · {docs("https://support.huaweicloud.com/usermanual-welink/welink_appuse_13_2.html", "163 邮箱设置步骤")}</p>
        <p>可向 QQ、163 等有效邮箱发送验证码。更换发件人时请重新填写授权码。</p>
      </div>
      <label>发件服务
        <select name="provider" value={provider} onChange={(event) => setProvider(event.target.value as "qq" | "163")}>
          <option value="qq">QQ 邮箱</option><option value="163">网易 163 邮箱</option>
        </select>
      </label>
      <div className="loginSmtp"><b>加密连接</b><span>{provider === "qq" ? "smtp.qq.com" : "smtp.163.com"} · SSL 465</span></div>
      <label>发件邮箱<input name="sender" key={provider} type="email" required autoComplete="off" maxLength={254}
        defaultValue={provider === email.provider ? email.sender : ""} placeholder={provider === "qq" ? "发件账号@qq.com" : "发件账号@163.com"} /></label>
      <label>SMTP 授权码<input name="authorizationCode" key={provider} type="password" autoComplete="new-password"
        maxLength={256} required={!email.hasCredentials || provider !== email.provider} placeholder={provider === email.provider ? hint : "请输入新授权码"} /></label>
      {email.enabled && !email.provider && <p className="loginFieldWide">当前使用服务器配置的邮件服务。保存后将切换到所选发件邮箱。</p>}
    </>;
  }
}

function MethodForm({ adminApi, method, initial, reload }: {
  adminApi: AdminApi; method: Method; initial: Settings; reload: () => void;
}) {
  const [settings, setSettings] = useState(initial);
  const current = settings.methods[method];
  const [enabled, setEnabled] = useState(current.enabled);
  const [fieldsChanged, setFieldsChanged] = useState(false);
  const pending = enabled !== current.enabled || (enabled && fieldsChanged);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const { name, icon: Icon, note } = options[method];
  const enterpriseEmail = method === "email" && settings.enterpriseInvited;
  const open = current.configured && (settings.workspaceReady || enterpriseEmail);
  const emailOnly = method === "email" && !settings.workspaceReady && current.configured;
  const availability = emailOnly ? (enterpriseEmail ? "企业已开放" : "待授权企业")
    : open ? "已开放" : current.enabled ? "待就绪" : "已关闭";
  const lastMethod = current.enabled && !enabled && !Object.entries(settings.methods).some(([key, item]) => key !== method && item.configured);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    if (method === "phone" && enabled && Boolean(values.accessKey) !== Boolean(values.secretKey)) {
      setError("短信 AK 和 SK 需要同时填写。"); return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await adminApi(endpoint, { method: "PUT", body: JSON.stringify({
        ...values, method, enabled, version: current.version,
        ...(method === "phone" && enabled ? { dailyLimit: Number(values.dailyLimit) } : {}),
      }) }) as unknown as Settings;
      setSettings(result);
      setEnabled(result.methods[method].enabled);
      setFieldsChanged(false);
      setMessage(enabled ? "设置已保存。请在工作台确认登录流程。" : "已关闭此登录方式，原有账号和历史记录保留。");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "设置保存失败，请重试。");
    } finally {
      form.querySelectorAll<HTMLInputElement>('input[type="password"],input[name="totpCode"]').forEach((field) => { field.value = ""; });
      setBusy(false);
    }
  }

  return <form className="panel adminSection customerLoginPanel" onSubmit={(event) => void save(event)} autoComplete="off" onChange={() => { setMessage(""); setError(""); }}>
    <header className="panelHead">
      <div><h3><Icon size={19} />{name}</h3><p>{note}</p></div>
      <div className="loginState"><span data-open={open && !pending} data-pending={pending} aria-live="polite">
        {pending ? "待保存" : availability}
      </span>
        <button type="button" className="iconButton" aria-label="重新加载登录设置" onClick={reload} disabled={busy}><RefreshCw size={16} /></button>
      </div>
    </header>
    <div className="loginSettingsBody">
      {method === "email" && <p className={enterpriseEmail && current.configured ? "loginSaved" : "loginGuidance"}>
        {enterpriseEmail && current.configured
          ? "已授权企业邮箱可登录。负责人首次使用时，请在网站工作台用指定邮箱注册并验证。"
          : "普通管理员在「资源管理 → 企业客户」授权负责人邮箱和项目后，企业即可使用已配置的邮箱登录。"}
        企业登录无需配置个人工作台专用项目。
      </p>}
      {!settings.workspaceReady && <p role="status" className={emailOnly && settings.issue === "shared_project_not_configured" ? "loginGuidance" : "loginSetupIssue"}>
        个人工作台暂未开放。{emailOnly && settings.issue === "shared_project_not_configured" ? "如需开放个人注册，请配置个人工作台专用项目。" : issues[settings.issue || ""] || "请检查工作台配置。"}
      </p>}
      <label className="loginToggle"><input type="checkbox" role="switch" checked={enabled} disabled={busy}
        onChange={(event) => setEnabled(event.target.checked)} />启用{name}</label>
      {method === "wechat" && !settings.callbackUrl?.startsWith("https://") &&
        <p className="loginSetupIssue">请先设置工作台 HTTPS 根地址，并启用安全 Cookie。</p>}
      {method === "wechat" && <WechatHelp settings={settings} />}
      <fieldset key={current.version} className="loginFieldGrid" disabled={!enabled || busy} onChange={() => setFieldsChanged(true)}>
        <SettingsFields method={method} settings={settings} />
      </fieldset>
      {method === "email" && current.enabled && !enabled &&
        <p className="loginSetupIssue" role="alert">关闭后，个人和企业用户都无法通过邮箱注册、登录或找回密码。</p>}
      {lastMethod && method !== "email" && <p className="loginSetupIssue" role="alert">关闭后将没有可用的登录方式，个人工作台会暂停开放。</p>}
      <div className="loginConfirm">
        <h4><ShieldCheck size={18} />管理员验证</h4>
        <div className="loginFieldGrid">
          <label>当前管理员密码<input name="currentPassword" type="password" required maxLength={256} autoComplete="current-password" disabled={busy} /></label>
          <label>验证器动态码<input name="totpCode" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} placeholder="6 位数字" required disabled={busy} /></label>
        </div>
      </div>
      {error && <div role="alert" className="loginSetupIssue">{error}</div>}
      {message && <div role="status" className="loginSaved"><CheckCircle2 size={16} />{message}</div>}
      <div className="loginSaveRow">
        <p>保存不会自动发送短信、邮件或发起微信授权。</p>
        <button type="submit" className="primary" disabled={busy || (!enabled && !current.enabled)}>
          {busy ? <LoaderCircle className="spin" size={16} /> : <Save size={16} />}保存设置
        </button>
      </div>
    </div>
  </form>;
}

export default function CustomerLoginPanel({ adminApi, method }: { adminApi: AdminApi; method: Method }) {
  const [version, setVersion] = useState(0);
  const [result, setResult] = useState<{ settings?: Settings; error?: string }>({});
  useEffect(() => {
    const controller = new AbortController();
    void adminApi(endpoint, { signal: controller.signal }).then((value) => {
      if (!controller.signal.aborted) setResult({ settings: value as unknown as Settings });
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setResult({ error: error instanceof Error ? error.message : "登录设置加载失败" });
    });
    return () => controller.abort();
  }, [adminApi, version]);
  function reload() { setResult({}); setVersion((value) => value + 1); }
  if (result.error) return <div className="errorBanner" role="alert">{result.error}<button className="secondary" onClick={reload}>重试</button></div>;
  if (!result.settings) return <p role="status">正在加载登录设置…</p>;
  return <MethodForm key={method} adminApi={adminApi} method={method} initial={result.settings} reload={reload} />;
}
