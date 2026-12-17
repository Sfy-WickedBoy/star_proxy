import { useState } from "react";
import type { CustomerAccount, CustomerApiKey, TocModel } from "./api";
import { CopyableId } from "./copy-button";
import { ArrowLeft, BarChart3, ChevronRight, CircleDollarSign, KeyRound, Layers3, LoaderCircle, LogOut, ShieldCheck } from "./icons";
import { modalityLabels } from "./model-catalog";
import { Brand } from "./portal-brand";
import { money, timeLabel } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";
import { SecurityPage } from "./workspace-pages";
import "./enterprise-workspace.css";

type Usage = {
  model: string; calls: number; tokens: number | null; images: number | null;
  videoSeconds: number | null; audioSeconds: number | null; characters: number | null;
};
type Statement = {
  number: string | null; status: "estimated" | "confirmed" | "paid"; updatedAt: string;
  subtotalYuan: string; discountYuan: string; adjustmentYuan: string; totalYuan: string; pendingCount: number;
};
type Project = {
  name: string; displayName: string; fullProject: boolean; keyCount: number; usage: Usage[]; statement: Statement | null;
};
type Overview = {
  month: string; currentMonth: string; projects: Project[];
  billing: { count: number; pendingCount: number; totalYuan: string | null; paidYuan: string | null; unpaidYuan: string | null };
};
type Quota = Record<string, number | null> | null;
type Details = {
  name: string; displayName: string; fullProject: boolean; keys: (CustomerApiKey & { quota: Quota })[];
  quota: Quota; usage: Usage[]; nextBefore: number | null;
  models: Pick<TocModel, "id" | "displayName" | "modality">[] | null;
  logs: { id: number; keyId: string; requestId: string | null; createdAt: string; action: string;
    model: string | null; statusCode: number; durationMs: number }[];
};
type Props = {
  account: CustomerAccount; company: { id: string; name: string }; onPersonal: () => void;
  onLogout: () => void; onBound: (masked: string) => void; bindingError: string; dismissError: () => void;
};
const statusLabels = { estimated: "本月预估", confirmed: "待支付", paid: "已支付" };
const quotaLabels: Record<string, string> = {
  readQpm: "每分钟读取", writeQpm: "每分钟写入", maxConcurrency: "最大并发", dailyAssetCreates: "每日新增素材",
  dailyUploadFiles: "每日上传文件", dailyUploadBytes: "每日上传字节", totalAssets: "素材总数", totalStorageBytes: "存储总字节",
};
const measures = [
  ["tokens", "Token"], ["images", "张图"], ["videoSeconds", "秒视频"], ["audioSeconds", "秒音频"], ["characters", "字符"],
] as const;
const number = (value: number) => value.toLocaleString("zh-CN", { maximumFractionDigits: 6 });
const amount = (value: string | null) => value === null ? "—" : money(value);
const calls = (rows: Usage[]) => rows.reduce((n, row) => n + row.calls, 0);

function measurements(row: Usage) {
  return measures.flatMap(([key, label]) => row[key] === null ? [] : [number(row[key]) + " " + label]).join(" · ") || "用量未知";
}

function Feedback({ error, retry }: { error: string; retry: () => void }) {
  return error ? <p className="inlineError" role="alert">{error}<button className="textButton" onClick={retry}>重试</button></p>
    : <p className="listLoading" role="status"><LoaderCircle className="spin" size={20} />正在读取项目数据…</p>;
}

function StatementLabel({ project }: { project: Project }) {
  const bill = project.statement;
  if (!bill) return <span className="entMuted">{project.fullProject ? "暂无可见账单" : "未授权整张账单"}</span>;
  return <span className="entCost"><strong>{money(bill.totalYuan)}</strong>
    <small>{statusLabels[bill.status]}{bill.pendingCount > 0 && " · " + bill.pendingCount + " 项待核对"}</small></span>;
}

