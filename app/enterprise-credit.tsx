"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, ChevronLeft, ChevronRight, Plus, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { AdminApiError, type AdminApi } from "./admin-api";
import { ConsoleEmptyState, ConsoleLoadingState, ConsolePageHeading } from "./console-ui";
import "./onboarding.css";
import "./enterprise-credit.css";

const endpoint = "/api/internal/billing/credits";
const units = {
  image: "元 / 输出图片", video_second: "元 / 视频秒", audio_second: "元 / 音频秒", characters: "元 / 字符",
  tokens: "元 / 百万输入、输出 Token", input_tokens: "元 / 百万输入 Token",
  output_tokens: "元 / 百万输出 Token", request: "元 / 成功请求",
};
const labels = { all: "全部", review: "待核对", reserved: "在途", unpaid: "未回款", paid: "已回款", released: "已释放" };
const reasons: Record<string, string> = {
  usage_unknown: "缺少真实用量", outcome_unknown: "结果未知", interrupted: "服务中断",
  no_charge: "已确认未扣费", confirm_cost: "人工核实成本", external_payment: "已登记线下回款", overrun: "超出预占",
};

type Unit = keyof typeof units;
type Rule = { model: string; unit: Unit; reserveYuan: string; unitPriceYuan: string; inputPriceYuan?: string };
type Model = { model: string; units: Unit[]; automatic: boolean };
type Scope = { projectName: string; customerRef: string | null };
type Project = { name: string; displayName: string; monthly: boolean; models: Model[];
  keyGroups: { customerRef: string | null; count: number }[] };
type Policy = {
  name: string; enabled: boolean; limitYuan: string; openingYuan: string; dailyPlanYuan: string;
  peakTenMinutesYuan: string; throttle: boolean; costBps: number; scopes: Scope[]; rules: Rule[]; revision: number;
};
type Account = Policy & {
  id: string; unpaidYuan: string; reservedYuan: string; usedYuan: string; availableYuan: string;
  todayYuan: string; lastTenMinutesYuan: string; reviewCount: number;
};
type Entry = { requestId: string; model: string; keyPrefix: string; projectName: string; createdAt: number;
  state: Exclude<keyof typeof labels, "all">; reason: string | null; reserveYuan: string;
  costYuan: string | null; statementId: string | null; canRegisterPayment: boolean };
type Overview = { projects: Project[]; accounts: Account[]; webhook: boolean };
type History = { account: Account; items: Entry[]; total: number };
type Day = { date: string; requests: number; costYuan: string; pendingYuan: string; peakTenMinutesYuan: string };
const format = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 6 });
const money = (value: string | number) => "¥" + format.format(Number(value));
const micros = (value: string) => Math.round(Number(value) * 1_000_000);
const normalize = (value: string) => value.includes(".") ? value.replace(/0+$/, "").replace(/\.$/, "") : value;
const moment = (epoch: number) => new Date(epoch * 1000).toLocaleString("zh-CN", {
  dateStyle: "short", timeStyle: "medium", timeZone: "Asia/Shanghai", hour12: false,
});

function problem(error: unknown) {
  if (error instanceof AdminApiError && error.status === 403) return "仅普通管理员可管理企业授信。";
  return error instanceof Error ? error.message : "请求未完成，请刷新后核对。";
}

function modelsFor(scopes: Scope[], projects: Project[]) {
  const selected = new Set(scopes.map((scope) => scope.projectName));
  const models = new Map<string, Model>();
  for (const project of projects) {
    if (!selected.has(project.name)) continue;
    for (const model of project.models) {
      const current = models.get(model.model);
      models.set(model.model, { ...model, automatic: model.automatic && current?.automatic !== false });
    }
  }
  return [...models.values()];
}

