"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Activity, ArrowRight, Ban, Check, ChevronDown, ChevronLeft, ChevronRight, Clock3,
  Copy, FileSearch, Gauge, Globe2, KeyRound, LockKeyhole, RefreshCw, Search, ShieldAlert, ShieldCheck, X,
} from "lucide-react";

import type { AdminApi } from "./admin-api";
import type { LogScope } from "./api-call-logs-panel";
import { ConsoleEmptyState, ConsoleLoadingState, ConsoleMetrics, ConsolePageHeading } from "./console-ui";

const path = "/api/internal/key-risks";
const pageSize = 20;
const passive = { "X-Console-Poll": "1" };
const rules = {
  unexpected_country: { name: "异常 IP 地区", Icon: Globe2, advice: "向客户核对海外办公、云服务器或代理出口。IP 归属只能反映网络出口，无法确认实际操作人的位置。若未经授权，请收紧白名单或轮换 Key。" },
  similar_requests: { name: "短时相似请求", Icon: Copy, advice: "先核对批量制作排期、模板和重试记录。相似请求也可能来自批量采集，仅凭相似度不能认定客户在蒸馏模型。" },
  video_source: { name: "视频来源异常", Icon: ShieldAlert, advice: "核对脱敏来源与接入方的用户映射。相同来源再次被上游限流后，暂停该来源的新视频提交。" },
  credit_daily: { name: "超出日计划", Icon: Activity, advice: "核对今天已提交的任务、在途金额和客户排期。日计划仅用于提醒。" },
  credit_peak: { name: "短时成本激增", Icon: Gauge, advice: "检查批处理队列、超时重试和幂等键。若是正常高峰，可调整十分钟峰值。" },
  credit_limit: { name: "接近授信上限", Icon: ShieldAlert, advice: "请安排回款。入账后在对应月度账单登记支付，未回款金额跨月保留。" },
  credit_blocked: { name: "企业请求已拦截", Icon: Ban, advice: "检查可用额度和模型采购价。此次请求未提交上游，既有任务仍可查询和取消。" },
  credit_review: { name: "采购成本需核对", Icon: FileSearch, advice: "请核对供应商账单与任务结果。关闭告警不会释放授信，请到授信明细处理。" },
  credit_stalled: { name: "预占超过 24 小时", Icon: FileSearch, advice: "在授信明细筛选「在途」，核对任务状态、原渠道与后台回查是否正常。关闭告警不会自动释放占用。" },
  network_spread: { name: "多网段共用", Icon: Globe2, advice: "向客户核对授权应用和出口网段。多地办公和云服务也可能使用多个出口，必要时收紧 IP 白名单。" },
  access_denied: { name: "反复被拒", Icon: LockKeyhole, advice: "核对到期时间、IP 白名单和已下线应用。若密钥可能泄露，先停用并联系持有人。" },
  bulk_generation: { name: "短时批量生成", Icon: Gauge, advice: "核实是否有已报备的批处理或评测任务，结合实际用量和授权范围排查批量采集。" },
  split_generation: { name: "跨 Key 批量生成", Icon: KeyRound, advice: "同一客户的多把 Key 在短时间内合计达到阈值。请核对这些应用的用途和授权范围，分别检查各把 Key 的日志。" },
  sustained_generation: { name: "持续批量生成", Icon: Activity, advice: "核对该客户的授权用途和相关 Key。持续采集可能与模型蒸馏有关，调用特征本身无法证明训练用途。" },
};
const decisions = { suspend: "停用此 Key", dismiss: "标记误报", resolve: "已核实处理", retry: "重试通知" };
const reasons = {
  authorized_usage: "已授权的批量任务", shared_gateway: "正常办公或共享出口", outdated_client: "旧客户端配置",
  access_tightened: "已收紧访问范围", rotated: "已轮换凭证", client_updated: "已更新客户端", retired: "已停用或注销",
  cost_verified: "已核对采购成本", payment_verified: "已核对客户回款", production_adjusted: "已调整生产排期",
  possible_leak: "疑似泄露", unauthorized_resale: "已核实未经授权转售",
  unapproved_training: "已核实未经授权训练", pending_review: "暂时停用，待客户核实",
};
const choices = {
  dismiss: ["authorized_usage", "shared_gateway", "outdated_client"],
  resolve: ["access_tightened", "rotated", "client_updated", "retired"],
  suspend: ["possible_leak", "unauthorized_resale", "unapproved_training", "pending_review"],
  retry: [],
} as const;
const statuses = { open: "待核查", dismissed: "误报", resolved: "已处理", suspended: "已停用" };
const deliveries = { sent: "通知已送达", off: "仅站内记录", failed: "通知失败", pending: "等待送达", cancelled: "已停止通知" };

