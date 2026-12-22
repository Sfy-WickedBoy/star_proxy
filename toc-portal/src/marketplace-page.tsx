import { type MouseEventHandler, useId, useLayoutEffect, useMemo, useRef } from "react";
import { AlertCircle, ChevronDown, ChevronRight, Layers3, Menu, Search, X } from "./icons";
import type { TocModel } from "./api";
import { catalogItem, catalogSearch, filterCatalog, listedModel, readCatalogFilters, type CatalogFilters } from "./catalog-filters";
import { CopyableId } from "./copy-button";
import { catalogPricing, modalityIcons, modalityLabels, pricePreview } from "./model-catalog";
import { examplesFor } from "./showcase";
import { ModelComparison } from "./model-comparison";

const COLLAPSED_COUNT = 20;

type Props = {
  accountOnly?: boolean;
  models: TocModel[];
  guest?: boolean;
  projectOnly?: boolean;
  onProjectOnly?: (only: boolean) => void;
  month: string | null;
  loading: boolean;
  error: string;
  filters: CatalogFilters;
  selected: string[];
  onSelect: (ids: string[]) => void;
  onFilters: (filters: CatalogFilters) => void;
  onRetry: () => void;
  onNavigate: MouseEventHandler<HTMLAnchorElement>;
};

function PricePreview({ model }: { model: TocModel }) {
  const pricing = catalogPricing(model);
  const prices = pricePreview(pricing.prices);
  return <div className="modelRates">
    {pricing.kind === "reference" && <small className="referenceMark">官方参考价 · {pricing.month}</small>}
    {pricing.kind === "sale" && !model.prices.length && <small className="catalogSaleMark">销售价 · 仅供查阅</small>}
    {prices.length ? prices.map(({ label, amount, unit }) =>
      <div key={label + unit}><span>{label}</span><span><strong>{amount}</strong> / {unit}</span></div>
    ) : <span>价格暂未公布</span>}
  </div>;
}

