import { useEffect, useState } from "react";
import { Check, Copy } from "./icons";

type Props = { value: string; label: string; iconOnly?: boolean; className?: string };

export function CopyButton({ value, label, iconOnly, className = "textButton" }: Props) {
  const [feedback, setFeedback] = useState<{ value: string; ok: boolean } | null>(null);
  const result = feedback?.value === value ? feedback : null;

  useEffect(() => {
    if (!feedback) return;
    const timer = window.setTimeout(() => setFeedback(null), 2000);
    return () => window.clearTimeout(timer);
  }, [feedback]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setFeedback({ value, ok: true });
    } catch {
      setFeedback({ value, ok: false });
    }
  }

  return (
    <span className="copyControl">
      <button type="button" className={iconOnly ? "iconCopy" : className} aria-label={label}
        title={result?.ok ? "已复制" : label} onClick={() => void copy()}>
        {result?.ok ? <Check size={18} /> : <Copy size={17} />}
        {!iconOnly && (result?.ok ? "已复制" : label)}
      </button>
      {result && (iconOnly || !result.ok) && <span className="copyFeedback" role="status">
        {result.ok ? "已复制" : "复制失败，请手动复制"}
      </span>}
    </span>
  );
}

export function CopyableId({ value, label = "模型 ID" }: { value: string; label?: string }) {
  return <span className="copyableId"><code>{value}</code>
    <CopyButton iconOnly label={`复制${label} ${value}`} value={value} />
  </span>;
}
