import { useState, type FormEvent } from "react";
import { customerApi } from "./api";
import { KeyDialog } from "./key-access";
import { friendlyError } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";
import type { Enterprise } from "./use-enterprise";

const path = "/api/customer/enterprise/members";
type Member = { email: string; projectNames: string[] };
type Directory = { revision: number; members: Member[] };
type Draft = Member & { action: "add" | "edit" | "remove" };

export function ProjectMembers({ scope }: { scope: Enterprise }) {
  const [open, setOpen] = useState(false);
  return <>
    <button className="textButton" onClick={() => setOpen(true)}>管理子用户</button>
    {open && <MemberDialog scope={scope} close={() => setOpen(false)} />}
  </>;
}

function MemberDialog({ scope, close }: { scope: Enterprise; close: () => void }) {
  const { data, loading, error, reload } = useCustomerData<Directory>(path);
  const [draft, setDraft] = useState<Draft>();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [message, setMessage] = useState("");
  const projects = scope.overview.data?.projects ?? [];
  function edit(next?: Draft) {
    setDraft(next);
    setProblem("");
    setMessage("");
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || !data || busy) return;
    const form = event.currentTarget;
    const password = form.elements.namedItem("currentPassword") as HTMLInputElement;
    const email = draft.email.trim().toLowerCase();
    if (draft.action === "add" && data.members.some((m) => m.email === email)) {
      setProblem("该邮箱已添加，请返回列表调整授权。");
      return;
    }
    setBusy(true);
    setProblem("");
    try {
      await customerApi(path, { method: "PUT", body: JSON.stringify({
        revision: data.revision, email, projectNames: draft.action === "remove" ? [] : draft.projectNames,
        currentPassword: password.value,
      }) });
      edit();
      setMessage(draft.action === "remove" ? "已解除项目访问权限。" : "已保存。请通知子用户使用指定邮箱注册验证或重新登录。");
      reload();
    } catch (caught) {
      setProblem(friendlyError(caught, "保存失败，请重试。"));
    } finally {
      password.value = "";
      setBusy(false);
    }
  }
  return <KeyDialog className="memberDialog" titleId="member-title" closeLabel="关闭子用户管理" busy={busy} onClose={close}>
    <h2 id="member-title">{!draft ? "项目子用户" : { add: "添加子用户", edit: "调整项目", remove: "移除子用户" }[draft.action]}</h2>
    {draft?.action !== "remove" && <p className="memberHelp">子用户可查看所选项目的用量和已授权账单，并在创作空间使用项目内所有已授权的有效 Key（含后续增发）。调用会产生费用。只有负责人能申请 Key 和管理成员。</p>}
    {message && <p role="status">{message}</p>}
    {loading ? <p role="status">正在读取子用户…</p> : error ? <p className="inlineError" role="alert">{error}
      <button className="textButton" onClick={reload}>重试</button></p> : data && !draft ? <>
      <div className="requestBar">
        <button className="button primary" disabled={!projects.length || data.members.length >= 200}
          onClick={() => edit({ email: "", projectNames: [], action: "add" })}>添加子用户</button>
        <button className="textButton" onClick={() => { reload(); scope.refresh(); }}>刷新列表</button>
      </div>
      {!projects.length ? <p className="memberEmpty">暂无可分配的项目，请核对企业项目授权。</p>
        : !data.members.length ? <p className="memberEmpty">还没有子用户。建议为每个下游客户分配独立项目。</p>
        : data.members.length >= 200 && <p className="memberHelp">已达到 200 个子用户的上限。</p>}
      {data.members.map((m) => <article className="memberRow" key={m.email}>
        <b>{m.email}</b><small>{m.projectNames.join("、")}</small>
        <div className="requestBar">
          <button className="textButton" onClick={() => edit({ ...m, action: "edit" })}>调整项目</button>
          <button className="quietDanger" onClick={() => edit({ ...m, action: "remove" })}>移除</button>
        </div>
      </article>)}
    </> : draft && <form className="accessEditor" onSubmit={(event) => void save(event)}>
      <label>子用户邮箱<input required type="email" maxLength={254} readOnly={draft.action !== "add"}
        disabled={busy} value={draft.email} placeholder="使用未注册的独立邮箱"
        onChange={(e) => setDraft({ ...draft, email: e.target.value })} /></label>
      {draft.action === "remove" ? <p>确认后该账号立即退出。已交付的业务 Key 仍有效，如需停止外部调用，请联系管理员停用或轮换。</p> : <div className="memberProjects" role="group" aria-label="可访问的项目">
        <p>选择可访问的项目（至少一个）</p>
        {projects.map((p) => {
          const checked = draft.projectNames.includes(p.name);
          return <label key={p.name} className="memberProject">
            <input type="checkbox" checked={checked} disabled={busy} onChange={() => setDraft({ ...draft,
              projectNames: checked ? draft.projectNames.filter((n) => n !== p.name) : [...draft.projectNames, p.name] })} />
            <span>{p.displayName} · {p.name}<small>{p.keyCount} 把 Key · {p.fullProject ? "含项目账单" : "无整张账单"}</small></span>
          </label>;
        })}
      </div>}
      <label>负责人当前密码<input name="currentPassword" type="password" required autoComplete="current-password" disabled={busy} /></label>
      {problem && <p className="inlineError" role="alert">{problem}</p>}
      <div className="requestBar">
        <button className="button" type="button" disabled={busy} onClick={() => edit()}>返回列表</button>
        <button className="button primary" disabled={busy || (draft.action !== "remove" && !draft.projectNames.length)}>
          {busy ? "保存中…" : draft.action === "remove" ? "确认移除" : "保存授权"}
        </button>
      </div>
    </form>}
  </KeyDialog>;
}
