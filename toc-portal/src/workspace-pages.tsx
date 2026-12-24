import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { AlertCircle, BadgeCheck, BarChart3, Check, CheckCircle2, Code2, Copy, KeyRound, LoaderCircle, LogOut, ShieldCheck } from "./icons";

import { accountName, customerApi, type CustomerAccount, type CustomerApiKey, type LoginMethods, type TocModel } from "./api";
import { listedModel } from "./catalog-filters";
import { Limits, ProjectLimits } from "./enterprise-workspace";
import { EnterpriseGuideLink } from "./enterprise-guide-link";
import type { Details, Enterprise, Quota } from "./use-enterprise";
import ProjectAccess from "./project-access";
import { CopyButton } from "./copy-button";
import { exampleEndpoints } from "./model-examples";
import { RequestExample } from "./request-example";
import { friendlyError, timeLabel } from "./portal-utils";
import { KeyAccess, KeyDialog } from "./key-access";
import { PhoneForm } from "./phone-form";
import { WechatLogin } from "./wechat-login";
import { RecoveryCodeSettings } from "./username-recovery";
import { SecurityEvents } from "./security-events";
import { useCustomerData } from "./use-customer-data";

export function KeysPage({ member, project, onUsage, onQuickstart, approvalRequired, children }: {
  member?: boolean; project?: Details; onUsage: (keyId: string) => void; onQuickstart: () => void;
  approvalRequired?: boolean; children?: ReactNode;
}) {
  const [personalKeys, setKeys] = useState<CustomerApiKey[]>([]);
  const keys: (CustomerApiKey & { quota?: Quota })[] = project?.keys ?? personalKeys;
  const [loading, setLoading] = useState(!project);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [name, setName] = useState("");
  const [editing, setEditing] = useState<CustomerApiKey>();
  const [newSecret, setNewSecret] = useState("");
  const [newKeyName, setNewKeyName] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (project) return;
    const controller = new AbortController();
    const { signal } = controller;
    void Promise.resolve().then(() => {
      if (!signal.aborted) return customerApi<{ apiKeys: CustomerApiKey[] }>("/api/customer/keys", { signal });
    }).then((data) => { if (!signal.aborted && data) setKeys(data.apiKeys ?? []); })
      .catch((caught: unknown) => { if (!signal.aborted) setError(friendlyError(caught, "无法加载 Key，请稍后重试。")); })
      .finally(() => { if (!signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [project]);

  async function createKey(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (project || approvalRequired) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const data = await customerApi<{ apiKey: CustomerApiKey; secret: string }>("/api/customer/keys", {
        method: "POST", body: JSON.stringify({ name }),
      });
      setKeys((current) => [data.apiKey, ...current]);
      setNewKeyName(data.apiKey.name);
      setNewSecret(data.secret);
      setName("");
    } catch (caught) { setError(friendlyError(caught, "无法创建 Key，请稍后重试。")); }
    finally { setBusy(false); }
  }

  async function disableKey(key: CustomerApiKey) {
    if (project) return;
    if (!window.confirm(`要停用「${key.name}」吗？停用后无法继续调用，历史记录仍会保留。`)) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await customerApi(`/api/customer/keys/${encodeURIComponent(key.id)}/disable`, { method: "PUT" });
      setKeys((current) => current.map((item) => item.id === key.id ? { ...item, status: "disabled" } : item));
      setMessage(`已停用「${key.name}」。`);
    } catch (caught) { setError(friendlyError(caught, "无法停用 Key，请稍后重试。")); }
    finally { setBusy(false); }
  }

  function clearSecret() {
    setNewSecret(""); setNewKeyName(""); setCopied(false); setError("");
  }

  async function copySecret() {
    try { await navigator.clipboard.writeText(newSecret); setCopied(true); }
    catch { setError("复制失败，请手动选择并复制密钥。"); }
  }

  return (
    <section className="standardPage keysPage">
      <div className="pageTitleRow"><div><h1>API Keys</h1><p className="pageSubtitle">{member ? "可在创作空间使用本项目的有效 Key。开通或更换 Key 请联系企业负责人。" : project ? "当前项目只显示授权给你的 Key。可申请增发，轮换或停用请联系管理员。" : "按应用分配 Key，分别管理来源 IP 和到期时间。所有 Key 共享账号额度。"}</p></div><span className="keyCount">{loading ? "读取中" : `${keys.length} 个`}</span></div>
      {children}
      {error && <div className="inlineError pageAlert" role="alert"><AlertCircle size={16} />{error}</div>}
      {message && <div className="inlineNotice pageAlert" role="status"><CheckCircle2 size={16} />{message}</div>}
      <div className="keyWorkspaceGrid">
        {project ? <aside className="keyCreateDock entLimits">
          <span className="keyCreateMark"><KeyRound size={21} /></span>
          <ProjectLimits data={project} />
          <button className="button primary" onClick={onQuickstart}><Code2 size={16} />查看接入示例</button>
          <div className="keyCreateHint"><ShieldCheck size={17} /><span>这里只展示前缀。完整 Key 仅可保存在服务端。</span></div>
        </aside> : approvalRequired ? <aside className="keyCreateDock">
          <span className="keyCreateMark"><ShieldCheck size={21} /></span>
          <h2>开通须审核</h2>
          <p>提交申请后，请在“我的申请”中查看进度。审批通过后，须在 24 小时内验证身份并领取。</p>
          <button className="button primary" onClick={onQuickstart}><Code2 size={16} />查看接入示例</button>
        </aside> : <aside className="keyCreateDock">
          <span className="keyCreateMark"><KeyRound size={21} /></span>
          <h2>新建 API Key</h2>
          <p>给 Key 命名，方便区分用途。</p>
          <form onSubmit={(event) => void createKey(event)}>
            <label htmlFor="new-key-name">Key 名称</label>
            <input id="new-key-name" value={name} onChange={(event) => setName(event.target.value)} placeholder="例如：线上服务" maxLength={100} required />
            <button className="button primary" disabled={busy || loading || !name.trim()}>{busy ? <LoaderCircle size={16} className="spin" /> : <KeyRound size={16} />}新建 API Key</button>
          </form>
          <div className="keyCreateHint"><ShieldCheck size={17} /><span>完整 Key 只显示一次。创建后请立即复制，并保存在服务端。</span></div>
        </aside>}
        <section className="keyCollection" aria-label={project ? "项目 API Key" : "账户 API Key"}>
          <div className="keyCollectionHead"><div><h2>{project ? "项目 API Keys" : "你的 API Keys"}</h2><p>每把 Key 只绑定首次验证的出口 IP。多个出口请分别使用不同的 Key。</p></div></div>
          {loading ? <div className="listLoading"><LoaderCircle className="spin" />正在加载 Key…</div> : keys.length === 0 ? <div className="emptyPanel compactEmpty"><KeyRound size={22} /><b>还没有 API Key</b><p>{project ? "请联系管理员核对项目授权。" : "创建 Key 后，即可从服务端调用模型。"}</p></div> : (
            <div className="keyCardList">
              {keys.map((key) => <article className="keyRow" key={key.id}>
                <div className="keyCardHeading"><div className="keyName"><span className="keyRowIcon"><KeyRound size={16} /></span><b>{key.name}</b></div><span className={`statusBadge ${key.status}`}>{key.status === "deleted" ? "已注销" : key.status !== "active" ? "已停用" : key.effectiveExpiresAt && new Date(key.effectiveExpiresAt) <= new Date() ? "已到期" : "可用"}</span>{!project && key.status === "active" && <button className="quietDanger" disabled={busy} onClick={() => void disableKey(key)}>停用</button>}</div>
                <code className="keyPrefix">{key.keyPrefix}</code>
                {(project || key.hasIpLimits || key.effectiveExpiresAt) && <div className="keyMeta">
                  {key.hasIpLimits ? <span>已设置 IP 白名单</span> : project && <span>无额外 IP 白名单</span>}
                  {key.effectiveExpiresAt ? <span>到期时间 {timeLabel(key.effectiveExpiresAt)}</span> : project && <span>未设到期时间</span>}
                </div>}
                {project && key.status !== "deleted" && <Limits quota={key.quota ?? null} />}
                <div className="keyMeta"><span>创建于 {timeLabel(key.createdAt)}</span><span>最近使用 {timeLabel(key.lastUsedAt)}</span>
                  <button className="textButton" aria-label={`查看 ${key.name} 用量`} onClick={() => onUsage(key.id)}><BarChart3 size={17} />查看用量</button>
                  {!project && key.status === "active" && <button className="textButton" aria-label={key.name + " 访问设置"} disabled={busy}
                    onClick={() => { setEditing(key); setMessage(""); setError(""); }}><ShieldCheck size={17} />访问设置</button>}
                </div>
              </article>)}
            </div>
          )}
        </section>
      </div>
      <div className="keySafetyNote"><ShieldCheck size={17} /><span>Key 不会写入浏览器本地存储。请勿把它放进网页代码、公开仓库或 URL。</span></div>
      {editing && <KeyAccess key={editing.id} item={editing} onClose={() => setEditing(undefined)}
        onSaved={(changes, secret) => {
          setKeys((items) => items.map((key) => key.id === editing.id ? { ...key, ...changes } : key));
          if (secret) { setNewSecret(secret); setNewKeyName(editing.name); }
          else setMessage("已更新「" + editing.name + "」的访问设置。");
          setEditing(undefined);
        }} />}
      {newSecret && <KeyDialog titleId="secret-title" onClose={clearSecret}>
        <div className="secretIcon"><BadgeCheck size={24} /></div>
        <h2 id="secret-title">保存 API Key</h2>
        <p>「{newKeyName}」的完整 Key 只显示这一次。关闭后无法再查看。</p>
        <div className="secretValue"><code>{newSecret}</code><button onClick={() => void copySecret()} aria-label="复制完整 API Key">
          {copied ? <Check size={17} /> : <Copy size={17} />}</button></div>
        <div className="inlineNotice"><AlertCircle size={16} />{error || "请现在复制并安全保存。"}</div>
        <button className="button primary secretDone" onClick={clearSecret}>已安全保存</button>
      </KeyDialog>}
    </section>
  );
}

