"use client";

import { useState, type FormEvent } from "react";
import { CheckCircle2, Copy, ExternalLink, Plus, RefreshCw } from "lucide-react";
import type { AdminApi } from "./admin-api";
import { ArkConfirm, ArkDialog, problem, useArkLoad } from "./ark-admin-ui";
import { ConsoleEmptyState, ConsoleLoadingState } from "./console-ui";

const base = "/api/internal/ark-cloud";
const states = { queued: "排队中", running: "执行中", active: "已开通", suspended: "已撤权",
  review: "需核实云端", failed: "未完成", cancelled: "已取消" };
const steps: Record<string, string> = {
  preflight: "归属检查", project: "创建项目", user: "创建子用户", permissions: "检查 IAM 权限", base: "基础授权",
  policy: "项目权限变更", verify: "回读项目权限", models: "查询模型", activate: "批量开通模型",
  verify_models: "核实模型开通", done: "完成",
};
const messages: Record<string, string> = {
  actor: "执行账号已停用或权限已变化", identity: "云端操作者不是该主账号的 IAM 子用户",
  configuration: "模板、账号配置或可用模型已变更", scope: "权限范围不一致", conflict: "同名资源或身份标记不符，未接管",
  policy_scope: "同名策略存在其他授权范围，请检查 IAM", forbidden: "云端拒绝访问，请检查最小权限",
  limited: "云端请求限流", model: "模型不可用或开通信息异常", inactive: "仍有未开通模型",
  activating: "等待火山确认模型状态", permissions_unverified: "项目策略尚未生效", network: "云端连接中断",
  rejected: "云端拒绝操作，请核对项目、模型和账号配额", response: "云端响应无法核验", upstream: "云端服务异常",
  unexpected: "任务中断，请核实云端", interrupted: "服务重启或数据库已恢复", incomplete: "云端仍有步骤未完成",
};
const actions = { inspect: "核实云端", retry: "继续执行", suspend: "撤回项目授权", resume: "恢复项目授权", cancel: "取消开户" };
const advice = {
  inspect: "只读检查项目、子用户、项目策略与模型状态。云端未完成的步骤需要再次确认才能执行。",
  retry: "重新核验已有资源，按原任务继续未完成步骤。请先处理上次错误，并确认云端状态无冲突。",
  suspend: "移除本系统绑定的指定项目策略，保留基础权限。其他策略、已交付的方舟 Key 及本地授权需要单独检查。",
  resume: "重新核实项目和用户身份，并恢复原项目策略。请先核对策略的最新权限范围。",
  cancel: "仅取消尚未建资源的任务。不会删除云端资源。",
};
type Action = keyof typeof actions;
type Spec = { policy: string; activate: boolean; models: Record<string, string> };
type Template = Spec & { name: string; available: boolean };
type Account = { ownerId: string; templates: Template[] };
type Plan = Spec & { ownerId: string; template: string; project: string; username: string };
type Job = Plan & { id: string; batchId: string; revision: number; step: string; state: keyof typeof states;
  updatedAt: string; error: string | null; canSuspend: boolean; operation: "create" | "suspend" | "resume" };
type Data = { configuration: string; accounts: Account[]; jobs: Job[] };
type Preview = { batchId: string; plan: Plan[] };
type Dialog = { type: "new"; source?: Job } | { type: Action; jobs: Job[] };

function allowed(job: Job, action: Action) {
  if (action === "cancel") return ["queued", "failed"].includes(job.state) && job.step === "preflight" && job.operation === "create";
  if (action === "inspect") return ["review", "failed", "active", "suspended"].includes(job.state);
  if (action === "suspend") return ["active", "failed", "review"].includes(job.state) && job.canSuspend;
  return job.state === (action === "resume" ? "suspended" : "failed");
}

function Scope({ spec }: { spec: Spec }) {
  return <div className="arkScope">
    <span>全局基础权限 <b>ArkGlobalInitAccess</b> · 项目策略 <b>{spec.policy}</b></span>
    <div className="arkTags">{Object.entries(spec.models).map(([alias, name]) =>
      <code key={alias}>{alias} → {name}</code>)}</div>
    <span>{spec.activate ? "允许开通缺失的账号级模型" : "仅检查已开通模型"}</span>
  </div>;
}

