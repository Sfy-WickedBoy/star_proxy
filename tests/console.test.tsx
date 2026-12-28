import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import ConsolePage from "../app/page";
import TocWalletAdmin from "../app/toc-wallet-admin";

type MockData = {
  projects?: Array<Record<string, unknown>>;
  apiKeys?: Array<Record<string, unknown>>;
  events?: Array<Record<string, unknown>>;
  audits?: Array<Record<string, unknown>>;
  projectCreateError?: string;
  projectSources?: Array<Record<string, unknown>>;
  volcCredentials?: Array<Record<string, unknown>>;
  loginError?: { message: string; code: string; status: number; retryAfter?: number };
  mustChangePassword?: boolean;
  role?: "super_admin" | "admin";
  totpRequired?: boolean;
  mfaSetupRequired?: boolean;
  loginTotpBypass?: boolean;
  expireOnPath?: string;
  backupCreatedAt?: string | null;
  monitorPercent?: number;
  modeltop?: boolean;
  channelCreateCsrfOnce?: boolean;
  channelCreateIdentityChange?: boolean;
  recent?: Array<Record<string, unknown>>;
  overviewTokenUsage?: number;
  overviewTokenIncomplete?: number;
};

function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
}

function installFetch(data: MockData = {}) {
  let loginPolicyBypass = Boolean(data.loginTotpBypass);
  let channelCsrfChanged = false;
  const projects = data.projects ?? [
    { name: "customer_a", displayName: "客户 A", description: "", keyCount: 1, activeKeyCount: 1, activeAssetCount: 0 },
    { name: "customer_b", displayName: "客户 B", description: "", keyCount: 1, activeKeyCount: 1, activeAssetCount: 0 },
  ];
  const apiKeys = data.apiKeys ?? [
    { id: "key-a", name: "生产 Key", keyPrefix: "vap_live_a…", projectName: "customer_a", status: "active", createdAt: "2026-08-13 00:00:00" },
    { id: "key-b", name: "批处理 Key", keyPrefix: "vap_live_b…", projectName: "customer_b", status: "active", createdAt: "2026-08-13 00:00:00" },
  ];
  const events = data.events ?? [{ id: 7, projectName: "customer_a", scopeType: "project", metric: "read_qpm", threshold: 90, limitValue: 100, usedValue: 90, acknowledged: false, createdAt: "2026-08-13 00:00:00" }];
  const audits = data.audits ?? [{ id: 8, sourceIp: "10.0.0.8", action: "quota.project.update", targetType: "project", targetId: "customer_a", createdAt: "2026-08-13 00:00:00" }];
  const currentUser = { id: "admin-1", username: "owner", displayName: "系统管理员", role: data.role ?? "admin", status: "active", mustChangePassword: Boolean(data.mustChangePassword), totpEnabled: data.role === "super_admin" && !data.mfaSetupRequired, mfaSetupRequired: Boolean(data.mfaSetupRequired), mfaVerified: !data.loginTotpBypass && (data.role !== "super_admin" || !data.mfaSetupRequired), loginTotpBypass: Boolean(data.loginTotpBypass), createdAt: "2026-08-10 00:00:00", lastLoginAt: "2026-08-19 08:00:00", lastLoginIp: "127.0.0.1" };
  let users = [currentUser, { id: "admin-2", username: "operator", displayName: "运营管理员", role: "admin", status: "active", mustChangePassword: false, createdAt: "2026-08-11 00:00:00", lastLoginAt: "2026-08-18 08:00:00", lastLoginIp: "10.0.0.8" }];
  const tocAccounts = [{ id: "toc-account-1", email: "customer@example.test", status: "active", emailVerifiedAt: "2026-08-12 00:00:00", createdAt: "2026-08-11 00:00:00", totalKeyCount: 2, activeKeyCount: 2 }];
  const sessions = [
    { id: "session-current", current: true, createdAt: 1787107200, lastSeenAt: 1787107800, absoluteExpiresAt: 1787150400, sourceIp: "127.0.0.1", userAgent: "Windows Chrome" },
    { id: "session-old", current: false, createdAt: 1787020800, lastSeenAt: 1787024400, absoluteExpiresAt: 1787110800, sourceIp: "10.0.0.8", userAgent: "Macintosh Safari" },
  ];
  const backupItem = { id: "20260819-080000-000001", databaseFile: "avatar_proxy-20260819-080000-000001.db", auditFile: "admin_audit-20260819-080000-000001.jsonl", databaseBytes: 2048, auditBytes: 1024, createdAt: data.backupCreatedAt ?? "2026-08-19T08:00:00Z", valid: true, counts: { projects: 2, apiKeys: 2, adminUsers: 2, adminAudits: 19 } };
  const monitorEmail = { enabled: true, configured: true, recipients: ["ops@example.test", "owner@example.test"], source: "legacy_env", activeAccountId: "mail_legacy",
    accounts: [{ id: "mail_legacy", provider: "custom", host: "smtp.example.test", port: 465, username: "alerts@example.test", fromEmail: "alerts@example.test", security: "ssl", timeoutSeconds: 10, passwordConfigured: true }],
    providers: [{ id: "qq", label: "QQ 邮箱", host: "smtp.qq.com", domains: ["qq.com", "foxmail.com"], helpUrl: "https://service.mail.qq.com/" }, { id: "163", label: "网易 163", host: "smtp.163.com", domains: ["163.com"], helpUrl: "https://help.mail.126.com/" }] };
  const monitorSettings = { enabled: true, configuredEnabled: true, runtimeEnabled: true, path: "C:\\data", warningPercent: 80, criticalPercent: 90, emergencyPercent: 95, recoveryPercent: 75, sampleIntervalSeconds: 60, persistIntervalSeconds: 300, retentionDays: 30, emailConfigured: true, emailRecipientCount: 2, email: monitorEmail };
  const monitorSample = { path: "C:\\data", totalBytes: 160 * 1024 ** 3, usedBytes: 109.4 * 1024 ** 3, availableBytes: 50.6 * 1024 ** 3, reservedBytes: 0, usedPercent: data.monitorPercent ?? 68.4, level: "normal", sampledAt: 1_787_107_800 };
  let providerChannels: Array<{
    id: string; projectName: string; name: string; provider: string;
    config: Record<string, string>; status: string; secretHint: string;
    lastTestStatus?: string; lastTestLatencyMs?: number;
  }> = [{ id: "channel-ark", projectName: "customer_a", name: "客户A方舟", provider: "volcengine_ark", config: { projectName: "customer_a" }, status: "active", secretHint: "ark****1234", lastTestStatus: "success", lastTestLatencyMs: 88 }];
  const modelCatalog = [
    { id: "glm-5.2", displayName: "GLM 5.2", manufacturer: "zhipu", provider: "volcengine_ark", modality: "text", upstreamModel: "glm-5-2-260617", enabled: true },
    { id: "gpt-image-2", displayName: "GPT Image 2", manufacturer: "openai", provider: "modeltop", modality: "image", upstreamModel: "gpt-image-2", enabled: true },
  ];
  const calls: Array<{ path: string; init?: RequestInit }> = [];
  let authenticated = false;
  let passwordChanged = !data.mustChangePassword;

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const path = `${url.pathname}${url.search}`;
    calls.push({ path, init });
    if (url.pathname === "/api/internal/auth/login") {
      if (data.loginError) return jsonResponse({ error: { message: data.loginError.message, code: data.loginError.code } }, data.loginError.status, data.loginError.retryAfter ? { "retry-after": String(data.loginError.retryAfter) } : {});
      const body = JSON.parse(String(init?.body));
      if (body.username !== "owner" || body.password !== "correct-password") return jsonResponse({ error: { message: "用户名或密码错误", code: "invalid_admin_credentials" } }, 401);
      if (data.totpRequired && !data.loginTotpBypass && !body.totpCode && !body.recoveryCode) return jsonResponse({ error: { message: "请输入动态验证码", code: "admin_totp_required" } }, 401);
      authenticated = true;
      return jsonResponse({
        user: { ...currentUser, mfaVerified: undefined },
        csrfToken: "csrf-test",
        session: { ...sessions[0], mfaVerified: currentUser.mfaVerified },
      });
    }
    if (url.pathname === "/api/internal/auth/me") {
      if (!authenticated) return jsonResponse({ error: { message: "需要管理员会话", code: "admin_session_required" } }, 401);
      return jsonResponse({ user: { ...currentUser, mustChangePassword: !passwordChanged, ...(channelCsrfChanged && data.channelCreateIdentityChange ? { role: "admin" } : {}) }, csrfToken: channelCsrfChanged ? "csrf-updated" : "csrf-test", session: sessions[0] });
    }
    if (!authenticated || data.expireOnPath === url.pathname) return jsonResponse({ error: { message: "管理员会话已过期", code: "admin_session_expired" } }, 401);
    if (url.pathname === "/api/internal/auth/change-password") {
      if (new Headers(init?.headers).get("x-csrf-token") !== "csrf-test") return jsonResponse({ error: { message: "CSRF 校验失败", code: "invalid_csrf_token" } }, 403);
      passwordChanged = true;
      return jsonResponse({ user: { ...currentUser, mustChangePassword: false }, csrfToken: "csrf-test" });
    }
    if (url.pathname === "/api/internal/auth/totp/setup") return jsonResponse({ secret: "JBSWY3DPEHPK3PXP", qrCodeDataUrl: "data:image/png;base64,AAAA" });
    if (url.pathname === "/api/internal/auth/totp/confirm") return jsonResponse({ enabled: true, mfaVerified: true, recoveryCodes: ["AAAA-BBBB-CCCC-DDDD", "EEEE-FFFF-GGGG-HHHH"] });
    if (url.pathname === "/api/internal/auth/totp/rotate/setup") return jsonResponse({ secret: "NEWSECRETFORROTATION", qrCodeDataUrl: "data:image/png;base64,BBBB", expiresAt: 1_800_000_600 });
    if (url.pathname === "/api/internal/auth/totp/rotate/confirm") return jsonResponse({ enabled: true, mfaVerified: true, recoveryCodes: ["NEW1-AAAA-BBBB-CCCC", "NEW2-DDDD-EEEE-FFFF"], otherSessionsRevoked: 1 });
    if (url.pathname === "/api/internal/admin/security/login-policy") {
      if (init?.method === "PUT") { const body = JSON.parse(String(init.body)); loginPolicyBypass = body.loginTotpBypass; return jsonResponse({ policy: { loginTotpBypass: loginPolicyBypass, totpEnabled: true }, user: { ...currentUser, loginTotpBypass: loginPolicyBypass, mfaVerified: true }, otherSessionsRevoked: 1 }); }
      return jsonResponse({ policy: { loginTotpBypass: loginPolicyBypass, totpEnabled: true } });
    }
    if (!passwordChanged) return jsonResponse({ error: { message: "请先修改初始密码", code: "password_change_required" } }, 403);
    if (url.pathname === "/api/internal/auth/logout") { authenticated = false; return jsonResponse({ loggedOut: true }); }
    if (url.pathname === "/api/internal/admin/users") {
      if (init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        return jsonResponse({ user: { ...users[1], id: "admin-3", username: body.username, displayName: body.displayName }, initialPassword: "Temp-Password-123!" }, 201);
      }
      return jsonResponse({ users });
    }
    if (/^\/api\/internal\/admin\/toc\/accounts\/[^/]+\/disable$/.test(url.pathname) && init?.method === "PUT") {
      const accountId = url.pathname.split("/").at(-2);
      const account = tocAccounts.find((item) => item.id === accountId);
      if (!account) return jsonResponse({ error: { message: "账户不存在", code: "toc_account_not_found" } }, 404);
      account.status = "disabled";
      account.activeKeyCount = 0;
      return jsonResponse({ account });
    }
    if (url.pathname === "/api/internal/admin/toc/accounts") return jsonResponse({ accounts: tocAccounts });
    if (url.pathname === "/api/internal/admin/audits") {
      const keys = url.searchParams.get("keysOnly") === "true";
      const next = url.searchParams.get("before") === "18";
      return jsonResponse({ audits: [{
        id: keys ? next ? 17 : 18 : 19, actor: "owner", sourceIp: "10.0.0.8", userAgent: "Windows Chrome",
        action: keys ? next ? "apikey.access" : "apikey.rotate" : "admin.auth.login",
        targetType: keys ? "api_key" : "admin_user", targetId: keys ? "key-a" : "admin-1",
        outcome: "success", createdAt: "2026-08-19 08:00:00",
      }], hasMore: keys && !next });
    }
    if (url.pathname === "/api/internal/admin/security-alerts") return jsonResponse({ alerts: [{ id: 21, eventType: "super_admin_login", severity: "critical", message: "超级管理员账号已登录", actor: "owner", sourceIp: "127.0.0.1", targetType: "admin_session", targetId: "session-current", acknowledgedAt: null, createdAt: "2026-08-19 08:00:00" }] });
    if (url.pathname === "/api/internal/admin/security-alerts/ack") return jsonResponse({ alert: { id: 21, acknowledged_at: "2026-08-19 08:05:00" } });
    if (url.pathname === "/api/internal/admin/backups/status") return jsonResponse({ enabled: true, intervalSeconds: 86400, retention: 30, directory: "data/backups", lastRun: { status: "success", completedAt: "2026-08-19 08:00:00", databaseBytes: 2048, auditBytes: 1024 } });
    if (url.pathname === "/api/internal/admin/backups") return jsonResponse({ backups: [backupItem], lastRestore: null });
    if (url.pathname === "/api/internal/admin/backups/run") return jsonResponse({ enabled: true, intervalSeconds: 86400, retention: 30, directory: "data/backups", lastRun: { status: "success", completedAt: "2026-08-19 08:10:00", databaseBytes: 2048, auditBytes: 1024 } });
    if (url.pathname === "/api/internal/admin/system-monitor/status") return jsonResponse({ health: "ok", sample: monitorSample, activeIncidentId: null, recoveryStreak: 0, probeFailureStreak: 0, probeAlertActive: false, lastSampledAt: monitorSample.sampledAt, lastError: null, pendingEmailDeliveries: 0, settings: monitorSettings });
    if (url.pathname === "/api/internal/admin/system-monitor/settings" && init?.method === "PUT") { const body = JSON.parse(String(init.body)); return jsonResponse({ settings: { ...monitorSettings, ...body, currentPassword: undefined } }); }
    if (url.pathname === "/api/internal/admin/system-monitor/email/settings" && init?.method === "PUT") { const body = JSON.parse(String(init.body)); return jsonResponse({ email: { ...monitorEmail, ...body, accounts: body.accounts.map((item: Record<string, unknown>) => ({ ...item, password: undefined, passwordConfigured: true })), currentPassword: undefined, source: "panel" } }); }
    if (url.pathname === "/api/internal/admin/system-monitor/email/test") return jsonResponse({ sent: true });
    if (url.pathname === "/api/internal/provider/projects") return jsonResponse({ projects: projects.map((project) => ({ name: project.name, displayName: project.displayName })) });
    if (url.pathname === "/api/internal/provider/channels" && init?.method === "POST") {
      if (data.channelCreateCsrfOnce && !channelCsrfChanged) {
        channelCsrfChanged = true;
        return jsonResponse({ error: { code: "invalid_csrf_token", message: "CSRF 令牌无效" } }, 403, { "x-request-id": "req_csrf_create" });
      }
      const body = JSON.parse(String(init.body));
      providerChannels = [...providerChannels, { id: "channel-new", projectName: body.projectName, name: body.name, provider: body.provider, config: body.config, status: "active", secretHint: "new****cret", lastTestStatus: undefined, lastTestLatencyMs: undefined }];
      return jsonResponse({ channel: providerChannels.at(-1) }, 201);
    }
    if (url.pathname === "/api/internal/provider/channels") return jsonResponse({ channels: [...(url.searchParams.get("projectName") ? providerChannels.filter((item) => item.projectName === url.searchParams.get("projectName")) : providerChannels), ...(data.modeltop ? [{ id: "channel-modeltop", projectName: "customer_a", name: "客户A ModelTop", provider: "modeltop", status: "active" }] : [])] });
    if (/\/api\/internal\/provider\/channels\/[^/]+\/test$/.test(url.pathname)) return jsonResponse({ test: { status: "success", latencyMs: 77 } });
    if (/\/api\/internal\/provider\/channels\/[^/]+\/name$/.test(url.pathname) && init?.method === "PUT") {
      const channelId = url.pathname.split("/").at(-2);
      const body = JSON.parse(String(init.body));
      providerChannels = providerChannels.map((item) => item.id === channelId ? { ...item, name: body.name } : item);
      return jsonResponse({ channel: providerChannels.find((item) => item.id === channelId) });
    }
    if (/\/api\/internal\/provider\/channels\/[^/]+\/(rotate-key|status)$/.test(url.pathname)) return jsonResponse({ channel: providerChannels[0] });
    if (/\/api\/internal\/provider\/channels\/[^/]+$/.test(url.pathname) && init?.method === "DELETE") return jsonResponse({ deleted: true });
    if (url.pathname === "/api/internal/model/catalog") return jsonResponse({ models: modelCatalog });
    if (/\/api\/internal\/project\/[^/]+\/models\/[^/]+\/channels$/.test(url.pathname) && init?.method === "PUT") {
      const body = JSON.parse(String(init.body));
      return jsonResponse({model:{model:"glm-5.2",displayName:"GLM 5.2",provider:"volcengine_ark",manufacturer:"zhipu",providers:["volcengine_ark"],modality:"text",channelId:"channel-ark",channelName:"客户A方舟",version:body.version+1,channels:body.channels.map((item: Record<string,unknown>)=>({...item,name:"客户A方舟",provider:"volcengine_ark",status:"active"})),enabled:body.enabled}});
    }
    if (/\/api\/internal\/project\/[^/]+\/models$/.test(url.pathname)) {
      const body = init?.method === "PUT" ? JSON.parse(String(init.body)) : null;
      const enabled = body?.bindings?.some((item: { model: string }) => item.model === "glm-5.2") ?? true;
      return jsonResponse({ projectName: "customer_a", models: [
        { model: "glm-5.2", displayName: "GLM 5.2", provider: "volcengine_ark", manufacturer: "zhipu", providers: ["volcengine_ark"], modality: "text", channelId: "channel-ark", channelName: "客户A方舟", version: 1, channels: [{channelId:"channel-ark",name:"客户A方舟",provider:"volcengine_ark",status:"active",weight:1,primary:true}], upstreamModel: "glm-5-2-260617", enabled },
        { model: "gpt-image-2", displayName: "GPT Image 2", provider: "modeltop", manufacturer: "openai", channels: [], version: 0, providers: ["modeltop"], upstreamModels: { modeltop: "gpt-image-2" }, modality: "image", channelId: null, upstreamModel: "gpt-image-2", enabled: false },
      ] });
    }
    if (url.pathname === "/api/internal/inference/usage") return jsonResponse({ usage: [{ id: "usage-1", projectName: "customer_a", apiKeyId: "key-a", model: "glm-5.2", provider: "volcengine_ark", status: "succeeded", inputTokens: 10, outputTokens: 20, generatedImages: null, videoSeconds: null, createdAt: "2026-09-02 08:00:00" }] });
    if (url.pathname === "/api/internal/inference/channel-stats") return jsonResponse({ stats: [] });
    if (url.pathname === "/api/internal/inference/tasks") return jsonResponse({ tasks: [{ id: "task-1", object: "video", model: "wan3.0-video", status: "running", progress: 50, created_at: 1_788_000_000 }] });
    if (url.pathname === "/api/internal/billing/rates") return jsonResponse({ month: url.searchParams.get("month"), rates: [
      { model: "glm-5.2", displayName: "GLM 5.2", provider: "volcengine_ark", modality: "text", configured: true, sourceMonths: ["2026-09"], prices: { inputPerMillionYuan: "8.000000", outputPerMillionYuan: "28.000000" }, rules: [{ metric: "input_tokens", dimension: "", unitSize: 1000000, unitPriceYuan: "8.000000" }, { metric: "output_tokens", dimension: "", unitSize: 1000000, unitPriceYuan: "28.000000" }], editableRules: [{ metric: "input_tokens", dimension: "", unitSize: 1000000, unitPriceYuan: "8.000000" }, { metric: "output_tokens", dimension: "", unitSize: 1000000, unitPriceYuan: "28.000000" }], officialSource: { version: "2026-09-04", url: "https://www.volcengine.com/docs/82379/1544106" } },
      { model: "gpt-image-2", displayName: "GPT Image 2", provider: "maxmodel", modality: "image", configured: false, sourceMonths: [], prices: { perImageYuan: null }, rules: [], editableRules: [{ metric: "image", dimension: "", unitSize: 1, unitPriceYuan: null }], officialSource: null },
    ] });
    if (/\/api\/internal\/billing\/rates\/[^/]+$/.test(url.pathname) && init?.method === "PUT") return jsonResponse({ rate: {} });
    if (/\/api\/internal\/billing\/projects\/[^/]+$/.test(url.pathname) && init?.method === "PUT") return jsonResponse({ billing: { projectName: "customer_a", month: "2026-09", enabled: true, discountBps: 8000, sourceMonth: "2026-09" } });
    if (/\/api\/internal\/billing\/projects\/[^/]+$/.test(url.pathname)) return jsonResponse({ billing: { projectName: "customer_a", month: url.searchParams.get("month"), enabled: true, discountBps: 8000, sourceMonth: "2026-09" } });
    if (url.pathname === "/api/internal/billing/preview") return jsonResponse({ terms: { enabled: true, discountBps: 8000 }, statement: { id: "bill-1", number: "RB-202609-CUSTOMERA", projectName: "customer_a", month: url.searchParams.get("month"), status: "draft", subtotalYuan: "10.000000", discountYuan: "2.000000", adjustmentYuan: "0.000000", totalYuan: "8.000000", pendingCount: 0, generatedAt: "2026-09-01 00:00:00", updatedAt: "2026-09-03 00:00:00" } });
    if (url.pathname === "/api/internal/billing/statements") return jsonResponse({ statements: [{ id: "bill-1", number: "RB-202609-CUSTOMERA", projectName: "customer_a", month: "2026-09", status: "draft", subtotalYuan: "10.000000", discountYuan: "2.000000", adjustmentYuan: "0.000000", totalYuan: "8.000000", pendingCount: 0, generatedAt: "2026-09-01 00:00:00", updatedAt: "2026-09-03 00:00:00" }] });
    if (url.pathname === "/api/internal/billing/statements/bill-1") return jsonResponse({ statement: { id: "bill-1", number: "RB-202609-CUSTOMERA", projectName: "customer_a", month: "2026-09", status: "draft", subtotalYuan: "10.000000", discountYuan: "2.000000", adjustmentYuan: "0.000000", totalYuan: "8.000000", pendingCount: 0, generatedAt: "2026-09-01 00:00:00", updatedAt: "2026-09-03 00:00:00", lines: [{ id: "line-1", model: "glm-5.2", metric: "input_tokens", quantity: "1000000", unitSize: 1000000, unitPriceYuan: "1.200000", listAmountYuan: "1.200000", netAmountYuan: "0.960000" }], adjustments: [], pending: [] } });
    if (/\/api\/internal\/admin\/backups\/[^/]+\/validate$/.test(url.pathname)) return jsonResponse({ backup: { ...backupItem, integrity: "ok", sha256: "abc123" } });
    if (/\/api\/internal\/admin\/backups\/[^/]+\/restore$/.test(url.pathname)) { authenticated = false; return jsonResponse({ restored: true, requiresLogin: true }); }
    if (/\/api\/internal\/admin\/users\/[^/]+\/(enable|disable)$/.test(url.pathname)) {
      const id = url.pathname.split("/").at(-2);
      const status = url.pathname.endsWith("/disable") ? "disabled" : "active";
      users = users.map((item) => item.id === id ? { ...item, status } : item);
      return jsonResponse({ user: users.find((item) => item.id === id) });
    }
    if (/\/api\/internal\/admin\/users\/[^/]+\/reset-password$/.test(url.pathname)) return jsonResponse({ user: users[1], initialPassword: "Reset-Password-456!" });
    if (/\/api\/internal\/admin\/users\/[^/]+$/.test(url.pathname) && init?.method === "DELETE") {
      const id = url.pathname.split("/").at(-1);
      users = users.filter((item) => item.id !== id);
      return jsonResponse({ deleted: true, userId: id, username: "operator" });
    }
    if (url.pathname === "/api/internal/auth/sessions") return jsonResponse({ sessions });
    if (/\/api\/internal\/auth\/sessions\/[^/]+$/.test(url.pathname) && init?.method === "DELETE") return jsonResponse({ revoked: true, sessionId: "session-old" });
    if (url.pathname === "/api/internal/project/list") return jsonResponse({ projects, dedicatedCredentials: Boolean(data.projectSources) });
    if (url.pathname === "/api/internal/project/sources") return jsonResponse({ required: Boolean(data.projectSources), sources: data.projectSources || [] });
    if (url.pathname === "/api/internal/project/migrate") return jsonResponse({ project: projects[0] });
    if (url.pathname === "/api/internal/onboarding") return jsonResponse({ orders: [], models: [], references: [], rateEnabled: true });
    if (url.pathname === "/api/internal/volcengine/credentials") return jsonResponse({ configured: true, credentials: data.volcCredentials || [] });
    if (url.pathname.startsWith("/api/internal/volcengine/credentials/")) return jsonResponse({ ok: true, history: [] });
    if (url.pathname === "/api/internal/project/ark-video-safety" && init?.method === "PUT") {
      const { projectName, required } = JSON.parse(String(init.body));
      return jsonResponse({ projectName, arkVideoSafetyRequired: required });
    }
    if (url.pathname === "/api/internal/apikey/list") return jsonResponse({ apiKeys });
    if (url.pathname === "/api/internal/key-risks/summary") return jsonResponse({ pending: 0, high: 0, degraded: false, intervalSeconds: 300 });
    if (url.pathname === "/api/internal/key-risks") return jsonResponse({ items: [], total: 0 });
    if (url.pathname === "/api/internal/apikey/create") return jsonResponse({ secret: "test-only-local" }, 201);
    if (url.pathname === "/api/internal/model-rate/settings" && init?.method === "PUT") return jsonResponse({ enabled: JSON.parse(String(init.body)).enabled });
    if (url.pathname === "/api/internal/model-rate/settings") return jsonResponse({ enabled: true, overrides: [], keys: [], models: [{ model: "glm-5.2", displayName: "GLM 5.2", modality: "text", limits: { inference: { defaultQps: 5, maxQps: 50 }, query: { defaultQps: 5, maxQps: 20 }, cancel: { defaultQps: 2, maxQps: 20 } } }] });
    if (url.pathname === "/api/internal/model-rate/monitor") return jsonResponse({ points: [], complete: true, lastFlush: "2026-12-03T10:00:00Z" });
    if (url.pathname === "/api/internal/overview") return jsonResponse({ stats: { projects: projects.length, activeKeys: apiKeys.length, requestsTotal: 5891, errorsTotal: 8, assetsTotal: 573, uploadsTotal: 32, uploadBytesTotal: 137153741, modelCalls: 126, tokenUsage: data.overviewTokenUsage ?? 982144, tokenUsageIncompleteCalls: data.overviewTokenIncomplete ?? 0 }, recent: data.recent ?? [] });
    if (url.pathname === "/api/internal/call-logs") return jsonResponse({ items: [{ id: 1, requestId: "request-log-1", apiKeyId: "key-a", apiKeyName: "生产 Key", apiKeyPrefix: "vap_live_a…", projectName: "customer_a", method: "POST", path: "/v1/chat/completions", routeTemplate: "/v1/chat/completions", action: "chat_completions", modelAlias: "glm-5.2", requestParams: { body: { model: "glm-5.2", messages: [{ role: "user", content: "测试" }] } }, statusCode: 200, success: true, responseSummary: { contentType: "application/json", bodyBytes: 256 }, durationMs: 831, responseBytes: 256, sourceIp: "10.0.0.8", userAgent: "OpenAI/Python", isModelCall: true, createdAt: "2026-09-11 08:00:00" }], total: 1, limit: 50, offset: 0 });
    if (url.pathname === "/api/internal/quota/events") return jsonResponse({ events });
    if (url.pathname === "/api/internal/quota/audits") return jsonResponse({ audits });
    if (url.pathname === "/api/internal/quota/usage") {
      const projectName = url.searchParams.get("projectName") ?? "customer_a";
      return jsonResponse({ projectName, quota: { projectName, enabled: projectName === "customer_a", readQpm: projectName === "customer_a" ? 100 : null, writeQpm: projectName === "customer_a" ? 20 : null, maxConcurrency: null, dailyAssetCreates: null, dailyUploadFiles: null, dailyUploadBytes: null, totalAssets: 10, totalStorageBytes: 1024 }, usage: { readQpm: 70, writeQpm: 4, totalAssets: 3, totalStorageBytes: 512, cleanupPending: 1 }, cleanupObjects: [{ recordId: "upload-1", objectKey: `avatar-assets/${projectName}/portrait.png`, sizeBytes: 512, status: "cleanup_pending", cleanupAttempts: 2, createdAt: "2026-08-13 00:00:00" }] });
    }
    if (url.pathname === "/api/internal/project/quota" && init?.method === "PUT") return jsonResponse({ quota: {} });
    if (url.pathname === "/api/internal/apikey/quota" && init?.method === "PUT") return jsonResponse({ quota: {} });
    if (url.pathname === "/api/internal/apikey/quota") return jsonResponse({ quota: { keyId: url.searchParams.get("keyId"), readQpm: 50, writeQpm: null, maxConcurrency: null, dailyAssetCreates: null, dailyUploadFiles: null, dailyUploadBytes: null } });
    if (url.pathname === "/api/internal/quota/event/ack") return jsonResponse({ acknowledged: true });
    if (url.pathname === "/api/internal/project/create" && init?.method === "POST") {
      if (data.projectCreateError) return jsonResponse({ error: { message: data.projectCreateError } }, 422);
      return jsonResponse({ project: JSON.parse(String(init.body)) }, 201);
    }
    if (url.pathname === "/api/internal/project/delete" && init?.method === "DELETE") return jsonResponse({ deleted: true });
    return jsonResponse({ error: { message: `未模拟接口 ${url.pathname}` } }, 500);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls };
}

