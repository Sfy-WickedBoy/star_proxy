import { useEffect, useRef, useState } from "react";
import { DownloadRegular, FileChartColumnRegular, TableRegular } from "@mingcute/react/core-regular";
import { ChevronDown, LoaderCircle } from "./icons";
import { customerApi } from "./api";
import { friendlyError, money } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";
import { BillDialog, ColumnPicker } from "./bill-settings";
import { FilterFields, FilterTags, ProjectFilter } from "./bill-filters";
import { billPath, filterError, filterEntries, groupNames, type Bill, type BillGroup, type Filters, type Period,
  type Preview, type ProjectOption, type Sort } from "./bill-options";

type Props = {
  exporting: boolean; period: Period; projects: ProjectOption[]; filters: Filters; group: BillGroup;
  sort?: Sort; data: Bill; visible: string[]; close: () => void;
  apply: (filters: Filters, period: Period) => void;
};

function usePreview(path: string | null) {
  const [delayed, setDelayed] = useState(path);
  useEffect(() => {
    const timer = setTimeout(() => setDelayed(path), 240);
    return () => clearTimeout(timer);
  }, [path]);
  const result = useCustomerData<Preview>(path === delayed ? path : null);
  return { ...result, loading: !!path && (path !== delayed || result.loading) };
}

