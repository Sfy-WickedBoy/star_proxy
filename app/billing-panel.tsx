"use client";

import {
  CalendarClock,
  CheckCircle2,
  ChartColumn,
  Download,
  FileClock,
  LoaderCircle,
  Printer,
  ReceiptText,
  RefreshCw,
  Save,
  ShieldCheck,
  Trash2,
  X,
  Wallet,
} from "lucide-react";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";

import type { AdminApi } from "./admin-api";
import ArkReconciliation from "./ark-reconciliation";
import BillingCalls, { supplierUsage, type ReportedUsage } from "./billing-calls";
import EnterpriseCreditPanel from "./enterprise-credit";
import PlatformRateDrafts from "./platform-rate-drafts";
import TocWalletAdmin from "./toc-wallet-admin";
import { useDialogFocus } from "./use-dialog-focus";

type Project = { name: string; displayName: string };
type Prices = {
  inputPerMillionYuan?: string | null;
  outputPerMillionYuan?: string | null;
  perImageYuan?: string | null;
  perTenThousandCharactersYuan?: string | null;
  perHourYuan?: string | null;
  perMinuteYuan?: string | null;
  perSecondByResolution?: Record<string, string | null>;
};
type Rate = {
  model: string;
  displayName: string;
  provider: string;
  modality: "text" | "image" | "video" | "embedding" | "audio";
  billingMetric?: string;
  billingUnit?: number;
  sourceMonths: string[];
  prices: Prices;
  configured?: boolean;
};
type Terms = {
  projectName: string;
  month: string;
  enabled: boolean;
  discountBps: number;
  sourceMonth?: string | null;
};
type StatementSummary = {
  id: string;
  number: string;
  projectName: string;
  month: string;
  status: "draft" | "confirmed" | "paid";
  subtotalYuan: string;
  discountYuan: string;
  adjustmentYuan: string;
  totalYuan: string;
  pendingCount: number;
  generatedAt: string;
  updatedAt: string;
  confirmedAt?: string | null;
  paidAt?: string | null;
};
type StatementLine = {
  id: string;
  model: string;
  metric: string;
  resolution?: string | null;
  quantity: string;
  unitSize: number;
  unitPriceYuan: string;
  priceSource?: "official" | "sales" | "mixed" | null;
  listAmountYuan: string;
  netAmountYuan: string;
};
type Adjustment = {
  id: string;
  amountYuan: string;
  reason: string;
  type?: "manual" | "late_usage";
  createdAt: string;
};
type Statement = StatementSummary & {
  lines: StatementLine[];
  adjustments: Adjustment[];
  pending: Array<{
    model_alias: string;
    pending_reason: string;
    count: number;
  }>;
  pendingItems?: Array<Partial<ReportedUsage> & {
    id: string; source_type: string; source_id: string; model_alias: string; occurred_at: string;
    taskId?: string | null; requestId?: string | null; pending_reason: string;
    requiredRules: Array<{ metric: string; dimension: string; unitSize: number }>;
  }>;
};

const metricNames: Record<string, string> = {
  input_tokens: "输入 Token",
  cached_input_tokens: "缓存输入 Token",
  output_tokens: "输出 Token",
  image: "生成图片",
  video_second: "视频时长",
  characters: "输入字符",
  audio_second: "音频时长",
};
const priceSources = { official: "上游原价", sales: "平台售价", mixed: "混合来源" };
const pendingReasons: Record<string, string> = {
  usage_unknown: "真实用量未返回", cached_usage_unknown: "缓存用量未返回",
  video_input_unknown: "视频输入类型未知", resolution_unknown: "分辨率未知",
  image_size_unknown: "图片尺寸未知", embedding_input_unknown: "向量输入类型未知",
  usage_dimension_unknown: "用量维度未知", usage_invalid: "用量数据不一致",
  usage_unsupported: "当前计量组合需人工核对", sales_price_conflict: "销售价待确认",
  provider_outcome_unknown: "上游结果待确认",
  sales_price_missing: "缺少单价",
};

function monthNow() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
  }).formatToParts(new Date());
  return `${parts.find((item) => item.type === "year")?.value}-${parts.find((item) => item.type === "month")?.value}`;
}

function nextMonth(value: string) {
  const [year, month] = value.split("-").map(Number);
  return `${year + (month === 12 ? 1 : 0)}-${String(month === 12 ? 1 : month + 1).padStart(2, "0")}`;
}

