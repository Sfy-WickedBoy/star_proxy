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
  generate: ["生成与任务", "在豆包直接调用已开通的模型，使用此 Key 的额度并可能扣费。也可查看任务结果和取消任务。"],
  reference_upload: ["参考素材上传", "需先勾选生成。允许上传到公开链接存储并查看该 Key 已上传的图片，占用上传与存储额度。"],
  usage_read: ["用量与额度", "读取该 Key 的调用明细、可见费用和个人钱包余额或企业限额。"],
  bill_export: ["月度账单", "查看该 Key 的月度账单摘要，下载 CSV 仍须本人登录。"],
};
type Scope = keyof typeof permissions;
type KeyChoice = { id: string; name: string; project: string | null; bound: boolean; restricted: boolean; bill: boolean };
type Connection = { id: string; keyId: string; client: string | null; scopes: Scope[]; active: boolean; expires: number; redirect: string | null };
type List = { keys: KeyChoice[]; connections: Connection[]; endpoint: string; oauth: boolean };
type Consent = { client: string; redirect: string; scopes: Scope[] };
type Generation = {
  model_counts: { text: number; image: number; video: number };
  unavailable: Partial<Record<"text" | "image" | "video", string>>;
  video_approval_required: boolean;
};
type Edit = { id: string; action: "disconnect" | "enable" | "disable" };
const sample = "请用星辰的图片模型生成一张日出海报，先告诉我可用型号和价格，等我确认再提交。";

function keyLabel(key: KeyChoice) {
  return (key.project || "个人") + " · " + key.name + " · " + key.id.slice(-6);
}

