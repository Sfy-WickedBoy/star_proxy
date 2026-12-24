import { useEffect, useEffectEvent, useRef, useState, type FormEvent } from "react";
import { CustomerApiError, customerApi } from "./api";
import { ArrowRight, Check, CheckCircle2, ChevronRight, Layers3, LoaderCircle, Refresh, ShieldCheck } from "./icons";
import { KeyDialog } from "./key-access";
import { friendlyError } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";
import "./project-access.css";

const path = "/api/customer/enterprise/access";
const title = "企业专项服务使用责任书";
const expiryFormat = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Shanghai" });
type Access = {
  enabled: boolean; owner: boolean; status: "pending" | "approved" | "rejected" | "revoked" | null;
  expires: number | null; commitment: string;
};
type Scope = { company: string; project: string; displayName: string };
type Draft = { registration: string; contact: string; phone: string; purpose: string };
type Step = "read" | "details" | "done";

export default function ProjectAccess({ company, project, displayName, refresh, noticeOnly, modelId }: Scope & {
  refresh: () => void; noticeOnly?: boolean; modelId?: string;
}) {
  const query = "?projectName=" + encodeURIComponent(project);
  const { data, loading, error, reload } = useCustomerData<Access>(path + query);
  const [open, setOpen] = useState(false);
  const [now, setNow] = useState(Date.now);
  const active = Boolean(data?.expires && data.expires * 1000 > now && data.status === "approved");
  const enabled = Boolean(active && data?.enabled);

  function recheck() {
    setOpen(false);
    setNow(Date.now());
    reload();
    refresh();
  }

  const invalidate = useEffectEvent(recheck);
  useEffect(() => {
    if (!data || (!active && data.status !== "pending" && !noticeOnly)) return;
    const controller = new AbortController();
    const { signal } = controller;
    // Long grants can exceed the maximum browser timeout.
    let expiry: number;
    function scheduleExpiry(deadline: number) {
      const left = deadline - Date.now();
      expiry = window.setTimeout(() => {
        if (deadline > Date.now()) scheduleExpiry(deadline);
        else invalidate();
      }, Math.min(Math.max(left, 0), 2147483647));
    }
    if (active && data.expires) scheduleExpiry(data.expires * 1000);
    const verify = async () => {
      if (document.visibilityState !== "visible") return;
      const current = await customerApi<Access>(path + query, { signal }).catch(() => null);
      if (signal.aborted) return;
      if (!current) {
        if (active) invalidate();
        return;
      }
      if (current.enabled !== data.enabled || current.expires !== data.expires
        || current.owner !== data.owner || current.status !== data.status) invalidate();
    };
    const timer = window.setInterval(verify, 60000);
    document.addEventListener("visibilitychange", verify);
    return () => {
      controller.abort();
      window.clearTimeout(expiry);
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", verify);
    };
  }, [active, data, query, noticeOnly]);

  if (noticeOnly && !enabled) return null;

  if (loading) return <p className="permissionRow" role="status">正在核对项目权限…</p>;
  if (error || !data) return <div className="permissionRow" role="alert">
    {error || "项目权限暂不可用"}<button className="textButton" onClick={reload}>重新加载</button>
  </div>;
  if (!data.owner && !enabled) return null;

  const pending = data.status === "pending";
  const notice = enabled ? "已开通" : pending ? "申请已提交，等待审核" : active ? "已审批，请核对项目 Key"
    : data.status === "approved" ? "授权已过期" : data.status === "revoked" ? "授权已撤销"
      : data.status === "rejected" ? "申请未通过" : "";
  const scope = { company, project, displayName };
  if (noticeOnly) return <>
    <div className="requestAlerts guideNotice" role="status">
      <CheckCircle2 size={18} aria-hidden="true" />
      <span>{displayName || project} 已开通视频生成，接入文档已就绪。</span>
      <button type="button" aria-haspopup="dialog" className="textButton" onClick={() => setOpen(true)}>
        查看视频接入文档 <ChevronRight size={16} aria-hidden="true" />
      </button>
    </div>
    {open && <Guide query={query} expires={data.expires!} scope={scope} modelId={modelId}
      close={() => setOpen(false)} recheck={recheck} />}
  </>;
  return <>
    <div className="permissionRow">
      <span className="permissionProject"><Layers3 size={17} aria-hidden="true" />
        <span>当前项目</span><b title={project}>{displayName || project}</b>
      </span>
      <div className="permissionActions">
        {notice && <span role="status">{notice}</span>}
        {pending || (active && !enabled)
          ? <button className="textButton" type="button" onClick={recheck}>
              <Refresh size={15} aria-hidden="true" />刷新进度</button>
          : <button type="button" className="textButton" aria-haspopup="dialog" onClick={() => setOpen(true)}>
              {enabled ? "接入文档" : data.status ? "重新申请" : "权限升级"}<ChevronRight size={16} aria-hidden="true" />
            </button>}
      </div>
    </div>
    {open && enabled && <Guide query={query} expires={data.expires!} scope={scope}
      close={() => setOpen(false)} recheck={recheck} />}
    {open && data.owner && !pending && !active &&
      <Application scope={scope} commitment={data.commitment} recheck={recheck} close={() => setOpen(false)} />}
  </>;
}

