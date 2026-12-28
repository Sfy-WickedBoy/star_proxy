"use client";

import {
  AudioLines,
  BookOpenCheck,
  ChevronDown,
  ExternalLink,
  Image as ImageIcon,
  LoaderCircle,
  MessageSquareText,
  Network,
  RefreshCw,
  Save,
  Video,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import type { AdminApi } from "./admin-api";
import ModelCatalogFilters from "./model-catalog-filters";
import { getModelIconPath } from "./model-icon-library";
import { manufacturerIndex, manufacturerLabels, type CatalogManufacturer } from "./model-manufacturer";

type RateRule = {
  metric: string;
  dimension: string;
  unitSize: number;
  unitPriceYuan: string | null;
  sourceMonth?: string;
};

type GlobalRate = {
  model: string;
  displayName: string;
  provider: string;
  modality: "text" | "image" | "video" | "embedding" | "audio";
  configured: boolean;
  priceSource?: "official" | "sales" | null;
  effectiveRules?: RateRule[];
  rules: RateRule[];
  editableRules: RateRule[];
  migrationConflict?: { status: "pending"; candidates: Array<{ source: string; rules: RateRule[] }> } | null;
  referenceRates?: Array<RateRule & { source: string }>;
  officialSource?: { version: string; url?: string; document?: string; note?: string; currency?: string; fxRateToCny?: string } | null;
  additionalSources?: Array<{ version: string; url: string; fxRateToCny: string }>;
};

const providers: Record<string, string> = {
  volcengine_ark: "火山方舟",
  byteplus_modelark: "BytePlus ModelArk（海外）",
  volcengine_speech: "豆包语音",
  openai: "OpenAI",
  maxmodel: "MaxModel",
  modeltop: "ModelTop",
  vega: "Vega（腾讯云点播）",
  aliyun_bailian: "阿里百炼",
  minimax: "MiniMax",
};

const modalities: Record<string, string> = {
  text: "文本",
  image: "图片",
  video: "视频",
  embedding: "向量",
  audio: "音频",
};

const metrics: Record<string, string> = {
  input_tokens: "输入 Token",
  cached_input_tokens: "缓存输入 Token",
  output_tokens: "输出 Token",
  image: "图片",
  video_second: "视频时长",
  characters: "字符",
  audio_second: "音频时长",
};

function metricLabel(rate: GlobalRate, rule: RateRule) {
  if (rate.modality === "video" && rule.metric === "output_tokens") return "视频 Token";
  return metrics[rule.metric] ?? rule.metric;
}

function currentMonth() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
  }).formatToParts(new Date());
  return `${parts.find((item) => item.type === "year")?.value}-${parts.find((item) => item.type === "month")?.value}`;
}

function unitLabel(rule: RateRule) {
  if (rule.unitSize === 1_000_000) return "/ 百万 Token";
  if (rule.metric === "characters" && rule.unitSize === 10_000) return "/ 万字符";
  if (rule.metric === "audio_second" && rule.unitSize === 3_600) return "/ 小时";
  if (rule.metric === "audio_second" && rule.unitSize === 60) return "/ 分钟";
  if (rule.metric === "video_second") return "/ 秒";
  return "/ 次";
}

