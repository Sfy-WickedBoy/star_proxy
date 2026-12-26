import { useEffect, useRef, useState } from "react";
import { LinkRegular, DownloadRegular } from "@mingcute/react/core-regular";
import { customerApi } from "./api";
import { CopyButton } from "./copy-button";
import { ShieldCheck } from "./icons";
import { friendlyError, timeLabel } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";
import "./mcp-page.css";

const root = "/api/customer/mcp";
const permissions = {
  catalog: ["模型与价格", "查看可用模型、费率和基础状态。"],
  generate: ["生成与任务", "允许付费调用、查看所选 Key 的任务结果及取消任务。"],
  usage_read: ["用量与额度", "读取该 Key 的调用明细、可见费用和个人钱包余额或企业限额。"],
  bill_export: ["月度账单", "查看该 Key 的月度账单摘要，下载 CSV 仍须本人登录。"],
};
type Scope = keyof typeof permissions;
type KeyChoice = { id: string; name: string; project: string | null; bound: boolean; restricted: boolean; bill: boolean };
type Connection = { id: string; keyId: string; client: string | null; scopes: Scope[]; active: boolean; expires: number; redirect: string | null };
type List = { keys: KeyChoice[]; connections: Connection[]; endpoint: string; oauth: boolean };
type Consent = { client: string; redirect: string; scopes: Scope[] };

function keyLabel(key: KeyChoice) {
  return (key.project || "个人") + " · " + key.name + " · " + key.id.slice(-6);
}

function Download({ ticket }: { ticket: string }) {
  const [state, setState] = useState<"ready" | "busy" | "done" | "error">("ready");
  const [error, setError] = useState("");
  async function download() {
    setState("busy");
    try {
      const file = await customerApi<Blob>(root + "/download", { method: "POST", body: JSON.stringify({ ticket }) });
      if (!(file instanceof Blob) || !file.type.startsWith("text/csv")) throw new Error("账单格式异常，请重新申请。");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(file);
      a.download = "星辰-逐笔账单.csv";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
      setState("done");
    } catch (e) {
      setState("error");
      setError(friendlyError(e, "下载未完成，请在连接器重新获取链接。"));
    }
  }
  return <section className="mcpBox">
    <h2>下载逐笔账单</h2>
    <p>文件含财务数据，仅限授权人使用。本链接只能下载一次，请保存在安全位置。</p>
    {state === "done" ? <p role="status">已发起下载，请查看浏览器的下载记录。</p> :
      state === "error" ? <p role="alert">{error}</p> :
      <button className="button primary" disabled={state === "busy"} onClick={() => void download()}>
        <DownloadRegular size={18} />{state === "busy" ? "正在准备…" : "确认下载 CSV"}</button>}
    <a href="/workspace/app/?view=mcp" className="textButton">返回连接管理</a>
  </section>;
}