function Coverage({ overview }: { overview: Overview }) {
  const enabled = overview.accounts.filter((account) => account.enabled).flatMap((account) => account.scopes);
  const uncovered = overview.projects.filter((p) => p.monthly).flatMap((p) => p.keyGroups
    .filter((group) => !enabled.some((s) => s.projectName === p.name && (!s.customerRef || s.customerRef === group.customerRef)))
    .map((group) => ({ ...group, project: p.name })));
  const total = uncovered.reduce((sum, group) => sum + group.count, 0);
  if (!total) return null;
  return <details className="obWarning creditCoverage">
    <summary>有 {total} 把活跃的月结 Key 未纳入授信保护</summary>
    <p>请核对以下项目和客户编号。共享项目中未登记编号的 Key 可在访问设置中补登。</p>
    <ul>{uncovered.map((group) => <li key={group.project + "/" + group.customerRef}>
      {group.project} · {group.customerRef || "未登记客户编号"} · {group.count} 把
    </li>)}</ul>
  </details>;
}

function Summary({ account }: { account: Account }) {
  const used = Number(account.usedYuan);
  const limit = Number(account.limitYuan);
  const share = limit ? used / limit : 1;
  const nearLimit = micros(account.usedYuan) * 5 >= micros(account.limitYuan) * 4;
  const peak = micros(account.lastTenMinutesYuan) >= micros(account.peakTenMinutesYuan) * 3;
  const daily = micros(account.todayYuan) * 10 >= micros(account.dailyPlanYuan) * 13;
  const status = !account.enabled ? "未启用" : used >= limit ? "额度已用尽" : peak ? "短时高峰"
    : nearLimit ? "接近上限" : daily ? "超出日计划" : "已启用";
  return <div className="creditSummary">
    <div className="obRow">
      <h3>{account.name} <span className="obStatus" data-stage={!account.enabled ? "cancelled" : status === "已启用" ? "complete" : "alert"}>{status}</span></h3>
      <span>可用 <strong>{money(account.availableYuan)}</strong></span>
    </div>
    <div className="creditBar" aria-hidden="true" data-warn={nearLimit}>
      <span style={{ width: Math.min(100, share * 100) + "%" }} />
    </div>
    <div className="obRow creditUsed"><span>已占用 {money(used)} / {money(limit)}</span>
      {used > limit && <strong>超出 {money(used - limit)}</strong>}
      {account.reviewCount > 0 && <strong>{account.reviewCount} 笔待核对</strong>}
    </div>
    <dl className="creditAmounts">
      <div><dt>期初占用</dt><dd>{money(account.openingYuan)}</dd></div>
      <div><dt>未回款成本</dt><dd>{money(account.unpaidYuan)}</dd></div>
      <div><dt>预占含待核对</dt><dd>{money(account.reservedYuan)}</dd></div>
      <div><dt>今日提交</dt><dd>{money(account.todayYuan)}</dd></div>
      <div><dt>近 10 分钟</dt><dd>{money(account.lastTenMinutesYuan)}</dd></div>
    </dl>
  </div>;
}

function Amount({ label, value, change, allowZero = false }: {
  label: string; value: string; change: (amount: string) => void; allowZero?: boolean;
}) {
  return <label>{label}<input type="number" min={allowZero ? 0 : 0.000001} max={100000000}
    step="0.000001" required inputMode="decimal" value={value} onChange={(e) => change(e.target.value)} /></label>;
}

