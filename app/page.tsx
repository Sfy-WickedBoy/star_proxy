"use client";

import {
  AlertTriangle,
  BookOpen,
  Clipboard,
  KeyRound,
  LoaderCircle,
  Activity,
  ArrowRight,
  Blocks,
  FileStack,
  Folder,
  Upload,
  Cpu,
  Plus,
  RotateCcw,
  Search,
  ShieldCheck,
  Smartphone,
  Trash2,
  X,
} from "lucide-react";
import { FormEvent, ReactNode, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

import AdminLogin from "./admin-login";
import AdminPanel from "./admin-panel";
import ProjectBindingDialog from "./project-binding";
import OnboardingPanel from "./onboarding-panel";
import { cleanPolicy, PolicyFields } from "./onboarding-form";
import type { Access } from "./onboarding";
import KeyRequestPanel, { usePendingRequests } from "./key-request-panel";
import EnterprisePanel from "./enterprise-panel";
import KeyAccessDialog from "./key-access-dialog";
import KeyRiskCenter from "./key-risk-center";
import { isAdminSection, operatorNavGroups, superAdminNavGroups, type AdminSection } from "./admin-sections";
import { AdminApiError, isPasswordChangeRequired, isSessionError, refreshAdminCsrf, requestAdminApi, type AdminApi, type AdminUser } from "./admin-api";
import ApiCallLogsPanel, { type LogScope } from "./api-call-logs-panel";
import BillingPanel from "./billing-panel";
import ModelPriceTable from "./model-price-table";
import ModelRelayPanel from "./model-relay-panel";
import ModelRateLimitsPanel from "./model-rate-limits-panel";
import QuotaFields, { quotaDraft, quotaFields, quotaPayload, type QuotaDraft, type QuotaValues } from "./quota-fields";
import ConsoleShell from "./console-shell";
import { ConsoleEmptyState, ConsoleMetrics, ConsolePageHeading, ConsoleSectionHeading } from "./console-ui";
import { useDialogFocus } from "./use-dialog-focus";
import DialogBackdrop from "./dialog-backdrop";
import { CLIENT_DOCS_URL } from "./client-docs-manifest";

type Project = {
  volcAccountSuffix?: string;
  volcUserName?: string;
  volcProjectName?: string;
  volcEnabled?: number;
  isPersonalWorkspace?: boolean;
  arkVideoSafetyRequired: boolean;
  name: string;
  displayName: string;
  description: string;
  keyCount: number;
  activeKeyCount: number;
  activeAssetCount: number;
};

const customerRefPattern = /^C-[A-Z0-9]{2,24}$/;
const emptyKeyForm = {
  name: "", projectName: "", customerRef: "", customerRefTouched: false,
  access: { mode: "pending", allowedIps: [] } as Access,
  confirmUnrestricted: false,
};

type ApiKey = {
  isPersonal?: boolean;
  customerRef?: string | null;
  accountId?: string | null;
  hasIpLimits?: boolean;
  projectFixed?: boolean;
  effectiveExpiresAt?: string | null;
  id: string;
  name: string;
  keyPrefix: string;
  projectName: string;
  status: "active" | "disabled";
  createdAt: string;
  lastUsedAt?: string;
};

type Overview = {
  stats: { projects: number; activeKeys: number; requestsTotal: number; errorsTotal: number; assetsTotal: number; uploadsTotal: number; uploadBytesTotal: number; modelCalls: number; tokenUsage: number; tokenUsageIncompleteCalls?: number };
  recent: Array<{ action: string; method?: string; path?: string; routeTemplate?: string; projectName: string; apiKeyId?: string; apiKeyName?: string; apiKeyPrefix?: string; statusCode: number; durationMs: number; createdAt: string }>;
};

type QuotaEvent = {
  id: number;
  projectName: string;
  apiKeyId?: string;
  scopeType: string;
  metric: string;
  threshold: number;
  limitValue: number;
  usedValue: number;
  acknowledged: boolean;
  createdAt: string;
};

type QuotaAudit = {
  id: number;
  sourceIp?: string;
  action: string;
  targetType: string;
  targetId: string;
  createdAt: string;
};

type CleanupObject = {
  recordId: string;
  objectKey: string;
  sizeBytes: number;
  status: string;
  cleanupAttempts: number;
  lastError?: string;
  createdAt: string;
};

type QuotaUsage = {
  projectName: string;
  quota: QuotaValues;
  usage: Record<string, number>;
  cleanupObjects: CleanupObject[];
};

type Tab = "overview" | "onboarding" | "enterprises" | "key-requests" | "key-risks" | "projects" | "keys" | "logs" | "models" | "rate-limits" | "prices" | "billing" | "quotas" | "integration" | AdminSection;
type AuthStatus = "checking" | "anonymous" | "password_change_required" | "totp_required" | "totp_setup_required" | "recovery_codes" | "authenticated";

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");

function formatTime(value?: string) {
  if (!value) return "从未";
  const normalized = /(?:Z|[+-]\d\d:\d\d)$/.test(value) ? value : `${value}Z`;
  return new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" }).format(new Date(normalized));
}

export default function ConsolePage() {
  const [tab, setTab] = useState<Tab>("overview");
  const [keyProject, setKeyProject] = useState("");
  const [logScope, setLogScope] = useState<LogScope | undefined>();
  const [creditId, setCreditId] = useState<string>();

  function showKeyLogs(scope: LogScope) {
    setLogScope(scope);
    setTab("logs");
  }

  function navigateTab(next: Tab) {
    if (next === tab) return;
    setLogScope(undefined);
    setCreditId(undefined);
    setTab(next);
  }

  const [menuOpen, setMenuOpen] = useState(false);
  const [authStatus, setAuthStatus] = useState<AuthStatus>("checking");
  const [currentUser, setCurrentUser] = useState<AdminUser | null>(null);
  const [csrfToken, setCsrfToken] = useState("");
  const [loginForm, setLoginForm] = useState({ username: "", password: "" });
  const [passwordForm, setPasswordForm] = useState({ currentPassword: "", newPassword: "", confirmPassword: "" });
  const [showPasswordForm, setShowPasswordForm] = useState(false);
  const [authMessage, setAuthMessage] = useState("");
  const [mfaInput, setMfaInput] = useState("");
  const [totpSetup, setTotpSetup] = useState<{ secret: string; qrCodeDataUrl: string } | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [recoverySaved, setRecoverySaved] = useState(false);
  const totpSetupRequested = useRef(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKey[]>([]);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [loadedLists, setLoadedLists] = useState({ projects: false, keys: false });
  const loadVersion = useRef(0);
  const [quotaEvents, setQuotaEvents] = useState<QuotaEvent[]>([]);
  const [quotaAudits, setQuotaAudits] = useState<QuotaAudit[]>([]);
  const sessionVersion = useRef(0);
  const [secret, setSecret] = useState("");
  const [copyNotice, setCopyNotice] = useState("");
  const [accessKey, setAccessKey] = useState<ApiKey | null>(null);
  const [dedicatedCredentials, setDedicatedCredentials] = useState(false);
  const [keyForm, setKeyForm] = useState(emptyKeyForm);
  const customerRefInput = useRef<HTMLInputElement>(null);
  const invalidCustomerRef = keyForm.customerRef !== "" && !customerRefPattern.test(keyForm.customerRef);
  const showCustomerRefError = invalidCustomerRef && (keyForm.customerRefTouched || keyForm.customerRef.length >= 4);
  const keyPolicyReady = keyForm.access.mode === "allowlist"
    ? cleanPolicy(keyForm.access).allowedIps.length > 0
    : keyForm.access.mode === "unrestricted" && keyForm.confirmUnrestricted;
  const [projectDialog, setProjectDialog] = useState<{ migrate?: string } | null>(null);
  const [showKeyForm, setShowKeyForm] = useState(false);
  const [creatingKey, setCreatingKey] = useState(false);
  const [keyCreateError, setKeyCreateError] = useState("");
  const [projectToDelete, setProjectToDelete] = useState<Project | null>(null);
  const [deletingProject, setDeletingProject] = useState(false);

  const navigationGroups = currentUser?.role === "super_admin" ? superAdminNavGroups : operatorNavGroups;
  const sections = navigationGroups.flatMap((group) => group.items);
  const activeSection = sections.find((section) => section.id === tab) ?? sections[0];

  const clearSession = useCallback((message = "") => {
    loadVersion.current += 1;
    sessionVersion.current += 1;
    setCurrentUser(null);
    setCreditId(undefined);
    setCsrfToken("");
    setProjects([]);
    setApiKeys([]);
    setKeyProject("");
    setLogScope(undefined);
    setOverview(null);
    setLoadedLists({ projects: false, keys: false });
    setQuotaEvents([]);
    setQuotaAudits([]);
    setSecret("");
    setCopyNotice("");
    setAccessKey(null);
    setProjectDialog(null);
    setDedicatedCredentials(false);
    setProjectToDelete(null);
    setShowKeyForm(false);
    setCreatingKey(false);
    setKeyCreateError("");
    setKeyForm(emptyKeyForm);
    setShowPasswordForm(false);
    setPasswordForm({ currentPassword: "", newPassword: "", confirmPassword: "" });
    setMfaInput("");
    setTotpSetup(null);
    setRecoveryCodes([]);
    setRecoverySaved(false);
    setMenuOpen(false);
    totpSetupRequested.current = false;
    setLoginForm((current) => ({ username: current.username, password: "" }));
    setTab("overview");
    setAuthMessage(message);
    setAuthStatus("anonymous");
  }, []);

  const adminApi = useCallback<AdminApi>(async (path, init) => {
    try {
      return await requestAdminApi(path, init, csrfToken);
    } catch (caught) {
      if (caught instanceof AdminApiError && caught.status === 403 && caught.code === "invalid_csrf_token") {
        // Read-only recovery for a stale tab. Never replay a rejected write.
        try {
          setCsrfToken(await refreshAdminCsrf(currentUser));
        } catch {
          clearSession("安全校验已失效或登录身份已变化，请重新登录后再操作");
          throw caught;
        }
        throw new AdminApiError("安全校验已更新，本次操作未执行。请重新提交；敏感操作请使用新的动态验证码。", 403, "csrf_token_refreshed", undefined, caught.requestId);
      }
      if (isSessionError(caught)) clearSession("登录会话已过期，请重新登录");
      else if (isPasswordChangeRequired(caught)) setAuthStatus("password_change_required");
      throw caught;
    }
  }, [clearSession, csrfToken, currentUser]);

  const requestCount = usePendingRequests(adminApi,
    authStatus === "authenticated" && currentUser?.role === "admin" ? currentUser.id : undefined);

  const loadAll = useCallback(async () => {
    if (currentUser?.role === "super_admin") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    const version = ++loadVersion.current;
    const failures: string[] = [];
    const load = async (path: string, apply: (data: Record<string, unknown>) => void) => {
      try {
        const data = await adminApi(path);
        if (version === loadVersion.current) apply(data);
      } catch (caught) {
        if (version === loadVersion.current && !isSessionError(caught) && !isPasswordChangeRequired(caught)) {
          failures.push(caught instanceof Error ? caught.message : "控制台加载失败");
          setError([...new Set(failures)].join("；"));
        }
      }
    };
    await Promise.all([
      load("/api/internal/project/list", (data) => { setProjects(data.projects as Project[]); setDedicatedCredentials(Boolean(data.dedicatedCredentials)); setLoadedLists((value) => ({ ...value, projects: true })); }),
      load("/api/internal/apikey/list", (data) => { setApiKeys(data.apiKeys as ApiKey[]); setLoadedLists((value) => ({ ...value, keys: true })); }),
      load("/api/internal/overview", (data) => setOverview(data as unknown as Overview)),
      load("/api/internal/quota/events?limit=100", (data) => setQuotaEvents(data.events as QuotaEvent[])),
      load("/api/internal/quota/audits?limit=100", (data) => setQuotaAudits(data.audits as QuotaAudit[])),
    ]);
    if (version === loadVersion.current) {
      setLoading(false);
    }
  }, [adminApi, currentUser?.role]);

  const applyAuthenticatedUser = useCallback((user: AdminUser) => {
    loadVersion.current += 1;
    setCurrentUser(user);
    if (user.role === "super_admin") setTab("admins");
    else setTab("overview");
    if (user.mustChangePassword) setAuthStatus("password_change_required");
    else if (user.mfaSetupRequired) setAuthStatus("totp_setup_required");
    else setAuthStatus("authenticated");
  }, []);

  useEffect(() => {
    let cancelled = false;
    void requestAdminApi("/api/internal/auth/me").then((data) => {
      if (cancelled) return;
      const user = data.user as AdminUser;
      applyAuthenticatedUser(user);
      setCsrfToken(String(data.csrfToken ?? ""));
    }).catch((caught) => {
      if (!cancelled) clearSession(caught instanceof AdminApiError && caught.status !== 401 ? caught.message : "");
    });
    return () => { cancelled = true; };
  }, [applyAuthenticatedUser, clearSession]);

  useEffect(() => {
    if (authStatus !== "authenticated") return;
    const timer = window.setTimeout(() => void loadAll(), 0);
    return () => window.clearTimeout(timer);
  }, [authStatus, loadAll]);

  useEffect(() => {
    if (authStatus !== "totp_setup_required" || !csrfToken || totpSetup) return;
    let cancelled = false;
    if (totpSetupRequested.current) return;
    const timer = window.setTimeout(() => {
      totpSetupRequested.current = true;
      setLoading(true);
      void requestAdminApi("/api/internal/auth/totp/setup", { method: "POST" }, csrfToken)
        .then((data) => {
          if (!cancelled) setTotpSetup({ secret: String(data.secret ?? ""), qrCodeDataUrl: String(data.qrCodeDataUrl ?? "") });
        })
        .catch((caught) => {
          if (!cancelled) setAuthMessage(caught instanceof Error ? caught.message : "TOTP绑定初始化失败");
        })
        .finally(() => { if (!cancelled) setLoading(false); });
    }, 0);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [authStatus, csrfToken, totpSetup]);

  async function login(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setAuthMessage("");
    try {
      const secondFactor = mfaInput.trim();
      const data = await requestAdminApi("/api/internal/auth/login", {
        method: "POST",
        body: JSON.stringify({
          ...loginForm,
          ...(secondFactor ? /^\d{6}$/.test(secondFactor) ? { totpCode: secondFactor } : { recoveryCode: secondFactor } : {}),
        }),
      });
      const user = data.user as AdminUser;
      setCsrfToken(String(data.csrfToken ?? ""));
      setMfaInput("");
      setLoginForm((current) => ({ username: current.username, password: "" }));
      const session = data.session as { mfaVerified?: boolean } | undefined;
      applyAuthenticatedUser({ ...user, mfaVerified: session?.mfaVerified ?? user.mfaVerified });
    } catch (caught) {
      if (caught instanceof AdminApiError && caught.code === "admin_totp_required") {
        setAuthStatus("totp_required");
      } else if (caught instanceof AdminApiError && caught.retryAfter) setAuthMessage(`${caught.message}，请在 ${caught.retryAfter} 秒后重试`);
      else setAuthMessage(caught instanceof Error ? caught.message : "登录失败");
    } finally {
      setLoading(false);
    }
  }

  async function confirmTotp(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setAuthMessage("");
    try {
      const data = await requestAdminApi(
        "/api/internal/auth/totp/confirm",
        { method: "POST", body: JSON.stringify({ code: mfaInput.trim() }) },
        csrfToken,
      );
      setRecoveryCodes((data.recoveryCodes ?? []) as string[]);
      setMfaInput("");
      setRecoverySaved(false);
      setCurrentUser((current) => current ? { ...current, totpEnabled: true, mfaSetupRequired: false, mfaVerified: true } : current);
      setAuthStatus("recovery_codes");
    } catch (caught) {
      setAuthMessage(caught instanceof Error ? caught.message : "TOTP绑定失败");
    } finally {
      setLoading(false);
    }
  }

  async function changePassword(event: FormEvent) {
    event.preventDefault();
    setAuthMessage("");
    if (passwordForm.newPassword !== passwordForm.confirmPassword) {
      setAuthMessage("两次输入的新密码不一致");
      return;
    }
    setLoading(true);
    try {
      await requestAdminApi("/api/internal/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ currentPassword: passwordForm.currentPassword, newPassword: passwordForm.newPassword }),
      }, csrfToken);
      setPasswordForm({ currentPassword: "", newPassword: "", confirmPassword: "" });
      setShowPasswordForm(false);
      clearSession("密码已修改，请使用新密码重新登录");
    } catch (caught) {
      if (isSessionError(caught)) clearSession("登录会话已过期，请重新登录");
      else setAuthMessage(caught instanceof Error ? caught.message : "密码修改失败");
    } finally {
      setLoading(false);
    }
  }

  async function logout() {
    try {
      await requestAdminApi("/api/internal/auth/logout", { method: "POST" }, csrfToken);
    } catch {
      // 本地状态必须立即失效；服务端会话仍受自身过期和撤销规则约束。
    } finally {
      clearSession("");
    }
  }

  async function deleteProject() {
    if (!projectToDelete || deletingProject) return;
    setDeletingProject(true);
    setError("");
    try {
      await adminApi("/api/internal/project/delete", {
        method: "DELETE",
        body: JSON.stringify({ name: projectToDelete.name }),
      });
      setProjectToDelete(null);
      await loadAll();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "删除项目失败");
    } finally {
      setDeletingProject(false);
    }
  }

  async function createKey(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (creatingKey || !keyPolicyReady || invalidCustomerRef) return;
    const password = event.currentTarget.elements.namedItem("currentPassword") as HTMLInputElement;
    const currentPassword = password.value;
    password.value = "";
    const { name, projectName, customerRef, access, confirmUnrestricted } = keyForm;
    const session = sessionVersion.current;
    setKeyCreateError("");
    setCreatingKey(true);
    try {
      const data = await adminApi("/api/internal/apikey/create", { method: "POST",
        body: JSON.stringify({
          name, projectName, customerRef: customerRef || undefined, currentPassword,
          allowedIps: cleanPolicy(access).allowedIps, confirmUnrestricted,
        }) });
      if (session !== sessionVersion.current) return;
      setCopyNotice("");
      setSecret(data.secret as string);
      setKeyForm(emptyKeyForm);
      setShowKeyForm(false);
      await loadAll();
    } catch (caught) {
      if (session === sessionVersion.current) setKeyCreateError(caught instanceof Error ? caught.message : "生成 API Key 失败");
    } finally {
      if (session === sessionVersion.current) setCreatingKey(false);
    }
  }

  async function copySecret() {
    try {
      await navigator.clipboard.writeText(secret);
      setCopyNotice("已复制，请妥善保管。");
    } catch {
      setCopyNotice("浏览器未允许复制，请选中密钥手动复制。");
    }
  }

  async function disableKey(id: string) {
    if (!window.confirm("禁用后，使用该 Key 的请求会立即失败。确认禁用？")) return;
    try {
      await adminApi("/api/internal/apikey/disable", { method: "PUT", body: JSON.stringify({ keyId: id }) });
      await loadAll();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "禁用失败");
    }
  }

  async function enableKey(key: ApiKey) {
    if (key.status !== "disabled") return;
    if (!window.confirm(`确认重新启用 API Key“${key.name}”？\n\n用户持有的原完整 Key 将立即恢复访问权限。`)) return;
    try {
      await adminApi("/api/internal/apikey/enable", {
        method: "PUT",
        body: JSON.stringify({ keyId: key.id }),
      });
      await loadAll();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "重新启用失败");
    }
  }

  async function deleteKey(key: ApiKey) {
    if (key.status !== "disabled") return;
    setError("");
    try {
      await adminApi("/api/internal/apikey/delete", {
        method: "DELETE",
        body: JSON.stringify({ keyId: key.id }),
      });
      await loadAll();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "删除 API Key 失败");
    }
  }

  async function bindProject(id: string, projectName: string) {
    try {
      await adminApi("/api/internal/apikey/bind-project", { method: "POST", body: JSON.stringify({ keyId: id, projectName }) });
      await loadAll();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "绑定项目失败");
    }
  }

  if (authStatus === "anonymous" || authStatus === "totp_required") {
    return (
      <AdminLogin
        key={authStatus}
        credentials={loginForm}
        onCredentialsChange={setLoginForm}
        verifying={authStatus === "totp_required"}
        code={mfaInput}
        onCodeChange={setMfaInput}
        onBack={() => clearSession("")}
        onSubmit={login}
        busy={loading}
        message={authMessage}
        workspaceLoginUrl={process.env.NODE_ENV === "development" ? "http://127.0.0.1:3003/workspace/app/" : "/workspace/app/"}
      />
    );
  }

  const businessProjects = projects.filter((project) => !project.isPersonalWorkspace);
  return (
    <ConsoleShell
      activeId={tab}
      title={currentUser?.role === "super_admin" ? activeSection?.label ?? "安全管理" : activeSection?.title ?? "控制台"}
      description={activeSection?.description ?? ""}
      groups={navigationGroups}
      pendingRequests={requestCount.count}
      identity={{
        displayName: currentUser?.displayName || currentUser?.username || "管理员",
        username: currentUser?.username ?? "需要登录",
        roleLabel: currentUser?.role === "super_admin" ? "超级管理员" : "管理员",
        secureLabel: currentUser?.role === "super_admin"
          ? (currentUser.mfaVerified ? "TOTP安全会话" : "免TOTP登录会话")
          : "管理员会话已隔离",
      }}
      menuOpen={menuOpen}
      authPresentation={authStatus !== "authenticated"}
      error={error && authStatus === "authenticated" ? error : undefined}
      refreshBusy={loading}
      onMenuOpenChange={setMenuOpen}
      onSelect={(id) => { if (sections.some((section) => section.id === id)) navigateTab(id as Tab); }}
      onDismissError={() => setError("")}
      onRefresh={currentUser?.role !== "super_admin" && !["onboarding", "enterprises", "key-requests"].includes(tab) ? () => void loadAll() : undefined}
      onChangePassword={() => { setAuthMessage(""); setShowPasswordForm(true); }}
      onLogout={() => void logout()}
    >

        {authStatus === "authenticated" && currentUser && tab === "onboarding" && <OnboardingPanel
          adminApi={adminApi} supervisor={currentUser.role === "super_admin"} onChanged={loadAll} />}
        {authStatus === "authenticated" && currentUser?.role === "admin" && tab === "enterprises" &&
          <EnterprisePanel adminApi={adminApi} />}
        {authStatus === "authenticated" && currentUser?.role === "admin" && tab === "key-requests" &&
          <KeyRequestPanel adminApi={adminApi} onPending={requestCount.update} onPrepare={() => navigateTab("onboarding")} />}
        {authStatus === "authenticated" && currentUser?.role === "admin" && <KeyRiskCenter
          active={tab === "key-risks"} adminApi={adminApi} refreshing={loading}
          onCredit={(id) => { navigateTab("billing"); setCreditId(id); }}
          onOpen={() => navigateTab("key-risks")} onLogs={showKeyLogs} onChanged={loadAll}
          onAccess={(id) => {
            const item = apiKeys.find((key) => key.id === id);
            if (item) setAccessKey(item);
            else setError("此 Key 已变更，请刷新后重新核对。");
          }} />}
        {currentUser?.role !== "super_admin" && tab === "overview" && <OverviewPanel overview={overview} onNavigate={navigateTab} apiKeys={apiKeys} projects={projects} onLogs={showKeyLogs} />}
        {currentUser?.role !== "super_admin" && tab === "projects" && (loadedLists.projects ? <ProjectsPanel
          projects={projects} adminApi={adminApi} refreshing={loading}
          onKeys={(projectName) => { setKeyProject(projectName); navigateTab("keys"); }}
          onCreate={() => { setError(""); setProjectDialog({}); }}
          onMigrate={dedicatedCredentials ? (migrate) => setProjectDialog({ migrate }) : undefined}
          onDelete={setProjectToDelete}
          onSafetyChange={(name, required) => setProjects((items) => items.map((item) =>
            item.name === name ? { ...item, arkVideoSafetyRequired: required } : item))}
        /> : <div className="content" role="status">{loading ? "正在加载项目列表…" : "项目列表加载失败，请点击右上角刷新重试。"}</div>)}
        {currentUser?.role !== "super_admin" && tab === "keys" && (loadedLists.keys && loadedLists.projects ? <KeysPanel apiKeys={apiKeys} onAccess={setAccessKey} projects={projects} projectFilter={keyProject} onProject={setKeyProject} onLogs={showKeyLogs} onCreate={(projectName) => { setKeyForm((current) => ({ ...current, projectName: businessProjects.find((project) => project.name === (projectName || current.projectName))?.name || businessProjects[0]?.name || "" })); setShowKeyForm(true); }} onDisable={disableKey} onEnable={enableKey} onDelete={deleteKey} onBind={bindProject} /> : <div className="content" role="status">{loading ? "正在加载API Key列表…" : "API Key列表加载失败，请点击右上角刷新重试。"}</div>)}
        {currentUser?.role !== "super_admin" && tab === "logs" && <ApiCallLogsPanel initialScope={logScope} projects={projects} apiKeys={apiKeys} adminApi={adminApi} onReturn={() => navigateTab("key-risks")} />}
        {currentUser?.role !== "super_admin" && tab === "models" && (loadedLists.projects ? <ModelRelayPanel projects={projects} apiKeys={apiKeys} adminApi={adminApi} /> : <div className="content" role="status">{loading ? "正在加载项目列表…" : "项目列表加载失败，请点击右上角刷新重试。"}</div>)}
        {currentUser?.role !== "super_admin" && tab === "rate-limits" && (loadedLists.keys && loadedLists.projects ? <ModelRateLimitsPanel projects={projects} apiKeys={apiKeys} adminApi={adminApi} /> : <div className="content" role="status">{loading ? "正在加载项目和 API Key…" : "项目或 API Key 列表加载失败，请点击右上角刷新重试。"}</div>)}
        {currentUser?.role !== "super_admin" && tab === "prices" && <ModelPriceTable adminApi={adminApi} />}
        {currentUser?.role !== "super_admin" && tab === "billing" && <BillingPanel projects={projects} adminApi={adminApi} initialCreditId={creditId} />}
        {currentUser?.role !== "super_admin" && tab === "quotas" && <QuotaPanel projects={projects} apiKeys={apiKeys} events={quotaEvents} audits={quotaAudits} adminApi={adminApi} onChanged={() => loadAll()} />}
        {currentUser?.role !== "super_admin" && tab === "integration" && <IntegrationPanel />}
        {isAdminSection(tab) && currentUser?.role === "super_admin" && <AdminPanel key={tab} section={tab} currentUser={currentUser} adminApi={adminApi} onRestored={(message) => clearSession(message)} onUserChanged={setCurrentUser} />}
      {authStatus === "checking" && <div className="modalBackdrop"><div className="unlockCard authChecking"><LoaderCircle size={27} className="spin" /><h2>正在验证会话</h2><p>请稍候，系统正在确认当前管理员身份。</p></div></div>}

      {authStatus === "totp_setup_required" && currentUser && <DialogBackdrop><form className="unlockCard totpSetupCard" role="dialog" aria-modal="true" aria-label="绑定TOTP验证器" onSubmit={confirmTotp}>
        <span className="lockMark"><Smartphone size={24} /></span><h2>绑定TOTP验证器</h2>
        <p>超级管理员必须完成二次验证绑定后才能使用安全管理功能。使用验证器扫描二维码，再输入当前6位验证码。</p>
        {totpSetup?.qrCodeDataUrl ? <span className="totpQr" role="img" aria-label="TOTP绑定二维码" style={{ backgroundImage: `url(${totpSetup.qrCodeDataUrl})` }} /> : <LoaderCircle size={28} className="spin totpLoading" />}
        {totpSetup?.secret && <div className="totpManual"><small>无法扫码时手动输入密钥</small><code>{totpSetup.secret}</code><button type="button" className="secondary" onClick={() => void navigator.clipboard.writeText(totpSetup.secret)}><Clipboard size={14} />复制密钥</button></div>}
        <label>6位动态验证码<input type="text" inputMode="numeric" autoComplete="one-time-code" required minLength={6} maxLength={6} pattern="\d{6}" value={mfaInput} onChange={(event) => setMfaInput(event.target.value.replace(/\D/g, "").slice(0, 6))} /></label>
        {authMessage && <div className="formError" role="alert">{authMessage}</div>}
        <div className="passwordActions"><button type="button" className="secondary" onClick={() => void logout()}>退出</button><button className="primary" disabled={mfaInput.length !== 6 || loading}>{loading ? <><LoaderCircle size={17} className="spin" />绑定中</> : "确认绑定"}</button></div>
      </form></DialogBackdrop>}

      {authStatus === "recovery_codes" && recoveryCodes.length > 0 && <DialogBackdrop><section className="unlockCard recoveryCard" role="dialog" aria-modal="true" aria-labelledby="recovery-title">
        <span className="lockMark"><ShieldCheck size={24} /></span><h2 id="recovery-title">保存一次性恢复码</h2>
        <p>手机丢失时可用恢复码登录。每个只能使用一次，关闭后系统不会再次显示。</p>
        <pre>{recoveryCodes.join("\n")}</pre>
        <button className="secondary wide" onClick={() => void navigator.clipboard.writeText(recoveryCodes.join("\n"))}><Clipboard size={15} />复制全部恢复码</button>
        <label className="recoveryConfirm"><input type="checkbox" checked={recoverySaved} onChange={(event) => setRecoverySaved(event.target.checked)} /><span>我已将恢复码保存在安全位置</span></label>
        <button className="primary wide" disabled={!recoverySaved} onClick={() => { setRecoveryCodes([]); setAuthStatus("authenticated"); }}>进入安全管理</button>
      </section></DialogBackdrop>}

      {(authStatus === "password_change_required" || showPasswordForm) && currentUser && <DialogBackdrop><form className="unlockCard" role="dialog" aria-modal="true" aria-label={authStatus === "password_change_required" ? "首次登录，请修改密码" : "修改管理员密码"} onSubmit={changePassword}>
        <span className="lockMark"><KeyRound size={24} /></span><h2>{authStatus === "password_change_required" ? "首次登录，请修改密码" : "修改管理员密码"}</h2>
        <p>{authStatus === "password_change_required" ? "初始密码只能用于首次登录。修改成功后请使用新密码重新登录。" : "修改密码后，全部登录会话都会失效，请使用新密码重新登录。"}</p>
        <label>当前密码<input type="password" autoComplete="current-password" required value={passwordForm.currentPassword} onChange={(event) => setPasswordForm({ ...passwordForm, currentPassword: event.target.value })} /></label>
        <label>新密码<input type="password" autoComplete="new-password" required minLength={14} value={passwordForm.newPassword} onChange={(event) => setPasswordForm({ ...passwordForm, newPassword: event.target.value })} /><small>14～128 个字符，且不能与用户名相同。</small></label>
        <label>确认新密码<input type="password" autoComplete="new-password" required minLength={14} value={passwordForm.confirmPassword} onChange={(event) => setPasswordForm({ ...passwordForm, confirmPassword: event.target.value })} /></label>
        {authMessage && <div className="formError" role="alert">{authMessage}</div>}
        <div className="passwordActions">{authStatus !== "password_change_required" && <button type="button" className="secondary" onClick={() => { setShowPasswordForm(false); setAuthMessage(""); setPasswordForm({ currentPassword: "", newPassword: "", confirmPassword: "" }); }}>取消</button>}<button className="primary" disabled={loading}>{loading ? <><LoaderCircle size={17} className="spin" />保存中</> : "保存新密码"}</button></div>
      </form></DialogBackdrop>}

      {projectDialog && <ProjectBindingDialog adminApi={adminApi} migrate={projectDialog.migrate}
        onClose={() => setProjectDialog(null)} onSaved={() => { setProjectDialog(null); void loadAll(); }} />}

      {projectToDelete && <Modal title="删除项目" onClose={() => { if (!deletingProject) setProjectToDelete(null); }}>
        <div className="deleteProjectConfirm">
          <span className="deleteProjectMark"><Trash2 size={22} /></span>
          <div>
            <h3>确认删除“{projectToDelete.displayName}”？</h3>
            <p>项目标识：<code>{projectToDelete.name}</code></p>
          </div>
          {projectToDelete.keyCount > 0 && <div className="note">该项目仍关联 {projectToDelete.keyCount} 个 API Key，因此不能删除。请先迁移这些 Key，或将其禁用后逐一删除。</div>}
          {projectToDelete.activeAssetCount > 0 && <div className="note">该项目仍有 {projectToDelete.activeAssetCount} 个未删除素材，请先完成删除和 TOS 清理。</div>}
          <p className="deleteProjectHint">此操作只删除本系统中的项目映射，不会删除火山控制台中的真实项目。</p>
          <div className="modalActions">
            <button type="button" className="secondary" onClick={() => setProjectToDelete(null)} disabled={deletingProject}>取消</button>
            <button type="button" className="dangerButton" onClick={() => void deleteProject()} disabled={deletingProject || projectToDelete.keyCount > 0 || projectToDelete.activeAssetCount > 0}>
              {deletingProject ? <><LoaderCircle size={16} className="spin" />删除中</> : <><Trash2 size={16} />确认删除</>}
            </button>
          </div>
        </div>
      </Modal>}

      {showKeyForm && <Modal title="生成业务 API Key" onClose={() => { if (!creatingKey) {
        setShowKeyForm(false); setKeyCreateError(""); setKeyForm(emptyKeyForm);
      } }}><form onSubmit={createKey} className="stackForm">
        <label>Key 名称<input required disabled={creatingKey} maxLength={100} value={keyForm.name} onChange={(event) => setKeyForm({ ...keyForm, name: event.target.value })} placeholder="customer-production" /></label>
        <div className="keyCustomerRef">
          <label htmlFor="key-customer-ref">客户编号（可选）</label>
          <small id="key-ref-format" role={showCustomerRefError ? "alert" : undefined}>
            {showCustomerRefError && <strong>格式错误。</strong>}请以 C- 开头，后接 2 至 24 位大写字母或数字，例如 C-002。
          </small>
          <input id="key-customer-ref" ref={customerRefInput} disabled={creatingKey} value={keyForm.customerRef}
            autoComplete="off" maxLength={26} pattern={customerRefPattern.source} placeholder="C-002"
            aria-invalid={showCustomerRefError} aria-describedby="key-ref-format key-ref-note"
            onBlur={() => setKeyForm((form) => ({ ...form, customerRefTouched: Boolean(form.customerRef) }))}
            onChange={(event) => {
              const customerRef = event.target.value.trim().toUpperCase();
              setKeyForm({ ...keyForm, customerRef, customerRefTouched: Boolean(customerRef) && keyForm.customerRefTouched });
              setKeyCreateError("");
            }} />
          <small id="key-ref-note">同一客户请沿用原编号，登记后不可修改。请勿填写手机号或密钥。</small>
        </div>
        <label>绑定项目<select required disabled={creatingKey} value={keyForm.projectName} onChange={(event) => {
          setKeyForm({ ...keyForm, projectName: event.target.value, access: emptyKeyForm.access, confirmUnrestricted: false });
          setKeyCreateError("");
        }}><option value="">选择项目</option>{businessProjects.map((project) => <option key={project.name} value={project.name}>{project.displayName}  /  {project.name}</option>)}</select></label>
        <div className="note">新 Key 自动共享项目已开通的模型。请单独设置这把 Key 的调用来源。</div>
        <PolicyFields value={keyForm.access} disabled={creatingKey} onChange={(access) => {
          setKeyForm({ ...keyForm, access, confirmUnrestricted: false });
          setKeyCreateError("");
        }} />
        {keyForm.access.mode === "unrestricted" && <label className="keyIpConsent">
          <input type="checkbox" required disabled={creatingKey} checked={keyForm.confirmUnrestricted}
            onChange={(event) => setKeyForm({ ...keyForm, confirmUnrestricted: event.target.checked })} />
          确认允许任何 IP 首次绑定，绑定后仅该 IP 可用
        </label>}
        <label>当前管理员密码
          <input name="currentPassword" autoComplete="current-password" type="password" required disabled={creatingKey} maxLength={256} />
        </label>
        {keyCreateError && <div role="alert" className="formError">{keyCreateError}</div>}
        {showCustomerRefError && <button type="button" className="keyRefCorrection" onClick={() => customerRefInput.current?.focus()}>
          <AlertTriangle size={18} aria-hidden="true" />客户编号有误，请修改或留空
        </button>}
        <button className="primary wide" disabled={creatingKey || !keyPolicyReady || invalidCustomerRef}>{creatingKey ? "正在生成…" : "生成 API Key"}</button>
      </form></Modal>}

      {accessKey && <KeyAccessDialog item={accessKey} adminApi={adminApi} onClose={() => setAccessKey(null)}
        onSaved={(nextSecret) => {
          setAccessKey(null);
          if (nextSecret) { setCopyNotice(""); setSecret(nextSecret); }
          void loadAll();
        }} />}

      {secret && <Modal title="立即保存 API Key" onClose={() => setSecret("")}><div className="secretBox">
        <p>完整 Key 只显示一次。请通过安全渠道交付给用户。</p><code>{secret}</code>
        <button className="primary wide" onClick={() => void copySecret()}><Clipboard size={17} />复制 API Key</button>
        {copyNotice && <p role="status">{copyNotice}</p>}
      </div></Modal>}
    </ConsoleShell>
  );
}