export function MarketplacePage({ models: allModels, guest = false, accountOnly = false, projectOnly, onProjectOnly, month, loading, error, filters, onFilters, onNavigate, selected, onSelect, onRetry }: Props) {
  const modelBase = guest ? "/workspace/models/" : "/workspace/app/models/";
  const models = useMemo(() => allModels.filter(listedModel), [allModels]);
  const catalog = useMemo(() => models.map(catalogItem), [models]);
  const modalities = [...new Set(models.map((model) => model.modality))];
  const vendors = [...new Set(catalog.map((item) => item.vendor))].sort((a, b) => a.localeCompare(b, "zh-CN"));
  const features = [...new Set(catalog.flatMap((item) => item.features))];
  const enterprise = Boolean(onProjectOnly);
  const available = catalog.filter((item) => item.model.projectAccess);
  const results = filterCatalog(projectOnly ? available : catalog, filters);
  // Prioritize available cards without reordering the filters when the project changes.
  if (enterprise && !projectOnly) results.sort((a, b) => Number(b.model.projectAccess) - Number(a.model.projectAccess));
  const canExpand = results.length > COLLAPSED_COUNT;
  const expanded = canExpand && filters.expanded;
  const visible = expanded ? results : results.slice(0, COLLAPSED_COUNT);
  const gridId = useId();
  const grid = useRef<HTMLDivElement>(null);
  const focusAfterToggle = useRef(false);
  const search = catalogSearch(filters);
  const active = filters.query || filters.modality !== "all" || filters.vendor || filters.capability || filters.priced || projectOnly;
  const chosen = selected.flatMap((id) => models.filter((item) => item.id === id));
  const change = (update: Partial<CatalogFilters>) => onFilters({ ...filters, ...update, expanded: false });
  const clear = () => {
    onProjectOnly?.(false);
    onFilters({ ...readCatalogFilters(""), list: filters.list });
  };

  // Move to the first newly available model only on an explicit toggle.
  // Returning from details restores the catalog's previous scroll position.
  useLayoutEffect(() => {
    if (!focusAfterToggle.current) return;
    focusAfterToggle.current = false;
    const card = grid.current?.children[expanded ? COLLAPSED_COUNT : 0];
    card?.querySelector<HTMLAnchorElement>(".modelLink")?.focus({ preventScroll: true });
    card?.scrollIntoView?.({ block: expanded ? "nearest" : "start", behavior: "instant" });
  }, [expanded]);

  return (
    <section className="marketplacePage">
      <div className="pageTitleRow">
        <h1>模型广场</h1>
        <div className="segmentGroup" role="group" aria-label="目录视图">
          <button aria-pressed={!filters.list} onClick={() => onFilters({ ...filters, list: false })}><Layers3 size={18} />卡片</button>
          <button aria-pressed={filters.list} onClick={() => onFilters({ ...filters, list: true })}><Menu size={18} />列表</button>
        </div>
        <span className="catalogMonth">{month && `${month} · `}{enterprise && "公开标价 · "}人民币税前价</span>
      </div>
      {enterprise && <p className="guestNotice">同一项目的有效业务 Key 共享已开通的模型。调用时会分别校验每把 Key 的 IP 白名单、有效期和额度。</p>}
      <p className="guestNotice">{guest || accountOnly || enterprise ? "优先展示平台公开标价。" : "优先展示项目销售价。"}官方参考价来自标注月份的价目，仅供比较，不参与结算。</p>
      <div className="catalogToolbar">
        <div className="filterChips" role="group" aria-label="筛选模型类型">
          <button aria-pressed={!projectOnly && filters.modality === "all"} className={!projectOnly && filters.modality === "all" ? "selected" : ""}
            onClick={() => { onProjectOnly?.(false); change({ modality: "all" }); }}>全部 {loading || error ? "—" : models.length}</button>
          {enterprise && <button className={projectOnly ? "selected" : ""} aria-pressed={Boolean(projectOnly)}
            disabled={projectOnly === undefined} onClick={() => onProjectOnly?.(!projectOnly)}>
            项目可用 {projectOnly === undefined ? "—" : available.length}
          </button>}
          {modalities.map((item) => {
            const Icon = modalityIcons[item];
            return <button key={item} className={filters.modality === item ? "selected" : ""} aria-pressed={filters.modality === item}
              onClick={() => change({ modality: item })}><Icon size={18} />{modalityLabels[item]}</button>;
          })}
        </div>
      </div>
      <div className="marketTools">
        <div className="searchBox">
          <Search size={19} /><input aria-label="搜索模型" placeholder="搜索名称、模型 ID、版本日期或能力" value={filters.query}
            onChange={(event) => change({ query: event.target.value })} />
          {filters.query && <button aria-label="清空搜索" onClick={() => change({ query: "" })}><X size={18} /></button>}
        </div>
        <select aria-label="模型厂商" value={filters.vendor} onChange={(event) => change({ vendor: event.target.value })}>
          <option value="">全部厂商</option>
          {filters.vendor && !vendors.includes(filters.vendor) && <option>{filters.vendor}</option>}
          {vendors.map((vendor) => <option key={vendor}>{vendor}</option>)}
        </select>
        <select aria-label="模型能力" value={filters.capability} onChange={(event) => change({ capability: event.target.value })}>
          <option value="">全部能力</option>
          {filters.capability && !features.includes(filters.capability) && <option>{filters.capability}</option>}
          {features.map((feature) => <option key={feature}>{feature}</option>)}
        </select>
        <label className="checkOption">
          <input type="checkbox" checked={filters.priced} onChange={(event) => change({ priced: event.target.checked })} />
          仅看有价格（含参考价）
        </label>
      </div>
      {error && <div className="inlineError pageAlert" role="alert"><AlertCircle size={16} />{error}
        <button className="textButton" onClick={onRetry}>重新加载</button></div>}
      {loading ? <div className="modelGrid" aria-label="模型加载中" aria-busy="true">{[1, 2, 3].map((item) => <div key={item} className="modelSkeleton" />)}</div> : !error && (
        <section className="catalogColumn" aria-label="平台模型目录">
          <div className="catalogHeading">
            <span aria-live="polite">{canExpand
              ? `已显示 ${visible.length} / ${results.length} 个模型`
              : active ? `找到 ${results.length} 个模型` : `共 ${models.length} 个模型`}</span>
            {active && <button className="textButton" onClick={clear}>清除筛选</button>}
            <span className={chosen.length === 3 ? "catalogHint full" : "catalogHint"}>{chosen.length === 3 ? "已选满 3 个，请先移除一个再添加" : "选择 2–3 个模型进行对比"}</span>
          </div>
          {!results.length ? <div className="emptyPanel">
            <Search size={22} /><b>{models.length ? "没有符合条件的模型" : "平台目录暂未收录模型"}</b>
            <p>{projectOnly && available.length === 0 ? "当前项目没有可用模型，请联系管理员核对项目模型和渠道配置。"
              : models.length ? "试试其他关键词，或清除筛选条件。" : "稍后再来查看模型目录。"}</p>
          </div> : (
            <div ref={grid} id={gridId} className={filters.list ? "modelGrid asList" : "modelGrid"}>
              {visible.map(({ model, vendor, features, brand }) => {
                const Icon = modalityIcons[model.modality];
                const checked = selected.includes(model.id);
                return <article key={model.id} className={`modelCard${checked ? " chosen" : ""}`} data-model={model.id}>
                  <div className="modelIdentity">
                    <a aria-label={`${model.displayName} 模型详情`} href={`${modelBase}${encodeURIComponent(model.id)}${search}`}
                      onClick={onNavigate} className="modelLink">
                      <span className="modelVendor">
                        {brand ? <img className="providerLogo" src={brand.src} alt="" /> : <Icon size={22} />}
                        {vendor} · {modalityLabels[model.modality]}{enterprise ? <span className="projectAvailability" data-enabled={model.projectAccess === true}>
                          {model.projectAccess === null ? "权限待确认" : model.projectAccess ? "项目可用" : "项目不可用"}
                        </span> : catalogPricing(model).kind === "unavailable" && " · 目录收录"}
                      </span>
                      <h3>{model.displayName}</h3>
                      {model.releaseDate && <time className="modelRelease" dateTime={model.releaseDate}>标准版 · {model.releaseDate}</time>}
                    </a>
                    <CopyableId value={model.id} />
                  </div>
                  <div className="capabilityTags">{features.map((item) => <span key={item}>{item}</span>)}</div>
                  <PricePreview model={model} />
                  <div className="modelCardFoot">
                    <label className="checkOption"><input type="checkbox" aria-label={`对比 ${model.displayName}`} checked={checked}
                      disabled={!checked && chosen.length >= 3}
                      onChange={() => onSelect(checked ? selected.filter((id) => id !== model.id) : [...selected, model.id])} />
                      {checked ? "已选对比" : "对比"}
                    </label>
                    {examplesFor([model]).length > 0 && <a className="textButton watchExample"
                      href={modelBase + encodeURIComponent(model.id) + search + "#examples"} onClick={onNavigate}>看效果</a>}
                    <b aria-hidden="true">模型详情 <ChevronRight size={16} /></b>
                  </div>
                </article>;
              })}
            </div>
          )}
          {canExpand && <div className="catalogMore">
            <button type="button" className="button" aria-expanded={expanded} aria-controls={gridId} onClick={() => {
              focusAfterToggle.current = true;
              onFilters({ ...filters, expanded: !expanded });
            }}>
              <ChevronDown size={18} aria-hidden="true" />
              {expanded ? `收起至前 ${COLLAPSED_COUNT} 个` : "展开全部"}
            </button>
            <span>{expanded ? `已显示全部 ${results.length} 个模型` : `还有 ${results.length - visible.length} 个模型未显示`}</span>
          </div>}
          {chosen.length > 0 && <ModelComparison modelBase={modelBase} search={search} models={chosen} onSelect={onSelect} onNavigate={onNavigate} />}
        </section>
      )}
    </section>
  );
}