function Rates({ models, rules, change }: { models: Model[]; rules: Rule[]; change: (rules: Rule[]) => void }) {
  const [selected, setSelected] = useState("");
  const available = models.filter((m) => !rules.some((r) => r.model === m.model));
  const option = available.find((m) => m.model === selected) || available[0];
  const missing = available.filter((m) => !m.automatic);
  const automatic = available.filter((m) => m.automatic);
  function edit(rule: Rule, update: Partial<Rule>) {
    change(rules.map((r) => r.model === rule.model ? { ...rule, ...update } : r));
  }
  return <>
    {automatic.length > 0 && <p className="obHint">使用方舟参考价 · {automatic.map((m) => m.model).join("、")}</p>}
    {missing.length > 0 && <p className="obWarning">以下模型缺少采购价，开启后会拒绝新调用。{missing.map((m) => m.model).join("、")}</p>}
    {rules.map((rule) => {
      const supported = models.find((m) => m.model === rule.model)?.units ?? [rule.unit];
      return <div key={rule.model} className="creditRule">
        <div className="obRow"><b>{rule.model}</b><button type="button" className="secondary"
          onClick={() => change(rules.filter((r) => r.model !== rule.model))} aria-label={"移除采购价 " + rule.model}>移除</button></div>
        <div className="obGrid">
          <label>计价单位<select value={rule.unit} onChange={(e) => edit(rule, { unit: e.target.value as Unit,
            unitPriceYuan: "", inputPriceYuan: undefined })}>
            {supported.map((u) => <option key={u} value={u}>{units[u]}</option>)}</select></label>
          <Amount label="单次预占（元）" value={rule.reserveYuan} change={(reserveYuan) => edit(rule, { reserveYuan })} />
          {rule.unit === "tokens" && <Amount label="每百万输入 Token（元）" value={rule.inputPriceYuan ?? ""} allowZero
            change={(inputPriceYuan) => edit(rule, { inputPriceYuan })} />}
          <Amount label={rule.unit === "tokens" ? "每百万输出 Token（元）" : "采购单价（元）"}
            value={rule.unitPriceYuan} change={(unitPriceYuan) => edit(rule, { unitPriceYuan })} />
        </div>
      </div>;
    })}
    {option && <div className="obSearch">
      <select aria-label="选择模型采购价" value={option.model} onChange={(event) => setSelected(event.target.value)}>
        {available.map((m) => <option key={m.model} value={m.model}>{m.model} · {m.automatic ? "覆盖参考价" : "未设置"}</option>)}
      </select>
      <button type="button" className="secondary" onClick={() => change([...rules, {
        model: option.model, unit: option.units[0], unitPriceYuan: "", reserveYuan: "",
      }])}><Plus size={16} />添加采购价</button>
    </div>}
    <p className="obHint">请按最贵渠道的整次请求成本填写预占。按张或视频秒计价时，如果根据图片数量上限或视频时长算出的金额更高，系统会按较高金额预占。实际成本超出预占时会全额记入并告警。</p>
  </>;
}