type Status = keyof typeof statuses;
type Decision = keyof typeof decisions;
type Summary = {
  pending: number; high: number; lastScanAt: number | null; scannedKeys: number; scannedSubjects: number;
  intervalSeconds: number; degraded: boolean; webhook: boolean; queued: number;
  failedDeliveries: number; catchingUp: boolean; logGaps: number;
  lagSeconds?: number;
  geography?: { version: string | null; normalCountries: string[]; total: number; identified: number; failures: number };
  similarity?: { minutes: number; minSamples: number; minPercent: number; failures: number; evictions: number };
  checksLastDay?: { scheduled: number; manual: number; failures: number; lastFailureAt: number | null };
  history?: Array<{ checkedAt: number; success: boolean; mode: "scheduled" | "manual" | "live";
    scannedKeys: number; scannedSubjects: number; opened: number; logGaps: number }>;
};
type Evidence = {
  country?: string; network?: string; geoVersion?: string; statusCode?: number; successfulCalls?: number;
  kind?: "text" | "image" | "video"; compared?: number; meanPercent?: number;
  accountId?: string; accountName?: string; amountYuan?: string; thresholdYuan?: string; reason?: string;
  windowMinutes: number; windowStart: number; requestId: string; occurredAt: string;
  model?: string; route: string; errorCode?: string;
  calls: number; minCalls: number; networks: number; minNetworks: number; examples: string[];
  denials: number; minDenials: number; trigger: "volume" | "single_turn";
  samples: number; sampleTokens: number; minSamples: number; minTokens: number; unmeasured: number;
  minPercent: number; maxInput: number; textCalls: number; volumeLimit: number;
  hours: number; minHours: number; keyCount: number;
  contributors?: { keyId: string; prefix: string; generation: number; samples: number }[];
};
type Incident = {
  id: number; rule: keyof typeof rules; severity: "review" | "high"; subject: string;
  projectName: string; apiKeyId: string; keyName: string; keyPrefix: string; generation: number;
  warned?: boolean; limitedAt?: number | null;
  status: Status; canSuspend: boolean; evidence: Evidence; openedAt: number; updatedAt: number;
  closedAt?: number; closedBy?: string; delivery: keyof typeof deliveries; attempts: number; nextAttempt?: number;
  closedReason?: keyof typeof reasons;
};
type Review = { item: Incident; action: Decision };
type Props = {
  adminApi: AdminApi; active: boolean; refreshing: boolean;
  onOpen: () => void; onAccess: (id: string) => void; onLogs: (scope: LogScope) => void;
  onChanged: () => Promise<void>;
  onCredit?: (accountId: string) => void;
};

function localTime(epoch: number, timeOnly = false) {
  return new Date(epoch * 1000).toLocaleString("zh-CN", {
    ...(timeOnly ? {} : { month: "2-digit", day: "2-digit" }),
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
  });
}

function subject(value: string) {
  return value.replace(/^video:/, "视频来源 ").replace(/^credit:/, "授信账户 ").replace(/^account:/, "个人账户 ").replace(/^customer:/, "客户 ").replace(/^key:/, "Key ID ");
}

function creditReason(e: Evidence) {
  if (e.reason === "price_missing") return "缺少可用采购价，已停止本次提交";
  if (e.reason === "overrun") return "实际采购成本超过预占，已按全额计入";
  const amount = "¥" + Number(e.amountYuan).toLocaleString("zh-CN", { maximumFractionDigits: 6 });
  if (e.reason === "limit" || e.reason === "throttled") return "拟占用 " + amount + "，已拦截";
  if (e.reason) return "保留预占 " + amount;
  return "已占用 " + amount;
}

const regions = new Intl.DisplayNames(["zh-CN"], { type: "region" });
const kinds = { text: "文本", image: "图片", video: "视频" };

function region(code?: string) {
  if (!code || !/^[A-Z]{2}$/.test(code)) return "未知地区";
  return (code === "CN" ? "中国大陆" : regions.of(code) ?? code) + "（" + code + "）";
}

function headline({ rule, evidence: e }: Incident) {
  if (rule === "unexpected_country") return <span className="riskSampleCounts">
    <span>{region(e.country)} · {e.network}</span><span>成功 {e.successfulCalls} / {e.calls} 次</span>
  </span>;
  if (rule === "similar_requests") return <span className="riskSampleCounts">
    <span>{e.samples} 次相似{e.kind && kinds[e.kind]}请求</span><span>平均相似度 {e.meanPercent}%</span>
  </span>;
  if (rule === "video_source") return "上游已限制该视频来源";
  if (e.accountId) return creditReason(e);
  if (rule === "network_spread") return `${e.networks} 个网段 · ${e.calls} 次成功调用`;
  if (rule === "access_denied") return `${e.denials} 次访问被拒`;
  if (e.trigger === "volume") return `${e.textCalls.toLocaleString()} 次文本调用`;
  return <span className="riskSampleCounts">
    <span>{e.samples.toLocaleString()} 次单轮生成</span>
    <span>输出 {e.sampleTokens.toLocaleString()} Token</span>
  </span>;
}

