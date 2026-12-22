import { useState } from "react";
import { LoaderCircle } from "./icons";
import type { Details } from "./use-enterprise";
import "./usage-charts.css";

type MonthlyModel = Details["usage"][number];
type Day = Details["dailyUsage"][number];
type Totals = Day & { requests: number; failed: number };
type RequestModel = Totals & { model: string };
type Period = { startDate: string; endDate: string; intervalHours: number };
export type UsageStatistics = Period & {
  series: Totals[];
  models: RequestModel[];
};

const measures = {
  tokens: ["Token", "Token"], images: ["图片", "张图"], videoSeconds: ["视频", "秒视频"],
  audioSeconds: ["音频", "秒音频"], characters: ["字符", "字符"],
} as const;
const metrics = { requests: ["请求数", "次"], calls: ["成功调用", "次"], ...measures } as const;
type Metric = keyof typeof metrics;
const units = Object.keys(measures) as (keyof typeof measures)[];
const { format } = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 6 });
const compact = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 1 });

function valueLabel(value: number | null, metric: Metric) {
  return value == null ? "—" : `${format(value)} ${metrics[metric][1]}`;
}

function measure(row: Day | Totals, metric: Metric) {
  if (metric !== "requests") return { value: row[metric], counts: null };
  return "requests" in row ? { value: row.requests, counts: row } : { value: null, counts: null };
}

function statusText(row: Totals) {
  const other = row.requests - row.calls - row.failed;
  return `成功 ${format(row.calls)} · 失败 ${format(row.failed)}` + (other ? ` · 其他 ${format(other)}` : "");
}

function StatusSegments({ counts }: { counts: Totals }) {
  const other = counts.requests - counts.calls - counts.failed;
  return <>
    {counts.calls > 0 && <i style={{ flex: counts.calls }} />}
    {counts.failed > 0 && <i className="usageFailed" style={{ flex: counts.failed }} />}
    {other > 0 && <i className="usageOther" style={{ flex: other }} />}
  </>;
}

function MetricPicker<T extends Metric>({ options, metric, onChange }: {
  options: T[]; metric: T; onChange: (metric: T) => void;
}) {
  if (options.length < 2) return null;
  return <div className="segmentGroup usageMetricPicker" role="group" aria-label="用量指标">
    {options.map((id) => <button type="button" key={id} aria-pressed={metric === id}
      onClick={() => onChange(id)}>{metrics[id][0]}</button>)}
  </div>;
}

function ModelBars({ models, metric, onModel, selected }: {
  models: (MonthlyModel | RequestModel)[]; metric: Metric; onModel?: (name: string) => void; selected?: string;
}) {
  const ranked = models.map((row) => ({ row, ...measure(row, metric) }))
    .sort((a, b) => (b.value ?? -1) - (a.value ?? -1) || a.row.model.localeCompare(b.row.model));
  const peak = ranked[0]?.value ?? 0;
  return <div className="usageModelBars" role="group" aria-label={metrics[metric][0] + "模型对比"}>
    {ranked.map(({ row, value, counts }) => {
      const usage = units.flatMap((key) => row[key] == null ? [] : [valueLabel(row[key], key)]);
      const content = <>
        <span className="usageModelName">{row.model}</span>
        <strong title={value == null ? "未返回该项用量" : undefined}>{valueLabel(value, metric)}</strong>
        <span className="usageModelTrack" aria-hidden="true">
          {value != null && value > 0 && <span style={{ width: 100 * value / peak + "%" }}>
            {counts && <StatusSegments counts={counts} />}
          </span>}
        </span>
        <small>{counts
          ? [statusText(counts), ...usage].join(" · ")
          : metric === "calls" ? usage.join(" · ") || "用量未知" : `成功 ${format(row.calls)} 次`}</small>
      </>;
      return onModel ? <button className="usageModelRow" type="button" key={row.model}
        title={selected === row.model ? "清除模型筛选" : "只看 " + row.model}
        aria-pressed={selected === row.model} onClick={() => onModel(selected === row.model ? "" : row.model)}>
        {content}
      </button> : <div className="usageModelRow" key={row.model}>{content}</div>;
    })}
  </div>;
}