export function BillQueryDialog({ exporting, period, projects, filters, group, sort, data, visible, close, apply }: Props) {
  const [range, setRange] = useState(period);
  const [draft, setDraft] = useState(filters);
  const [expanded, setExpanded] = useState(!exporting);
  const [pack, setPack] = useState(exporting);
  const [csvGroup, setCsvGroup] = useState(group);
  const [fields, setFields] = useState<"all" | "visible" | "custom">("all");
  const [selection, setSelection] = useState(visible);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const controller = useRef<AbortController | null>(null);
  const columnPanel = useRef<HTMLDivElement>(null);
  const rangePanel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!pack && fields === "custom") columnPanel.current?.scrollIntoView?.({ block: "start" });
  }, [pack, fields]);
  useEffect(() => {
    if (exporting && expanded) rangePanel.current?.scrollIntoView?.({ block: "start" });
  }, [expanded, exporting]);
  useEffect(() => () => controller.current?.abort(), []);
  const enterprise = projects.length > 0;
  const view = pack ? "detail" : csvGroup;
  const error = !range.month ? "请选择账期" :
    enterprise && (!range.projects.length || range.projects.length > 200) ? "请选择 1 至 200 个授权项目" : filterError(draft);
  const differentScope = billPath(period, {}, "detail") !== billPath(range, {}, "detail");
  const optionQuery = useCustomerData<Bill>(differentScope && range.month && (!enterprise || range.projects.length)
    ? billPath(range, {}, "detail", undefined, { pageSize: 1 }) : null);
  const choices = differentScope ? optionQuery.data : data;
  const previewPath = billPath(range, draft, view, undefined, { format: "preview" });
  const same = previewPath === billPath(period, filters, group, undefined, { format: "preview" });
  const preview = usePreview(same || error ? null : previewPath);
  const result = error ? undefined : same ? data : preview.data;
  const currentView = view === group;
  const catalog = currentView ? data.columns : result?.columns;
  const all = catalog?.map(c => c.id) ?? [];
  const columns = fields === "all" ? all : (fields === "visible" ? visible : selection).filter(id => all.includes(id));
  const valid = !!result && !busy && (!exporting || (result.count > 0 && (pack || columns.length > 0)));
  const count = filterEntries(draft).length;
  const selectedScope = enterprise ? range.projects.map(p => p.displayName).join("、") : "个人钱包";

  function changeRange(next: Period) {
    setRange(next);
    setFailure("");
  }
  async function submit() {
    if (!valid) return;
    if (!exporting) { apply(draft, range); return; }
    controller.current = new AbortController();
    const { signal } = controller.current;
    setBusy(true);
    setFailure("");
    try {
      const format = pack ? "zip" : "csv";
      const path = billPath(range, draft, view, currentView ? sort : undefined, { format, column: pack ? undefined : columns });
      const file = await customerApi<Blob>(path, { signal });
      if (signal.aborted) return;
      if (!(file instanceof Blob) || !file.size || !(pack ? file.type === "application/zip" : file.type.startsWith("text/csv"))) {
        throw new Error("未收到有效的账单文件，请重试。");
      }
      const link = document.createElement("a");
      link.href = URL.createObjectURL(file);
      const scope = range.projects.length > 1 ? "跨项目" : range.projects[0]?.name || "个人";
      link.download = [pack ? "对账包" : groupNames[view], scope, range.month, count ? "筛选" : "整期"].join("-") + "." + format;
      try { link.click(); } finally { setTimeout(() => URL.revokeObjectURL(link.href), 1000); }
      close();
    } catch (reason) {
      if (!signal.aborted) { setBusy(false); setFailure(friendlyError(reason, "导出失败，请重试。")); }
    }
  }

  return <BillDialog title={exporting ? "导出账单" : "筛选账单"} variant="billForm" close={close} busy={busy}>
    <div className="billFormBody"><fieldset disabled={busy} onChange={() => setFailure("")}>
      <div className="billScope">
        {exporting ? <label>账务账期<input type="month" min="2000-01" value={range.month}
          onChange={e => changeRange({ ...range, month: e.target.value })} /></label> :
          <div><span>账务账期</span><strong>{range.month}</strong></div>}
        {projects.length > 1 ?
          <ProjectFilter projects={projects} selected={range.projects} change={value => changeRange({ ...range, projects: value })} /> :
          <div><span>{enterprise ? "项目" : "账户"}</span><strong>{selectedScope}</strong></div>}
        <div><span>时间口径</span><strong>北京时间</strong></div>
      </div>
      {differentScope && count > 0 && <p className="billHint">已保留原筛选条件，请核对日期和 Key 是否适用于所选账期及项目。</p>}
      {differentScope && optionQuery.error && !preview.error && !error && <p role="alert">
        {optionQuery.error} <button type="button" className="billLink" onClick={optionQuery.reload}>重试</button></p>}
      {exporting && <>
        <section className="billFieldGroup">
          <h3>导出内容</h3>
          <div className="billFormats">
            <button type="button" aria-pressed={pack} onClick={() => setPack(true)}>
              <FileChartColumnRegular size={22} />
              <span><b>完整对账包 <small>ZIP</small></b>分账汇总、逐笔账单、计费项明细和对账说明</span>
            </button>
            <button type="button" aria-pressed={!pack} onClick={() => setPack(false)}>
              <TableRegular size={22} />
              <span><b>单张表格 <small>CSV</small></b>可选择统计方式、导出字段和列顺序</span>
            </button>
          </div>
          {!pack && <div className="billCsv" ref={columnPanel}>
            <label>统计方式<select value={csvGroup} onChange={e => {
              setCsvGroup(e.target.value as BillGroup); setFields("all"); setSelection([]);
            }}>
              {Object.entries(groupNames).map(([value, label]) => value === "project" && !enterprise ? null :
                <option key={value} value={value}>{label}</option>)}
            </select></label>
            <div className="billRadio"><span>导出字段</span><div>
              <label><input type="radio" name="fields" checked={fields === "all"} onChange={() => setFields("all")} />全部字段（{all.length}）</label>
              <label title={!currentView ? "请选用与页面相同的统计方式" : undefined}>
                <input type="radio" name="fields" checked={fields === "visible"} disabled={!currentView}
                  onChange={() => setFields("visible")} />当前可见列</label>
              <label><input type="radio" name="fields" checked={fields === "custom"}
                onChange={() => { setFields("custom"); if (!selection.length) setSelection(currentView ? visible : all); }} />自选列</label>
            </div></div>
          </div>}
          {!pack && fields === "custom" && catalog && <ColumnPicker columns={catalog} selected={columns} change={setSelection} />}
        </section>
        <section className="billFieldGroup" ref={rangePanel}>
          <div className="billRow">
            <h3>导出范围</h3>
            <button type="button" className="billLink" onClick={() => { setRange(period); setDraft(filters); }}>沿用页面筛选</button>
            <button type="button" className="billLink" onClick={() => setDraft({})}>整期全部记录</button>
            <button type="button" className="billLink" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
              {expanded ? "收起条件" : "调整筛选条件"}<ChevronDown size={16} /></button>
          </div>
          {!count ? <p className="billHint">包含所选账期{enterprise ? "和项目" : ""}下的全部记录，不受分页限制。</p> :
            <p className="billHint">仅导出符合以下条件的记录。交付整期账单时，请选择「整期全部记录」。</p>}
          <FilterTags filters={draft} change={setDraft} data={choices} />
        </section>
      </>}
      {expanded && <FilterFields filters={draft} change={setDraft} data={choices} enterprise={enterprise} />}
    </fieldset></div>
    <footer>
      <div className="billPreview" aria-live="polite">
        {error || preview.error || failure ? <span role="alert">{error || preview.error || failure}</span> :
          preview.loading ? <span>正在计算匹配结果…</span> :
          result && <><b>{result.count} 笔{view !== "detail" ? " · " + result.rowCount + " 行" : ""}</b>
            <span>合计 {result.totalYuan == null ? "—" : money(result.totalYuan)}</span>
            {result.pending > 0 && <span className="billPending">{result.pending} 笔待核对</span>}
            {exporting && <span>{pack ? "全部 " + all.length + " 列" : columns.length + " 列"} · {count ? "已筛选" : "整期"}</span>}</>}
        {preview.error && <button type="button" className="billLink" onClick={preview.reload}>重试</button>}
      </div>
      {!exporting && <button type="button" className="billLink" onClick={() => setDraft({})}>重置筛选</button>}
      <button type="button" className="button" onClick={() => { controller.current?.abort(); close(); }}>取消</button>
      <button type="button" className="button primary" disabled={!valid} onClick={submit}>
        {busy ? <LoaderCircle size={16} className="spin" /> : exporting && <DownloadRegular size={17} />}
        {busy ? "导出中…" : !exporting ? "应用筛选" : pack ? "导出 ZIP" : "导出 CSV"}
      </button>
    </footer>
  </BillDialog>;
}
