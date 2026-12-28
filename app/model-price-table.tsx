"use client";

import {
  AudioLines,
  BookOpenCheck,
  CalendarDays,
  ChevronDown,
  ChevronsUp,
  CircleDollarSign,
  Image as ImageIcon,
  LoaderCircle,
  MessageSquareText,
  Network,
  RefreshCw,
  Video,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import type { AdminApi } from "./admin-api";
import ModelCatalogFilters from "./model-catalog-filters";
import { getModelIconPath } from "./model-icon-library";
import { manufacturerIndex, manufacturerLabels, type CatalogManufacturer } from "./model-manufacturer";
import "./model-price-table.css";

const COLLAPSED_COUNT = 20;

type PriceRule = {
  metric: string;
  dimension: string;
  unitSize: number;
  unitPriceYuan: string;
  sourceMonth?: string;
};

export type ModelRate = {
  model: string;
  displayName: string;
  provider: string;
  modality: "text" | "image" | "video" | "embedding" | "audio";
  configured: boolean;
  sourceMonths: string[];
  rules: PriceRule[];
  effectiveRules?: PriceRule[];
  priceSource?: "official" | "sales" | null;
};

const providerLabels: Record<string, string> = {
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

const modalityLabels: Record<string, string> = {
  text: "文本",
  image: "图片",
  video: "视频",
  embedding: "向量",
  audio: "音频",
};

function currentMonth() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
  }).formatToParts(new Date());
  return `${parts.find((item) => item.type === "year")?.value}-${parts.find((item) => item.type === "month")?.value}`;
}

function metricLabel(rate: ModelRate, rule: PriceRule) {
  if (rule.metric === "input_tokens") return "输入 Token";
  if (rule.metric === "cached_input_tokens") return "缓存输入 Token";
  if (rule.metric === "output_tokens") return rate.modality === "video" ? "视频 Token" : "输出 Token";
  if (rule.metric === "image") return "图片";
  if (rule.metric === "video_second") return "视频时长";
  if (rule.metric === "characters") return "字符";
  if (rule.metric === "audio_second") return "音频时长";
  return rule.metric;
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

function unitLabel(rule: PriceRule) {
  if (rule.unitSize === 1_000_000) return "每百万 Token";
  if (rule.metric === "characters" && rule.unitSize === 10_000) return "每万字符";
  if (rule.metric === "audio_second" && rule.unitSize === 3_600) return "每小时";
  if (rule.metric === "audio_second" && rule.unitSize === 60) return "每分钟";
  if (rule.metric === "video_second") return "每秒";
  if (rule.metric === "image") return "每张";
  return `每 ${rule.unitSize.toLocaleString("zh-CN")} 单位`;
}

function ModelIcon({ rate }: { rate: ModelRate }) {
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

export function ModelPriceRules({ rate }: { rate: ModelRate }) {
  const rules = rate.effectiveRules ?? rate.rules;
  return rules.length ? (
    <div className="modelPriceRules">
      {rules.map((rule) => (
        <div className="modelPriceRule" key={`${rule.metric}:${rule.dimension}`}>
          <div><b>{metricLabel(rate, rule)}</b><small>{dimensionLabel(rule.dimension)}</small></div>
          <div><strong>¥{Number(rule.unitPriceYuan).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 6 })}</strong><small>{rate.priceSource === "official" && "上游原价 · "}{unitLabel(rule)}</small></div>
        </div>
      ))}
    </div>
  ) : <div className="modelPricePending">待定价<span>未配置价格不代表免费</span></div>;
}

