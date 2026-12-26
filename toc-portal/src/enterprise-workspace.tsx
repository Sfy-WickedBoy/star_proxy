import { ProjectMembers } from "./project-members";
import { CallBill } from "./call-bill";
import { ArkBills } from "./ark-bills";
import { useState } from "react";
import { CopyableId } from "./copy-button";
import { BarChart3, ChevronRight, CircleDollarSign, KeyRound, Layers3, LoaderCircle, LogOut, Refresh, Wallet } from "./icons";
import { money, timeLabel } from "./portal-utils";
import { MonthlyModels } from "./usage-charts";
import { useCustomerData } from "./use-customer-data";
import type { Details, Enterprise, Overview, Project, Quota } from "./use-enterprise";
import "./enterprise-workspace.css";

const statusLabels = { estimated: "预估", confirmed: "待支付", paid: "已支付" };
const quotaLabels: Record<string, string> = {
  readQpm: "查询 RPM", writeQpm: "写入 RPM", tpm: "文本与向量 TPM", maxConcurrency: "最大并发", dailyAssetCreates: "每日新增素材",
  dailyUploadFiles: "每日上传文件", dailyUploadBytes: "每日上传字节", totalAssets: "素材总数", totalStorageBytes: "存储总字节",
};
type Usage = Details["usage"][number];
const number = (value: number) => value.toLocaleString("zh-CN", { maximumFractionDigits: 6 });
const amount = (value: string | null) => value === null ? "—" : money(value);
const calls = (rows: Usage[]) => rows.reduce((n, row) => n + row.calls, 0);

export function Feedback({ error, retry }: { error: string; retry: () => void }) {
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
  const billable = projects.filter(p => p.fullProject && p.statement);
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
    {billing && billable.length > 1 && <CallBill projects={billable} month={data.month} />}
    <section className="entPanel">
      <div className="entHeading"><h2>{billing ? "项目账单" : "全部项目"}</h2>
        <input type="search" aria-label="搜索项目" placeholder="搜索项目名称或标识" value={filter} onChange={(e) => setFilter(e.target.value)} /></div>
      {billing && <p className="entHint">{current ? "本月按最近一次归集结果预估，最终金额以确认账单为准。" : "上月未确认的账单标为预估，不计入待支付。"}
        {totals.pendingCount > 0 && "另有 " + totals.pendingCount + " 项用量待核对。"} 按北京时间次日可查昨日明细（T+1），仅限整项目授权。</p>}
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
        {billing && p.fullProject && <CallBill key={data.month} project={p.name} month={data.month} />}
      </article>)}
      {!visible.length && <p className="emptyPanel">没有匹配的项目</p>}
    </section>
  </>;
}

export function Limits({ quota }: { quota: Quota }) {
  const values = Object.entries(quota ?? {}).filter(([, value]) => value !== null);
  return values.length ? <div className="entTags">{values.map(([key, value]) =>
    <span key={key}>{quotaLabels[key]} <b>{number(value!)}</b></span>)}</div> : <span className="entMuted">未设置额外额度限制</span>;
}

export function WorkspaceContext({ company, member, scope, aggregate, onSelect, onSwitch, onLogout }: {
  company: string; member?: boolean; scope: Enterprise | null; aggregate: boolean; onSelect: (project: string) => void; onSwitch?: () => void; onLogout: () => void;
}) {
  const projects = scope?.overview.data?.projects;
  return <div className="workspaceContext" role="group" aria-label="当前工作空间">
    <div className="contextIdentity">
      <Layers3 size={17} /><b title={scope ? company : undefined}>{scope ? company : "个人工作台"}</b>
      {scope && (aggregate ? <span>全部授权项目</span> :
        <select aria-label="切换项目" disabled={!projects?.length} value={scope.project?.name ?? ""}
          onChange={(event) => onSelect(event.target.value)}>
          {!projects?.length && <option value="">{scope.overview.loading ? "读取项目中…" : "暂无可选项目"}</option>}
          {projects?.map((p) => <option value={p.name} key={p.name}>{p.displayName} · {p.name}</option>)}
        </select>)}
      {scope && !aggregate && <button className="textButton refreshProject" aria-label="刷新项目授权" title="刷新项目授权"
        disabled={scope.overview.loading || scope.details.loading} onClick={scope.refresh}>
        <Refresh size={17} className={scope.overview.loading || scope.details.loading ? "spin" : undefined} />
      </button>}
    </div>
    <div className="contextActions">
      {scope && (member ? <span className="entMuted">项目子用户</span> : <ProjectMembers scope={scope} />)}
      {onSwitch && <button className="textButton" onClick={onSwitch}>{scope ? "个人工作台" : "返回企业工作台"}</button>}
      {scope && <button className="textButton" aria-label="退出企业工作台" onClick={onLogout}><LogOut size={16} />退出</button>}
    </div>
  </div>;
}