type QuickstartProps = {
  accountOnly?: boolean;
  enterprise: boolean;
  models: TocModel[];
  loading: boolean;
  error: string;
  onRetry: () => void;
  onKeys: () => void;
};

export function QuickstartPage({ enterprise, accountOnly, models: allModels, loading, error, onRetry, onKeys }: QuickstartProps) {
  const [selection, setSelection] = useState("");
  const models = allModels.filter(listedModel);
  const authorized = enterprise ? models.filter((item) => item.projectAccess) : [];
  const preferred = authorized.length ? authorized : models;
  const model = models.find((item) => item.id === selection)
    ?? preferred.find((item) => exampleEndpoints(item).includes("chat"))
    ?? preferred.find((item) => exampleEndpoints(item).length > 1)
    ?? preferred[0];
  const choices = enterprise ? [...authorized, ...models.filter((item) => !item.projectAccess)] : models;
  const baseUrl = window.location.origin + "/v1";
  return (
    <section className="standardPage quickstartPage">
      <div className="pageTitleRow"><div><h1>快速接入</h1><p className="pageSubtitle">选择模型和接口，复制适用于服务端的请求代码。</p></div></div>
      <div className="quickstartCanvas">
        <div className="quickstartMain">
          <section className="quickEndpointCard">
            <div><Code2 size={19} /><h2>OpenAI 兼容地址</h2></div>
            <code>{baseUrl}</code>
            <CopyButton value={baseUrl} label="复制地址" className="button secondary" />
          </section>
          {error && <div className="inlineError" role="alert">{error}<button className="textButton" onClick={onRetry}>重新加载</button></div>}
          <label className="modelChoice">选择接入模型
            <select disabled={loading || !models.length} value={model?.id ?? ""} onChange={(event) => setSelection(event.target.value)}>
              {!models.length && <option value="">{loading ? "读取中…" : "暂无可选模型"}</option>}
              {choices.map((item) => <option key={item.id} value={item.id}>
                {item.displayName} · {item.id}{enterprise ? (item.projectAccess ? "（项目可用）" : "（参考示例）") : !item.prices.length && "（仅查询可用模型）"}
              </option>)}
            </select>
          </label>
          {enterprise && model && !model.projectAccess && <p className="inlineNotice" role="status">
            {model.projectAccess === false ? "此模型当前项目不可用，示例仅供参考。" : "项目权限尚未确认，请先用业务 Key 查询可用模型。"}
          </p>}
          {!loading && <RequestExample model={model} />}
        </div>
        <aside className="quickstartGuide">
          <h2>接入步骤</h2>
          {accountOnly ? <article><span>1</span><div><b>了解 API Key</b><p>个人 Key 开通后即可从服务端接入。</p>
            <a className="textButton" href="/workspace/docs/">查看接入文档 →</a></div></article> :
          <article><span>1</span><div><b>{enterprise ? "确认项目 API Key" : "创建 API Key"}</b>
            <p>{enterprise ? "在项目中核对前缀，使用管理员交付的业务 Key。" : "为不同应用创建单独的 Key。"}</p>
            <button className="textButton" onClick={onKeys}>{enterprise ? "查看项目 Key" : "管理 API Key"} →</button></div></article>}
          <article><span>2</span><div><b>确认可用模型</b><p>先运行“查询可用模型”，再选择返回列表中的模型。</p></div></article>
          <article><span>3</span><div><b>从服务端调用</b><p>使用业务 Key 鉴权，工作台登录态不能替代它。</p></div></article>
          <div className="quickWarning"><ShieldCheck size={18} /><span>把 Key 保存在服务端，不要写进网页代码、公开仓库或 URL。</span></div>
          <div className="quickDocLinks">
            {enterprise && <EnterpriseGuideLink />}
            <a className="quickDocsLink" href="/workspace/docs/">阅读 API 文档 <span aria-hidden="true">→</span></a>
          </div>
        </aside>
      </div>
    </section>
  );
}