function explanation({ rule, evidence: e }: Incident) {
  if (rule === "unexpected_country") {
    const other = e.calls - (e.successfulCalls ?? 0) - e.denials;
    return `该版本 Key 从${region(e.country)}的出口发起请求，首次命中即告警。本次告警共 ${e.calls} 次，成功 ${e.successfulCalls} 次，访问被拒 ${e.denials} 次，其他 ${other} 次。最近一次返回 HTTP ${e.statusCode}。`;
  }
  if (rule === "similar_requests") {
    return `近 ${e.windowMinutes} 分钟比对了 ${e.compared} 次${e.kind && kinds[e.kind]}请求，含最新请求共有 ${e.samples} 次相似。其余命中请求与最新请求的平均相似度为 ${e.meanPercent}%。达到 ${e.minSamples} 次、相似度至少 ${e.minPercent}% 时提醒。`;
  }
  if (rule === "video_source") return "方舟明确返回用户标识限流，其他来源可继续使用。";
  if (e.accountId) {
    const amount = "¥" + Number(e.thresholdYuan).toLocaleString("zh-CN", { maximumFractionDigits: 6 });
    if (e.reason === "overrun") return `实计 ¥${e.amountYuan}，原预占 ${amount}。请检查单次预占是否足够。`;
    if (rule === "credit_stalled") return `账户中已等待至少 24 小时的请求合计${creditReason(e)}，请核对供应商的执行结果。`;
    if (rule === "credit_review") return `${creditReason(e)}。供应商结果或用量尚未确认。`;
    const basis = rule === "credit_daily" ? "当日提醒线" : rule === "credit_peak" ? "十分钟警戒线" : "授信上限";
    return `${creditReason(e)}。${basis} ${amount}。同一账户下所有项目及 Key 合并统计。`;
  }
  if (rule === "network_spread") return `至少 ${e.minCalls} 次成功调用且涉及 ${e.minNetworks} 个网段。IPv4 按 /24，IPv6 按 /48 合并。`;
  if (rule === "access_denied") {
    const denial = ({ api_key_ip_denied: "来源 IP 未通过绑定或白名单校验", api_key_expired: "密钥已过期",
      invalid_api_key: "密钥已失效或被停用" } as Record<string, string>)[e.errorCode ?? ""] ?? "访问被拒";
    return `白名单拦截、密钥过期或失效累计达到 ${e.minDenials} 次。最近一次因${denial}被拒（${e.errorCode}）。`;
  }
  if (e.trigger === "volume") return `成功文本调用达到 ${e.volumeLimit} 次。仅根据请求量提醒，无法据此判断用途。`;
  const share = Number((e.samples * 100 / e.textCalls).toFixed(1));
  const sustained = e.hours ? `覆盖 ${e.hours} 个独立小时段，阈值为 ${e.minHours} 个。` : "";
  return `${e.textCalls.toLocaleString()} 次成功文本调用中，有 ${e.samples.toLocaleString()} 次是输入不超过 ${e.maxInput.toLocaleString()} Token 且有实际输出的单轮生成，占 ${share}%。`
    + `触发条件为至少 ${e.minSamples} 次、占比至少 ${e.minPercent}%，且累计输出至少 ${e.minTokens.toLocaleString()} Token。${sustained}`;
}

