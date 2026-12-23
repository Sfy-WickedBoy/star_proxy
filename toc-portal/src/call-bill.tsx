import { useState } from "react";
import {
  DownloadRegular, FileChartColumnRegular, FilterRegular, FullscreenRegular, Settings2Regular,
} from "@mingcute/react/core-regular";
import { ChevronDown, LoaderCircle, Refresh } from "./icons";
import { money } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";
import { BillDialog, SettingsDialog } from "./bill-settings";
import { FilterTags, MainFilters } from "./bill-filters";
import { BillQueryDialog } from "./bill-export";
import { BillTable } from "./bill-table";
import {
  billPath, filterEntries, groupNames, readSettings, settingsKey, visibleColumns,
  type Bill, type BillGroup, type Filters, type Period, type ProjectOption, type Sort, type TableSettings,
} from "./bill-options";
import "./call-bill.css";

type Props = { project?: string; projects?: ProjectOption[]; month?: string };
type Mode = "filters" | "settings" | "export";

function beijingDay(offset = 0) {
  return new Date(new Date().getTime() + 8 * 3600000 + offset * 86400000).toISOString().slice(0, 10);
}

export function CallBill({ project, projects, month }: Props) {
  const [open, setOpen] = useState(false);
  const scope = projects ?? (project ? [{ name: project, displayName: project }] : []);
  return <section className="callBill">
    {open ? <Details key={JSON.stringify([month, ...scope.map(p => p.name)])}
      projects={scope} month={month} close={() => setOpen(false)} /> :
      <button type="button" className="billOpen" aria-expanded={false} onClick={() => setOpen(true)}>
        <FileChartColumnRegular size={18} />{projects ? "跨项目对账与导出" : "查看逐笔账单与导出"}<ChevronDown size={16} />
      </button>}
  </section>;
}

