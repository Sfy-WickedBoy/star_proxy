"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ChevronDown } from "lucide-react";
import type { AdminApi } from "./admin-api";

const path = "/api/internal/enterprises/access";
const states = { pending: "待审批", approved: "已批准", revoked: "已撤销", rejected: "未通过" };
type Item = {
  id: string; company: string; registration: string; project_name: string; purpose: string;
  contact: string; phone: string; signed_at: string; commitment: string; status: keyof typeof states;
  expires: number | null; reviewer: string | null; permission_ref: string | null; reviewed_at: string | null;
};

export default function AccessReviews({ adminApi }: { adminApi: AdminApi }) {
  const [open, setOpen] = useState(false);
  const [now] = useState(Date.now);
  const [items, setItems] = useState<Item[]>();
  const [version, refresh] = useState(0);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    void adminApi(path, { signal: controller.signal }).then(result => {
      if (!controller.signal.aborted) {
        setProblem("");
        setItems(result.items as Item[]);
      }
    }).catch(() => { if (!controller.signal.aborted) setProblem("无法读取审批记录，请检查权限并刷新。"); });
    return () => controller.abort();
  }, [adminApi, version, open]);

  async function decide(event: FormEvent<HTMLFormElement>, id: string) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const decision = fields.get("decision");
    setProblem("");
    setBusy(true);
    try {
      await adminApi(path + "/" + id, { method: "POST", body: JSON.stringify({
        decision, currentPassword: fields.get("password"),
        ...(decision === "approved" && { confirmed: fields.has("confirmed"), permission: fields.get("permission"),
          expires: Math.floor(Date.parse(String(fields.get("expires"))) / 1000) }),
      }) });
      setItems(undefined);
      refresh(v => v + 1);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "操作失败，请刷新核对。");
    } finally {
      form.reset();
      setBusy(false);
    }
  }

  const count = items?.filter(item => item.status === "pending").length;
  return <details className="obCard accessReviews" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary className="reviewHeading">
      <span>企业视频授权</span>
      {count !== undefined && <span className="obStatus" data-stage={count ? "pending" : "cancelled"}>待审批 {count}</span>}
      <ChevronDown size={18} aria-hidden />
    </summary>
    {problem && <p className="obWarning" role="alert">{problem}</p>}
    {!problem && !items && <p role="status">正在读取申请…</p>}
    {items?.length === 0 && <p>暂无申请</p>}
    {items?.map(item => {
      const pending = item.status === "pending";
      const active = item.status === "approved" && Number(item.expires) * 1000 > now;
      return <details key={item.id} className="reviewRecord">
        <summary className="reviewHeading">
          <span>{item.company} · {item.project_name}</span>
          <span className="obStatus" data-stage={active ? "complete" : pending ? "pending" : "cancelled"}>
            {item.status === "approved" && !active ? "已到期" : states[item.status]}
          </span>
          <ChevronDown size={18} aria-hidden />
        </summary>
        <div className="reviewBody">
          <dl className="obSummary">
            <div><dt>统一社会信用代码</dt><dd>{item.registration}</dd></div>
            <div><dt>联系人</dt><dd>{item.contact} · {item.phone}</dd></div>
            <div><dt>申请用途</dt><dd>{item.purpose}</dd></div>
            <div><dt>签署时间</dt><dd>{item.signed_at} UTC</dd></div>
            {item.reviewer && <div><dt>审批人</dt><dd>{item.reviewer}</dd></div>}
            {item.reviewed_at && <div><dt>审批时间</dt><dd>{item.reviewed_at} UTC</dd></div>}
            {item.permission_ref && <div><dt>上游许可编号</dt><dd>{item.permission_ref}</dd></div>}
            {!!item.expires && <div><dt>授权截止（本地时间）</dt><dd>{new Date(item.expires * 1000).toLocaleString()}</dd></div>}
          </dl>
          <details className="reviewTerms" open={pending}>
            <summary>企业承诺书</summary>
            <p>{item.commitment}</p>
          </details>
          {pending && <form onSubmit={event => void decide(event, item.id)}>
            <fieldset disabled={busy} className="obBlock">
              <p className="obWarning">请核验企业身份及上游对该项目全部视频模型和用途的许可。未经许可不得批准。</p>
              <div className="obGrid">
                <label>上游许可编号<input name="permission" maxLength={150} placeholder="仅填编号，勿填密钥" /></label>
                <label>授权截止（本地时间）<input type="datetime-local" name="expires" /></label>
              </div>
              <label className="enterpriseCheck"><input type="checkbox" name="confirmed" />已核验上游许可及适用范围</label>
              <div className="reviewActions">
                <label>审批决定
                  <select name="decision" required defaultValue="">
                    <option value="" disabled>选择操作</option>
                    <option value="approved">批准</option>
                    <option value="rejected">拒绝</option>
                  </select>
                </label>
                <ReviewPassword />
                <button className="primary" type="submit">确认操作</button>
              </div>
            </fieldset>
          </form>}
          {active && <RevokeAccess busy={busy} onSubmit={event => void decide(event, item.id)} />}
        </div>
      </details>;
    })}
  </details>;
}

function ReviewPassword() {
  return <label>当前管理员密码
    <input type="password" name="password" required autoComplete="current-password" placeholder="当前管理员密码" />
  </label>;
}

function RevokeAccess({ busy, onSubmit }: { busy: boolean; onSubmit: (event: FormEvent<HTMLFormElement>) => void }) {
  const [open, setOpen] = useState(false);
  return <div className="reviewRevoke">
    {open ? <form onSubmit={onSubmit}>
      <fieldset className="reviewActions" disabled={busy}>
        <input type="hidden" name="decision" value="revoked" />
        <ReviewPassword />
        <button className="secondary" type="button" onClick={() => setOpen(false)}>取消</button>
        <button className="dangerButton" type="submit">确认撤销</button>
      </fieldset>
    </form> : <button className="dangerButton" type="button" disabled={busy} onClick={() => setOpen(true)}>撤销授权</button>}
  </div>;
}
