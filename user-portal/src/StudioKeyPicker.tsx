import { useState } from "react";
import { Check, ChevronRight, CircleAlert, Eye, EyeOff, KeyRound, LoaderCircle, ShieldCheck } from "lucide-react";
import { EMBEDDED, LOCAL_LAB } from "./api";
import type { StudioKey, useStudioConnection } from "./use-studio-connection";

function keyDetails(key: StudioKey) {
  if (key.scope === "enterprise") return key.project + " · 企业";
  if (key.reviewRequired) return "个人 · 额度待核对，可查已有任务";
  if (key.availableYuan === undefined) return "个人 · 余额待确认";
  if (Number(key.availableYuan) === 0) return "个人 · 当前余额为零，可查已有任务";
  const balance = key.availableYuan.replace(/(\.\d{2}\d*?)0+$/, "$1");
  return "个人 · 可用 ¥" + balance;
}

export function StudioKeyPicker({ session, destination, view }: {
  session: ReturnType<typeof useStudioConnection>;
  destination: string;
  view: string;
}) {
  const { phase, workspace, busy, select, message } = session;
  const [draft, setDraft] = useState("");
  const [remember, setRemember] = useState(true);
  const [show, setShow] = useState(false);
  const [search, setSearch] = useState("");
  const list = workspace?.keys.filter(key => [key.name, key.project, key.keyPrefix]
    .some(text => text?.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()))) ?? [];

  if (phase === "loading") return <section className="connecting" role="status">
    <LoaderCircle size={24} className="spin" />正在连接{destination}…
  </section>;
  if (phase === "retry") return <section className="loginCard">
    <h1>暂时无法连接创作空间</h1>
    <p role="alert">{message}</p>
    <div className="studioLinks">
      <button className="primaryButton" type="button" onClick={session.retry}>重新连接</button>
      <button type="button" onClick={session.disconnect}>清除上次选择</button>
    </div>
  </section>;

  const alert = message && <div className="loginError" role="alert"><CircleAlert size={16} />{message}</div>;
  if (workspace) return <section className="loginCard keyPicker" aria-labelledby="key-picker-title">
    <div className="ownerLine"><Check size={16} />已登录工作台 <span>{workspace.name}</span></div>
    <h1 id="key-picker-title">选择业务 Key</h1>
    <p>选择后进入「{destination}」，用量记在所选 Key 下。未绑定的 Key 会绑定当前出口 IP，请勿选择服务器专用 Key。</p>
    {alert}
    {workspace.keys.length > 5 && <input type="search" className="plainInput" aria-label="搜索业务 Key"
      placeholder="搜索名称、项目名称或 Key 前缀" value={search} onChange={event => setSearch(event.target.value)} />}
    <div className="keyChoices" aria-label="可选择的业务 Key" role="group" aria-busy={busy}>
      {list.map(key => <button key={key.id} type="button" disabled={busy || Boolean(key.unavailableReason)}
        onClick={() => select(key)}>
        <KeyRound size={19} />
        <span><b>{key.name}</b><small>{keyDetails(key)}</small><code>{key.keyPrefix}</code></span>
        {key.unavailableReason ? <em>{key.unavailableReason}</em> : <ChevronRight size={19} />}
      </button>)}
      {!list.length && <p role="status">{workspace.keys.length ? "没有匹配的 Key" : "暂无业务 Key，请在工作台创建或联系企业管理员授权。"}</p>}
    </div>
    <p className="loginSecurityNote"><ShieldCheck size={18} />无需填写完整密钥。本标签页会记住选择，并加密暂存待确认的生成和识别请求。提交可能产生费用。</p>
    <div className="studioLinks"><a href="/workspace/app/?view=keys">查看 API Keys</a>
      <button type="button" disabled={busy} onClick={session.retry}>刷新列表</button>
    </div>
  </section>;

  return <section className="loginCard" aria-labelledby="login-title">
    <h1 id="login-title">{LOCAL_LAB ? "本机模型测试" : "使用业务 Key"}</h1>
    <p>{LOCAL_LAB ? "请使用本机工作台生成的测试密钥，勿填生产密钥。" :
      `首次验证会将 Key 绑定到当前出口 IP，请勿使用服务器专用 Key。验证后进入「${destination}」。生成视频和真实模型测试可能产生费用。`}</p>
    {EMBEDDED && <a className="workspaceSignIn" href={"/workspace/app/?studio=" + view}>登录工作台，直接选择已有 Key <ChevronRight size={16} /></a>}
    <form className="loginForm" onSubmit={event => { event.preventDefault(); select(draft, remember); }}>
      <label className="loginKeyLabel" htmlFor="api-key-login">API Key</label>
      <div className="loginKeyField">
        <KeyRound size={17} />
        <input id="api-key-login" type={show ? "text" : "password"} value={draft} disabled={busy}
          onChange={event => setDraft(event.target.value)} placeholder="vap_live_..." autoComplete="off" spellCheck={false} />
        <button type="button" onClick={() => setShow(!show)} aria-label={show ? "隐藏 API Key" : "显示 API Key"}>{show ? <EyeOff size={16} /> : <Eye size={16} />}</button>
      </div>
      <label className="loginRemember"><input type="checkbox" checked={remember} disabled={busy}
        onChange={event => setRemember(event.target.checked)} />在当前标签页保持连接</label>
      {alert}
      <button className="loginButton" type="submit" disabled={busy || !draft.trim()}>
        {busy ? <><LoaderCircle size={18} className="spin" />正在验证</> : EMBEDDED ? "验证并进入" : "登录"}
      </button>
      <p className="loginSecurityNote"><ShieldCheck size={19} />勾选后可在刷新时恢复待确认的生成和识别请求。共用设备请取消勾选，使用后主动断开连接。</p>
    </form>
    {EMBEDDED && <p className="studioLinks"><a href="/workspace/app/?view=keys">创建 API Key</a><a href="/workspace/studio/">返回视频效果</a></p>}
  </section>;
}