function ProjectIdentity({ scope }: { scope: Scope }) {
  return <dl className="permissionIdentity">
    <div><dt>申请企业</dt><dd>{scope.company}</dd></div>
    <div><dt>申请项目</dt><dd>{scope.displayName || scope.project}
      {scope.displayName && scope.displayName !== scope.project && <span> · {scope.project}</span>}</dd></div>
  </dl>;
}

function validate(draft: Draft): [keyof Draft, string] | undefined {
  if (!/^[0-9A-HJ-NPQRTUWXY]{18}$/.test(draft.registration)) return ["registration", "请核对营业执照上的 18 位统一社会信用代码。"];
  if (!draft.contact) return ["contact", "请填写企业负责人姓名。"];
  if (!/^\+?[0-9 -]{6,24}$/.test(draft.phone) || draft.phone.replace(/\D/g, "").length < 6)
    return ["phone", "请填写有效的联系电话，至少包含 6 位数字。"];
  if (draft.purpose.length < 5) return ["purpose", "请用至少 5 个字说明服务名称、用途及使用范围。"];
}

function Application({ scope, commitment, close, recheck }: {
  scope: Scope; commitment: string; close: () => void; recheck: () => void;
}) {
  const [step, setStep] = useState<Step>("read");
  const [draft, setDraft] = useState<Draft>({ registration: "", contact: "", phone: "", purpose: "" });
  const [accepted, setAccepted] = useState(false);
  const [problem, setProblem] = useState("");
  const [invalid, setInvalid] = useState<keyof Draft>();
  const [needsReload, setNeedsReload] = useState(false);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, [step]);

  function changeStep(next: Step) {
    setProblem("");
    setInvalid(undefined);
    setAccepted(false);
    setStep(next);
  }
  function update(key: keyof Draft, value: string) {
    setDraft(previous => ({ ...previous, [key]: value }));
    if (invalid === key) { setInvalid(undefined); setProblem(""); }
  }
  async function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (locked.current || step !== "details" || !accepted || !commitment?.trim() || needsReload) return;
    const fields = {
      registration: draft.registration.trim(), contact: draft.contact.trim(),
      phone: draft.phone.trim(), purpose: draft.purpose.trim(),
    };
    const issue = validate(fields);
    if (issue) {
      setInvalid(issue[0]);
      setProblem(issue[1]);
      event.currentTarget.querySelector<HTMLElement>('[name="' + issue[0] + '"]')?.focus();
      return;
    }
    locked.current = true;
    setBusy(true);
    setProblem("");
    try {
      await customerApi(path, { method: "POST", body: JSON.stringify({ projectName: scope.project, ...fields, commitment }) });
      changeStep("done");
    } catch (error) {
      if (error instanceof CustomerApiError && (error.status === 409 || error.status === 403 || error.code === "application_invalid")) {
        setNeedsReload(true);
        setAccepted(false);
      }
      setProblem(friendlyError(error, "申请未能提交，请核对资料后重试。"));
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }

  const read = step === "read";
  const done = step === "done";
  const unavailable = !commitment?.trim();
  return <KeyDialog className="permissionDialog" titleId="permission-title" closeLabel="关闭权限升级"
    onClose={done || needsReload ? recheck : close} busy={busy}>
    <div className="permissionTop">
      <ShieldCheck size={19} aria-hidden="true" />权限升级
      {!done && <span>第 {read ? 1 : 2} 步，共 2 步</span>}
    </div>
    {done ? <>
      <div className="permissionReceipt" role="status">
        <CheckCircle2 size={42} aria-hidden="true" />
        <h2 id="permission-title" ref={heading} tabIndex={-1}>申请已提交</h2>
        <p>「{scope.displayName || scope.project}」正在等待审核。可在账号安全中查看进度。</p>
      </div>
      <footer className="permissionFooter"><button className="button primary" onClick={recheck}>完成</button></footer>
    </> : read ? <>
      <article key="document" className="permissionBody permissionLetter">
        <h2 id="permission-title" ref={heading} tabIndex={-1}>{title}</h2>
        <ProjectIdentity scope={scope} />
        {unavailable ? <p role="alert">责任书暂不可用，请重新加载。</p> :
          <ol>{commitment.split(/(?<=。)/u).map((clause, index) => <li key={index}>{clause}</li>)}</ol>}
        <p className="permissionNote">请先与平台确认服务及许可范围。提交申请后须经审核，获批后仅对本项目生效。</p>
      </article>
      <footer className="permissionFooter">
        <button className="button" onClick={close}>暂不申请</button>
        {unavailable ? <button className="button primary" onClick={recheck}>重新加载</button> :
          <button className="button primary" onClick={() => changeStep("details")}>
            填写申请资料<ArrowRight size={17} aria-hidden="true" /></button>}
      </footer>
    </> : <form key="application" className="permissionForm" autoComplete="off" noValidate onSubmit={apply}>
      <div className="permissionBody">
        <h2 id="permission-title" ref={heading} tabIndex={-1}>填写申请资料</h2>
        <ProjectIdentity scope={scope} />
        <fieldset disabled={busy || needsReload}>
          <label className="permissionWide">统一社会信用代码
            <input name="registration" required maxLength={18} spellCheck={false} autoCapitalize="characters"
              aria-describedby="registration-hint" aria-invalid={invalid === "registration"}
              placeholder="请输入 18 位代码" value={draft.registration}
              onChange={e => update("registration", e.target.value.replace(/\s/g, "").toUpperCase())} />
          </label>
          <small className="permissionWide" id="registration-hint">请按申请企业营业执照上的 18 位代码填写。</small>
          <label>负责人姓名
            <input name="contact" required maxLength={80} placeholder="请输入姓名" aria-invalid={invalid === "contact"}
              value={draft.contact} onChange={e => update("contact", e.target.value)} />
          </label>
          <label>联系电话
            <input type="tel" name="phone" required maxLength={24} placeholder="手机号或固定电话" aria-invalid={invalid === "phone"}
              value={draft.phone} onChange={e => update("phone", e.target.value)} />
          </label>
          <label className="permissionWide">服务名称、用途及使用范围
            <textarea name="purpose" required minLength={5} maxLength={500} rows={3} aria-invalid={invalid === "purpose"}
              placeholder="说明申请哪项服务、由谁使用、用于什么场景。请勿填写密钥或密码。"
              value={draft.purpose} onChange={e => update("purpose", e.target.value)} />
          </label>
          <label className="permissionConsent permissionWide">
            <input type="checkbox" required checked={accepted} onChange={e => setAccepted(e.target.checked)} />
            <span>我已阅读并同意《{title}》，并获授权代表本企业签署。</span>
          </label>
        </fieldset>
      </div>
      <footer className="permissionFooter">
        {problem && <p role="alert">{problem}</p>}
        {needsReload ? <button className="button primary" type="button" onClick={recheck}>重新核对权限</button> : <>
          <button className="button" type="button" disabled={busy} onClick={() => changeStep("read")}>上一步</button>
          <button className="button primary" type="submit" disabled={!accepted || busy}>
            {busy ? <LoaderCircle size={16} className="spin" aria-hidden="true" /> : <Check size={16} aria-hidden="true" />}
            {busy ? "提交中…" : "签署并提交申请"}
          </button>
        </>}
      </footer>
    </form>}
  </KeyDialog>;
}