export default function ModelPriceTable({ adminApi }: { adminApi: AdminApi }) {
  const [query, setQuery] = useState(() => ({ month: currentMonth() }));
  const { month } = query;
  const [manufacturers, setManufacturers] = useState<Record<string, string>>({});
  const [rates, setRates] = useState<ModelRate[]>([]);
  const [filters, setFilters] = useState({ provider: "", modality: "", status: "all", search: "" });
  const { provider, modality, status, search } = filters;
  const [expanded, setExpanded] = useState(false);
  const catalogRef = useRef<HTMLElement>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  function loadPrices(nextMonth: string) {
    setQuery({ month: nextMonth });
    setLoading(true);
    setError("");
    setRates([]);
    setExpanded(false);
  }

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      adminApi(`/api/internal/billing/rates?month=${query.month}&order=recent`),
      adminApi("/api/internal/model/catalog"),
    ]).then(([data, catalog]) => {
      if (cancelled) return;
      setRates(((data.rates ?? []) as ModelRate[]).map((rate) => {
        if (rate.priceSource !== "official" || !rate.effectiveRules?.length) return rate;
        return {
          ...rate, configured: true,
          sourceMonths: [...new Set(rate.effectiveRules.flatMap((rule) => rule.sourceMonth ? [rule.sourceMonth] : []))],
        };
      }));
      setManufacturers(manufacturerIndex((catalog.models ?? []) as CatalogManufacturer[]));
    }).catch((caught) => {
      if (!cancelled) setError(caught instanceof Error ? caught.message : "模型价格加载失败");
    }).finally(() => {
      if (!cancelled) setLoading(false);
    });
    return () => { cancelled = true; };
  }, [adminApi, query]);

  useEffect(() => {
    const catalog = catalogRef.current;
    const header = catalog?.closest(".consoleWorkspace")?.querySelector(".consoleHeader");
    if (!catalog || !header) return;
    const measure = () => catalog.style.setProperty("--price-header-height", `${header.getBoundingClientRect().height}px`);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(header);
    return () => observer.disconnect();
  }, []);

  function resetList() {
    setExpanded(false);
    const bar = catalogRef.current?.querySelector(".modelPriceFilters");
    const list = catalogRef.current?.querySelector(".modelPriceList");
    if (!bar || !list) return;
    const offset = list.getBoundingClientRect().top - bar.getBoundingClientRect().bottom;
    if (offset < 0) window.scrollBy({ top: offset, behavior: "instant" });
  }

  function changeFilter(key: keyof typeof filters, value: string) {
    if (filters[key] === value) return;
    setFilters((previous) => ({ ...previous, [key]: value }));
    resetList();
  }

  const configuredCount = useMemo(() => rates.filter((rate) => rate.configured).length, [rates]);
  const ruleCount = useMemo(() => rates.reduce((total, rate) => total + (rate.effectiveRules ?? rate.rules).length, 0), [rates]);
  const filteredRates = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase("zh-CN");
    return rates.filter((rate) => {
      if (provider && (manufacturers[rate.model] || "unknown") !== provider) return false;
      if (modality && rate.modality !== modality) return false;
      if (status === "configured" && !rate.configured) return false;
      if (status === "pending" && rate.configured) return false;
      return !needle || rate.model.toLocaleLowerCase("zh-CN").includes(needle) || rate.displayName.toLocaleLowerCase("zh-CN").includes(needle);
    });
  }, [manufacturers, modality, provider, rates, search, status]);
  const visibleRates = expanded ? filteredRates : filteredRates.slice(0, COLLAPSED_COUNT);
  const remaining = filteredRates.length - visibleRates.length;

  return (
    <div className="modelPricePage">
      <section className="panel modelPriceHero">
        <div className="modelPriceHeroCopy">
          <span><BookOpenCheck size={24} /></span>
          <div><h2>模型价格表</h2><p>展示折扣前的人民币税前单价。未设置售价时，月结使用当期适用的上游原价。</p></div>
        </div>
        <div className="modelPriceControls">
          <label><CalendarDays size={15} /><span>查询账期</span><input aria-label="模型价格账期" type="month" value={month} onChange={(event) => loadPrices(event.target.value)} /></label>
          <button className="secondary" type="button" onClick={() => loadPrices(month)} disabled={loading}><RefreshCw size={16} className={loading ? "spin" : ""} />刷新价格</button>
        </div>
      </section>

      <section className="modelPriceStats" aria-label="价格表概览">
        <article><span className="coral"><CircleDollarSign size={20} /></span><div><small>已定价模型</small><b>{configuredCount} / {rates.length}</b></div></article>
        <article><span className="cyan"><BookOpenCheck size={20} /></span><div><small>完整计价规则</small><b>{ruleCount}</b></div></article>
        <article><span className="amber"><CalendarDays size={20} /></span><div><small>当前查询账期</small><b>{month}</b></div></article>
      </section>

      <section ref={catalogRef} className="panel modelPriceCatalog">
        <div className="panelHead"><div><h3>全部模型价格</h3><p>按近 7 天成功调用次数从高到低排列，次数相同时优先显示已设置平台售价的模型。</p></div><span className="readOnlyBadge">只读</span></div>
        <ModelCatalogFilters
          className="modelPriceFilters"
          compactSelects
          items={rates.map((rate) => ({ ...rate, provider: manufacturers[rate.model] || "unknown" }))}
          provider={provider}
          modality={modality}
          search={search}
          onProviderChange={(value) => changeFilter("provider", value)}
          onModalityChange={(value) => changeFilter("modality", value)}
          onSearchChange={(value) => changeFilter("search", value)}
          providerLabels={manufacturerLabels}
          modalityLabels={modalityLabels}
          resultCount={filteredRates.length}
          visibleCount={visibleRates.length}
          searchLabel="搜索模型价格"
          status={{
            value: status,
            onChange: (value) => changeFilter("status", value),
            options: [
              { value: "all", label: "全部", count: rates.length },
              { value: "configured", label: "已定价", count: configuredCount },
              { value: "pending", label: "待定价", count: rates.length - configuredCount },
            ],
          }}
        />
        {error && <div className="formError">{error}</div>}
        <div className="modelPriceList" id="model-price-list" aria-busy={loading}>
          {visibleRates.map((rate) => (
            <article className={`modelPriceRow ${rate.configured ? "configured" : "pending"}`} key={rate.model}>
              <div className="modelPriceIdentity">
                <span className="modelPriceIcon"><ModelIcon rate={rate} /></span>
                <div><b>{rate.model}</b><small>{manufacturerLabels[manufacturers[rate.model] || "unknown"]}  /  {providerLabels[rate.provider] ?? rate.provider}  /  {modalityLabels[rate.modality] ?? rate.modality}</small><em>{rate.priceSource === "official" && "上游原价 · "}{rate.sourceMonths.length ? `价格版本 ${rate.sourceMonths.join("、")}` : "等待超级管理员配置"}</em></div>
              </div>
              <ModelPriceRules rate={rate} />
            </article>
          ))}
          {loading && <div className="modelPriceState"><LoaderCircle size={20} className="spin" />正在加载完整价格表…</div>}
          {!loading && rates.length > 0 && filteredRates.length === 0 && <div className="modelPriceState">没有符合当前筛选条件的模型。</div>}
          {!loading && rates.length === 0 && !error && <div className="modelPriceState">当前模型目录为空。</div>}
        </div>
        {filteredRates.length > COLLAPSED_COUNT && (
          <div className="modelPriceMore">
            <button
              className="secondary"
              type="button"
              aria-controls="model-price-list"
              aria-expanded={expanded}
              onClick={expanded ? resetList : () => setExpanded(true)}
            >
              {expanded
                ? <><ChevronsUp size={17} aria-hidden="true" />收起至前 {COLLAPSED_COUNT} 个</>
                : <><ChevronDown size={17} aria-hidden="true" />展开全部</>}
            </button>
            <span>{remaining ? `还有 ${remaining} 个模型未显示` : `已显示全部 ${visibleRates.length} 个模型`}</span>
          </div>
        )}
      </section>
    </div>
  );
}
