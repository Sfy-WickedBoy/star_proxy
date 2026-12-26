"use client";

import { useEffect, useRef, useState } from "react";
import { Download, ExternalLink, Plus, RefreshCw, Search } from "lucide-react";
import type { AdminApi } from "./admin-api";
import { ArkConfirm, ArkDialog, problem, useArkLoad } from "./ark-admin-ui";
import { ConsoleEmptyState, ConsoleLoadingState, ConsolePageHeading } from "./console-ui";

const api = "/api/internal/ark-keys";
const status = { pending: "未到出账期", missing: "待同步", partial: "部分同步", failed: "同步失败", empty: "火山暂无记录", ready: "已同步" };
const checks = { pending: "待核对", matched: "金额一致", different: "有差异", stale: "需重新核对" };
const titles = { register: "登记官 Key", sync: "补拉火山分账", share: "授权客户查账", hide: "撤回查账授权", rename: "修改名称",
  close: "归档官 Key", review: "核对应付金额", details: "分账明细", discard: "撤销误登记" };
const failures: Record<string, string> = {
  scope: "请核对主账号、资源、项目与日期", network: "连接失败", mapping: "请核对渠道和项目",
  amount: "金额或用量格式异常", upstream: "请核对分账开通状态及权限", pagination: "分页不全或重复", invalid: "响应无法校验",
};
type Prices = Record<"original" | "discounted" | "payable", string | null>;
type Detail = Prices & { day: string; model: string; item: string; unit: string; usage: string | null; lines: number; stale: boolean };
type Key = Prices & {
  id: string; label: string; hint: string; ownerId: string; enterpriseId: string; enterpriseName: string;
  cloudProject: string; project: string | null; start: string; end: string | null; shared: boolean; revision: number;
  canDiscard: boolean;
  status: keyof typeof status; review: keyof typeof checks; snapshot: string; syncedAt: number | null;
  expected: string | null; delta: string | null; days: number; dueDays: number; lines: number;
  details: Detail[]; calendar: { day: string; status: keyof typeof status; error?: string }[];
};
type Company = { id: string; name: string; email: string; revision: number; enabled: number; projects: string[] };
type Data = { keys: Key[]; month: string; latest: string; totals: Prices; companies: Company[]; accounts: string[];
  configuration: "disabled" | "invalid" | "ready"; jobs: { day: string; state: string; error?: string }[] };
type Operation = { type: "register" | "sync" } | { type: Exclude<keyof typeof titles, "register" | "sync">; item: Key };
const today = () => new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 10);
const value = (n: string | null) => n ?? "—";
const updated = (stamp: number | null) => stamp ? new Date(stamp * 1000).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false }) : "暂无";

