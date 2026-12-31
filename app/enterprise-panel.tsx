"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Building2, Plus, RefreshCw } from "lucide-react";
import type { AdminApi } from "./admin-api";
import { ConsoleEmptyState, ConsoleLoadingState, ConsolePageHeading } from "./console-ui";
import "./onboarding.css";
import "./enterprise-panel.css";
import AccessReviews from "./access-reviews";

const endpoint = "/api/internal/enterprises";
type KeyOption = { id: string; name: string; keyPrefix: string; status: string; customerRef: string | null; owner: string | null };
type Project = { name: string; displayName: string; keys: KeyOption[]; historyCount?: number };
type Grant = { projectName: string; keyIds: string[]; fullProject: boolean; billingAvailable?: boolean; historyCount?: number };
type Company = {
  id: string; name: string; email: string; revision: number; enabled: boolean; projects: Grant[];
  verification?: "verified" | "pending" | "disabled";
};
type Data = { enterprises: Company[]; projects: Project[]; emailConfigured: boolean };
const empty: Company = { id: "", name: "", email: "", revision: 0, enabled: true, projects: [] };
const statuses: Record<string, string> = { active: "启用", disabled: "停用" };

// Older responses may include retired Keys in both the options and the saved selection.
function excludeDeleted(data: Data): Data {
  const deleted = new Set(data.projects.flatMap((p) => p.keys.filter((k) => k.status === "deleted").map((k) => k.id)));
  if (!deleted.size) return data;
  const projects = data.projects.map((project) => {
    const keys = project.keys.filter((k) => !deleted.has(k.id));
    return { ...project, keys, historyCount: (project.historyCount ?? 0) + project.keys.length - keys.length };
  }).filter((p) => p.keys.length);
  const enterprises = data.enterprises.map((company) => ({
    ...company, projects: company.projects.map((grant) => {
      const keyIds = grant.keyIds.filter((id) => !deleted.has(id));
      return { ...grant, keyIds, historyCount: (grant.historyCount ?? 0) + grant.keyIds.length - keyIds.length };
    }),
  }));
  return { ...data, projects, enterprises };
}

function ProjectPicker({ project, company, owners, grant, update }: {
  project: Project; company: Company; owners: Map<string, string>; grant?: Grant; update: (next: Grant) => void;
}) {
  const keys = project.keys;
  const selected = grant?.keyIds ?? [];
  const historyCount = company.projects.find((item) => item.projectName === project.name)?.historyCount;
  const historyMatches = (project.historyCount ?? 0) === (historyCount ?? 0);
  const complete = historyMatches && selected.length === keys.length && new Set(keys.map((key) => key.customerRef)).size === 1;
  return <section className="enterpriseChoice" aria-label={project.displayName}>
    <div className="obRow"><div><b>{project.displayName}</b> <code>{project.name}</code></div>
      <small>已选 {selected.length} / {keys.length}</small></div>
    <div className="obModels">
      {keys.map((key) => {
        const checked = selected.includes(key.id);
        const occupied = Boolean(key.owner && key.owner !== company.id);
        const authorization = key.owner
          ? `已授权给 ${owners.get(key.owner) ?? "未知企业"}${occupied ? "" : checked ? "（当前企业）" : "（待取消）"}`
          : checked ? "待授权给当前企业" : "未授权";
        return <label key={key.id} data-unavailable={occupied}>
          <input type="checkbox" checked={checked} disabled={occupied}
            onChange={() => update({ projectName: project.name, fullProject: false, historyCount,
              keyIds: checked ? selected.filter((id) => id !== key.id) : [...selected, key.id] })} />
          <span>{key.name} · {key.customerRef || "未登记客户编号"}
            <small>{key.keyPrefix} · {statuses[key.status]}</small>
            <small>{authorization}</small></span>
        </label>;
      })}
    </div>
    {grant && grant.keyIds.length > 0 && <label className="enterpriseCheck">
      <input type="checkbox" checked={grant.fullProject} disabled={!complete}
        onChange={(event) => update({ ...grant, fullProject: event.target.checked })} />
      {!historyMatches ? "项目含未授权给本企业的历史记录，无法开放整张月度账单。"
        : complete ? "确认该项目仅供本企业使用，开放项目额度和整张月度账单" : "可使用已选的有效 Key 并查看其用量和记录。整项目授权需选中同一客户的全部 Key。"}
    </label>}
  </section>;
}