function GuideText({ text, modelId }: { text: string; modelId?: string }) {
  const sections = text.split(/(?=^## )/m);
  const [index, setIndex] = useState(() => modelId
    ? sections.findIndex(section => section.split("\n", 1)[0].split(/[^a-zA-Z0-9._-]+/).includes(modelId)) : -1);
  return <>
    {sections.length > 1 && <label className="guideSections">文档章节
      <select value={index} onChange={event => setIndex(Number(event.target.value))}>
        <option value={-1}>查看全文</option>
        {sections.map((section, i) => <option key={i} value={i}>
          {section.split("\n", 1)[0].replace(/^#+\s*/, "") || "概述"}
        </option>)}
      </select>
    </label>}
    <pre>{sections[index] ?? text}</pre>
  </>;
}

function Guide({ modelId, query, scope, expires, close, recheck }: {
  query: string; scope: Scope; modelId?: string; expires: number; close: () => void; recheck: () => void;
}) {
  const { loading, error, data } = useCustomerData<{ guide: string }>(path + "/guide" + query);
  return <KeyDialog className="permissionDialog permissionGuide" titleId="permission-guide" closeLabel="关闭接入文档" onClose={close}>
    <div className="permissionTop"><ShieldCheck size={19} aria-hidden="true" />项目权限</div>
    <div className="permissionBody">
      <h2 id="permission-guide">视频生成与接入文档</h2>
      <ProjectIdentity scope={scope} />
      <p className="permissionNote">仅限已批准用途，授权截至 {expiryFormat.format(expires * 1000)}（北京时间）。</p>
      {loading ? <p role="status">正在加载文档…</p> : error || !data?.guide
        ? <p role="alert">{error || "文档读取失败"} <button className="textButton" onClick={recheck}>重新验证</button></p>
        : <GuideText text={data.guide} modelId={modelId} />}
    </div>
    <footer className="permissionFooter">
      <button className="button" onClick={close}>关闭</button>
      {data?.guide && <a className="button primary" href="/workspace/studio/tools/?view=create">进入创作空间</a>}
    </footer>
  </KeyDialog>;
}