function Confirm({ adminApi, plan, batch, action, jobs, close }: {
  adminApi: AdminApi; plan: Plan[]; batch?: string; action?: Action; jobs?: Job[]; close: (note?: string) => void;
}) {
  const title = action ? actions[action] : "确认批量开户";
  async function send(fields: FormData) {
    const response = await adminApi(base + (action ? "/manage" : "/submit"), {
      method: "POST", body: JSON.stringify({
        currentPassword: fields.get("currentPassword"), totpCode: fields.get("totpCode"),
        action, confirmCloudChanges: fields.has("confirmed"),
        ...(action ? { jobs: jobs?.map(j => ({ id: j.id, revision: j.revision })) } : { batchId: batch }),
      }),
    });
    close((response.duplicate ? "批次已存在，未重复执行。" : title + "已提交。") + "共 " + response.count + " 项，请查看下方任务状态。");
  }
  return <ArkConfirm title={title} wide totp send={send} close={() => close()} submitLabel={title + "（" + plan.length + " 项）"}>
    <p className="arkNote">{action ? advice[action] : "预览 10 分钟内有效。将创建真实的火山资源项目和 IAM 子用户，并按模板授权。预览未向火山发送请求。"}</p>
    <div className="arkPlans">{plan.map((p, index) => <div key={index}>
      <b>{index + 1}. {p.ownerId} / {p.project} · {p.username}</b>
      {jobs && <p className="arkSub">当前任务 · {{ create: "开户", suspend: "撤权", resume: "恢复" }[jobs[index].operation]} · {steps[jobs[index].step]}</p>}
      <Scope spec={p} />
    </div>)}</div>
    {(!action || action === "retry") && plan.some(p => p.activate) &&
      <p className="arkAlert">模型开通作用于整个火山主账号。后续模型调用可能产生费用，开通结果不代表已获视频使用许可。</p>}
    <label className="arkCheck"><input required name="confirmed" type="checkbox" />
      已核对全部目标、项目权限和模型范围，确认{title}。</label>
  </ArkConfirm>;
}

function Composer({ adminApi, accounts, source, close }: {
  adminApi: AdminApi; accounts: Account[]; source?: Job; close: (note?: string) => void;
}) {
  const [owner, setOwner] = useState(source?.ownerId ?? accounts[0]?.ownerId ?? "");
  const [name, setName] = useState(source?.template ?? "");
  const [lines, setLines] = useState("");
  const [preview, setPreview] = useState<Preview>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const templates = accounts.find(a => a.ownerId === owner)?.templates ?? [];
  const template = templates.find(t => t.name === name) ?? templates.find(t => t.available);
  async function prepare(event: FormEvent) {
    event.preventDefault();
    if (busy || !template) return;
    setBusy(true);
    setError("");
    try {
      const targets = lines.split(/\r?\n/).filter(line => line.trim()).map((line, index) => {
        const parts = line.trim().split(/[,，\t]/).map(p => p.trim());
        const [project, username, ownerId = owner, selected = template.name] = parts;
        if (![2, 4].includes(parts.length) || !/^[a-zA-Z0-9_-]{1,64}$/.test(project)
            || !/^[a-zA-Z0-9][a-zA-Z0-9_.@-]{0,63}$/.test(username)
            || !accounts.some(a => a.ownerId === ownerId && a.templates.some(t => t.name === selected && t.available))) {
          throw new Error("第 " + (index + 1) + " 行有误。请核对项目、用户名和可用模板。");
        }
        return { project, username, ownerId, template: selected };
      });
      if (!targets.length || targets.length > 20) throw new Error("请填写 1 至 20 行。");
      setPreview(await adminApi(base + "/preview", { method: "POST", body: JSON.stringify({ targets }) }) as Preview);
    } catch (caught) {
      setError(problem(caught));
    } finally {
      setBusy(false);
    }
  }
  if (preview) return <Confirm adminApi={adminApi} plan={preview.plan} batch={preview.batchId}
    close={note => note ? close(note) : setPreview(undefined)} />;
  return <ArkDialog title={source ? "复制项目配置" : "批量新建火山项目"} busy={busy} wide close={() => close()}>
    <form onSubmit={e => void prepare(e)}>
      <fieldset className="arkStack" disabled={busy}>
        {source && <p className="arkNote">沿用 {source.project} 的主账号与模板。请填写全新的项目名和用户名，不复制原 Key、客户或账单。</p>}
        <div className="arkFields">
          <label>默认主账号<select value={owner} onChange={e => { setOwner(e.target.value); setName(""); }}>
            {accounts.map(a => <option key={a.ownerId}>{a.ownerId}</option>)}</select></label>
          <label>项目模板<select value={template?.name ?? ""} onChange={e => setName(e.target.value)}>
            {!template && <option value="">暂无可用模板</option>}
            {templates.map(t => <option key={t.name} value={t.name} disabled={!t.available}>{t.name}{!t.available && "（目录不可用）"}</option>)}
          </select></label>
        </div>
        {template && <Scope spec={template} />}
        <label>项目名，IAM 用户名<textarea rows={6} required value={lines} maxLength={6000} spellCheck={false}
          placeholder={"film_001,studio_001\nfilm_002,studio_002"} onChange={e => setLines(e.target.value)} /></label>
        <p className="arkSub">每行一个新项目，最多 20 行。跨账号可在行末追加主账号 ID 和模板名，用逗号或制表符隔开。请勿填入密钥或密码。</p>
        {error && <p role="alert" className="arkAlert">{error}</p>}
        <div className="arkActions arkRight"><button type="button" className="secondary" onClick={() => close()}>取消</button>
          <button className="primary" disabled={!template?.available || busy}>{busy ? "校验中…" : "预览开户清单"}</button></div>
      </fieldset>
    </form>
  </ArkDialog>;
}

