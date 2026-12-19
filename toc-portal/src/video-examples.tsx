import { useEffect, useRef, useState } from "react";
import { CopyButton } from "./copy-button";
import type { TocModel } from "./api";
import { examplesFor, mediaPath, type Example } from "./showcase";

function ClipPlayer({ entry }: { entry: Example["entries"][number] }) {
  const { clip, model } = entry;
  const [failed, setFailed] = useState(false);
  const player = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const video = player.current;
    return () => { video?.pause(); };
  }, [failed]);

  return <figure>
    <figcaption>{model.displayName}</figcaption>
    {failed ? <div role="alert">视频暂时无法播放。<button className="textButton" onClick={() => setFailed(false)}>重新加载</button></div>
      : <video ref={player} aria-label={model.displayName + " 示例视频"} controls muted playsInline preload="none"
          poster={mediaPath(clip.poster)} src={mediaPath(clip.video)} onError={() => setFailed(true)} />}
    <p>{clip.description}</p>
    <p className="clipFacts">{clip.resolution} · {clip.aspectRatio} · {clip.durationSeconds} 秒 · {clip.audio ? "有声" : "无声"}<br />
      {clip.generatedOn} · {clip.processing}</p>
  </figure>;
}

function ExamplePlayers({ topic, choose }: { topic: Example; choose: boolean }) {
  const [ids, setIds] = useState(() => topic.entries.slice(0, choose ? 2 : 3).map(e => e.model.id));
  const [active, setActive] = useState(0);
  const [blocked, setBlocked] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const entries = topic.entries.filter(e => ids.includes(e.model.id));
  function players() { return Array.from(root.current?.querySelectorAll("video") ?? []); }
  function control(action: "play" | "pause" | "restart") {
    const videos = players().filter(video => video.offsetWidth);
    const start = action === "restart" ? 0 : videos.find(video => !video.ended)?.currentTime ?? 0;
    setBlocked(false);
    for (const video of videos) {
      if (action === "pause") video.pause();
      else {
        video.currentTime = start;
        void video.play().catch(() => setBlocked(true));
      }
    }
  }
  function switchTo(index: number) {
    const time = players().find(video => video.offsetWidth)?.currentTime ?? 0;
    control("pause");
    setActive(index);
    const next = root.current?.querySelectorAll("figure")[index]?.querySelector("video");
    if (next) next.currentTime = time;
  }
  return <div className="clipSection" ref={root}>
    <div className="clipPrompt"><p>{topic.prompt}</p><CopyButton label="复制提示词" value={topic.prompt} /></div>
    {choose && topic.entries.length > 2 && <fieldset className="clipOptions">
      <legend>选择同题模型，最多三个</legend>
      {topic.entries.map(({ model }) => <label key={model.id}><input type="checkbox" checked={ids.includes(model.id)}
        disabled={ids.includes(model.id) ? ids.length === 1 : ids.length >= 3} onChange={() => {
          control("pause");
          setActive(0);
          setIds(ids.includes(model.id) ? ids.filter(id => id !== model.id) : [...ids, model.id]);
        }} /> {model.displayName}</label>)}
    </fieldset>}
    {entries.length > 1 && <>
      <div className="clipControls">
        <button className="button primary" onClick={() => control("play")}>同题对比播放</button>
        <button className="button" onClick={() => control("pause")}>暂停</button>
        <button className="button" onClick={() => control("restart")}>从头重播</button>
      </div>
      <div className="clipSwitch">{entries.map(({ model }, index) =>
        <button key={model.id} className="button" aria-pressed={index === active} onClick={() => switchTo(index)}>{model.displayName}</button>)}</div>
    </>}
    {blocked && <p role="status">浏览器未能同时播放，请用视频上的播放按钮单独观看。</p>}
    <div className="clipGrid" data-active={active}>
      {entries.map(entry => <ClipPlayer key={entry.model.id} entry={entry} />)}
    </div>
    <p className="clipFacts">示例仅展示本次生成结果。请结合每条视频的生成参数比较。</p>
  </div>;
}

export function VideoExamples({ models, mode }: { models: TocModel[]; mode: "studio" | "detail" | "compare" }) {
  const topics = examplesFor(models, mode === "compare");
  const [caseId, setCaseId] = useState("");
  const topic = topics.find(t => t.caseId === caseId) ?? topics[0];
  const section = useRef<HTMLElement>(null);
  useEffect(() => {
    if (mode === "detail" && window.location.hash === "#examples") {
      section.current?.focus({ preventScroll: true });
      section.current?.scrollIntoView?.({ block: "start" });
    }
  }, [mode]);
  if (!topic && mode === "detail" && (typeof window === "undefined" || window.location.hash !== "#examples")) return null;
  return <section ref={section} className="videoExamples" id={mode === "detail" ? "examples" : undefined} tabIndex={-1}>
    <h2>{mode === "detail" ? "视频效果" : topic?.title ?? "视频效果"}</h2>
    {topic ? <>
      {topics.length > 1 && <label>选择题目 <select value={topic.caseId} onChange={event => setCaseId(event.target.value)}>
        {topics.map(t => <option key={t.caseId} value={t.caseId}>{t.title}</option>)}</select></label>}
      {mode === "detail" && <h3>{topic.title}</h3>}
      <ExamplePlayers key={JSON.stringify([topic.caseId,...topic.entries.map(e => e.model.id)])} topic={topic} choose={mode === "studio"} />
      {mode === "detail" && <a href="/workspace/studio/" className="textButton">前往创作空间</a>}
    </> : <p>{mode === "compare" ? "所选模型暂无同题示例，可调整对比模型。" : "暂未收录示例视频"}</p>}
  </section>;
}
