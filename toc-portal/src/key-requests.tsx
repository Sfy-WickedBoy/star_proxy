import { useEffect, useRef, useState, type FormEvent } from "react";
import { CustomerApiError, customerApi } from "./api";
import { BadgeCheck, KeyRound, ShieldCheck } from "./icons";
import { CopyButton } from "./copy-button";
import { KeyDialog } from "./key-access";
import { friendlyError } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";
import "./key-requests.css";

const path = "/api/customer/key-requests";
const labels = { personal_key: "个人 Key", enterprise_key: "企业增发", enterprise_first: "企业首次接入", credit: "试用额度" };
const statuses = {
  pending: "待审核", preparing: "待配置", needs_info: "待补充", approved: "待领取", issued: "已领取",
  granted: "已入账", withdrawn: "已撤回", rejected: "未通过", expired: "已过期", invalidated: "已失效",
};
type Kind = keyof typeof labels;
type Item = {
  newProject?: boolean; id: string; kind: Kind; status: keyof typeof statuses; revision: number; name: string; purpose: string;
  company: string | null; projectName: string | null; allowedIps: string[]; days: number | null;
  approvedDays: number | null; approvedQps: number | null; amountYuan: string | null; approvedYuan: string | null;
  message: string | null; claimDeadline: number | null; updatedAt: number; unread: boolean;
};
type Page = { requests: Item[]; hasMore: boolean; passwordRequired: boolean; unread: number };
type Editor = { action: "submit"; kind: Kind; company?: string } | { action: "supplement" | "claim" | "withdraw"; item: Item };
type Props = {
  company?: string; mode: "enterprise" | "personal" | "first"; project?: string; email?: string;
  unread?: number; canApplyFirst?: boolean; onChanged?: () => void; onIssued?: () => void;
};
const time = (seconds: number) => new Date(seconds * 1000).toLocaleString("zh-CN", {
  month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", year: "numeric",
});

function newNonce() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (v) => v.toString(16).padStart(2, "0")).join("");
}

