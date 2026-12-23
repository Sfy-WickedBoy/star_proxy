"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { AdminApiError, type AdminApi } from "./admin-api";
import { ConsoleEmptyState, ConsoleLoadingState, ConsolePageHeading } from "./console-ui";
import { quotaLabels } from "./onboarding";
import type { QuotaValues } from "./quota-fields";
import "./onboarding.css";
import "./key-request-panel.css";

const endpoint = "/api/internal/key-requests";
const queues = { inbox: "待处理", approved: "待领取", history: "其他记录", all: "全部" };
const kinds = { personal_key: "个人 Key", enterprise_key: "企业增发", enterprise_first: "企业首次接入", credit: "试用额度" };
const states = {
  pending: "待审核", preparing: "待配置", needs_info: "待补充", approved: "待领取", issued: "已领取",
  granted: "已入账", rejected: "已拒绝或撤销", withdrawn: "已撤回", expired: "已过期", invalidated: "已失效",
};
const actions = { prepare: "标记待配置", return: "退回补充", reject: "拒绝申请", approve: "批准申请", revoke: "撤销领取授权" };
type Action = keyof typeof actions;
type Item = {
  id: string; revision: number; status: keyof typeof states; kind: keyof typeof kinds; newProject?: boolean;
  name: string; company: string | null; projectName: string | null; allowedIps: string[];
  purpose: string; amountYuan: string | null; approvedYuan: string | null; days: number | null;
  approvedDays: number | null; approvedQps: number | null; claimDeadline: number | null;
  updatedAt: number; createdAt: number;
};
type Queue = { requests: (Item & { applicant: string })[]; pending: number; hasMore: boolean };
type Scope = {
  scopeVersion: string; customerRef: string | null; projectName: string; rateEnabled: boolean;
  fixedQps: number | null; maxExpiry: number | null; activeKeyCount: number;
  models: { model: string; defaultQps: number; maxQps: number; existingQps: number }[];
  quotas: QuotaValues; billingTerms: { month: string; enabled: boolean }[];
  usesOnboarding: boolean; onboardingCustomer: string | null;
};
type Review = {
  request: Item; applicant: string; accountId: string; scope: Scope | null; blocked: string | null;
  activity: { keyCount?: number; openRisks?: number; successfulCalls30d?: number; availableYuan?: string | null };
  projects: { name: string; displayName: string; stage: string | null }[];
  events: { actorType: "admin" | "customer" | "system"; status: keyof typeof states; message: string | null; createdAt: number; revision: number }[];
};

const date = (t: number) => new Date(t * 1000).toLocaleString("zh-CN", {
  year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
});
const pending = (r: Item) => r.status === "pending" || r.status === "preparing";
const errorText = (e: unknown) => e instanceof Error ? e.message : "暂时无法读取申请，请刷新重试。";

