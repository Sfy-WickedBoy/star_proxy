import { useEffect, useState, type FormEvent } from "react";
import { customerApi } from "./api";
import { useCustomerData } from "./use-customer-data";
import { friendlyError } from "./portal-utils";

const path = "/api/customer/enterprise/access";
type Access = { enabled: boolean; owner: boolean; status: string | null; expires: number | null; commitment: string };

export default function ProjectAccess({ project, refresh }: { project: string; refresh: () => void }) {
  const query = "?projectName=" + encodeURIComponent(project);
  const { data, loading, error, reload } = useCustomerData<Access>(path + query);
  const [now] = useState(Date.now);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    if (!data?.enabled || !data.expires) return;
    // Never leave a previously loaded guide visible past its grant.
    const left = data.expires * 1000 - Date.now();
    const expiry = left > 0 && left <= 2147483647 ? window.setTimeout(() => {
      reload();
      refresh();
    }, left) : undefined;
    let closed = false;
    const verify = async () => {
      if (document.visibilityState !== "visible") return;
      const current = await customerApi<Access>(path + query).catch(() => null);
      if (!closed && (!current?.enabled || current.expires !== data.expires)) {
        reload();
        refresh();
      }
    };
    const timer = window.setInterval(verify, 60000);
    document.addEventListener("visibilitychange", verify);
    return () => {
      closed = true;
      window.clearTimeout(expiry);
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", verify);
    };
  }, [data, query, refresh, reload]);
  if (loading) return <p role="status">正在核对项目权限…</p>;
  if (error || !data) return <p role="alert">{error || "权限不可用"} <button onClick={reload}>重试</button></p>;
  if (!data.owner && !data.enabled) return null;
  const expires = data.expires ? new Date(data.expires * 1000) : null;
  const active = expires && expires.getTime() > now && data.status === "approved";
  async function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !data) return;
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setProblem("");
    try {
      await customerApi(path, { method: "POST", body: JSON.stringify({
        projectName: project, registration: fields.get("registration"), contact: fields.get("contact"),
        phone: fields.get("phone"), purpose: fields.get("purpose"), commitment: data.commitment,
      }) });
      reload();
      refresh();
    } catch (e) {
      setProblem(friendlyError(e, "申请失败，请核对资料后重试。"));
    } finally { setBusy(false); }
  }
  return <details className="walletLedger projectAccess" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>{data.enabled ? "视频生成与接入文档" : "专项服务申请"} · {project}</summary>
    {data.enabled ? <>
      <p>授权截至 {expires && expires.toLocaleString()}。仅限本企业在已批准用途内使用。</p>
      <a className="button primary" href="/workspace/studio/tools/?view=create">进入创作空间</a>
      {open && <Guide query={query} reload={reload} />}
    </> : data.status === "pending" || active ? <p>{active ? "已审批，请核对企业 Key 状态。" : "申请已提交，等待审核。"}</p>
      : <form onSubmit={apply}>
        {data.status && <p>{data.status === "approved" ? "授权已过期" : data.status === "revoked" ? "授权已撤销" : "申请未通过"}，可重新申请。</p>}
        <fieldset disabled={busy}>
          <legend>请先与平台确认拟申请的生成服务与许可范围</legend>
          <label>统一社会信用代码 <input name="registration" required pattern="[0-9A-HJ-NPQRTUWXY]{18}" maxLength={18} /></label>
          <label>负责人 <input name="contact" required maxLength={80} /></label>
          <label>联系电话 <input type="tel" name="phone" required minLength={6} maxLength={24} /></label>
          <label>服务名称、用途及使用范围 <textarea name="purpose" required minLength={5} maxLength={500} /></label>
          <label><input type="checkbox" required /> 我代表企业确认以下使用承诺</label>
          <p>{data.commitment}</p>
          <button className="button primary" type="submit">{busy ? "提交中…" : "签署并提交申请"}</button>
          {problem && <p role="alert">{problem}</p>}
        </fieldset>
      </form>}
  </details>;
}

function Guide({ query, reload }: { query: string; reload: () => void }) {
  const { loading, error, data } = useCustomerData<{ guide: string }>(path + "/guide" + query);
  if (loading) return <p role="status">正在加载文档…</p>;
  if (error || !data) return <p role="alert">{error || "文档读取失败"} <button onClick={reload}>重新验证</button></p>;
  return <pre>{data.guide}</pre>;
}