function OverviewPanel({ overview, onNavigate, projects, apiKeys, onLogs }: {
  overview: Overview | null;
  onNavigate: (tab: "integration" | "logs") => void;
  projects: Project[];
  apiKeys: ApiKey[];
  onLogs: (scope: LogScope) => void;
}) {
  const stats = overview?.stats;
  const count = (value?: number) => value?.toLocaleString("zh-CN") ?? "—";
  const tokenValue = overview && stats?.tokenUsage === 0 && stats.tokenUsageIncompleteCalls
    ? "—"
    : stats?.tokenUsage?.toLocaleString("zh-CN") ?? "—";

  return <div className="content consolePage overviewWorkspace">
    <section className="overviewSummary" aria-label="业务统计">
      <ConsolePageHeading
        title="业务统计"
        description="所有项目的累计数据"
        actions={<button className="consoleButton consoleButtonPrimary" type="button" onClick={() => onNavigate("integration")}><BookOpen size={18} />查看 API 接入</button>}
      />
      <ConsoleMetrics items={[
        { label: "累计请求", icon: <Activity />, value: count(stats?.requestsTotal), busy: !overview, valueLabel: overview ? "累计请求" : "累计请求等待加载" },
        { label: "失败请求", icon: <AlertTriangle />, value: count(stats?.errorsTotal), busy: !overview },
        { label: "模型调用次数", icon: <Cpu />, value: count(stats?.modelCalls), busy: !overview },
        {
          label: "Token 消耗", icon: <Blocks />, value: tokenValue, busy: !overview,
          note: stats?.tokenUsageIncompleteCalls ? tokenValue === "—" ? "Token 消耗未返回完整用量" : "已知用量 / " + stats.tokenUsageIncompleteCalls + " 次调用未返回完整 Token" : undefined,
          valueLabel: !overview ? "Token 消耗等待加载" : tokenValue === "—" ? "Token 消耗未返回完整用量" : "Token 消耗",
        },
        { label: "项目空间", icon: <Folder />, value: count(stats?.projects), busy: !overview },
        { label: "有效 API Keys", icon: <KeyRound />, value: count(stats?.activeKeys), busy: !overview },
        { label: "素材记录", icon: <FileStack />, value: count(stats?.assetsTotal), busy: !overview },
        { label: "累计上传量", icon: <Upload />, value: stats ? bytesLabel(stats.uploadBytesTotal) : "—", note: stats ? count(stats.uploadsTotal) + " 次成功上传" : undefined, busy: !overview },
      ]} />
    </section>
    <section className="consoleDataSurface">
      <ConsoleSectionHeading
        title="最近请求"
        actions={<button type="button" className="consoleButton consoleButtonQuiet" onClick={() => onNavigate("logs")}>查看调用日志<ArrowRight size={17} /></button>}
      />
      <div className="dataTable recentTable consoleTable">
        <div className="tableRow tableHead"><span>接口</span><span>API Key</span><span>项目</span><span>状态</span><span>耗时</span><span>时间</span></div>
        {overview?.recent.length ? overview.recent.map((row, index) => {
          const key = apiKeys.find((item) => item.id === row.apiKeyId && item.projectName === row.projectName);
          const label = row.apiKeyName || row.apiKeyPrefix || "—";
          return <div className="tableRow" key={row.createdAt + "-" + index}>
            <span data-label="接口" className="mono">{row.method ? row.method + " " : ""}{row.routeTemplate || row.path || row.action}</span>
            <span data-label="API Key">
              {key && projects.some((project) => project.name === row.projectName)
                ? <button className="consoleDrillLink" aria-label={`查看 ${label} 的调用日志`}
                    onClick={() => onLogs({ projectName: row.projectName, apiKeyId: key.id })}>{label}<ArrowRight size={16} /></button>
                : label}
            </span>
            <span data-label="项目">{row.projectName}</span>
            <span data-label="状态"><i className={"httpStatus " + (row.statusCode < 400 ? "ok" : "bad")}>{row.statusCode}</i></span>
            <span data-label="耗时">{row.durationMs} ms</span><span data-label="时间">{formatTime(row.createdAt)}</span>
          </div>;
        }) : <div className="emptyRow">{overview ? "暂无调用记录" : "正在加载最近请求…"}</div>}
      </div>
    </section>
  </div>;
}