function Editor({ account, data, adminApi, close }: {
  account?: Account; data: Overview; adminApi: AdminApi; close: (notice?: string) => void;
}) {
  const [enabled, setEnabled] = useState(account?.enabled ?? false);
  const [scopes, setScopes] = useState<Scope[]>(account?.scopes ?? []);
  const [throttle, setThrottle] = useState(account?.throttle ?? false);
  const [rules, setRules] = useState(account?.rules ?? []);
  const [limit, setLimit] = useState(normalize(account?.limitYuan ?? "5000"));
  const [opening, setOpening] = useState(normalize(account?.openingYuan ?? "0"));
  const [daily, setDaily] = useState(normalize(account?.dailyPlanYuan ?? "557"));
  const [peak, setPeak] = useState(normalize(account?.peakTenMinutesYuan ?? "50"));
  const [productionDays, setProductionDays] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const projects = data.projects;
  const staleScope = scopes.some((scope) => scope.projectName && !projects.some((p) => p.name === scope.projectName));
  const available = micros(limit) - micros(opening) - micros(account?.unpaidYuan ?? "0") - micros(account?.reservedYuan ?? "0");
  const days = micros(daily) > 0 ? Math.floor(Math.max(available, 0) / micros(daily)) : 0;
  const planned = Number(productionDays) * micros(daily);
  const shortage = (planned - available) / 1_000_000;
  function setScope(index: number, next: Scope) {
    setScopes(scopes.map((scope, i) => i === index ? next : scope));
  }
  const models = modelsFor(scopes, projects);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || staleScope) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    const policy: Policy = {
      name: String(values.get("accountName")).trim(), enabled, scopes, revision: account?.revision ?? 0,
      limitYuan: limit, openingYuan: opening, dailyPlanYuan: daily, peakTenMinutesYuan: peak,
      costBps: Math.round(Number(values.get("percent")) * 100), throttle, rules,
    };
    const field = form.elements.namedItem("currentPassword") as HTMLInputElement;
    field.value = "";
    setBusy(true);
    setError("");
    try {
      const result = await adminApi(account ? endpoint + "/" + account.id : endpoint, {
        method: account ? "PUT" : "POST", body: JSON.stringify({ ...policy, currentPassword: values.get("currentPassword") }),
      });
      if (!result.id) throw new Error("无法确认结果，请刷新核对。");
      close(enabled ? "已启用授信保护。新请求按当前设置预占，历史预占保持原价。" : "设置已保存，当前未启用拦截。");
    } catch (caught) {
      setError(problem(caught));
    } finally {
      setBusy(false);
    }
  }
  return <form autoComplete="off" className="obCard" onSubmit={(e) => void save(e)}>
    <fieldset disabled={busy}>
      <section className="obBlock">
        <div className="obRow"><h3>企业与计入范围</h3>
          <label className="creditCheck"><input type="checkbox" checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)} />启用授信保护</label>
        </div>
        <div className="obGrid"><label>账户名称<input name="accountName" placeholder="企业名称或内部代号" maxLength={80} required defaultValue={account?.name} /></label>
          <p className="obHint">整项目仅覆盖当前和以后签发的企业 Key。多个企业共用项目时，请选择对应的客户编号。</p></div>
        {staleScope && <p role="alert" className="obWarning">已有项目不再符合企业授信条件，请移除或更换该项目。原有账目会保留。</p>}
        {scopes.map((scope, index) => {
          const project = projects.find((p) => p.name === scope.projectName);
          const refs = project?.keyGroups.filter((g) => g.customerRef) ?? [];
          return <div className="creditScope" key={index}>
            <select aria-label={"项目 " + (index + 1)} required value={scope.projectName} onChange={(e) =>
              setScope(index, { projectName: e.target.value, customerRef: null })}>
              <option value="">选择项目</option>
              {scope.projectName && !project && <option disabled value={scope.projectName}>{scope.projectName} · 不可授信</option>}
              {projects.map((p) => <option key={p.name} value={p.name}>{p.displayName} / {p.name}</option>)}
            </select>
            <select aria-label={"客户范围 " + (index + 1)} value={scope.customerRef ?? ""} disabled={!project}
              onChange={(e) => setScope(index, { ...scope, customerRef: e.target.value || null })}>
              <option value="">整项目 · {project?.keyGroups.reduce((sum, g) => sum + g.count, 0) ?? 0} 把有效 Key</option>
              {refs.map((r) => <option value={r.customerRef!} key={r.customerRef}>{r.customerRef} · {r.count} 把有效 Key</option>)}
              {scope.customerRef && !refs.some((r) => r.customerRef === scope.customerRef) &&
                <option value={scope.customerRef}>{scope.customerRef} · 暂无有效 Key</option>}
            </select>
            <button type="button" className="secondary" aria-label={"移除范围 " + (index + 1)}
              onClick={() => setScopes(scopes.filter((_, i) => i !== index))}><Trash2 size={16} /></button>
          </div>;
        })}
        <div className="obRow"><button type="button" className="secondary" disabled={!projects.length || scopes.length >= 200}
          onClick={() => setScopes([...scopes, { projectName: "", customerRef: null }])}><Plus size={16} />添加项目</button>
          {!projects.length && <small>暂无可选的企业项目</small>}</div>
        {scopes.some((s) => projects.some((p) => s.projectName === p.name && !p.monthly)) &&
          <p className="obWarning">所选项目中有未开启月结的项目。仍会预占成本，收到款项后需在明细中登记线下回款。</p>}
        {account?.enabled && !enabled && <p className="obWarning">关闭保护后，新请求将不再预占或拦截。已记录的占用会保留。</p>}
      </section>
      <section className="obBlock">
        <h3>垫付上限与预警</h3>
        <div className="obGrid">
          <Amount label="授信上限（元）" value={limit} change={setLimit} allowZero />
          <Amount label="启用前仍需垫付（元）" value={opening} change={setOpening} allowZero />
          <Amount label="正常日成本（元）" value={daily} change={setDaily} />
          <Amount label="正常 10 分钟峰值（元）" value={peak} change={setPeak} />
        </div>
        <p className="obHint">首次启用前请核对旧账和在途任务，填入尚未覆盖的成本。这部分占用需在回款后手动调减。上限填 0 可暂停新增调用。</p>
        <div className="creditPreview" aria-live="polite">
          <b>预计可用 {money(Math.max(available, 0) / 1_000_000)} · 按日计划可覆盖 {days} 个生产日</b>
          <div className="obGrid">
            <label>距下一次回款的生产日（仅试算）<input type="number" min="0" step="1"
              placeholder="含出账后等待回款的生产日" value={productionDays}
              onChange={(event) => setProductionDays(event.target.value)} /></label>
            {Number.isSafeInteger(Number(productionDays)) && Number(productionDays) > 0
              ? <p className="obHint">预计新增成本 {money(planned / 1_000_000)}。
                {shortage > 0 ? <>扣除已有占用后还差 <b>{money(shortage)}</b>，可与客户商定提前回款或缩小批次。</>
                  : <>按当前计划，回款前还剩 {money(Math.max(-shortage, 0))}。</>}</p>
              : <p className="obHint">按合同到账日估算。试算不会改变授信上限，请为同时生成的任务预留空间。</p>}
          </div>
          <span>占用达到 {money(Math.ceil(micros(limit) * 4 / 5) / 1_000_000)}、当日达到 {money(Math.ceil(micros(daily) * 13 / 10) / 1_000_000)} 或近 10 分钟达到 {money(Number(peak) * 3)} 时提醒。</span>
          <label className="creditCheck"><input type="checkbox" checked={throttle}
            onChange={(e) => setThrottle(e.target.checked)} />近 10 分钟超过三倍峰值时，暂拒新增请求</label>
        </div>
        {!account && <small>初始金额为试算示例，保存前请替换为客户实际计划。正常批量生产可只提醒，授信上限始终独立生效。</small>}
      </section>
      <section className="obBlock">
        <h3>采购成本</h3>
        <div className="obGrid">
          <label>方舟参考价采购比例（%）<input name="percent" type="number" min="0.01" max="100" step="0.01"
            defaultValue={(account?.costBps ?? 10000) / 100} required /></label>
          <p className="obHint">仅用于国内方舟 Seedance、Seedream 的自动估算。按采购合同填写，例如九折填 90。不会调整客户销售价。</p>
        </div>
        <Rates models={models} rules={rules} change={setRules} />
      </section>
      <footer className="obBlock">
        <div className="obGrid"><label>当前管理员密码<input type="password" autoComplete="current-password"
          name="currentPassword" maxLength={256} required /></label>
          <p className="obHint">保存后立即用于新请求。范围变更不会转移或清空已占用金额。</p></div>
        {error && <p className="obWarning" role="alert">{error}</p>}
        <div className="obActions">
          <button type="button" className="secondary" onClick={() => close()}>取消</button>
          <button className="primary" type="submit" disabled={busy || staleScope || (enabled && scopes.length === 0)}>
            {busy ? "正在保存…" : enabled ? "保存并启用保护" : "保存为未启用"}
          </button>
        </div>
      </footer>
    </fieldset>
  </form>;
}

