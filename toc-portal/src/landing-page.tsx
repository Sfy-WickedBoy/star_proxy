import { useState } from "react";
import { CopyButton } from "./copy-button";
import { ArrowRight, BarChart3, KeyRound, Layers3 } from "./icons";
import { languages, requestExample, type Language } from "./model-examples";
import { PublicFooter, PublicHeader } from "./public-header";
import site from "./site-brand.json";

const links = [
  { icon: Layers3, title: "挑选模型", body: "按厂商和能力筛选，并排对比模型能力和调用限制。", href: "/workspace/models/" },
  { icon: KeyRound, title: "创建 API Key", body: "为不同应用分配密钥，设置访问 IP 和到期时间。", href: "/workspace/app/?view=keys" },
  { icon: BarChart3, title: "核对用量", body: "按模型、Key 或日期查看记录，用请求 ID 定位一次调用。", href: "/workspace/app/?view=usage" },
];

export function LandingPage({ origin = window.location.origin }: { origin?: string }) {
  const [language, setLanguage] = useState<Language>("cURL");
  const example = requestExample(origin, undefined, "models", language);
  return (
    <div className="publicSite landingSite">
      <PublicHeader current="home" />
      <main>
        <section className="landingHero">
          <div className="landingHeroCopy">
            <h1>{site.name}</h1>
            <p>用一套 API 接入文本、图片、视频和音频模型。先看生成效果、比较模型能力，再到工作台创建 API Key、查看用量。</p>
            <div className="landingActions">
              <a className="publicButton publicButtonPrimary" href="/workspace/models/">浏览模型 <ArrowRight size={19} /></a>
              <a className="publicButton publicButtonQuiet" href="/workspace/studio/">看视频效果</a>
              <a className="textButton" href="/workspace/docs/">阅读 API 文档</a>
            </div>
          </div>
          <section className="landingRequestCard codeSample" aria-label="查询可用模型的代码示例">
            <div className="requestCardTop">
              <div className="segmentGroup" role="group" aria-label="代码示例语言">
                {languages.map((value) =>
                  <button key={value} aria-pressed={value === language} onClick={() => setLanguage(value)}>{value}</button>)}
              </div>
              <CopyButton label="复制示例" value={example} className="codeCopy" />
            </div>
            <div className="landingCode">
              <code className="requestEndpoint">GET /v1/models</code>
              <pre><code>{example}</code></pre>
            </div>
            <p>{language === "cURL" ? "在 Bash 终端中" : language === "PowerShell" ? "在 Windows PowerShell 中" : "在服务端"}替换 <code>&lt;YOUR_API_KEY&gt;</code>，即可查询这把 Key 能调用的模型。</p>
          </section>
        </section>

        <section className="landingFeatures" aria-labelledby="landing-features-title">
          <div className="sectionIntro"><h2 id="landing-features-title">从选模型到查用量</h2></div>
          <div className="featureGrid">
            {links.map(({ icon: Icon, title, href, body }) => (
              <a key={title} className="featureCard" href={href}>
                <Icon size={28} />
                <h3>{title} <ArrowRight size={18} /></h3><p>{body}</p>
              </a>
            ))}
          </div>
        </section>
        <section className="landingSteps" aria-labelledby="landing-faq">
          <div className="stepsIntro"><h2 id="landing-faq">接入前常见问题</h2></div>
          <div className="landingAnswers">
            <details>
              <summary>查看视频效果需要登录吗？</summary>
              <p>公开示例无需登录。登录工作台后，可直接选择已有的业务 Key 生成视频、管理素材或查询任务。</p>
              <a className="textButton" href="/workspace/studio/">
                进入创作空间 <ArrowRight size={18} />
              </a>
            </details>
            <details><summary>模型广场里的模型都能直接调用吗？</summary>
              <p>实际可用范围取决于项目配置。请先查询 <code>GET /v1/models</code>，再使用返回的模型 ID 和对应接口。</p></details>
            <details><summary>怎样保护应用的 API Key？</summary>
              <p>把密钥保存在服务端。在工作台设置来源 IP 和到期时间，发现泄露时立即停用或轮换。完整密钥只在创建和轮换时显示。</p></details>
          </div>
        </section>
      </main>
      <PublicFooter />
    </div>
  );
}