function Portfolio({ data, billing, open }: { data: Overview; billing: boolean; open: (project: string) => void }) {
  const { projects, billing: totals } = data;
  const current = data.month === data.currentMonth;
  const [filter, setFilter] = useState("");
  const visible = projects.filter((p) => (p.displayName + " " + p.name).toLowerCase().includes(filter.toLowerCase().trim()));
  if (!projects.length) return <div className="emptyPanel"><Layers3 /><h2>暂无可查看的企业项目</h2>
    <p>请联系平台管理员核对项目和 Key 授权。</p></div>;
  return <>
    <div className="entMetrics" aria-label="企业汇总">
      <div><span><Layers3 size={18} />{billing ? "可见账单" : "授权项目"}</span><strong>{billing ? totals.count : projects.length}</strong></div>
      {billing && !current ? <>
        <div><span>已支付</span><strong>{amount(totals.paidYuan)}</strong></div>
        <div><span>待支付</span><strong>{amount(totals.unpaidYuan)}</strong></div>
      </> : <>
        <div><span><KeyRound size={18} />API Keys</span><strong>{number(projects.reduce((sum, p) => sum + p.keyCount, 0))}</strong></div>
        <div><span><BarChart3 size={18} />成功调用</span><strong>{number(projects.reduce((sum, p) => sum + calls(p.usage), 0))}</strong></div>
      </>}
      <div><span><CircleDollarSign size={18} />{current ? "本月预估" : "账单合计"}</span>
        <strong>{amount(totals.totalYuan)}</strong><small>仅汇总可见账单</small></div>
    </div>
    <section className="entPanel">
      <div className="entHeading"><h2>{billing ? "项目账单" : "全部项目"}</h2>
        <input type="search" aria-label="搜索项目" placeholder="搜索项目名称或标识" value={filter} onChange={(e) => setFilter(e.target.value)} /></div>
      {billing && <p className="entHint">{current ? "本月按最近一次归集结果预估，最终金额以确认账单为准。" : "仅展示已确认和已支付的账单。"}
        {totals.pendingCount > 0 && "另有 " + totals.pendingCount + " 项用量待核对。"} 不含未获整项目授权的费用。</p>}
      {visible.map((p) => <article className="entProject" key={p.name}>
        <div className="entProjectRow">
          <button className="entProjectName" onClick={() => open(p.name)}>
            <b>{p.displayName}</b><code>{p.name}</code>
          </button>
          {!billing ? <><span><small>API Keys</small>{p.keyCount}</span><span><small>成功调用</small>{number(calls(p.usage))}</span></>
            : <span className="entStatementId">{p.statement?.number || (p.statement ? "预估中" : "—")}</span>}
          <StatementLabel project={p} />
          <button className="textButton" aria-label={"查看项目 " + p.displayName} onClick={() => open(p.name)}>查看项目<ChevronRight size={16} /></button>
        </div>
        {billing && p.statement && <div className="entBreakdown">
          <span>原价 {money(p.statement.subtotalYuan)}</span><span>优惠 {money(p.statement.discountYuan)}</span>
          <span>调整 {money(p.statement.adjustmentYuan)}</span><span>更新于 {timeLabel(p.statement.updatedAt)}</span>
        </div>}
      </article>)}
      {!visible.length && <p className="emptyPanel">没有匹配的项目</p>}
    </section>
  </>;
}

function Limits({ quota }: { quota: Quota }) {
  const values = Object.entries(quota ?? {}).filter(([, value]) => value !== null);
  return values.length ? <div className="entTags">{values.map(([key, value]) =>
    <span key={key}>{quotaLabels[key]} <b>{number(value!)}</b></span>)}</div> : <span className="entMuted">未设置额外额度限制</span>;
}

function Keys({ data, show }: { data: Details; show: (key: string) => void }) {
  return <section className="entPanel"><div className="entHeading"><h2>项目 API Keys</h2>
    <small>仅显示密钥前缀，变更请联系平台管理员。</small></div>
    {data.keys.map((key) => <article key={key.id} className="entKey">
      <div className="entRow"><div className="entRow"><KeyRound size={17} /><b>{key.name}</b>
        <span className="statusBadge">{key.status === "deleted" ? "已注销" : key.status === "disabled" ? "已停用"
          : key.effectiveExpiresAt && new Date(key.effectiveExpiresAt) <= new Date() ? "已到期" : "已启用"}</span>
        <code>{key.keyPrefix}</code></div>
        <button className="textButton" aria-label={"查看 " + key.name + " 用量"} onClick={() => show(key.id)}>查看用量<ChevronRight size={16} /></button>
      </div>
      <div className="entBreakdown"><span>最近使用 {timeLabel(key.lastUsedAt)}</span>
        <span>{key.hasIpLimits ? "已限制来源 IP" : "未限制来源 IP"}</span>
        <span>{key.effectiveExpiresAt ? "到期时间 " + timeLabel(key.effectiveExpiresAt) : "未设到期时间"}</span></div>
      {key.status !== "deleted" && <Limits quota={key.quota} />}
    </article>)}
  </section>;
}