function DecisionDialog({ review, adminApi, onCancel, onDone }: {
  review: Review; adminApi: AdminApi; onCancel: () => void; onDone: () => void;
}) {
  const { item, action } = review;
  const options = item.evidence.accountId && action === "resolve"
    ? (["cost_verified", "payment_verified", "production_adjusted", ...choices.resolve] as const)
    : choices[action];
  const ref = useRef<HTMLDialogElement>(null);
  const [password, setPassword] = useState("");
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const dialog = ref.current!;
    if (dialog.showModal) dialog.showModal();
    else dialog.setAttribute("open", "");
    return () => dialog.close?.();
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!password || busy) return;
    setProblem(""); setBusy(true); setPassword("");
    try {
      await adminApi(`${path}/${item.id}/decision`, {
        method: "POST",
        body: JSON.stringify({ currentPassword: password, action, apiKeyId: item.apiKeyId,
          generation: item.generation, ...(reason && { reason }) }),
      });
      if (ref.current?.isConnected) onDone();
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "操作未完成，请重新核对告警。");
    } finally { setBusy(false); }
  }

  return <dialog ref={ref} className="modal keyAccessDialog" aria-labelledby="risk-action"
    onCancel={(event) => { event.preventDefault(); if (!busy) onCancel(); }}>
    <header><h2 id="risk-action">{decisions[action]}</h2>
      <button type="button" aria-label="关闭处理窗口" disabled={busy} onClick={onCancel}><X size={20} /></button>
    </header>
    <form className="stackForm" onSubmit={(event) => void submit(event)}>
      <p className="riskDecisionTarget">告警 #{item.id} · {item.projectName}<br />
        <strong>{item.keyName}</strong><br />{item.keyPrefix} · 版本 {item.generation}</p>
      <p>{action === "suspend" ? "将立即拒绝此 Key 的后续请求。已受理的任务和同一客户的其他 Key 不受影响。"
        : action === "retry" ? "将重新排队发送这条通知。接收端需要按事件编号去重。"
        : "此操作会关闭告警并记录处理人，Key 继续保持原状态。后续异常仍会触发提醒。"}</p>
      {item.evidence.accountId && action === "resolve" && <p>关闭告警不会释放授信。请先在授信明细或月度账单中核对处理。</p>}
      {options.length > 0 && <label>复核原因（可选）
        <select value={reason} disabled={busy} onChange={(event) => setReason(event.target.value)}>
          <option value="">选择复核原因</option>
          {options.map((id) => <option key={id} value={id}>{reasons[id]}</option>)}
        </select>
      </label>}
      <label>当前管理员密码<input type="password" autoComplete="current-password" maxLength={256} required
        disabled={busy} value={password} onChange={(event) => setPassword(event.target.value)} /></label>
      {problem && <div role="alert">{problem}</div>}
      <div className="keyPolicyActions">
        <button type="button" className="consoleButton consoleButtonQuiet" onClick={onCancel} disabled={busy}>取消</button>
        <button className="consoleButton consoleButtonPrimary" disabled={!password || busy}>
          {busy ? "处理中…" : "确认" + decisions[action]}
        </button>
      </div>
    </form>
  </dialog>;
}

