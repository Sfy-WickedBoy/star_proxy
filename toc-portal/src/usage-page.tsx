import { CallBill } from "./call-bill";
import { useState } from "react";
import { AlertCircle, ArrowDownUp, BarChart3, ChevronDown, CircleDollarSign, LoaderCircle, Search, Wallet } from "./icons";

import { ProjectActivity, ProjectAside, ProjectOverview } from "./enterprise-workspace";
import type { Enterprise } from "./use-enterprise";
import type { CustomerApiKey, TocModel, WalletSnapshot } from "./api";
import { CopyableId } from "./copy-button";
import { modalityLabels } from "./model-catalog";
import { money, timeLabel } from "./portal-utils";
import { RequestCharts, type UsageStatistics } from "./usage-charts";
import { useCustomerData } from "./use-customer-data";

export type WalletResponse = {
  wallet: WalletSnapshot;
  ledger: Array<{
    id: string;
    entryType: string;
    amountYuan: string;
    availableDeltaYuan: string;
    reservedDeltaYuan: string;
    reason: string;
    createdAt: string;
  }>;
  reservations: Array<{
    id: string;
    apiKeyId: string;
    apiKeyName: string;
    model: string;
    operation: string;
    reservedYuan: string;
    actualYuan: string | null;
    status: string;
    reviewReason?: string | null;
    createdAt: string;
    updatedAt: string;
    settledAt: string | null;
  }>;
};
type UsageItem = {
  id: string;
  requestId: string;
  taskId: string | null;
  apiKeyId: string;
  apiKeyName: string;
  model: string;
  modality: string;
  status: string;
  usageStatus: "known" | "partial" | "unknown";
  usageUnit: string | null;
  usage: Record<string, number | string | null>;
  reservationStatus?: string | null;
  reservedYuan?: string | null;
  billedYuan?: string | null;
  createdAt: string;
};

const entryLabels: Record<string, string> = {
  grant: "免费额度发放",
  adjustment: "额度更正",
  reserve: "调用预占",
  release: "预占释放",
  charge: "真实用量扣款",
};

function usageValueLabel(item: UsageItem) {
  if (item.usageStatus === "unknown") return "真实用量未知";
  if (item.usageStatus === "partial") return "部分用量未知";
  if (item.usageUnit === "tokens") return `${item.usage.inputTokens ?? "—"} 输入 · ${item.usage.outputTokens ?? "—"} 输出 Token`;
  if (item.usageUnit === "images") return `${item.usage.generatedImages ?? "—"} 张图片`;
  if (item.usageUnit === "seconds") return `${item.usage.videoSeconds ?? item.usage.audioSeconds ?? "—"} 秒`;
  return "—";
}

function usageStatusLabel(status: string) {
  if (status === "succeeded") return "成功";
  if (status === "failed") return "失败";
  return status;
}

function UsageAside({ wallet, loading }: { wallet?: WalletResponse; loading: boolean }) {
  return (
    <aside className="usageAside">
      <section className="walletLedger">
        <div className="asideSectionHead"><h2>额度记录</h2></div>
        {wallet?.ledger.length ? <div className="historyList">
          {wallet.ledger.map((entry) => {
            const debit = entry.availableDeltaYuan.startsWith("-");
            return <article key={entry.id}>
              <span className={`historyDot ${debit ? "debit" : "credit"}`}><CircleDollarSign size={16} /></span>
              <div><b>{entryLabels[entry.entryType] ?? entry.entryType}</b>
                <small>{entry.reason || "—"} · {timeLabel(entry.createdAt)}</small></div>
              <strong className={debit ? "negative" : "positive"}>{debit ? "" : "+"}{money(entry.availableDeltaYuan)}</strong>
            </article>;
          })}
        </div> : <div className="emptyPanel miniEmpty">
          <p>{loading ? "正在读取额度记录…" : wallet ? "暂无额度变动" : "未读取到额度记录"}</p>
        </div>}
      </section>
      <section className="walletPending">
        <div className="asideSectionHead"><h2>预占记录</h2><p>结果未确认时，预占会继续保留。</p></div>
        {wallet?.reservations.length ? <div className="historyList">
          {wallet.reservations.map((item) => <article key={item.id}>
            <span className="historyDot pending"><ArrowDownUp size={16} /></span>
            <div><b>{item.model} · {item.apiKeyName}</b>
              <small>{item.status === "pending_review" ? `待核对${item.reviewReason ? ` · ${item.reviewReason}` : ""}` : "进行中"} · {timeLabel(item.createdAt)}</small>
            </div>
            <strong>{money(item.reservedYuan)}</strong>
          </article>)}
        </div> : <div className="emptyPanel miniEmpty">
          <p>{loading ? "正在读取预占…" : wallet ? "没有待处理预占" : "未读取到预占记录"}</p>
        </div>}
      </section>
    </aside>
  );
}

