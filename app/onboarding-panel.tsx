"use client";

import { useEffect, useRef, useState } from "react";
import { Download, FileUp, Plus, RefreshCw } from "lucide-react";
import type { AdminApi } from "./admin-api";
import { ConsoleEmptyState, ConsoleLoadingState, ConsolePageHeading } from "./console-ui";
import OnboardingForm from "./onboarding-form";
import { Delivery, OrderDetail, Progress } from "./onboarding-order";
import {
  emptySpec, endpoint, parseImport, readyFor, stageTitles, template, txtDraft, type Order, type Spec, type TxtInfo, type Workspace,
} from "./onboarding";
import "./onboarding.css";

const fileUrl = "data:application/json;charset=utf-8," + encodeURIComponent(JSON.stringify(template, null, 2));
const txtTemplateUrl = "data:text/plain;charset=utf-8," + encodeURIComponent(
  "\uFEFF项目名：\r\napi-key：\r\n用户名：\r\nak：\r\nsk：\r\n模型：\r\n",
);
const filters = ["全部", "待我处理", "进行中", "已结束"];

function Inbox({ data, supervisor, busy, selected, onSelect, onAction }: {
  data: Workspace; supervisor: boolean; busy: boolean; selected: string;
  onSelect: (id: string) => void; onAction: (order: Order, action: string, payload?: Record<string, unknown>) => void;
}) {
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState(0);
  const pending = data.orders.filter((order) => readyFor(order, supervisor));
  const matching = data.orders.filter((order) => {
    const complete = ["complete", "cancelled"].includes(order.stage);
    if (filter === 1 && !readyFor(order, supervisor) || filter === 2 && complete || filter === 3 && !complete) return false;
    return [order.id, order.spec.customerName, order.spec.projectName, order.spec.customerRef].some((value) =>
      value.toLowerCase().includes(search.trim().toLowerCase()));
  });
  const current = matching.find((item) => item.id === selected) ?? matching.find((item) => readyFor(item, supervisor)) ?? matching[0];
  if (!data.orders.length) return <section className="obCard obBlock">
    <Progress stage="project" />
    <ConsoleEmptyState title="暂无开通单" description={supervisor ?
      "导入 TXT、JSON 或手工新建开通单。提交后普通管理员可在这里确认项目。" : "超级管理员提交开通单后，项目会出现在这里。"} />
  </section>;
  return <div className="obInbox">
    <section className="obCard obList" aria-label="客户开通单">
      <div className="obBlock">
        <div className="obRow"><h3>开通单 · {data.orders.length}</h3><span className="obHint">{pending.length} 项待我处理</span></div>
        <input type="search" disabled={busy} aria-label="搜索开通单" placeholder="客户、编号、项目名或单号" value={search} onChange={(e) => setSearch(e.target.value)} />
        <div className="obFilters">{filters.map((label, i) => <button key={label} disabled={busy}
          aria-pressed={filter === i} onClick={() => setFilter(i)}>{label}</button>)}</div>
      </div>
      <div className="obItems">
        {matching.map((item) => <button type="button" key={item.id} disabled={busy}
          aria-current={current?.id === item.id ? "true" : undefined} onClick={() => onSelect(item.id)}>
          <span className="obRow"><b>{item.spec.customerName}</b>
            <span className="obStatus" data-stage={item.stage}>{stageTitles[item.stage]}</span></span>
          <small>{item.spec.customerRef} · {item.spec.projectName}</small>
          {item.updatedAt && <small>更新于 {new Date(item.updatedAt.replace(" ", "T") + "Z").toLocaleString("zh-CN")}</small>}
        </button>)}
      </div>
    </section>
    {current ? <OrderDetail key={current.id + current.stage} order={current} catalog={data.models} busy={busy} supervisor={supervisor}
      onAction={(action, payload) => onAction(current, action, payload)} /> :
      <ConsoleEmptyState title="没有匹配的开通单" description="请调整筛选条件或搜索词。" />}
  </div>;
}