export default function ArkCloudPanel({ adminApi }: { adminApi: AdminApi }) {
  const { data, loading, error, refresh } = useArkLoad<Data>(adminApi, base);
  const [dialog, open] = useState<Dialog>();
  const [owner, filter] = useState("");
  const [query, setQuery] = useState("");
  const [checked, select] = useState<string[]>([]);
  const [message, notify] = useState("");
  const ready = data?.configuration === "ready";
  const visible = (data?.jobs ?? []).filter(j => (!owner || owner === j.ownerId) &&
    [j.project, j.username, j.batchId, j.template].some(s => s.toLowerCase().includes(query.trim().toLowerCase())));
  const selected = visible.filter(j => checked.includes(j.id));
  const selection = (Object.keys(actions) as Action[]).filter(action =>
    selected.length && selected.every(j => allowed(j, action)));
  function close(note?: string) {
    open(undefined);
    if (note) { notify(note); select([]); refresh(); }
  }
  return <div className="arkOps">
    <div className="arkLine">
      <div className="arkSub">仅管理云资源。请在方舟官网设置登录方式、Key 模型权限和 IP 范围。</div>
      <div className="arkActions">
        <button aria-label="刷新开户任务" className="iconButton" disabled={loading} onClick={refresh}><RefreshCw size={16} /></button>
        <button className="primary" disabled={!ready || !data?.accounts.some(a => a.templates.some(t => t.available))}
          onClick={() => open({ type: "new" })}><Plus size={16} />批量开户</button>
      </div>
    </div>
    {loading && <ConsoleLoadingState label="正在读取火山主账号与开户任务…" />}
    {error && <p className="arkAlert" role="alert">{error} <button onClick={refresh}>重试</button></p>}
    {message && <p role="status" className="arkGood">{message}</p>}
    {data && <>
      {!ready && <div className="arkAlert"><strong>{data.configuration === "invalid" ? "开户配置有误" : "尚未配置开户身份"}</strong>
        <p>请在后端设置 VOLCENGINE_PROVISION_ACCOUNTS_JSON，使用专门的受限 IAM 用户，配置项目权限模板和模型。此处不接收 AK/SK。</p></div>}
      <div className="arkStats">{[
        ["可用主账号", data.accounts.filter(a => a.templates.some(t => t.available)).length],
        ["已开通项目", data.jobs.filter(j => j.state === "active").length],
        ["待核实 / 未完成", data.jobs.filter(j => ["review", "failed"].includes(j.state)).length],
        ["排队 / 执行中", data.jobs.filter(j => ["queued", "running"].includes(j.state)).length],
      ].map(([label, amount]) => <div key={label}><span>{label}</span><strong>{amount}</strong></div>)}</div>
      {ready && <details className="arkSurface"><summary>主账号与权限模板 · {data.accounts.length} 个账号</summary>
        {data.accounts.map(a => <div key={a.ownerId} className="arkPlans">{a.templates.map(t => <div key={t.name}>
          <b>{a.ownerId} · {t.name}</b>{!t.available && <span data-tone="failed"> · 模型目录不可用</span>}<Scope spec={t} />
        </div>)}</div>)}</details>}
      <section className="arkSurface arkStack">
        <div className="arkLine"><h3>开户任务</h3>
          <div className="arkActions">
            <select aria-label="筛选火山主账号" value={owner} onChange={e => { filter(e.target.value); select([]); }}>
              <option value="">全部主账号</option>
              {[...new Set([...data.accounts, ...data.jobs].map(a => a.ownerId))].map(id => <option key={id}>{id}</option>)}
            </select>
            <input type="search" aria-label="搜索开户任务" placeholder="项目、用户、批次或模板" value={query}
              onChange={e => { setQuery(e.target.value); select([]); }} />
          </div>
        </div>
        {!!selected.length && <div className="arkLine arkNote">
          <span>已选 {selected.length} 项{!selection.length && " · 请选择状态相同的任务"}</span>
          <div className="arkActions">{selection.map(action => <button key={action} className="secondary"
            disabled={!ready && action !== "cancel"} onClick={() => open({ type: action, jobs: selected })}>{actions[action]}</button>)}
            <button className="arkLink" onClick={() => select([])}>清空选择</button></div>
        </div>}
        {!visible.length ? <ConsoleEmptyState title={data.jobs.length ? "没有匹配的任务" : "暂无火山开户任务"}
          description={ready ? "可从模板批量创建项目与子用户，也可复制已有任务的项目配置。" : "配置好开户身份和模板后即可预览，确认前不会修改云资源。"} /> :
          <div className="arkList">{visible.map(job => {
            const copy = data.accounts.find(a => a.ownerId === job.ownerId)?.templates.find(t => t.name === job.template);
            const same = copy?.available && copy.policy === job.policy && copy.activate === job.activate &&
              JSON.stringify(copy.models) === JSON.stringify(job.models);
            return <article key={job.id} className="arkRecord">
              <div className="arkLine"><label className="arkCheck">
                <input type="checkbox" checked={checked.includes(job.id)} aria-label={"选择 " + job.ownerId + " " + job.project}
                  disabled={job.state === "running" || job.state === "cancelled" || (checked.length >= 20 && !checked.includes(job.id))}
                  onChange={e => select(e.target.checked ? [...checked, job.id] : checked.filter(id => id !== job.id))} />
                <span><b>{job.project}</b> · {job.username}<small>主账号 {job.ownerId} · 模板 {job.template}</small></span>
              </label>
                <span className="arkPill" data-tone={job.state}>{states[job.state]} · {steps[job.step]}</span>
              </div>
              {job.error && <p className="arkAlert">{messages[job.error] || "请核对云端结果"}
                {job.state === "review" && "。先选择「核实云端」，确认后再继续。"}</p>}
              <div className="arkLine">
                <details><summary>{Object.keys(job.models).length} 个模型 · 查看权限与批次</summary>
                  <Scope spec={job} /><small>批次 {job.batchId} · {job.updatedAt} UTC</small></details>
                <div className="arkActions">
                  {job.state === "active" && <span className="arkSub"><CheckCircle2 size={14} />云端已核验</span>}
                  <button className="arkLink" disabled={!same} onClick={() => open({ type: "new", source: job })}><Copy size={14} />复制配置</button>
                  {(Object.keys(actions) as Action[]).filter(a => allowed(job, a)).map(a => <button key={a} className="arkLink"
                    disabled={!ready && a !== "cancel"} onClick={() => open({ type: a, jobs: [job] })}>{actions[a]}</button>)}
                </div>
              </div>
            </article>;
          })}</div>}
      </section>
      <p className="arkSub">开户后请在 <a className="arkLink" href="https://ark.volcengine.com/region:cn-beijing/apikey" target="_blank"
        rel="noreferrer">方舟官网 <ExternalLink size={14} /></a> 签发独立 Key。普通管理员可在「官 Key 与分账」登记资源 ID。撤回项目授权无法代替禁用官 Key。</p>
      {dialog && (dialog.type === "new" ? <Composer adminApi={adminApi} accounts={data.accounts} source={dialog.source} close={close} /> :
        <Confirm adminApi={adminApi} plan={dialog.jobs} jobs={dialog.jobs} action={dialog.type} close={close} />)}
    </>}
  </div>;
}