export type UsageFilters = { monthly?: boolean; startDate?: string; endDate?: string; keyId?: string; model?: string };
type Props = {
  filters: UsageFilters;
  onFilters: (filters: UsageFilters) => void;
  enterprise: Enterprise | null;
  onBilling: () => void;
  onKeys: () => void;
  walletData: ReturnType<typeof useCustomerData<WalletResponse>>;
  models: TocModel[];
  catalogError: string;
  onReloadModels: () => void;
};

const usageMetrics: Record<string, string> = {
  inputTokens: "输入 Token", outputTokens: "输出 Token", cachedInputTokens: "缓存输入 Token",
  totalTokens: "总 Token", generatedImages: "生成图片数", videoSeconds: "视频秒数",
  videoWidth: "视频宽度", videoHeight: "视频高度", audioSeconds: "音频秒数", inputCharacters: "输入字符数",
};

function RequestRow({ item, disabled, enterprise }: { item: UsageItem; disabled: boolean; enterprise: boolean }) {
  return (
    <article className="usageEntry">
      <div className="usageEntryTop">
        <time dateTime={item.createdAt}>{timeLabel(item.createdAt)}</time>
        <span className={`usageStatus ${item.usageStatus}`}>{usageStatusLabel(item.status)}</span>
      </div>
      <div className="usageEntryTitle">
        <div><h3>{item.model}</h3><span>{modalityLabels[item.modality as keyof typeof modalityLabels] ?? item.modality}</span></div>
        <b>{item.apiKeyName}{disabled && <> · <span>已停用 Key</span></>}</b>
      </div>
      <div className={enterprise ? "usageEntryFacts projectFacts" : "usageEntryFacts"}>
        <span><small>真实用量</small><b>{usageValueLabel(item)}</b></span>
        {enterprise ? <span><small>请求 ID</small><CopyableId value={item.requestId} label="请求 ID" /></span> : <>
          <span><small>预占金额</small><b>{money(item.reservedYuan)}{item.reservationStatus === "pending_review" && <i>等待核对</i>}</b></span>
          <span><small>实际扣款</small><b>{money(item.billedYuan)}</b></span>
        </>}
      </div>
      <details className="requestDetails">
        <summary>请求详情</summary>
        <dl>
          {!enterprise && item.requestId && <div><dt>请求 ID</dt><dd><CopyableId value={item.requestId} label="请求 ID" /></dd></div>}
          {item.taskId && <div><dt>任务 ID</dt><dd><CopyableId value={item.taskId} label="任务 ID" /></dd></div>}
          {Object.entries(usageMetrics).map(([metric, name]) => item.usage[metric] != null &&
            <div key={metric}><dt>{name}</dt><dd>{item.usage[metric]}</dd></div>)}
        </dl>
      </details>
    </article>
  );
}

// The server compares dates to UTC storage timestamps, inclusive on both ends.
function recentDays(count: number) {
  const date = new Date();
  const endDate = date.toISOString().slice(0, 10);
  date.setUTCDate(date.getUTCDate() - count + 1);
  return { startDate: date.toISOString().slice(0, 10), endDate };
}

function DataError({ message, retry }: { message: string; retry: () => void }) {
  return <div className="inlineError pageAlert" role="alert"><AlertCircle size={16} />{message}
    <button className="textButton" onClick={retry}>重新加载</button>
  </div>;
}