function Editor({ data, company, adminApi, close }: {
  data: Data; company: Company; adminApi: AdminApi; close: (message?: string) => void;
}) {
  const [grants, setGrants] = useState<Grant[]>(() => company.projects.map((p) =>
    ({ projectName: p.projectName, keyIds: p.keyIds, historyCount: p.historyCount, fullProject: p.fullProject && p.billingAvailable !== false })));
  const [enabled, setEnabled] = useState(company.enabled);
  const [billsOnly, setBillsOnly] = useState(Boolean(company.id && company.enabled && !company.projects.length));
  const [email, setEmail] = useState(company.email);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const query = search.trim().toLowerCase();
  const owners = new Map(data.enterprises.map((item) => [item.id, item.name]));
  const projects = data.projects.filter((project) => [project.name, project.displayName,
    ...project.keys.flatMap((key) => [key.name, key.customerRef ?? "", key.keyPrefix, owners.get(key.owner ?? "") ?? ""])]
    .some((value) => value.toLowerCase().includes(query)));
  function update(grant: Grant) {
    const rest = grants.filter((item) => item.projectName !== grant.projectName);
    setGrants(grant.keyIds.length || grant.historyCount ? [...rest, grant] : rest);
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    setProblem("");
    setBusy(true);
    try {
      const result = await adminApi(company.id ? endpoint + "/" + encodeURIComponent(company.id) : endpoint, {
        method: company.id ? "PUT" : "POST",
        body: JSON.stringify({ name: String(fields.get("businessName")).trim(), email: email.trim(), enabled,
          revision: company.revision, projects: grants, ...(billsOnly ? { billsOnly: true } : {}),
          currentPassword: fields.get("currentPassword") }),
      });
      if (!result.id) throw new Error("无法确认授权结果，请刷新核对。");
      close(enabled ? "已保存授权。请企业负责人用指定邮箱注册验证或重新登录工作台。" : "已暂停企业工作台访问。项目 API Key 保持原有状态。");
    } catch (caught) {
      setProblem(caught instanceof Error ? caught.message : "无法保存企业授权，请重试。");
    } finally {
      form.querySelector<HTMLInputElement>('input[name="currentPassword"]')!.value = "";
      setBusy(false);
    }
  }
  return <form className="obCard" autoComplete="off" onSubmit={(e) => void save(e)}>
    <fieldset disabled={busy}>
      <section className="obBlock">
        <div className="obRow"><h3><Building2 size={20} />企业信息</h3>
          <label className="enterpriseCheck"><input type="checkbox" checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)} />启用企业工作台</label></div>
        <div className="obGrid">
          <label>企业名称<input required name="businessName" maxLength={100} defaultValue={company.name} /></label>
          <label>负责人登录邮箱<input required type="email" maxLength={254} value={email}
            onChange={(e) => setEmail(e.target.value)} placeholder="负责人用于登录的邮箱" /></label>
        </div>
        <p className="obHint">首次使用请负责人在网站工作台用该邮箱注册并验证。已有账号可直接登录。保存授权不会自动发送邮件。</p>
        {company.email && company.email !== email.trim().toLowerCase() &&
          <p className="obWarning">更换邮箱将立即撤销原邮箱的企业访问权限。请核实新邮箱归属。</p>}
      </section>
      <section className="obBlock">
        <div className="obRow"><h3>项目与 Key 授权</h3><span>已选 {grants.length} 个项目 · {grants.reduce((n, g) => n + g.keyIds.length, 0)} 把 Key</span></div>
        <label className="enterpriseCheck"><input type="checkbox" checked={billsOnly} disabled={grants.length > 0}
          onChange={e => setBillsOnly(e.target.checked)} />仅开通官 Key 独立查账</label>
        {billsOnly ? <p className="obHint">保存后请在「官 Key 与分账」登记资源并单独授权三列金额。此模式无需签发平台 Key。</p> : <>
        <p className="obHint">可跨客户编号勾选尚未授权的 Key。负责人可在创作空间直接使用勾选的有效 Key，调用会消耗项目额度并可能产生费用。已注销 Key 不能重新分配。新增 Key 需要另行授权。</p>
        {grants.filter((grant) => grant.historyCount).map((grant) => <div className="obRow" key={grant.projectName}>
          <small>{grant.projectName} · 保留 {grant.historyCount} 把已注销 Key 的历史用量{grant.fullProject && "和整项目账单权限"}</small>
          {!grant.keyIds.length && <button type="button" className="secondary"
            onClick={() => update({ ...grant, historyCount: 0 })}>撤销历史授权（保存后不可恢复）</button>}
        </div>)}
        <input type="search" aria-label="搜索项目或 Key" placeholder="搜索项目、客户编号、Key 或授权企业" value={search} onChange={(e) => setSearch(e.target.value)} />
        {projects.map((project) => <ProjectPicker key={project.name} project={project} company={company} owners={owners}
          grant={grants.find((g) => g.projectName === project.name)} update={update} />)}
        {!projects.length && <ConsoleEmptyState title={query ? "没有匹配的项目" : "暂无可授权的企业 Key"}
          description={query ? "请调整搜索条件。" : "请先在「API Keys」为企业项目签发业务 Key。"} />}
        </>}
      </section>
      <footer className="obBlock">
        <div className="obGrid"><label>当前管理员密码<input type="password" autoComplete="current-password"
          required name="currentPassword" maxLength={256} /></label>
          <p className="obHint">保存后相关账号需要重新登录。暂停访问会保留所选 Key，取消勾选可解除关联。</p></div>
        {problem && <p role="alert" className="obWarning">{problem}</p>}
        <div className="obActions">
          <button type="button" className="secondary" onClick={() => close()}>取消</button>
          <button type="submit" className="primary" disabled={busy || (enabled && !billsOnly && !grants.length)}>
            {busy ? "正在保存…" : enabled ? "保存授权" : "保存并暂停访问"}
          </button>
        </div>
      </footer>
    </fieldset>
  </form>;
}