export function MonthlyModels({ models, days, month }: { models: MonthlyModel[]; days: Day[]; month: string }) {
  const [choice, setChoice] = useState<keyof Day>("calls");
  const options: (keyof Day)[] = ["calls", ...units.filter((key) => models.some((row) => row[key] != null))];
  const metric = options.includes(choice) ? choice : "calls";
  if (!models.length) return <p className="emptyPanel miniEmpty">所选月份暂无成功调用</p>;
  const total = models.reduce((sum, row) => sum + (row[metric] ?? 0), 0);
  return <div className="monthlyModelUsage">
    <div className="usageChartHead">
      <div className="usageLegend"><strong>{valueLabel(total, metric)}</strong><span>{month} · 北京时间</span></div>
      <MetricPicker options={options} metric={metric} onChange={setChoice} />
    </div>
    {days?.length > 0 && <TrendPlot key={metric} metric={metric} zone="北京时间"
      stats={{ startDate: month + "-01", endDate: month + "-" + days.length, intervalHours: 24, series: days }} />}
    <h3>按模型汇总</h3>
    <ModelBars models={models} metric={metric} />
  </div>;
}

function scale(peak: number, discrete: boolean) {
  // Aim for four legible intervals, keeping count labels integral.
  const rough = (peak || 1) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const unit = [1, 2, 2.5, 5, 10].find((n) => n * power >= rough) ?? 10;
  const step = discrete ? Math.ceil(unit * power) : unit * power;
  const count = Math.ceil((peak || 1) / step);
  return { top: step * count, ticks: Array.from({ length: count + 1 }, (_, i) => (count - i) * step) };
}

function period(stats: Period, index: number) {
  if (stats.intervalHours === 1) {
    const hour = String(index).padStart(2, "0") + ":00";
    return { tick: hour, label: stats.startDate + " " + hour };
  }
  const day = 86400000;
  const span = stats.intervalHours / 24;
  const start = Date.parse(stats.startDate) + index * span * day;
  const first = new Date(start).toISOString().slice(0, 10);
  const last = new Date(Math.min(start + (span - 1) * day, Date.parse(stats.endDate))).toISOString().slice(0, 10);
  return { tick: first.slice(5).replace("-", "/"), label: first === last ? first : first + " 至 " + last };
}

function TrendPlot({ stats, metric, zone }: {
  stats: Period & { series: (Day | Totals)[] }; metric: Metric; zone: "UTC" | "北京时间";
}) {
  const [hovered, setHovered] = useState<number | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const active = hovered ?? pinned;
  const { series } = stats;
  const length = series.length;
  const ticksX = Array.from({ length: 7 }, (_, i) => Math.round((length - 1) * i / 6));
  const columns = series.map((row, i) => {
    const { tick, label } = period(stats, i);
    const { counts, value } = measure(row, metric);
    const detail = "requests" in row && !row.requests ? "无请求"
      : counts ? `${format(counts.requests)} 次 · ${statusText(counts)}`
      : !row.calls ? "无成功调用" : value == null ? metrics[metric][0] + " 未返回" : valueLabel(value, metric);
    return { counts, calls: row.calls, tick, label, value, detail };
  });
  const peak = Math.max(...columns.map(({ value }) => value ?? 0));
  const { top, ticks } = scale(peak, metric !== "audioSeconds" && metric !== "videoSeconds");
  const current = active === null ? null : columns[active];
  return <div className="usagePlot" role="group" aria-label={metrics[metric][0] + "时间柱状图"}>
    <div className="usageYAxis" aria-hidden="true">
      {ticks.map((tick) => <span key={tick}>{tick >= 10000 ? compact.format(tick) : format(tick)}</span>)}
    </div>
    <div className="usagePlotArea">
      <div className="usagePlotGrid" aria-hidden="true">{ticks.map((tick) => <i key={tick} />)}</div>
      <div className="usageColumns" onMouseLeave={() => setHovered(null)}>
        {columns.map(({ counts, calls, tick, label, value, detail }, index) => {
          const last = length - 1;
          const major = index === 0 || index === last || index === Math.round(last / 2);
          const visible = stats.intervalHours === 1 ? index % 4 === 0 : length <= 8 || ticksX.includes(index);
          return <button key={index} type="button" className="usageColumn" data-active={active === index}
            aria-label={`${label} ${zone}，${counts || metric === "calls" ? metrics[metric][0] + " " : ""}${detail}`}
            aria-pressed={pinned === index} tabIndex={index === (active ?? 0) ? 0 : -1}
            onMouseEnter={() => setHovered(index)} onFocus={() => setHovered(index)}
            onBlur={() => { setPinned(null); setHovered(null); }}
            onClick={() => { setHovered(null); setPinned(pinned === index ? null : index); }}
            onKeyDown={(event) => {
              if (event.key === "Escape") { setPinned(null); setHovered(null); }
              const target = event.currentTarget;
              const next = event.key === "ArrowRight" ? target.nextElementSibling
                : event.key === "ArrowLeft" ? target.previousElementSibling
                : event.key === "Home" ? target.parentElement?.firstElementChild
                : event.key === "End" ? target.parentElement?.lastElementChild : null;
              if (next instanceof HTMLButtonElement) { event.preventDefault(); next.focus(); }
            }}>
            {value != null && value > 0 ? <span className="usageBar" style={{ height: value / top * 100 + "%" }}>
              {counts && <StatusSegments counts={counts} />}
            </span> : calls > 0 && <span className="usageNoValue">{value === null ? "—" : "0"}</span>}
            {length <= 8 && value != null && value > 0 && <span className="usageBarLabel" aria-hidden="true"
              style={{ bottom: value / top * 100 + "%" }}>{value >= 10000 ? compact.format(value) : format(value)}</span>}
            {(major || visible) && <span className="usageXLabel" data-major={major} aria-hidden="true">{tick}</span>}
          </button>;
        })}
      </div>
      {current && active !== null && <div className="usageTooltip" role="tooltip"
        style={{ left: (active + .5) / length * 100 + "%", transform: `translateX(-${(active + .5) / length * 100}%)` }}>
        <b>{current.label} {zone}</b>
        <span>{current.detail}</span>
      </div>}
    </div>
  </div>;
}