export function UsagePage({ filters, onFilters, walletData, models, catalogError, onReloadModels, enterprise, onBilling, onKeys }: Props) {
  const project = enterprise?.details.data;
  const monthly = enterprise && filters.monthly;
  const { data: wallet } = walletData;
  const { startDate = "", endDate = "", keyId: selectedKey = "", model = "" } = filters;
  const keyId = project && !project.keys.some((key) => key.id === selectedKey) ? "" : selectedKey;
  const [query, setQuery] = useState("");
  const [expanded, setExpanded] = useState(false);
  const invalid = Boolean(startDate && endDate && startDate > endDate);
  const presets = [1, 7, 30].map((days) => ({ days, ...recentDays(days) }));
  const selectedDays = presets.find((dates) => dates.startDate === startDate && dates.endDate === endDate)?.days;
  const customDates = !selectedDays && (startDate || endDate) && `${startDate || "最早"} 至 ${endDate || "最近"} · UTC`;
  const params = new URLSearchParams();
  if (startDate) params.set("startDate", startDate);
  if (endDate) params.set("endDate", endDate);
  if (keyId) params.set("keyId", keyId);
  if (model) params.set("model", model);
  const keysData = useCustomerData<{ apiKeys: CustomerApiKey[] }>(enterprise ? null : "/api/customer/keys");
  const keys = project?.keys ?? keysData.data?.apiKeys ?? [];
  const request = new URLSearchParams(params);
  if (project) request.set("projectName", project.name);
  const endpoint = enterprise ? "/api/customer/enterprise/usage" : "/api/customer/usage";
  const records = useCustomerData<{ usage: UsageItem[]; limit: number; statistics: UsageStatistics | null }>(
    invalid || monthly || (enterprise && !project) ? null : endpoint + (request.size ? "?" + request : ""),
  );
  const usage = records.data?.usage ?? [];
  const terms = query.trim().toLocaleLowerCase();
  const results = !terms ? usage : usage.filter((item) =>
    [item.requestId, item.taskId, item.model, item.apiKeyName].some((text) => text?.toLocaleLowerCase().includes(terms)));
  const change = (next: UsageFilters) => onFilters({ ...filters, ...next });
  const clear = () => { onFilters({}); setQuery(""); };

  return (
    <section className="standardPage usagePage">
      <div className="pageTitleRow">
        <div><h1>额度与用量</h1><p className="pageSubtitle">{enterprise ? "查看当前项目的额度、真实用量和调用记录。" : "查看余额、处理中预占和请求用量。"}</p></div>
        <button className="button" disabled={walletData.loading || records.loading}
          onClick={() => {
            if (enterprise) enterprise.refresh();
            else { walletData.reload(); records.reload(); }
          }}>刷新数据</button>
      </div>
      {walletData.error && <DataError message={walletData.error} retry={walletData.reload} />}
      {wallet?.wallet.reviewRequired && <div className="inlineError pageAlert" role="alert"><AlertCircle size={16} />
        模型调用已暂停，平台正在核对异常用量{wallet.wallet.reviewReason ? `（${wallet.wallet.reviewReason}）` : ""}
      </div>}
      {enterprise ? <ProjectOverview scope={enterprise} onBilling={onBilling} /> :
      <section className="walletOverview" aria-label="账户额度">
        <div className="walletAvailable"><span><Wallet size={20} />可用额度</span>
          <strong>{wallet ? money(wallet.wallet.availableYuan) : walletData.loading ? "读取中" : "—"}</strong>
          <small>由平台发放，不支持在线充值</small></div>
        <div className="walletReserve"><span><ArrowDownUp size={18} />预占中</span>
          <strong>{wallet ? money(wallet.wallet.reservedYuan) : walletData.loading ? "读取中" : "—"}</strong>
          <small>请求处理中或等待用量核对</small></div>
        <div className="walletRule"><CircleDollarSign size={20} /><div><b>按真实用量结算</b><span>未知用量会保留为待核对，不按零计费。</span></div></div>
      </section>}
      {!enterprise && <CallBill />}
      <div className="usageToolbar">
        {enterprise && <div className="segmentGroup usageTabs" role="group" aria-label="用量视图">
          <button aria-pressed={!monthly} onClick={() => change({ monthly: false })}>请求明细</button>
          <button aria-pressed={Boolean(monthly)} onClick={() => change({ monthly: true })}>月度用量与调用记录</button>
        </div>}
        {!monthly && <div className="usagePresets">
          <div className="segmentGroup" role="group" aria-label="快捷日期">
            <button aria-pressed={!startDate && !endDate} onClick={() => change({ startDate: "", endDate: "" })}>全部日期</button>
            {presets.map(({ days }) => <button key={days} aria-pressed={selectedDays === days}
              onClick={() => change(recentDays(days))}>{days === 1 ? "今天" : `近 ${days} 天`}</button>)}
          </div>
          <button className="textButton usageExpand" aria-expanded={expanded} aria-controls="usage-filters"
            onClick={() => setExpanded(!expanded)}>筛选<ChevronDown size={16} /></button>
          <button className="textButton" disabled={!params.size && !query} onClick={clear}>清除筛选</button>
        </div>}
      </div>
      {monthly ? <ProjectActivity scope={enterprise} keyId={keyId} onKey={(id) => change({ keyId: id })} /> :
      <>
        <section className="usageFilterPanel" id="usage-filters" aria-label="筛选用量" data-expanded={expanded}>
          <label>开始日期<input type="date" value={startDate} onChange={(event) => change({ startDate: event.target.value })} /></label>
          <label>结束日期<input type="date" value={endDate} onChange={(event) => change({ endDate: event.target.value })} /></label>
          <label>API Key<select value={keyId} onChange={(event) => change({ keyId: event.target.value })}>
            <option value="">全部 Key</option>
            {keyId && !keys.some((key) => key.id === keyId) && <option value={keyId}>已选择的 Key</option>}
            {keys.map((item) => <option key={item.id} value={item.id}>{item.name}{item.status === "deleted" ? "（已注销）" : item.status === "disabled" ? "（已停用）" : ""}</option>)}
          </select></label>
          <label>模型<select value={model} onChange={(event) => change({ model: event.target.value })}>
            <option value="">全部模型</option>
            {model && !models.some((item) => item.id === model) && <option>{model}</option>}
            {models.map((item) => <option key={item.id} value={item.id}>{item.displayName}</option>)}
          </select></label>
          {!expanded && (keyId || model || customDates) && <p className="usageActiveFilters">
            {[customDates, keyId && (keys.find((key) => key.id === keyId)?.name ?? "已选择的 Key"), model].filter(Boolean).join(" · ")}
          </p>}
          {keysData.error && <DataError message={keysData.error} retry={keysData.reload} />}
          {catalogError && <DataError message={catalogError} retry={onReloadModels} />}
          {invalid && <p role="alert" className="inlineError">开始日期不能晚于结束日期</p>}
        </section>
        <RequestCharts stats={records.data?.statistics} loading={records.loading} model={model}
          onModel={(name) => change({ model: name })} />
        <div className="usageBoard">
          {!invalid && <section className="usageStream" aria-label="模型请求记录" aria-busy={records.loading}>
            <div className="usageStreamHead">
              <div><h2>请求记录</h2>{records.data && <p>按 UTC 日期筛选，记录时间按本地时区显示。最多显示最近 {records.data.limit} 条。</p>}</div>
              <span aria-live="polite">{records.loading ? "读取中" : records.error ? "" : `${results.length} 条`}</span>
            </div>
            {(usage.length > 0 || query) && <label className="searchBox">
              <Search size={18} /><input aria-label="在当前记录中搜索" value={query} onChange={(event) => setQuery(event.target.value)}
                placeholder="在结果中搜索请求 ID、任务 ID、模型或 Key 名称" />
            </label>}
            {records.error ? <DataError message={records.error} retry={records.reload} /> :
              records.loading ? <div className="listLoading"><LoaderCircle className="spin" />正在加载请求记录…</div> :
              !results.length ? <div className="emptyPanel compactEmpty"><BarChart3 size={23} /><b>没有符合条件的记录</b>
                <p>试试其他筛选条件，或在模型调用后再查看。</p></div> : (
                <div className="usageEntries">
                  {results.map((item) => <RequestRow key={item.id} item={item} enterprise={Boolean(enterprise)}
                    disabled={keys.some((key) => key.id === item.apiKeyId && key.status !== "active")} />)}
                </div>
              )}
          </section>}
          {project ? <ProjectAside data={project} onKeys={onKeys} /> : <UsageAside wallet={wallet} loading={walletData.loading} />}
        </div>
      </>}
    </section>
  );
}