export default function EnterprisePanel({ adminApi }: { adminApi: AdminApi }) {
  const [data, setData] = useState<Data>();
  const [version, setVersion] = useState(0);
  const [problem, setProblem] = useState("");
  const [editing, setEditing] = useState<Company>();
  const [message, setMessage] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    void adminApi(endpoint, { signal: controller.signal }).then((result) => {
      if (!Array.isArray(result.enterprises) || !Array.isArray(result.projects)) throw new Error("无法读取企业授权，请刷新重试。");
      if (!controller.signal.aborted) setData(excludeDeleted(result as unknown as Data));
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setProblem(error instanceof Error ? error.message : "加载企业客户失败。");
    });
    return () => controller.abort();
  }, [adminApi, version]);
  function refresh(note = "") {
    setData(undefined);
    setMessage(note);
    setProblem("");
    setVersion((v) => v + 1);
  }
  const matches = data?.enterprises.filter((company) => [company.name, company.email, ...company.projects.map((p) => p.projectName)]
    .some((value) => value.toLowerCase().includes(query.toLowerCase().trim())));
  return <div className="content obCenter enterpriseAdmin">
    <ConsolePageHeading title={editing ? editing.id ? "编辑企业授权" : "新增企业客户" : "企业工作台授权"}
      description="企业负责人可查看授权数据，并在创作空间直接使用已勾选的业务 Key。"
      actions={!editing && <>
        <button className="iconButton" aria-label="刷新企业客户" onClick={() => refresh()} disabled={!problem && !data}><RefreshCw size={16} /></button>
        <button className="primary" onClick={() => setEditing(empty)} disabled={!data}><Plus size={16} />新增企业</button>
      </>} />
    {problem && <p className="obWarning" role="alert">{problem}</p>}
    {!editing && message && <p role="status" className="obSuccess">{message}</p>}
    {!data && !problem && <ConsoleLoadingState label="正在读取企业客户…" />}
    {data && !data.emailConfigured && <p className="obWarning">尚未启用邮箱登录。请超级管理员在「登录与注册 → 邮箱注册」配置发件邮箱。</p>}
    {data && !editing && <AccessReviews adminApi={adminApi} key={version} />}
    {data && (editing ? <Editor adminApi={adminApi} data={data} company={editing} close={(note) => {
      setEditing(undefined);
      if (note) { setQuery(""); refresh(note); }
    }} /> : <section className="obCard">
      <div className="obBlock"><div className="obRow"><h3>全部企业 · {data.enterprises.length}</h3>
        <a className="secondary" href="/workspace/app/" target="_blank" rel="noreferrer">打开客户工作台</a></div>
        <input type="search" placeholder="搜索企业名称、邮箱或项目名" aria-label="搜索企业" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      {matches?.map((company) => <article key={company.id} className="obBlock">
        <div className="obRow"><div><h3>{company.name}
          <span className="obStatus" data-stage={!company.enabled ? "cancelled" : company.verification === "verified" ? "complete" : ""}>
            {!company.enabled ? "已暂停" : company.verification === "verified" ? "邮箱已验证" : company.verification === "disabled" ? "账号已停用" : "待验证邮箱"}
          </span></h3><small>{company.email}</small></div>
          <button className="secondary" aria-label={"编辑授权 " + company.name} onClick={() => setEditing(company)}>编辑授权</button></div>
        <div className="obTags">{company.projects.map((grant) => <code key={grant.projectName}>
          {grant.projectName} · {grant.keyIds.length ? `${grant.keyIds.length} 把 Key` : "仅历史记录"} · {grant.billingAvailable ? "含账单" : "部分授权"}</code>)}
          {!company.projects.length && <small>{company.enabled ? "未授权平台 Key · 官 Key 查账需单独授权" : "暂无项目授权"}</small>}</div>
        {company.projects.some((p) => p.fullProject && !p.billingAvailable) &&
          <p className="obWarning">项目归属发生变化，整项目账单已隐藏。请重新核对 Key。</p>}
      </article>)}
      {!matches?.length && <ConsoleEmptyState title={query ? "没有匹配的企业" : "暂无企业客户"}
        description={query ? "请调整搜索条件。" : "点击「新增企业」，为负责人邮箱授权已有项目和 Key。"} />}
    </section>)}
  </div>;
}
