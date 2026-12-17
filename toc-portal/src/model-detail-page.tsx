import type { MouseEventHandler } from "react";
import { AlertCircle, ArrowLeft, ArrowRight, BarChart3, KeyRound, Layers3, ShieldCheck } from "./icons";
import type { TocModel } from "./api";
import { CopyableId } from "./copy-button";
import { modelBranding } from "./model-brand-icons";
import { capabilityLabels, modalityLabels, priceAmount, priceLabel, requestLimitLabel, unitLabel } from "./model-catalog";
import { RequestExample } from "./request-example";

type Props = {
  model: TocModel | undefined;
  month: string | null;
  loading: boolean;
  error: string;
  returnSearch: string;
  onNavigate: MouseEventHandler<HTMLAnchorElement>;
  onRetry: () => void;
  accountOnly?: boolean;
  onKeys?: () => void;
  onUsage?: (id: string) => void;
};

export function ModelDetailPage({ model, accountOnly = false, month, loading, error, returnSearch, onNavigate, onRetry, onKeys, onUsage }: Props) {
  const backHref = (onKeys ? "/workspace/app/" : "/workspace/models/") + returnSearch;
  const brand = model && modelBranding(model);
  const enterprise = model?.projectAccess !== undefined;

  return (
    <>
      <a className="modelBackLink" href={backHref} onClick={onNavigate}><ArrowLeft size={16} />返回模型目录</a>
      {loading ? <section className="modelDetailLoading" aria-busy="true"><div className="modelSkeleton" />正在加载模型…</section> : error ? (
        <div className="inlineError pageAlert" role="alert"><AlertCircle size={16} />{error}<button className="textButton" onClick={onRetry}>重新加载</button></div>
      ) : model ? (
        <article className="modelDetail" aria-label={`${model.displayName} 模型详情`}>
          <header className="detailTitle">
            <div className="detailName">
              {brand && <img className="providerLogo detailProviderLogo" src={brand.src} alt="" />}
              <div><h1>{model.displayName}</h1><CopyableId value={model.id} />
                <p>{model.manufacturer && `${model.manufacturer} · `}{modalityLabels[model.modality]}</p>
              </div>
            </div>
            <div className="detailBadges">
              {enterprise && <span className="projectAvailability" data-enabled={model.projectAccess === true}>
                {model.projectAccess === null ? "权限待确认" : model.projectAccess ? "项目可用" : "项目不可用"}
              </span>}
              {!accountOnly && onUsage && <button className="button" onClick={() => onUsage(model.id)}><BarChart3 size={17} />查看用量</button>}
              <button className="button primary" onClick={() => document.getElementById("example")?.focus()}>接入示例 <ArrowRight size={17} /></button>
            </div>
          </header>
          <div className="priceNotice">
            <Layers3 size={19} /><div><b>支持能力</b><small>{capabilityLabels(model).join(" · ") || "暂未公布"}</small></div>
          </div>
          <div className="priceNotice">
            <ShieldCheck size={19} /><div><b>{enterprise ? "公开参考限制" : "单次调用限制"}</b><small>{requestLimitLabel(model)}</small></div>
          </div>
          <section className="priceList" aria-label="当前计价">
            <div className="sectionLabel"><h2>{onKeys && !enterprise && !accountOnly ? "当前价格" : "公开标价"}</h2><span>{month && `${month} · `}人民币税前价</span></div>
            {enterprise && <p className="projectPriceNote">公开标价仅供参考，实际价格请用项目 Key 查询 /v1/pricing。</p>}
            {model.prices.length ? model.prices.map((price) =>
              <div className="priceRow" key={`${price.metric}:${price.dimension ?? ""}`}>
                <span>{priceLabel(price)}<small>{unitLabel(price)}</small></span><strong>¥{priceAmount(price.effectivePriceYuan)}</strong>
              </div>) : <p className="noPrice">价格暂未公布</p>}
          </section>
          <section id="example" tabIndex={-1} className="exampleSection">
            <h2>接入示例</h2>
            <p className="catalogCallNotice" role="note">{accountOnly ? "当前仅开放目录浏览，示例供接入时参考。" : model.projectAccess === false
              ? "当前项目暂不可调用此模型。你仍可查看示例，或联系管理员开通。"
              : "实际可用的模型取决于项目渠道配置。首次调用前，请用自己的 Key 查询可用模型。"}</p>
            <RequestExample model={model} />
          </section>
          <div className="detailActions">
            {accountOnly ? null : onKeys ? <button className="button" onClick={onKeys}><KeyRound size={17} />{enterprise ? "查看项目 Key" : "管理 API Key"}</button>
              : <a className="button primary" href="/workspace/app/?view=keys"><KeyRound size={17} />登录并创建 API Key</a>}
            <a className="textButton" href="/workspace/docs/">API 文档 <ArrowRight size={16} /></a>
          </div>
        </article>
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