function Decision({ entry, onDone, adminApi, accountId }: {
  entry: Entry; onDone: (notice?: string) => void; adminApi: AdminApi; accountId: string;
}) {
  const receipt = entry.canRegisterPayment;
  const [action, setAction] = useState(receipt ? "external_payment" : "");
  const [amount, setAmount] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function decide(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !action) return;
    setBusy(true);
    setError("");
    const field = event.currentTarget.elements.namedItem("currentPassword") as HTMLInputElement;
    const currentPassword = field.value;
    field.value = "";
    try {
      const result = await adminApi(endpoint + "/" + accountId + "/entries/" + encodeURIComponent(entry.requestId) + "/resolve", {
        method: "POST", body: JSON.stringify({ action, currentPassword,
          ...(action === "confirm_cost" && { costYuan: amount }) }),
      });
      if (!result.state) throw new Error("未能确认处理结果，请先刷新核对。");
      onDone(result.state === "unpaid" ? "已登记采购成本，回款前继续占用额度。" : "已释放本笔占用。");
    } catch (caught) {
      setError(problem(caught));
    } finally {
      setBusy(false);
    }
  }
  return <form className="creditDecision" onSubmit={(e) => void decide(e)} autoComplete="off">
    <fieldset disabled={busy}>
      <p>{receipt ? "仅在已确认收到本笔对应的客户款项后登记。此操作释放相应授信，不会修改月度账单。"
        : "请先核对供应商账单。结果仍不明确时请保留预占。此操作只影响授信，不会改动客户用量或账单。"}</p>
      <div className="obGrid">
        {!receipt && <label>核对结果<select required value={action} onChange={(e) => setAction(e.target.value)}>
          <option value="">选择核对结果</option><option value="confirm_cost">供应商已扣费</option>
          <option value="no_charge">已确认未扣费，释放预占</option></select></label>}
        {action === "confirm_cost" && <Amount label="已核实采购成本（元）" value={amount} change={setAmount} />}
        <label>当前管理员密码<input type="password" required name="currentPassword" maxLength={256} autoComplete="current-password" /></label>
      </div>
      {error && <p role="alert" className="obWarning">{error}</p>}
      <div className="obActions">
        <button type="button" className="secondary" onClick={() => onDone()}>取消</button>
        <button type="submit" className="primary" disabled={!action || busy}>
          {busy ? "正在登记…" : receipt ? "确认已回款" : "确认核对结果"}
        </button>
      </div>
    </fieldset>
  </form>;
}