function BillExport({ adminApi, path, month, single = false }: {
  adminApi: AdminApi; path: string; month: string; single?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  async function save() {
    if (busy) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setError("");
    try {
      const { file } = await adminApi(path + "&export=true", { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (!(file instanceof Blob) || !file.size || !file.type.startsWith("text/csv")) {
        throw new Error("未收到有效的分账文件，请刷新重试。");
      }
      const link = document.createElement("a");
      link.href = URL.createObjectURL(file);
      link.download = "方舟官Key-" + month + ".csv";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch (caught) {
      if (!controller.signal.aborted) setError(problem(caught));
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return <div>
    <button className="secondary" type="button" onClick={() => void save()} disabled={busy}>
      <Download size={15} />{busy ? "正在导出…" : single ? "导出 CSV" : "全量 CSV"}
    </button>
    {error && <p className="arkAlert" role="alert">{error}</p>}
  </div>;
}

function RegisterFields({ data, companyId, choose }: { data: Data; companyId: string; choose: (value: string) => void }) {
  const company = data.companies.find(c => c.id === companyId);
  return <>
    <p className="arkNote">在方舟官网签发并交付官 Key 后，复制「资源 ID」列。切勿粘贴 API Key、AK 或 SK。登记后默认仅管理员可见。</p>
    <div className="arkFields">
      <label>费用归属主账号 ID<input name="ownerId" inputMode="numeric" required list="arkOwners" pattern="[1-9][0-9]{0,18}"
        placeholder="费用归属账号数字 ID" defaultValue={data.accounts.length === 1 ? data.accounts[0] : ""} /></label>
      <datalist id="arkOwners">{data.accounts.map(id => <option key={id} value={id} />)}</datalist>
      <label>方舟资源 ID<input name="resourceId" required minLength={3} maxLength={160} placeholder="API Key 管理 → 资源 ID" /></label>
      <label>方舟项目名<input name="cloudProject" required maxLength={64} placeholder="与火山账单 Project 完全一致" /></label>
      <label>客户可见名称<input name="label" required maxLength={64} placeholder="例如 DeepSeek 编剧组" /></label>
      <label>授权企业<select name="enterpriseId" required value={companyId} onChange={e => choose(e.target.value)}>
        <option value="">请选择企业</option>{data.companies.filter(c => c.enabled).map(c =>
          <option key={c.id} value={c.id}>{c.name} · {c.email}</option>)}</select></label>
      <label>归属起日<input type="date" name="start" min="2026-05-01" max={today()} defaultValue={today()} required /></label>
      <label className="arkSpan">关联本地项目<select key={companyId} name="projectName" disabled={!company}>
        <option value="">独立查账 · 仅企业负责人</option>
        {company?.projects.map(p => <option key={p} value={p}>{p} · 含获授权的项目子用户</option>)}</select></label>
    </div>
    <p className="arkSub">同一主账号下的资源只能登记一次。请核对企业和起日，登记后归属固定。关联项目须有整项目授权。</p>
  </>;
}

function DetailDialog({ adminApi, month, item, close }: { adminApi: AdminApi; month: string; item: Key; close: () => void }) {
  const path = api + "?" + new URLSearchParams({ month, keyId: item.id });
  const detail = useArkLoad<Data>(adminApi, path);
  const key = detail.data?.keys[0];
  return <ArkDialog title={item.label + " · " + month + " 分账明细"} wide close={close}>
    {detail.loading && <ConsoleLoadingState label="正在读取分账…" />}
    {detail.error && <p role="alert" className="arkAlert">{detail.error} <button onClick={detail.refresh}>重试</button></p>}
    {key && <div className="arkStack">
      <div className="arkLine"><div><strong>{key.enterpriseName} · {key.cloudProject}</strong>
        <p className="arkSub">主账号 {key.ownerId} · 资源 {key.hint} · 最近成功同步 {updated(key.syncedAt)}</p></div>
        {key.lines > 0 && <BillExport adminApi={adminApi} path={path} month={month} single />}</div>
      <p className="arkNote">已同步 {key.days} / {key.dueDays} 天 · {key.lines} 条火山分账 · 应付 {value(key.payable)} 元
        {key.expected !== null && <> · 核对值 {key.expected} 元 · 差额 {value(key.delta)} 元</>} · {checks[key.review]}</p>
      <div className="arkCalendar" aria-label="按日同步状态">{key.calendar.map(d => <span key={d.day} data-tone={d.status}>
        {d.day.slice(5)} {status[d.status]}{d.error && " · " + (failures[d.error] || "请核查")}</span>)}</div>
      {key.lines > 0 ? <div className="arkTable"><table aria-label="官 Key 日明细">
        <thead><tr>{["日期", "配置名称 / 计费项", "分拆用量", "条数", "原价（元）", "折后（元）", "应付（元）"].map(t => <th key={t}>{t}</th>)}</tr></thead>
        <tbody>{key.details.map((r, i) => <tr key={i}><td>{r.day}{r.stale && <small>沿用上次结果</small>}</td>
          <td>{r.model || "—"}<small>{r.item || "—"}</small></td><td>{r.usage === null ? "—" : r.usage + " " + r.unit}</td>
          <td>{r.lines}</td><td>{r.original}</td><td>{r.discounted}</td><td>{r.payable}</td></tr>)}</tbody>
      </table></div> : <p>{status[key.status]}。缺少上游记录时不计作零元。</p>}
    </div>}
  </ArkDialog>;
}

function EditDialog({ adminApi, data: initial, operation, close }: {
  adminApi: AdminApi; data: Data; operation: Operation; close: (message?: string) => void;
}) {
  // A polling response must not silently replace the enterprise revision under confirmation.
  const [data] = useState(initial);
  const { type } = operation;
  const row = "item" in operation ? operation.item : undefined;
  const [companyId, setCompanyId] = useState(row?.enterpriseId ?? "");
  const company = data.companies.find(c => c.id === companyId);
  const last = new Date(Date.parse(data.month + "-01T00:00:00Z"));
  last.setUTCMonth(last.getUTCMonth() + 1, 0);
  const latest = last.toISOString().slice(0, 10) < data.latest ? last.toISOString().slice(0, 10) : data.latest;
  if (type === "details") return <DetailDialog adminApi={adminApi} month={data.month} item={operation.item} close={close} />;

  async function send(form: FormData) {
    const values = Object.fromEntries(form);
    let path = api;
    let body: Record<string, unknown> = values;
    if (type === "register") {
      body = { ...values, projectName: values.projectName || null, enterpriseRevision: company?.revision };
    } else if (type === "sync") {
      path += "/sync";
    } else if (row) {
      path += "/" + row.id + (type === "review" ? "/review" : "/change");
      body = { ...values, revision: row.revision, ...(type === "review" ? { snapshot: row.snapshot, month: data.month }
        : { operation: type, ...(type === "share" ? { confirmAmounts: form.has("confirmAmounts"), enterpriseRevision: company?.revision } : {}) }) };
    }
    const result = await adminApi(path, { method: "POST", body: JSON.stringify(body) });
    close(type === "sync" ? "已提交 " + result.days + " 天的分账同步，完成后自动刷新。" : titles[type] + "已完成。");
  }
  return <ArkConfirm title={titles[type]} close={close} send={send} disabled={type === "share" && !company?.enabled}>
    {type === "register" && <RegisterFields data={data} companyId={companyId} choose={setCompanyId} />}
    {type === "sync" && <>
      <p className="arkNote">按费用日期补拉所有已配置的火山主账号，同时更新渠道对账。每次最多 31 天，最晚可查 {data.latest}。</p>
      <div className="arkFields"><label>起始日<input type="date" name="start" defaultValue={latest.slice(0, 7) + "-01"} required max={data.latest} /></label>
        <label>结束日<input type="date" name="end" defaultValue={latest} required max={data.latest} /></label></div>
    </>}
    {row && <div><strong>{row.label} · {row.enterpriseName}</strong>
      <p className="arkSub">{row.ownerId} / {row.cloudProject} / {row.hint} · {row.start} 至 {row.end || "今"}</p></div>}
    {type === "share" && <p className="arkNote">企业负责人邮箱 {company?.email}。请在披露前核对邮箱和客户身份。</p>}
    {type === "share" && <label className="arkCheck"><input type="checkbox" name="confirmAmounts" required />
      确认向{row?.project ? "该企业负责人及 " + row.project + " 的获授权子用户" : "该企业负责人"}披露归属期内的火山原价、折后、应付金额和用量明细。</label>}
    {type === "hide" && <p className="arkNote">将停止该企业查看和导出此官 Key 的分账。已下载的文件无法收回，火山调用权限不变。</p>}
    {type === "discard" && <p className="arkAlert">仅撤销未修改、未授权且从未取得分账的本地登记，保留审计记录。火山官网的 Key 不受影响。撤销后可重新登记正确的归属。</p>}
    {type === "rename" && <label>客户可见名称<input name="label" maxLength={64} required defaultValue={row?.label} /></label>}
    {type === "close" && <><p className="arkNote">结束日后的新分账不再归入此 Key，历史授权保留。归档无法撤销。如需停止调用，请到火山官网禁用 Key。</p>
      <label>归属结束日（含）<input type="date" min={row?.start} max={today()} defaultValue={today()} name="end" required /></label></>}
    {type === "review" && <>
      <p className="arkNote">{data.month} 同步应付 {row?.payable} 元。请从火山控制台独立核对该资源同一日期范围的金额。差额按同步应付减去核对值计算，不改变客户结算。</p>
      <label>火山核对值（元）<input name="expected" required inputMode="decimal" pattern="-?[0-9]{1,12}(\.[0-9]{1,6})?" placeholder="最多六位小数" /></label>
    </>}
  </ArkConfirm>;
}

export default function ArkKeysPanel({ adminApi, onCompanies }: { adminApi: AdminApi; onCompanies: () => void }) {
  const [month, setMonth] = useState(today().slice(0, 7));
  const [query, setQuery] = useState("");
  const [owner, setOwner] = useState("");
  const [message, setMessage] = useState("");
  const [operation, open] = useState<Operation>();
  const { data, loading, error, refresh } = useArkLoad<Data>(adminApi, api + "?month=" + month);
  const companies = data?.companies.some(c => c.enabled);
  const rows = data?.keys.filter(k => (!owner || k.ownerId === owner) &&
    [k.label, k.enterpriseName, k.cloudProject, k.hint, k.project ?? ""].join(" ").toLowerCase().includes(query.trim().toLowerCase())) ?? [];
  const active = data?.jobs.filter(j => j.state !== "failed").length;
  const failed = data?.jobs.filter(j => j.state === "failed").length;
  const owners = new Set([...(data?.accounts ?? []), ...(data?.keys.map(k => k.ownerId) ?? [])]);
  const incomplete = data?.keys.some(k => ["failed", "partial", "missing"].includes(k.status));
  return <div className="content arkOps">
    <ConsolePageHeading title="方舟官 Key 台账" description="按火山方舟资源 ID 归集直连和中转分账，独立于星辰销售账单。"
      actions={<>
        <button className="iconButton" aria-label="刷新官 Key" onClick={refresh} disabled={loading}><RefreshCw size={16} /></button>
        <button className="secondary" onClick={() => open({ type: "sync" })} disabled={data?.configuration !== "ready"}>补拉分账</button>
        <button className="primary" disabled={!companies} onClick={() => open({ type: "register" })}><Plus size={16} />登记官 Key</button>
      </>} />
    {loading && <ConsoleLoadingState label="正在读取官 Key 台账…" />}
    {error && <p role="alert" className="arkAlert">{error} <button onClick={refresh}>重试</button></p>}
    {message && <p className="arkGood" role="status">{message}</p>}
    {data && <>
      <div className="arkLine">
        <div className="arkActions"><label className="arkInline">费用月份<input type="month" value={month} max={today().slice(0, 7)}
          min="2026-05" onChange={e => { if (e.target.value && e.target.validity.valid) { setMonth(e.target.value); setMessage(""); } }} /></label>
          <span className="arkSub">北京时间 · T+2 起查至 {data.latest} · 持续复核到 T+5</span></div>
        <a href="https://ark.volcengine.com/region:cn-beijing/apikey" target="_blank" rel="noreferrer" className="arkLink">方舟 API Key 管理 <ExternalLink size={14} /></a>
      </div>
      {data.configuration !== "ready" && <p className="arkAlert">火山分账{data.configuration === "disabled" ? "尚未配置" : "配置有误"}。可先登记资源，请运维设置只读账单账号 VOLCENGINE_BILL_ACCOUNTS_JSON。</p>}
      {!companies && <p className="arkNote">登记前请先启用企业客户。直连客户可选「仅开通官 Key 独立查账」。
        <button className="arkLink" onClick={onCompanies}>前往企业客户 →</button></p>}
      {!!active && <p role="status" className="arkNote">正在补拉 {active} 天的分账，数据将自动刷新。</p>}
      {!!failed && <p className="arkAlert">本月有 {failed} 天的分账任务未完整成功。请按官 Key 查看失败日期，修正配置后再补拉。</p>}
      <div className="arkStats">
        <div><span>登记官 Key</span><strong>{data.keys.length} 把</strong><small>已授权 {data.keys.filter(k => k.shared).length} 把</small></div>
        {(["original", "discounted", "payable"] as const).map((field, i) => <div key={field}>
          <span>{["火山原价", "火山折后", "火山应付"][i]}（元）</span><strong>{value(data.totals[field])}</strong>
          <small>{incomplete ? "仅含已有快照，待补齐" : "全部登记资源 · " + month}</small></div>)}
      </div>
      <section className="arkSurface arkStack">
        <div className="arkLine">
          <h3>官 Key 台账 <span className="arkSub">{rows.length}</span></h3>
          <div className="arkActions">
            <select aria-label="按主账号筛选" value={owner} onChange={e => setOwner(e.target.value)}>
              <option value="">全部主账号</option>{[...owners].map(id => <option key={id}>{id}</option>)}</select>
            <label className="arkSearch"><Search size={16} /><input aria-label="搜索官 Key" type="search" placeholder="企业、官 Key 名称、项目或尾号"
              value={query} onChange={e => setQuery(e.target.value)} /></label>
            {data.keys.some(k => k.lines) && <BillExport key={month} adminApi={adminApi} path={api + "?month=" + month} month={month} />}
          </div>
        </div>
        {!rows.length ? <ConsoleEmptyState title={data.keys.length ? "没有匹配的官 Key" : "尚未登记官 Key"}
          description={data.keys.length ? "请调整筛选条件。" : "先在方舟官网签发，再用资源 ID 关联企业。请勿将调用密钥粘贴到台账。"} /> :
          <div className="arkList">{rows.map(k => <article className="arkRecord" key={k.id}>
            <div className="arkLine">
              <div><h4>{k.label} <span className="arkPill" data-tone={k.shared ? "ready" : ""}>{k.shared ? "已授权查账" : "仅管理员"}</span>
                {k.end && <span className="arkPill">已归档</span>}</h4>
                <p className="arkSub">{k.enterpriseName} · {k.project || "仅负责人"} · {k.start} 至 {k.end || "今"}</p></div>
              <button className="secondary" onClick={() => open({ type: "details", item: k })}>查看分账</button>
            </div>
            <div className="arkRecordNumbers">
              <div><small>主账号 / 方舟项目 / 资源</small><b>{k.ownerId} / {k.cloudProject} / {k.hint}</b></div>
              <div><small>原价（元）</small><b>{value(k.original)}</b></div><div><small>折后（元）</small><b>{value(k.discounted)}</b></div>
              <div><small>应付（元）</small><b>{value(k.payable)}</b></div>
              <div><small>核对状态</small><b data-tone={k.review}>{checks[k.review]}{k.delta && k.review === "different" ? " · " + k.delta : ""}</b></div>
            </div>
            <div className="arkLine">
              <div className="arkSub"><span data-tone={k.status}>{status[k.status]}</span> · {k.days}/{k.dueDays} 天 · {k.lines} 条
                {!data.accounts.includes(k.ownerId) && <span data-tone="failed"> · 未配置此主账号</span>}</div>
              <div className="arkActions">
                <button className="arkLink" onClick={() => open({ type: "review", item: k })} disabled={k.status !== "ready"}>核对应付</button>
                <button className="arkLink" onClick={() => open({ type: k.shared ? "hide" : "share", item: k })}>{k.shared ? "撤回授权" : "授权查账"}</button>
                <button className="arkLink" onClick={() => open({ type: "rename", item: k })}>改名</button>
                {k.canDiscard && <button className="arkLink" onClick={() => open({ type: "discard", item: k })}>撤销误登记</button>}
                {!k.end && <button className="arkLink" onClick={() => open({ type: "close", item: k })}>归档</button>}
              </div>
            </div>
          </article>)}</div>}
      </section>
      {operation && <EditDialog adminApi={adminApi} data={data} operation={operation} close={note => {
        open(undefined);
        if (note) { setMessage(note); refresh(); }
      }} />}
    </>}
  </div>;
}