function Month({ scope }: { scope: Enterprise }) {
  return <input className="entMonth" aria-label="选择月份" type="month" min="2000-01"
    max={scope.overview.data?.currentMonth} value={scope.month} onChange={(e) => scope.setMonth(e.target.value)} />;
}

export function PortfolioPage({ scope, billing, open }: { scope: Enterprise; billing: boolean; open: (project: string) => void }) {
  const { data, loading, error } = scope.overview;
  const [official, setOfficial] = useState(false);
  const hasArk = Boolean(data?.arkKeyCount);
  const showArk = hasArk && (!data?.projects.length || (billing && official));
  return <section className="standardPage entBody">
    <div className="pageTitleRow"><div><h1>{billing ? "企业账单" : "项目概览"}</h1>
      <p className="pageSubtitle">{showArk ? "北京时间自然月 · 火山方舟官方分账" : "按北京时间自然月统计所有已授权项目。"}</p></div>
      <div className="entRow"><Month scope={scope} />
        <button className="button" disabled={loading} onClick={scope.refresh}>刷新</button></div>
    </div>
    {data && billing && hasArk && data.projects.length > 0 && <div className="arkBillTabs" role="group" aria-label="账单来源">
      <button aria-pressed={!official} onClick={() => setOfficial(false)}>平台项目账单</button>
      <button aria-pressed={official} onClick={() => setOfficial(true)}>火山官 Key 分账 · {data.arkKeyCount}</button>
    </div>}
    {!data ? <Feedback error={error} retry={scope.refresh} /> : showArk ? <ArkBills key={data.month} month={data.month} /> :
      <Portfolio data={data} billing={billing} open={open} />}
  </section>;
}

export function ProjectLimits({ data }: { data: Details }) {
  return <>
    <h2>项目额度</h2>
    {data.fullProject ? <Limits quota={data.quota} /> : <p>仅授权部分数据，可在 API Keys 中查看各把 Key 的额度。</p>}
    <p>项目与 Key 同时有限制时，以更严格的一项为准。</p>
  </>;
}

export function ProjectOverview({ scope, onBilling }: { scope: Enterprise; onBilling: () => void }) {
  const project = scope.project!;
  const bill = project.statement;
  return <section className="walletOverview" aria-label="项目用量与账单">
    <div className="walletAvailable"><span><BarChart3 size={20} />月度成功调用</span>
      <strong>{number(calls(project.usage))} 次</strong><small>{scope.month} · 全部授权 Key</small></div>
    <div className="walletReserve"><span><Wallet size={18} />{bill ? statusLabels[bill.status] : "项目账单"}</span>
      <strong>{amount(bill?.totalYuan ?? null)}</strong>
      <small>{!project.fullProject ? "未授权整张账单" : !bill ? "暂无可见账单" : scope.month + " · 仅本项目"}</small></div>
    <div className="walletRule"><CircleDollarSign size={20} /><div><b>企业按月结算</b>
      <span>项目费用以确认账单为准。</span><button className="textButton" onClick={onBilling}>查看账单明细 →</button></div></div>
  </section>;
}

export function ProjectAside({ data, onKeys }: { data: Details; onKeys: () => void }) {
  return <aside className="usageAside">
    <section className="walletLedger entLimits"><ProjectLimits data={data} />
      <button className="textButton" onClick={onKeys}>查看 Key 额度 →</button></section>
  </aside>;
}

export function ProjectActivity({ scope, keyId, onKey }: { scope: Enterprise; keyId: string; onKey: (id: string) => void }) {
  const [pages, setPages] = useState<number[]>([]);
  const last = pages.at(-1);
  const url = scope.path + (keyId ? "&keyId=" + encodeURIComponent(keyId) : "") + (last ? "&before=" + last : "");
  const filtered = useCustomerData<Details>(keyId || last ? url : null);
  const { data, error, reload } = keyId || last ? filtered : scope.details;
  return <div className="entBody">
    <div className="entRow"><p>按北京时间自然月查看所选 Key 的用量与 HTTP 记录。</p><Month scope={scope} /></div>
    {!data ? <Feedback error={error} retry={reload} /> :
      <Activity data={data} keyId={keyId} changeKey={(id) => { setPages([]); onKey(id); }}
        previous={pages.length ? () => setPages(pages.slice(0, -1)) : undefined}
        next={data.nextBefore ? () => setPages([...pages, data.nextBefore!]) : undefined} />}
  </div>;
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
      <MonthlyModels models={data.usage} days={data.dailyUsage} month={data.month} />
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
