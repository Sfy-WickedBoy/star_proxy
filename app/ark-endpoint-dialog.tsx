"use client";

import { FileUp, LoaderCircle, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { AdminApiError, type AdminApi } from "./admin-api";
import { arkEndpointId, readArkEndpoints, type ArkEndpoints } from "./ark-endpoints";
import DialogBackdrop from "./dialog-backdrop";
import "./ark-endpoint-dialog.css";

type Model = { model: string; displayName: string; bound: boolean; upstreamModel: string };
type Config = { models: Model[]; endpoints: ArkEndpoints; version: number };
type Channel = { id: string; name: string; projectName: string };

function errorText(error: unknown, fallback: string) {
  if (!(error instanceof AdminApiError)) return fallback;
  if (error.code === "super_admin_required") return "仅超级管理员可以管理接入点。";
  if (error.code === "ark_endpoint_conflict") return "另一位管理员已更新接入点。请关闭后重新打开，核对最新配置。";
  return error.status < 500 ? error.message : fallback;
}

export default function ArkEndpointDialog({ adminApi, channel, onClose, onSaved }: {
  adminApi: AdminApi; channel: Channel; onClose: () => void; onSaved: () => void;
}) {
  const path = "/api/internal/provider/channels/" + encodeURIComponent(channel.id) + "/ark-endpoints";
  const [config, setConfig] = useState<Config>();
  const [draft, setDraft] = useState<ArkEndpoints>({});
  const [suggestions, setSuggestions] = useState<ArkEndpoints>({});
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState<"parse" | "save" | "">("");
  const [stale, setStale] = useState(false);
  const upload = useRef<HTMLInputElement>(null);
  const parsing = useRef<AbortController | null>(null);
  const saving = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    void adminApi(path, { signal: controller.signal }).then((data) => {
      if (controller.signal.aborted) return;
      if (data.projectName !== channel.projectName || !Number.isSafeInteger(data.version) || !Array.isArray(data.models)) {
        throw new Error("invalid endpoint configuration");
      }
      const endpoints = readArkEndpoints(data.endpoints);
      setConfig({ endpoints, models: data.models, version: data.version as number });
      setDraft(endpoints);
    }).catch((error) => {
      if (!controller.signal.aborted) setProblem(errorText(error, "无法读取接入点配置，请关闭后重试。"));
    });
    return () => { controller.abort(); parsing.current?.abort(); };
  }, [adminApi, channel.projectName, path]);

  const models = config?.models ?? [];
  const changed = models.filter(({ model }) => (config?.endpoints[model] ?? "") !== (draft[model] ?? ""));
  const entries = Object.entries(draft).filter(([, value]) => value);
  const invalid = entries.some(([, value]) => !arkEndpointId.test(value));
  const duplicate = new Set(entries.map(([, value]) => value)).size !== entries.length;
  const disabled = Boolean(busy) || stale;

  function change(model: string, value: string) {
    setProblem("");
    setDraft((current) => ({ ...current, [model]: value.trim() }));
  }

  async function matchFile(file: File) {
    if (busy || !config) return;
    setSuggestions({});
    setMessage("");
    setProblem("");
    if (!/\.txt$/i.test(file.name) || !file.size || file.size > 64 * 1024) {
      setProblem("请选择非空的 TXT 文件，最大 64 KiB。");
      return;
    }
    const controller = new AbortController();
    parsing.current = controller;
    setBusy("parse");
    try {
      const result = await adminApi("/api/internal/onboarding/parse-txt", {
        method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file, signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      const spec = result.spec as { projectName?: string; arkEndpoints?: unknown } | undefined;
      if (spec?.projectName !== channel.projectName) {
        setProblem("TXT 的项目名必须与当前渠道所属项目完全一致。");
        return;
      }
      const found = readArkEndpoints(spec.arkEndpoints);
      const matched = Object.fromEntries(models.filter((row) => row.bound && found[row.model])
        .map(({ model }) => [model, found[model]]));
      const count = Object.keys(matched).length;
      setSuggestions(matched);
      setMessage("匹配到 " + count + " 个已启用并绑定此渠道的模型。"
        + (count ? "请逐行选择要填入的接入点，其他配置保持原样。" : "请核对模型名称及渠道绑定。"));
    } catch (error) {
      if (!controller.signal.aborted) setProblem(errorText(error, "TXT 解析失败，请检查文件后重试。"));
    } finally {
      if (!controller.signal.aborted) setBusy("");
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!config || disabled || saving.current || !changed.length || invalid || duplicate) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const currentPassword = String(fields.get("currentPassword") ?? "");
    const totpCode = String(fields.get("totpCode") ?? "");
    form.querySelectorAll<HTMLInputElement>(".arkAuth input").forEach((input) => { input.value = ""; });
    saving.current = true;
    setBusy("save");
    setProblem("");
    try {
      await adminApi(path, { method: "PUT", body: JSON.stringify({
        projectName: channel.projectName, version: config.version, endpoints: Object.fromEntries(entries),
        currentPassword, totpCode,
      }) });
      onSaved();
    } catch (error) {
      let text = errorText(error, "无法确认保存结果，请关闭后重新核对。");
      for (const secret of [currentPassword, totpCode]) if (secret) text = text.split(secret).join("[已隐藏]");
      setProblem(text);
      if (error instanceof AdminApiError && error.code === "ark_endpoint_conflict") setStale(true);
    } finally {
      saving.current = false;
      setBusy("");
    }
  }

  return <DialogBackdrop>
    <section className="modal providerModal arkEndpointDialog" role="dialog" aria-modal="true" aria-labelledby="ark-endpoints-title">
      <header>
        <h2 id="ark-endpoints-title">Seedance 接入点</h2>
        <button type="button" aria-label="关闭" disabled={busy === "save"} onClick={onClose}><X size={18} /></button>
      </header>
      <form className="stackForm" autoComplete="off" onSubmit={(event) => void save(event)} aria-busy={Boolean(busy)}>
        <div className="arkEndpointIntro">
          <div><strong>{channel.name}</strong><small>项目 {channel.projectName}</small></div>
          <input hidden type="file" accept=".txt" aria-label="选择接入点 TXT 文件" ref={upload} onChange={(event) => {
            const file = event.currentTarget.files?.[0];
            event.currentTarget.value = "";
            if (file) void matchFile(file);
          }} />
          <button type="button" className="secondary" disabled={!models.length || disabled} onClick={() => upload.current?.click()}>
            {busy === "parse" ? <LoaderCircle size={15} className="spin" /> : <FileUp size={15} />}从 TXT 匹配
          </button>
        </div>
        <p className="muted">留空使用默认 Model ID。请核对方舟接入点的型号和版本。保存只影响此渠道的新任务，不改变模型权限。</p>
        {!config && !problem && <p role="status">正在读取接入点…</p>}
        {config && !models.length && <p className="emptyRow">暂无可配置的国内 Seedance 模型。</p>}
        {message && <p role="status" className="note">{message}</p>}
        {models.length > 0 && <>
          <div className="arkEndpointRows">
            {models.map(({ model, displayName, upstreamModel, bound }) => {
              const suggestion = suggestions[model];
              const value = draft[model] ?? "";
              const edited = (config?.endpoints[model] ?? "") !== value;
              return <div key={model} className="arkEndpointRow" data-edited={edited}>
                <label htmlFor={"endpoint-" + model}>{displayName}
                  <small>{bound ? "已绑定" : "未启用或未绑定"}{edited && (value ? " · 待更新" : " · 恢复默认")}</small>
                </label>
                <div>
                  <input id={"endpoint-" + model} aria-label={model + " 接入点 ID"} spellCheck={false} autoComplete="off"
                    placeholder={upstreamModel} value={value} disabled={disabled} maxLength={64}
                    aria-invalid={Boolean(value && !arkEndpointId.test(value))} onChange={(e) => change(model, e.target.value)} />
                  {suggestion && <div className="arkSuggestion">
                    <code>{suggestion}</code>{value === suggestion ? <small>已匹配</small> :
                      <button type="button" className="secondary" disabled={disabled}
                        aria-label={"填入 " + model} onClick={() => change(model, suggestion)}>填入</button>}
                  </div>}
                </div>
              </div>;
            })}
          </div>
          {invalid ? <p role="alert" className="formError">接入点格式应为 ep- 加 14 位数字、连字符和 5 位小写字母或数字。</p>
            : duplicate && <p role="alert" className="formError">每个模型需要使用独立的接入点。</p>}
          <div className="arkAuth">
            <label>超级管理员当前密码<input name="currentPassword" type="password" required maxLength={128}
              disabled={disabled} autoComplete="current-password" /></label>
            <label>TOTP 动态验证码<input name="totpCode" type="text" required maxLength={6} pattern="[0-9]{6}"
              disabled={disabled} inputMode="numeric" autoComplete="one-time-code" /></label>
          </div>
        </>}
        {problem && <div className="formError" role="alert">{problem}</div>}
        <div className="modalActions">
          <button type="button" className="secondary" disabled={busy === "save"} onClick={onClose}>取消</button>
          <button type="submit" className="primary" disabled={disabled || !changed.length || invalid || duplicate}>
            {busy === "save" ? "正在保存…" : changed.length ? "保存 " + changed.length + " 项更改" : "保存接入点"}
          </button>
        </div>
      </form>
    </section>
  </DialogBackdrop>;
}
