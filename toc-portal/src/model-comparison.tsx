import { useEffect, useRef, useState, type MouseEventHandler } from "react";
import type { TocModel } from "./api";
import { CopyableId } from "./copy-button";
import { ArrowRight, X } from "./icons";
import { capabilityLabels, modalityLabels, priceAmount, priceLabel, requestLimitLabel, unitLabel } from "./model-catalog";

type Props = {
  models: TocModel[];
  search: string;
  modelBase: string;
  onSelect: (ids: string[]) => void;
  onNavigate: MouseEventHandler<HTMLAnchorElement>;
};

function ComparisonDialog({ models, modelBase, search, onNavigate, onClose }: Omit<Props, "onSelect"> & { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const metrics = [...new Set(models.flatMap((model) => model.prices.map(priceLabel)))];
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
        <div><h2 id="compare-title">模型对比</h2><p>人民币税前价，按每档标注的用量单位计费。</p></div>
        <button className="button" aria-label="关闭对比" onClick={onClose}><X size={20} /></button>
      </header>
      <div className="compareScroll" role="region" aria-label="模型对比表" tabIndex={0}>
        <table>
          <thead><tr>
            <th scope="col">模型</th>
            {models.map((model) => <th key={model.id} scope="col">
              <a className="textButton" href={`${modelBase}${encodeURIComponent(model.id)}${search}`}
                onClick={onNavigate}>{model.displayName} <ArrowRight size={16} /></a>
            </th>)}
          </tr></thead>
          <tbody>
            {metrics.map((metric) => <tr key={metric}><th scope="row">{metric}</th>
              {models.map((model) => {
                const prices = model.prices.filter((price) => priceLabel(price) === metric);
                return <td key={model.id} data-model={model.displayName}>{!model.prices.length ? "价格暂未公布" : !prices.length ? "—" :
                  prices.map((price) => <div className="compareRate" key={unitLabel(price)}>
                    <strong>¥{priceAmount(price.effectivePriceYuan)}</strong> {unitLabel(price)}
                  </div>)}</td>;
              })}
            </tr>)}
            {!metrics.length && <tr><th scope="row">价格</th><td colSpan={models.length}>价格暂未公布</td></tr>}
            <tr><th scope="row">模型 ID</th>{models.map((model) =>
              <td key={model.id} data-model={model.displayName}><CopyableId value={model.id} /></td>)}</tr>
            <tr><th scope="row">类型</th>{models.map((model) =>
              <td key={model.id} data-model={model.displayName}>{modalityLabels[model.modality]}{model.manufacturer && ` · ${model.manufacturer}`}</td>)}</tr>
            <tr><th scope="row">能力</th>{models.map((model) =>
              <td key={model.id} data-model={model.displayName}>{capabilityLabels(model).join(" · ") || "暂未公布"}</td>)}</tr>
            <tr><th scope="row">单次限制</th>{models.map((model) =>
              <td key={model.id} data-model={model.displayName}>{requestLimitLabel(model)}</td>)}</tr>
          </tbody>
        </table>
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
          <span>{model.displayName}</span><X size={16} />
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