const pageSize = 20;

function DailyCosts({ id, adminApi }: { id: string; adminApi: AdminApi }) {
  const [open, setOpen] = useState(false);
  const [days, setDays] = useState<Day[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    void adminApi(endpoint + "/" + encodeURIComponent(id) + "/days", { signal: controller.signal })
      .then((result) => {
        if (!Array.isArray(result.items)) throw new Error("无法读取每日成本。");
        if (!controller.signal.aborted) setDays(result.items as Day[]);
      }).catch((caught: unknown) => {
        if (!controller.signal.aborted) setError(problem(caught));
      });
    return () => controller.abort();
  }, [adminApi, id, open]);
  return <div className="creditDaily">
    <button className="secondary" type="button" aria-expanded={open}
      onClick={() => { setOpen(!open); setError(""); setDays(undefined); }}>
      {open ? "收起每日成本" : "查看近 14 天成本和峰值"}
    </button>
    {open && <>
      <p className="obHint">仅列出启用后有记录的日期，按提交时间统计，含已回款。峰值按每次提交向前滚动 10 分钟计算，包含在途和待核对的预占。核实异常批次后再调整计划。</p>
      {error && <p role="alert" className="obWarning">{error}</p>}
      {!error && !days && <ConsoleLoadingState label="正在计算每日成本…" />}
      {days?.length === 0 && <p>近 14 天暂无有效记录</p>}
      {!!days?.length && <div className="creditScroll" role="region" aria-label="每日采购成本">
        <table>
          <thead><tr><th>提交日期</th><th>请求数</th><th>已核算</th><th>仍预占</th><th>10 分钟峰值</th></tr></thead>
          <tbody>{days.map((day) => <tr key={day.date}><th scope="row">{day.date}</th><td data-title="请求数">{day.requests}</td>
            <td data-title="已核算">{money(day.costYuan)}</td><td data-title="仍预占">{money(day.pendingYuan)}</td>
            <td data-title="10 分钟峰值">{money(day.peakTenMinutesYuan)}</td>
          </tr>)}</tbody>
        </table>
      </div>}
    </>}
  </div>;
}