function dimensionLabel(value: string): string {
  if (value === "output:mid4630000") return "输出图 >261 万且 ≤463 万像素";
  if (value === "output:layer_le2610000") return "拆分图 ≤261 万像素";
  if (value === "output:layer_gt2610000") return "拆分图 >261 万像素";
  if (value === "output:standard") return "普通音频生成";
  if (value === "output:video") return "视频参考音频生成";
  if (value === "output:separation") return "音频分轨";
  if (value === "output:dubbing") return "视频翻配";
  if (value === "domestic") return "国内站";
  if (value === "international") return "国际站";
  if (value === "output") return "输出图";
  if (value === "input:after_three") return "输入图（超过3张的部分）";
  if (value.startsWith("domestic:")) return `国内站  /  ${dimensionLabel(value.slice(9))}`;
  if (value.startsWith("international:")) return `国际站  /  ${dimensionLabel(value.slice(14))}`;
  if (value === "input:after_five") return "输入图（超过5张的部分）";
  if (value.startsWith("modeltop:")) return `ModelTop  /  ${value.slice(9) === "image" ? "图片" : dimensionLabel(value.slice(9))}`;
  if (!value) return "标准";
  const pixelBucket = /^output:(le|gt)(\d+)$/.exec(value);
  if (pixelBucket) {
    const pixels = Number(pixelBucket[2]) / 10_000;
    return `输出图 ${pixelBucket[1] === "le" ? "≤" : ">"}${pixels}万像素`;
  }
  return value
    .replace("tokens:0-32000", "上下文 ≤32K")
    .replace("tokens:32001-128000", "上下文 32K–128K")
    .replace("tokens:128001-256000", "上下文 128K–256K")
    .replace("input:after_first", "输入图（首张后）")
    .replace(":no_video", "  /  无视频输入")
    .replace(":video", "  /  有视频输入")
    .replace("text", "文本输入")
    .replace("image", "图片输入");
}

function RateIcon({ rate }: { rate: GlobalRate }) {
  const path = getModelIconPath(rate.model);
  if (path) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={path} alt="" />;
  }
  if (rate.modality === "image") return <ImageIcon />;
  if (rate.modality === "video") return <Video />;
  if (rate.modality === "embedding") return <Network />;
  if (rate.modality === "audio") return <AudioLines />;
  return <MessageSquareText />;
}