export function usePendingRequests(api: AdminApi, userId?: string) {
  const [last, setLast] = useState<{ userId: string; count: number }>();
  const sequence = useRef(0);
  const update = useCallback((count: number) => {
    sequence.current += 1;
    if (userId) setLast({ userId, count });
  }, [userId]);
  useEffect(() => {
    if (!userId) return;
    const controller = new AbortController();
    const signal = controller.signal;
    async function check() {
      if (document.hidden || signal.aborted) return;
      const request = ++sequence.current;
      try {
        const response = await api(endpoint + "?summary=true", { headers: { "X-Console-Poll": "1" }, signal });
        if (!signal.aborted && request === sequence.current && typeof response.pending === "number") update(response.pending);
      } catch { /* The queue has its own visible retry control. */ }
    }
    void Promise.resolve().then(check);
    const timer = window.setInterval(check, 60000);
    document.addEventListener("visibilitychange", check);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [api, userId, update]);
  return { count: last && last.userId === userId ? last.count : 0, update };
}

function ScopePreview({ scope, qps }: { scope: Scope; qps: string }) {
  return <section className="obBlock">
    <div className="obRow"><h3>签发范围 · {scope.projectName}</h3>
      {scope.customerRef && <code>{scope.customerRef}</code>}</div>
    {scope.usesOnboarding && <p className="obWarning">关联开通单客户为「{scope.onboardingCustomer}」。领取时将按已授权的开通单配置模型与额度，请独立核对企业名称和负责人。</p>}
    <dl className="obSummary">
      <div><dt>项目共享额度</dt><dd>{quotaLabels(scope.quotas)}</dd></div>
      <div><dt>项目计费条款</dt><dd>{scope.billingTerms.map((term) => term.month + (term.enabled ? " 启用" : " 关闭")).join(" · ") || "未启用"}</dd></div>
      <div><dt>当前范围内有效 Key</dt><dd>{scope.activeKeyCount} 把</dd></div>
      <div><dt>模型限流</dt><dd>{scope.rateEnabled ? "按 Key 和模型限制" : "未启用"}</dd></div>
    </dl>
    {scope.maxExpiry && <p>开通单限定到期时间为 {date(scope.maxExpiry)}，即使稍后领取也不会延长。</p>}
    {scope.models.length ? <>
      <div className="requestModelTable" role="region" aria-label="模型速率核对">
        <table><thead><tr><th>模型</th><th>现有合计</th><th>新增</th><th>签发后合计</th></tr></thead>
          <tbody>{scope.models.map((m) => {
            const next = Number(qps) || m.defaultQps;
            return <tr key={m.model}><td>{m.model}</td><td>{scope.rateEnabled ? m.existingQps : "—"}</td>
              <td>{scope.rateEnabled ? next : "—"}</td><td>{scope.rateEnabled ? m.existingQps + next : "—"}</td></tr>;
          })}</tbody></table>
      </div>
      <p className="obHint">以上为当前授权范围内每个模型的推理 QPS 上限之和。模型实际可用性还取决于渠道状态和余额。</p>
    </> : <p className="obWarning">当前项目未启用模型，领取 Key 后暂时无法调用模型。</p>}
  </section>;
}

function DecisionForm({ api, detail, project, done, reload }: {
  api: AdminApi; detail: Review; project: string; done: (message: string) => void; reload: () => void;
}) {
  const { request: item, scope } = detail;
  const credit = item.kind === "credit";
  const revoke = item.status === "approved";
  const [action, setAction] = useState<Action | "">(revoke ? "revoke" : "");
  const [qps, setQps] = useState(scope?.fixedQps ? String(scope.fixedQps) : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);
  const lock = useRef(false);
  const options: Action[] = revoke ? ["revoke"] : ["approve", "prepare", "return", "reject"];
  const approving = action === "approve";
  const messageRequired = action === "return" || action === "reject" || revoke;
  const limit = scope?.models.length ? Math.min(...scope.models.map((m) => m.maxQps)) : 0;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (lock.current || !action || stale || (approving && !scope)) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const payload = {
      revision: item.revision, action, currentPassword: data.get("currentPassword"),
      message: String(data.get("message") ?? "").trim() || undefined,
      ...(approving && scope ? {
        scopeVersion: scope.scopeVersion, confirmed: data.has("confirmed"),
        projectName: item.kind === "enterprise_first" ? project : undefined,
        ...(credit ? { amountYuan: data.get("amountYuan") } : {
          days: Number(data.get("days")), qps: qps ? Number(qps) : undefined,
        }),
      } : {}),
    };
    form.querySelector<HTMLInputElement>('input[type="password"]')!.value = "";
    lock.current = true; setBusy(true); setError("");
    try {
      await api(endpoint + "/" + encodeURIComponent(item.id) + "/decision", { method: "POST", body: JSON.stringify(payload) });
      done(approving ? credit ? "额度已入账，未签发 Key。" : "已批准。申请人须在领取期限内验证身份，领取时才会签发 Key。" : "已完成操作 · " + actions[action]);
    } catch (e) {
      if (e instanceof AdminApiError && e.status === 409 && e.code !== "key_request_blocked") setStale(true);
      setError(e instanceof AdminApiError && e.status === 422 ? "请核对金额、期限、速率和回复。请勿包含凭据或链接。" : errorText(e));
    } finally { lock.current = false; setBusy(false); }
  }

  return <>
    {scope && !credit && <ScopePreview scope={scope} qps={qps} />}
    <form className="obBlock obDecision" autoComplete="off" onSubmit={(event) => void submit(event)}>
      <h3>{revoke ? "领取前可撤销" : "处理申请"}</h3>
      {!revoke && <div className="obFilters" role="group" aria-label="审批操作">
        {options.filter((a) => a !== "prepare" || (item.status === "pending" && !credit)).map((a) =>
          <button key={a} type="button" aria-pressed={action === a} className={action === a ? "primary" : "secondary"}
            disabled={busy || stale || (a === "approve" && !scope)} onClick={() => { setAction(a); setError(""); }}>
            {actions[a]}
          </button>)}
      </div>}
      {action && <fieldset key={action} className="requestDecision" disabled={busy || stale}>
        {approving && scope && <>
          {credit ? <label>核准试用额度（元）<input name="amountYuan" inputMode="decimal" maxLength={16} required
            pattern="[0-9]{1,9}(\.[0-9]{1,6})?" defaultValue={item.amountYuan ?? ""} /></label>
            : <div className="obGrid">
              <label>有效天数（最多 {item.days} 天）<input type="number" name="days" min={1} max={item.days ?? 365} defaultValue={item.days ?? 30} required /></label>
              {scope.rateEnabled && limit > 0 && <label>每模型 QPS（上限 {limit}）
                <input type="number" min={1} max={limit} value={qps} onChange={(e) => setQps(e.target.value)}
                  readOnly={Boolean(scope.fixedQps)} placeholder="留空沿用各模型默认值" /></label>}
            </div>}
          <p className="obHint">{credit ? "确认后将直接入账并记录钱包流水，不能超过申请金额。"
            : "待领取授权最长保留 24 小时。领取时再次核验范围，授权变化后需重新申请。"}</p>
          <label className="obConfirm"><input type="checkbox" required name="confirmed" />
            {credit ? "已核对账号、钱包余额与本次赠送金额" : item.kind === "personal_key"
              ? "已核对账号、共享项目、来源 IP 和模型速率"
              : "已通过独立渠道核验企业主体和负责人，确认该项目的模型、素材、账单边界及新增速率"}</label>
        </>}
        <label>给申请人的回复{messageRequired ? "（必填）" : "（选填）"}
          <input name="message" maxLength={160} required={messageRequired} placeholder="简要说明原因或待补材料，不要填写凭据" /></label>
        <label>当前管理员密码<input type="password" name="currentPassword" autoComplete="current-password" required maxLength={256} /></label>
        <div className="obActions"><button className="primary" disabled={busy || stale}>{busy ? "处理中…" : "确认" + actions[action]}</button></div>
      </fieldset>}
      {error && <p role="alert" className="obWarning">{error}</p>}
      {stale && <button type="button" className="secondary" onClick={reload}>重新核对</button>}
    </form>
  </>;
}

