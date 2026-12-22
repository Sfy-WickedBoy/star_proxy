import { History } from "lucide-react";
import type { Attempt } from "./pending-requests";

const labels = { create: "视频生成", video: "视频测试", image: "图片测试", asr: "录音识别" };

export default function RecoveryNotice({
  attempt, disabled, submitLabel, onRestore, onDiscard,
}: {
  attempt: Attempt;
  disabled: boolean;
  submitLabel?: string;
  onRestore: () => void;
  onDiscard: () => void;
}) {
  const { draft, remaining, total } = attempt;
  const needsIdentifier = "needsIdentifier" in draft && draft.needsIdentifier;
  return <section className="recoveryNotice" aria-label={labels[draft.kind] + "恢复"}>
    <History size={20} aria-hidden="true" />
    <div role="status">
      <strong>{labels[draft.kind]}结果待确认</strong>
      {total > 1 ? <span>已确认 {total - remaining}/{total} 条，还剩 {remaining} 条</span>
        : <span>{draft.model}</span>}
      <p>请先核对任务和用量。{submitLabel
        ? <>{needsIdentifier && "填回原脱敏 ID 后，"}点击“{submitLabel}”可沿用原请求。</>
        : "点击“还原参数”返回视频生成，确认后再提交。"}</p>
    </div>
    <div className="recoveryActions">
      <button type="button" disabled={disabled} onClick={onRestore}>还原参数</button>
      <button type="button" disabled={disabled} onClick={() => {
        if (window.confirm("放弃恢复不会取消已经提交的任务。再次提交可能重复计费，确认放弃恢复？")) onDiscard();
      }}>放弃恢复</button>
    </div>
  </section>;
}