function ProjectsPanel({ projects, onCreate, onDelete, onKeys, onMigrate, adminApi, refreshing, onSafetyChange }: {
  projects: Project[];
  onKeys: (projectName: string) => void;
  onCreate: () => void;
  onDelete: (project: Project) => void;
  onMigrate?: (name: string) => void;
  adminApi: AdminApi;
  refreshing: boolean;
  onSafetyChange: (name: string, required: boolean) => void;
}) {
  const [selected, setSelected] = useState<Project | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function saveVideoSafety() {
    if (!selected || saving) return;
    setSaving(true);
    setError("");
    const required = !selected.arkVideoSafetyRequired;
    try {
      const result = await adminApi("/api/internal/project/ark-video-safety", {
        method: "PUT", body: JSON.stringify({ projectName: selected.name, required }),
      });
      if (result.projectName !== selected.name || result.arkVideoSafetyRequired !== required) {
        throw new Error("未确认项目设置，请刷新后核对。");
      }
      onSafetyChange(selected.name, required);
      setSelected(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "保存视频用户标识设置失败");
    } finally {
      setSaving(false);
    }
  }

  return <div className="content consolePage">
    <ConsolePageHeading title="项目空间" description="管理火山资源项目与业务 Key 的对应关系。" actions={<button className="consoleButton consoleButtonPrimary" type="button" onClick={onCreate}><Plus size={16} />新建项目</button>} />
    <section className="consoleDataSurface">
      <ConsoleSectionHeading title="项目目录" description={"已配置 " + projects.length + " 个项目空间"} />
      <div className="dataTable consoleTable projectTable"><div className="tableRow tableHead"><span>项目</span><span>说明</span><span>有效 Key</span><span>全部 Key</span><span>素材</span><span>视频用户标识</span><span>操作</span></div>
        {projects.map((project) => <div className="tableRow" key={project.name}>
          <div className="projectIdentity" data-label="项目"><span className="projectIcon">{project.displayName.slice(0, 1).toUpperCase()}</span><span><b>{project.displayName}</b><code>{project.name}</code></span></div>
          <span data-label="说明" className="projectVolcInfo">{project.description || "暂无描述"}
            {project.volcProjectName ? <small>火山 {project.volcProjectName} · 主账号尾号 {project.volcAccountSuffix} · {project.volcUserName}{!project.volcEnabled && "（已停用）"}</small>
              : onMigrate && <button className="consoleDrillLink" onClick={() => onMigrate(project.name)} aria-label={"为 " + project.name + " 绑定专属凭证"}>绑定专属凭证</button>}
          </span>
          <span data-label="有效 Key">{project.activeKeyCount || 0}</span>
          <span data-label="全部 Key">
            <button className="consoleDrillLink" onClick={() => onKeys(project.name)} aria-label={`查看 ${project.displayName} 的 API Keys`}>
              {project.keyCount || 0}<ArrowRight size={16} />
            </button>
          </span>
          <span data-label="素材">{project.activeAssetCount || 0}</span>
          <span data-label="视频用户标识">
            <button type="button" className="consoleDrillLink" disabled={refreshing || saving}
              aria-label={`设置 ${project.displayName} 的视频用户标识，当前${project.arkVideoSafetyRequired ? "必填" : "自动补齐"}`}
              onClick={() => { setSelected(project); setError(""); }}>
              {project.arkVideoSafetyRequired ? "必填" : "自动补齐"}<ArrowRight size={15} />
            </button>
          </span>
          <span data-label="操作"><button className="consoleIconButton consoleDangerIcon" type="button" onClick={() => onDelete(project)} aria-label={"删除项目 " + project.displayName}><Trash2 size={15} /></button></span>
        </div>)}
        {!projects.length && <ConsoleEmptyState title="还没有项目空间" description="新建项目并关联火山资源项目。" />}
      </div>
    </section>
    {selected && <Modal title="国内方舟视频用户标识" onClose={() => { if (!saving) setSelected(null); }}>
      <div className="stackForm">
        <div><strong>{selected.displayName}</strong> <code>{selected.name}</code></div>
        <p>此设置对项目下所有业务 Key 生效，适用于新建视频、样片和样片转成片。查询和取消不受影响。用户标识用于追踪和限流，不能代替 Key 的 IP 白名单或应用登录校验。</p>
        {selected.arkVideoSafetyRequired
          ? <p>改为自动补齐后，调用方可省略 <code>safety_identifier</code>。传入的值仍会校验格式。</p>
          : <p>改为必填后，客户每次创建任务都要传入 <code>safety_identifier</code>。每位抽卡师使用固定且唯一的脱敏 ID。缺失或格式错误会返回 422，请先确认客户已完成接入。</p>}
        {!selected.isPersonalWorkspace && <p>多个客户共用项目时，请分别登记客户编号。未登记客户编号的 Key 传入相同 ID 会被视为同一来源。</p>}
        {selected.isPersonalWorkspace
          ? <p>个人 Key 始终按所属账号识别。更换 Key 或填写不同的有效脱敏 ID，都不会改变个人标识。</p>
          : <p>企业 Key 传入有效脱敏 ID 时优先按用户识别。自动补齐时若省略 ID，有管理员 IP 白名单的 Key 按出口 IP 区分，否则按客户编号或 Key 区分。</p>}
        {error && <div className="formError" role="alert">{error}</div>}
        <div className="modalActions">
          <button type="button" className="secondary" onClick={() => setSelected(null)} disabled={saving}>取消</button>
          <button type="button" className="primary" onClick={() => void saveVideoSafety()} disabled={saving || refreshing}>
            {saving ? "保存中…" : selected.arkVideoSafetyRequired ? "改为自动补齐" : "改为必填"}
          </button>
        </div>
      </div>
    </Modal>}
  </div>;
}

