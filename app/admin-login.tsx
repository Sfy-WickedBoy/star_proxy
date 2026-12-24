"use client";

import { Eye, EyeOff, KeyRound, LoaderCircle, ShieldCheck, Smartphone, UserRound } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Brand } from "../toc-portal/src/portal-brand";
import { useDialogFocus } from "./use-dialog-focus";

type Credentials = { username: string; password: string };

type AdminLoginProps = {
  credentials: Credentials;
  onCredentialsChange: (credentials: Credentials) => void;
  verifying: boolean;
  code: string;
  onCodeChange: (code: string) => void;
  onBack: () => void;
  onSubmit: (event: FormEvent) => void;
  busy: boolean;
  message: string;
  workspaceLoginUrl: string;
};

export default function AdminLogin({
  credentials, onCredentialsChange, verifying, code, onCodeChange, onBack, onSubmit, busy, message, workspaceLoginUrl,
}: AdminLoginProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  useDialogFocus(true, dialogRef);
  const [showPassword, setShowPassword] = useState(false);
  const [showRecovery, setShowRecovery] = useState(false);
  const title = verifying ? "超级管理员二次验证" : "登录内部控制台";
  const Mark = verifying ? Smartphone : KeyRound;

  return (
    <main className="consoleRoot consoleRootAuth">
      <div ref={dialogRef} className="adminLogin" role="dialog" aria-modal="true" aria-labelledby="login-title">
        <header className="loginHeader">
          <Brand />
          <span className="loginAudience"><ShieldCheck size={18} aria-hidden="true" />管理员入口</span>
        </header>
        <div className="loginLayout">
          <section className="loginStory" aria-label="控制台简介">
            <h1>管理项目权限，<br />跟踪模型用量。</h1>
            <p><strong>普通管理员</strong>分配密钥、设置额度并核对账单。</p>
            <p><strong>超级管理员</strong>负责账号管理和安全审计。</p>
          </section>
          <form className="loginCard" onSubmit={onSubmit}>
            <div className="loginCardHead">
              <span><Mark size={20} aria-hidden="true" /></span>
              <div>
                <h2 id="login-title">{title}</h2>
                <p>{verifying ? "输入 6 位动态验证码或一次性恢复码。" : "请使用分配给你的管理员账号登录。"}</p>
              </div>
            </div>
            {message && <div className="formError" role="alert">{message}</div>}
            {verifying ? (
              <>
                <label>动态验证码或恢复码
                  <input type="text" autoComplete="one-time-code" required value={code}
                    onChange={(event) => onCodeChange(event.target.value.trim())} placeholder="6位验证码或恢复码" />
                </label>
                <div className="passwordActions">
                  <button type="button" className="secondary" onClick={onBack}>返回</button>
                  <button className="primary" disabled={!code || busy}>
                    {busy ? <><LoaderCircle size={17} className="spin" />验证中</> : "验证并登录"}
                  </button>
                </div>
              </>
            ) : (
              <>
                <label>用户名
                  <span className="loginInput">
                    <UserRound size={16} aria-hidden="true" />
                    <input type="text" autoComplete="username" required value={credentials.username}
                      onChange={(event) => onCredentialsChange({ ...credentials, username: event.target.value })} placeholder="管理员用户名" />
                  </span>
                </label>
                <div className="loginPassword">
                  <div className="loginPasswordHeader">
                    <label htmlFor="admin-password">密码</label>
                    <button type="button" aria-expanded={showRecovery} aria-controls="admin-password-help"
                      onClick={() => setShowRecovery(!showRecovery)}>
                      {showRecovery ? "收起说明" : "忘记密码？"}
                    </button>
                  </div>
                  <div id="admin-password-help" hidden={!showRecovery}>
                    <p><strong>普通管理员</strong>请联系超级管理员，在「管理员账号」中重置密码。使用临时密码登录后，请立即设置新密码。</p>
                    <p><strong>超级管理员</strong>请联系服务器运维人员，通过管理命令重置密码。验证器恢复码仅用于二次验证。</p>
                  </div>
                  <div className="loginInput">
                    <KeyRound size={16} aria-hidden="true" />
                    <input id="admin-password" type={showPassword ? "text" : "password"} autoComplete="current-password" required
                      value={credentials.password} onChange={(event) => onCredentialsChange({ ...credentials, password: event.target.value })}
                      placeholder="请输入密码" />
                    <button type="button" aria-label={showPassword ? "隐藏密码" : "显示密码"} onClick={() => setShowPassword(!showPassword)}>
                      {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                    </button>
                  </div>
                </div>
                <button className="primary wide" disabled={!credentials.username.trim() || !credentials.password || busy}>
                  {busy ? <><LoaderCircle size={17} className="spin" />登录中</> : "登录控制台"}
                </button>
                <a className="loginSwitch" href={workspaceLoginUrl}>返回工作台登录</a>
              </>
            )}
          </form>
        </div>
      </div>
    </main>
  );
}