function GenerationPreview({ item }: { item: KeyChoice }) {
  const { data, error, loading, reload } = useCustomerData<Generation>(root + "/keys/" + encodeURIComponent(item.id) + "/generation");
  if (loading) return <p role="status">正在核对可用模型…</p>;
  if (error || !data?.model_counts) return <div className="inlineError" role="alert">
    {error || "暂时无法核对可用模型。"}<button className="textButton" onClick={reload}>重新检查</button>
  </div>;
  const counts = data.model_counts;
  const labels = { text: "文本", image: "图片", video: "视频" };
  const kinds: (keyof typeof labels)[] = item.project ? ["text", "image", "video"] : ["text", "image"];
  const missing = kinds.filter(kind => !counts[kind] && (kind !== "video" || !data.video_approval_required));
  return <div className="mcpPreview" aria-label="业务 Key 的生成能力" role="group">
    <div><b>当前 Key 可用模型</b><button className="textButton" onClick={reload}>刷新</button></div>
    <ul>{kinds.map(kind => <li key={kind} data-empty={!counts[kind]}>
      <span>{labels[kind]}</span><strong>{counts[kind]}</strong>
    </li>)}</ul>
    {kinds.every(kind => !counts[kind]) && <p className="mcpWarning">暂无可用模型。开通后可继续使用同一条连接。</p>}
    {missing.length > 0 && <p>如需{missing.map(kind => labels[kind]).join("、")}模型，
      {item.project ? "请联系管理员在「项目模型」中检查模型和渠道。" : "请在工作台核对可用模型或联系平台。"}</p>}
    {item.project && data.video_approval_required && <p>视频需企业授权。请到「账号安全」选择对应项目，申请权限升级或查看进度。
      <a href="/workspace/app/?view=security">查看项目权限</a></p>}
  </div>;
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
  const [edit, setEdit] = useState<Edit | null>(null);
  const [preview, setPreview] = useState("");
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
  const selection = { key_id: keyId, scopes: chosen.filter(p => allowed.includes(p) &&
    (p !== "bill_export" || selected?.bill) && (p !== "reference_upload" || chosen.includes("generate"))) };

  async function action(kind: "approve" | "deny" | "create" | "edit") {
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    const current = new AbortController();
    controller.current = current;
    const signal = current.signal;
    try {
      if (kind === "edit" && edit) {
        const url = root + "/connections/" + encodeURIComponent(edit.id);
        if (edit.action === "disconnect") {
          await customerApi(url, { method: "DELETE", signal });
          setNotice("连接已断开，原业务 Key 仍可使用。");
        } else {
          const enabled = edit.action === "enable";
          await customerApi(url + "/generation", { method: "PUT", signal, body: JSON.stringify({ enabled }) });
          setNotice(enabled ? "生成权限已开启。请在豆包刷新工具列表或重新连接，原 Authorization 保持不变。" :
            "生成权限已关闭。原连接的查询权限不变。");
        }
        setEdit(null);
        setPreview("");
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
                const blocked = (scope === "bill_export" && !selected?.bill) ||
                  (scope === "reference_upload" && !selection.scopes.includes("generate"));
                return <label key={scope}>
                  <input type="checkbox" disabled={scope === "catalog" || blocked || !selected || busy}
                    checked={selection.scopes.includes(scope)}
                    onChange={e => setChosen(e.target.checked ? [...chosen, scope] :
                      chosen.filter(s => s !== scope && !(scope === "generate" && s === "reference_upload")))} />
                  <span><b>{permissions[scope][0]}</b><small>{scope === "bill_export" && blocked && selected ? "企业账单需要完整项目授权。" : permissions[scope][1]}</small></span>
                </label>;
              })}</div>
              {selected && allowed.includes("generate") && <GenerationPreview item={selected} />}</>}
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
              <ol><li>想直接创作，选择业务 Key 并勾选「生成与任务」。仅查询模型和价格可保持默认选择。</li>
                <li>新增自定义连接器，服务器名称填 star-proxy，传输类型选 HTTP，粘贴下方服务地址。</li>
                <li>{list.data.oauth && "使用 OAuth 时按提示登录授权。"}手动配置时，创建专用 Key，将完整值填入 Authorization 请求头。</li>
                <li>连接后试问「检查星辰连接，告诉我可以用哪些模型」。无需再配置模型接口。</li></ol>
              <code>{list.data.endpoint}</code><CopyButton value={list.data.endpoint} label="复制服务地址" />
              <h3>试试生成</h3>
              <p>{sample}</p><CopyButton value={sample} label="复制示例" />
              <p>专用 Key 最长有效 90 天。两种接入都沿用所选 Key 的额度、来源和模型限制。</p></>}
          </aside>
        </div>}
        {!pending && !secret && <section className="mcpBox">
          <h2>已连接应用</h2>
          {!list.data.connections.length && <p>暂无连接。创建后可在这里查看权限和断开连接。</p>}
          {!!list.data.connections.length && <p>可让豆包调用 get_account_status，用返回的连接尾号找到对应记录。</p>}
          {list.data.connections.map(item => {
            const key = keys.find(k => k.id === item.keyId);
            const enabled = item.scopes.includes("generate");
            const active = item.active && key;
            const editing = edit?.id === item.id ? edit.action : null;
            return <article className="mcpRow" key={item.id}>
              <div><b>{item.client || "专用 Key"} · {item.id.slice(-6)}</b>
                {item.redirect && <p>{new URL(item.redirect).host}</p>}
                <p>{key ? keyLabel(key) : "原 Key 不可用"} · {item.scopes.map(s => permissions[s][0]).join("、")}</p>
                <p>{item.active ? "到期时间 " + timeLabel(new Date(item.expires * 1000).toISOString()) : "已失效"}</p>
                {active && item.client && !enabled && <p>请从 OAuth 应用重新授权并选择「生成与任务」。</p>}
              </div>
              <div className="mcpActions">
                {active && editing !== "enable" && <button className="textButton" disabled={busy} aria-expanded={preview === item.id}
                  onClick={() => setPreview(preview === item.id ? "" : item.id)}>
                  {preview === item.id ? "收起模型" : "查看可用模型"}</button>}
                {active && !item.client && !editing && <button className="button" disabled={busy}
                  onClick={() => setEdit({ id: item.id, action: enabled ? "disable" : "enable" })}>
                  {enabled ? "关闭生成" : "开启生成"}</button>}
                {!editing && <button className="quietDanger" disabled={busy}
                  onClick={() => setEdit({ id: item.id, action: "disconnect" })}>断开连接</button>}
              </div>
              {key && item.active && (preview === item.id || editing === "enable") && <GenerationPreview item={key} />}
              {editing && <div className="mcpConfirm">
                <p>{editing === "disconnect" ? "立即撤销这条连接？" : editing === "enable" ?
                  "持有此专用 Key 的应用将能调用模型、消耗额度、查看任务结果和取消任务。请确认只将凭证交给了可信应用。" :
                  "关闭后会撤销参考素材上传权限，未提交的报价会失效，这条连接也无法再查看或取消任务。已经提交的任务会继续执行。"}</p>
                <div className="mcpActions">
                  <button className="button" disabled={busy} onClick={() => setEdit(null)}>取消</button>
                  <button className={editing === "enable" ? "button primary" : "quietDanger"} disabled={busy}
                    onClick={() => void action("edit")}>
                    {editing === "disconnect" ? "确认断开" : editing === "enable" ? "确认开启生成" : "确认关闭生成"}</button>
                </div>
              </div>}
            </article>;
          })}
        </section>}
      </>}
  </section>;
}
