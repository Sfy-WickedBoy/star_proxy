import { lazy, Suspense, useEffect, useRef, useState } from "react";

import {
  type CustomerAccount,
  type TocModel,
  accountName,
  clearCustomerSessionState,
  customerApi,
  setCustomerCsrfToken,
} from "./api";
import type { AuthView, CustomerSession } from "./auth-page";
import { DeveloperDocsPage } from "./developer-docs-page";
import { LandingPage } from "./landing-page";
import { GuestCatalog } from "./guest-catalog";
import { catalogSearch } from "./catalog-filters";
import { ModelDetailPage } from "./model-detail-page";
import { useCustomerData } from "./use-customer-data";
import { detailId, useWorkspaceNavigation, type WorkspaceView } from "./workspace-navigation";
import { MarketplacePage } from "./marketplace-page";
import { Brand } from "./portal-brand";
import { BarChart3, BarChart3Filled, Code2, Code2Filled, KeyRound, KeyRoundFilled, LoaderCircle, Menu, ShieldCheck, ShieldCheckFilled, Sparkles, SparklesFilled, Wallet, X, type MingCuteIcon } from "./icons";
import { friendlyError } from "./portal-utils";
import { completeWechat } from "./wechat-login";
import { KeysPage, QuickstartPage, SecurityPage } from "./workspace-pages";
import { UsagePage, type UsageFilters, type WalletResponse } from "./usage-page";

type PortalRoute =
  | { kind: "home" | "docs" | "guest" | "app" | "wechat" | "verify-email" | "reset-password" | "not-found" }
  | { kind: "model-detail"; modelId: string };

const AuthPanel = lazy(async () => {
  const module = await import("./auth-page");
  return { default: module.AuthPanel };
});
const EnterpriseWorkspace = lazy(() => import("./enterprise-workspace"));

function resolvePortalRoute(pathname: string): PortalRoute {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  if (path === "/workspace" || path === "/") return { kind: "home" };
  if (path === "/workspace/docs") return { kind: "docs" };
  if (path === "/workspace/models" || detailId(path, true)) return { kind: "guest" };
  if (path === "/workspace/app") return { kind: "app" };
  if (path === "/workspace/wechat") return { kind: "wechat" };
  if (path === "/workspace/verify-email") return { kind: "verify-email" };
  if (path === "/workspace/reset-password") return { kind: "reset-password" };
  const modelId = detailId(path);
  if (modelId) return { kind: "model-detail", modelId };
  return { kind: "not-found" };
}

function Sidebar({ active, onChange, mobileNav }: { active: WorkspaceView; onChange: (view: WorkspaceView) => void; mobileNav: boolean }) {
  const nav: Array<{ key: WorkspaceView; label: string; icon: MingCuteIcon; activeIcon: MingCuteIcon }> = [
    { key: "marketplace", label: "模型广场", icon: Sparkles, activeIcon: SparklesFilled },
    { key: "keys", label: "API Keys", icon: KeyRound, activeIcon: KeyRoundFilled },
    { key: "usage", label: "额度与用量", icon: BarChart3, activeIcon: BarChart3Filled },
    { key: "quickstart", label: "快速接入", icon: Code2, activeIcon: Code2Filled },
    { key: "security", label: "账号安全", icon: ShieldCheck, activeIcon: ShieldCheckFilled },
  ];
  return (
      <nav id="workspace-nav" className={`workspaceNav ${mobileNav ? "mobileOpen" : ""}`} aria-label="工作台导航">
        {nav.map((item) => {
          const Icon = active === item.key ? item.activeIcon : item.icon;
          return <button key={item.key} className={`navItem ${active === item.key ? "active" : ""}`} aria-current={active === item.key ? "page" : undefined} onClick={() => onChange(item.key)}><Icon size={18} strokeWidth={2.1} /><span>{item.label}</span></button>;
        })}
      </nav>
  );
}

