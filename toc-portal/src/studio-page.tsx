import type { TocModel } from "./api";
import { PublicFooter, PublicHeader } from "./public-header";
import { examplesFor, hasExamples } from "./showcase";
import { VideoExamples } from "./video-examples";
import { useCustomerData } from "./use-customer-data";

const tools = [
  ["create", "视频生成"], ["library", "素材库"], ["models", "模型测试"], ["tasks", "任务记录"],
];

export function StudioPage() {
  const demo = typeof document !== "undefined" && document.documentElement.hasAttribute("data-local-lab");
  const catalog = useCustomerData<{ data: TocModel[] }>(hasExamples ? "/api/public/models" : null);
  const models = catalog.data?.data ?? [];
  const show = examplesFor(models).length > 0;
  return <div className="publicSite">
    <PublicHeader current="studio" />
    <main className="studioPage">
      <div className="pageTitleRow">
        <h1>创作空间</h1>
        <a className="textButton" href="/workspace/app/">返回工作台</a>
      </div>
      <nav aria-label="创作空间功能" className="studioNav">
        <a href="/workspace/studio/" aria-current="page">视频效果</a>
        {tools.map(([id, label]) => demo && id !== "models" ? <span key={id} aria-disabled="true">{label}</span> :
          <a key={id} href={demo ? "/lab/" : "/workspace/studio/tools/?view=" + id}>{demo ? "本机模型测试" : label}</a>)}
      </nav>
      {demo && <p role="note">本机演示仅开放模拟 Chat 测试，请勿使用生产密钥。</p>}
      {catalog.loading ? <p role="status">正在加载示例视频…</p> :
        catalog.error ? <p role="alert">暂时无法加载示例视频。<button className="textButton" onClick={catalog.reload}>重新加载</button></p> :
        show ? <VideoExamples models={models} mode="studio" /> :
        <section className="studioEmpty">
          <svg viewBox="0 0 72 60" width="72" height="60" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.5">
            <rect x="5" y="12" width="53" height="42" rx="9"/><path d="M26 25v16l13-8Z" strokeLinejoin="round"/>
            <path d="M58 0q1 12 13 13-12 1-13 13-1-12-13-13Q57 12 58 0Z" fill="currentColor" stroke="none"/>
          </svg>
          <h2>暂无公开示例视频</h2>
          <p>可以先浏览视频模型，或选择已有的业务 Key 开始创作。</p>
          <a className="button" href="/workspace/models/?modality=video">浏览视频模型</a>
        </section>}
      {!demo && <div className="studioStart">
        <div><h2>用自己的提示词生成视频</h2><p>可直接选择工作台中的业务 Key。提交生成或真实测试可能产生费用。</p></div>
        <a className="button primary" href="/workspace/studio/tools/?view=create">去生成视频</a>
      </div>}
    </main>
    <PublicFooter />
  </div>;
}
