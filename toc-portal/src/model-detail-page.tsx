import { Fragment, type MouseEventHandler } from "react";
import { AlertCircle, ArrowLeft, ArrowRight, BarChart3, KeyRound } from "./icons";
import type { TocModel } from "./api";
import { CopyableId, CopyButton } from "./copy-button";
import { modelBranding } from "./model-brand-icons";
import { catalogPricing, dimensionLabel, displayAmount, modalityLabels, priceAmount, priceLabel, priceUnit, requestLimitItems } from "./model-catalog";
import { modelProfile } from "./model-profile";
import { VideoExamples } from "./video-examples";
import { RequestExample } from "./request-example";

type Props = {
  origin?: string;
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

function jumpTo(section: "pricing" | "example") {
  const target = document.getElementById(section);
  target?.focus({ preventScroll: true });
  target?.scrollIntoView?.({ block: "start" });
}

function ModelSpecs({ model }: { model: TocModel }) {
  const { description, facts, routes } = modelProfile(model);
  const limits = requestLimitItems(model);
  return <>
    {description && <p className="detailIntro">{description}</p>}
    <div className="modelSpecs">
      <section>
        <h2>模型规格</h2>
        {facts.length ? <dl>{facts.map(([name, value]) =>
          <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl> : <p>详细规格暂未公布。</p>}
      </section>
      <section>
        <h2>个人调用限制</h2>
        {limits.length ? <ul>{limits.map(item => <li key={item}>{item}</li>)}</ul>
          : <>
            <p>暂未开放个人额度计费。已有业务 Key 的用户可以通过以下接口核对项目权限和单价。</p>
            <dl className="lookupRoutes">
              <div><dt>可用模型</dt><dd><code>GET /v1/models</code></dd></div>
              <div><dt>项目价格</dt><dd><code>GET /v1/pricing</code></dd></div>
            </dl>
          </>}
      </section>
    </div>
    {routes.length > 0 && <section className="modelRoutes" aria-label="接口路径">
      <h2>接口路径</h2>
      {routes.map(([method, path, usage]) => <div key={path}>
        <b>{method}</b>
        <code>{path.slice(1).split("/").map((part, i) => <Fragment key={i}><wbr />/{part}</Fragment>)}</code>
        <CopyButton value={path} label={`复制接口路径 ${path}`} iconOnly />
        <span>{usage}</span>
      </div>)}
      {(model.modality === "image" || model.modality === "video") &&
        <p>创建任务请携带 Idempotency-Key，同一请求重试时复用原值。结果链接可能过期，请及时保存。</p>}
    </section>}
  </>;
}

const metricOrder = ["input_tokens", "output_tokens", "cached_input_tokens", "video_second", "image", "characters", "audio_second"];

function PriceList({ model, month, guest }: { model: TocModel; month: string | null; guest: boolean }) {
  const pricing = catalogPricing(model);
  const reference = pricing.kind === "reference";
  const period = reference ? pricing.month : month;
  const title = reference ? "官方参考价" : pricing.kind === "unavailable" ? "计价信息" : guest ? "公开标价" : "项目销售价";
  const prices = [...pricing.prices].sort((a, b) =>
    metricOrder.indexOf(a.metric) - metricOrder.indexOf(b.metric) ||
    (a.dimension ?? "").localeCompare(b.dimension ?? "", "en", { numeric: true }));
  return <section id="pricing" tabIndex={-1} className="priceList" aria-label="当前计价">
    <div className="sectionLabel">
      <h2 className={reference ? "referenceMark" : undefined}>{title}</h2>
      {prices.length > 0 && <span>{period && `${period} · `}{reference ? "人民币" : "人民币税前价"}</span>}
    </div>
    {reference && <p className="referenceNote">此历史价目仅供比较，不参与结算。外币价格按当时汇率折算，实际项目价格请查询 /v1/pricing。</p>}
    {pricing.kind === "sale" && !model.prices.length && <p className="referenceNote">以下为已配置的销售价，当前仅供查阅。未列出的计价项不代表免费。</p>}
    {prices.length ? <table className="tariffTable">
      <thead><tr><th scope="col">计价项与适用条件</th><th scope="col">计价单位</th><th scope="col">单价</th></tr></thead>
      <tbody>{prices.map(price => {
        const condition = dimensionLabel(price);
        const discounted = "listPriceYuan" in price && priceAmount(price.listPriceYuan) !== displayAmount(price);
        return <tr key={`${price.metric}:${price.dimension ?? ""}:${price.unitSize}`}>
          <th scope="row">{priceLabel(price)}{condition && <small>{condition}</small>}</th>
          <td>{priceUnit(price)}</td>
          <td><strong>¥{displayAmount(price)}</strong>{discounted && <small>标价 ¥{priceAmount(price.listPriceYuan)}</small>}</td>
        </tr>;
      })}</tbody>
    </table> : <p className="noPrice">价格暂未公布。当前没有可展示的售价或官方参考价。</p>}
  </section>;
}

export function ModelDetailPage({ model, origin, accountOnly = false, month, loading, error, returnSearch, onNavigate, onRetry, onKeys, onUsage }: Props) {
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
                <p>{[brand?.label || model.manufacturer, modalityLabels[model.modality]].filter(Boolean).join(" · ")}</p>
              </div>
            </div>
            <div className="detailBadges">
              {enterprise && <span className="projectAvailability" data-enabled={model.projectAccess === true}>
                {model.projectAccess === null ? "权限待确认" : model.projectAccess ? "项目可用" : "项目不可用"}
              </span>}
              {!accountOnly && onUsage && <button className="button" onClick={() => onUsage(model.id)}><BarChart3 size={17} />查看用量</button>}
              {catalogPricing(model).kind !== "unavailable" && <button className="button" onClick={() => jumpTo("pricing")}>查看价格</button>}
              <button className="button primary" onClick={() => jumpTo("example")}>接入示例 <ArrowRight size={17} /></button>
            </div>
          </header>
          <ModelSpecs model={model} />
          {model.modality === "video" && <VideoExamples models={[model]} mode="detail" />}
          <PriceList model={model} month={month} guest={!onKeys || accountOnly || enterprise} />
          {enterprise && <p className="projectPriceNote">公开标价仅供参考，实际价格请用项目 Key 查询 /v1/pricing。</p>}
          <section id="example" tabIndex={-1} className="exampleSection">
            <h2>接入示例</h2>
            <p className="catalogCallNotice" role="note">{accountOnly ? "当前仅开放目录浏览，示例供接入时参考。" : model.projectAccess === false
              ? "当前项目暂不可调用此模型。你仍可查看示例，或联系管理员开通。"
              : "实际可用的模型取决于项目渠道配置。首次调用前，请用自己的 Key 查询可用模型。"}</p>
            <RequestExample model={model} origin={origin} />
          </section>
          <div className="detailActions">
            {accountOnly ? null : onKeys ? <button className="button" onClick={onKeys}><KeyRound size={17} />{enterprise ? "查看项目 Key" : "管理 API Key"}</button>
              : <a className="button primary" href="/workspace/app/?view=keys"><KeyRound size={17} />登录工作台</a>}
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