function Resources({ data, retry }: { data: Details; retry: () => void }) {
  return <>
    <section className="entPanel"><div className="entHeading"><h2>项目额度</h2></div>
      <div className="entInset">{data.fullProject ? <Limits quota={data.quota} /> : "仅授权部分数据，请在 API Keys 中查看各自的额度。"}</div>
      <p className="entHint">项目与 Key 同时有限制时，以更严格的一项为准。</p>
    </section>
    <section className="entPanel"><div className="entHeading"><h2>可用模型</h2><a href="/workspace/docs/" className="textButton">API 文档</a></div>
      {data.models === null ? <Feedback error="暂时无法获取模型权限。" retry={retry} />
        : !data.models.length ? <p className="emptyPanel">暂无可用模型，请联系管理员核对项目和 Key 状态。</p>
        : data.models.map((model) => <div key={model.id} className="entRow entInset">
          <div><b>{model.displayName}</b> · {modalityLabels[model.modality]}</div><CopyableId value={model.id} /></div>)}
    </section>
  </>;
}

function Activity({ data, keyId, changeKey, previous, next }: {
  data: Details; keyId: string; changeKey: (keyId: string) => void; previous?: () => void; next?: () => void;
}) {
  return <>
    <section className="entPanel">
      <div className="entHeading"><h2>模型用量</h2><select aria-label="按 Key 筛选" value={keyId} onChange={(e) => changeKey(e.target.value)}>
        <option value="">全部授权 Key</option>{data.keys.map((key) => <option key={key.id} value={key.id}>{key.name} · {key.keyPrefix}</option>)}
      </select></div>
      <p className="entHint">统计所选月份的成功调用，只汇总已返回的用量。</p>
      {data.usage.length ? data.usage.map((row) => <div className="entRow entInset" key={row.model}>
        <b>{row.model}</b><span>{number(row.calls)} 次</span><span>{measurements(row)}</span>
      </div>) : <p className="emptyPanel miniEmpty">所选月份暂无成功调用</p>}
    </section>
    <section className="entPanel">
      <div className="entHeading"><h2>调用记录</h2><small>仅保留最近 30 天的请求</small></div>
      {!data.logs.length ? <p className="emptyPanel miniEmpty">暂无匹配的调用记录</p> :
        data.logs.map((log) => <div key={log.id} className="entLog">
          <div className="entRow"><b>{log.model || log.action}</b>
            <span>{data.keys.find((key) => key.id === log.keyId)?.name}</span>
            <time>{timeLabel(log.createdAt)}</time><span>{number(log.durationMs)} ms</span>
            <span className="statusBadge" data-error={log.statusCode >= 400}>HTTP {log.statusCode}</span>
          </div>
          {log.requestId && <CopyableId label="请求 ID" value={log.requestId} />}
        </div>)}
      {(previous || next) && <div className="entRow entInset">
        <button className="button" disabled={!previous} onClick={previous}>上一页</button>
        <button className="button" disabled={!next} onClick={next}>下一页</button>
      </div>}
    </section>
  </>;
}

type Selection = { tab: string; keyId: string };
const defaultSelection: Selection = { tab: "API Keys", keyId: "" };