function Ledger({ id, adminApi, back, edit }: {
  id: string; adminApi: AdminApi; back: () => void; edit: (account: Account) => void;
}) {
  const [filter, setFilter] = useState("all");
  const [offset, setOffset] = useState(0);
  const [version, setVersion] = useState(0);
  const [data, setData] = useState<History>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [active, setActive] = useState<string>();
  function refresh(start = offset, message = "") {
    setData(undefined);
    setNotice(message);
    setOffset(start);
    setError("");
    setVersion((v) => v + 1);
  }
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ state: filter, offset: String(offset), limit: String(pageSize) });
    void adminApi(endpoint + "/" + encodeURIComponent(id) + "/entries?" + params, { signal: controller.signal })
      .then((result) => {
        if (!result.account || !Array.isArray(result.items)) throw new Error("无法读取授信明细。");
        if (!controller.signal.aborted) setData(result as unknown as History);
      }).catch((caught: unknown) => {
        if (!controller.signal.aborted) setError(problem(caught));
      });
    return () => controller.abort();
  }, [adminApi, id, filter, offset, version]);
  return <>
    <ConsolePageHeading title="授信明细" description="按提交时间查看采购成本。所有时间均为北京时间。"
      actions={<>
        <button type="button" className="secondary" disabled={!!active} onClick={back}><ArrowLeft size={16} />全部账户</button>
        <button type="button" className="secondary" disabled={!!active || (!data && !error)} onClick={() => refresh()}><RefreshCw size={16} />刷新</button>
        {data && <button type="button" className="primary" disabled={!!active} onClick={() => edit(data.account)}>编辑授信</button>}
      </>} />
    {notice && <p role="status" className="obSuccess">{notice}</p>}
    {error && <p role="alert" className="obWarning">{error}</p>}
    {!error && !data && <ConsoleLoadingState label="正在核对账户…" />}
    {data && <section className="obCard">
      <div className="obBlock"><Summary account={data.account} /><DailyCosts id={id} adminApi={adminApi} /></div>
      <div className="obBlock">
        <div className="obRow">
          <div className="obFilters" role="group" aria-label="筛选占用状态">
            {Object.entries(labels).map(([value, label]) => <button disabled={!!active} key={value}
              aria-pressed={filter === value} onClick={() => { setFilter(value); refresh(0); }}>{label}</button>)}
          </div>
          <small>共 {data.total} 笔</small>
        </div>
        <p className="obHint">已纳入月结的成本在账单登记支付后自动释放。结果未知的请求需人工核对。</p>
      </div>
      {!data.items.length && <ConsoleEmptyState title="暂无匹配记录" description="可切换状态查看其他记录。" />}
      {data.items.map((entry) => <article className="obBlock creditEntry" key={entry.requestId}>
        <div className="obRow"><b>{entry.model}</b><span className="obStatus" data-stage={entry.state === "review" ? "alert" : ""}>{labels[entry.state]}</span></div>
        <div className="obRow">
          <small>{moment(entry.createdAt)} · {entry.projectName} · {entry.keyPrefix}</small>
          <span>预占 {money(entry.reserveYuan)} · 成本 {entry.costYuan == null ? "—" : money(entry.costYuan)}</span>
        </div>
        <div className="obRow">
          <code>{entry.requestId}</code>
          {entry.reason && <small>{reasons[entry.reason]}</small>}
          {entry.state === "unpaid" && !entry.canRegisterPayment && <small>{entry.statementId ? "月度账单待支付" : "等待账单归集"}</small>}
          {(entry.state === "review" || entry.canRegisterPayment) && active !== entry.requestId &&
            <button className="secondary" disabled={!!active} onClick={() => setActive(entry.requestId)}>
              {entry.canRegisterPayment ? "登记线下回款" : "核对成本"}</button>}
        </div>
        {active === entry.requestId && <Decision accountId={id} entry={entry} adminApi={adminApi}
          onDone={(message) => { setActive(undefined); if (message) refresh(0, message); }} />}
      </article>)}
      {(data.total > pageSize || offset > 0) && <div className="obBlock"><div className="obActions">
        <button className="secondary" aria-label="上一页" disabled={!!active || !offset}
          onClick={() => refresh(offset - pageSize)}><ChevronLeft size={16} /></button>
        第 {1 + offset / pageSize} 页
        <button className="secondary" aria-label="下一页" disabled={!!active || offset + pageSize >= data.total}
          onClick={() => refresh(offset + pageSize)}><ChevronRight size={16} /></button>
      </div></div>}
    </section>}
  </>;
}