export function McpPage({ account, member }: { account: string; member?: boolean }) {
  const [request] = useState(() => new URLSearchParams(location.search).get("request"));
  const [ticket] = useState(() => new URLSearchParams(location.hash.slice(1)).get("bill"));
  const pending = !ticket && request !== null;
  const consentPath = pending && /^[0-9a-f]{32}$/.test(request) ? root + "/consents/" + request : null;
  const consent = useCustomerData<Consent>(member ? null : consentPath);
  const list = useCustomerData<List>(member || ticket ? null : root + "/connections");
  const [keyId, setKeyId] = useState("");
  const [chosen, setChosen] = useState<Scope[]>(["catalog"]);
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [disconnect, setDisconnect] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(() => new URLSearchParams(location.search).get("resume") === "bill"
    ? "已登录。请重新打开连接器提供的原账单链接，确认下载。若已过期，请重新申请。" : "");
  const controller = useRef<AbortController | null>(null);
  useEffect(() => {
    if (ticket) history.replaceState(history.state, "", location.pathname + location.search);
    return () => controller.current?.abort();
  }, [ticket]);
  const keys = list.data?.keys ?? [];
  const selected = keys.find(k => k.id === keyId);
  const allowed = consent.data?.scopes ?? Object.keys(permissions) as Scope[];
  const selection = { key_id: keyId, scopes: chosen.filter(p => allowed.includes(p) && (p !== "bill_export" || selected?.bill)) };

  async function action(kind: "approve" | "deny" | "create" | "disconnect") {
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    const current = new AbortController();
    controller.current = current;
    const signal = current.signal;
    try {
      if (kind === "disconnect") {
        await customerApi(root + "/connections/" + encodeURIComponent(disconnect), { method: "DELETE", signal });
        setDisconnect("");
        setNotice("连接已断开，原业务 Key 仍可使用。");
        list.reload();
      } else if (kind === "create") {
        const issued = await customerApi<{ secret: string }>(root + "/connections", {
          method: "POST", signal, body: JSON.stringify(selection),
        });
        setSecret("Bearer " + issued.secret);
      } else if (consentPath && consent.data) {
        const result = await customerApi<{ redirect: string }>(consentPath, {
          method: "POST", signal, body: JSON.stringify({ selection: kind === "approve" ? selection : null }),
        });
        const destination = new URL(result.redirect);
        const registered = new URL(consent.data.redirect);
        if (destination.protocol !== "https:" || destination.origin !== registered.origin ||
          destination.pathname !== registered.pathname || destination.username || destination.password ||
          destination.hash || (registered.search && !destination.search.startsWith(registered.search + "&"))) {
          throw new Error("回调地址与授权请求不一致，请重新连接。");
        }
        if (!signal.aborted) window.location.replace(destination.href);
      }
    } catch (e) {
      if (!signal.aborted) setError(friendlyError(e, "操作未完成，请核对连接记录。"));
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }

  if (member) return <section className="standardPage"><h1>连接豆包</h1><p>项目子用户不能转授权，请联系企业负责人。</p></section>;
  return <section className="standardPage mcpPage">
    <header><h1>{pending ? "确认应用授权" : "连接豆包"}</h1>
      <p className="pageSubtitle">当前账号 · {account}</p>
    </header>
    {ticket ? <Download ticket={ticket} /> :
      pending && !consentPath ? <p role="alert">授权请求格式无效，请从客户端重新连接。</p> :
      list.error || consent.error ? <div className="inlineError" role="alert">{consent.error || list.error}
        <button className="textButton" onClick={() => { if (consent.error) consent.reload(); else list.reload(); }}>重新加载</button></div> :
      list.loading || consent.loading || !list.data ? <p role="status">正在核对连接权限…</p> :
      <>
        {error && <div className="inlineError" role="alert">{error}</div>}
        {notice && <div className="inlineNotice" role="status">{notice}</div>}
        {secret ? <section className="mcpBox mcpSecret" aria-label="一次性凭证">
          <h2>保存专用 Key</h2>
          <p>以下 Authorization 值只显示一次。只粘贴到连接器的请求头设置中，请勿发到对话里。</p>
          <code>{secret}</code><CopyButton value={secret} label="复制 Authorization 值" />
          <p>服务地址</p><code>{list.data.endpoint}</code><CopyButton value={list.data.endpoint} label="复制服务地址" />
          <button className="button primary" onClick={() => {
            setSecret(""); setChosen(["catalog"]); setKeyId(""); list.reload();
          }}>已保存，关闭</button>
        </section> : <div className="mcpGrid">
          <section className="mcpBox">
            <h2>{pending ? "选择要授予的权限" : "创建 MCP 专用 Key"}</h2>
            {consent.data && <div className="mcpIdentity">
              <b>申请应用 · {consent.data.client}</b>
              <span>回调域名</span><strong>{new URL(consent.data.redirect).host}</strong>
              <code>{consent.data.redirect}</code>
              <p>名称由应用自行填写。仅在你主动发起连接且信任上述域名时同意。</p>
            </div>}
            {!keys.length ? <p>暂无可授权的有效 Key。请先在 <a href="/workspace/app/?view=keys">API Keys</a> 申请或创建。</p> :
              <><label className="mcpSelect">业务 Key
                <select value={keyId} disabled={busy} onChange={e => { setKeyId(e.target.value); setChosen(["catalog"]); }}>
                  <option value="">请选择用于连接的 Key</option>
                  {keys.map(k => <option key={k.id} value={k.id}>{keyLabel(k)}</option>)}
                </select>
              </label>
              {selected && <p className="mcpWarning">{selected.bound ? "该 Key 已绑定出口 IP，连接器必须从相同 IP 访问。" :
                "首次连接将绑定连接器的出口 IP，建议单独申请 Key，避免影响其他应用。"}
                {selected.restricted && " 当前 Key 还设置了 IP 白名单。"}</p>}
              <div className="mcpScopes">{allowed.map(scope => {
                const blocked = scope === "bill_export" && !selected?.bill;
                return <label key={scope}>
                  <input type="checkbox" disabled={scope === "catalog" || blocked || !selected || busy}
                    checked={selection.scopes.includes(scope)}
                    onChange={e => setChosen(e.target.checked ? [...chosen, scope] : chosen.filter(s => s !== scope))} />
                  <span><b>{permissions[scope][0]}</b><small>{blocked && selected ? "企业账单需要完整项目授权。" : permissions[scope][1]}</small></span>
                </label>;
              })}</div></>}
            <div className="mcpActions">
              {pending && <button className="button" disabled={busy} onClick={() => void action("deny")}>拒绝</button>}
              <button className="button primary" disabled={!selected || busy} onClick={() => void action(pending ? "approve" : "create")}>
                {busy ? "正在处理…" : pending ? "同意并返回应用" : "创建专用 Key"}</button>
            </div>
          </section>
          <aside className="mcpBox mcpHelp">
            {pending ? <><ShieldCheck size={26} /><h2>授权前请确认</h2>
              <p>应用将按你选择的范围直接访问星辰。生成权限允许该应用使用你的额度并产生费用。</p>
              <p>授权最长 30 天，可在「连接豆包」随时断开。应用不会收到原始业务 Key。</p></> :
            <><LinkRegular size={26} /><h2>在豆包工作中配置</h2>
              <ol><li>新增自定义连接器，选择 Streamable HTTP，粘贴服务地址。</li>
                <li>{list.data.oauth && "使用 OAuth 时按提示登录授权。"}手动配置时，创建专用 Key，将完整值填入 Authorization 请求头。</li>
                <li>连接后试问「列出我可用的模型和价格」。查询目录不产生推理费用。</li></ol>
              <code>{list.data.endpoint}</code><CopyButton value={list.data.endpoint} label="复制服务地址" />
              <p>专用 Key 最长有效 90 天。两种接入都沿用所选 Key 的额度、来源和模型限制。</p></>}
          </aside>
        </div>}
        {!pending && !secret && <section className="mcpBox">
          <h2>已连接应用</h2>
          {!list.data.connections.length && <p>暂无连接。创建后可在这里查看权限和断开连接。</p>}
          {list.data.connections.map(item => {
            const key = keys.find(k => k.id === item.keyId);
            return <article className="mcpRow" key={item.id}>
              <div><b>{item.client || "专用 Key"} · {item.id.slice(-6)}</b>
                {item.redirect && <p>{new URL(item.redirect).host}</p>}
                <p>{key ? keyLabel(key) : "原 Key 不可用"} · {item.scopes.map(s => permissions[s][0]).join("、")}</p>
                <p>{item.active ? "到期时间 " + timeLabel(new Date(item.expires * 1000).toISOString()) : "已失效"}</p>
              </div>
              {disconnect === item.id ? <div className="mcpActions"><span>立即撤销这条连接？</span>
                <button className="button" disabled={busy} onClick={() => setDisconnect("")}>取消</button>
                <button className="quietDanger" disabled={busy} onClick={() => void action("disconnect")}>确认断开</button>
              </div> : <button className="quietDanger" disabled={busy} onClick={() => setDisconnect(item.id)}>断开连接</button>}
            </article>;
          })}
        </section>}
      </>}
  </section>;
}