export function RequestCharts({ stats, loading, model, onModel }: {
  stats?: UsageStatistics | null; loading: boolean; model: string; onModel: (model: string) => void;
}) {
  const [choice, setChoice] = useState<Metric>("requests");
  if (loading) return <div className="listLoading usageChartLoading" role="status">
    <LoaderCircle className="spin" size={23} />正在汇总用量…
  </div>;
  if (!stats) return null;
  const options: Metric[] = ["requests", ...units.filter((key) => stats.series.some((row) => row[key] != null))];
  const metric = options.includes(choice) ? choice : "requests";
  const sum = (key: Metric) => stats.series.reduce((total, row) => total + (row[key] ?? 0), 0);
  const failed = stats.series.reduce((total, row) => total + row.failed, 0);
  const other = sum("requests") - sum("calls") - failed;
  const hourly = stats.intervalHours === 1;
  const interval = hourly ? "按小时" : stats.intervalHours === 24 ? "按天" : `每 ${stats.intervalHours / 24} 天`;
  const range = hourly ? stats.startDate : stats.startDate + " 至 " + stats.endDate;
  return <div className="usageBoard usageCharts">
    <section className="usageTrend" aria-label="用量趋势">
      <div className="usageChartHead">
        <h2>用量趋势</h2>
        <MetricPicker options={options} metric={metric} onChange={setChoice} />
      </div>
      <div className="usageLegend">
        <strong>{valueLabel(sum(metric), metric)}</strong>
        {metric === "requests" ? <>
          <span><i />成功 {format(sum("calls"))}</span>
          <span><i className="usageFailed" />失败 {format(failed)}</span>
          {other > 0 && <span><i className="usageOther" />其他 {format(other)}</span>}
        </> : <span>仅合计成功请求已返回的用量</span>}
      </div>
      <TrendPlot stats={stats} metric={metric} zone="UTC" key={metric} />
      <div className="usageChartFoot"><span>{range} · UTC</span><span>{interval}统计</span></div>
    </section>
    <section className="usageRanking" aria-label="按模型汇总">
      <div className="usageChartHead"><h2>按模型汇总</h2>
        <span>{model ? "再次点击取消筛选" : `${stats.models.length} 个模型 · 点击筛选`}</span>
      </div>
      <ModelBars models={stats.models} metric={metric} selected={model} onModel={onModel} />
    </section>
  </div>;
}