export default function GlobalModelRatesPanel({ adminApi }: { adminApi: AdminApi }) {
  const [month, setMonth] = useState(currentMonth());
  const [manufacturers, setManufacturers] = useState<Record<string, string>>({});
  const [rates, setRates] = useState<GlobalRate[]>([]);
  const [drafts, setDrafts] = useState<Record<string, RateRule[]>>({});
  const [password, setPassword] = useState("");
  const [providerFilter, setProviderFilter] = useState("");
  const [modalityFilter, setModalityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [expandedReferences, setExpandedReferences] = useState<Record<string, boolean>>({});
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [data, catalog] = await Promise.all([adminApi(`/api/internal/billing/rates?month=${month}`), adminApi("/api/internal/model/catalog")]);
      setManufacturers(manufacturerIndex((catalog.models ?? []) as CatalogManufacturer[]));
      const next = (data.rates ?? []) as GlobalRate[];
      setRates(next);
      setDrafts(Object.fromEntries(next.map((rate) => [rate.model, rate.editableRules.map((rule) => ({ ...rule, unitPriceYuan: rule.unitPriceYuan ?? "" }))])));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "全局价目加载失败");
    } finally {
      setLoading(false);
    }
  }, [adminApi, month]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const configuredCount = useMemo(() => rates.filter((rate) => rate.configured).length, [rates]);
  const filteredRates = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase("zh-CN");
    return rates.filter((rate) => {
      if (providerFilter && (manufacturers[rate.model] || "unknown") !== providerFilter) return false;
      if (modalityFilter && rate.modality !== modalityFilter) return false;
      if (statusFilter === "configured" && !rate.configured) return false;
      if (statusFilter === "pending" && rate.configured) return false;
      return !needle || rate.displayName.toLocaleLowerCase("zh-CN").includes(needle) || rate.model.toLocaleLowerCase("zh-CN").includes(needle);
    });
  }, [manufacturers, modalityFilter, providerFilter, rates, search, statusFilter]);

  function updatePrice(model: string, index: number, value: string) {
    setDrafts((current) => ({
      ...current,
      [model]: (current[model] ?? []).map((rule, position) =>
        position === index ? { ...rule, unitPriceYuan: value } : rule,
      ),
    }));
  }

  async function save(rate: GlobalRate) {
    if (!password) {
      setError("保存全局价目前请输入超级管理员当前密码");
      return;
    }
    setBusy(rate.model);
    setError("");
    setMessage("");
    try {
      await adminApi(`/api/internal/billing/rates/${encodeURIComponent(rate.model)}`, {
        method: "PUT",
        body: JSON.stringify({
          effectiveMonth: month,
          prices: { rules: drafts[rate.model] ?? [] },
          currentPassword: password,
        }),
      });
      setMessage(`${rate.displayName} 的全局价格已应用到全部项目`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "全局价目保存失败");
    } finally {
      setBusy("");
    }
  }

  return (
    <section className="panel adminSection globalRatesPanel">
      <div className="panelHead globalRatesHead">
        <div>
          <span className="relaySectionLabel"><BookOpenCheck size={14} />全局价格配置</span>
          <h3>全局模型价目</h3>
          <p>由超级管理员统一维护，所有启用计费的项目共用；项目仅叠加自己的结算折扣。</p>
        </div>
        <div className="globalRatesControls">
          <label>生效月份<input type="month" min={currentMonth()} value={month} onChange={(event) => setMonth(event.target.value)} /></label>
          <label>超级管理员密码<input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="保存前填写" /></label>
          <button className="secondary" type="button" onClick={() => void load()} disabled={loading}><RefreshCw size={15} className={loading ? "spin" : ""} />刷新</button>
        </div>
      </div>
      <div className="globalRatesSummary"><b>{configuredCount}/{rates.length}</b><span>个模型已配置客户售价</span><em>未设售价时按上游原价再打项目折扣。保存售价后仅使用已填写的档位，缺价的调用保留用量待核算。</em></div>
      <ModelCatalogFilters
        className="globalRateFilters"
        items={rates.map((rate) => ({ ...rate, provider: manufacturers[rate.model] || "unknown" }))}
        provider={providerFilter}
        modality={modalityFilter}
        search={search}
        onProviderChange={setProviderFilter}
        onModalityChange={setModalityFilter}
        onSearchChange={setSearch}
        providerLabels={manufacturerLabels}
        modalityLabels={modalities}
        resultCount={filteredRates.length}
        searchLabel="搜索价格模型"
        status={{
          value: statusFilter,
          onChange: setStatusFilter,
          options: [
            { value: "all", label: "全部", count: rates.length },
            { value: "configured", label: "已设售价", count: configuredCount },
            { value: "pending", label: "未设售价", count: rates.length - configuredCount },
          ],
        }}
      />
      {error && <div className="formError">{error}</div>}
      {message && <div className="successBanner">{message}</div>}
      <div className="globalRateList">
        {filteredRates.map((rate) => (
          <article className="globalRateRow" key={rate.model}>
            <div className="globalRateIdentity">
              <span><RateIcon rate={rate} /></span>
              <div><b>{rate.displayName}</b><code>{rate.model}</code><small>{manufacturerLabels[manufacturers[rate.model] || "unknown"]}  /  {providers[rate.provider] ?? rate.provider}</small>
                {rate.priceSource === "official" && <small>月结按上游原价计费</small>}
              </div>
            </div>
            <div className="globalRateRules">
              {rate.migrationConflict && <div className="globalRateConflict" role="status">
                <div><b>历史价格有冲突</b><span>填写并保存本模型的统一售价；旧用量在确认前仍待核算。</span></div>
                <div className="globalRateConflictChoices">{rate.migrationConflict.candidates.map((candidate) => <button key={candidate.source} className="secondary" type="button" onClick={() => setDrafts((current) => ({ ...current, [rate.model]: candidate.rules.map((rule) => ({ ...rule })) }))}>采用{({modeltop:"ModelTop",domestic:"国内站",international:"国际站",original:"原渠道"} as Record<string,string>)[candidate.source] || candidate.source}价格</button>)}</div>
              </div>}
              {(drafts[rate.model] ?? []).map((rule, index) => (
                <label key={`${rule.metric}:${rule.dimension}`}>
                  <span>{metricLabel(rate, rule)}<small>{dimensionLabel(rule.dimension)} {unitLabel(rule)}</small></span>
                  <span className="globalRateInput"><i>¥</i><input aria-label={`${rate.model} ${rule.metric} ${rule.dimension}`} type="number" min="0" step="0.000001"
                    placeholder={rate.priceSource === "official" ? rate.effectiveRules?.find((item) =>
                      item.metric === rule.metric && item.dimension === rule.dimension && item.unitSize === rule.unitSize
                    )?.unitPriceYuan ?? undefined : undefined}
                    value={rule.unitPriceYuan ?? ""} onChange={(event) => updatePrice(rate.model, index, event.target.value)} /></span>
                </label>
              ))}
              {(drafts[rate.model] ?? []).length === 0 && <div className="globalRateEmpty">尚未配置计价规则</div>}
            </div>
            <div className="globalRateAction">
              {(rate.referenceRates?.length || rate.officialSource || rate.additionalSources?.length) ? <button
                className="globalRateReferenceToggle"
                type="button"
                aria-expanded={Boolean(expandedReferences[rate.model])}
                aria-controls={`global-rate-reference-${rate.model.replace(/[^a-zA-Z0-9_-]/g, "-")}`}
                onClick={() => setExpandedReferences((current) => ({ ...current, [rate.model]: !current[rate.model] }))}
              >
                <BookOpenCheck size={15} />
                <span>查看官方参考价</span>
                {!!rate.referenceRates?.length && <small>{rate.referenceRates.length} 条</small>}
                <ChevronDown size={15} className={expandedReferences[rate.model] ? "isOpen" : ""} />
              </button> : <span className="globalRateNoReference">人工定价  /  暂无官方参考价</span>}
              <button className="primary" type="button" onClick={() => void save(rate)} disabled={busy === rate.model || (drafts[rate.model] ?? []).length === 0}>{busy === rate.model ? <LoaderCircle size={15} className="spin" /> : <Save size={15} />}保存</button>
              <div className="globalRateReferencePanel" id={`global-rate-reference-${rate.model.replace(/[^a-zA-Z0-9_-]/g, "-")}`} hidden={!expandedReferences[rate.model]}>
                {rate.referenceRates?.map((rule, index) => <div className="globalRateReferenceItem" key={`${rule.source}:${rule.metric}:${rule.dimension}:${rule.sourceMonth}:${index}`}>
                  <div className="globalRateReferenceItemHead"><b>{rule.source}</b><small>{rule.sourceMonth || "日期未标注"}</small></div>
                  <span>{metricLabel(rate, rule)}  /  {dimensionLabel(rule.dimension)}</span>
                  <strong>¥{rule.unitPriceYuan ?? "—"}<small>{unitLabel(rule)}</small></strong>
                </div>)}
                {rate.officialSource && <div className="globalRateReferenceSource">
                  <div><b>{rate.provider === "modeltop" ? "ModelTop 公示价" : rate.provider === "byteplus_modelark" ? "BytePlus 官方价" : "官方参考来源"}</b><small>{rate.officialSource.version}</small></div>
                  <span>{rate.officialSource.document || rate.officialSource.note || "官方价格说明"}</span>
                  {rate.officialSource.currency === "USD" && rate.officialSource.fxRateToCny && <small>美元价格按 ¥{rate.officialSource.fxRateToCny} 汇率折算</small>}
                  {rate.officialSource.url && <a href={rate.officialSource.url} target="_blank" rel="noreferrer">打开来源页面<ExternalLink size={13} /></a>}
                </div>}
                {rate.additionalSources?.map((source) => <div className="globalRateReferenceSource" key={source.url}>
                  <div><b>ModelTop 公示价</b><small>{source.version}</small></div>
                  <small>美元价格按 ¥{source.fxRateToCny} 汇率折算</small>
                  <a href={source.url} target="_blank" rel="noreferrer">打开来源页面<ExternalLink size={13} /></a>
                </div>)}
              </div>
            </div>
          </article>
        ))}
        {loading && <div className="globalRateListState"><LoaderCircle size={18} className="spin" />正在加载模型价格…</div>}
        {!loading && rates.length > 0 && filteredRates.length === 0 && <div className="globalRateListState">没有符合当前筛选条件的模型。</div>}
        {!loading && rates.length === 0 && <div className="globalRateListState">当前模型目录为空。</div>}
      </div>
    </section>
  );
}