export default function OnboardingPanel({ adminApi, supervisor, onChanged }: {
  adminApi: AdminApi; supervisor: boolean; onChanged: () => void;
}) {
  const [data, setData] = useState<Workspace>();
  const [reload, setReload] = useState(0);
  const [problem, setProblem] = useState("");
  const [pending, setPending] = useState(false);
  const [parsing, setParsing] = useState<AbortController>();
  const busy = pending || Boolean(parsing);
  const [editing, setEditing] = useState<{ spec: Spec; txt?: TxtInfo }>();
  const [selected, setSelected] = useState("");
  const [delivery, setDelivery] = useState<{ order: Order; secret: string }>();
  const file = useRef<HTMLInputElement>(null);
  const txtInput = useRef<HTMLInputElement>(null);
  const txtFile = useRef<File | null>(null);
  useEffect(() => () => parsing?.abort(), [parsing]);
  useEffect(() => {
    const controller = new AbortController();
    void adminApi(endpoint, { signal: controller.signal }).then((result) => {
      if (controller.signal.aborted) return;
      if (!Array.isArray(result.orders) || !Array.isArray(result.models)) throw new Error("无法识别开通单，请刷新重试。");
      setData(result as unknown as Workspace);
    }).catch((caught) => {
      if (!controller.signal.aborted) setProblem(caught instanceof Error ? caught.message : "开通单加载失败。");
    });
    return () => controller.abort();
  }, [adminApi, reload]);

  function refresh() {
    setProblem("");
    setData(undefined);
    setReload((value) => value + 1);
  }

  function closeEditor() {
    txtFile.current = null;
    setEditing(undefined);
    setProblem("");
  }

  async function readJson(upload: File) {
    if (!supervisor || !data || busy) return;
    setPending(true);
    setProblem("");
    try {
      if (/\.txt$/i.test(upload.name)) throw new Error("TXT 文件请使用「导入 TXT」。");
      if (upload.size > 64 * 1024) throw new Error("开通单不能超过 64 KiB。");
      const raw = await upload.text();
      setEditing({ spec: parseImport(raw, data) });
    } catch (caught) {
      setProblem(caught instanceof Error ? caught.message : "无法读取开通单。");
    } finally { setPending(false); }
  }

  async function parseTxt(upload: File) {
    if (!supervisor || !data || busy) return;
    closeEditor();
    if (!/\.txt$/i.test(upload.name) || !upload.size || upload.size > 64 * 1024) {
      setProblem("请选择非空的 TXT 文件，大小不能超过 64 KiB。");
      return;
    }
    const controller = new AbortController();
    setParsing(controller);
    try {
      const result = await adminApi(endpoint + "/parse-txt", {
        method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: upload, signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setEditing(txtDraft(result, data));
      txtFile.current = upload;
    } catch (caught) {
      if (!controller.signal.aborted) setProblem(caught instanceof Error ? caught.message : "无法解析 TXT，请重新导入。");
    } finally {
      if (!controller.signal.aborted) setParsing(undefined);
    }
  }

  async function submit(path: string, payload?: Spec | Record<string, unknown> | FormData) {
    if (busy || !data) return;
    setProblem("");
    setPending(true);
    try {
      const body = payload instanceof FormData ? payload : payload && JSON.stringify(payload);
      const result = await adminApi(endpoint + path, { method: "POST", body });
      const order = result.order as Order;
      if (!order?.id) throw new Error("未能确认操作结果，请刷新核对进度。");
      setData({ ...data, orders: [order, ...data.orders.filter((item) => item.id !== order.id)] });
      setSelected(order.id);
      closeEditor();
      if (typeof result.secret === "string" && result.secret) setDelivery({ order, secret: result.secret });
      if (!supervisor) onChanged();
      if (window.scrollY) window.scrollTo({ top: 0 });
    } catch (caught) {
      setProblem(caught instanceof Error ? caught.message : "操作未确认，请刷新核对进度。");
      if (window.scrollY) window.scrollTo({ top: 0 });
    } finally { setPending(false); }
  }

  function createOrder(spec: Spec, credentials?: FormData) {
    if (!supervisor || busy) return;
    if (!editing?.txt) return void submit("", spec);
    if (!credentials || !txtFile.current) {
      setProblem("请重新导入 TXT。");
      return;
    }
    credentials.set("file", txtFile.current, "onboarding.txt");
    credentials.set("spec", JSON.stringify(spec));
    void submit("/import-txt", credentials);
  }

  if (delivery) return <div className="content obCenter"><Delivery {...delivery} catalog={data?.models ?? []} close={() => setDelivery(undefined)} /></div>;
  return <div className="content obCenter">
    <ConsolePageHeading title={editing?.txt ? "核对 TXT 开通单" : editing ? "新建开通单" : "客户开通单"}
      description={editing?.txt ? "请核对客户、项目和模型权限。提交时将校验火山项目。" :
        editing ? "填写客户资料，预览时将只读校验火山项目。" : supervisor ?
        "登记客户资料，待项目确认后授权方舟渠道。" : "确认本地项目，待渠道授权后核对来源并签发业务 Key。"}
      actions={!editing && <>
        <button className="iconButton" disabled={busy || (!data && !problem)} aria-label="刷新开通单" onClick={refresh}><RefreshCw size={16} /></button>
        {supervisor && <>
          <a className="secondary" href={fileUrl} download="customer-onboarding.json"><Download size={16} />下载 JSON 模板</a>
          <input type="file" accept=".json,application/json" ref={file} hidden aria-label="选择开通单文件" onChange={(event) => {
            const upload = event.currentTarget.files?.[0];
            event.currentTarget.value = "";
            if (upload) void readJson(upload);
          }} />
          <button className="secondary" disabled={busy || !data} onClick={() => file.current?.click()}><FileUp size={16} />导入 JSON</button>
          <button className="primary" disabled={busy || !data} onClick={() => { setProblem(""); setEditing({ spec: emptySpec }); }}><Plus size={16} />新建开通单</button>
        </>}
      </>} />
    {problem && <p className="obWarning" role="alert">{problem}</p>}
    {!data && !problem && <ConsoleLoadingState label="正在读取开通单…" />}
    {data && supervisor && (!editing || editing.txt) && <section className="obCard obBlock obTxtImport">
      <div>
        <h3>使用火山账号 TXT 开通</h3>
        <p>每行填一项，支持 UTF-8 或 GBK，最大 64 KiB。选中文件后立即上传并自动填表，缺项可在这里补齐。</p>
        <p className="obHint">国内 Seedance 接入点可按 <code>seedance2.0-mini：ep-…</code> 逐行填写，支持中英文冒号。若填写了模型列表，只匹配列表中的模型。</p>
        <p className="obHint">提交后加密保留原件，不提供明文下载，本机文件不变。登录地址和密码无需提供，如已填写会随原件保存。未匹配的音频接入点不会自动授权。</p>
      </div>
      <input type="file" accept=".txt" ref={txtInput} hidden aria-label="选择开通单 TXT 文件" onChange={(event) => {
        const upload = event.currentTarget.files?.[0];
        event.currentTarget.value = "";
        if (upload) void parseTxt(upload);
      }} />
      {parsing ? <div className="obActions">
        <span role="status">正在上传并解析 TXT…</span>
        <button className="secondary" onClick={() => { parsing.abort(); setParsing(undefined); }}>取消上传</button>
      </div> : <div className="obTxtActions">
        <button className="primary" disabled={busy} onClick={() => txtInput.current?.click()}>
          <FileUp size={16} />{editing ? "重新选择 TXT" : "导入 TXT"}
        </button>
        {!editing && <a href={txtTemplateUrl} download="customer-onboarding.txt">下载 TXT 模板</a>}
      </div>}
    </section>}
    {data && supervisor && editing && !editing.txt && !data.references?.length && <p className="obWarning">
      手工新建和 JSON 导入需要凭证引用。请在服务端配置 VOLCENGINE_ONBOARDING_ACCOUNTS_JSON 后刷新，或取消并导入 TXT。
    </p>}
    {data && (supervisor && editing ? <OnboardingForm adminApi={adminApi} workspace={data} initial={editing.spec} txt={editing.txt} busy={busy}
      onClose={closeEditor} onSubmit={createOrder} /> :
      <Inbox data={data} supervisor={supervisor} busy={busy} selected={selected}
        onSelect={(id) => { setSelected(id); setProblem(""); }}
        onAction={(order, action, payload) => void submit("/" + encodeURIComponent(order.id) + "/" + action, payload)} />)}
  </div>;
}