function ProjectView({ project, month, selection, onSelect }: {
  project: Project; month: string; selection: Selection; onSelect: (next: Selection) => void;
}) {
  const { tab, keyId } = selection;
  const [pages, setPages] = useState<number[]>([]);
  const search = new URLSearchParams({ projectName: project.name, month });
  if (keyId) search.set("keyId", keyId);
  if (pages.length) search.set("before", String(pages.at(-1)));
  const { data, error, reload } = useCustomerData<Details>("/api/customer/enterprise/project?" + search);
  const next = data?.nextBefore;
  function choose(view: string, currentKey = "") {
    onSelect({ tab: view, keyId: currentKey });
    setPages([]);
  }
  return <>
    <div className="entRow"><div className="segmentGroup" role="group" aria-label="项目详情">
      {["API Keys", "模型与额度", "用量与调用记录"].map((label) =>
        <button key={label} aria-pressed={tab === label} onClick={() => choose(label)}>{label}</button>)}
    </div><StatementLabel project={project} /></div>
    {!data ? <Feedback error={error} retry={reload} />
      : tab === "API Keys" ? <Keys data={data} show={(id) => choose("用量与调用记录", id)} />
      : tab === "模型与额度" ? <Resources data={data} retry={reload} />
      : <Activity data={data} keyId={keyId} changeKey={(id) => choose(tab, id)}
        previous={pages.length ? () => setPages(pages.slice(0, -1)) : undefined}
        next={next ? () => setPages([...pages, next]) : undefined} />}
  </>;
}

export default function EnterpriseWorkspace({ account, company, onPersonal, onLogout, onBound, bindingError, dismissError }: Props) {
  const [section, setSection] = useState(bindingError ? "账号安全" : "项目概览");
  const [month, setMonth] = useState("");
  const [project, setProject] = useState("");
  const [selection, setSelection] = useState(defaultSelection);
  function openProject(name: string) {
    setSelection(defaultSelection);
    setProject(name);
  }
  const security = section === "账号安全";
  const path = "/api/customer/enterprise/overview" + (month ? "?month=" + encodeURIComponent(month) : "");
  const { data, loading, error, reload } = useCustomerData<Overview>(security ? null : path);
  const selected = data?.projects.find((p) => p.name === project);
  const nav = [{ label: "项目概览", icon: Layers3 }, { label: "企业账单", icon: CircleDollarSign }, { label: "账号安全", icon: ShieldCheck }];
  return <div className="workspaceShell enterpriseShell">
    <header className="workspaceHeader">
      <div className="workspaceIdentity"><Brand /><span className="workspaceLabel">企业工作台</span></div>
      <nav className="workspaceNav" aria-label="企业工作台导航">{nav.map(({ label, icon: Icon }) =>
        <button className={"navItem" + (section === label ? " active" : "")} key={label} aria-current={section === label ? "page" : undefined}
          onClick={() => { setSection(label); setProject(""); }}><Icon size={18} />{label}</button>)}</nav>
      <div className="headerActions">
        {account.personalWorkspaceReady && <button className="textButton" onClick={onPersonal}>个人工作台</button>}
        <button className="textButton" onClick={onLogout} aria-label="退出企业工作台"><LogOut size={17} /><span>退出</span></button>
      </div>
    </header>
    <main className="workspaceContent">
      {security ? <>
        {bindingError && <div className="inlineError" role="alert">{bindingError}<button className="textButton" onClick={dismissError}>关闭提示</button></div>}
        <SecurityPage account={account} onLogout={onLogout} onBound={onBound} />
      </> : <div className="entBody">
        <div className="pageTitleRow"><div>
          {project && <button className="textButton" onClick={() => setProject("")}><ArrowLeft size={16} />返回{section}</button>}
          <h1>{selected?.displayName || company.name}</h1>
          <p className="pageSubtitle">{selected ? company.name + " · " + selected.name : "企业工作台 · " + account.email}</p>
        </div><div className="entRow">
          {selected && <select aria-label="切换项目" value={project} onChange={(e) => openProject(e.target.value)}>
            {data?.projects.map((p) => <option value={p.name} key={p.name}>{p.displayName} · {p.name}</option>)}</select>}
          <input aria-label="选择月份" type="month" min="2000-01" max={data?.currentMonth}
            value={month || data?.month || ""} onChange={(e) => setMonth(e.target.value)} />
          <button className="button" disabled={loading} onClick={reload}>刷新</button>
        </div></div>
        {!data ? <Feedback error={error} retry={reload} /> : selected ? <ProjectView key={selected.name + data.month}
          project={selected} month={data.month} selection={selection} onSelect={setSelection} />
          : <Portfolio data={data} billing={section === "企业账单"} open={openProject} />}
      </div>}
    </main>
  </div>;
}
