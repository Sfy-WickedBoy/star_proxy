"use client";

import { useId } from "react";

type QuotaMetric = "readQpm" | "writeQpm" | "tpm" | "maxConcurrency" | "dailyAssetCreates"
  | "dailyUploadFiles" | "dailyUploadBytes" | "totalAssets" | "totalStorageBytes";

export type QuotaValues = Partial<Record<QuotaMetric, number | null>> & { enabled?: boolean };
// 数字表示预设选项，字符串保留手动输入，null 表示不限额或继承项目。
export type QuotaDraft = Partial<Record<QuotaMetric, number | string | null>>;

type QuotaField = {
  key: QuotaMetric;
  label: string;
  note: string;
  presets: number[];
  unit: string;
  bytes?: boolean;
  projectOnly?: boolean;
};

export const quotaFields: QuotaField[] = [
  { key: "readQpm", label: "查询 RPM", note: "查询超量只告警", presets: [30, 60, 100, 300, 600, 1200], unit: "次/分钟" },
  { key: "writeQpm", label: "写入 RPM", note: "超限返回 429", presets: [5, 10, 20, 30, 60, 120, 1200, 6000], unit: "次/分钟" },
  { key: "tpm", label: "文本与向量 TPM", note: "预占输入和声明的输出上限，按实际用量结算", presets: [100000, 1000000, 10000000, 100000000, 200000000], unit: "Token/分钟" },
  { key: "maxConcurrency", label: "最大写并发", note: "同时处理的写请求数", presets: [1, 2, 5, 10, 20, 50], unit: "个" },
  { key: "dailyAssetCreates", label: "每日素材数", note: "创建成功后计数", presets: [50, 100, 500, 1000, 5000, 10000], unit: "个/天" },
  { key: "dailyUploadFiles", label: "每日上传文件", note: "TOS 上传成功后计数", presets: [50, 100, 500, 1000, 5000, 10000], unit: "个/天" },
  { key: "dailyUploadBytes", label: "每日上传量（GiB）", note: "公网 URL 不计入", presets: [1, 5, 10, 20, 50, 100], unit: "GiB/天", bytes: true },
  { key: "totalAssets", label: "素材总数", note: "仅平台管理素材", presets: [100, 500, 1000, 5000, 10000, 50000], unit: "个", projectOnly: true },
  { key: "totalStorageBytes", label: "TOS 总存储（GiB）", note: "仅本系统上传对象", presets: [5, 10, 50, 100, 500, 1024], unit: "GiB", bytes: true, projectOnly: true },
];
const keyFields = quotaFields.filter((field) => !field.projectOnly);
const GiB = 1024 ** 3;
// 较小的存量配置换算为 GiB 后可能使用科学计数法。
const positiveDecimal = /^(?:\d+\.?\d*|\.\d+)(?:e-\d+)?$/i;

export function quotaDraft(quota: QuotaValues): QuotaDraft {
  const draft: QuotaDraft = {};
  for (const field of quotaFields) {
    const saved = quota[field.key];
    if (saved == null) continue;
    const value = field.bytes ? saved / GiB : saved;
    draft[field.key] = field.presets.includes(value) ? value : String(value);
  }
  return draft;
}

export function quotaPayload(draft: QuotaDraft, projectLimits?: QuotaValues) {
  const values: QuotaValues = {};
  const errors: Partial<Record<QuotaMetric, string>> = {};
  for (const field of projectLimits ? keyFields : quotaFields) {
    const entry = draft[field.key];
    if (entry == null) {
      values[field.key] = null;
      continue;
    }
    const raw = String(entry).trim();
    const value = Number(raw);
    const amount = field.bytes ? Math.round(value * GiB) : value;
    const limit = projectLimits?.[field.key];
    if (field.bytes && (!positiveDecimal.test(raw) || value < 1 / GiB)) {
      errors[field.key] = "请输入正数，最小为 1 字节";
    } else if (!field.bytes && (!/^\d+$/.test(raw) || value < 1)) {
      errors[field.key] = "请输入正整数";
    } else if (!Number.isSafeInteger(amount)) {
      errors[field.key] = "数值过大，请调低额度";
    } else if (limit != null && amount > limit) {
      errors[field.key] = `不能超过项目上限 ${field.bytes ? limit / GiB : limit} ${field.unit}`;
    } else {
      values[field.key] = amount;
    }
  }
  return { values, errors, valid: Object.keys(errors).length === 0 };
}

function focusCustomInput(input: HTMLInputElement | null) {
  // 仅从当前下拉框切到自定义时选中数值，加载已有额度时不移动焦点。
  if (input && input.previousElementSibling === document.activeElement) {
    input.focus();
    input.select();
  }
}

export default function QuotaFields({ draft, onChange, errors, projectLimits, disabled }: {
  draft: QuotaDraft;
  onChange: (draft: QuotaDraft) => void;
  errors: Partial<Record<QuotaMetric, string>>;
  projectLimits?: QuotaValues;
  disabled: boolean;
}) {
  const id = useId();
  return <div className="quotaFieldGrid">
    {(projectLimits ? keyFields : quotaFields).map((field) => {
      const fieldId = `${id}-${field.key}`;
      const entry = draft[field.key];
      const custom = typeof entry === "string";
      const limit = projectLimits?.[field.key];
      const maximum = limit != null && field.bytes ? limit / GiB : limit;
      const error = errors[field.key];
      const invalid = Boolean(error && entry !== "");
      return <div key={field.key} className="quotaField">
        <label htmlFor={fieldId}>{field.label}</label>
        <div className="quotaControl">
          <select
            id={fieldId}
            aria-describedby={`${fieldId}-note`}
            aria-invalid={!custom && invalid}
            value={custom ? "custom" : entry ?? ""}
            disabled={disabled}
            onChange={(event) => {
              const choice = event.target.value;
              onChange({ ...draft, [field.key]: choice === "custom" ? String(entry ?? "") : choice ? Number(choice) : null });
            }}
          >
            <option value="">{projectLimits ? `继承项目（${maximum ?? "不限额"}）` : "不限额"}</option>
            {field.presets.map((preset) => <option key={preset} value={preset} disabled={maximum != null && preset > maximum}>
              {preset.toLocaleString("zh-CN")} {field.unit}
            </option>)}
            <option value="custom">自定义</option>
          </select>
          {custom && <input
            ref={focusCustomInput}
            type="text"
            required
            inputMode={field.bytes ? "decimal" : "numeric"}
            aria-label={`自定义${field.label}`}
            aria-describedby={`${fieldId}-note`}
            aria-invalid={invalid}
            placeholder={field.bytes ? "输入 GiB" : "输入数值"}
            disabled={disabled}
            value={entry}
            onChange={(event) => onChange({ ...draft, [field.key]: event.target.value })}
          />}
        </div>
        <small id={`${fieldId}-note`} role={invalid ? "alert" : undefined}>{error ?? field.note}</small>
      </div>;
    })}
  </div>;
}