function AppHeader({
  account,
  availableYuan,
  loadingBalance,
  onCreateKey,
  onShowWallet,
  onShowSecurity,
}: {
  account: CustomerAccount;
  availableYuan: string | null;
  loadingBalance: boolean;
  onCreateKey: () => void;
  onShowWallet: () => void;
  onShowSecurity: () => void;
}) {
  return (
      <div className="headerActions">
        <button className="balancePill" onClick={onShowWallet}>
          <Wallet size={16} /><span>可用额度</span><strong>{availableYuan ? `¥${availableYuan}` : loadingBalance ? "读取中" : "查看"}</strong>
        </button>
        <button className="button primary createKeyTop" aria-label="＋ 新建 API Key" onClick={onCreateKey}><span>＋</span><span className="createKeyLabel">新建 API Key</span></button>
        <button className="avatarButton" aria-label={`账户 ${accountName(account)}`} title={accountName(account)} onClick={onShowSecurity}>
          {account.username || account.email ? accountName(account).slice(0, 1).toUpperCase() : <ShieldCheck size={20} />}
        </button>
      </div>
  );
}

function App() {
  const [initialRoute] = useState(() => ({
    path: window.location.pathname,
    route: resolvePortalRoute(window.location.pathname),
    token: new URLSearchParams(window.location.search).get("token") ?? "",
  }));
  const [authView, setAuthView] = useState<AuthView>(() => {
    if (initialRoute.route.kind === "reset-password") return "reset";
    if (initialRoute.route.kind === "verify-email") return "login";
    if (initialRoute.route.kind === "app" || initialRoute.route.kind === "model-detail" || initialRoute.route.kind === "wechat") return "checking";
    return "login";
  });
  const [resetToken, setResetToken] = useState(initialRoute.token);
  const [account, setAccount] = useState<CustomerAccount | null>(null);
  const [personal, setPersonal] = useState(() => initialRoute.route.kind === "model-detail"
    || ["keys", "usage", "quickstart", "security"].includes(new URLSearchParams(window.location.search).get("view") ?? ""));
  const [wechatWarning, setWechatWarning] = useState(false);
  const [authNotice, setAuthNotice] = useState(() => initialRoute.path.endsWith("/verify-email") && !initialRoute.token
    ? "验证链接无效或已过期，请重新申请验证邮件。"
    : "");
  useEffect(() => {
    let current = true;
    const route = initialRoute.route;
    const token = initialRoute.token;
    if (route.kind === "wechat") {
      void Promise.resolve().then(() => current ? completeWechat() : undefined).then((data) => {
        if (!current || !data) return;
        setCustomerCsrfToken(data.session.csrfToken);
        setAccount(data.session.account);
        setAuthNotice(data.bindingError ?? "");
        setAuthView("authenticated");
      }).catch((error: unknown) => {
        if (!current) return;
        clearCustomerSessionState();
        setWechatWarning(true);
        setAuthNotice(friendlyError(error, "微信授权未完成，请重新发起。"));
        setAuthView("login");
      });
      return () => { current = false; };
    }
    if (route.kind === "verify-email") {
      window.history.replaceState(null, "", "/workspace/app/");
      if (!token) {
        return () => { current = false; };
      }
      void Promise.resolve().then(() => current
        ? customerApi<CustomerSession>("/api/customer/auth/verify-email", {
          method: "POST", body: JSON.stringify({ token }),
        })
        : undefined).then((data) => {
        if (!current || !data) return;
        setCustomerCsrfToken(data.csrfToken);
        setAccount(data.account);
        setAuthNotice("");
        setAuthView("authenticated");
      }).catch((caught: unknown) => {
        if (!current) return;
        setAuthNotice(friendlyError(caught, "邮箱验证失败，请重新申请验证邮件。"));
        setAuthView("login");
      });
      return () => { current = false; };
    }
    if (route.kind === "reset-password") {
      window.history.replaceState(null, "", "/workspace/reset-password");
      return () => { current = false; };
    }
    if (route.kind !== "app" && route.kind !== "model-detail") {
      return () => { current = false; };
    }
    void Promise.resolve().then(() => current ? customerApi<CustomerSession>("/api/customer/auth/session") : undefined)
      .then((data) => {
        if (!current || !data) return;
        setCustomerCsrfToken(data.csrfToken);
        setAccount(data.account);
        setAuthView("authenticated");
      })
      .catch(() => { if (current) setAuthView("login"); });
    return () => { current = false; };
  }, [initialRoute]);

  useEffect(() => {
    const expire = () => {
      clearCustomerSessionState();
      setAccount(null);
      setPersonal(false);
      setAuthNotice("登录已过期，请重新登录。");
      setAuthView("login");
    };
    window.addEventListener("customer-session-expired", expire);
    return () => window.removeEventListener("customer-session-expired", expire);
  }, []);

  function login(session: CustomerSession) {
    if (initialRoute.route.kind === "reset-password") window.history.replaceState(null, "", "/workspace/app/");
    setCustomerCsrfToken(session.csrfToken);
    setAccount(session.account);
    setWechatWarning(false);
    setAuthNotice("");
    setAuthView("authenticated");
  }

  async function logout() {
    try { await customerApi("/api/customer/auth/logout", { method: "POST" }); }
    catch { /* Expired sessions are cleared locally below. */ }
    clearCustomerSessionState();
    window.history.replaceState(null, "", "/workspace/app/");
    setAccount(null);
    setPersonal(false);
    setAuthView("login");
    setAuthNotice("已退出工作台。");
  }

  if (initialRoute.route.kind === "home") {
    return <LandingPage />;
  }
  if (initialRoute.route.kind === "docs") {
    return <DeveloperDocsPage />;
  }
  if (initialRoute.route.kind === "guest") {
    return <GuestCatalog />;
  }
  if (initialRoute.route.kind === "not-found") {
    return <main className="publicRoutePlaceholder" data-testid="not-found-route"><h1>找不到这个页面</h1><a href="/workspace/">返回首页</a></main>;
  }

  if (authView === "checking") return <main className="authScreen checkingScreen"><Brand /><div className="checkingMessage"><LoaderCircle className="spin" size={22} />正在检查登录状态…</div></main>;
  if (authView !== "authenticated" || !account) {
    const authPanelView = authView === "authenticated" ? "login" : authView;
    return (
      <Suspense fallback={<main className="authScreen checkingScreen" aria-busy="true"><Brand /><p>正在加载账户页面…</p></main>}>
        <AuthPanel view={authPanelView} setView={setAuthView} resetToken={resetToken} notice={authNotice} wechatReturn={wechatWarning}
          onNotice={(message) => { setWechatWarning(false); setAuthNotice(message); }}
          onResetComplete={() => setResetToken("")} onLogin={login} />
      </Suspense>
    );
  }

  function switchWorkspace(next: boolean) {
    window.history.replaceState(null, "", "/workspace/app/");
    setPersonal(next);
    window.scrollTo({ top: 0 });
  }

  if (account.enterprise && (!personal || !account.personalWorkspaceReady)) {
    return <Suspense fallback={<main className="listLoading" role="status">正在打开企业工作台…</main>}>
      <EnterpriseWorkspace key={account.id} account={account} company={account.enterprise}
        onLogout={() => void logout()} onPersonal={() => switchWorkspace(true)}
        bindingError={authNotice} dismissError={() => setAuthNotice("")}
        onBound={(phoneMasked) => setAccount((current) => current?.id === account.id ? { ...current, phoneMasked } : current)} />
    </Suspense>;
  }

  return <Workspace key={account.id} account={account} onLogout={() => void logout()} onEnterprise={() => switchWorkspace(false)}
    bindingError={authNotice} dismissError={() => setAuthNotice("")}
    onBound={(phoneMasked) => setAccount((current) => current?.id === account.id ? { ...current, phoneMasked } : current)} />;
}