function KeysPanel({ apiKeys, onAccess, projects, projectFilter, onProject, onLogs, onCreate, onDisable, onEnable, onDelete, onBind }: {
  apiKeys: ApiKey[];
  projects: Project[];
  projectFilter: string;
  onProject: (name: string) => void;
  onLogs: (scope: LogScope) => void;
  onCreate: (project: string) => void;
  onAccess: (key: ApiKey) => void;
  onDisable: (id: string) => Promise<void>;
  onEnable: (key: ApiKey) => Promise<void>;
  onDelete: (key: ApiKey) => Promise<void>;
  onBind: (id: string, project: string) => Promise<void>;
}) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const businessProjects = projects.filter((project) => !project.isPersonalWorkspace);
  const project = projects.some((item) => item.name === projectFilter) ? projectFilter : "";
  const personalOnly = projects.some((item) => item.name === project && item.isPersonalWorkspace);
  const canCreate = businessProjects.length > 0 && !personalOnly;
  const query = search.trim().toLocaleLowerCase();
  const expired = (key: ApiKey) => key.status === "active" && Boolean(key.effectiveExpiresAt && new Date(key.effectiveExpiresAt) <= new Date());
  const filtered = apiKeys.filter((key) =>
    (!project || key.projectName === project) && (!status || (expired(key) ? "expired" : key.status) === status)
    && [key.name, key.keyPrefix, key.projectName, key.customerRef, key.accountId, key.id].some((text) => text?.toLocaleLowerCase().includes(query)));
  const hasFilters = Boolean(project || status || query);
  const clear = () => { setSearch(""); setStatus(""); onProject(""); };

  return <div className="content consolePage">
    <ConsolePageHeading title="访问凭证" description={personalOnly ? "此项目仅供个人工作台使用，用户登录后自行创建和轮换密钥。" : "完整业务 Key 仅在创建或轮换成功时显示一次。"} actions={
      <button className="consoleButton consoleButtonPrimary" type="button" onClick={() => onCreate(project)} disabled={!canCreate}>
        <Plus size={16} />生成 API Key
      </button>
    } />
    <section className="consoleDataSurface">
      <ConsoleSectionHeading title="API Key 目录" description={hasFilters ? `匹配 ${filtered.length} / ${apiKeys.length} 个凭证` : `已配置 ${apiKeys.length} 个凭证`} />
      <div className="keyDirectoryFilters" role="group" aria-label="筛选 API Key">
        <label><Search size={18} /><input type="search" aria-label="搜索 API Key" value={search}
          placeholder="搜索名称、前缀、客户编号或项目" autoComplete="off" onChange={(event) => setSearch(event.target.value)} /></label>
        <select aria-label="按项目筛选 Key" value={project} onChange={(event) => onProject(event.target.value)}>
          <option value="">全部项目</option>
          {projects.map((item) => <option key={item.name} value={item.name}>{item.displayName} / {item.name}</option>)}
        </select>
        <select aria-label="按状态筛选 Key" value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">全部状态</option><option value="active">有效</option><option value="expired">已到期</option><option value="disabled">已禁用</option>
        </select>
        <button type="button" className="consoleButton consoleButtonQuiet" disabled={!hasFilters} onClick={clear}>清除筛选</button>
      </div>
      <div className="dataTable keyTable consoleTable"><div className="tableRow tableHead"><span>凭证</span><span>Key 前缀</span><span>绑定项目</span><span>最近使用</span><span>状态</span><span>操作</span></div>
        {filtered.map((key) => <div className="tableRow" key={key.id}>
          <span data-label="凭证"><b>{key.name}</b><small>{formatTime(key.createdAt)}</small>
            {key.customerRef && <small>客户 {key.customerRef}</small>}
            {key.accountId && <small>账户 {key.accountId}</small>}
            {projects.some((item) => item.name === key.projectName) &&
              <button type="button" className="consoleDrillLink" aria-label={`查看 ${key.name} 的调用日志`}
                onClick={() => onLogs({ projectName: key.projectName, apiKeyId: key.id })}>
                <Activity size={16} />调用日志
              </button>}
          </span>
          <span className="mono" data-label="Key 前缀">{key.keyPrefix}
            <small>{key.isPersonal ? "个人" : "业务"} · 单 IP{key.hasIpLimits ? " · IP 白名单" :
              !key.isPersonal && <span className="keyNoIpLimit"> · 无白名单</span>}</small>
          </span>
          <span data-label="绑定项目">{key.isPersonal || key.projectFixed ? <span>{key.projectName}{key.projectFixed && <small>专用账号 · 固定项目</small>}</span> : <select aria-label={"绑定项目 " + key.name} className="inlineSelect" value={key.projectName} disabled={key.status !== "active"} onChange={(event) => void onBind(key.id, event.target.value)}>{businessProjects.map((project) => <option key={project.name} value={project.name}>{project.name}</option>)}</select>}</span>
          <span data-label="最近使用">{formatTime(key.lastUsedAt)}
            {key.effectiveExpiresAt && <small>{formatTime(key.effectiveExpiresAt)} 到期</small>}
          </span>
          <span data-label="状态"><i className={"state " + key.status}>{key.status !== "active" ? "已禁用" : expired(key) ? "已到期" : "有效"}</i></span>
          <span className="keyActions" data-label="操作">
            {key.status === "active" ? <>
              <button type="button" className="consoleButton consoleButtonQuiet" aria-label={"访问设置 " + key.name} onClick={() => onAccess(key)}>设置</button>
              <button type="button" className="consoleButton consoleButtonDanger" onClick={() => void onDisable(key.id)}>禁用</button>
            </> : key.isPersonal ? "已停用" : <>
              <button type="button" className="consoleButton consoleButtonQuiet" onClick={() => void onEnable(key)}><RotateCcw size={14} />启用</button>
              <button type="button" className="consoleButton consoleButtonDanger" onClick={() => void onDelete(key)}><Trash2 size={14} />删除</button>
            </>}
          </span>
        </div>)}
        {apiKeys.length > 0 && !filtered.length && <ConsoleEmptyState title="没有符合条件的 API Key"
          description="可以更换项目、状态或搜索关键词。" />}
        {!apiKeys.length && <ConsoleEmptyState title="还没有 API Key" description={personalOnly ? "用户创建个人密钥后，会显示在这里。" : canCreate ? "为客户创建业务凭证并绑定到所属项目。" : "先创建业务项目。个人工作台用户自行管理密钥。"} action={canCreate ? <button className="consoleButton consoleButtonPrimary" type="button" onClick={() => onCreate(project)}><Plus size={16} />生成 API Key</button> : undefined} />}
      </div>
    </section>
  </div>;
}