export function SecurityPage({ account, enterprise, onLogout, onBound }: {
  enterprise: Enterprise | null;
  account: CustomerAccount; onLogout: () => void; onBound: (masked: string) => void;
}) {
  const [binding, setBinding] = useState<"phone" | "wechat" | "recovery" | null>(null);
  const [recoveryRevision, setRecoveryRevision] = useState(0);
  const canBind = !account.enterprise?.isMember && Boolean(account.email || account.username);
  const methods = useCustomerData<LoginMethods>(canBind && (account.username || !account.phoneMasked || !account.wechatBound)
    ? "/api/customer/auth/methods" : null);
  return (
    <section className="standardPage securityPage">
      <div className="pageTitleRow"><div><h1>账号安全</h1><p className="pageSubtitle">管理登录方式，查看账号和密钥的操作记录。</p></div></div>
      <div className="securityLayout">
        <section className="securityIdentityCard">
          <span className="securityCardIcon"><ShieldCheck size={22} /></span>
          <div className="securityIdentity">
            <small>{account.username ? "用户名" : account.email ? "登录邮箱" : account.phoneMasked ? "登录手机" : "微信登录"}</small>
            <h2>{accountName(account)}</h2>
            <p>账号 ID <code>{account.id}</code></p>
            {canBind && account.phoneMasked && <p>已绑定手机 {account.phoneMasked}</p>}
            {account.wechatBound && <p>已绑定微信</p>}
            {methods.loading && <p role="status">正在检查可绑定的登录方式…</p>}
            {methods.error && <button className="textButton" onClick={methods.reload}>重新检查可绑定的登录方式</button>}
            <div className="bindingActions">
              {account.username && methods.data?.username &&
                <button className="textButton" aria-haspopup="dialog" onClick={() => setBinding("recovery")}>
                  生成恢复码
                </button>}
              {!account.phoneMasked && methods.data?.phone &&
                <button className="textButton" aria-expanded={binding === "phone"} onClick={() => setBinding(binding === "phone" ? null : "phone")}>
                  {binding === "phone" ? "收起绑定" : "绑定手机号"}
                </button>}
              {!account.wechatBound && methods.data?.wechat &&
                <button className="textButton" aria-expanded={binding === "wechat"} onClick={() => setBinding(binding === "wechat" ? null : "wechat")}>
                  {binding === "wechat" ? "收起微信绑定" : "绑定微信"}
                </button>}
            </div>
            {binding === "recovery" && <RecoveryCodeSettings onClose={() => {
              setBinding(null);
              setRecoveryRevision((value) => value + 1);
            }} />}
            {binding === "phone" && !account.phoneMasked && <div className="bindingForm">
                <p>绑定后可以用短信验证码登录此账号。其他浏览器上的登录会话将退出。</p>
                <PhoneForm onBound={(number) => { setBinding(null); onBound(number); }} />
            </div>}
            {binding === "wechat" && <div className="bindingForm">
              <p>绑定后可用微信登录当前账号。其他浏览器上的登录会话将退出。</p>
              <WechatLogin bind />
            </div>}
          </div>
          <span className="verifiedBadge"><CheckCircle2 size={15} />{account.username && !account.wechatBound && !account.phoneMasked ? "已登录" : "已验证"}</span>
          <div className="securityBoundary"><div><b>工作台登录</b><span>{enterprise ? "查看已授权的项目、Key 和调用记录。" : "管理 API Key、额度和调用记录。"}</span></div><div><b>模型调用 Key</b><span>从服务端发起模型请求，可单独停用。</span></div></div>
          {enterprise && account.enterprise && (enterprise.project
            ? <ProjectAccess key={enterprise.project.name} company={account.enterprise.name}
                project={enterprise.project.name} displayName={enterprise.project.displayName} refresh={enterprise.refresh} />
            : enterprise.overview.error && <p className="inlineError" role="alert">项目权限暂不可用
                <button type="button" className="textButton" onClick={enterprise.refresh}>重新加载</button>
              </p>)}
        </section>
        <aside className="sessionControl">
          <span className="sessionControlIcon"><LogOut size={19} /></span>
          <h2>退出工作台</h2>
          <p>这会结束当前浏览器中的登录会话。</p>
          <button className="button secondary" onClick={onLogout}><LogOut size={16} />退出登录</button>
        </aside>
      </div>
      <SecurityEvents key={account.phoneMasked + ":" + recoveryRevision} />
    </section>
  );
}
