"use client";

import { useEffect, useState } from "react";
import type { AdminApi } from "./admin-api";

export type ReportedUsage = {
  inputTokens: number | null;
  outputTokens: number | null;
  knownTokens: number | null;
  tokenUsageComplete: boolean;
  videoSeconds: number | null;
  generatedImages: number | null;
  audioSeconds: number | null;
  inputCharacters: number | null;
};

type Call = ReportedUsage & {
  requestId: string;
  taskId: string | null;
  model: string;
  keyName: string | null;
  apiKeyId: string;
  occurredAt: string;
  status: string;
  platformMeasurement: {
    status: string;
    method: string;
    pendingReason?: string | null;
    metrics: Record<string, number | string>;
  } | null;
  billingStatus: string;
  billingMonth: string | null;
  priceSource: "official" | "sales" | null;
  listAmountYuan: string | null;
  discountBps: number | null;
  netAmountYuan: string | null;
  pendingReason: string | null;
};

const pageSize = 10;
const statuses: Record<string, string> = {
  queued: "排队中", running: "处理中", succeeded: "成功",
  failed: "失败", canceled: "已取消", unknown: "结果待确认",
};
const billingStates: Record<string, string> = {
  excluded: "未计费", disabled: "未启用月结", pending: "待核算",
  unrated: "待归集", missing: "缺少用量记录",
};
const timeFormat = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai", dateStyle: "short", timeStyle: "medium", hour12: false,
});

export function supplierUsage(item: Partial<ReportedUsage>) {
  const values = [];
  if (item.inputTokens != null) values.push("输入 " + formatted(item.inputTokens) + " Token");
  if (item.outputTokens != null) values.push("输出 " + formatted(item.outputTokens) + " Token");
  if (item.inputTokens == null && item.outputTokens == null && item.knownTokens != null) {
    values.push(formatted(item.knownTokens) + " Token");
  }
  if (item.videoSeconds != null) values.push("视频 " + item.videoSeconds + " 秒");
  if (item.generatedImages != null) values.push(item.generatedImages + " 张图片");
  if (item.audioSeconds != null) values.push("音频 " + item.audioSeconds + " 秒");
  if (item.inputCharacters != null) values.push(item.inputCharacters + " 字符");
  return values.join(" · ");
}

function platformUsage(measurement: Call["platformMeasurement"]) {
  if (!measurement) return "—";
  const labels: Record<string, string> = {
    input_tokens: "输入 Token", output_tokens: "输出 Token", total_tokens: "总 Token",
    "video_second:output": "输出视频秒数", "video_second:input": "输入视频秒数",
    "audio_second:input": "输入音频秒数", "audio_second:output": "输出音频秒数",
    "image:input": "输入图片", "image:output": "输出图片", characters: "输入字符",
  };
  const metrics = Object.entries(measurement.metrics).flatMap(([name, value]) => {
    const label = labels[name.split(":").slice(0, 2).join(":")];
    if (!label || (name.endsWith(":input") && Number(value) === 0)) return [];
    return [label + " " + value];
  });
  if (measurement.status === "pending") {
    const reasons: Record<string, string> = {
      video_input_measurement_unknown: "缺少视频输入计量",
      video_output_measurement_unknown: "未测得视频时长",
      video_output_resolution_unknown: "未确认视频分辨率",
    };
    metrics.push(reasons[measurement.pendingReason ?? ""] ?? "计量待核算");
  }
  if (measurement.method.startsWith("shadow_")) metrics.push("仅供核对");
  return metrics.join(" · ") || "—";
}

type Day = { day: string; calls: number; knownTokens: number | null; incompleteCalls: number; videoSeconds: number | null };
type ModelUsage = Omit<Day, "day"> & Pick<ReportedUsage, "generatedImages" | "audioSeconds" | "inputCharacters"> & { model: string };
const units = { knownTokens: "供应商 Token", calls: "成功调用", videoSeconds: "视频秒数" };
type Metric = keyof typeof units;
const formatted = (n: number) => n.toLocaleString("zh-CN", { maximumFractionDigits: 3 });

