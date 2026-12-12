import { type MouseEventHandler, useState } from "react";
import { AlertCircle, ArrowLeft, ArrowRight, Check, CheckCircle2, CircleDollarSign, Code2, Copy, Layers3, ShieldCheck } from "./icons";

import type { TocModel } from "./api";
import { modelBranding } from "./model-brand-icons";
import { capabilityLabels, metricLabels, modalityLabels, modelSnippet, requestLimitLabel, unitLabel } from "./model-catalog";

type ModelDetailPageProps = {
  model: TocModel | undefined;
  loading: boolean;
  error: string;
  returnSearch: string;
  onNavigate: MouseEventHandler<HTMLAnchorElement>;
};

function returnHref(search: string) {
  const source = new URLSearchParams(search);
  const params = new URLSearchParams();
  const query = source.get("q");
  const modality = source.get("modality");
  if (query) params.set("q", query);
  if (modality === "text" || modality === "image" || modality === "video" || modality === "audio" || modality === "embedding") {
    params.set("modality", modality);
  }
  return `/workspace/app/${params.size ? `?${params.toString()}` : ""}`;
}

export function ModelDetailPage({ model, loading, error, returnSearch, onNavigate }: ModelDetailPageProps) {
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState("");
  const backHref = returnHref(returnSearch);

  async function copySnippet(snippet: string) {
    try {
      await navigator.clipboard.writeText(snippet);
      setCopied(true);
      setCopyError("");
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
      setCopyError("复制失败，请手动选择示例并复制。");
    }
  }

  return (
    <>
      <a className="modelBackLink" href={backHref} onClick={onNavigate}><ArrowLeft size={16} />返回模型目录</a>
      {loading ? <section className="modelDetailLoading" aria-busy="true"><div className="modelSkeleton" /><span>正在加载模型…</span></section> : error ? (
        <div className="inlineError pageAlert" role="alert"><AlertCircle size={16} />{error}<button className="textButton" onClick={() => window.location.reload()}>重新加载</button></div>
      ) : model ? (
        <ModelDetails model={model} copied={copied} copyError={copyError} onCopy={(snippet) => void copySnippet(snippet)} />
      ) : (
        <section className="modelUnavailable" role="status">
          <span className="unavailableMark" aria-hidden="true">—</span>
          <h1>模型暂不可用</h1>
          <p>返回目录查看平台收录的其他模型。</p>
          <a className="button primary" href={backHref} onClick={onNavigate}>返回模型目录</a>
        </section>
      )}
    </>
  );
}

function ModelDetails({ model, copied, copyError, onCopy }: { model: TocModel; copied: boolean; copyError: string; onCopy: (snippet: string) => void }) {
  const modes = capabilityLabels(model);
  const snippet = modelSnippet(model);
  const brand = modelBranding(model);
  const billingUnit = model.prices.length === 0 ? "价格暂未公布" : model.modality === "text" ? "按输入与输出 Token" : model.modality === "image" ? "按生成图片" : model.modality === "video" ? "按输出视频秒数" : "按真实成功用量";

  return (
    <article className="modelDetail" aria-label={`${model.displayName} 模型详情`}>
      <header className="detailTitle"><div className="detailName">{brand && <img className="providerLogo detailProviderLogo" src={brand.src} title={brand.label} alt="" aria-hidden="true" />}<div><h1>{model.displayName}</h1><code>{model.id}</code>{model.manufacturer && <p className="modelManufacturer">{model.manufacturer}</p>}</div></div><div className="detailBadges"><span className={`modalityPill ${model.modality}`}>{modalityLabels[model.modality]}</span><span className="catalogPill">目录</span></div></header>
      <div className="detailFacts">
        <div><Code2 size={17} /><span>接口</span><strong>{modes.join(" / ") || "按目录能力调用"}</strong></div>
        <div><Layers3 size={17} /><span>支持能力</span><strong>{modes.length ? modes.join(" · ") : "以模型目录为准"}</strong></div>
        <div><CircleDollarSign size={17} /><span>计费方式</span><strong>{billingUnit}</strong></div>
      </div>
      <div className="priceNotice"><span><CircleDollarSign size={18} /></span><div><b>{model.prices.length ? "按真实用量结算" : "价格暂未公布"}</b><small>{model.prices.length ? "扣款按实际用量和当前价格计算。" : "该模型尚无已发布的计价规则。"}</small></div></div>
      <div className="priceNotice limitNotice"><span><ShieldCheck size={18} /></span><div><b>单次调用限制</b><small>{requestLimitLabel(model)}</small></div></div>
      <div className="catalogCallNotice" role="note">模型渠道由平台按项目配置；尚未配置渠道时，调用会返回统一的模型不可用错误。</div>
      <section className="priceList" aria-label="当前计价">
        <div className="sectionLabel"><b>当前价格</b></div>
        {model.prices.length ? model.prices.map((price) => <div className="priceRow" key={`${price.metric}:${price.dimension ?? ""}`}><span>{metricLabels[price.metric] ?? price.metric}<small>{unitLabel(price)}</small></span><strong>¥{price.effectivePriceYuan}</strong></div>) : <p className="noPrice">当前没有已发布的价格。</p>}
        <div className="priceFoot">适用月份以模型目录标注为准，价格为人民币税前价。</div>
      </section>
      <section className="codeSample" aria-label="接入示例">
        <div className="codeHead"><span><i />请求示例</span><button type="button" onClick={() => onCopy(snippet)} aria-label="复制接入示例">{copied ? <Check size={17} /> : <Copy size={17} />}</button></div>
        <pre><code>{snippet}</code></pre>
        {copyError && <p className="inlineError" role="status">{copyError}</p>}
      </section>
      <div className="detailActions"><button className="button primary" type="button" onClick={() => onCopy(snippet)}>{copied ? <CheckCircle2 size={16} /> : <Copy size={16} />}{copied ? "示例已复制" : "复制请求示例"}</button><a className="textButton" href="/workspace/docs/">API 文档 <ArrowRight size={15} /></a></div>
    </article>
  );
}