async function login() {
  const user = userEvent.setup();
  render(<ConsolePage />);
  await screen.findByRole("heading", { name: "登录内部控制台" });
  await user.type(screen.getByLabelText("用户名"), "owner");
  await user.type(screen.getByLabelText("密码"), "correct-password");
  await user.click(screen.getByRole("button", { name: "登录控制台" }));
  await waitFor(() => expect(screen.queryByRole("heading", { name: "登录内部控制台" })).not.toBeInTheDocument());
  return user;
}

describe("内部控制台", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    window.sessionStorage.clear();
  });

  it("使用独立管理员账号登录，并以同源 Session 加载控制台", async () => {
    const { calls } = installFetch();
    await login();
    expect(screen.getByText("控制台 / 业务管理")).toBeInTheDocument();
    expect(document.querySelector(".consoleBrand strong")).toHaveTextContent("星辰平台");
    expect(document.querySelector(".consoleBrand .consoleByline")).toHaveTextContent("瑞池传媒 · RICH MEDIA");
    expect(document.querySelector(".consoleRailFooter")).toBeNull();
    expect(screen.queryByText("业务 API")).not.toBeInTheDocument();
    expect(calls.some((call) => call.path === "/api/internal/auth/me")).toBe(true);
    expect(calls.some((call) => call.path === "/api/internal/auth/login")).toBe(true);
    expect(calls.every((call) => !new Headers(call.init?.headers).has("x-admin-token"))).toBe(true);
    expect(calls.every((call) => call.init?.credentials === "same-origin")).toBe(true);
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("登录窗口将焦点保持在认证表单", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<ConsolePage />);
    const dialog = await screen.findByRole("dialog", { name: "登录内部控制台" });
    expect(dialog.querySelector(".platformBrand")).toHaveTextContent(/星辰模型开放平台\s*Star Proxy/);
    const customerLogin = within(dialog).getByRole("link", { name: "返回工作台登录" });
    expect(customerLogin).toHaveAttribute("href", "/workspace/app/");
    const username = within(dialog).getByLabelText("用户名");
    await waitFor(() => expect(username).toHaveFocus());
    await user.tab({ shift: true });
    expect(customerLogin).toHaveFocus();
    await user.tab();
    expect(username).toHaveFocus();
  });

  it("管理员忘记密码时可查看各自的恢复方式，无需提交账号或密码", async () => {
    const { calls } = installFetch();
    const user = userEvent.setup();
    render(<ConsolePage />);
    const help = await screen.findByRole("button", { name: "忘记密码？" });
    const instructions = screen.getByText(/请联系超级管理员，在「管理员账号」中重置密码/);
    expect(instructions).not.toBeVisible();
    await user.click(help);
    expect(help).toHaveAttribute("aria-expanded", "true");
    expect(instructions).toBeVisible();
    expect(screen.getByText(/验证器恢复码仅用于二次验证/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "收起说明" }));
    expect(instructions).not.toBeVisible();
    expect(calls.some(({ init }) => init?.method === "POST")).toBe(false);
  });

  it("登录页介绍管理员分工，切换密码可见性不会提交登录", async () => {
    const { calls } = installFetch();
    const user = userEvent.setup();
    render(<ConsolePage />);
    const intro = await screen.findByRole("region", { name: "控制台简介" });
    expect(intro).toHaveTextContent("普通管理员");
    expect(intro).toHaveTextContent("超级管理员");
    const password = screen.getByLabelText("密码");
    const submit = screen.getByRole("button", { name: "登录控制台" });
    expect(password).toHaveAttribute("type", "password");
    expect(submit).toBeDisabled();
    await user.type(screen.getByLabelText("用户名"), "owner");
    await user.type(password, "example");
    expect(submit).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "显示密码" }));
    expect(password).toHaveAttribute("type", "text");
    await user.click(screen.getByRole("button", { name: "隐藏密码" }));
    expect(password).toHaveAttribute("type", "password");
    expect(calls.some(({ path }) => path === "/api/internal/auth/login")).toBe(false);
  });

  it("普通管理员可查看模型限流", async () => {
    installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "模型限流" }));
    expect(await screen.findByRole("switch", { name: "模型限流总开关", checked: true })).toBeInTheDocument();
    expect(await screen.findByText("最近 24 小时暂无模型请求数据。")).toBeInTheDocument();
  });

  it("项目对话框约束键盘焦点并在关闭后返回入口", async () => {
    installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    const opener = screen.getByRole("button", { name: "新建项目" });
    await user.click(opener);
    const dialog = screen.getByRole("dialog", { name: "新建项目" });
    const close = within(dialog).getByRole("button", { name: "关闭" });
    expect(close).toHaveFocus();
    await user.type(within(dialog).getByLabelText("火山 ProjectName"), "demo");
    close.focus();
    await user.tab({ shift: true });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await user.click(close);
    expect(opener).toHaveFocus();
  });

  it("移动导航选择后关闭并将焦点移到页面标题", async () => {
    installFetch();
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true }));
    try {
      const user = await login();
      const menu = screen.getByRole("button", { name: "打开导航" });
      await user.click(menu);
      expect(menu).toHaveAttribute("aria-expanded", "true");
      await user.click(screen.getByRole("button", { name: "项目" }));
      expect(menu).toHaveAttribute("aria-expanded", "false");
      expect(screen.getByRole("heading", { name: "项目", level: 1 })).toHaveFocus();
      await user.click(menu);
      expect(screen.getByRole("button", { name: "项目", current: "page" })).toHaveFocus();
      await user.keyboard("{Escape}");
      expect(menu).toHaveFocus();
      expect(menu).toHaveAttribute("aria-expanded", "false");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("概览快捷入口同步当前导航和标题焦点", async () => {
    installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "查看调用日志" }));
    expect(screen.getByRole("heading", { level: 1, name: "调用记录" })).toHaveFocus();
    expect(screen.getByRole("button", { name: "调用日志" })).toHaveAttribute("aria-current", "page");
    await user.click(screen.getByRole("button", { name: "概览" }));
    await user.click(screen.getByRole("button", { name: "查看 API 接入" }));
    expect(screen.getByRole("heading", { level: 1, name: "API 接入说明" })).toHaveFocus();
    expect(screen.getByRole("button", { name: "接入说明" })).toHaveAttribute("aria-current", "page");
  });

  it("超级管理员导航不显示业务限流配置", async () => {
    installFetch({ role: "super_admin" });
    await login();
    expect(screen.queryByRole("button", { name: "模型限流" })).not.toBeInTheDocument();
  });

  it("模型限流设置请求遇到过期会话时返回登录态", async () => {
    installFetch({ expireOnPath: "/api/internal/model-rate/settings" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "模型限流" }));
    expect(await screen.findByRole("heading", { name: "登录内部控制台" })).toBeInTheDocument();
  });

  it("概览慢请求不阻塞项目和Key，统计加载时不显示假0", async () => {
    installFetch();
    const original = globalThis.fetch;
    let resume!: () => void;
    const gate = new Promise<void>((resolve) => { resume = resolve; });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const response = await original(input, init);
      if (String(input).endsWith("/overview")) await gate;
      return response;
    }));
    const user = await login();
    expect(screen.getByLabelText("累计请求等待加载")).toHaveTextContent("—");
    expect(screen.queryByText("暂无调用记录")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "项目" }));
    expect(await screen.findByText("客户 A")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    expect(await screen.findByText("生产 Key")).toBeInTheDocument();
    resume();
    await user.click(screen.getByRole("button", { name: "概览" }));
    expect(await screen.findByText("5,891")).toBeInTheDocument();
  });

  it("辅助接口失败不丢弃已加载列表，退出后拒绝迟到响应回填", async () => {
    installFetch();
    const original = globalThis.fetch;
    let resume!: () => void;
    const gate = new Promise<void>((resolve) => { resume = resolve; });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes("/quota/events")) return jsonResponse({ error: { message: "额度事件暂不可用" } }, 503);
      const response = await original(input, init);
      if (String(input).endsWith("/overview")) await gate;
      return response;
    }));
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    expect(await screen.findByText("客户 A")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("额度事件暂不可用");
    await user.click(screen.getByRole("button", { name: "退出登录" }));
    await screen.findByRole("heading", { name: "登录内部控制台" });
    resume();
    await waitFor(() => expect(screen.queryByText("5,891")).not.toBeInTheDocument());
    expect(screen.queryByText("客户 A")).not.toBeInTheDocument();
  });

  it("概览展示真实已知Token并明确提示不完整用量", async () => {
    installFetch({ overviewTokenUsage: 912000, overviewTokenIncomplete: 5 });
    await login();
    const card = screen.getByText("Token 消耗").closest("article")!;
    await waitFor(() => expect(card).toHaveAttribute("aria-busy", "false"));
    expect(within(card).getByText("912,000")).toBeInTheDocument();
    expect(within(card).getByText("已知用量 / 5 次调用未返回完整 Token")).toBeInTheDocument();
    expect(card).toHaveAttribute("aria-busy", "false");
  });

  it("供应商未返回完整Token时不显示假0，也不伪装成仍在加载", async () => {
    installFetch({ overviewTokenUsage: 0, overviewTokenIncomplete: 3 });
    await login();
    const card = screen.getByText("Token 消耗").closest("article")!;
    await waitFor(() => expect(card).toHaveAttribute("aria-busy", "false"));
    expect(within(card).getByLabelText("Token 消耗未返回完整用量")).toHaveTextContent("—");
    expect(card).toHaveAttribute("aria-busy", "false");
    expect(within(card).queryByLabelText("Token 消耗等待加载")).not.toBeInTheDocument();
  });

  it("显式零Token与未知用量严格区分", async () => {
    installFetch({ overviewTokenUsage: 0, overviewTokenIncomplete: 0 });
    await login();
    const card = screen.getByText("Token 消耗").closest("article")!;
    await waitFor(() => expect(card).toHaveAttribute("aria-busy", "false"));
    expect(within(card).getByText("0")).toBeInTheDocument();
    expect(within(card).queryByLabelText("Token 消耗未返回完整用量")).not.toBeInTheDocument();
  });

  it("概览展示全量累计指标，并可查看逐 Key 脱敏调用日志", async () => {
    const { calls } = installFetch();
    const user = await login();
    expect(screen.getByText("累计请求")).toBeInTheDocument();
    expect(screen.getByText("模型调用次数")).toBeInTheDocument();
    expect(screen.getByText("Token 消耗")).toBeInTheDocument();
    expect(await screen.findByText((content) => content.replace(/\D/g, "") === "982144")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "调用日志" }));
    expect(await screen.findByRole("heading", { name: "业务调用日志" })).toBeInTheDocument();
    const keyFilter = screen.getByLabelText("业务 Key");
    expect(keyFilter).toBeDisabled();
    expect(within(keyFilter).getByRole("option", { name: "请先选择客户项目" })).toBeInTheDocument();
    expect(screen.getByText("选择业务 Key 后自动展示调用记录")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "导出近 30 天" })).not.toBeInTheDocument();
    expect(calls.some((call) => call.path.startsWith("/api/internal/call-logs?"))).toBe(false);
    await user.selectOptions(screen.getByLabelText("客户项目"), "customer_a");
    expect(keyFilter).toBeEnabled();
    expect(within(keyFilter).getByRole("option", { name: "请选择业务 Key" })).toBeInTheDocument();
    expect(within(keyFilter).getByRole("option", { name: /生产 Key/ })).toBeInTheDocument();
    expect(within(keyFilter).queryByRole("option", { name: /批处理 Key/ })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("接口")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("模型")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("结果")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "查询" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "刷新日志" })).not.toBeInTheDocument();
    await user.selectOptions(keyFilter, "key-a");
    expect(screen.getByText("实时更新")).toBeInTheDocument();
    expect(await screen.findByText("/v1/chat/completions")).toBeInTheDocument();
    expect(screen.getByText("glm-5.2")).toBeInTheDocument();
    expect(screen.getByText("vap_live_a… / customer_a")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "导出近 30 天" })).toHaveAttribute(
      "href",
      "/api/internal/call-logs/export.csv?apiKeyId=key-a",
    );
    expect(calls.some((call) => call.path.startsWith("/api/internal/call-logs?") && call.path.includes("apiKeyId=key-a"))).toBe(true);
  });

  it("个人项目可筛选但不能签发或改绑业务 Key，已到期凭证单独筛选", async () => {
    installFetch({
      projects: [
        { name: "shared", displayName: "个人工作台", isPersonalWorkspace: true },
        { name: "business", displayName: "业务项目" },
      ],
      apiKeys: [
        { id: "personal", name: "个人凭证", keyPrefix: "p…", projectName: "shared", status: "active", isPersonal: true },
        { id: "business", name: "历史凭证", keyPrefix: "b…", projectName: "business", status: "active", effectiveExpiresAt: "2020-01-01T00:00:00Z" },
      ],
    });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    const field = await screen.findByLabelText("按项目筛选 Key");
    expect(screen.queryByLabelText("绑定项目 个人凭证")).not.toBeInTheDocument();
    const binding = screen.getByLabelText("绑定项目 历史凭证");
    expect(within(binding).queryByRole("option", { name: /个人工作台/ })).not.toBeInTheDocument();
    await user.selectOptions(field, "shared");
    const create = screen.getByRole("button", { name: "生成 API Key" });
    expect(create).toBeDisabled();
    expect(screen.queryByText("历史凭证")).not.toBeInTheDocument();
    await user.selectOptions(field, "");
    await user.selectOptions(screen.getByLabelText("按状态筛选 Key"), "expired");
    expect(screen.getByText("历史凭证")).toBeInTheDocument();
    expect(screen.queryByText("个人凭证")).not.toBeInTheDocument();
    await user.click(create);
    const dialog = await screen.findByRole("dialog", { name: "生成业务 API Key" });
    expect(within(dialog).getByRole("combobox", { name: "绑定项目" })).toHaveValue("business");
    expect(within(dialog).queryByRole("option", { name: /个人工作台/ })).not.toBeInTheDocument();
  });

  it("生成业务 Key 时明确提示客户编号格式，允许定位、清空和更正后提交", async () => {
    const { calls } = installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    await user.click(await screen.findByRole("button", { name: "生成 API Key" }));
    const form = within(screen.getByRole("dialog", { name: "生成业务 API Key" }));
    const ref = form.getByLabelText("客户编号（可选）");
    const submit = form.getByRole("button", { name: "生成 API Key" });
    await user.type(form.getByLabelText("Key 名称"), "业务服务");
    await user.selectOptions(form.getByLabelText("来源 IP 策略"), "allowlist");
    await user.type(form.getByLabelText("客户服务器公网出口 IP"), "192.0.2.3");
    await user.type(form.getByLabelText("当前管理员密码"), "test-only");
    expect(submit).toBeEnabled();

    await user.type(ref, "A-002");
    expect(ref).toHaveAttribute("aria-invalid", "true");
    expect(ref).toHaveAccessibleDescription(/格式错误.*C-.*2 至 24 位大写字母或数字.*C-002/);
    expect(form.getByRole("alert")).toBeVisible();
    expect(submit).toBeDisabled();
    await user.click(form.getByRole("button", { name: /客户编号有误，请修改或留空/ }));
    expect(ref).toHaveFocus();
    expect(calls.some((call) => call.path === "/api/internal/apikey/create")).toBe(false);

    await user.clear(ref);
    expect(form.queryByRole("alert")).toBeNull();
    expect(submit).toBeEnabled();
    await user.type(ref, "c-0");
    expect(form.queryByRole("alert")).toBeNull();
    await user.tab();
    expect(form.getByRole("alert")).toBeVisible();
    expect(submit).toBeDisabled();
    await user.type(ref, "02");
    expect(ref).toHaveValue("C-002");
    expect(ref).toBeValid();
    expect(form.queryByRole("button", { name: /客户编号有误/ })).toBeNull();
    await user.click(submit);
    await screen.findByRole("dialog", { name: "立即保存 API Key" });
    const requests = calls.filter((call) => call.path === "/api/internal/apikey/create");
    expect(requests).toHaveLength(1);
    expect(JSON.parse(String(requests[0].init?.body)).customerRef).toBe("C-002");
  });

  it("创建业务 Key 后仅弹窗展示，浏览器拒绝剪贴板时可手动复制", async () => {
    const { calls } = installFetch();
    const user = await login();
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValueOnce(new Error("blocked"));
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    await user.click(await screen.findByRole("button", { name: "生成 API Key" }));
    const form = screen.getByRole("dialog", { name: "生成业务 API Key" });
    await user.type(within(form).getByLabelText("Key 名称"), "脚本");
    await user.type(within(form).getByLabelText(/客户编号/), "c-1001");
    expect(within(form).getByLabelText("来源 IP 策略")).toHaveValue("pending");
    expect(within(form).getByRole("button", { name: "生成 API Key" })).toBeDisabled();
    await user.selectOptions(within(form).getByLabelText("来源 IP 策略"), "allowlist");
    expect(within(form).getByRole("button", { name: "生成 API Key" })).toBeDisabled();
    await user.type(within(form).getByLabelText("客户服务器公网出口 IP"), "192.0.2.3{enter}2001:db8::/48");
    await user.type(within(form).getByLabelText("当前管理员密码"), "test-only");
    await user.click(within(form).getByRole("button", { name: "生成 API Key" }));
    const result = await screen.findByRole("dialog", { name: "立即保存 API Key" });
    expect(within(result).getByText("test-only-local")).toBeVisible();
    await user.click(within(result).getByRole("button", { name: "复制 API Key" }));
    expect(await within(result).findByRole("status")).toHaveTextContent("手动复制");
    expect(calls.filter((call) => call.path === "/api/internal/apikey/create")).toHaveLength(1);
    expect(JSON.parse(String(calls.find((call) => call.path === "/api/internal/apikey/create")?.init?.body))).toMatchObject({
      customerRef: "C-1001", currentPassword: "test-only", allowedIps: ["192.0.2.3", "2001:db8::/48"],
      confirmUnrestricted: false,
    });
    await user.click(within(result).getByRole("button", { name: "关闭" }));
    expect(screen.queryByText("test-only-local")).not.toBeInTheDocument();
    expect(JSON.stringify(window.localStorage)).not.toContain("test-only-local");
    expect(JSON.stringify(window.sessionStorage)).not.toContain("test-only-local");
  });

  it("不设白名单时须确认首次绑定，切换策略会撤销之前的确认", async () => {
    const { calls } = installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    await user.click(await screen.findByRole("button", { name: "生成 API Key" }));
    const form = within(screen.getByRole("dialog", { name: "生成业务 API Key" }));
    const submit = form.getByRole("button", { name: "生成 API Key" });
    const mode = form.getByLabelText("来源 IP 策略");
    await user.type(form.getByLabelText("Key 名称"), "企业服务");
    await user.selectOptions(mode, "unrestricted");
    expect(submit).toBeDisabled();
    await user.click(form.getByRole("checkbox", { name: /确认允许任何 IP 首次绑定，绑定后仅该 IP 可用/ }));
    await user.selectOptions(mode, "allowlist");
    await user.selectOptions(mode, "unrestricted");
    expect(submit).toBeDisabled();
    expect(calls.filter((call) => call.path === "/api/internal/apikey/create")).toHaveLength(0);
    await user.click(form.getByRole("checkbox", { name: /确认允许任何 IP/ }));
    await user.type(form.getByLabelText("当前管理员密码"), "test-only");
    await user.click(submit);
    await screen.findByRole("dialog", { name: "立即保存 API Key" });
    expect(JSON.parse(String(calls.find((call) => call.path === "/api/internal/apikey/create")?.init?.body)))
      .toMatchObject({ allowedIps: [], confirmUnrestricted: true });
  });

  it("项目直达 Key 目录，支持组合筛选并带入该 Key 的调用日志", async () => {
    const { calls } = installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    await user.click(await screen.findByRole("button", { name: "查看 客户 A 的 API Keys" }));
    expect(screen.getByLabelText("按项目筛选 Key")).toHaveValue("customer_a");
    expect(screen.queryByText("批处理 Key")).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("按状态筛选 Key"), "disabled");
    expect(screen.getByText("没有符合条件的 API Key")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "清除筛选" }));
    expect(screen.getByText("批处理 Key")).toBeInTheDocument();
    await user.type(screen.getByLabelText("搜索 API Key"), "生产");
    expect(screen.queryByText("批处理 Key")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "查看 生产 Key 的调用日志" }));
    expect(screen.getByLabelText("客户项目")).toHaveValue("customer_a");
    expect(screen.getByLabelText("业务 Key")).toHaveValue("key-a");
    expect(await screen.findByText("/v1/chat/completions")).toBeInTheDocument();
    expect(calls.some((call) => call.path.startsWith("/api/internal/call-logs?apiKeyId=key-a"))).toBe(true);
    await user.click(screen.getByRole("button", { name: "概览" }));
    await user.click(screen.getByRole("button", { name: "调用日志" }));
    expect(screen.getByLabelText("业务 Key")).toBeDisabled();
    expect(screen.queryByText("/v1/chat/completions")).not.toBeInTheDocument();
  });

  it("最近请求只对当前项目仍匹配的 Key 提供日志跳转", async () => {
    const row = {
      action: "chat", method: "POST", path: "/v1/chat/completions", projectName: "customer_a",
      apiKeyId: "key-a", apiKeyName: "生产 Key", statusCode: 200, durationMs: 156, createdAt: "2026-12-11 08:00:00",
    };
    installFetch({ recent: [row, { ...row, apiKeyId: "key-b", apiKeyName: "旧绑定" }, { ...row, apiKeyId: "unknown", apiKeyName: "已删除 Key" }] });
    const user = await login();
    const open = await screen.findByRole("button", { name: "查看 生产 Key 的调用日志" });
    expect(screen.queryByRole("button", { name: /旧绑定|已删除 Key/ })).not.toBeInTheDocument();
    expect(screen.getByText("已删除 Key")).toBeInTheDocument();
    await user.click(open);
    expect(screen.getByLabelText("业务 Key")).toHaveValue("key-a");
    expect(await screen.findByText("request-log-1")).toBeInTheDocument();
  });

  it("接入说明使用统一 HTML 文档并提供独立阅读和下载", async () => {
    installFetch();
    const user = await login();
    expect(screen.queryByRole("button", { name: "视频调试" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "接入说明" }));
    const frame = await screen.findByTitle("星辰平台 API 接口文档");
    expect(screen.getByText("业务 API 地址").querySelector("code")).toHaveTextContent(/^https?:\/\//);
    expect(frame.getAttribute("src")).toMatch(/^\/docs\/client-api\.html\?v=[a-f0-9]{16}$/);
    expect(frame).toHaveAttribute("sandbox", "allow-scripts allow-downloads allow-modals");
    expect(frame.getAttribute("sandbox")).not.toContain("allow-same-origin");
    expect(screen.getByRole("link", { name: "独立窗口阅读" })).toHaveAttribute("href", frame.getAttribute("src"));
    expect(screen.getByRole("link", { name: "下载 HTML" })).toHaveAttribute("download", "星辰平台-API-接口文档.html");
    expect(screen.queryByRole("heading", { name: "创建 Seedance 视频任务" })).not.toBeInTheDocument();
    expect(screen.queryByText("API v5.6")).not.toBeInTheDocument();
  });

  it("普通管理员可以查看项目计费预估和月度账单，但不能修改全局价目", async () => {
    const { calls } = installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "计费账单" }));
    expect(await screen.findByRole("heading", { name: "项目计费账单" })).toBeInTheDocument();
    expect(await screen.findByText("¥8.00")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "模型价目" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "月度账单" }));
    expect(await screen.findByText("RB-202609-CUSTOMERA")).toBeInTheDocument();
    expect(calls.some((call) => call.path.startsWith("/api/internal/billing/preview?"))).toBe(true);
  });

  it("登录锁定时展示 Retry-After", async () => {
    installFetch({ loginError: { message: "登录尝试过多，账号已临时锁定", code: "admin_login_locked", status: 429, retryAfter: 300 } });
    const user = userEvent.setup();
    render(<ConsolePage />);
    await screen.findByRole("heading", { name: "登录内部控制台" });
    await user.type(screen.getByLabelText("用户名"), "owner");
    await user.type(screen.getByLabelText("密码"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "登录控制台" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("300 秒后重试");
  });

  it("已禁用管理员输入正确密码时展示账号禁用提示", async () => {
    installFetch({ loginError: { message: "管理员账号已禁用，请联系超级管理员", code: "admin_user_disabled", status: 403 } });
    const user = userEvent.setup();
    render(<ConsolePage />);
    await screen.findByRole("heading", { name: "登录内部控制台" });
    await user.type(screen.getByLabelText("用户名"), "operator");
    await user.type(screen.getByLabelText("密码"), "correct-password");
    await user.click(screen.getByRole("button", { name: "登录控制台" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("账号已禁用");
  });

  it("首次登录必须修改密码，并带 CSRF 完成修改", async () => {
    const { calls } = installFetch({ mustChangePassword: true });
    const user = await login();
    expect(await screen.findByRole("heading", { name: "首次登录，请修改密码" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("当前密码"), "correct-password");
    await user.type(screen.getByLabelText(/^新密码/), "New-password-123!");
    await user.type(screen.getByLabelText("确认新密码"), "New-password-123!");
    await user.click(screen.getByRole("button", { name: "保存新密码" }));
    expect(await screen.findByRole("heading", { name: "登录内部控制台" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("密码已修改");
    const call = calls.find((item) => item.path === "/api/internal/auth/change-password");
    expect(new Headers(call?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
  });

  it("超级管理员登录必须完成TOTP二次验证", async () => {
    const { calls } = installFetch({ role: "super_admin", totpRequired: true });
    const user = await login();
    expect(await screen.findByRole("heading", { name: "超级管理员二次验证" })).toBeInTheDocument();
    const code = screen.getByLabelText("动态验证码或恢复码");
    await waitFor(() => expect(code).toHaveFocus());
    expect(screen.queryByLabelText("密码")).not.toBeInTheDocument();
    await user.type(code, "123456");
    await user.click(screen.getByRole("button", { name: "验证并登录" }));
    expect(await screen.findByRole("heading", { name: "超级管理员控制中心" })).toBeInTheDocument();
    expect(screen.getByText("TOTP安全会话")).toBeInTheDocument();
    const loginCalls = calls.filter((call) => call.path === "/api/internal/auth/login");
    expect(JSON.parse(String(loginCalls.at(-1)?.init?.body))).toMatchObject({ totpCode: "123456" });
    expect(screen.queryByRole("button", { name: "项目" })).not.toBeInTheDocument();
    expect(await screen.findByText("超级管理员账号已登录")).toBeInTheDocument();
  });

  it("已开启免TOTP的超级管理员可直接登录并在安全面板恢复验证", async () => {
    const { calls } = installFetch({ role: "super_admin", totpRequired: true, loginTotpBypass: true });
    const user = await login();
    expect(await screen.findByRole("heading", { name: "超级管理员控制中心" })).toBeInTheDocument();
    expect(screen.getByText("免TOTP登录会话")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "超级管理员二次验证" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "安全管理" }));
    await user.click(await screen.findByRole("button", { name: "恢复TOTP登录" }));
    const dialog = screen.getByRole("dialog", { name: "恢复TOTP登录" });
    await user.type(within(dialog).getByLabelText("登录安全设置验证密码"), "correct-password");
    await user.type(within(dialog).getByLabelText("登录安全设置动态验证码"), "654321");
    await user.click(within(dialog).getByLabelText("确认修改登录验证方式"));
    await user.click(within(dialog).getByRole("button", { name: "确认恢复TOTP登录" }));
    expect(await screen.findByRole("button", { name: "开启免TOTP登录" })).toBeInTheDocument();
    expect(screen.getByText("TOTP安全会话")).toBeInTheDocument();
    const saved = calls.find((call) => call.path.endsWith("/security/login-policy") && call.init?.method === "PUT");
    expect(JSON.parse(String(saved?.init?.body))).toEqual({ loginTotpBypass: false, currentPassword: "correct-password", totpCode: "654321" });
    expect(new Headers(saved?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("未绑定TOTP的超级管理员必须保存恢复码后才能进入", async () => {
    installFetch({ role: "super_admin", mfaSetupRequired: true });
    const user = await login();
    expect(await screen.findByRole("heading", { name: "绑定TOTP验证器" })).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "TOTP绑定二维码" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("6位动态验证码"), "654321");
    await user.click(screen.getByRole("button", { name: "确认绑定" }));
    expect(await screen.findByRole("heading", { name: "保存一次性恢复码" })).toBeInTheDocument();
    expect(screen.getByText("AAAA-BBBB-CCCC-DDDD", { exact: false })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "进入安全管理" })).toBeDisabled();
    await user.click(screen.getByLabelText("我已将恢复码保存在安全位置"));
    await user.click(screen.getByRole("button", { name: "进入安全管理" }));
    expect(await screen.findByRole("heading", { name: "超级管理员控制中心" })).toBeInTheDocument();
  });

  it("超级管理员仅用当前密码发起换绑，再验证新TOTP完成更换", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "安全管理" }));
    await user.click(await screen.findByRole("button", { name: "更换验证器" }));
    expect(screen.getByRole("heading", { name: "验证当前身份" })).toBeInTheDocument();
    expect(screen.queryByLabelText("当前验证器动态验证码")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "验证并生成新二维码" })).toBeDisabled();
    await user.type(screen.getByLabelText("超级管理员当前密码"), "correct-password");
    expect(screen.getByRole("button", { name: "验证并生成新二维码" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "验证并生成新二维码" }));
    expect(await screen.findByRole("heading", { name: "扫描新的二维码" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "新的TOTP绑定二维码" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("新验证器动态验证码"), "654321");
    await user.click(screen.getByRole("button", { name: "确认更换" }));
    expect(await screen.findByRole("heading", { name: "保存新的恢复码" })).toBeInTheDocument();
    expect(screen.getByText("NEW1-AAAA-BBBB-CCCC", { exact: false })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "完成更换" })).toBeDisabled();
    await user.click(screen.getByLabelText("我已将新的恢复码保存在安全位置"));
    await user.click(screen.getByRole("button", { name: "完成更换" }));
    expect(screen.queryByRole("heading", { name: "保存新的恢复码" })).not.toBeInTheDocument();

    const start = calls.find((call) => call.path === "/api/internal/auth/totp/rotate/setup");
    const confirm = calls.find((call) => call.path === "/api/internal/auth/totp/rotate/confirm");
    expect(JSON.parse(String(start?.init?.body))).toEqual({ currentPassword: "correct-password" });
    expect(JSON.parse(String(confirm?.init?.body))).toEqual({ code: "654321" });
    expect(new Headers(start?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
    expect(new Headers(confirm?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
  });

  it("已绑定TOTP的超级管理员修改密码只需当前密码", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "修改密码" }));
    expect(screen.queryByLabelText(/动态验证码/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("当前密码"), "correct-password");
    await user.type(screen.getByLabelText(/^新密码/), "New-password-123!");
    await user.type(screen.getByLabelText("确认新密码"), "New-password-123!");
    await user.click(screen.getByRole("button", { name: "保存新密码" }));
    expect(await screen.findByRole("heading", { name: "登录内部控制台" })).toBeInTheDocument();
    const call = calls.find((item) => item.path === "/api/internal/auth/change-password");
    expect(JSON.parse(String(call?.init?.body))).toEqual({ currentPassword: "correct-password", newPassword: "New-password-123!" });
    expect(new Headers(call?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
  });

  it("超级管理员可以按厂商、类型、状态和名称筛选全局模型价目", async () => {
    installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "全局模型价目" }));
    const heading = await screen.findByRole("heading", { name: "全局模型价目", level: 3 });
    const section = heading.closest("section");
    expect(section).not.toBeNull();

    expect(within(section!).getByText("显示 2 / 2 个模型")).toBeInTheDocument();
    await user.click(within(section!).getByRole("button", { name: "OpenAI" }));
    expect(within(section!).getByText("gpt-image-2")).toBeInTheDocument();
    expect(within(section!).queryByText("glm-5.2")).not.toBeInTheDocument();

    await user.click(within(section!).getByRole("button", { name: /已设售价/ }));
    expect(within(section!).getByText("没有符合当前筛选条件的模型。")).toBeInTheDocument();
    await user.click(within(section!).getByRole("button", { name: /未设售价/ }));
    expect(within(section!).getByText("gpt-image-2")).toBeInTheDocument();

    const allButtons = within(section!).getAllByRole("button", { name: /全部/ });
    await user.click(allButtons[0]);
    await user.click(allButtons[2]);
    await user.type(within(section!).getByRole("textbox", { name: "搜索价格模型" }), "GLM");
    expect(within(section!).getByText("glm-5.2")).toBeInTheDocument();
    expect(within(section!).getByText("输出 Token")).toBeInTheDocument();
    expect(within(section!).queryByText("输出 / 视频 Token")).not.toBeInTheDocument();
    expect(within(section!).queryByText("gpt-image-2")).not.toBeInTheDocument();
    expect(within(section!).getByText("显示 1 / 2 个模型")).toBeInTheDocument();
  });

  it("超级管理员只查看磁盘空间并保存阈值配置", async () => {
    const { calls } = installFetch({ role: "super_admin", monitorPercent: 68.4 });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "磁盘与邮件" }));
    expect(await screen.findByRole("heading", { name: /磁盘空间监控/ })).toBeInTheDocument();
    expect(screen.getByText("68.4%")).toBeInTheDocument();
    expect(screen.getByText("C:\\data")).toBeInTheDocument();
    expect(screen.queryByLabelText("磁盘占用趋势图")).not.toBeInTheDocument();
    expect(screen.queryByText("邮件告警")).not.toBeInTheDocument();
    expect(calls.some((call) => call.path === "/api/internal/admin/system-monitor/history")).toBe(false);

    const warning = screen.getByLabelText("预警阈值");
    await user.clear(warning);
    await user.type(warning, "82");
    await user.type(screen.getByLabelText("磁盘监控配置密码"), "correct-password");
    await user.click(screen.getByRole("button", { name: "保存监控配置" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/internal/admin/system-monitor/settings")).toBe(true));
    const settingsCall = calls.find((call) => call.path === "/api/internal/admin/system-monitor/settings");
    expect(JSON.parse(String(settingsCall?.init?.body))).toMatchObject({ warningPercent: 82, currentPassword: "correct-password" });
    expect(new Headers(settingsCall?.init?.headers).get("x-csrf-token")).toBe("csrf-test");

  });

  it("迁移后的邮件参数可在面板编辑，授权码不回显且保存和测试均需验证密码", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "磁盘与邮件" }));
    await user.click(await screen.findByRole("button", { name: "编辑 alerts@example.test" }));
    expect(screen.getByLabelText("SMTP服务器")).toHaveValue("smtp.example.test");
    expect(screen.getByLabelText("SMTP授权码")).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "取消编辑邮箱" }));
    expect(screen.getByText("原有邮箱已保留，授权码无需重新填写。")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "保存邮件设置" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "移除收件邮箱 ops@example.test" }));
    await user.click(screen.getByRole("button", { name: "移除收件邮箱 owner@example.test" }));
    await user.click(screen.getByLabelText("添加收件邮箱"));
    await user.paste("new@example.test;owner@example.test");
    expect(screen.getByLabelText("启用磁盘邮件通知")).not.toBeChecked();
    await user.click(screen.getByLabelText("启用磁盘邮件通知"));
    await user.type(screen.getByLabelText("邮件配置验证密码"), "correct-password");
    expect(screen.getByRole("button", { name: "发送测试邮件" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "保存邮件设置" }));
    expect(await screen.findByText("邮件设置已保存，后台告警立即使用新配置。")).toBeInTheDocument();
    const saved = calls.find((call) => call.path === "/api/internal/admin/system-monitor/email/settings");
    expect(JSON.parse(String(saved?.init?.body))).toMatchObject({ recipients: ["new@example.test", "owner@example.test"], currentPassword: "correct-password" });
    expect(JSON.parse(String(saved?.init?.body))).not.toHaveProperty("password");
    expect(new Headers(saved?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
    expect(screen.getByLabelText("邮件配置验证密码")).toHaveValue("");
    await user.type(screen.getByLabelText("邮件配置验证密码"), "correct-password");
    await user.click(screen.getByRole("button", { name: "发送测试邮件" }));
    expect(await screen.findByText("测试邮件已发送，请检查收件箱。")).toBeInTheDocument();
    expect(screen.getByLabelText("邮件配置验证密码")).toHaveValue("");
  });

  it("切换项目并展示用量和审计，无 Key 时禁用子额度", async () => {
    installFetch({ apiKeys: [
      { id: "key-a", name: "生产 Key", keyPrefix: "vap_live_a…", projectName: "customer_a", status: "active", createdAt: "2026-08-13 00:00:00" },
    ] });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "额度与用量" }));
    expect(await screen.findByText("额度已启用")).toBeInTheDocument();
    expect(screen.getByText("avatar-assets/customer_a/portrait.png")).toBeInTheDocument();
    expect(screen.getByText("10.0.0.8", { exact: false })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("企业项目"), "customer_b");
    expect(await screen.findByText("当前不限额")).toBeInTheDocument();
    const keyForm = within(screen.getByRole("heading", { name: "API Key 子额度" }).closest("form")!);
    expect(keyForm.getByRole("combobox", { name: "查询 QPM" })).toBeDisabled();
    expect(keyForm.queryByRole("textbox")).not.toBeInTheDocument();
    expect(keyForm.getByRole("button", { name: "保存 Key 子额度" })).toBeDisabled();
  });

  it("切换 Key 时等待新子额度，避免提交上一个 Key 的值", async () => {
    installFetch({ apiKeys: [
      { id: "key-a", name: "Key A", keyPrefix: "vap_live_a…", projectName: "customer_a", status: "active", createdAt: "2026-08-13 00:00:00" },
      { id: "key-b", name: "Key B", keyPrefix: "vap_live_b…", projectName: "customer_a", status: "active", createdAt: "2026-08-13 00:00:00" },
    ] });
    const user = await login();
    const originalFetch = globalThis.fetch;
    let resolveKey!: (value: Response) => void;
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => String(input).includes("apikey/quota?keyId=key-b")
      ? new Promise<Response>((resolve) => { resolveKey = resolve; }) : originalFetch(input, init)));
    await user.click(screen.getByRole("button", { name: "额度与用量" }));
    const form = screen.getByRole("heading", { name: "API Key 子额度" }).closest("form")!;
    await waitFor(() => expect(within(form).getByRole("button", { name: "保存 Key 子额度" })).toBeEnabled());
    await user.selectOptions(within(form).getByLabelText("选择 Key"), "key-b");
    expect(within(form).getByRole("button", { name: "保存 Key 子额度" })).toBeDisabled();
    expect(within(form).getByRole("combobox", { name: "查询 QPM" })).toBeDisabled();
    expect(within(form).queryByRole("textbox", { name: "自定义查询 QPM" })).not.toBeInTheDocument();
    resolveKey(jsonResponse({ quota: { readQpm: 12 } }));
    expect(await within(form).findByRole("textbox", { name: "自定义查询 QPM" })).toHaveValue("12");
    expect(within(form).getByRole("button", { name: "保存 Key 子额度" })).toBeEnabled();
  });

  it("项目额度支持不限额、常用值和自定义，保存时保留精确字节数并发送 CSRF", async () => {
    const { calls } = installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "额度与用量" }));
    await screen.findByText("额度已启用");
    const form = within(screen.getByRole("heading", { name: "项目总额度" }).closest("form")!);
    expect(form.getAllByRole("combobox")).toHaveLength(8);
    expect(form.queryByRole("spinbutton")).not.toBeInTheDocument();
    const readQpm = form.getByRole("combobox", { name: "查询 QPM" });
    expect(readQpm).toHaveValue("100");
    await user.selectOptions(readQpm, "不限额");
    await user.selectOptions(form.getByRole("combobox", { name: "最大写并发" }), "5");
    await user.selectOptions(form.getByRole("combobox", { name: "写入 QPM" }), "custom");
    const writeQpm = form.getByRole("textbox", { name: "自定义写入 QPM" });
    expect(writeQpm).toHaveValue("20");
    await user.clear(writeQpm);
    await user.type(writeQpm, "15");
    await user.selectOptions(form.getByRole("combobox", { name: "每日上传量（GiB）" }), "custom");
    await user.type(form.getByRole("textbox", { name: "自定义每日上传量（GiB）" }), "1.25");
    await user.click(form.getByRole("button", { name: "保存项目额度" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/internal/project/quota" && call.init?.method === "PUT")).toBe(true));
    const call = calls.find((item) => item.path === "/api/internal/project/quota" && item.init?.method === "PUT");
    expect(new Headers(call?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
    expect(JSON.parse(String(call?.init?.body))).toMatchObject({
      projectName: "customer_a", enabled: true, readQpm: null, writeQpm: 15, maxConcurrency: 5,
      dailyUploadBytes: 1.25 * 1024 ** 3, totalStorageBytes: 1024,
    });
  });

  it("Key 子额度拒绝超限和非整数 QPM，切回继承项目和常用值后可保存", async () => {
    const { calls } = installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "额度与用量" }));
    const form = within(screen.getByRole("heading", { name: "API Key 子额度" }).closest("form")!);
    const save = form.getByRole("button", { name: "保存 Key 子额度" });
    await waitFor(() => expect(save).toBeEnabled());
    const read = form.getByRole("combobox", { name: "查询 QPM" });
    const write = form.getByRole("combobox", { name: "写入 QPM" });
    expect(within(read).getByRole("option", { name: /300 次/ })).toBeDisabled();
    await user.selectOptions(read, "custom");
    const customRead = form.getByRole("textbox", { name: "自定义查询 QPM" });
    await user.clear(customRead);
    await user.type(customRead, "101");
    await user.selectOptions(write, "custom");
    const customWrite = form.getByRole("textbox", { name: "自定义写入 QPM" });
    await user.type(customWrite, "1.5");
    expect(customRead).toBeInvalid();
    expect(customWrite).toBeInvalid();
    expect(save).toBeDisabled();
    const updates = () => calls.filter((call) => call.path === "/api/internal/apikey/quota" && call.init?.method === "PUT");
    expect(updates()).toHaveLength(0);

    await user.selectOptions(read, "");
    expect(read).toHaveDisplayValue(/继承项目/);
    await user.selectOptions(write, "10");
    await user.selectOptions(form.getByRole("combobox", { name: "每日上传量（GiB）" }), "5");
    await user.click(save);
    await waitFor(() => expect(updates()).toHaveLength(1));
    expect(JSON.parse(String(updates()[0].init?.body))).toEqual({
      keyId: "key-a", readQpm: null, writeQpm: 10, maxConcurrency: null,
      dailyAssetCreates: null, dailyUploadFiles: null, dailyUploadBytes: 5 * 1024 ** 3,
    });
  });

  it("超级管理员按密钥操作过滤审计，翻页及重置筛选不会混入其他记录", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "安全审计" }));
    await screen.findByText("admin.auth.login");
    const field = screen.getByLabelText("筛选审计范围");
    await user.selectOptions(field, "keys");
    await screen.findByText("轮换 API Key");
    expect(screen.queryByText("admin.auth.login")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "下一页" }));
    await screen.findByText("修改 IP 或到期限制");
    expect(calls.some((call) => call.path.endsWith("keysOnly=true&before=18"))).toBe(true);
    expect(screen.getByRole("button", { name: "下一页" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "上一页" }));
    await screen.findByText("轮换 API Key");
    await user.selectOptions(field, "all");
    await screen.findByText("admin.auth.login");
    expect(screen.queryByRole("button", { name: "下一页" })).not.toBeInTheDocument();
  });

  it("超级管理员再次验证密码后可为普通管理员重置，关闭后不再显示初始密码", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "管理员账号" }));
    await screen.findByText("运营管理员");
    await user.click(screen.getAllByRole("button", { name: "重置密码" })[1]);
    const verify = await screen.findByRole("dialog", { name: "再次确认超级管理员身份" });
    const confirm = within(verify).getByRole("button", { name: "验证并继续" });
    expect(confirm).toBeDisabled();
    await user.type(within(verify).getByLabelText("超级管理员当前密码"), "correct-password");
    await user.click(confirm);
    const delivery = await screen.findByRole("dialog", { name: "复制管理员登录信息" });
    const text = within(delivery).getByLabelText("可转发的管理员登录信息") as HTMLTextAreaElement;
    expect(text.value).toContain("用户名：operator");
    expect(text.value).toContain("一次性初始密码：Reset-Password-456!");
    const requests = calls.filter(({ path }) => path === "/api/internal/admin/users/admin-2/reset-password");
    expect(requests).toHaveLength(1);
    expect(requests[0].init?.method).toBe("POST");
    expect(new Headers(requests[0].init?.headers).has("x-csrf-token")).toBe(true);
    await user.click(within(delivery).getByRole("button", { name: "关闭" }));
    expect(screen.queryByLabelText("可转发的管理员登录信息")).not.toBeInTheDocument();
    expect(JSON.stringify([localStorage, sessionStorage])).not.toContain("Reset-Password-456!");
  });

  it("超级管理员可管理账号和撤销其他会话", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "管理员账号" }));
    expect(await screen.findByText("运营管理员")).toBeInTheDocument();
    expect(screen.getByText("10.0.0.8")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "重置密码" })[0]).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "安全审计" }));
    expect(await screen.findByText("admin.auth.login")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "安全管理" }));
    await user.click(await screen.findByRole("button", { name: "撤销" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/internal/auth/sessions/session-old" && call.init?.method === "DELETE")).toBe(true));
  });

  it("超级管理员使用当前密码和 TOTP 停用工作台账户及个人 Key，提示企业项目 Key 保持原状态", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "管理员账号" }));
    expect(await screen.findByText("customer@example.test")).toBeInTheDocument();
    expect(screen.getByText("2 启用 / 2 个")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "停用账户" }));
    const dialog = screen.getByRole("dialog", { name: "停用客户账户" });
    await user.type(within(dialog).getByLabelText("超级管理员当前密码"), "correct-password");
    expect(within(dialog).getByText(/企业项目的 Key 保持原有状态/)).toBeVisible();
    await user.type(within(dialog).getByLabelText("停用工作台账户的 TOTP 动态验证码"), "654321");
    await user.click(within(dialog).getByRole("button", { name: "验证并停用" }));

    await waitFor(() => expect(calls.some((call) => call.path === "/api/internal/admin/toc/accounts/toc-account-1/disable" && call.init?.method === "PUT")).toBe(true));
    const disableCall = calls.find((call) => call.path.endsWith("/toc-account-1/disable"));
    expect(JSON.parse(String(disableCall?.init?.body))).toEqual({ currentPassword: "correct-password", totpCode: "654321" });
    expect(new Headers(disableCall?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
    expect(await screen.findByRole("button", { name: "已停用" })).toBeDisabled();
    expect(screen.getByText("0 启用 / 2 个")).toBeInTheDocument();
  });

  it("服务器备份校验通过后要求密码、TOTP和确认文字才能恢复", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "备份与恢复" }));
    expect(await screen.findByText("avatar_proxy-20260819-080000-000001.db", { exact: false })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "恢复" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "校验" }));
    expect(await screen.findByText("校验通过")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "恢复" }));
    const dialog = screen.getByRole("dialog", { name: "恢复 SQLite 数据库" });
    await user.type(within(dialog).getByLabelText("超级管理员当前密码"), "correct-password");
    await user.type(within(dialog).getByLabelText("新一组 TOTP 动态验证码"), "654321");
    await user.type(within(dialog).getByLabelText("输入“恢复数据库”确认"), "恢复数据库");
    await user.click(within(dialog).getByRole("button", { name: "确认恢复" }));
    expect(await screen.findByRole("heading", { name: "登录内部控制台" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("数据库恢复成功");
    const restoreCall = calls.find((call) => call.path.endsWith("/restore"));
    expect(JSON.parse(String(restoreCall?.init?.body))).toEqual({ currentPassword: "correct-password", totpCode: "654321", confirmation: "恢复数据库" });
    expect(new Headers(restoreCall?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
  });

  it("备份时间带时区偏移时可正常显示", async () => {
    installFetch({ role: "super_admin", backupCreatedAt: "2026-08-19T08:00:00+00:00" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "备份与恢复" }));
    expect(await screen.findByText("avatar_proxy-20260819-080000-000001.db", { exact: false })).toBeInTheDocument();
    expect(screen.queryByText("时间未知")).not.toBeInTheDocument();
  });

  it("备份时间异常时显示占位文案而不使页面崩溃", async () => {
    installFetch({ role: "super_admin", backupCreatedAt: "not-a-date" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "备份与恢复" }));
    expect(await screen.findByText("时间未知")).toBeInTheDocument();
    expect(screen.getByText("avatar_proxy-20260819-080000-000001.db", { exact: false })).toBeInTheDocument();
  });

  it("创建管理员后可一次复制完整的登录交付文本", async () => {
    installFetch({ role: "super_admin" });
    const user = await login();
    const writeText = vi.spyOn(navigator.clipboard, "writeText");
    await user.click(screen.getByRole("button", { name: "管理员账号" }));
    await user.click(await screen.findByRole("button", { name: "创建管理员" }));
    const createDialog = screen.getByRole("dialog", { name: "创建管理员" });
    await user.type(within(createDialog).getByLabelText("用户名"), "operator.new");
    await user.type(within(createDialog).getByLabelText("显示名称"), "新运营管理员");
    await user.type(within(createDialog).getByLabelText("确认超级管理员密码"), "correct-password");
    await user.click(within(createDialog).getByRole("button", { name: "创建管理员" }));

    const deliveryText = await screen.findByLabelText("可转发的管理员登录信息");
    expect((deliveryText as HTMLTextAreaElement).value).toContain("登录地址：http://localhost:3000");
    expect((deliveryText as HTMLTextAreaElement).value).toContain("用户名：operator.new");
    expect((deliveryText as HTMLTextAreaElement).value).toContain("一次性初始密码：Temp-Password-123!");
    expect((deliveryText as HTMLTextAreaElement).value).toContain("首次登录后系统会要求修改密码");

    await user.click(screen.getByRole("button", { name: "复制完整登录信息" }));
    expect(writeText).toHaveBeenCalledWith((deliveryText as HTMLTextAreaElement).value);
    expect(screen.getByRole("button", { name: "已复制，可直接发送" })).toBeInTheDocument();
  });

  it("超级管理员禁用普通管理员后可以永久删除", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "管理员账号" }));
    const operatorRow = (await screen.findByText("运营管理员")).closest<HTMLElement>(".tableRow")!;
    await user.click(within(operatorRow).getByRole("button", { name: "禁用" }));
    let confirmation = screen.getByRole("dialog", { name: "再次确认超级管理员身份" });
    await user.type(within(confirmation).getByLabelText("超级管理员当前密码"), "correct-password");
    await user.click(within(confirmation).getByRole("button", { name: "验证并继续" }));
    const disabledRow = (await screen.findByText("已禁用")).closest<HTMLElement>(".tableRow")!;
    await user.click(within(disabledRow).getByRole("button", { name: "删除" }));
    confirmation = screen.getByRole("dialog", { name: "再次确认超级管理员身份" });
    await user.type(within(confirmation).getByLabelText("超级管理员当前密码"), "correct-password");
    await user.click(within(confirmation).getByRole("button", { name: "确认永久删除" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/internal/admin/users/admin-2" && call.init?.method === "DELETE")).toBe(true));
    expect(screen.queryByText("运营管理员")).not.toBeInTheDocument();
  });

  it("超级管理员菜单独立展示且只按当前目录加载数据", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    const nav = screen.getByRole("navigation", { name: "控制台导航" });
    const labels = ["安全管理", "管理员账号", "账号密码", "第三方登录", "短信设置", "邮箱注册", "客户开通中心", "火山项目凭证", "供应商渠道", "全局模型价目", "磁盘与邮件", "备份与恢复", "安全审计"];
    expect(within(nav).getAllByRole("button").map((button) => button.textContent)).toEqual(labels);
    expect(calls.some((call) => call.path.includes("/key-risks"))).toBe(false);
    await screen.findByText("超级管理员账号已登录");
    expect(screen.queryByRole("heading", { name: "供应商渠道" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "管理员账号" })).not.toBeInTheDocument();
    expect(calls.some((call) => /provider\/|backups|system-monitor|admin\/users|admin\/audits/.test(call.path))).toBe(false);

    const pages = [
      { label: "管理员账号", heading: "管理员账号管理", path: "/api/internal/admin/users" },
      { label: "客户开通中心", heading: "客户开通单", path: "/api/internal/onboarding" },
      { label: "火山项目凭证", heading: "火山项目凭证管理", path: "/api/internal/volcengine/credentials" },
      { label: "供应商渠道", heading: "供应商渠道管理", path: "/api/internal/provider/channels" },
      { label: "全局模型价目", heading: "全局模型价格管理", path: "/api/internal/billing/rates" },
      { label: "磁盘与邮件", heading: "磁盘监控与邮件通知", path: "/api/internal/admin/system-monitor/status" },
      { label: "备份与恢复", heading: "数据备份与恢复", path: "/api/internal/admin/backups/status" },
      { label: "安全审计", heading: "管理员安全审计记录", path: "/api/internal/admin/audits" },
    ];
    for (const page of pages) {
      const before = calls.length;
      await user.click(within(nav).getByRole("button", { name: page.label }));
      expect(await screen.findByRole("heading", { name: page.heading })).toBeInTheDocument();
      expect(within(nav).getByRole("button", { name: page.label })).toHaveAttribute("aria-current", "page");
      expect(within(nav).getByRole("button", { name: "安全管理" })).not.toHaveAttribute("aria-current");
      await waitFor(() => expect(calls.slice(before).some((call) => call.path.startsWith(page.path))).toBe(true));
      const otherSections = pages.filter((other) => other.label !== page.label);
      expect(calls.slice(before).some((call) => otherSections.some((other) => call.path.startsWith(other.path)))).toBe(false);
    }
    expect(calls.some((call) => call.init?.method && call.init.method !== "GET" && !call.path.endsWith("/login"))).toBe(false);
  });

  it("离开监控目录清除未保存的密码和草稿，返回后重新读取保存配置", async () => {
    installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "磁盘与邮件" }));
    await screen.findByText("68.4%");
    await user.type(screen.getByLabelText("磁盘监控配置密码"), "temporary-password");
    await user.clear(screen.getByLabelText("预警阈值"));
    await user.type(screen.getByLabelText("预警阈值"), "85");
    await user.click(screen.getByRole("button", { name: "管理员账号" }));
    expect(screen.queryByLabelText("磁盘监控配置密码")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "磁盘与邮件" }));
    await screen.findByText("68.4%");
    expect(screen.getByLabelText("磁盘监控配置密码")).toHaveValue("");
    expect(screen.getByLabelText("预警阈值")).toHaveValue(80);
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("独立目录加载失败可重试且不影响其他目录", async () => {
    installFetch({ role: "super_admin" });
    const originalFetch = globalThis.fetch;
    let failMonitor = true;
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes("/system-monitor/status") && failMonitor) {
        return Promise.resolve(jsonResponse({ error: { message: "磁盘探测暂不可用", code: "monitor_unavailable" } }, 503));
      }
      return originalFetch(input, init);
    }));
    const user = await login();
    await user.click(screen.getByRole("button", { name: "磁盘与邮件" }));
    expect(await screen.findByText("磁盘探测暂不可用")).toHaveAttribute("role", "alert");
    failMonitor = false;
    await user.click(screen.getByRole("button", { name: "刷新当前管理页面" }));
    await screen.findByText("68.4%");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "管理员账号" }));
    expect(await screen.findByText("运营管理员")).toBeInTheDocument();
    expect(screen.queryByText("68.4%")).not.toBeInTheDocument();
  });

  it("普通管理员看不到账号管理入口", async () => {
    const { calls } = installFetch({ role: "admin" });
    await login();
    expect(screen.queryByRole("button", { name: "安全管理" })).not.toBeInTheDocument();
    for (const label of ["管理员账号", "供应商渠道", "全局模型价目", "磁盘与邮件", "备份与恢复", "安全审计"]) {
      expect(screen.queryByRole("button", { name: label })).not.toBeInTheDocument();
    }
    expect(screen.getByRole("button", { name: "项目" })).toBeInTheDocument();
    expect(calls.some((call) => call.path === "/api/internal/admin/users")).toBe(false);
  });

  it("会话过期后立即回到登录页", async () => {
    installFetch({ expireOnPath: "/api/internal/project/quota" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "额度与用量" }));
    const heading = await screen.findByRole("heading", { name: "项目总额度" });
    await user.click(within(heading.closest("form")!).getByRole("button", { name: "保存项目额度" }));
    expect(await screen.findByRole("heading", { name: "登录内部控制台" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("会话已过期");
  });

  it("视频用户标识按项目确认切换，并使用 CSRF", async () => {
    const { calls } = installFetch();
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    const path = "/api/internal/project/ark-video-safety";
    const open = () => user.click(screen.getByRole("button", { name: /设置 客户 A 的视频用户标识/ }));
    await open();
    expect(screen.getByRole("dialog", { name: "国内方舟视频用户标识" })).toHaveTextContent("所有业务 Key");
    expect(screen.getByRole("dialog", { name: "国内方舟视频用户标识" })).toHaveTextContent("分别登记客户编号");
    expect(screen.getByRole("dialog", { name: "国内方舟视频用户标识" })).toHaveTextContent("传入有效脱敏 ID 时优先按用户识别");
    await user.click(screen.getByRole("button", { name: "取消" }));
    expect(calls.some((item) => item.path === path)).toBe(false);
    await open();
    await user.click(screen.getByRole("button", { name: "改为必填" }));
    expect(await screen.findByRole("button", { name: /客户 A 的视频用户标识，当前必填/ })).toBeEnabled();
    expect(screen.getByRole("button", { name: /客户 B 的视频用户标识，当前自动补齐/ })).toBeEnabled();
    await open();
    await user.click(screen.getByRole("button", { name: "改为自动补齐" }));
    const changes = calls.filter((item) => item.path === path);
    expect(changes.map(({ init }) => JSON.parse(String(init?.body)))).toEqual([
      { projectName: "customer_a", required: true }, { projectName: "customer_a", required: false },
    ]);
    expect(changes.every(({ init }) => new Headers(init?.headers).get("x-csrf-token") === "csrf-test")).toBe(true);
  });

  it("切换视频用户标识时会话失效不会重放写入", async () => {
    const path = "/api/internal/project/ark-video-safety";
    const { calls } = installFetch({ expireOnPath: path });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    await user.click(screen.getByRole("button", { name: /设置 客户 A 的视频用户标识/ }));
    await user.click(screen.getByRole("button", { name: "改为必填" }));
    expect(await screen.findByRole("heading", { name: "登录内部控制台" })).toBeInTheDocument();
    expect(calls.filter((item) => item.path === path)).toHaveLength(1);
  });

  it("项目存在 API Key 时禁止确认删除", async () => {
    const { calls } = installFetch({ projects: [{ name: "customer_a", displayName: "客户 A", description: "", keyCount: 1, activeKeyCount: 0, activeAssetCount: 0 }], apiKeys: [{ id: "key-a", name: "停用 Key", keyPrefix: "vap_live_a…", projectName: "customer_a", status: "disabled", createdAt: "2026-08-13 00:00:00" }] });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    await user.click(screen.getByRole("button", { name: "删除项目 客户 A" }));
    expect(screen.getByText("该项目仍关联 1 个 API Key，因此不能删除。", { exact: false })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "确认删除" })).toBeDisabled();
    expect(calls.some((call) => call.path === "/api/internal/project/delete")).toBe(false);
  });

  it("独立凭证按主账号区分同名项目，创建只提交服务器引用", async () => {
    const original = { id: "a".repeat(32), revision: 2, accountSuffix: "1001", projectName: "shared", userName: "studio" };
    const other = { ...original, id: "b".repeat(32), accountSuffix: "2002" };
    const { calls } = installFetch({ projectSources: [original, other, { ...other, id: "c".repeat(32), accountSuffix: "3003", checkError: "素材权限不足" }] });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    await user.click(screen.getByRole("button", { name: "新建项目" }));
    expect(screen.queryByLabelText("火山 ProjectName")).not.toBeInTheDocument();
    const create = await screen.findByRole("button", { name: "校验并创建项目" });
    expect(create).toBeDisabled();
    await user.click(screen.getByRole("radio", { name: /3003/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("素材权限不足");
    expect(create).toBeDisabled();
    await user.click(screen.getByRole("radio", { name: /2002/ }));
    await user.click(create);
    const request = calls.find((c) => c.path === "/api/internal/project/create")!;
    expect(JSON.parse(String(request.init?.body))).toEqual({ credentialId: other.id, revision: 2, displayName: "", description: "" });
    expect(new Headers(request.init?.headers).get("x-csrf-token")).toBe("csrf-test");
  });

  it("专属模式空列表不允许回退输入项目名，刷新后可筛选并选择用户", async () => {
    const data: MockData = { projectSources: [] };
    const { calls } = installFetch(data);
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    await user.click(screen.getByRole("button", { name: "新建项目" }));
    const dialog = within(await screen.findByRole("dialog", { name: "新建项目" }));
    expect(await dialog.findByText(/没有可绑定的专属凭证/)).toBeVisible();
    expect(dialog.queryByLabelText("火山 ProjectName")).not.toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "校验并创建项目" })).toBeDisabled();
    data.projectSources = Array.from({ length: 6 }, (_, index) => ({
      id: String(index).repeat(32), revision: 2, accountSuffix: "100" + index, projectName: "shared", userName: "studio" + index,
    }));
    await user.click(dialog.getByRole("button", { name: "刷新项目列表" }));
    const search = await dialog.findByLabelText("筛选火山项目");
    await user.type(search, "studio2");
    await user.click(dialog.getByRole("radio", { name: /1002/ }));
    expect(dialog.getByRole("button", { name: "校验并创建项目" })).toBeEnabled();
    await user.type(search, "x");
    expect(dialog.getByText(/没有匹配的项目/)).toBeVisible();
    expect(dialog.getByRole("button", { name: "校验并创建项目" })).toBeDisabled();
    expect(calls.filter((call) => call.path === "/api/internal/project/create")).toHaveLength(0);
  });

  it("只显示与旧项目同名的凭证，迁移需当前密码", async () => {
    const source = { id: "a".repeat(32), revision: 4, projectName: "customer_a", userName: "source_a", accountSuffix: "7102" };
    const { calls } = installFetch({ projectSources: [source, { ...source, id: "b".repeat(32), projectName: "customer_b" }] });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    await user.click(await screen.findByRole("button", { name: /为 customer_a 绑定专属凭证/ }));
    await user.click(await screen.findByRole("radio"));
    const save = screen.getByRole("button", { name: "校验并绑定" });
    expect(save).toBeDisabled();
    await user.type(screen.getByLabelText("当前管理员密码"), "mock");
    await user.click(save);
    const sent = JSON.parse(String(calls.find((c) => c.path === "/api/internal/project/migrate")?.init?.body));
    expect(sent).toMatchObject({ credentialId: source.id, revision: 4, name: "customer_a" });
  });

  it("超级管理员只能确认服务器已登记的版本，需密码和动态码", async () => {
    const row = { id: "d".repeat(32), revision: 3, version: 1, enabled: true, pending: true, projectName: "drama", userName: "user", accountSuffix: "9125" };
    const { calls } = installFetch({ role: "super_admin", volcCredentials: [row] });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "火山项目凭证" }));
    await user.click(await screen.findByText("如何登记或轮换凭证"));
    expect(screen.getByText(/访问控制 → 用户管理 → 用户/)).toBeVisible();
    expect(screen.getByText("python3 deploy/volcengine/station.py project-key")).toBeVisible();
    await user.click(await screen.findByRole("button", { name: "确认轮换" }));
    const dialog = within(screen.getByRole("dialog", { name: "确认轮换" }));
    expect(dialog.queryByLabelText(/Access Key|Secret Key|AK\/SK/)).not.toBeInTheDocument();
    await user.type(dialog.getByLabelText("超级管理员当前密码"), "mock");
    await user.type(dialog.getByLabelText("TOTP 动态验证码"), "123456");
    await user.click(dialog.getByRole("button", { name: "确认轮换" }));
    await screen.findByText(/确认轮换成功/);
    const sent = calls.find((c) => c.path.endsWith(row.id + "/activate"));
    expect(new Headers(sent?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
    expect(Object.keys(JSON.parse(String(sent?.init?.body))).sort()).toEqual(["currentPassword", "revision", "totpCode"]);
  });

  it("新建项目时展示火山校验错误", async () => {
    const { calls } = installFetch({ projectCreateError: "火山引擎中不存在该 ProjectName，请先在火山控制台创建项目" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目" }));
    await user.click(screen.getByRole("button", { name: "新建项目" }));
    await user.type(screen.getByLabelText("火山 ProjectName"), "missing-project");
    await user.click(screen.getByRole("button", { name: "创建项目" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("火山引擎中不存在该 ProjectName");
    expect(new Headers(calls.find((call) => call.path === "/api/internal/project/create")?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
  });

  it("普通管理员可以配置项目级模型权限", async () => {
    const { calls } = installFetch({ role: "admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目模型" }));
    expect(await screen.findByRole("heading", { name: "项目模型绑定" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "API Key 模型权限" })).not.toBeInTheDocument();
    expect(screen.getByText("项目级")).toBeInTheDocument();
    expect(screen.queryByLabelText(/真实模型ID/)).not.toBeInTheDocument();
    expect(screen.getAllByText("glm-5.2").length).toBeGreaterThan(0);
    expect(await screen.findByText("10 / 20 tokens")).toBeInTheDocument();

    const catalogSection = screen.getByRole("heading", { name: "项目模型绑定" }).closest("section");
    expect(catalogSection).not.toBeNull();
    expect(within(catalogSection!).queryByText("全局价格")).not.toBeInTheDocument();
    await user.click(within(catalogSection!).getByRole("button", { name: "OpenAI" }));
    expect(within(catalogSection!).getAllByText("gpt-image-2").length).toBeGreaterThan(0);
    await user.clear(within(catalogSection!).getByRole("textbox", { name: "搜索项目模型" }));
    await user.type(within(catalogSection!).getByRole("textbox", { name: "搜索项目模型" }), "GLM");
    expect(within(catalogSection!).getByText("没有符合当前筛选条件的模型。")).toBeInTheDocument();
    await user.click(within(catalogSection!).getAllByRole("button", { name: "全部" })[0]);
    expect(within(catalogSection!).getAllByText("glm-5.2").length).toBeGreaterThan(0);

    const glmSwitch = within(catalogSection!).getByRole("checkbox", { name: "启用GLM 5.2" });
    await user.click(glmSwitch);
    await waitFor(() => expect(calls.some((call) => call.path === "/api/internal/project/customer_a/models/glm-5.2/channels" && call.init?.method === "PUT")).toBe(true));
    const modelCall = calls.find((call) => call.path === "/api/internal/project/customer_a/models/glm-5.2/channels" && call.init?.method === "PUT");
    expect(new Headers(modelCall?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
    expect(JSON.parse(String(modelCall?.init?.body))).toEqual({version:1,enabled:false,channels:[{channelId:"channel-ark",weight:1}]});
  });

  it("普通管理员通过独立只读页面查看完整模型价格", async () => {
    installFetch({ role: "admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "模型价格" }));

    const heading = await screen.findByRole("heading", { name: "模型价格表" });
    const page = heading.closest<HTMLElement>("div.modelPricePage");
    expect(page).not.toBeNull();
    expect(within(page!).getByText("glm-5.2")).toBeInTheDocument();
    expect(within(page!).getByText("输入 Token")).toBeInTheDocument();
    expect(within(page!).getByText("输出 Token")).toBeInTheDocument();
    expect(within(page!).getByText("¥8.00")).toBeInTheDocument();
    expect(within(page!).getByText("¥28.00")).toBeInTheDocument();
    expect(within(page!).getAllByText("每百万 Token", { selector: "small" })).toHaveLength(2);
    expect(within(page!).getByText("只读")).toBeInTheDocument();
    expect(within(page!).queryByRole("button", { name: /保存/ })).not.toBeInTheDocument();
    expect(within(page!).queryByLabelText("超级管理员密码")).not.toBeInTheDocument();
  });

  it("GPT模型只展示一行并允许选择ModelTop渠道", async () => {
    installFetch({ modeltop: true });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "项目模型" }));
    await screen.findByRole("heading", { name: "项目模型绑定" });
    await user.click(screen.getByRole("button", { name: "配置GPT Image 2渠道" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByLabelText("添加客户A ModelTop")).toBeInTheDocument();
    expect(within(dialog).queryByLabelText("添加客户A MaxModel")).not.toBeInTheDocument();
    expect(document.querySelectorAll('[data-model="gpt-image-2"]')).toHaveLength(1);
  });

  it.each(["byteplus_modelark", "modeltop"])("超级管理员创建%s渠道时使用独立Key且无需重复填写项目", async (provider) => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "供应商渠道" }));
    await screen.findByRole("heading", { name: "供应商渠道", level: 3 });
    await user.click(screen.getByRole("button", { name: /客户 A/ }));
    await user.click(screen.getByRole("button", { name: "创建渠道" }));
    const dialog = screen.getByRole("dialog", { name: "创建供应商渠道" });
    await user.selectOptions(within(dialog).getByLabelText("供应商"), provider);
    if (provider === "byteplus_modelark") {
      expect(within(dialog).getByText(/使用 BytePlus ModelArk 亚太区域/)).toBeInTheDocument();
      expect(within(dialog).getByRole("link", { name: "获取 API Key" })).toHaveAttribute("href", "https://ai.byteplus.com/ark/region:ap-southeast-1/apikey");
    } else {
      expect(within(dialog).getByText(/使用 ModelTop 平台创建/)).toBeInTheDocument();
      expect(within(dialog).getByRole("link", { name: "接口文档" })).toHaveAttribute("href", "https://modeltop.ai/docs/");
    }
    expect(within(dialog).queryByLabelText(/ProjectName|Base URL|海外项目名/)).not.toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("渠道名称"), "海外 Seedance");
    await user.type(within(dialog).getByLabelText(/^供应商 API Key/), "byteplus-test-secret");
    await user.type(within(dialog).getByLabelText("超级管理员当前密码"), "correct-password");
    await user.type(within(dialog).getByLabelText("TOTP 动态验证码"), "123456");
    await user.click(within(dialog).getByRole("button", { name: "加密保存渠道" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/internal/provider/channels" && call.init?.method === "POST")).toBe(true));
    const createCall = calls.find((call) => call.path === "/api/internal/provider/channels" && call.init?.method === "POST");
    expect(new Headers(createCall?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
    expect(JSON.parse(String(createCall?.init?.body))).toMatchObject({ provider, config: {}, secret: "byteplus-test-secret" });
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it.each([false, true])("CSRF过期只读同步且不自动重放，身份变化=%s", async (identityChanged) => {
    const { calls } = installFetch({ role: "super_admin", channelCreateCsrfOnce: true, channelCreateIdentityChange: identityChanged });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "供应商渠道" }));
    await screen.findByRole("heading", { name: "供应商渠道", level: 3 });
    await user.click(screen.getByRole("button", { name: /客户 A/ }));
    await user.click(screen.getByRole("button", { name: "创建渠道" }));
    const dialog = screen.getByRole("dialog", { name: "创建供应商渠道" });
    await user.type(within(dialog).getByLabelText("渠道名称"), "ModelTop渠道");
    await user.selectOptions(within(dialog).getByLabelText("供应商"), "modeltop");
    await user.type(within(dialog).getByLabelText(/^供应商 API Key/), "modeltop-test-secret");
    await user.type(within(dialog).getByLabelText("超级管理员当前密码"), "correct-password");
    await user.type(within(dialog).getByLabelText("TOTP 动态验证码"), "123456");
    await user.click(within(dialog).getByRole("button", { name: "加密保存渠道" }));
    const writes = () => calls.filter((call) => call.path === "/api/internal/provider/channels" && call.init?.method === "POST");
    if (identityChanged) {
      await screen.findByText("安全校验已失效或登录身份已变化，请重新登录后再操作");
      expect(screen.queryByRole("dialog", { name: "创建供应商渠道" })).not.toBeInTheDocument();
      expect(screen.getByLabelText("密码")).toHaveValue("");
    } else {
      expect(await within(dialog).findByRole("alert")).toHaveTextContent("安全校验已更新");
      expect(within(dialog).getByRole("alert")).toHaveTextContent("req_csrf_create");
      expect(writes()).toHaveLength(1);
      expect(within(dialog).getByLabelText("TOTP 动态验证码")).toHaveValue("");
      await user.type(within(dialog).getByLabelText("TOTP 动态验证码"), "654321");
      await user.click(within(dialog).getByRole("button", { name: "加密保存渠道" }));
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
      expect(writes()).toHaveLength(2);
      expect(new Headers(writes()[1].init?.headers).get("x-csrf-token")).toBe("csrf-updated");
    }
    expect(writes()).toHaveLength(identityChanged ? 1 : 2);
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("超级管理员录入供应商凭证时必须再次输入密码和TOTP", async () => {
    const { calls } = installFetch({ role: "super_admin" });
    const user = await login();
    await user.click(screen.getByRole("button", { name: "供应商渠道" }));
    expect(await screen.findByRole("heading", { name: "供应商渠道", level: 3 })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /客户 A/ }));
    expect(screen.getByText("ark****1234")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "改名" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "修改“客户A方舟”名称" }));
    const renameDialog = screen.getByRole("dialog", { name: "修改渠道名称" });
    const renameInput = within(renameDialog).getByLabelText("新渠道名称");
    await user.clear(renameInput);
    await user.type(renameInput, "客户A方舟生产渠道");
    await user.click(within(renameDialog).getByRole("button", { name: "保存名称" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/internal/provider/channels/channel-ark/name" && call.init?.method === "PUT")).toBe(true));
    const renameCall = calls.find((call) => call.path === "/api/internal/provider/channels/channel-ark/name");
    expect(JSON.parse(String(renameCall?.init?.body))).toEqual({ name: "客户A方舟生产渠道" });
    expect(await screen.findByText("客户A方舟生产渠道")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "创建渠道" }));
    const dialog = screen.getByRole("dialog", { name: "创建供应商渠道" });
    expect(within(dialog).queryByLabelText(/火山 ProjectName/)).not.toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText("供应商"), "modeltop");
    await user.type(within(dialog).getByLabelText("渠道名称"), "ModelTop 图片渠道");
    await user.type(within(dialog).getByLabelText(/^供应商 API Key/), "provider-secret-value");
    await user.type(within(dialog).getByLabelText("超级管理员当前密码"), "correct-password");
    await user.type(within(dialog).getByLabelText("TOTP 动态验证码"), "123456");
    await user.click(within(dialog).getByRole("button", { name: "加密保存渠道" }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/internal/provider/channels" && call.init?.method === "POST")).toBe(true));
    const createCall = calls.find((call) => call.path === "/api/internal/provider/channels" && call.init?.method === "POST");
    expect(new Headers(createCall?.init?.headers).get("x-csrf-token")).toBe("csrf-test");
    expect(JSON.parse(String(createCall?.init?.body))).toMatchObject({ provider: "modeltop", config: {}, secret: "provider-secret-value", currentPassword: "correct-password", totpCode: "123456" });
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });
});

describe("ToC 额度管理", () => {
  it("普通管理员可通过再认证发放额度，并在成功后清除密码", async () => {
    const user = userEvent.setup();
    const calls: Array<{ path: string; init?: RequestInit }> = [];
    const adminApi = vi.fn(async (path: string, init?: RequestInit): Promise<Record<string, unknown>> => {
      calls.push({ path, init });
      if (path === "/api/internal/billing/toc/accounts") {
        return {
          accounts: [{
            accountId: "toc-account-1",
            email: "customer@example.test",
            status: "active",
            createdAt: "2026-12-01T00:00:00Z",
            availableMicros: "0",
            availableYuan: "0.000000",
            reservedMicros: "0",
            reservedYuan: "0.000000",
            keyCount: 2,
            activeKeyCount: 2,
          }],
        };
      }
      if (path.endsWith("/ledger")) return { entries: [] };
      if (path.endsWith("/wallet/reviews")) return { reviews: [] };
      if (path.endsWith("/wallet/grants")) {
        return { entry: { id: "grant-1" }, wallet: { availableYuan: "10.000000" } };
      }
      throw new Error(`未模拟接口 ${path}`);
    });

    render(<TocWalletAdmin adminApi={adminApi} />);
    expect(await screen.findAllByText("customer@example.test")).toHaveLength(2);
    const grantForm = screen.getByRole("heading", { name: "发放免费额度" }).closest("form");
    expect(grantForm).not.toBeNull();
    const grantFields = within(grantForm as HTMLFormElement);
    await user.type(grantFields.getByLabelText("发放金额（元）"), "10");
    await user.type(grantFields.getByLabelText("发放原因"), "新用户体验额度");
    await user.type(grantFields.getByLabelText("当前管理员密码"), "correct-password");
    await user.click(grantFields.getByRole("button", { name: "发放额度" }));

    expect(await screen.findByRole("status")).toHaveTextContent("额度已发放，可用余额 ¥10.000000");
    const grantCall = calls.find((call) => call.path.endsWith("/wallet/grants"));
    expect(grantCall?.path).toBe("/api/internal/billing/toc/accounts/toc-account-1/wallet/grants");
    expect(JSON.parse(String(grantCall?.init?.body))).toMatchObject({
      amountYuan: "10",
      reason: "新用户体验额度",
      currentPassword: "correct-password",
    });
    expect(grantFields.getByLabelText("当前管理员密码")).toHaveValue("");
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("展示真实用量并要求管理员密码确认结算", async () => {
    const user = userEvent.setup();
    const calls: Array<{ path: string; init?: RequestInit }> = [];
    let settled = false;
    const adminApi = vi.fn(async (path: string, init?: RequestInit): Promise<Record<string, unknown>> => {
      calls.push({ path, init });
      if (path === "/api/internal/billing/toc/accounts") {
        return { accounts: [{
          accountId: "toc-review-account", email: "review@example.test", status: "active",
          createdAt: "2026-12-01T00:00:00Z", availableMicros: settled ? "500" : "0",
          availableYuan: settled ? "0.000500" : "0.000000", reservedMicros: settled ? "0" : "100",
          reservedYuan: settled ? "0.000000" : "0.000100", reviewRequired: !settled,
          reviewReason: "model_usage_exceeded_reserved_maximum", keyCount: 1, activeKeyCount: 1,
        }] };
      }
      if (path.endsWith("/ledger")) return { entries: [] };
      if (path.endsWith("/wallet/reviews")) return { reviews: settled ? [] : [{
        reservationId: "reservation-review-ui", usageId: "usage-review-ui", model: "glm-5.2",
        operation: "chat", reviewReason: "actual_charge_exceeds_reservation", usageStatus: "succeeded",
        reservedYuan: "0.000100", actualYuan: "0.000600", additionalChargeYuan: "0.000500",
        availableYuan: "0.000000", settlementSupported: true,
        usage: { inputTokens: 100, outputTokens: 50 }, createdAt: "2026-12-01T00:00:00Z",
      }] };
      if (path.endsWith("/settle")) {
        settled = true;
        return { review: {
          status: "settled", actualYuan: "0.000600", wallet: { availableYuan: "0.000500" },
          reviewRequired: false,
        } };
      }
      throw new Error(`未模拟接口 ${path}`);
    });

    render(<TocWalletAdmin adminApi={adminApi} />);
    await user.click(await screen.findByRole("button", { name: "核对并结算" }));
    const dialog = screen.getByRole("dialog", { name: "核对并结算真实用量" });
    expect(dialog).toHaveTextContent("输入 100 Token / 输出 50 Token");
    expect(dialog).toHaveTextContent("系统核算真实费用 ¥0.000600");
    await user.type(within(dialog).getByLabelText("当前管理员密码"), "correct-password");
    await user.click(within(dialog).getByRole("button", { name: "确认真实用量并结算" }));

    expect(await screen.findByRole("status")).toHaveTextContent("真实用量已结算 ¥0.000600；账户已解除冻结，可用余额 ¥0.000500");
    const settleCall = calls.find((call) => call.path.endsWith("/settle"));
    expect(settleCall?.path).toBe("/api/internal/billing/toc/accounts/toc-review-account/wallet/reviews/reservation-review-ui/settle");
    expect(JSON.parse(String(settleCall?.init?.body))).toMatchObject({
      reason: "已核对系统记录的真实用量，按请求价目快照结算",
      currentPassword: "correct-password",
    });
    expect(within(dialog).queryByLabelText("当前管理员密码")).not.toBeInTheDocument();
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });
});