function Detail({ item, onLogs, onAccess, onCredit, onDecide, webhook }: Pick<Props, "onLogs" | "onAccess" | "onCredit"> & {
  item: Incident; onDecide: (action: Decision) => void; webhook: boolean;
}) {
  const e = item.evidence;
  function logs(keyId: string, prefix: string, requestId?: string) {
    onLogs({ projectName: item.projectName, apiKeyId: keyId, incident: {
      id: item.id, keyName: keyId === item.apiKeyId ? item.keyName : "关联 Key", prefix, requestId,
    } });
  }
  return <div className="riskDetail" id={`incident-${item.id}`}>
    <div className="riskEvidence">
      <section>
        <h4>触发依据</h4>
        <p>{explanation(item)}</p>
        {item.rule === "unexpected_country" && <p>最近出口网段 <code>{e.network}</code> · 地区库 {e.geoVersion}。可在命中请求中核对完整 IP。</p>}
        {item.rule === "similar_requests" && <p>只比较用户输入的文本片段，排除失败请求、任务查询和幂等回放。异步图片和视频按成功提交统计，任务最终结果可能不同。</p>}
        {["unexpected_country", "similar_requests"].includes(item.rule) && <p>本规则仅提醒管理员，不会自动限流。</p>}
        {e.examples && <ul aria-label="最近来源网段">{e.examples.map((example) => <li key={example}><code>{example}</code></li>)}</ul>}
        {e.unmeasured > 0 && <p>其中 {e.unmeasured.toLocaleString()} 次用量不完整，未计入单轮样本。</p>}
        {e.contributors && <>
          <h4>涉及 {e.keyCount} 把 Key{e.contributors.length >= 8 ? "，按版本列出前 8 项" : ""}</h4>
          {e.contributors.map((part) => <button key={part.keyId + "-" + part.generation} type="button" className="consoleDrillLink"
            onClick={() => logs(part.keyId, part.prefix)}>
            {part.prefix} · 版本 {part.generation} · {part.samples} 次 <ArrowRight size={17} />
          </button>)}
        </>}
        <h4>核查建议</h4>
        <p>{rules[item.rule].advice}</p>
        {item.status === "open" && item.limitedAt && <p role="alert">已于 {localTime(item.limitedAt)} 暂停{item.rule === "video_source" ? "该来源的视频提交" : "该项目内同一账号所有 Key 的新模型调用"}。复核关闭全部相关限流告警后恢复。</p>}
        {item.status === "open" && !item.limitedAt && item.warned && <p>已向下游返回告警。{item.rule !== "access_denied" && "再次命中将暂停新调用。"}</p>}
      </section>
      <section>
        <h4>{e.contributors || e.accountId ? "最近命中的 Key" : "调用记录"}</h4>
        <dl>
          <dt>归属</dt><dd>{subject(item.subject)}</dd>
          <dt>Key ID</dt><dd>{item.apiKeyId}</dd>
          <dt>凭证</dt><dd>{item.keyPrefix} · 版本 {item.generation}</dd>
          <dt>首次告警</dt><dd>{localTime(item.openedAt)}</dd>
          {e.windowMinutes > 0 && <><dt>统计起点</dt><dd>{localTime(e.windowStart)}</dd></>}
          <dt>最近命中</dt><dd>{localTime(Date.parse(e.occurredAt.replace(" ", "T") + "Z") / 1000)}</dd>
          <dt>接口</dt><dd>{e.route}{e.model && <> · {e.model}</>}</dd>
          <dt>通知</dt><dd>{deliveries[item.delivery]}{item.attempts > 0 && ` · 已尝试 ${item.attempts} 次`}</dd>
          {item.closedAt && <><dt>处理记录</dt><dd>{item.closedBy} · {localTime(item.closedAt)}</dd></>}
          {item.closedReason && <><dt>复核原因</dt><dd>{reasons[item.closedReason]}</dd></>}
        </dl>
        {e.accountId ? (onCredit && <button type="button" className="consoleDrillLink" onClick={() => onCredit(e.accountId!)}>
          <FileSearch size={18} />查看授信明细<ArrowRight size={17} />
        </button>) : <button type="button" className="consoleDrillLink" onClick={() => logs(item.apiKeyId, item.keyPrefix, e.requestId)}>
          <FileSearch size={18} />查看命中请求<ArrowRight size={17} />
        </button>}
        {!["limit", "price_missing", "throttled"].includes(e.reason ?? "") && <code>{e.requestId}</code>}
      </section>
    </div>
    <div className="riskActions">
      <button type="button" className="consoleButton consoleButtonQuiet" onClick={() => logs(item.apiKeyId, item.keyPrefix)}>同 Key 日志</button>
      {item.canSuspend && <button type="button" className="consoleButton consoleButtonQuiet"
        onClick={() => onAccess(item.apiKeyId)}>白名单与轮换</button>}
      {item.status === "open" && <>
        {!item.canSuspend && <span>此版本已失效或归属已变更</span>}
        <div className="riskDisposition">
          {item.delivery === "failed" && webhook && <button className="consoleButton consoleButtonQuiet" type="button" onClick={() => onDecide("retry")}>重试通知</button>}
          <button className="consoleButton consoleButtonQuiet" type="button" onClick={() => onDecide("dismiss")}>标记误报</button>
          <button className="consoleButton consoleButtonQuiet" type="button" onClick={() => onDecide("resolve")}><Check size={18} />已核实处理</button>
          {item.canSuspend && <button className="consoleButton consoleButtonPrimary" type="button" onClick={() => onDecide("suspend")}><Ban size={18} />停用此 Key</button>}
        </div>
      </>}
    </div>
  </div>;
}