function UsageChart({ days, month, selected, onSelect }: {
  days: Day[]; month: string; selected: string; onSelect: (day: string) => void;
}) {
  const [metric, setMetric] = useState<Metric>("knownTokens");
  const [hover, setHover] = useState("");
  const [year, m] = month.split("-").map(Number);
  const length = new Date(Date.UTC(year, m, 0)).getUTCDate();
  const indexed = new Map(days.map((d) => [d.day, d]));
  const values = days.map((d) => d[metric]).filter((n): n is number => n != null);
  const total = values.reduce((sum, n) => sum + n, 0);
  const incomplete = days.reduce((count, d) => count + d.incompleteCalls, 0);
  const peak = Math.max(1, ...values);
  const step = 10 ** Math.floor(Math.log10(peak));
  const ceiling = Math.ceil(peak / step) * step;
  const active = indexed.get(hover || selected) ?? days.at(-1);
  const display = (day: Day) => day[metric] == null ? "未返回" : formatted(day[metric]);
  const ticks = Array.from({ length }, (_, i) => month + "-" + String(i + 1).padStart(2, "0"));

  return <div className="usageTrend">
    <div className="usageTrendHead">
      <div>
        <h3 id="calls-title">{month} · {units[metric]}</h3>
        <strong>{values.length ? formatted(total) : "—"}</strong>
        {metric === "knownTokens" && incomplete > 0 &&
          <small>{incomplete} 次调用未返回完整 Token，仅合计已知值</small>}
      </div>
      <div className="usageMetrics" role="group" aria-label="用量指标">
        {(Object.keys(units) as Metric[]).map((name) =>
          <button key={name} aria-pressed={metric === name} onClick={() => setMetric(name)}>
            {name === "knownTokens" ? "Token" : units[name]}
          </button>)}
      </div>
    </div>
    {!days.length ? <div className="emptyRow">该账期暂无成功调用，可在下方查看跨月记录。</div> :
      <>
        <div className="usagePlot" role="group" aria-label={units[metric] + "每日柱状图"}>
          <div className="usageAxis" aria-hidden="true">
            {[1, 0.75, 0.5, 0.25, 0].map((ratio) => <span key={ratio}>{formatted(ceiling * ratio)}</span>)}
          </div>
          <div className="usageBars">
            {ticks.map((key, index) => {
              const day = indexed.get(key);
              const value = day?.[metric];
              const label = key + " " + units[metric] + " " + (day ? display(day) : "无成功调用");
              return <button key={key} type="button" aria-label={label} title={label}
                disabled={!day} aria-pressed={selected === key} data-active={active?.day === key}
                onMouseEnter={() => setHover(key)} onMouseLeave={() => setHover("")}
                onFocus={() => setHover(key)} onBlur={() => setHover("")}
                onClick={() => onSelect(selected === key ? "" : key)}>
                {day && (value == null ? <span className="usageMissing">?</span> :
                  <span className="usageBar" style={{ height: (value / ceiling * 100) + "%" }} />)}
                {(index === 0 || index === length - 1 || ((index + 1) % 5 === 0 && index < length - 3)) &&
                  <span className="usageDay">{index + 1}</span>}
              </button>;
            })}
          </div>
        </div>
        <div className="usageCaption">
          {active && <span><b>{active.day.slice(5).replace("-", " 月 ")} 日</b> · {units[metric]} {display(active)}</span>}
          <span>北京时间 · 选择日期查看调用</span>
        </div>
      </>}
  </div>;
}