function bytesLabel(value: number) {
  if (value >= 1024 ** 3) return `${(value / 1024 ** 3).toFixed(2)} GiB`;
  if (value >= 1024 ** 2) return `${(value / 1024 ** 2).toFixed(1)} MiB`;
  if (value >= 1024) return `${(value / 1024).toFixed(1)} KiB`;
  return `${value} B`;
}

function QuotaPanel({ projects, apiKeys, events, audits, adminApi, onChanged }: { projects: Project[]; apiKeys: ApiKey[]; events: QuotaEvent[]; audits: QuotaAudit[]; adminApi: AdminApi; onChanged: () => Promise<void> }) {
  const [projectName, setProjectName] = useState("");
  const [keyId, setKeyId] = useState("");
  const [usage, setUsage] = useState<QuotaUsage | null>(null);
  const [projectForm, setProjectForm] = useState<QuotaDraft>({});
  const [projectEnabled, setProjectEnabled] = useState(false);
  const [keyForm, setKeyForm] = useState<QuotaDraft>({});
  const [loadedKeyId, setLoadedKeyId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const selectedProjectName = projects.some((project) => project.name === projectName) ? projectName : (projects[0]?.name ?? "");
  const currentUsage = usage?.projectName === selectedProjectName ? usage : null;
  const projectKeys = useMemo(() => apiKeys.filter((key) => key.projectName === selectedProjectName), [apiKeys, selectedProjectName]);
  const selectedKeyId = projectKeys.some((key) => key.id === keyId) ? keyId : (projectKeys[0]?.id ?? "");
  const keyReady = Boolean(currentUsage && selectedKeyId && loadedKeyId === selectedKeyId);
  const projectLimits = currentUsage?.quota ?? {};
  const projectPayload = quotaPayload(currentUsage ? projectForm : {});
  const keyPayload = quotaPayload(keyReady ? keyForm : {}, projectLimits);

  useEffect(() => {
    if (!selectedProjectName) return;
    let cancelled = false;
    void adminApi(`/api/internal/quota/usage?projectName=${encodeURIComponent(selectedProjectName)}`).then((data) => {
      if (cancelled) return;
      const next = data as unknown as QuotaUsage;
      setUsage(next);
      setProjectEnabled(Boolean(next.quota.enabled));
      setProjectForm(quotaDraft(next.quota));
    }).catch((caught) => { if (!cancelled) setMessage(caught instanceof Error ? caught.message : "额度加载失败"); });
    return () => { cancelled = true; };
  }, [adminApi, selectedProjectName]);

  useEffect(() => {
    if (!selectedKeyId) return;
    let cancelled = false;
    void adminApi(`/api/internal/apikey/quota?keyId=${encodeURIComponent(selectedKeyId)}`).then((data) => {
      if (cancelled) return;
      const next = data.quota as QuotaValues;
      setKeyForm(quotaDraft(next));
      setLoadedKeyId(selectedKeyId);
    }).catch((caught) => { if (!cancelled) setMessage(caught instanceof Error ? caught.message : "Key 子额度加载失败"); });
    return () => { cancelled = true; };
  }, [adminApi, selectedKeyId]);

  async function saveProject(event: FormEvent) {
    event.preventDefault();
    if (busy || !currentUsage || !projectPayload.valid) return;
    setBusy(true);
    setMessage("");
    try {
      await adminApi("/api/internal/project/quota", { method: "PUT", body: JSON.stringify({ projectName: selectedProjectName, enabled: projectEnabled, ...projectPayload.values }) });
      setMessage("项目额度已保存并立即生效");
      await onChanged();
      const data = await adminApi(`/api/internal/quota/usage?projectName=${encodeURIComponent(selectedProjectName)}`);
      setUsage(data as unknown as QuotaUsage);
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "项目额度保存失败");
    } finally {
      setBusy(false);
    }
  }

  async function saveKey(event: FormEvent) {
    event.preventDefault();
    if (busy || !keyReady || !keyPayload.valid) return;
    setBusy(true);
    setMessage("");
    try {
      await adminApi("/api/internal/apikey/quota", { method: "PUT", body: JSON.stringify({ keyId: selectedKeyId, ...keyPayload.values }) });
      setMessage("API Key 子额度已保存");
      await onChanged();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "Key 子额度保存失败");
    } finally {
      setBusy(false);
    }
  }

  async function acknowledge(eventId: number) {
    await adminApi("/api/internal/quota/event/ack", { method: "POST", body: JSON.stringify({ eventId }) });
    await onChanged();
  }

  return <div className="content quotaConsole">
    <div className="pageIntro"><div><h2>额度与用量</h2><p>按企业项目设置总闸门，再为测试或批处理 Key 收紧子额度。</p></div><span className={`quotaMode ${projectEnabled ? "guarded" : "open"}`}>{!currentUsage ? "等待额度数据" : projectEnabled ? "额度已启用" : "当前不限额"}</span></div>
    <div className="quotaSelector">
      <label>企业项目
        <select value={selectedProjectName} disabled={busy || !projects.length} onChange={(event) => {
          setProjectName(event.target.value);
          setKeyId("");
          setLoadedKeyId("");
          setMessage("");
        }}>
          {!projects.length && <option value="">暂无企业项目</option>}
          {projects.map((project) => <option key={project.name} value={project.name}>{project.displayName}  /  {project.name}</option>)}
        </select>
      </label>
      <div><b>{currentUsage ? (currentUsage.usage.cleanupPending ?? 0) : "—"}</b><span>待清理 TOS 对象</span></div>
    </div>

    <section className="quotaMeters" aria-label="项目额度使用情况">
      {quotaFields.map((field) => {
        const used = currentUsage?.usage[field.key];
        const limit = projectEnabled ? currentUsage?.quota[field.key] : null;
        const ratio = limit && used != null ? Math.min(100, used / limit * 100) : 0;
        return <article className="quotaMeter" key={field.key} aria-busy={!currentUsage}><div><span>{field.label}</span><b>{used == null ? "—" : field.bytes ? bytesLabel(used) : used.toLocaleString()}</b></div><div className="meterTrack"><i style={{ width: `${ratio}%` }} /></div><small>{!currentUsage ? "等待用量数据" : limit ? `上限 ${field.bytes ? bytesLabel(limit) : limit.toLocaleString()}` : "不限额"}</small></article>;
      })}
    </section>

    <div className="quotaEditGrid">
      <form className="panel quotaForm" onSubmit={saveProject}>
        <div className="panelHead">
          <div><h3>项目总额度</h3><p>选择常用值或「自定义」手动输入。关闭后项目和 Key 额度均不生效。</p></div>
          <label className="compactToggle">
            <input type="checkbox" checked={Boolean(currentUsage && projectEnabled)} disabled={busy || !currentUsage} onChange={(event) => setProjectEnabled(event.target.checked)} />
            <span>{!currentUsage ? "加载中" : projectEnabled ? "启用" : "关闭"}</span>
          </label>
        </div>
        <QuotaFields draft={currentUsage ? projectForm : {}} onChange={setProjectForm} errors={projectPayload.errors} disabled={busy || !currentUsage} />
        <button className="primary" disabled={busy || !currentUsage || !projectPayload.valid}>保存项目额度</button>
      </form>

      <form className="panel quotaForm" onSubmit={saveKey}>
        <div className="panelHead">
          <div><h3>API Key 子额度</h3><p>继承项目时，Key 不单独限额。自设额度不能超过项目上限。</p></div>
        </div>
        <div className="keyQuotaSelect">
          <label>选择 Key
            <select value={selectedKeyId} disabled={busy || !projectKeys.length} onChange={(event) => { setKeyId(event.target.value); setLoadedKeyId(""); setMessage(""); }}>
              {!projectKeys.length && <option value="">该项目暂无 Key</option>}
              {projectKeys.map((key) => <option key={key.id} value={key.id}>{key.name}  /  {key.keyPrefix}</option>)}
            </select>
          </label>
        </div>
        <QuotaFields draft={keyReady ? keyForm : {}} onChange={setKeyForm} errors={keyPayload.errors} projectLimits={projectLimits} disabled={busy || !keyReady} />
        <button className="secondary" disabled={busy || !keyReady || !keyPayload.valid}>保存 Key 子额度</button>
      </form>
    </div>
    {message && <div className="quotaMessage" role="status">{message}</div>}

    <section className="panel quotaEvents"><div className="panelHead"><div><h3>额度事件</h3><p>70%、90%、100% 阈值及硬限制会在这里留痕，同一窗口自动去重。</p></div></div>{events.length ? events.map((event) => <div className={`quotaEvent ${event.acknowledged ? "acknowledged" : ""}`} key={event.id}><span className="eventMark"><AlertTriangle size={16} /></span><div><b>{event.projectName}  /  {quotaFields.find((field) => field.key === event.metric.replace(/_([a-z])/g, (_, letter: string) => letter.toUpperCase()))?.label ?? event.metric}</b><small>{event.scopeType === "project" ? "项目" : "API Key"}达到 {event.threshold}%  /  {event.usedValue}/{event.limitValue}  /  {formatTime(event.createdAt)}</small></div>{event.acknowledged ? <i>已确认</i> : <button className="secondary" onClick={() => void acknowledge(event.id)}>确认</button>}</div>) : <div className="emptyRow">暂无额度事件</div>}</section>
    <div className="quotaBottomGrid">
      <section className="panel quotaLedger"><div className="panelHead"><div><h3>待处理 TOS 对象</h3><p>未注册文件保留 48 小时；删除失败对象由后台重试。</p></div></div>{currentUsage?.cleanupObjects?.length ? currentUsage.cleanupObjects.map((item) => <div className="ledgerRow" key={item.recordId}><div><b>{item.objectKey}</b><small>{bytesLabel(item.sizeBytes)}  /  {formatTime(item.createdAt)}</small></div><span>{item.status}{item.cleanupAttempts ? `  /  重试 ${item.cleanupAttempts}` : ""}</span></div>) : <div className="emptyRow">当前没有待处理对象</div>}</section>
      <section className="panel quotaLedger"><div className="panelHead"><div><h3>额度修改审计</h3><p>记录修改目标、来源 IP 与操作时间。</p></div></div>{audits.length ? audits.map((audit) => <div className="ledgerRow" key={audit.id}><div><b>{audit.targetType === "project" ? "项目" : "API Key"}  /  {audit.targetId}</b><small>{audit.sourceIp || "未知来源"}  /  {formatTime(audit.createdAt)}</small></div><span>{audit.action.endsWith("project.update") ? "项目额度" : "Key 子额度"}</span></div>) : <div className="emptyRow">暂无额度修改记录</div>}</section>
    </div>
  </div>;
}

