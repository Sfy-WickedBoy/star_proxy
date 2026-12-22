import { useState } from "react";
import type { TocModel } from "./api";
import { CopyButton } from "./copy-button";
import { endpoints, exampleEndpoints, languages, requestExample, supportsVideoIdentifier, type Endpoint, type Language } from "./model-examples";

function VideoIdentifierOptions({ include, onChange }: { include: boolean; onChange: (value: boolean) => void }) {
  return (
    <div className="segmentGroup" role="group" aria-label="示例中的视频用户标识">
      <button type="button" aria-pressed={!include} onClick={() => onChange(false)}>自动补齐</button>
      <button type="button" aria-pressed={include} onClick={() => onChange(true)}>按用户传入</button>
    </div>
  );
}

export function VideoIdentifierExample() {
  const [include, setInclude] = useState(true);
  const example = JSON.stringify({ safety_identifier: "<MASKED_USER_ID>" }, null, 2);
  return (
    <section className="docsExample codeSample" aria-label="视频请求体字段示例">
      <div className="exampleOptions">
        <VideoIdentifierOptions include={include} onChange={setInclude} />
        {include && <CopyButton value={example} label="复制字段示例" className="codeCopy" />}
      </div>
      <div className="exampleNotes" role="status">
        {include
          ? <p>将下方字段加入视频请求体顶层。请在服务端把 &lt;MASKED_USER_ID&gt; 替换为当前抽卡师的固定脱敏 ID。</p>
          : <p>仅在项目允许自动补齐时省略 safety_identifier，不要传空字符串或 null。企业 Key 省略标识且管理员配置了 IP 白名单时，按出口 IP 区分来源。多人共用出口时，建议为每个账号传入独立标识。</p>}
      </div>
      {include && <pre><code>{example}</code></pre>}
    </section>
  );
}

export function RequestExample({ model, origin = window.location.origin }: { model?: TocModel; origin?: string }) {
  const [preferred, setPreferred] = useState<Endpoint | null>(null);
  const [language, setLanguage] = useState<Language>("Python");
  const [includeIdentifier, setIncludeIdentifier] = useState(true);
  const modes = exampleEndpoints(model);
  const mode = preferred && modes.includes(preferred) ? preferred : modes[0];
  const { path } = endpoints[mode];
  const videoIdentity = mode === "video" && supportsVideoIdentifier(model);
  const sample = requestExample(origin, model, mode, language, includeIdentifier);
  const media = mode === "image" || mode === "video";
  const setup = {
    Python: `在服务端安装 ${mode === "video" ? "requests" : "openai"}，`,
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
        {videoIdentity && <VideoIdentifierOptions include={includeIdentifier} onChange={setIncludeIdentifier} />}
      </div>
      {supportsVideoIdentifier(model) && !modes.includes("video") && <div className="exampleNotes">
        <p>创建国内视频前，请确认项目是否要求每位抽卡师提供脱敏 ID。<a href="/workspace/docs/#video-safety">查看视频标识示例与补填方法</a></p>
      </div>}
      {videoIdentity && <div className="exampleNotes" role="status">
        {includeIdentifier
          ? <p>新建企业项目默认必填。请在服务端将 &lt;MASKED_USER_ID&gt; 替换为当前登录账号的固定脱敏 ID。企业传入的有效标识优先于出口 IP。个人工作台默认可选“自动补齐”。</p>
          : <p>仅当 GET /api/auth/me 鉴权成功且未返回 arkVideoSafetyRequired 时可省略标识。个人 Key 始终按所属账号识别。企业 Key 省略标识且管理员配置了 IP 白名单时，按出口 IP 区分来源。</p>}
        <p><a href="/workspace/docs/#video-safety">查看标识要求与补填方法</a></p>
      </div>}
      <div className="exampleHeader">
        <code>{mode === "models" ? "GET" : "POST"} {path}</code>
        <CopyButton value={sample} label="复制接入示例" className="codeCopy" />
      </div>
      <pre><code>{sample}</code></pre>
      <div className="exampleNotes">
        {modes.length === 1 && <p>当前没有可展示的生成示例。可先查询该 Key 可用的模型。</p>}
        <p>{setup[language]}用自己的 API Key 替换 &lt;YOUR_API_KEY&gt;。</p>
        {media ? <>
          <p>示例自动生成并显示 Idempotency-Key。个人项目生成图片或视频时必填。企业项目调用 Vega 时必填，其他图片和视频模型建议携带。</p>
          <p>重试同一任务时，{retry[language]}整段重跑会提交新任务，可能再次计费。</p>
        </> : <p>此接口无需 Idempotency-Key。</p>}
      </div>
    </section>
  );
}
