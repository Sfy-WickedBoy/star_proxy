import { useEffect, useRef, useState, type MouseEventHandler } from "react";
import type { TocModel } from "./api";
import { VideoExamples } from "./video-examples";
import { CopyableId } from "./copy-button";
import { ArrowRight, X } from "./icons";
import { capabilityLabels, catalogPricing, displayAmount, modalityLabels, priceLabel, requestLimitLabel, unitLabel } from "./model-catalog";

type Props = {
  models: TocModel[];
  search: string;
  modelBase: string;
  onSelect: (ids: string[]) => void;
  onNavigate: MouseEventHandler<HTMLAnchorElement>;
};

function ComparisonDialog({ models, modelBase, search, onNavigate, onClose }: Omit<Props, "onSelect"> & { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const allVideo = models.every(m => m.modality === "video");
  const [showVideos, setShowVideos] = useState(false);
  const pricing = allVideo ? [] : models.map(catalogPricing);
  const metrics = [...new Set(pricing.flatMap((item) => item.prices.map(priceLabel)))];
  useEffect(() => {
    const dialog = ref.current!;
    if (dialog.showModal) dialog.showModal();
    else dialog.setAttribute("open", "");
    return () => dialog.close?.();
  }, []);

  return (
    <dialog ref={ref} aria-labelledby="compare-title" className="comparisonDialog"
      onCancel={onClose} onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <header>
        <div><h2 id="compare-title">模型对比</h2>{allVideo ? <div className="segmentGroup" role="group" aria-label="对比内容">
          <button aria-pressed={!showVideos} onClick={() => setShowVideos(false)}>能力与限制</button>
          <button aria-pressed={showVideos} onClick={() => setShowVideos(true)}>视频效果</button>
        </div> : <p>请按相同单位比较人民币单价。官方参考价不参与结算。</p>}</div>
        <button className="button" aria-label="关闭对比" onClick={onClose}><X size={20} /></button>
      </header>
      <div className="compareScroll" role="region" aria-label="模型对比表" tabIndex={0}>
        {showVideos && allVideo ? <VideoExamples models={models} mode="compare" /> : <table>
          <thead><tr>
            <th scope="col">模型</th>
            {models.map((model) => <th key={model.id} scope="col">
              <a className="textButton" href={`${modelBase}${encodeURIComponent(model.id)}${search}`}
                onClick={onNavigate}>{model.displayName} <ArrowRight size={16} /></a>
            </th>)}
          </tr></thead>
          <tbody>
            {!allVideo && <><tr><th scope="row">价格类型</th>{models.map((model, index) => {
              const item = pricing[index];
              return <td key={model.id} data-model={model.displayName}>
                {item.kind === "reference" ? <span className="referenceMark">官方参考价 · {item.month}</span>
                  : item.kind === "sale" ? (model.prices.length ? "销售价" : "销售价 · 仅供查阅") : "价格暂未公布"}
              </td>;
            })}</tr>
            {metrics.map((metric) => <tr key={metric}><th scope="row">{metric}</th>
              {models.map((model, index) => {
                const prices = pricing[index].prices.filter((price) => priceLabel(price) === metric);
                return <td key={model.id} data-model={model.displayName}>{!prices.length ? "—" :
                  prices.map((price) => <div className="compareRate" key={unitLabel(price)}>
                    <strong>¥{displayAmount(price)}</strong> {unitLabel(price)}
                  </div>)}</td>;
              })}
            </tr>)}
            </>}
            <tr><th scope="row">模型 ID</th>{models.map((model) =>
              <td key={model.id} data-model={model.displayName}><CopyableId value={model.id} /></td>)}</tr>
            {models.some((model) => model.releaseDate || model.compatibilityOnly) &&
              <tr><th scope="row">版本日期</th>{models.map((model) =>
                <td key={model.id} data-model={model.displayName}>
                  {model.releaseDate ?? (model.compatibilityOnly ? "兼容 ID" : "—")}
                </td>)}</tr>}
            <tr><th scope="row">类型</th>{models.map((model) =>
              <td key={model.id} data-model={model.displayName}>{modalityLabels[model.modality]}{model.manufacturer && ` · ${model.manufacturer}`}</td>)}</tr>
            <tr><th scope="row">能力</th>{models.map((model) =>
              <td key={model.id} data-model={model.displayName}>{capabilityLabels(model).join(" · ") || "暂未公布"}</td>)}</tr>
            <tr><th scope="row">单次限制</th>{models.map((model) =>
              <td key={model.id} data-model={model.displayName}>{requestLimitLabel(model)}</td>)}</tr>
          </tbody>
        </table>}
      </div>
    </dialog>
  );
}

export function ModelComparison({ models, modelBase, onSelect, search, onNavigate }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <aside className="comparisonTray" aria-label="已选对比模型">
      <div className="comparisonSelection">
        {models.map((model) => <button type="button" key={model.id} aria-label={`移除 ${model.displayName}`}
          onClick={() => onSelect(models.filter((item) => item.id !== model.id).map((item) => item.id))}>
          <span>{model.displayName}</span>{model.releaseDate && <time dateTime={model.releaseDate}>{model.releaseDate}</time>}<X size={16} />
        </button>)}
      </div>
      <button type="button" className="textButton" onClick={() => onSelect([])}>清空</button>
      <button type="button" className="button primary" disabled={models.length < 2} onClick={() => setOpen(true)}>
        {models.length === 1 ? "再选一个模型" : `对比模型（${models.length}/3）`}
      </button>
      {open && <ComparisonDialog modelBase={modelBase} models={models} search={search} onNavigate={onNavigate} onClose={() => setOpen(false)} />}
    </aside>
  );
}