function RequestEditor({ editor, email, project, passwordRequired, close, done, reload }: {
  editor: Editor; email?: string; project?: string; passwordRequired: boolean;
  close: () => void; done: (message: string, secret?: string) => void; reload: () => void;
}) {
  const item = editor.action === "submit" ? null : editor.item;
  const kind = editor.action === "submit" ? editor.kind : editor.item.kind;
  const company = editor.action === "submit" ? editor.company : item?.newProject ? item.company : undefined;
  const [nonce] = useState(newNonce);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const [error, setError] = useState("");
  const claim = editor.action === "claim";
  const write = editor.action === "submit" || editor.action === "supplement";
  const credit = kind === "credit";
  const enterprise = kind.startsWith("enterprise");
  const title = { submit: company ? "申请新项目和首把 Key" : "申请" + labels[kind], supplement: "补充申请资料", claim: "验证并领取 Key", withdraw: "撤回申请" }[editor.action];
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (locked.current) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    const field = (name: string) => String(values.get(name) ?? "").trim();
    const ips = field("networks").split(/[\s,，]+/u).filter(Boolean);
    if (write && (!field("name") || !field("purpose") || (enterprise && !ips.length))) {
      setError("请补充名称、用途和必填的出口 IP。");
      return;
    }
    const data = {
      ...(item ? { revision: item.revision } : { kind, nonce, newProject: company ? true : undefined, projectName: kind === "enterprise_key" ? project : undefined }),
      ...(write ? {
        name: field("name"), purpose: field("purpose"), company: company || field("company") || undefined,
        days: credit ? undefined : Number(field("days")), allowedIps: credit ? undefined : ips,
        amountYuan: field("amount") || undefined,
      } : {}),
      ...(claim && passwordRequired ? { currentPassword: values.get("currentPassword") } : {}),
    };
    setError(""); locked.current = true; setBusy(true);
    try {
      const url = item ? path + "/" + encodeURIComponent(item.id) + "/" + editor.action : path;
      const result = await customerApi<{ secret?: string; requests?: Item[] }>(url, {
        method: "POST", body: JSON.stringify(data),
      });
      if (claim && !result.secret) throw new Error("未收到密钥，请刷新申请记录并核对领取状态。");
      done(claim ? "" : editor.action === "withdraw" ? "申请已撤回。" : result.requests?.length === 2
        ? "已提交两份申请。Key 和试用额度将分别审核。" : "申请已提交，可在下方查看进度。", result.secret);
    } catch (caught) {
      const api = caught instanceof CustomerApiError;
      if (api && caught.status === 409) reload();
      setError(api && caught.status === 422 && caught.code === "request_failed"
        ? "请核对填写内容，使用单行文字，勿填凭据或链接。请使用有效的 IP 或 CIDR 和正数额度。"
        : claim && !api ? "领取结果暂不确定。请刷新记录，已领取但未保存时请停用或联系管理员轮换。"
        : friendlyError(caught, "请求失败，请稍后再试。"));
    } finally {
      if (claim) form.reset();
      locked.current = false; setBusy(false);
    }
  }
  return <KeyDialog titleId="request-title" closeLabel="关闭申请窗口" busy={busy} onClose={close}>
    <h2 id="request-title">{title}</h2>
    <p>{company ? company + " · 审批通过并领取后，新项目归入本企业，可单独分配给子用户。" : item ? item.name + " · " + labels[kind] : kind === "enterprise_key" ? "当前项目 · " + project
      : kind === "enterprise_first" ? "企业负责人 · " + email
      : credit ? "审批后直接计入个人钱包。" : "开通后与现有 Key 共享账户额度。"}</p>
    {item?.message && <p className="requestNote">管理员回复 · {item.message}</p>}
    <form className="accessEditor requestForm" onSubmit={(event) => void submit(event)}>
      {write ? <>
        {kind === "enterprise_first" && !company && <label>企业全称<input name="company" required maxLength={100} defaultValue={item?.company ?? ""} /></label>}
        <label>{credit ? "申请名称" : "Key 名称"}<input name="name" required maxLength={64} defaultValue={item?.name} placeholder="例如 生产服务" /></label>
        <label>用途说明<input name="purpose" required maxLength={160} defaultValue={item?.purpose} placeholder="说明使用场景和预计用量" /></label>
        {!credit && <>
          <label>有效天数（1 至 365）<input name="days" type="number" min={1} max={365} required defaultValue={item?.days ?? 30} /></label>
          <label>出口 IP 或 CIDR{!enterprise && "（选填）"}
            <textarea name="networks" required={enterprise} rows={2} maxLength={4096} spellCheck={false} autoCapitalize="none"
              defaultValue={item?.allowedIps.join("\n")} placeholder="每行一个，例如 192.0.2.10" />
          </label>
          <p>每把 Key 只能绑定一个出口 IP。填写网段时，仅首个通过验证的地址可用。</p>
        </>}
        {(credit || (kind === "personal_key" && !item)) && <label>{credit ? "试用额度（元）" : "同时申请试用额度（元，选填，单独审批）"}
          <input name="amount" inputMode="decimal" pattern="[0-9]{1,9}(\.[0-9]{1,6})?" maxLength={16} required={credit} defaultValue={item?.amountYuan ?? ""} />
        </label>}
        <p>请勿填写密钥、密码或链接。{enterprise && "管理员将核验企业主体、负责人及项目权限。"}</p>
      </> : claim ? <>
        <p>有效期最长 {item?.approvedDays} 天{item?.approvedQps ? " · 每模型 " + item.approvedQps + " QPS" : ""}。完整 Key 只在本次领取时显示，请在可信设备上操作。</p>
        {passwordRequired ? <label>当前登录密码<input type="password" name="currentPassword" autoComplete="current-password" maxLength={128} required /></label>
          : <p>请在获批后重新登录，并于 5 分钟内完成领取。</p>}
      </> : <p>撤回后此申请将关闭，待领取的授权也会立即失效。</p>}
      {error && <div role="alert" className="inlineError">{error}</div>}
      <div className="accessActions"><button type="button" className="button" onClick={close} disabled={busy}>取消</button>
        <button className="button primary" disabled={busy}>{busy ? "正在处理…" : write ? "提交申请" : claim ? "确认领取" : "确认撤回"}</button></div>
    </form>
  </KeyDialog>;
}