function Detail({ value, api, project, select, onPrepare, done, reload }: {
  value: Review; api: AdminApi; project: string; select: (p: string) => void;
  onPrepare: () => void; done: (message: string) => void; reload: () => void;
}) {
  const { request: r, activity: stats } = value;
  const first = r.kind === "enterprise_first";
  return <article className="obCard requestReview">
    <section className="obBlock">
      <div className="obRow"><h3>{r.name}<span className="obStatus">{states[r.status]}</span></h3>
        <small>{r.newProject ? "企业新项目" : kinds[r.kind]} · {date(r.createdAt)}</small></div>
      <dl className="obSummary">
        <div><dt>申请人</dt><dd>{value.applicant}</dd><small>{value.accountId}</small></div>
        <div><dt>企业 / 项目</dt><dd>{[r.company, r.projectName].filter(Boolean).join(" · ") || "个人账户"}</dd></div>
        <div><dt>申请内容</dt><dd>{r.days ? "有效期 " + r.days + " 天" : "试用额度 ¥" + r.amountYuan}</dd></div>
        {r.days && <div><dt>出口 IP</dt><dd>{r.allowedIps.join("、") || "无白名单"} · 首次验证绑定一个 IP</dd></div>}
        <div className="obWide"><dt>用途</dt><dd>{r.purpose}</dd></div>
      </dl>
      {stats.keyCount !== undefined && <div className="obTags">
        <code>现有 Key {stats.keyCount}</code><code>30 天成功调用 {stats.successfulCalls30d}</code>
        <code>待核查风险 {stats.openRisks}</code>
        {stats.availableYuan != null && <code>钱包可用 ¥{stats.availableYuan}</code>}
      </div>}
      {Boolean(stats.openRisks) && <p className="obWarning">申请人存在未处理风险，请先核查相关调用与来源。</p>}
      {r.approvedDays && <p>核准期限最长 {r.approvedDays} 天{r.approvedQps ? " · 每模型 " + r.approvedQps + " QPS" : ""}</p>}
      {r.claimDeadline && <p className="obSuccess">须在 {date(r.claimDeadline)} 前由本人领取。</p>}
      {r.approvedYuan && <p className="obSuccess">已核准 ¥{r.approvedYuan}</p>}
      {first && pending(r) && <>
        <label className="projectRequestField">分配独立项目
          <select value={project} onChange={(e) => select(e.target.value)}>
            <option value="">选择待签发或已准备好的独立项目</option>
            {value.projects.map((p) => <option key={p.name} value={p.name}>{p.displayName || p.name} · {p.name}{p.stage === "issue" ? " · 待签发" : ""}</option>)}
          </select>
        </label>
        <div className="obRow"><p className="obHint">需新建项目时，请在开通中心完成渠道授权，停在等待签发阶段，再回到本页审批。</p>
          <button className="secondary" onClick={onPrepare}>前往客户开通中心</button></div>
      </>}
      {value.blocked && <p className="obWarning">{value.blocked}</p>}
    </section>
    {(pending(r) || r.status === "approved") &&
      <DecisionForm api={api} detail={value} project={project} done={done} reload={reload} />}
    <section className="obBlock"><h3>申请记录</h3>
      {value.events.map((e) => <p key={e.revision}>{date(e.createdAt)} · {({ admin: "管理员", customer: "申请人", system: "系统" })[e.actorType]}
        {" · " + states[e.status]}{e.message && " · " + e.message}</p>)}
      <small>申请编号 {r.id}</small>
    </section>
  </article>;
}

