import { useEffect, useId, useRef } from "react";
import type { VideoIdentifierInputError } from "./api";

export type VideoSafetyInput = {
  required: boolean;
  value: string;
  issue: VideoIdentifierInputError | null;
  problem: string;
  correctionLabel: string;
  onChange: (value: string) => void;
  onIssue: (issue?: VideoIdentifierInputError) => void;
};

export default function VideoSafetyField({ input, disabled, submitLabel }: {
  input: VideoSafetyInput;
  disabled: boolean;
  submitLabel: string;
}) {
  const hintId = useId();
  const errorId = useId();
  const field = useRef<HTMLInputElement>(null);
  const error = (input.issue || input.value) && input.problem;
  useEffect(() => {
    if (input.issue && !disabled) {
      field.current?.focus();
      field.current?.scrollIntoView?.({ block: "center" });
    }
  }, [input.issue, disabled]);
  return (
    <div className="modelLabVideoFields">
      <label>
        抽卡师脱敏 ID（必填）
        <input
          ref={field}
          aria-label="抽卡师脱敏 ID"
          aria-describedby={error ? `${errorId} ${hintId}` : hintId}
          aria-invalid={Boolean(error)}
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          required
          disabled={disabled}
          value={input.value}
          onChange={(event) => input.onChange(event.target.value)}
          placeholder="请输入当前账号的固定脱敏 ID"
        />
        {error && (
          <small id={errorId} className="videoSafetyError" role="alert">
            {error}填写正确后，请点击“{submitLabel}”。
          </small>
        )}
        <small id={hintId} className="videoSafetyHint">
          同一用户每次使用相同的 ID。没有 ID 请联系平台管理员获取。请勿填写姓名、手机号、邮箱或密钥。
        </small>
      </label>
    </div>
  );
}
