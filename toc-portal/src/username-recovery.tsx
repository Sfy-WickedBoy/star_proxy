import { useState, type FormEvent } from "react";
import { customerApi } from "./api";
import { CopyButton } from "./copy-button";
import { KeyDialog } from "./key-access";
import { friendlyError } from "./portal-utils";

export function SaveRecoveryCode({ code, onClose }: { code: string; onClose: () => void }) {
  return <KeyDialog titleId="recovery-title" closeLabel="关闭恢复码提示" onClose={onClose}>
    <h2 id="recovery-title">保存一次性恢复码</h2>
    <p>忘记密码时，凭用户名和这串恢复码就能重置密码。请把它保存在密码管理器里，不要发给他人。</p>
    <div className="secretValue"><code>{code}</code><CopyButton label="复制恢复码" value={code} iconOnly /></div>
    <p>关闭后无法再次查看。你可以在「账号安全」验证当前密码，生成新的恢复码。</p>
    <button type="button" className="button primary secretDone" onClick={onClose}>已安全保存</button>
  </KeyDialog>;
}

export function RecoveryCodeSettings({ onClose }: { onClose: () => void }) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !password) return;
    setBusy(true);
    setError("");
    try {
      const result = await customerApi<{ recoveryCode: string }>("/api/customer/auth/username/recovery-code", {
        method: "POST", body: JSON.stringify({ currentPassword: password }),
      });
      setCode(result.recoveryCode);
    } catch (caught) {
      setError(friendlyError(caught, "未能获取恢复码，请重新生成。"));
    } finally {
      setPassword("");
      setBusy(false);
    }
  }

  if (code) return <SaveRecoveryCode code={code} onClose={onClose} />;
  return <KeyDialog titleId="issue-recovery-title" closeLabel="取消生成恢复码" busy={busy} onClose={onClose}>
    <h2 id="issue-recovery-title">生成恢复码</h2>
    <p>忘记密码时可用恢复码设置新密码。生成后，之前的恢复码立即失效。</p>
    <form className="accessEditor" onSubmit={generate}>
      <label>当前账号密码
        <input type="password" autoComplete="current-password" required disabled={busy} maxLength={128}
          value={password} onChange={(event) => setPassword(event.target.value)} />
      </label>
      {error && <div className="inlineError" role="alert">{error}</div>}
      <button className="button primary" disabled={!password || busy}>{busy ? "正在生成…" : "确认生成"}</button>
    </form>
  </KeyDialog>;
}