export default function KeyRequestPanel({ adminApi, onPending, onPrepare }: {
  adminApi: AdminApi; onPending: (count: number) => void; onPrepare: () => void;
}) {
  const [queue, setQueue] = useState<keyof typeof queues>("inbox");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState("");
  const [project, setProject] = useState("");
  const [version, setVersion] = useState(0);
  const [note, setNote] = useState("");
  const [result, setResult] = useState<{ path: string; version: number; data?: Queue; detail?: Review; error?: string }>();
  const path = selected ? endpoint + "/" + encodeURIComponent(selected) + (project ? "?projectName=" + encodeURIComponent(project) : "")
    : endpoint + "?queue=" + queue + "&offset=" + offset;
  const current = result?.path === path && result.version === version ? result : undefined;
  const refresh = () => setVersion((v) => v + 1);
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    void adminApi(path, { signal }).then((response) => {
      if (signal.aborted) return;
      if (selected && response.request && Array.isArray(response.events)) {
        setResult({ path, version, detail: response as unknown as Review });
      } else if (!selected && Array.isArray(response.requests)) {
        const data = response as unknown as Queue;
        onPending(data.pending);
        setResult({ path, version, data });
      } else throw new Error("申请数据不完整，请刷新重试。");
    }).catch((error) => { if (!signal.aborted) setResult({ path, version, error: errorText(error) }); });
    return () => controller.abort();
  }, [adminApi, onPending, selected, path, version]);

  function back(message = "") {
    setNote(message); setProject(""); setSelected(""); refresh();
    if (message) setOffset(0);
  }
  return <div className="content obCenter">
    <ConsolePageHeading title={selected ? "核对申请" : "开通申请"}
      description="审核个人、企业 Key 和试用额度。密钥仅向申请人展示一次。"
      actions={<>{selected && <button className="secondary" onClick={() => back()}><ArrowLeft size={16} />返回列表</button>}
        <button className="iconButton" disabled={!current} aria-label="刷新开通申请" onClick={refresh}><RefreshCw size={16} /></button></>} />
    {note && <p className="obSuccess" role="status">{note}</p>}
    {!selected && <div className="obFilters" role="group" aria-label="申请队列">
      {(Object.keys(queues) as (keyof typeof queues)[]).map((key) =>
        <button type="button" className={key === queue ? "primary" : "secondary"} aria-pressed={key === queue} key={key}
          onClick={() => { setQueue(key); setOffset(0); setNote(""); }}>{queues[key]}{key === "inbox" && current?.data ? " · " + current.data.pending : ""}</button>)}
    </div>}
    {current?.error && <p className="obWarning" role="alert">{current.error}</p>}
    {!current && <ConsoleLoadingState label="正在读取开通申请…" />}
    {current?.detail && <Detail value={current.detail} api={adminApi} project={project} select={setProject}
      done={back} onPrepare={onPrepare} reload={refresh} />}
    {current?.data && <>
      {current.data.requests.length === 0 ? <ConsoleEmptyState title="暂时没有申请" description="可刷新进度或查看其他队列。" /> :
        <section className="obCard" aria-label="申请列表">{current.data.requests.map((r) =>
          <article className="obBlock" key={r.id}>
            <div className="obRow">
              <div><h3>{r.name}<span className="obStatus">{states[r.status]}</span></h3>
                <p>{r.newProject ? "企业新项目" : kinds[r.kind]} · {r.applicant}{r.company && " · " + r.company}{r.projectName && " · " + r.projectName}</p>
                <small>{r.days ? r.days + " 天" : "¥" + r.amountYuan} · {date(r.updatedAt)}</small></div>
              <button className="secondary" onClick={() => { setSelected(r.id); setNote(""); }} aria-label={"查看申请 " + r.name}>查看申请</button>
            </div>
          </article>)}</section>}
      {(offset > 0 || current.data.hasMore) && <div className="obActions">
        <button className="secondary" disabled={!offset} onClick={() => setOffset(offset - 30)}>上一页</button>
        <button className="secondary" disabled={!current.data.hasMore} onClick={() => setOffset(offset + 30)}>下一页</button>
      </div>}
    </>}
  </div>;
}