function money(value?: string | null) {
  const amount = Number(value || 0);
  const formatted = Math.abs(amount).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 6,
  });
  return `${amount < 0 ? "-" : ""}¥${formatted}`;
}

function formatTime(value?: string | null) {
  if (!value) return "—";
  const date = new Date(
    value.endsWith("Z") || value.includes("+") ? value : `${value}Z`,
  );
  return Number.isFinite(date.getTime())
    ? new Intl.DateTimeFormat("zh-CN", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date)
    : "—";
}

export default function BillingPanel({
  projects,
  adminApi,
  initialCreditId,
}: {
  projects: Project[];
  adminApi: AdminApi;
  initialCreditId?: string;
}) {
  const [projectName, setProjectName] = useState(projects[0]?.name || "");
  const [month, setMonth] = useState(monthNow());
  const [view, setView] = useState<"overview" | "statements" | "toc-wallet" | "credit" | "ark">(
    initialCreditId ? "credit" : "overview",
  );
  const monthlyView = view === "overview" || view === "statements";
  const [rates, setRates] = useState<Rate[]>([]);
  const [terms, setTerms] = useState<Terms | null>(null);
  const [statement, setStatement] = useState<StatementSummary | null>(null);
  const [statements, setStatements] = useState<StatementSummary[]>([]);
  const [allStatements, setAllStatements] = useState(false);
  const requestSequence = useRef(0);
  const [usageRefresh, setUsageRefresh] = useState(0);
  const [statementStatusFilter, setStatementStatusFilter] = useState("");
  const [detail, setDetail] = useState<Statement | null>(null);
  const detailRef = useRef<HTMLElement>(null);
  useDialogFocus(Boolean(detail), detailRef);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [projectDraft, setProjectDraft] = useState({
    enabled: false,
    discountPercent: "100",
    effectiveMonth: nextMonth(monthNow()),
    currentPassword: "",
  });
  const [statementPassword, setStatementPassword] = useState("");
  const [pendingEdit, setPendingEdit] = useState<{ itemId: string; quantities: Record<string, string>; evidence: string } | null>(null);
  const [pendingError, setPendingError] = useState("");
  const [adjustment, setAdjustment] = useState({ amountYuan: "", reason: "" });
  const [payment, setPayment] = useState({ reference: "", note: "" });

  const activeProject =
    projects.find((item) => item.name === projectName) ?? projects[0];
  const activeProjectName = activeProject?.name || "";

  const load = useCallback(async () => {
    const sequence = ++requestSequence.current;
    if (!activeProjectName) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [rateData, termData, previewData] =
        await Promise.all([
          adminApi(`/api/internal/billing/rates?month=${month}`),
          adminApi(
            `/api/internal/billing/projects/${encodeURIComponent(activeProjectName)}?month=${month}`,
          ),
          adminApi(
            `/api/internal/billing/preview?projectName=${encodeURIComponent(activeProjectName)}&month=${month}`,
          ),
        ]);
      if (sequence !== requestSequence.current) return;
      // Preview reconciles the selected month, including creation of the first draft.
      const statementData = await adminApi(
        `/api/internal/billing/statements?projectName=${encodeURIComponent(activeProjectName)}${allStatements ? "" : `&month=${month}`}${statementStatusFilter ? `&status=${statementStatusFilter}` : ""}`,
      );
      if (sequence !== requestSequence.current) return;
      const nextRates = (rateData.rates ?? []) as Rate[];
      const nextTerms = termData.billing as Terms;
      setRates(nextRates);
      setTerms(nextTerms);
      setProjectDraft((current) => ({
        ...current,
        enabled: nextTerms.enabled,
        discountPercent: String(nextTerms.discountBps / 100),
        effectiveMonth:
          nextTerms.sourceMonth && nextTerms.sourceMonth >= monthNow()
            ? nextTerms.sourceMonth
            : nextMonth(monthNow()),
        currentPassword: "",
      }));
      setStatement((previewData.statement as StatementSummary | null) ?? null);
      setStatements((statementData.statements ?? []) as StatementSummary[]);
    } catch (caught) {
      if (sequence !== requestSequence.current) return;
      setRates([]);
      setTerms(null);
      setStatement(null);
      setStatements([]);
      setError(caught instanceof Error ? caught.message : "计费数据加载失败");
    } finally {
      if (sequence === requestSequence.current) {
        setLoading(false);
        setUsageRefresh(sequence);
      }
    }
  }, [
    activeProjectName,
    adminApi,
    month,
    allStatements,
    statementStatusFilter,
  ]);

  useEffect(() => {
    requestSequence.current++;
    if (!monthlyView) return;
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load, monthlyView]);

  const usageCsv = "/api/internal/billing/usage.csv?" + new URLSearchParams({ projectName: activeProjectName, month });
  const statementCsv = (id: string) => "/api/internal/billing/statements/" + encodeURIComponent(id) + "/export.csv";

  async function saveProject(event: FormEvent) {
    event.preventDefault();
    const discount = Number(projectDraft.discountPercent);
    if (!Number.isFinite(discount) || discount < 0 || discount > 100) {
      setError("项目折扣必须在0%到100%之间");
      return;
    }
    setBusy("project");
    setError("");
    setMessage("");
    try {
      await adminApi(
        `/api/internal/billing/projects/${encodeURIComponent(activeProjectName)}`,
        {
          method: "PUT",
          body: JSON.stringify({
            effectiveMonth: projectDraft.effectiveMonth,
            enabled: projectDraft.enabled,
            discountBps: Math.round(discount * 100),
            currentPassword: projectDraft.currentPassword,
          }),
        },
      );
      setMessage("项目计费规则已保存");
      await load();
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "项目计费规则保存失败",
      );
    } finally {
      setBusy("");
    }
  }

  async function openStatement(id: string) {
    setBusy(`detail:${id}`);
    setError("");
    try {
      const data = await adminApi(`/api/internal/billing/statements/${id}`);
      setDetail(data.statement as Statement);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "账单详情加载失败");
    } finally {
      setBusy("");
    }
  }

  async function resolvePending(item: NonNullable<Statement["pendingItems"]>[number]) {
    if (!detail || !pendingEdit || !statementPassword) { setPendingError("请先输入当前管理员密码"); return; }
    const measurements = item.requiredRules.flatMap((rule, index) => {
      const quantity = pendingEdit.quantities[String(index)]?.trim();
      return quantity ? [{ metric: rule.metric, dimension: rule.dimension, quantity }] : [];
    });
    if (!pendingEdit.evidence.trim() || !measurements.length) { setPendingError("请填写真实用量和核算依据"); return; }
    setBusy(`pending:${item.id}`);
    setError("");
    setPendingError("");
    try {
      const data = await adminApi(`/api/internal/billing/statements/${encodeURIComponent(detail.id)}/pending/${encodeURIComponent(item.id)}/resolve`, {
        method: "POST", body: JSON.stringify({ currentPassword: statementPassword, evidence: pendingEdit.evidence, measurements }),
      });
      setDetail(data.statement as Statement);
      setPendingEdit(null);
      setStatementPassword("");
      setMessage("真实用量已记录并重新核算");
      await load();
    } catch (caught) { setPendingError(caught instanceof Error ? caught.message : "用量补录失败"); }
    finally { setBusy(""); }
  }

  async function statementAction(
    action: "recalculate" | "confirm" | "mark-paid",
  ) {
    if (!detail) return;
    if (action !== "recalculate" && !statementPassword) {
      setError("请先输入当前管理员密码");
      return;
    }
    setBusy(action);
    setError("");
    try {
      const body =
        action === "mark-paid"
          ? {
              currentPassword: statementPassword,
              reference: payment.reference || null,
              note: payment.note || null,
            }
          : action === "confirm"
            ? { currentPassword: statementPassword }
            : undefined;
      const data = await adminApi(
        `/api/internal/billing/statements/${detail.id}/${action}`,
        { method: "POST", ...(body ? { body: JSON.stringify(body) } : {}) },
      );
      setDetail(data.statement as Statement);
      setStatementPassword("");
      setMessage("账单状态已更新");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "账单操作失败");
    } finally {
      setBusy("");
    }
  }

  async function addAdjustment(event: FormEvent) {
    event.preventDefault();
    if (!detail) return;
    setBusy("adjustment");
    setError("");
    try {
      const data = await adminApi(
        `/api/internal/billing/statements/${detail.id}/adjustments`,
        {
          method: "POST",
          body: JSON.stringify({
            ...adjustment,
            currentPassword: statementPassword,
          }),
        },
      );
      setDetail(data.statement as Statement);
      setAdjustment({ amountYuan: "", reason: "" });
      setStatementPassword("");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "调整项保存失败");
    } finally {
      setBusy("");
    }
  }

  async function removeAdjustment(id: string) {
    if (!detail || !statementPassword) {
      setError("删除调整项前请输入当前管理员密码");
      return;
    }
    setBusy(`adjustment:${id}`);
    try {
      const data = await adminApi(
        `/api/internal/billing/statements/${detail.id}/adjustments/${id}`,
        {
          method: "DELETE",
          body: JSON.stringify({ currentPassword: statementPassword }),
        },
      );
      setDetail(data.statement as Statement);
      setStatementPassword("");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "调整项删除失败");
    } finally {
      setBusy("");
    }
  }

  if (!projects.length && monthlyView)
    return (
      <div className="content">
        <section className="panel emptyState">
          <ReceiptText size={34} />
          <h3>暂无可计费项目</h3>
          <p>创建客户项目后即可设置价目和生成月度账单。</p>
        </section>
      </div>
    );

  return (
    <div className="content billingPage">
      <div className="billingTabs" role="group" aria-label="计费视图">
        <button
          className={view === "overview" ? "active" : ""}
          aria-pressed={view === "overview"}
          onClick={() => setView("overview")}
        >
          <ChartColumn size={16} />
          用量概览
        </button>
        <button
          className={view === "statements" ? "active" : ""}
          aria-pressed={view === "statements"}
          onClick={() => setView("statements")}
        >
          <ReceiptText size={16} />
          月度账单
        </button>
        <button
          className={view === "ark" ? "active" : ""}
          aria-pressed={view === "ark"}
          onClick={() => setView("ark")}
        >
          <FileClock size={16} />
          火山对账
        </button>
        <button
          className={view === "credit" ? "active" : ""}
          aria-pressed={view === "credit"}
          onClick={() => setView("credit")}
        >
          <ShieldCheck size={16} />
          企业授信
        </button>
        <button
          className={view === "toc-wallet" ? "active" : ""}
          aria-pressed={view === "toc-wallet"}
          onClick={() => setView("toc-wallet")}
        >
          <Wallet size={16} />
          ToC 额度
        </button>
      </div>
      {monthlyView && <section className="panel billingHero">
        <div className="billingHeroCopy">
          <div>
            <h2>项目计费账单</h2>
            {!loading && terms && <p>{terms.enabled && statement
              ? <>{month === monthNow() ? "本月预计应付" : "账期应付"} <b>{money(statement.totalYuan)}</b>
                {statement.pendingCount > 0 && " · " + statement.pendingCount + " 次待核算"}</>
              : "该账期未启用月结"}</p>}
          </div>
        </div>
        <div className="billingSelectors">
          <label>
            客户项目
            <select
              value={activeProjectName}
              onChange={(event) => setProjectName(event.target.value)}
            >
              {projects.map((project) => (
                <option key={project.name} value={project.name}>
                  {project.displayName}  /  {project.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            账期
            <input
              type="month"
              value={month}
              onChange={(event) => {
                setMonth(event.target.value || monthNow());
                setAllStatements(false);
              }}
            />
          </label>
          <button
            className="secondary"
            onClick={() => void load()}
            disabled={loading}
          >
            <RefreshCw size={16} className={loading ? "spin" : ""} />
            刷新
          </button>
          {view === "overview" && <a className="primary" href={usageCsv} download>
            <Download size={16} />用量 CSV
          </a>}
        </div>
      </section>}
      {monthlyView && error && (
        <div className="formError billingNotice" role="alert">
          {error}
          <button onClick={() => setError("")} aria-label="关闭">
            <X size={14} />
          </button>
        </div>
      )}
      {monthlyView && message && (
        <div className="successBanner billingNotice">
          <CheckCircle2 size={16} />
          {message}
        </div>
      )}
      {view === "ark" && <ArkReconciliation adminApi={adminApi} />}
      {view === "toc-wallet" && <TocWalletAdmin adminApi={adminApi} />}
      {view === "credit" && <EnterpriseCreditPanel adminApi={adminApi} initialId={initialCreditId} />}
      {monthlyView && loading ? (
        <section className="panel billingLoading">
          <LoaderCircle className="spin" />
          <span>正在归集真实用量…</span>
        </section>
      ) : null}

      {!loading && terms && view === "statements" && (
        <div className="billingListFilters">
          <label>
            账单范围
            <select value={allStatements ? "all" : "month"} onChange={(event) => setAllStatements(event.target.value === "all")}>
              <option value="month">仅看 {month}</option>
              <option value="all">全部账期</option>
            </select>
          </label>
          <label>
            状态筛选
            <select
              value={statementStatusFilter}
              onChange={(event) => setStatementStatusFilter(event.target.value)}
            >
              <option value="">全部状态</option>
              <option value="draft">草稿</option>
              <option value="confirmed">已确认</option>
              <option value="paid">已支付</option>
            </select>
          </label>
          {(allStatements || statementStatusFilter) && (
            <button
              className="secondary"
              onClick={() => {
                setAllStatements(false);
                setStatementStatusFilter("");
              }}
            >
              清除筛选
            </button>
          )}
        </div>
      )}

      {!loading && terms && view === "statements" && (
        <section className="panel billingStatementsPanel">
          <div className="panelHead">
            <div>
              <h3>月度账单</h3>
              <p>本月金额为预估，确认后的账单金额已锁定。</p>
            </div>
            <a className="secondary" href={usageCsv} download><Download size={16} />{month} 用量 CSV</a>
          </div>
          {statements.map((item) => (
            <article key={item.id} className="billingDownload">
              <div>
                <h4>{item.month} <span>{item.status === "draft" ? (item.month === monthNow() ? "本月预估" : "草稿") :
                  item.status === "confirmed" ? "已确认" : "已支付"}</span></h4>
                <small>{item.number}</small>
              </div>
              <div>
                <strong>{money(item.totalYuan)}</strong>
                <small>{item.pendingCount ? item.pendingCount + " 次调用待核算" : "更新于 " + formatTime(item.updatedAt)}</small>
              </div>
              <div className="billActions">
                <button className="secondary" onClick={() => void openStatement(item.id)} disabled={Boolean(busy)}>
                  {busy === "detail:" + item.id ? <LoaderCircle size={14} className="spin" /> : "查看详情"}
                </button>
                <a className="primary" href={statementCsv(item.id)} download>
                  <Download size={16} />下载账单 CSV
                </a>
              </div>
            </article>
          ))}
          {!statements.length && <div className="emptyRow">
            {allStatements || statementStatusFilter || terms.enabled
              ? "没有符合当前筛选条件的账单。"
              : "该账期未启用月结，可下载用量 CSV 核对每次调用。"}
          </div>}
        </section>
      )}

      {view === "overview" && (
        <BillingCalls key={activeProjectName + "/" + month} projectName={activeProjectName} month={month}
          adminApi={adminApi} refresh={usageRefresh} reasons={pendingReasons} />
      )}

      {!loading && terms && view === "overview" && (
        <>
          <section className="panel billingProjectCard">
            <div className="panelHead">
              <div>
                <span className="relaySectionLabel">
                  <CalendarClock size={14} />
                  项目规则
                </span>
                <h3>{activeProject?.displayName}</h3>
                <p>默认从下月生效；本月草稿未确认时也可以选择本月重新计算。</p>
              </div>
              <span
                className={`billingStatus ${terms?.enabled ? "enabled" : "disabled"}`}
              >
                {terms?.enabled ? "计费中" : "未启用"}
              </span>
            </div>
            <form className="billingProjectForm" onSubmit={saveProject}>
              <label className="billingToggle">
                <input
                  type="checkbox"
                  checked={projectDraft.enabled}
                  onChange={(event) =>
                    setProjectDraft({
                      ...projectDraft,
                      enabled: event.target.checked,
                    })
                  }
                />
                <span>
                  <i />
                </span>
                <b>启用项目计费</b>
              </label>
              <label>
                生效月份
                <input
                  type="month"
                  min={monthNow()}
                  value={projectDraft.effectiveMonth}
                  onChange={(event) =>
                    setProjectDraft({
                      ...projectDraft,
                      effectiveMonth: event.target.value,
                    })
                  }
                  required
                />
              </label>
              <label>
                结算比例（%）
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="0.01"
                  value={projectDraft.discountPercent}
                  onChange={(event) =>
                    setProjectDraft({
                      ...projectDraft,
                      discountPercent: event.target.value,
                    })
                  }
                  required
                />
              </label>
              <label>
                当前管理员密码
                <input
                  type="password"
                  autoComplete="current-password"
                  value={projectDraft.currentPassword}
                  onChange={(event) =>
                    setProjectDraft({
                      ...projectDraft,
                      currentPassword: event.target.value,
                    })
                  }
                  required
                />
              </label>
              <button className="primary" disabled={busy === "project"}>
                {busy === "project" ? (
                  <LoaderCircle size={16} className="spin" />
                ) : (
                  <Save size={16} />
                )}
                保存项目规则
              </button>
            </form>
          </section>
          <PlatformRateDrafts api={adminApi} models={rates} initialMonth={nextMonth(monthNow())} />
        </>
      )}

      {detail && (
        <div className="modalBackdrop billingDetailBackdrop">
          <section ref={detailRef} tabIndex={-1} className="billingDetail" id="billingPrintArea" role="dialog" aria-modal="true" aria-labelledby="billing-detail-title">
            <header>
              <div>
                <small>税前项目对账单</small>
                <h2 id="billing-detail-title">{detail.number}</h2>
                <p>
                  {detail.projectName}  /  {detail.month}
                </p>
              </div>
              <div className="billingDetailActions">
                <a
                  className="secondary"
                  href={statementCsv(detail.id)}
                >
                  <Download size={15} />
                  CSV
                </a>
                <button className="secondary" onClick={() => window.print()}>
                  <Printer size={15} />
                  打印
                </button>
                <button
                  className="iconButton"
                  onClick={() => setDetail(null)}
                  aria-label="关闭"
                >
                  <X size={17} />
                </button>
              </div>
            </header>
            <div className="billingPrintSummary">
              <div>
                <small>账单状态</small>
                <b>
                  {detail.status === "draft"
                    ? "草稿"
                    : detail.status === "confirmed"
                      ? "已确认"
                      : "已支付"}
                </b>
              </div>
              <div>
                <small>原价合计</small>
                <b>{money(detail.subtotalYuan)}</b>
              </div>
              <div>
                <small>优惠金额</small>
                <b>-{money(detail.discountYuan)}</b>
              </div>
              <div>
                <small>应付金额</small>
                <strong>{money(detail.totalYuan)}</strong>
              </div>
            </div>
            {detail.pendingCount > 0 && (
              <div className="billingPending">
                <FileClock size={16} />
                <b>{detail.pendingCount} 条调用待计价</b>
                <span>补齐缺失价目或真实用量后才能确认账单。</span>
              </div>
            )}
            {(detail.pendingItems ?? []).map((item) => <div className="billingPending" key={item.id}>
              <div>
                <b>{item.model_alias}  /  {pendingReasons[item.pending_reason] || (item.pending_reason.startsWith("rate_missing") ? "缺少匹配单价" : "用量待核算")}</b>
                <br /><small>{supplierUsage(item) || "暂无已知用量"}</small><br />
                <small>来源 {item.source_type} / {item.taskId || item.requestId || item.source_id}  /  {item.occurred_at}</small>
              </div>
              {detail.status === "draft" && item.requiredRules.length > 0 && ["usage_unknown", "cached_usage_unknown", "video_input_unknown", "resolution_unknown", "image_size_unknown", "embedding_input_unknown", "usage_dimension_unknown", "usage_invalid", "usage_unsupported"].includes(item.pending_reason) && <button type="button" className="secondary" onClick={() => { setPendingError(""); setPendingEdit({itemId:item.id, quantities:{}, evidence:""}); }}>补录用量</button>}
              {pendingEdit?.itemId === item.id && <div>
                <p>按销售价规则填写实际用量；不适用的维度留空，每种指标至少填写一项。</p>
                {pendingError && <div className="formError" role="alert">{pendingError}</div>}
                {item.requiredRules.map((rule, index) => <label key={`${rule.metric}:${rule.dimension}`}>{metricNames[rule.metric] || rule.metric}  /  {rule.dimension || "标准"}<input type="number" min="0" step="any" aria-label={`${item.id} ${rule.metric} ${rule.dimension}`} value={pendingEdit.quantities[String(index)] || ""} onChange={(event) => setPendingEdit({...pendingEdit, quantities:{...pendingEdit.quantities,[String(index)]:event.target.value}})} /></label>)}
                <label>核算依据<input value={pendingEdit.evidence} onChange={(event) => setPendingEdit({...pendingEdit,evidence:event.target.value})} /></label>
                <button type="button" className="secondary" onClick={() => setPendingEdit(null)}>取消</button>
                <button type="button" className="primary" disabled={busy === `pending:${item.id}`} onClick={() => void resolvePending(item)}>保存并核算</button>
              </div>}
            </div>)}
            <div className="billingLineTable">
              <div className="billingLineHead">
                <span>模型</span>
                <span>计费项</span>
                <span>数量</span>
                <span>单价</span>
                <span>折后金额</span>
              </div>
              {detail.lines.map((line) => (
                <div className="billingLineRow" key={line.id}>
                  <code data-label="模型">{line.model}</code>
                  <span data-label="计费项">
                    {metricNames[line.metric] ?? line.metric}
                    {line.resolution ? `  /  ${line.resolution}` : ""}
                  </span>
                  <span data-label="数量">{Number(line.quantity).toLocaleString("zh-CN")}</span>
                  <span data-label="单价">{money(line.unitPriceYuan)}
                    <br /><small>{line.priceSource && priceSources[line.priceSource] + " · "}
                      {line.unitSize === 1_000_000 && line.metric.endsWith("_tokens")
                        ? "每百万 Token" : "每 " + line.unitSize.toLocaleString("zh-CN") + " 单位"}</small>
                  </span>
                  <b data-label="折后金额">{money(line.netAmountYuan)}</b>
                </div>
              ))}
              {!detail.lines.length && (
                <div className="emptyRow">暂无已计价用量</div>
              )}
            </div>
            {detail.adjustments.length > 0 && (
              <div className="billingAdjustments">
                <h3>调整项</h3>
                {detail.adjustments.map((item) => (
                  <div key={item.id}>
                    <span>{item.reason}</span>
                    <b>{money(item.amountYuan)}</b>
                    {detail.status === "draft" && (
                      <button
                        className="iconButton"
                        onClick={() => void removeAdjustment(item.id)}
                        aria-label="删除调整项"
                      >
                        <Trash2 size={14} />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
            <footer className="billingDetailFooter">
              <div>
                <small>生成时间 {formatTime(detail.generatedAt)}</small>
                <small>本账单为内部税前对账凭证，不属于法定发票。</small>
              </div>
              <strong>应付合计 {money(detail.totalYuan)}</strong>
            </footer>
            {detail.status !== "paid" && (
              <div className="billingFinanceActions">
                <label>
                  当前管理员密码
                  <input
                    type="password"
                    autoComplete="current-password"
                    value={statementPassword}
                    onChange={(event) =>
                      setStatementPassword(event.target.value)
                    }
                    placeholder="敏感财务操作前填写"
                  />
                </label>
                {detail.status === "draft" && (
                  <form onSubmit={addAdjustment}>
                    <input
                      value={adjustment.amountYuan}
                      onChange={(event) =>
                        setAdjustment({
                          ...adjustment,
                          amountYuan: event.target.value,
                        })
                      }
                      placeholder="调整金额，可为负数"
                      required
                    />
                    <input
                      value={adjustment.reason}
                      onChange={(event) =>
                        setAdjustment({
                          ...adjustment,
                          reason: event.target.value,
                        })
                      }
                      placeholder="调整原因"
                      required
                    />
                    <button className="secondary">添加调整</button>
                  </form>
                )}
                {detail.status === "confirmed" && (
                  <div className="billingPaymentFields">
                    <input
                      value={payment.reference}
                      onChange={(event) =>
                        setPayment({
                          ...payment,
                          reference: event.target.value,
                        })
                      }
                      placeholder="支付凭证号（可选）"
                    />
                    <input
                      value={payment.note}
                      onChange={(event) =>
                        setPayment({ ...payment, note: event.target.value })
                      }
                      placeholder="支付备注（可选）"
                    />
                  </div>
                )}
                <div className="billingActionButtons">
                  {detail.status === "draft" && (
                    <button
                      className="secondary"
                      onClick={() => void statementAction("recalculate")}
                      disabled={busy === "recalculate"}
                    >
                      <RefreshCw size={15} />
                      重新计算
                    </button>
                  )}
                  {detail.status === "draft" && (
                    <button
                      className="primary"
                      onClick={() => void statementAction("confirm")}
                      disabled={
                        busy === "confirm" || detail.month >= monthNow()
                      }
                    >
                      确认并锁定
                    </button>
                  )}
                  {detail.status === "confirmed" && (
                    <button
                      className="primary"
                      onClick={() => void statementAction("mark-paid")}
                      disabled={busy === "mark-paid"}
                    >
                      标记全额已支付
                    </button>
                  )}
                </div>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