function Details({ month, projects, close }: { month?: string; projects: ProjectOption[]; close: () => void }) {
  const today = beijingDay().slice(0, 7);
  const yesterday = beijingDay(-1);
  const [monthly, setMonthly] = useState(month || today);
  const [period, setPeriod] = useState<Period>({ month: monthly, projects });
  const [filters, setFilters] = useState<Filters>({});
  const [group, setGroup] = useState<BillGroup>("detail");
  const [sort, setSort] = useState<Sort>();
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [mode, setMode] = useState<Mode>();
  const [full, setFull] = useState(false);
  const [layouts, setLayouts] = useState<Record<string, TableSettings>>({});
  const [warning, setWarning] = useState(false);
  const daily = filters.startDate === yesterday && filters.endDate === yesterday;
  const multi = projects.length > 1;
  const enterprise = projects.length > 0;
  const layoutKey = settingsKey(period, group);
  const settings = layouts[layoutKey] ?? readSettings(layoutKey, group, period.projects.length > 1);
  const { data, error, loading, reload } = useCustomerData<Bill>(period.month && (!enterprise || period.projects.length) ?
    billPath(period, filters, group, sort, { page, pageSize: size }) : null);
  const columns = visibleColumns(data?.columns ?? [], settings.visible);
  const pages = data ? Math.ceil(data.rowCount / data.pageSize) : 0;
  const count = filterEntries(filters).length;
  const scopeText = period.projects.length > 1 ? period.projects.length + " 个项目" : period.projects[0]?.name ?? "个人钱包";

  function update(next: Filters, range = period) {
    setFilters(next); setPeriod(range); setPage(1); setMode(undefined);
  }
  function layout(next: TableSettings) {
    setLayouts({ ...layouts, [layoutKey]: next });
    try {
      // Only field identifiers and display switches, never account or bill data.
      localStorage.setItem(layoutKey, JSON.stringify(next));
      setWarning(false);
    } catch { setWarning(true); }
    setMode(undefined);
  }
  const content = <div className="billPanel">
    <div className="billHeading">
      <div className="billTitle">
        {!full && <h2>分账明细</h2>}
        <span>{scopeText} · {period.month} · 北京时间</span>
      </div>
      <div className="billActions">
        <button type="button" className="billIcon" title="刷新账单" aria-label="刷新账单" disabled={loading} onClick={reload}>
          <Refresh size={18} className={loading ? "spin" : ""} /></button>
        {!full && <button type="button" className="billIcon" title="全屏查看" aria-label="全屏查看" onClick={() => setFull(true)}>
          <FullscreenRegular size={18} /></button>}
        <button type="button" className="button" disabled={!data} onClick={() => setMode("settings")}>
          <Settings2Regular size={17} />表格设置</button>
        <button type="button" className="button primary" disabled={!data} onClick={() => setMode("export")}>
          <DownloadRegular size={17} />导出账单</button>
        {!full && <button type="button" className="billIcon" aria-label="收起逐笔账单" title="收起逐笔账单"
          aria-expanded={true} onClick={close}><ChevronDown size={18} /></button>}
      </div>
    </div>

    <div className="billPeriod">
      <div className="billSegments" role="group" aria-label="账单日期">
        <button type="button" aria-pressed={!filters.startDate && !filters.endDate}
          onClick={() => update({ ...filters, startDate: "", endDate: "" }, { ...period, month: monthly })}>整月明细</button>
        <button type="button" aria-pressed={daily} onClick={() => update({ ...filters, startDate: yesterday, endDate: yesterday },
          { ...period, month: yesterday.slice(0, 7) })}>昨日账单 · {yesterday}</button>
      </div>
      {!enterprise && !daily && <input type="month" aria-label="账期" max={today} min="2000-01" value={monthly}
        onChange={e => { setMonthly(e.target.value);
          update({ ...filters, startDate: "", endDate: "" }, { ...period, month: e.target.value }); }} />}
      <div className="billSegments" role="group" aria-label="统计方式">
        {Object.entries(groupNames).map(([value, name]) => value === "project" && !enterprise ? null :
          <button key={value} type="button" aria-pressed={group === value} onClick={() => {
            setGroup(value as BillGroup); setSort(undefined); setPage(1);
          }}>{name}</button>)}
      </div>
    </div>
    <div className="billQuick">
      <MainFilters filters={filters} change={update} data={data} enterprise={enterprise} />
      <button type="button" className="button" disabled={!data} onClick={() => setMode("filters")}>
        <FilterRegular size={16} />更多筛选{count ? " (" + count + ")" : ""}</button>
      {(count > 0 || period.projects.length !== projects.length) && <button type="button" className="billLink"
        onClick={() => update({}, { month: monthly, projects })}>重置</button>}
    </div>
    {multi && period.projects.length < projects.length && <div className="billChips">
      <button type="button" aria-label="恢复全部项目" onClick={() => update(filters, { ...period, projects })}>
        <span>已选项目 · {period.projects.map(p => p.displayName).join("、")}</span> ×</button></div>}
    <FilterTags data={data} filters={filters} change={update} />
    {warning && <p className="billHint">当前浏览器无法保存设置，本次查看仍然有效。</p>}
    {!period.month && <p className="billBlank">请选择账期</p>}
    {loading && <div role="status" className="billBlank"><LoaderCircle size={20} className="spin" />正在读取账单…</div>}
    {error && <div role="alert" className="billBlank">{error}<button type="button" className="billLink" onClick={reload}>重试</button>
      <button type="button" className="billLink" onClick={() => update({}, { month: monthly, projects })}>返回整月</button></div>}
    {data && <>
      <div className="billSummary">
        <span className="billAmount">筛选合计 <strong>{data.totalYuan == null ? "—" : money(data.totalYuan)}</strong></span>
        <span>{data.count.toLocaleString("zh-CN")} 笔{group !== "detail" ? " · " + data.rowCount + " 行" : ""}</span>
        {data.pending > 0 && <span className="billPending">{data.pending} 笔待核对，未计入合计</span>}
        <span>{data.state}</span>
      </div>
      {data.items.length ? <BillTable data={data} settings={settings} columns={columns}
        sort={sort ?? { sortBy: group === "detail" ? "occurred" : "amountYuan", order: "desc" }}
        onSort={next => { setSort(next); setPage(1); }} /> :
        <div className="billBlank">没有符合条件的账单记录
          {count > 0 && <button type="button" className="billLink" onClick={() => update({})}>清空筛选</button>}</div>}
      <div className="billFooter">
        <span>{group === "detail" ? "点击任意一行查看费用明细" : "仅汇总已知用量和金额，未提供的指标留空"}</span>
        <div className="billActions">
          <select value={size} aria-label="每页行数" onChange={e => { setSize(Number(e.target.value)); setPage(1); }}>
            {[25, 50, 100].map(n => <option key={n} value={n}>{n} 行 / 页</option>)}
          </select>
          <button type="button" className="button" disabled={page === 1} onClick={() => setPage(page - 1)}>上一页</button>
          <span>{page} / {Math.max(1, pages)}</span>
          <button type="button" className="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>下一页</button>
        </div>
      </div>
      {mode === "settings" && <SettingsDialog columns={data.columns} settings={{ ...settings, visible: columns.map(c => c.id) }}
        apply={layout} close={() => setMode(undefined)} group={group} multi={period.projects.length > 1} />}
      {(mode === "filters" || mode === "export") && <BillQueryDialog exporting={mode === "export"} data={data} projects={projects}
        visible={columns.map(c => c.id)} period={period} filters={filters} group={group} sort={sort}
        close={() => setMode(undefined)} apply={update} />}
    </>}
  </div>;
  return full ? <BillDialog title="分账明细" variant="billFull" close={() => setFull(false)}>{content}</BillDialog> : content;
}