export default function EnterpriseCreditPanel({ adminApi, initialId }: { adminApi: AdminApi; initialId?: string }) {
  const [data, setData] = useState<Overview>();
  const [ledger, setLedger] = useState(initialId);
  const [editing, setEditing] = useState<Account | "new">();
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void adminApi(endpoint, { signal: controller.signal }).then((result) => {
      if (!Array.isArray(result.accounts) || !Array.isArray(result.projects)) throw new Error("无法读取企业授信账户。");
      if (!controller.signal.aborted) setData(result as unknown as Overview);
    }).catch((caught: unknown) => {
      if (!controller.signal.aborted) setError(problem(caught));
    });
    return () => controller.abort();
  }, [adminApi, version]);
  function refresh(message = "") {
    setError("");
    setNotice(message);
    setData(undefined);
    setVersion((v) => v + 1);
  }
  const eligibleProjects = new Set(data?.projects.map((project) => project.name));
  const matches = data?.accounts.filter((account) =>
    [account.name, ...account.scopes.map((scope) => scope.projectName + " " + (scope.customerRef ?? ""))]
      .some((value) => value.toLowerCase().includes(filter.trim().toLowerCase())));
  return <div className="obCenter creditPanel">
    {editing && data ? <>
      <ConsolePageHeading title={editing === "new" ? "新增授信账户" : "编辑企业授信"}
        description="提交前检查未回款成本与在途预占。额度跨月保留，超额时仅拦截新的模型调用。" />
      <Editor account={editing === "new" ? undefined : editing} data={data} adminApi={adminApi}
        close={(message) => { setEditing(undefined); if (message) { setFilter(""); setLedger(undefined); refresh(message); } }} />
    </> : ledger && data ? <Ledger adminApi={adminApi} id={ledger} edit={setEditing}
      back={() => { setLedger(undefined); refresh(); }} /> : <>
      <ConsolePageHeading title="企业授信" description="授信仅适用于已启用账户范围内的企业 Key。个人 Key 使用个人钱包，余额不足时不能借用企业额度。"
        actions={<>
          <button className="iconButton" disabled={!data && !error} aria-label="刷新企业授信" onClick={() => refresh()}><RefreshCw size={16} /></button>
          <button className="primary" disabled={!data?.projects.length} onClick={() => setEditing("new")}><Plus size={16} />新增授信</button>
        </>} />
      {error && <p role="alert" className="obWarning">{error}</p>}
      {notice && <p role="status" className="obSuccess">{notice}</p>}
      {!data && !error && <ConsoleLoadingState label="正在读取企业授信…" />}
      {data && <>
        {!data.webhook && <p className="obWarning">未配置站外通知。告警可在「风险告警」中查看，授信拦截仍会执行。</p>}
        <Coverage overview={data} />
        <section className="obCard">
          <div className="obBlock">
            <div className="obRow"><h3><ShieldCheck size={19} />授信账户 · {data.accounts.length}</h3>
              <small>已启用 {data.accounts.filter((a) => a.enabled).length} 个</small></div>
            {!!data.accounts.length && <input type="search" aria-label="搜索授信账户" placeholder="搜索企业、项目或客户编号"
              value={filter} onChange={(e) => setFilter(e.target.value)} />}
          </div>
          {matches?.map((account) => {
            const missing = modelsFor(account.scopes, data.projects).filter((m) =>
              !m.automatic && !account.rules.some((rule) => rule.model === m.model));
            return <article key={account.id} className="obBlock">
              <Summary account={account} />
              <div className="obTags">{account.scopes.map((s) => <code key={s.projectName + "/" + s.customerRef}>
                {s.projectName} · {s.customerRef || "整项目"}{!eligibleProjects.has(s.projectName) && " · 不可授信"}</code>)}</div>
              {missing.length > 0 && <small>{missing.map((m) => m.model).join("、")} 未配置采购价，
                {account.enabled ? "当前会拦截新调用。" : "启用保护后会拦截。"}</small>}
              <div className="obActions">
                <button className="secondary" onClick={() => setEditing(account)}>编辑授信</button>
                <button className="primary" onClick={() => setLedger(account.id)}>查看明细</button>
              </div>
            </article>;
          })}
          {!matches?.length && <ConsoleEmptyState title={filter ? "没有匹配的账户" : "尚未设置授信"}
            description={filter ? "请调整搜索条件。" : data.projects.length
              ? "先添加一个账户，选择客户的项目范围，核实采购成本和回款周期后再启用。" : "请先创建企业项目。"} />}
        </section>
      </>}
    </>}
  </div>;
}
