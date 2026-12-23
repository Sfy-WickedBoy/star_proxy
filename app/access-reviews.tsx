"use client";

import { useEffect, useState, type FormEvent } from "react";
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

  return <details className="obCard" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>企业视频授权{items && " · 待审批 " + items.filter(i => i.status === "pending").length}</summary>
    {problem && <p role="alert">{problem}</p>}
    {!problem && !items && <p role="status">正在读取申请…</p>}
    {items?.length === 0 && <p>暂无申请</p>}
    {items?.map(item => {
      const pending = item.status === "pending";
      const expired = item.status === "approved" && Number(item.expires) * 1000 <= now;
      return <details key={item.id} className="enterpriseChoice">
        <summary>{item.company} · {item.project_name} · {expired ? "已到期" : states[item.status]}</summary>
        <p>{item.registration} · {item.contact} · {item.phone}</p>
        <p>用途 {item.purpose}</p>
        <p>签署时间 {item.signed_at} UTC {item.commitment}</p>
        {item.reviewer && <p>审批人 {item.reviewer} · {item.reviewed_at} UTC {item.permission_ref}</p>}
        {item.expires && <p>授权截止 {new Date(item.expires * 1000).toLocaleString()}</p>}
        {(pending || (item.status === "approved" && !expired)) && <form onSubmit={event => void decide(event, item.id)}>
          <fieldset disabled={busy}>
            {pending && <>
              <p>请核验企业身份及上游对该项目全部视频模型和用途的许可。未经许可不得批准。</p>
              <label>上游许可编号 <input name="permission" maxLength={150} placeholder="仅填编号，勿填密钥" /></label>
              <label>授权截止（本地时间） <input type="datetime-local" name="expires" /></label>
              <label className="enterpriseCheck"><input type="checkbox" name="confirmed" />已核验上游许可及适用范围</label>
            </>}
            <div className="obRow">
              <select name="decision" required aria-label="审批决定" defaultValue="">
                <option value="" disabled>选择操作</option>
                {pending ? <><option value="approved">批准</option><option value="rejected">拒绝</option></>
                  : <option value="revoked">撤销授权</option>}
              </select>
              <input type="password" name="password" required autoComplete="current-password" placeholder="当前管理员密码" />
              <button type="submit">确认操作</button>
            </div>
          </fieldset>
        </form>}
      </details>;
    })}
  </details>;
}
