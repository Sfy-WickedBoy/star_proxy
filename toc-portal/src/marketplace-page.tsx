import { type MouseEventHandler, useEffect, useMemo, useState } from "react";
import { AlertCircle, ChevronRight, Search } from "./icons";

import { CustomerApiError, customerApi, type TocModel } from "./api";
import { modelBranding } from "./model-brand-icons";
import { capabilityLabels, modalityIcons, modalityLabels, modelDescription } from "./model-catalog";
import { ModelDetailPage } from "./model-detail-page";

type MarketplacePageProps = {
  initialSearch: string;
  modelId: string | null;
  onNavigate: MouseEventHandler<HTMLAnchorElement>;
};

function friendlyError(error: unknown) {
  return error instanceof CustomerApiError ? error.message : "无法加载模型，请稍后重试。";
}

function readModality(value: string | null): TocModel["modality"] | "all" {
  if (value === "text" || value === "image" || value === "video" || value === "audio" || value === "embedding") return value;
  return "all";
}

function detailHref(modelId: string, query: string, modality: TocModel["modality"] | "all") {
  const params = new URLSearchParams();
  if (query.trim()) params.set("q", query.trim());
  if (modality !== "all") params.set("modality", modality);
  const search = params.size ? `?${params.toString()}` : "";
  return `/workspace/app/models/${encodeURIComponent(modelId)}${search}`;
}

export function MarketplacePage({ initialSearch, modelId, onNavigate }: MarketplacePageProps) {
  const initialParams = useMemo(() => new URLSearchParams(initialSearch), [initialSearch]);
  const [models, setModels] = useState<TocModel[]>([]);
  const [month, setMonth] = useState("");
  const [query, setQuery] = useState(() => initialParams.get("q") ?? "");
  const [modality, setModality] = useState<TocModel["modality"] | "all">(() => readModality(initialParams.get("modality")));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    void Promise.resolve().then(() => current ? customerApi<{ month: string | null; data: TocModel[] }>("/api/customer/models") : undefined)
      .then((data) => {
        if (!current || !data) return;
        setModels(data.data ?? []);
        setMonth(data.month ?? "");
        setError("");
      })
      .catch((caught: unknown) => { if (current) setError(friendlyError(caught)); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, []);

  const modalities = useMemo(() => [...new Set(models.map((model) => model.modality))], [models]);
  const catalog = useMemo(() => models.map((model) => {
    const capabilities = capabilityLabels(model);
    const searchable = [model.id, model.displayName, model.manufacturer, ...capabilities].join(" ").toLocaleLowerCase();
    return { model, searchable, capabilities };
  }), [models]);
  const filteredModels = useMemo(() => {
    const normalized = query.trim().toLocaleLowerCase();
    return catalog.filter(({ model, searchable }) =>
      (modality === "all" || model.modality === modality) && searchable.includes(normalized));
  }, [catalog, modality, query]);
  const filters: Array<TocModel["modality"] | "all"> = ["all", ...modalities];

  if (modelId) {
    return <ModelDetailPage model={models.find((item) => item.id === modelId)} loading={loading}
      error={error} returnSearch={initialSearch} onNavigate={onNavigate} />;
  }

  return (
    <section className="marketplacePage">
      <div className="pageTitleRow">
        <div><h1>模型广场</h1><p className="pageSubtitle">浏览平台模型目录、能力与计价信息。</p></div>
        <span className="catalogMonth">{month ? `${month} 计价月份` : "平台模型目录"}</span>
      </div>

      <div className="marketTools">
        <label className="searchBox"><Search size={18} /><input aria-label="搜索模型" placeholder="按名称、厂商或能力搜索" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
        <div className="filterChips" role="group" aria-label="筛选模型类型">
          {filters.map((item) => <button key={item} className={modality === item ? "selected" : ""} aria-pressed={modality === item} onClick={() => setModality(item)}>{item === "all" ? `全部 ${models.length}` : modalityLabels[item]}</button>)}
        </div>
      </div>

      {error && <div className="inlineError pageAlert" role="alert"><AlertCircle size={16} />{error}<button className="textButton" onClick={() => window.location.reload()}>重新加载</button></div>}
      {loading ? <div className="modelGrid" aria-label="模型加载中" aria-busy="true">{[1, 2, 3].map((item) => <div key={item} className="modelSkeleton" />)}</div> : !error && (
        <section className="catalogColumn" aria-label="平台模型目录">
          <div className="catalogHeading"><h2>平台模型</h2><span aria-live="polite">{filteredModels.length} 个</span></div>
          {filteredModels.length === 0 ? <div className="emptyPanel"><Search size={22} /><b>{models.length ? "没有符合条件的模型" : "平台目录暂未收录模型"}</b><p>{models.length ? "试试其他关键词或类型。" : "稍后再来查看模型目录。"}</p>{models.length > 0 && <button className="textButton" onClick={() => { setQuery(""); setModality("all"); }}>清除筛选</button>}</div> : (
            <div className="modelGrid">
              {filteredModels.map(({ model, capabilities }) => {
                const Icon = modalityIcons[model.modality];
                const brand = modelBranding(model);
                return <a key={model.id} className="modelCard" data-model={model.id} href={detailHref(model.id, query, modality)} onClick={onNavigate} aria-label={`${model.displayName} 模型详情`}>
                  <div className="modelCardTop"><span className="modelIcon">{brand ? <img className="providerLogo" src={brand.src} title={brand.label} alt="" aria-hidden="true" /> : <Icon size={18} aria-hidden="true" />}</span><span className="modelPills"><i className={`modalityPill ${model.modality}`}>{modalityLabels[model.modality]}</i><i className="catalogPill">目录</i></span></div>
                  <h3>{model.displayName}</h3><code className="modelId">{model.id}</code>
                  <p>{modelDescription(model)}</p>
                  <div className="capabilityTags">{capabilities.slice(0, 4).map((item) => <span key={item}>{item}</span>)}</div>
                  <div className="modelCardFoot"><span>{model.prices.length ? "计价信息已发布" : "价格暂未公布"}</span><b>模型详情 <ChevronRight size={14} /></b></div>
                </a>;
              })}
            </div>
          )}
        </section>
      )}
    </section>
  );
}
