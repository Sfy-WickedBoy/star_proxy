import { useEffect, useState } from "react";
import { type ToolAccess, listRelayPricing, type ProjectPrice, type ProjectPriceBook } from "./api";

const metrics: Record<string, [string, string]> = {
  input_tokens: ["输入", "Token"],
  cached_input_tokens: ["缓存输入", "Token"],
  output_tokens: ["输出", "Token"],
  image: ["图片", "张"],
  video_second: ["视频时长", "秒"],
  characters: ["输入", "字符"],
  audio_second: ["音频时长", "秒"],
};

function condition(value: string) {
  return value
    .replace(/^domestic:?/, "国内站 ")
    .replace(/^international:?/, "国际站 ")
    .replace(/^modeltop:/, "ModelTop ")
    .replace(/tokens:(\d+)-(\d+)/, "输入 $1–$2 Token")
    .replace(/output:le(\d+)/, "输出 ≤ $1 像素")
    .replace(/output:gt(\d+)/, "输出 > $1 像素")
    .replace("input:after_first", "第 2 张起的参考图")
    .replace("input:after_three", "第 4 张起的参考图")
    .replace("input:after_five", "第 6 张起的参考图")
    .replace(":no_video", " 无视频输入")
    .replace(":video", " 有视频输入")
    .replace(/^output$/, "输出图")
    .replace(/^text$/, "文本输入")
    .replace(/^image$/, "图片输入");
}

function amount(value: string) {
  return value.includes(".") ? value.replace(/0+$/, "").replace(/\.$/, "") : value;
}

function Rate({ rule }: { rule: ProjectPrice }) {
  const [label, unit] = metrics[rule.metric] ?? [rule.metric, "单位"];
  const size = rule.unitSize === 1_000_000 ? "100 万" : rule.unitSize.toLocaleString("zh-CN");
  return <div>
    <dt>{label}{rule.dimension && ` · ${condition(rule.dimension)}`}</dt>
    <dd>
      {rule.officialYuan != null && (rule.officialYuan === rule.effectiveYuan
        ? "上游原价 " : <><small>上游原价 ¥{amount(rule.officialYuan)}</small><br />折后 </>)}
      <b>¥{amount(rule.effectiveYuan)}</b> / {size} {unit}
    </dd>
  </div>;
}

export default function ModelPricing({ apiKey, modelId }: { apiKey: ToolAccess; modelId: string }) {
  const [book, setBook] = useState<ProjectPriceBook>();
  const [failed, setFailed] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void Promise.resolve().then(async () => {
      if (signal.aborted) return;
      try {
        const data = await listRelayPricing(apiKey, signal);
        if (!signal.aborted) setBook(data);
      } catch {
        if (!signal.aborted) setFailed(true);
      }
    });
    return () => controller.abort();
  }, [apiKey, revision]);

  if (failed) return <div className="modelLabPricing" role="status">
    <span>暂时无法读取项目价格。</span>
    <button type="button" onClick={() => { setRevision((value) => value + 1); setFailed(false); }}>重新读取</button>
  </div>;
  if (!book) return <p role="status">正在读取项目价格…</p>;
  const rules = book.prices.get(modelId);
  return <div className="modelLabPricing">
    <div><b>项目单价</b><span>{book.month} · 人民币税前价</span></div>
    {!book.enabled && <p>当前项目未启用计费，以下为参考价格。</p>}
    {!rules?.length ? <p>该模型暂无已发布的价格。</p> : rules.length <= 2
      ? <dl>{rules.map((rule) => <Rate key={rule.metric + rule.dimension} rule={rule} />)}</dl>
      : <details key={modelId}>
          <summary>查看全部 {rules.length} 项计价规则</summary>
          <dl>{rules.map((rule) => <Rate key={rule.metric + rule.dimension} rule={rule} />)}</dl>
        </details>}
  </div>;
}