function Workspace({ account, onLogout, onBound, bindingError, dismissError, onEnterprise }: {
  account: CustomerAccount; onLogout: () => void; onBound: (phoneMasked: string) => void; onEnterprise: () => void;
  bindingError: string; dismissError: () => void;
}) {
  const { activeView, modelId, filters, mobileNav, setMobileNav, content, updateFilters, changeView, navigateCatalog } = useWorkspaceNavigation();
  const menuButton = useRef<HTMLButtonElement>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [usageFilters, setUsageFilters] = useState<UsageFilters>({});
  const wallet = useCustomerData<WalletResponse>("/api/customer/wallet");
  const catalog = useCustomerData<{ month: string | null; data: TocModel[] }>("/api/customer/models");
  const models = catalog.data?.data ?? [];
  const catalogState = {
    loading: catalog.loading, error: catalog.error, month: catalog.data?.month ?? null, onRetry: catalog.reload,
  };

  function newKey() {
    changeView("keys");
    window.requestAnimationFrame(() => document.getElementById("new-key-name")?.focus());
  }

  function showUsage(scope: UsageFilters) {
    setUsageFilters(scope);
    changeView("usage");
  }

  return (
    <div className="workspaceShell">
      {!modelId && <header className="workspaceHeader" onKeyDown={(event) => {
        if (event.key === "Escape" && mobileNav) {
          setMobileNav(false);
          menuButton.current?.focus();
        }
      }}>
        <div className="workspaceIdentity"><Brand /><span className="workspaceLabel">开发者工作台</span></div>
        <button ref={menuButton} className="mobileMenuButton" aria-label={mobileNav ? "关闭导航" : "打开导航"} aria-controls="workspace-nav" aria-expanded={mobileNav} onClick={() => setMobileNav((open) => !open)}>{mobileNav ? <X size={20} /> : <Menu size={20} />}</button>
        <Sidebar active={activeView} onChange={changeView} mobileNav={mobileNav} />
        <AppHeader account={account} availableYuan={wallet.data?.wallet.availableYuan ?? null} loadingBalance={wallet.loading} onCreateKey={newKey} onShowWallet={() => changeView("usage")} onShowSecurity={() => changeView("security")} />
      </header>}
      {mobileNav && <button className="mobileNavBackdrop" tabIndex={-1} aria-label="收起导航" onClick={() => setMobileNav(false)} />}
      <div className="workspaceMain">
        <main className={modelId ? "modelDetailPage" : "workspaceContent"} tabIndex={-1} ref={content}>
          {account.enterprise && !modelId && <div className="inlineNotice pageAlert">个人工作台
            <button className="textButton" onClick={onEnterprise}>返回企业工作台</button></div>}
          {modelId ? (
            <ModelDetailPage model={models.find((item) => item.id === modelId)} {...catalogState}
              returnSearch={catalogSearch(filters)} onNavigate={navigateCatalog}
              onKeys={() => changeView("keys")} onUsage={(model) => showUsage({ model })} />
          ) : activeView === "marketplace" && (
            <MarketplacePage models={models} {...catalogState} filters={filters} onFilters={updateFilters}
              selected={selected} onSelect={setSelected} onNavigate={navigateCatalog} />
          )}
          {activeView === "keys" && <KeysPage onUsage={(keyId) => showUsage({ keyId })} />}
          {activeView === "usage" && (
            <UsagePage filters={usageFilters} onFilters={setUsageFilters} walletData={wallet} models={models}
              catalogError={catalog.error} onReloadModels={catalog.reload} />
          )}
          {activeView === "quickstart" && (
            <QuickstartPage models={models} {...catalogState} onKeys={() => changeView("keys")} />
          )}
          {activeView === "security" && bindingError && <div className="inlineError pageAlert" role="alert">{bindingError}
            <button type="button" className="textButton" onClick={dismissError}>关闭提示</button></div>}
          {activeView === "security" && <SecurityPage account={account} onLogout={onLogout} onBound={onBound} />}
        </main>
      </div>
    </div>
  );
}

export default App;