export default function KeyRiskCenter({ adminApi, active, refreshing, onOpen, onAccess, onLogs, onCredit, onChanged }: Props) {
  const [summary, setSummary] = useState<Summary>();
  const [unavailable, setUnavailable] = useState(false);
  const [items, setItems] = useState<Incident[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [status, setStatus] = useState("open");
  const [rule, setRule] = useState("");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<number>();
  const [review, setReview] = useState<Review>();
  const [version, setVersion] = useState(0);
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [problem, setProblem] = useState("");
  const [scanProblem, setScanProblem] = useState("");
  const [notice, setNotice] = useState("");
  const [showChecks, setShowChecks] = useState(false);
  const mounted = useRef(false);
  const loadedVersion = useRef<number | null>(null);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    if (refreshing) return;
    let pending: AbortController | undefined;
    async function refresh() {
      if (pending || document.hidden) return;
      const controller = new AbortController();
      pending = controller;
      try {
        const result = await adminApi(path + "/summary", { signal: controller.signal, headers: passive });
        if (!controller.signal.aborted) {
          if (typeof result.pending !== "number") throw new Error("风险排查未返回有效状态");
          setSummary(result as unknown as Summary); setUnavailable(false);
        }
      } catch {
        if (!controller.signal.aborted) setUnavailable(true);
      } finally { pending = undefined; }
    }
    void refresh();
    const interval = window.setInterval(refresh, 10_000);
    document.addEventListener("visibilitychange", refresh);
    return () => { pending?.abort(); window.clearInterval(interval); document.removeEventListener("visibilitychange", refresh); };
  }, [adminApi, refreshing, version]);

  const paused = expanded !== undefined;
  useEffect(() => {
    if (!active || refreshing) {
      loadedVersion.current = null;
      return;
    }
    // Expanding a row cancels in-flight polls. Preserve the evidence being
    // reviewed until the operator refreshes, changes filters or returns.
    if (paused && loadedVersion.current === version) return;
    const query = new URLSearchParams({ status, offset: String(offset), limit: String(pageSize) });
    if (rule) query.set("rule", rule);
    if (search.trim()) query.set("search", search.trim().replace(/^#(?=\d+$)/, ""));
    let pending: AbortController | undefined;
    async function load(poll = false) {
      if (pending || (poll && document.hidden)) return;
      const controller = new AbortController();
      pending = controller;
      try {
        const response = await adminApi(path + "?" + query, { signal: controller.signal, headers: passive });
        if (controller.signal.aborted) return;
        if (!Array.isArray(response.items)) throw new Error("告警列表未能正常加载");
        const count = Number(response.total);
        if (offset && offset >= count) {
          setOffset(Math.max(0, offset - pageSize)); setExpanded(undefined);
          return;
        }
        const rows: Incident[] = response.items;
        loadedVersion.current = version;
        setExpanded((id) => rows.some((item) => item.id === id) ? id : undefined);
        setItems(rows); setTotal(count); setProblem("");
      } catch (error) {
        if (!controller.signal.aborted) {
          setProblem(error instanceof Error ? error.message : "告警列表加载失败");
          setItems([]); setTotal(0); setExpanded(undefined);
        }
      } finally {
        pending = undefined;
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    const first = window.setTimeout(() => void load(), search ? 260 : 0);
    const interval = paused ? undefined : window.setInterval(() => void load(true), 10_000);
    return () => { pending?.abort(); window.clearTimeout(first); window.clearInterval(interval); };
  }, [active, adminApi, offset, paused, refreshing, rule, search, status, version]);

  const filtered = Boolean(rule || search);
  const refresh = () => setVersion((current) => current + 1);
  const reset = (page = 0) => {
    setOffset(page); setExpanded(undefined); setItems([]); setLoading(true); setNotice(""); setProblem("");
  };

  async function scan() {
    if (scanning) return;
    setScanning(true); setNotice(""); setScanProblem("");
    try {
      const result = await adminApi(path + "/scan", { method: "POST" });
      if (mounted.current) {
        setNotice(`本次排查覆盖 ${result.scannedKeys} 把 Key，新增 ${result.opened} 条告警。`);
        refresh();
      }
    } catch (error) {
      if (mounted.current) setScanProblem(error instanceof Error ? error.message : "排查未完成，请稍后再试。");
    } finally { if (mounted.current) setScanning(false); }
  }

  if (!active) {
    if (!unavailable && !summary?.degraded && !summary?.pending) return null;
    return <div className="riskNotice" role="status">
      <ShieldAlert size={22} />
      <span>{unavailable ? "无法获取风险排查状态" : summary?.degraded ? "风险排查或通知需要检查" :
        `${summary?.pending} 条密钥告警待核查${summary?.high ? "，其中 " + summary.high + " 条高优先级" : ""}`}</span>
      <button type="button" className="consoleDrillLink" onClick={onOpen}>查看风险告警<ArrowRight size={18} /></button>
    </div>;
  }

  const interval = summary?.intervalSeconds;
  const checks = summary?.checksLastDay;
  const frequency = interval && (interval % 60 ? interval + " 秒" : interval / 60 + " 分钟");
  return <section className="content consolePage riskCenter">
    <ConsolePageHeading title="密钥使用监测"
      description="异常出口和相似请求仅提醒管理员。展开告警可核对触发依据、限流和授信状态。"
      actions={<button type="button" className="consoleButton consoleButtonPrimary" disabled={scanning}
        onClick={() => void scan()}><RefreshCw className={scanning ? "spin" : ""} size={18} />{scanning ? "排查中…" : "立即排查"}</button>} />
    <ConsoleMetrics items={[
      { label: "待核查", icon: <ShieldAlert size={20} />, value: summary?.pending ?? "—", note: "按规则合并重复告警" },
      { label: "高优先级", icon: <Activity size={20} />, value: summary?.high ?? "—", note: "含异常出口与相似请求" },
      { label: "近 24 小时活跃 Key", icon: <KeyRound size={20} />, value: summary?.scannedKeys ?? "—",
        note: "含访问被拒的 Key" },
      { label: "上次巡检", icon: <Clock3 size={20} />, value: summary?.lastScanAt ? localTime(summary.lastScanAt, true) : "—",
        note: frequency ? `每 ${frequency} 复查近 24 小时` : "等待巡检结果" },
    ]} />
    <div className="riskMonitor" role="status">
      {unavailable || summary?.degraded ? <ShieldAlert size={20} /> : <ShieldCheck size={20} />}
      {unavailable ? <>排查状态暂不可用<button className="consoleDrillLink" type="button" onClick={refresh}>重新读取</button></> :
        summary ? <>
          <span>{summary.degraded ? "监测或通知异常，请检查服务日志" : summary.catchingUp ? "正在处理新请求" : "后台监测运行中"}</span>
          <span>{summary.webhook ? `Webhook 已启用 · ${summary.queued} 条待发送` : "仅站内告警 · 未配置 Webhook"}</span>
          {summary.logGaps > 0 && <b>本次启动后有 {summary.logGaps} 条日志写入失败</b>}
          {summary.geography && !summary.geography.version && <b>地区库不可用，暂时无法识别异常 IP 地区</b>}
          {!!summary.geography?.failures && <b>有 {summary.geography.failures} 次 IP 地区查询异常</b>}
          {summary.geography?.version && summary.geography.total > 0 && summary.geography.identified === 0 &&
            <b>尚未识别出公网出口地区，如有公网流量请核对网关转发的 IP</b>}
          {!!summary.similarity?.failures && <b>本次启动后有 {summary.similarity.failures} 次相似度检测异常</b>}
          {!!summary.similarity?.evictions && <b>相似度缓存已提前移除 {summary.similarity.evictions} 条记录，可能漏报</b>}
          {(summary.lagSeconds ?? 0) > 60 && <b>最早的待处理日志已等待 {summary.lagSeconds} 秒</b>}
          {summary.failedDeliveries > 0 && <button className="consoleDrillLink" type="button" onClick={() => {
            reset(); setRule(""); setSearch(""); setStatus("failed"); refresh();
          }}>{summary.failedDeliveries} 条通知失败<ArrowRight size={16} /></button>}
        </> : "正在读取排查状态…"}
      {summary?.history && <button className="consoleDrillLink riskHistoryToggle" type="button" aria-expanded={showChecks}
        onClick={() => setShowChecks(!showChecks)}>{showChecks ? "收起巡检记录" : "巡检记录"}<ChevronDown size={18} /></button>}
    </div>
    {showChecks && <div className="riskHistory">
      {summary?.geography && <p>正常出口地区为 {summary.geography.normalCountries.map(region).join("、")}。其他已识别的公网出口首次出现就会提醒。</p>}
      {summary?.geography && summary.geography.total > 0 && <p>本次启动或恢复以来，共检查 {summary.geography.total.toLocaleString()} 条请求，已识别其中 {summary.geography.identified.toLocaleString()} 条的出口地区。内网、保留地址和未知地区不会触发地区告警。</p>}
      {summary?.similarity && <p>同一项目内按客户和生成类型比对，{summary.similarity.minutes} 分钟内达到 {summary.similarity.minSamples} 次、相似度至少 {summary.similarity.minPercent}% 时提醒。向量仅在本机内存中保留，重启后重新累计。</p>}
      <h3>最近 8 次排查记录</h3>
      {checks && <p>近 24 小时完成 {checks.scheduled} 次自动巡检、{checks.manual} 次手动排查，记录 {checks.failures} 次故障。
        {checks.lastFailureAt && <b>最近一次故障 {localTime(checks.lastFailureAt)}</b>}</p>}
      <p>实时检测仅在故障时记录。日志缺口为本次启动后的累计值。</p>
      {!summary?.history?.length && <p>尚无巡检记录</p>}
      {summary?.history?.map((entry, index) => <div className="riskHistoryLine" key={index}>
        <b>{localTime(entry.checkedAt)}</b>
        <span>{({ scheduled: "自动巡检", manual: "手动排查", live: "实时检测" })[entry.mode]} · {entry.success ? "完成" : "失败"}</span>
        <span>{entry.success ? `覆盖 ${entry.scannedKeys} 把 Key · 新增 ${entry.opened} 条告警` : "请检查后台服务和数据库"}</span>
        <span>日志缺口 {entry.logGaps} 条</span>
      </div>)}
    </div>}
    {notice && <p className="riskMessage" role="status">{notice}</p>}
    {scanProblem && <p className="riskMessage" role="alert">{scanProblem}</p>}
    <section className="consoleDataSurface riskCases" aria-label="告警记录">
      <div className="riskToolbar">
        <div className="riskTabs" role="group" aria-label="告警状态">
          {Object.entries({ open: "待核查", closed: "已处理", all: "全部", ...(status === "failed" ? { failed: "通知失败" } : {}) })
            .map(([id, label]) => <button type="button" key={id} aria-pressed={status === id}
              onClick={() => { if (id !== status) { reset(); setStatus(id); } }}>{label}</button>)}
        </div>
        <label className="riskSearch"><Search size={18} /><input aria-label="搜索告警" type="search" maxLength={128}
          autoComplete="off" placeholder="告警号、客户、项目或 Key 名称" value={search}
          onChange={(event) => { reset(); setSearch(event.target.value); }} /></label>
        <select aria-label="告警类型" value={rule} onChange={(event) => { reset(); setRule(event.target.value); }}>
          <option value="">全部类型</option>
          {Object.entries(rules).map(([id, { name }]) => <option value={id} key={id}>{name}</option>)}
        </select>
      </div>
      {problem ? <div className="riskMessage" role="alert">{problem} <button type="button" className="consoleDrillLink" onClick={refresh}>重试</button></div>
        : loading ? <ConsoleLoadingState label="正在读取告警…" />
        : !items.length ? <ConsoleEmptyState title={filtered ? "没有符合条件的告警" : status === "open" ? "没有待核查的告警" : "当前没有记录"}
          description={filtered ? "可清除筛选或切换告警状态。" : "新事件将在后台检测后显示。"}
          action={filtered && <button type="button" className="consoleButton consoleButtonQuiet"
            onClick={() => { reset(); setSearch(""); setRule(""); }}>清除筛选</button>} />
        : <>
          {items.map((item) => {
            const { name, Icon } = rules[item.rule];
            const selected = expanded === item.id;
            return <article key={item.id} className={"riskRecord" + (selected ? " is-selected" : "")}>
              <button type="button" className="riskRow" aria-expanded={selected}
                aria-label={`${selected ? "收起" : "查看"}告警 #${item.id}，${name}，${item.keyName}`}
                aria-controls={selected ? `incident-${item.id}` : undefined}
                onClick={() => setExpanded(selected ? undefined : item.id)}>
                <span className="riskType"><Icon size={24} /><span>
                  <b>{name} {item.evidence.windowMinutes > 0 && <span>· {item.rule === "credit_daily" ? "今日" : item.evidence.windowMinutes === 1440 ? "24 小时" : item.evidence.windowMinutes + " 分钟"}</span>}</b>
                  <span>{headline(item)}</span>
                </span></span>
                <span className="riskOwner">
                  <b>{item.keyName} · {item.projectName}</b>
                  <span>{item.subject.startsWith("key:") ? item.keyPrefix : subject(item.subject)}</span>
                </span>
                <span className="riskWhen"><b>#{item.id} · {item.status === "open" && item.limitedAt ? "已限流" : item.status === "open" && item.severity === "high" ? "高优先级" : statuses[item.status]}</b>
                  <span>{localTime(item.updatedAt)}</span>
                </span>
                <ChevronDown className="riskArrow" size={22} />
              </button>
              {selected && <Detail item={item} onAccess={onAccess} onLogs={onLogs} onCredit={onCredit} webhook={Boolean(summary?.webhook)}
                onDecide={(action) => setReview({ item, action })} />}
            </article>;
          })}
          <footer className="riskPager">
            <span>{paused ? "核查中，列表暂停自动刷新" : "每 10 秒刷新"} · 共 {total} 条</span>
            <button type="button" className="consoleIconButton" aria-label="上一页" disabled={!offset}
              onClick={() => reset(Math.max(0, offset - pageSize))}><ChevronLeft size={19} /></button>
            {offset / pageSize + 1} / {Math.ceil(total / pageSize)}
            <button type="button" className="consoleIconButton" aria-label="下一页" disabled={offset + pageSize >= total}
              onClick={() => reset(offset + pageSize)}><ChevronRight size={19} /></button>
          </footer>
        </>}
    </section>
    <small>IP 地区库 {summary?.geography?.version ?? ""} · <a href="https://db-ip.com/" target="_blank" rel="noopener noreferrer">IP Geolocation by DB-IP</a></small>
    {review && <DecisionDialog adminApi={adminApi} review={review} onCancel={() => setReview(undefined)}
      onDone={() => {
        setReview(undefined); setExpanded(undefined); refresh();
        setNotice(`告警 #${review.item.id} 已${review.action === "retry" ? "重新排队发送" : review.action === "suspend" ? "停用对应 Key" : "完成复核"}。`);
        if (review.action === "suspend") void onChanged();
      }} />}
  </section>;
}
