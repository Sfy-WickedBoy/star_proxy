import { useState } from "react";
import type { TocModel } from "./api";
import { CopyButton } from "./copy-button";
import { endpoints, exampleEndpoints, requestExample, type Endpoint, type Language } from "./model-examples";

export function RequestExample({ model }: { model?: TocModel }) {
  const [preferred, setPreferred] = useState<Endpoint | null>(null);
  const [language, setLanguage] = useState<Language>("Python");
  const modes = exampleEndpoints(model);
  const mode = preferred && modes.includes(preferred) ? preferred : modes[0];
  const { path } = endpoints[mode];
  const sample = requestExample(window.location.origin, model, mode, language);
  const media = mode === "image" || mode === "video";
  return (
    <section className="codeSample" aria-label="接入示例">
      <div className="exampleOptions">
        <div className="segmentGroup" role="group" aria-label="示例接口">
          {modes.map((item) => (
            <button key={item} aria-pressed={mode === item} onClick={() => setPreferred(item)}>{endpoints[item].title}</button>
          ))}
        </div>
        <div className="segmentGroup" role="group" aria-label="示例语言">
          {(["Python", "cURL"] as const).map((item) => (
            <button key={item} aria-pressed={language === item} onClick={() => setLanguage(item)}>{item}</button>
          ))}
        </div>
      </div>
      <div className="exampleHeader">
        <code>{mode === "models" ? "GET" : "POST"} {path}</code>
        <CopyButton value={sample} label="复制接入示例" className="button primary" />
      </div>
      <pre><code>{sample}</code></pre>
      <div className="exampleNotes">
        {modes.length === 1 && <p>当前没有可展示的生成示例。可先查询该 Key 可用的模型。</p>}
        <p>{language === "Python" ? `在服务端安装 ${mode === "video" ? "requests" : "openai"}，` : "在 Bash 终端中，"}用自己的 API Key 替换 &lt;YOUR_API_KEY&gt;。</p>
        {media && <p>{language === "cURL" ? "将 <UNIQUE_REQUEST_ID> 替换为唯一请求 ID。" : ""}重试同一请求时复用原来的 Idempotency-Key，新请求使用新的值。</p>}
      </div>
    </section>
  );
}
