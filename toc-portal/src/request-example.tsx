import { useState } from "react";
import type { TocModel } from "./api";
import { CopyButton } from "./copy-button";
import { endpoints, exampleEndpoints, languages, requestExample, type Endpoint, type Language } from "./model-examples";

export function RequestExample({ model, origin = window.location.origin }: { model?: TocModel; origin?: string }) {
  const [preferred, setPreferred] = useState<Endpoint | null>(null);
  const [language, setLanguage] = useState<Language>("Python");
  const modes = exampleEndpoints(model);
  const mode = preferred && modes.includes(preferred) ? preferred : modes[0];
  const { path } = endpoints[mode];
  const sample = requestExample(origin, model, mode, language);
  const media = mode === "image";
  const setup = {
    Python: "在服务端安装 openai，",
    PowerShell: "在 Windows PowerShell 中，",
    cURL: media ? "在装有 OpenSSL 的 Bash 终端中，" : "在 Bash 终端中，",
  };
  const retry = {
    PowerShell: "在原窗口只执行最后一行 Invoke-RestMethod。",
    cURL: "在原终端从 curl 开始执行，保留原请求体。",
    Python: '将 str(uuid4()) 改为上次输出的 ID（加引号），保持请求体不变。',
  };
  return (
    <section className="codeSample" aria-label="接入示例">
      <div className="exampleOptions">
        <div className="segmentGroup" role="group" aria-label="示例接口">
          {modes.map((item) => (
            <button key={item} aria-pressed={mode === item} onClick={() => setPreferred(item)}>{endpoints[item].title}</button>
          ))}
        </div>
        <div className="segmentGroup" role="group" aria-label="示例语言">
          {languages.map((item) => (
            <button key={item} aria-pressed={language === item} onClick={() => setLanguage(item)}>{item}</button>
          ))}
        </div>
      </div>
      <div className="exampleHeader">
        <code>{mode === "models" ? "GET" : "POST"} {path}</code>
        <CopyButton value={sample} label="复制接入示例" className="codeCopy" />
      </div>
      <pre><code>{sample}</code></pre>
      <div className="exampleNotes">
        {modes.length === 1 && <p>当前没有可展示的生成示例。可先查询该 Key 可用的模型。</p>}
        <p>{setup[language]}用自己的 API Key 替换 &lt;YOUR_API_KEY&gt;。</p>
        {mode !== "models" && <p>将 &lt;MASKED_USER_ID&gt; 替换为当前用户的固定脱敏 ID。所有模型必填，缺失返回 422。</p>}
        {media ? <>
          <p>示例自动生成并显示 Idempotency-Key。个人项目生成图片时必填。企业项目调用 Vega 时必填，其他图片和视频模型建议携带。</p>
          <p>重试同一任务时，{retry[language]}整段重跑会提交新任务，可能再次计费。</p>
        </> : <p>此接口无需 Idempotency-Key。</p>}
      </div>
    </section>
  );
}
