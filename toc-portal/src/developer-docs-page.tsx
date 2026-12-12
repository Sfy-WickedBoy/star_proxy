import { useEffect, useState } from "react";
import { BrandWordmark } from "./portal-brand";

const apiRoot = `${window.location.origin}/v1`;
const modelListExample = `curl -H "Authorization: Bearer <YOUR_API_KEY>" \\\n  "${apiRoot}/models"`;
const chatExample = `curl -X POST "${apiRoot}/chat/completions" \\\n  -H "Authorization: Bearer <YOUR_API_KEY>" \\\n  -H "Content-Type: application/json" \\\n  -d '{
    "model": "<MODEL_ID>",
    "messages": [{"role": "user", "content": "你好"}]
  }'`;

function ExampleBlock({ title, example }: { title: string; example: string }) {
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState(false);

  async function copyExample() {
    try {
      await navigator.clipboard.writeText(example);
      setCopied(true);
      setCopyError(false);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
      setCopyError(true);
    }
  }

  return (
    <section className="docsExample">
      <div className="docsExampleHeader"><h3>{title}</h3><button type="button" onClick={() => void copyExample()}>{copied ? "已复制" : "复制示例"}</button></div>
      <pre><code>{example}</code></pre>
      {copyError && <p className="docsCopyError" role="status">复制失败，请手动选择并复制示例。</p>}
    </section>
  );
}

export function DeveloperDocsPage() {
  const [section, setSection] = useState(() => window.location.hash || "#start");
  useEffect(() => {
    const syncSection = () => setSection(window.location.hash || "#start");
    window.addEventListener("hashchange", syncSection);
    return () => window.removeEventListener("hashchange", syncSection);
  }, []);

  return (
    <div className="publicSite docsSite">
      <header className="publicNav">
        <BrandWordmark href="/workspace/" />
        <nav aria-label="主导航">
          <a href="/workspace/">首页</a>
          <a href="/workspace/app/">登录</a>
          <a className="publicButton publicButtonPrimary" href="/workspace/app/">打开工作台</a>
        </nav>
      </header>

      <main className="docsLayout">
        <aside className="docsSidebar">
          <p>开发文档</p>
          <nav aria-label="文档目录">
            {[
              ["#start", "开始接入"], ["#models", "查询模型"], ["#text", "文本调用"],
              ["#interfaces", "其他接口"], ["#security", "密钥安全"],
            ].map(([href, title]) => (
              <a key={href} href={href} aria-current={section === href ? "location" : undefined}>{title}</a>
            ))}
          </nav>
        </aside>

        <article className="docsContent">
          <section id="start" className="docsSection">
            <h1>用业务 Key 调用开放模型</h1>
            <p>工作台账户用于管理模型、Key 和用量。模型请求需使用工作台创建的 <code>vap_live_*</code> 业务 Key。</p>
            <div className="docsInfo"><span>API 地址</span><code>{apiRoot}</code></div>
            <p>从服务端发送请求。不要把 Key 写入网页代码、公开仓库或 URL。</p>
          </section>

          <section id="models" className="docsSection">
            <h2>查询可用模型</h2>
            <p><code>GET /v1/models</code> 返回此 Key 可调用的模型和能力字段。使用返回的 <code>id</code> 发起请求。</p>
            <ExampleBlock title="查询模型" example={modelListExample} />
          </section>

          <section id="text" className="docsSection">
            <h2>文本调用示例</h2>
            <p>此示例适用于支持 Chat 的模型。将 <code>&lt;MODEL_ID&gt;</code> 替换为目录中对应的模型 ID。</p>
            <ExampleBlock title="Chat Completions" example={chatExample} />
          </section>

          <section id="interfaces" className="docsSection">
            <h2>按模型能力选择接口</h2>
            <p>先查看模型能力，再选择对应的接口和请求方式。</p>
            <div className="docsEndpointList">
              <div><span>文本</span><code>POST /v1/chat/completions</code><code>POST /v1/responses</code></div>
              <div><span>图像</span><code>POST /v1/images/generations</code></div>
              <div><span>视频</span><code>POST /api/v3/contents/generations/tasks</code></div>
              <div><span>模型与价格</span><code>GET /v1/models</code><code>GET /v1/pricing</code></div>
            </div>
            <p>创建视频任务后，用返回的任务 ID 查询状态。重试图片或视频请求时，请按接口要求复用相同的幂等键和请求体。</p>
          </section>

          <section id="security" className="docsSection docsSecurity">
            <h2>保护你的 API Key</h2>
            <ul>
              <li>只在服务端保存 Key，不要写入网页代码、公开仓库或 URL。</li>
              <li>工作台登录 Cookie 不能代替业务 Key 调用模型。</li>
              <li>完整 Key 只在创建时显示；关闭提示后无法再次查看。</li>
              <li>用量按供应商返回的真实数据记录，部分结果可能待核对。</li>
            </ul>
            <a className="docsWorkspaceLink" href="/workspace/app/">管理 API Key</a>
          </section>
        </article>
      </main>

      <footer className="publicFooter"><BrandWordmark href="/workspace/" /><a href="/workspace/app/">打开工作台</a></footer>
    </div>
  );
}
