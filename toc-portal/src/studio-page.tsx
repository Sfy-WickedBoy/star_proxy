import { PublicFooter, PublicHeader } from "./public-header";

const tools = [
  ["library", "素材库"], ["models", "模型测试"],
];

export function StudioPage() {
  const demo = typeof document !== "undefined" && document.documentElement.hasAttribute("data-local-lab");
  return <div className="publicSite">
    <PublicHeader current="studio" />
    <main className="studioPage">
      <div className="pageTitleRow">
        <h1>创作空间</h1>
        <a className="textButton" href="/workspace/app/">返回工作台</a>
      </div>
      <nav aria-label="创作空间功能" className="studioNav">
        {tools.map(([id, label]) => demo && id !== "models" ? <span key={id} aria-disabled="true">{label}</span> :
          <a key={id} href={demo ? "/lab/" : "/workspace/studio/tools/?view=" + id}>{demo ? "本机模型测试" : label}</a>)}
      </nav>
      {demo && <p role="note">本机演示仅开放模拟 Chat 测试，请勿使用生产密钥。</p>}
      <p>请使用工作台已授权的业务 Key 进入工具。实际调用可能产生费用。</p>
    </main>
    <PublicFooter />
  </div>;
}