function IntegrationPanel() {
  return <section className="content clientDocsPanel" aria-label="客户 API 接口文档">
    <div className="clientDocsActions">
      <div className="clientDocsHeading"><h2>客户 API 接口文档</h2><p>业务 API 地址 <code>{API_BASE_URL}</code></p></div>
      <div>
        <a className="secondary" href={CLIENT_DOCS_URL} target="_blank" rel="noopener noreferrer">独立窗口阅读</a>
        <a className="primary" href={CLIENT_DOCS_URL} download="星辰平台-API-接口文档.html">下载 HTML</a>
      </div>
    </div>
    <iframe
      className="clientDocsFrame"
      title="星辰平台 API 接口文档"
      src={CLIENT_DOCS_URL}
      sandbox="allow-scripts allow-downloads allow-modals"
      allow="clipboard-write"
      referrerPolicy="no-referrer"
    />
  </section>;
}

function Modal({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const titleId = useId();
  const dialogRef = useRef<HTMLElement>(null);
  useDialogFocus(true, dialogRef);
  return <div className="modalBackdrop"><section ref={dialogRef} tabIndex={-1} className="modal" role="dialog" aria-modal="true" aria-labelledby={titleId}><header><h2 id={titleId}>{title}</h2><button type="button" onClick={onClose} aria-label="关闭"><X size={19} /></button></header>{children}</section></div>;
}
