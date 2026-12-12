import { BrandWordmark } from "./portal-brand";

const apiRoot = `${window.location.origin}/v1`;

export function LandingPage() {
  return (
    <div className="publicSite landingSite">
      <header className="publicNav">
        <BrandWordmark href="/workspace/" ariaLabel="星辰模型开放平台首页" />
        <nav aria-label="主导航">
          <a href="/workspace/docs/">文档</a>
          <a href="/workspace/app/">登录</a>
          <a className="publicButton publicButtonPrimary" href="/workspace/app/">打开工作台</a>
        </nav>
      </header>

      <main>
        <section className="landingHero">
          <div className="landingHeroCopy">
            <h1>一个入口，<br />管理模型调用。</h1>
            <p>浏览开放模型、创建 API Key，并查看额度和请求用量。</p>
            <div className="landingActions">
              <a className="publicButton publicButtonPrimary" href="/workspace/app/">打开工作台</a>
              <a className="publicButton publicButtonQuiet" href="/workspace/docs/">阅读 API 文档</a>
            </div>
          </div>

          <section className="landingRequestCard" aria-label="模型目录请求示例">
            <div className="requestCardTop"><span>查看可用模型</span><span className="requestMethod">GET</span></div>
            <code className="requestEndpoint">{apiRoot}/models</code>
            <pre><code>{`curl -H "Authorization: Bearer <YOUR_API_KEY>" \\\n  "${apiRoot}/models"`}</code></pre>
            <p>查询此 Key 可调用的模型，再按模型能力发起请求。</p>
          </section>
        </section>

        <section className="landingFeatures" aria-labelledby="landing-features-title">
          <div className="sectionIntro">
            <h2 id="landing-features-title">从这三项任务开始</h2>
          </div>
          <div className="featureGrid">
            <article className="featureCard"><span className="featureIndex">01</span><h3>选择模型</h3><p>按能力、限制和当前价格查看开放模型。</p></article>
            <article className="featureCard"><span className="featureIndex">02</span><h3>管理 API Key</h3><p>按应用创建或停用 Key。完整密钥只显示一次。</p></article>
            <article className="featureCard"><span className="featureIndex">03</span><h3>查看额度和用量</h3><p>核对可用余额、请求记录和待确认用量。</p></article>
          </div>
        </section>

        <section className="landingSteps" aria-labelledby="landing-steps-title">
          <div className="stepsIntro"><h2 id="landing-steps-title">从模型目录开始接入</h2><p>API Key 用于服务端请求，账户登录用于管理工作台。</p></div>
          <ol>
            <li><span>1</span><div><h3>选择模型</h3><p>按目录中的能力选择接口和请求方式。</p></div></li>
            <li><span>2</span><div><h3>创建 API Key</h3><p>复制完整 Key，并保存在服务端的密钥管理工具中。</p></div></li>
            <li><span>3</span><div><h3>发送请求</h3><p>在 <code>Authorization: Bearer</code> 请求头中传入业务 Key。</p></div></li>
          </ol>
        </section>
      </main>

      <footer className="publicFooter">
        <BrandWordmark href="/workspace/" />
        <nav aria-label="页脚导航"><a href="/workspace/docs/">API 文档</a><a href="/workspace/app/">打开工作台</a></nav>
      </footer>
    </div>
  );
}