export function RequestCenter({ company, mode, project, email, unread = 0, canApplyFirst, onChanged, onIssued }: Props) {
  const [open, setOpen] = useState(mode === "first" || unread > 0);
  const [offset, setOffset] = useState(0);
  const [editor, setEditor] = useState<Editor>();
  const [secret, setSecret] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [reading, setReading] = useState(false);
  const space = mode === "personal" ? "personal" : "enterprise";
  const list = useCustomerData<Page>(open ? path + "?space=" + space + "&offset=" + offset : null);
  const kind = mode === "first" ? "enterprise_first" : mode === "enterprise" ? "enterprise_key" : "personal_key";
  const firstIssued = mode === "first" && list.data?.requests.some((item) => item.status === "issued");
  const waiting = (item: Item) => ["pending", "preparing", "needs_info", "approved"].includes(item.status);
  const firstPending = mode === "first" && list.data?.requests.some(waiting);
  useEffect(() => {
    function hide() { setSecret(""); setEditor(undefined); }
    window.addEventListener("pagehide", hide);
    return () => window.removeEventListener("pagehide", hide);
  }, []);
  function edit(next: Editor) { setEditor(next); setError(""); setMessage(""); }
  function reload() {
    setOpen(true); setOffset(0); list.reload(); onChanged?.();
  }
  async function markRead(item: Item) {
    setReading(true); setError("");
    try {
      await customerApi(path + "/" + encodeURIComponent(item.id) + "/read", {
        method: "POST", body: JSON.stringify({ revision: item.revision }),
      });
      list.reload(); onChanged?.();
    } catch (caught) { setError(friendlyError(caught, "更新失败，请刷新。")); }
    finally { setReading(false); }
  }
  function closeSecret() {
    setSecret(""); onIssued?.();
  }
  return <section className="requestCenter" aria-label="开通申请">
    <div className="requestBar">
      {!firstIssued && !firstPending && <button className="button primary" disabled={(mode === "enterprise" && !project) || (mode === "first" && list.loading)}
        onClick={() => edit({ action: "submit", kind })}><KeyRound size={17} />{mode === "enterprise" ? "申请增发" : mode === "first" ? "申请首把 Key" : "申请开通"}</button>}
      {mode === "enterprise" && company && <button className="button"
        onClick={() => edit({ action: "submit", kind: "enterprise_first", company })}>申请新项目</button>}
      {mode === "personal" && <button className="button" onClick={() => edit({ action: "submit", kind: "credit" })}>申请额度</button>}
      {canApplyFirst && <button className="textButton" onClick={() => edit({ action: "submit", kind: "enterprise_first" })}>企业首次接入</button>}
      {mode === "first" && (firstIssued || firstPending) && <b>我的申请</b>}
      {open && list.data && unread > list.data.unread && <span role="status">有新进展，请刷新查看。</span>}
      {mode !== "first" && <button className="textButton requestToggle" aria-expanded={open} aria-controls="my-requests"
        onClick={() => { setOpen(!open); setMessage(""); }}>我的申请{unread > 0 && <span className="requestBadge">{unread}</span>}</button>}
      {open && <button className="textButton" disabled={list.loading} onClick={() => { reload(); setError(""); setMessage(""); }}>刷新进度</button>}
    </div>
    {message && <p role="status" className="requestNote">{message}</p>}
    {error && <p role="alert" className="inlineError">{error}</p>}
    {open && <div id="my-requests">
      {list.loading ? <p role="status">正在读取申请…</p> : list.error ? <p role="alert">{list.error} 请刷新进度重试。</p>
        : list.data?.requests.length === 0 ? <p>还没有申请。提交后，可在这里补充资料、撤回或领取。</p>
        : list.data?.requests.map((item) => <article key={item.id} className="requestItem">
          <div className="requestDetails">
            <div><b>{item.name}</b><span className={"requestStatus " + item.status}>{item.status === "rejected" && item.approvedDays ? "授权已撤销" : statuses[item.status]}</span>{item.unread && <span className="requestDot" aria-label="未读" />}</div>
            <p>{item.newProject ? "企业新项目" : labels[item.kind]}{item.company && " · " + item.company}{item.projectName && " · " + item.projectName}
              {item.days ? " · " + (item.approvedDays ? "获批最多 " + item.approvedDays : "申请 " + item.days) + " 天" : " · ¥" + (item.approvedYuan || item.amountYuan)}
              {" · " + time(item.updatedAt)}</p>
            <p>{item.purpose}{item.allowedIps.length > 0 && " · " + item.allowedIps.join("、")}</p>
            {item.message && <p className="requestNote">管理员回复 · {item.message}</p>}
            {item.claimDeadline && <p className="requestDeadline">请在 {time(item.claimDeadline)} 前领取，逾期需重新申请。</p>}
            {item.kind === "enterprise_first" && !item.newProject && item.status === "issued" && <p>请退出后从工作台登录，使用该邮箱查看企业项目。</p>}
            {(item.status === "expired" || item.status === "invalidated") && <p>授权已结束。如仍需开通，请重新申请。</p>}
          </div>
          <div className="requestActions">
            {item.status === "approved" && <button className="button primary" onClick={() => edit({ action: "claim", item })}>领取 Key</button>}
            {item.status === "needs_info" && <button className="button" onClick={() => edit({ action: "supplement", item })}>补充资料</button>}
            {waiting(item) && <button className="textButton" onClick={() => edit({ action: "withdraw", item })}>撤回</button>}
            {item.unread && <button className="textButton" disabled={reading} onClick={() => void markRead(item)}>标为已读</button>}
          </div>
        </article>)}
      {(offset > 0 || list.data?.hasMore) && <div className="eventPager">
        <button className="textButton" disabled={!offset || list.loading} onClick={() => setOffset(offset - 20)}>上一页</button>
        <button className="textButton" disabled={!list.data?.hasMore} onClick={() => setOffset(offset + 20)}>下一页</button>
      </div>}
    </div>}
    {editor && <RequestEditor editor={editor} email={email} project={project} passwordRequired={list.data?.passwordRequired ?? true}
      close={() => setEditor(undefined)} reload={reload} done={(result, value) => {
        setEditor(undefined); setMessage(result); setSecret(value ?? ""); reload();
      }} />}
    {secret && <KeyDialog titleId="secret-title" onClose={closeSecret}>
      <div className="secretIcon"><BadgeCheck size={24} /></div>
      <h2 id="secret-title">保存 API Key</h2>
      <p>完整 Key 只显示一次。请立即复制到服务端的安全配置中。</p>
      <div className="secretValue"><code>{secret}</code><CopyButton value={secret} label="复制完整 API Key" iconOnly /></div>
      <button className="button primary secretDone" onClick={closeSecret}><ShieldCheck size={16} />已安全保存</button>
    </KeyDialog>}
  </section>;
}
