"use client";

import { Plus, RefreshCw, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { AdminApiError, type AdminApi } from "./admin-api";
import DialogBackdrop from "./dialog-backdrop";
import "./ark-bill-accounts.css";

const path = "/api/internal/volcengine/bill-accounts";
type Channel = { id: string; projectName: string; name: string };
type Account = { ownerId: string; enabled: boolean; mappings: { channelId: string; resourceIds: string[] }[] };
type Config = {
  revision: string; origin: "none" | "console" | "environment"; configuration: "ready" | "disabled" | "invalid";
  channels: Channel[]; accounts: Account[];
};
const titles = { create: "添加分账账号", update: "编辑分账账号", enable: "启用账号", disable: "停用账号", delete: "删除账号", test: "测试连接" };
type Operation = { action: keyof typeof titles; account?: Account };

function problem(err: unknown) {
  if (!(err instanceof AdminApiError)) return "操作失败，请刷新后重试。";
  if (err.code === "super_admin_required") return "只有超级管理员可以配置火山分账。";
  if (err.status >= 500 && !err.code.startsWith("ark_bill_")) return "暂时无法访问分账配置，请稍后重试。";
  return err.message;
}

function channelName(channel: Channel) {
  return [channel.projectName, channel.name, channel.id].join(" · ");
}

function AccountDialog({ adminApi, config, operation, onClose, onSaved }: {
  adminApi: AdminApi; config: Config; operation: Operation; onClose: () => void; onSaved: (next: Config) => void;
}) {
  const { action, account } = operation;
  const editing = action === "create" || action === "update";
  const [directOnly, setDirectOnly] = useState(account ? !account.mappings.length :
    !config.channels.some(c => !config.accounts.some(a => a.mappings.some(m => m.channelId === c.id))));
  const [rows, setRows] = useState(() => account?.mappings.length ? account.mappings.map(m => ({
    channelId: m.channelId, resources: m.resourceIds.join(", "),
  })) : [{ channelId: "", resources: "" }]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [stale, setStale] = useState(false);
  const sending = useRef(false);
  const taken = new Set(config.accounts.filter(a => a !== account).flatMap(a => a.mappings.map(m => m.channelId)));
  const channels = config.channels.filter(c => !taken.has(c.id));
  const disabled = busy || stale;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending.current || stale) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const testing = action === "test" || (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "test";
    const ownerId = account?.ownerId ?? String(data.get("ownerId") ?? "").trim();
    const ak = String(data.get("ak") ?? "").trim();
    const sk = String(data.get("sk") ?? "").trim();
    setNotice("");
    setError("");
    if (!/^[1-9][0-9]{0,18}$/.test(ownerId)) return setError("请填写数字形式的费用归属账号 ID。");
    if ((!account && !ak) || Boolean(ak) !== Boolean(sk)) return setError("请同时填写只读 AK 和 SK。");
    if (editing && !testing && !account && config.accounts.some(a => a.ownerId === ownerId)) {
      return setError("该账号已存在，请编辑已有账号。");
    }
    const mappings = directOnly ? [] : rows.map(row => ({
      channelId: row.channelId, resourceIds: row.resources.split(/[\s,，]+/).filter(Boolean),
    }));
    if (editing && !testing) {
      if (mappings.some(m => !channels.some(c => c.id === m.channelId) || !m.resourceIds.length)) {
        return setError("请为每一行选择国内方舟渠道并填写资源 ID。");
      }
      const ids = mappings.flatMap(m => m.resourceIds);
      if (ids.some(id => !/^[A-Za-z0-9_.:-]{1,160}$/.test(id) || id.startsWith("vap_live_") || id === ak || id === sk)) {
        return setError("请填写方舟 API Key 的资源 ID，切勿输入密钥。");
      }
      if (new Set(ids).size !== ids.length || new Set(mappings.map(m => m.channelId)).size !== mappings.length) {
        return setError("渠道和资源 ID 不能重复。同一渠道的多个资源 ID 请填在一行。");
      }
    }
    const body = JSON.stringify({
      revision: config.revision, action: testing ? "test" : action, ownerId,
      ...(ak && { ak, sk }), ...(editing && !testing && { mappings, enabled: data.has("enabled") }),
      currentPassword: data.get("currentPassword"), totpCode: data.get("totpCode"),
    });
    for (const name of ["currentPassword", "totpCode"]) (form.elements.namedItem(name) as HTMLInputElement).value = "";
    sending.current = true;
    setBusy(true);
    try {
      const result = await adminApi(path, { method: "POST", body });
      if (testing) {
        setNotice((result.hasData ? "查询成功，已读到分账记录。" : "查询成功，前天暂无分账记录。") +
          (editing ? "配置尚未保存，请使用下一组动态验证码保存。" : ""));
      } else {
        onSaved(result as unknown as Config);
      }
    } catch (err) {
      setError(problem(err));
      if (err instanceof AdminApiError && err.code === "ark_bill_conflict") setStale(true);
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  return <DialogBackdrop>
    <section className="modal billAccountDialog" role="dialog" aria-modal="true" aria-labelledby="bill-account-title">
      <header><h2 id="bill-account-title">{titles[action]}</h2>
        <button aria-label="关闭" disabled={busy} onClick={onClose}><X size={18} /></button>
      </header>
      <form className="stackForm" autoComplete="off" onSubmit={submit} aria-busy={busy}>
        {account ? <strong>费用归属账号 {account.ownerId}</strong> :
          <label>费用归属账号 ID<input name="ownerId" inputMode="numeric" maxLength={19} required disabled={disabled}
            placeholder="填写火山账号的数字 ID" onChange={() => setNotice("")} /></label>}
        {editing && <>
          <div className="billAccountPair">
            {["AK", "SK"].map(key => <label key={key}>只读 {key}
              <input name={key.toLowerCase()} type="password" autoComplete="new-password" maxLength={256}
                disabled={disabled} required={!account} placeholder={account ? "留空保留已保存凭证" : "只读 IAM 用户的 " + key}
                onChange={() => setNotice("")} />
            </label>)}
          </div>
          <p>凭证加密保存，不会回显。轮换时请同时填写 AK 和 SK。</p>
          <label className="billEnabled"><input type="checkbox" checked={directOnly} disabled={disabled}
            onChange={e => setDirectOnly(e.target.checked)} />仅同步直连官 Key，不映射本地渠道</label>
          {directOnly ? <p>直连资源请在「官 Key 与分账」登记。保存后该账号的本地渠道映射将清空。</p> : <>
          <div className="billAccountLine"><strong>渠道映射</strong>
            <button type="button" className="secondary" disabled={disabled || rows.length >= channels.length}
              onClick={() => setRows([...rows, { channelId: "", resources: "" }])}><Plus size={14} />添加渠道</button>
          </div>
          <p>请填方舟 API Key 管理页的资源 ID，切勿填密钥。多个 ID 用逗号分隔，换密钥时保留旧 ID。</p>
          {rows.map((row, i) => <div className="billMapping" key={i}>
            <label>国内方舟渠道<select disabled={disabled} value={row.channelId}
              onChange={e => setRows(rows.map((r, j) => j === i ? { ...r, channelId: e.target.value } : r))}>
              <option value="">选择项目和渠道</option>
              {row.channelId && !channels.some(c => c.id === row.channelId) &&
                <option disabled value={row.channelId}>渠道已失效，请重新选择</option>}
              {channels.map(c => <option key={c.id} value={c.id} disabled={rows.some((r, j) => j !== i && r.channelId === c.id)}>
                {channelName(c)}
              </option>)}
            </select></label>
            <label>API Key 资源 ID<input value={row.resources} disabled={disabled} spellCheck={false}
              onChange={e => setRows(rows.map((r, j) => j === i ? { ...r, resources: e.target.value } : r))} /></label>
            <button type="button" className="iconButton" aria-label={"移除渠道 " + (i + 1)} disabled={disabled || rows.length === 1}
              onClick={() => setRows(rows.filter((_, j) => j !== i))}><Trash2 size={15} /></button>
          </div>)}
          </>}
          <label className="billEnabled"><input type="checkbox" name="enabled" defaultChecked={account?.enabled ?? true}
            disabled={disabled} />启用此账号的分账同步</label>
        </>}
        {action === "delete" && <p role="alert">确认删除该账号的凭证和全部渠道映射？已同步的历史对账结果会保留。</p>}
        {action === "disable" && <p>停用后将跳过此账号，后续对账不再包含该账号的费用。凭证和映射会保留。</p>}
        {action === "enable" && <p>启用后，后台将使用已保存的凭证和渠道映射自动同步分账。</p>}
        {(editing || action === "test") && <p>测试连接只查询前天的一条分账记录，不保存修改或校验渠道映射。</p>}
        <div className="billAccountPair">
          <label>超级管理员当前密码<input type="password" autoComplete="current-password" name="currentPassword"
            required maxLength={128} disabled={disabled} /></label>
          <label>TOTP 动态验证码<input name="totpCode" inputMode="numeric" autoComplete="one-time-code"
            pattern="[0-9]{6}" required maxLength={6} disabled={disabled} /></label>
        </div>
        {error && <div className="formError" role="alert">{error}</div>}
        {notice && <div className="note" role="status">{notice}</div>}
        <div className="modalActions">
          <button type="button" className="secondary" onClick={onClose} disabled={busy}>取消</button>
          {editing && <button type="submit" value="test" className="secondary" disabled={disabled}>测试连接</button>}
          <button type="submit" className={action === "delete" ? "danger" : "primary"} disabled={disabled}>
            {busy ? "正在处理…" : editing ? "保存配置" : titles[action]}
          </button>
        </div>
      </form>
    </section>
  </DialogBackdrop>;
}

export default function ArkBillAccounts({ adminApi }: { adminApi: AdminApi }) {
  const [config, setConfig] = useState<Config>();
  const [operation, setOperation] = useState<Operation>();
  const [reload, setReload] = useState(0);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void adminApi(path, { signal: controller.signal }).then(result => {
      if (!controller.signal.aborted) setConfig(result as unknown as Config);
    }).catch(err => {
      if (!controller.signal.aborted) setError(problem(err));
    });
    return () => controller.abort();
  }, [adminApi, reload]);

  const available = config?.channels.some(c => !config.accounts.some(a => a.mappings.some(m => m.channelId === c.id)));
  const locked = config?.origin === "console" && config.configuration === "invalid";
  return <section className="panel billAccounts" aria-label="火山分账账号">
    <div className="billAccountLine">
      <h3>分账账号{config && " · " + config.accounts.filter(a => a.enabled).length + " 个已启用"}</h3>
      <div className="billAccountButtons">
        <button className="secondary" disabled={!config && !error} onClick={() => {
          setConfig(undefined); setNotice(""); setError(""); setReload(reload + 1);
        }}><RefreshCw size={15} />刷新</button>
        <button className="primary" disabled={!config || locked} onClick={() => setOperation({ action: "create" })}>
          <Plus size={15} />添加分账账号
        </button>
      </div>
    </div>
    <p>先在火山引擎<a href="https://console.volcengine.com/finance/bill/split-bill" target="_blank" rel="noreferrer">开通分账账单</a>，选择
      <code> apikey_id </code>分拆维度，再给专用 IAM 用户授予 <code>BillingCenterBillReadOnlyAccess</code> 账单只读权限。</p>
    {error && <div className="formError" role="alert">{error}</div>}
    {!config && !error && <p role="status">正在读取分账配置…</p>}
    {notice && <p className="note" role="status">{notice}</p>}
    {config && <>
      {config.origin === "environment" && <p className="note">当前使用服务器环境变量。首次保存后全部分账账号由控制台管理，删除或停用后不会自动恢复旧配置。</p>}
      {config.configuration === "invalid" && <p role="alert" className="formError">{locked ?
        "分账配置无法解密，请核对供应商加密密钥和备份。" : "旧配置格式有误，请核对服务器配置或在此重新添加账号。"}</p>}
      {!locked && !available && <p className="note">{config.channels.length ? "所有国内方舟渠道均已绑定，可编辑已有账号。" :
        "暂无国内方舟渠道。可先添加直连官 Key 账号，或在「供应商渠道」中创建渠道。"}</p>}
      {!locked && !config.accounts.length && <p className="emptyRow">尚未添加分账账号，自动同步未启用。</p>}
      {config.accounts.map(a => <article key={a.ownerId}>
        <div className="billAccountLine">
          <h4>归属账号 {a.ownerId} <span data-enabled={a.enabled}>{a.enabled ? "已启用" : "已停用"}</span></h4>
          <div className="billAccountButtons">
            {(["test", "update", a.enabled ? "disable" : "enable", "delete"] as const).map(action =>
              <button key={action} className="secondary" onClick={() => setOperation({ action, account: a })}>
                {titles[action]}
              </button>)}
          </div>
        </div>
        {!a.mappings.length && <small>仅同步直连官 Key</small>}
        {a.mappings.map(m => {
          const c = config.channels.find(c => c.id === m.channelId);
          return <div key={m.channelId} className="billAccountLine">
            <span>{c ? channelName(c) : "渠道已失效 · " + m.channelId}</span>
            <small>{m.resourceIds.length} 个资源 ID</small>
          </div>;
        })}
      </article>)}
      {operation && <AccountDialog config={config} operation={operation} adminApi={adminApi}
        onClose={() => setOperation(undefined)} onSaved={next => {
          setConfig(next); setOperation(undefined); setNotice(titles[operation.action] + "成功。配置已生效，历史日期可在「火山对账」手动同步。");
        }} />}
    </>}
  </section>;
}