export default function BillingCalls({ projectName, month, adminApi, refresh, reasons }: {
  projectName: string;
  month: string;
  adminApi: AdminApi;
  refresh: number;
  reasons: Record<string, string>;
}) {
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(0);
  const [retry, setRetry] = useState(0);
  const [trend, setTrend] = useState<{ days: Day[]; models: ModelUsage[] } | null>(null);
  const [chartError, setChartError] = useState("");
  const [result, setResult] = useState<{ items: Call[]; hasMore: boolean; error?: string } | null>(null);
  const params = new URLSearchParams({ projectName, month }).toString();

  function changeFilter(value: string) {
    setFilter(value);
    setPage(0);
  }

  useEffect(() => {
    let stale = false;
    adminApi("/api/internal/billing/usage-trend?" + params).then((data) => {
      if (!stale) {
        setTrend({ days: (data.days ?? []) as Day[], models: (data.models ?? []) as ModelUsage[] });
        setChartError("");
      }
    }).catch((error) => {
      if (!stale) setChartError(error instanceof Error ? error.message : "用量图加载失败");
    });
    return () => { stale = true; };
  }, [adminApi, params, refresh, retry]);

  useEffect(() => {
    let stale = false;
    const query = new URLSearchParams({ projectName, limit: String(pageSize), offset: String(page * pageSize) });
    if (filter) query.set(filter.length === 7 ? "month" : "day", filter);
    const timer = window.setTimeout(async () => {
      setResult(null);
      try {
        const data = await adminApi("/api/internal/billing/calls?" + query);
        if (!stale) setResult({ items: (data.items ?? []) as Call[], hasMore: Boolean(data.hasMore) });
      } catch (error) {
        if (!stale) setResult({ items: [], hasMore: false, error: error instanceof Error ? error.message : "调用明细加载失败" });
      }
    }, 0);
    return () => { stale = true; window.clearTimeout(timer); };
  }, [adminApi, filter, page, projectName, refresh, retry]);

  return (
    <section className="panel billingCalls" aria-label="模型用量">
      {chartError ? <div className="formError" role="alert">{chartError}
        <button className="secondary" onClick={() => setRetry(retry + 1)}>重试</button>
      </div> : trend ? <>
        <UsageChart days={trend.days} month={month} selected={filter} onSelect={changeFilter} />
        {trend.models.length > 0 && <details className="usageCall">
          <summary><b>{month} 按模型汇总</b><span>{trend.models.length} 个模型 · 含待核算用量</span></summary>
          {trend.models.map((item) => <dl key={item.model}>
            <dt>{item.model}</dt>
            <dd>{formatted(item.calls)} 次成功调用 · {supplierUsage(item) || "未返回用量"}
              {item.incompleteCalls > 0 && <small>{item.incompleteCalls} 次未返回完整 Token，仅合计已知值</small>}
            </dd>
          </dl>)}
        </details>}
      </> : <div className="emptyRow" role="status">正在汇总每日用量…</div>}
      <div className="panelHead">
        <h3>{filter.length === 10 ? filter + " 的调用" : "最近调用"}</h3>
        <select aria-label="调用明细范围" value={filter} onChange={(event) => changeFilter(event.target.value)}>
          <option value="">全部月份</option>
          <option value={month}>仅看 {month}</option>
          {filter.length === 10 && <option value={filter}>{filter}</option>}
        </select>
      </div>
      {!result ? <div className="emptyRow" role="status">正在读取调用明细…</div> :
        result.error ? <div className="formError" role="alert">{result.error}
          <button className="secondary" onClick={() => setRetry(retry + 1)}>重新加载明细</button>
        </div> : !result.items.length ? <div className="emptyRow">
          {filter ? "该账期暂无调用，可切换到全部月份查看。" : "暂无模型用量或异步任务。"}
        </div> : result.items.map((item) => {
          const time = new Date(item.occurredAt.replace(" ", "T") + "Z");
          const waiting = item.status === "queued" || item.status === "running";
          const pending = item.pendingReason && (reasons[item.pendingReason] ||
            (item.pendingReason.startsWith("rate_missing") ? "缺少单价" : "用量待核对"));
          const source = item.priceSource === "official" ? "上游原价" : item.priceSource === "sales" ? "平台售价" : "";
          return <details className="usageCall" key={item.requestId}>
            <summary>
              <span><b>{item.model}</b><small>{isNaN(time.getTime()) ? "—" : timeFormat.format(time)} · {item.keyName || item.apiKeyId}</small></span>
              <span><b>{item.knownTokens == null ? (supplierUsage(item) || (waiting ? "等待结果" : "未返回")) :
                (item.tokenUsageComplete ? "" : "已知 ") + formatted(item.knownTokens) + " Token"}</b>
                <small>{statuses[item.status] || item.status}{item.knownTokens != null && item.videoSeconds != null && " · " + item.videoSeconds + " 秒"}</small>
                {item.billingStatus === "pending" && <small>待核算{pending && " · " + pending}</small>}
                {item.netAmountYuan != null && <small>{source && source + " · "}折后 ¥{item.netAmountYuan}</small>}
              </span>
            </summary>
            <dl>
              <dt>任务或请求 ID</dt><dd><code>{item.taskId || item.requestId}</code></dd>
              <dt>供应商用量</dt><dd>{supplierUsage(item) || "未返回分项"}</dd>
              <dt>平台计量</dt><dd>{platformUsage(item.platformMeasurement)}</dd>
              {item.listAmountYuan != null && <>
                <dt>折前金额</dt><dd>{source && source + " · "}¥{item.listAmountYuan}
                  {item.discountBps != null && " × " + item.discountBps / 100 + "%"}</dd>
              </>}
              <dt>月结金额</dt><dd>{item.netAmountYuan != null ? "¥" + item.netAmountYuan : billingStates[item.billingStatus] || "—"}
                {item.billingMonth && " · " + item.billingMonth}
                {pending && " · " + pending}</dd>
            </dl>
          </details>;
        })}
      {result && (page > 0 || result.hasMore) && <footer>
        <button className="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>上一页</button>
        第 {page + 1} 页
        <button className="secondary" disabled={!result.hasMore} onClick={() => setPage(page + 1)}>下一页</button>
      </footer>}
    </section>
  );
}
