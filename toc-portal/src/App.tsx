import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";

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
import { StudioPage } from "./studio-page";
import { forgetStudioSelection, studioDestination } from "./studio-navigation";
import ProjectAccess from "./project-access";
import { GuestCatalog } from "./guest-catalog";
import { catalogSearch } from "./catalog-filters";
import { ModelDetailPage } from "./model-detail-page";
import { Feedback, PortfolioPage, WorkspaceContext } from "./enterprise-workspace";
import { useEnterprise, projectCatalog, type Enterprise } from "./use-enterprise";
import { useCustomerData } from "./use-customer-data";
import { detailId, useWorkspaceNavigation, type WorkspaceView } from "./workspace-navigation";
import { MarketplacePage } from "./marketplace-page";
import { Brand } from "./portal-brand";
import { BarChart3, BarChart3Filled, Code2, Code2Filled, FileCode2, KeyRound, KeyRoundFilled, Layers3, LoaderCircle, Menu, ShieldCheck, ShieldCheckFilled, Sparkles, SparklesFilled, Wallet, X, type MingCuteIcon } from "./icons";
import { friendlyError } from "./portal-utils";
import { completeWechat } from "./wechat-session";
import { KeysPage, QuickstartPage, SecurityPage } from "./workspace-pages";
import { LinkRegular } from "@mingcute/react/core-regular";
import { McpPage } from "./mcp-page";
import { RequestCenter } from "./key-requests";
import { useRequestAlerts } from "./use-request-alerts";
import { UsagePage, type UsageFilters, type WalletResponse } from "./usage-page";

type PortalRoute =
  | { kind: "home" | "docs" | "studio" | "guest" | "app" | "wechat" | "verify-email" | "reset-password" | "not-found" }
  | { kind: "model-detail"; modelId: string };

const AuthPanel = lazy(async () => {
  const module = await import("./auth-page");
  return { default: module.AuthPanel };
});

function resolvePortalRoute(pathname: string): PortalRoute {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  if (path === "/workspace" || path === "/") return { kind: "home" };
  if (path === "/workspace/studio") return { kind: "studio" };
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

function Sidebar({ active, onChange, mobileNav, enterprise }: { enterprise: boolean; active: WorkspaceView; onChange: (view: WorkspaceView) => void; mobileNav: boolean }) {
  const nav: Array<{ key: WorkspaceView | "studio"; label: string; icon: MingCuteIcon; activeIcon: MingCuteIcon }> = [
    { key: "marketplace", label: "模型广场", icon: Sparkles, activeIcon: SparklesFilled },
    { key: "studio", label: "创作空间", icon: Layers3, activeIcon: Layers3 },
    { key: "keys", label: "API Keys", icon: KeyRound, activeIcon: KeyRoundFilled },
    { key: "usage", label: "额度与用量", icon: BarChart3, activeIcon: BarChart3Filled },
    { key: "quickstart", label: "快速接入", icon: Code2, activeIcon: Code2Filled },
    { key: "mcp", label: "连接豆包", icon: LinkRegular, activeIcon: LinkRegular },
    { key: "security", label: "账号安全", icon: ShieldCheck, activeIcon: ShieldCheckFilled },
  ];
  return (
      <nav id="workspace-nav" className={`workspaceNav ${mobileNav ? "mobileOpen" : ""}`} aria-label="工作台导航">
        {nav.map((item) => {
          const Icon = active === item.key ? item.activeIcon : item.icon;
          if (item.key === "studio") return <a key={item.key} href="/workspace/studio/" className="navItem"><Icon size={18} />创作空间</a>;
          const destination = item.key;
          return <button key={item.key} className={`navItem ${active === item.key ? "active" : ""}`} aria-current={active === item.key ? "page" : undefined} onClick={() => onChange(destination)}><Icon size={18} strokeWidth={2.1} /><span>{item.label}</span></button>;
        })}
        <a className="navItem" href="/workspace/docs/"><FileCode2 size={18} />API 文档</a>
        {mobileNav && enterprise && <div className="projectMobileNav">
          <button className={`navItem ${active === "projects" ? "active" : ""}`} onClick={() => onChange("projects")}><Layers3 size={18} />项目概览</button>
          <button className={`navItem ${active === "billing" ? "active" : ""}`} onClick={() => onChange("billing")}><Wallet size={18} />企业账单</button>
        </div>}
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
  enterprise, active, onProjects,
}: {
  enterprise: boolean; active: WorkspaceView; onProjects: () => void;
  account: CustomerAccount;
  availableYuan: string | null;
  loadingBalance: boolean;
  onCreateKey?: () => void;
  onShowWallet: () => void;
  onShowSecurity: () => void;
}) {
  return (
      <div className="headerActions">
        {enterprise ? <>
          <button className="balancePill companyBilling" aria-current={active === "billing" ? "page" : undefined} onClick={onShowWallet}>
            <Wallet size={16} />企业账单
          </button>
          <button className="button primary createKeyTop" aria-label="项目概览" aria-current={active === "projects" ? "page" : undefined} onClick={onProjects}>
            <Layers3 size={17} /><span className="createKeyLabel">项目概览</span>
          </button>
        </> : <>
          <button className="balancePill" onClick={onShowWallet}>
            <Wallet size={16} /><span>可用额度</span><strong>{availableYuan ? `¥${availableYuan}` : loadingBalance ? "读取中" : "查看"}</strong>
          </button>
          {onCreateKey && <button className="button primary createKeyTop" aria-label="＋ 新建 API Key" onClick={onCreateKey}>
            <span>＋</span><span className="createKeyLabel">新建 API Key</span>
          </button>}
        </>}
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
    studio: studioDestination(window.location.pathname, window.location.search),
    token: new URLSearchParams(window.location.search).get("token") ?? "",
    application: new URLSearchParams(window.location.search).get("application") === "enterprise",
  }));
  const [authView, setAuthView] = useState<AuthView>(() => {
    if (initialRoute.route.kind === "reset-password") return "reset";
    if (initialRoute.route.kind === "verify-email") return "login";
    if (initialRoute.route.kind === "app" || initialRoute.route.kind === "model-detail" || initialRoute.route.kind === "wechat") return "checking";
    return "login";
  });
  const [resetToken, setResetToken] = useState(initialRoute.token);
  const [account, setAccount] = useState<CustomerAccount | null>(null);
  const [personal, setPersonal] = useState(() => window.history.state?.personal === true);
  const [projectName, setProjectName] = useState("");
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
      forgetStudioSelection();
      clearCustomerSessionState();
      setAccount(null);
      setPersonal(false);
      setProjectName("");
      setAuthNotice("登录已过期，请重新登录。");
      setAuthView("login");
    };
    const restoreSpace = () => setPersonal(window.history.state?.personal === true);
    window.addEventListener("customer-session-expired", expire);
    window.addEventListener("popstate", restoreSpace);
    return () => {
      window.removeEventListener("customer-session-expired", expire);
      window.removeEventListener("popstate", restoreSpace);
    };
  }, []);

  const returnToStudio = authView === "authenticated" && account && !account.applicationOnly && initialRoute.studio;
  useEffect(() => {
    if (returnToStudio) {
      window.location.replace(returnToStudio);
    }
  }, [returnToStudio]);

  function login(session: CustomerSession) {
    if (initialRoute.route.kind === "reset-password") window.history.replaceState(null, "", "/workspace/app/");
    setCustomerCsrfToken(session.csrfToken);
    setAccount(session.account);
    setWechatWarning(false);
    setAuthNotice("");
    setAuthView("authenticated");
  }

  async function logout() {
    forgetStudioSelection();
    try { await customerApi("/api/customer/auth/logout", { method: "POST" }); }
    catch { /* Expired sessions are cleared locally below. */ }
    clearCustomerSessionState();
    window.history.replaceState(null, "", "/workspace/app/");
    setAccount(null);
    setPersonal(false);
    setProjectName("");
    setAuthView("login");
    setAuthNotice("已退出工作台。");
  }

  if (initialRoute.route.kind === "studio") return <StudioPage />;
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
    return <main className="publicRoutePlaceholder" data-testid="not-found-route"><h1>找不到这个页面</h1><a href="/">返回首页</a></main>;
  }

  if (returnToStudio || authView === "checking") return <main className="authScreen checkingScreen"><Brand /><div className="checkingMessage"><LoaderCircle className="spin" size={22} />{returnToStudio ? "正在返回创作空间…" : "正在检查登录状态…"}</div></main>;
  if (authView !== "authenticated" || !account) {
    const authPanelView = authView === "authenticated" ? "login" : authView;
    return (
      <Suspense fallback={<main className="authScreen checkingScreen" aria-busy="true"><Brand /><p>正在加载账户页面…</p></main>}>
        <AuthPanel view={authPanelView} setView={setAuthView} resetToken={resetToken} notice={authNotice} wechatReturn={wechatWarning}
          initialApplication={initialRoute.application}
          onNotice={(message) => { setWechatWarning(false); setAuthNotice(message); }}
          onResetComplete={() => setResetToken("")} onLogin={login} />
      </Suspense>
    );
  }

  if (account.applicationOnly) return <ApplicationPage key={account.id} email={account.email} onLogout={() => void logout()} />;

  const company = account.enterprise && (!personal || !account.personalWorkspaceReady) ? account.enterprise : undefined;
  function switchWorkspace() {
    if (!account?.enterprise || !account.personalWorkspaceReady) return;
    const view = new URLSearchParams(window.location.search).get("view");
    const target = view === "billing" || view === "projects" ? "/workspace/app/" : window.location.href;
    window.history.replaceState({ personal: !personal }, "", target);
    setPersonal(!personal);
    window.scrollTo({ top: 0 });
  }

  return <Workspace key={account.id + (company ? ":enterprise" : ":personal")} account={account} company={company}
    projectName={projectName} onProjectChange={setProjectName}
    onLogout={() => void logout()} onSwitch={account.personalWorkspaceReady ? switchWorkspace : undefined}
    bindingError={authNotice} dismissError={() => setAuthNotice("")}
    onBound={(phoneMasked) => setAccount((current) => current?.id === account.id ? { ...current, phoneMasked } : current)} />;
}

function ApplicationPage({ email, onLogout }: { email: string; onLogout: () => void }) {
  const alerts = useRequestAlerts("enterprise");
  return <main className="applicationWorkspace">
    <header className="applicationHeader"><Brand /><span className="applicationEmail">{email}</span>
      <button className="textButton" onClick={onLogout}>退出申请页</button>
    </header>
    <h1>企业首次接入</h1>
    <p className="pageSubtitle">用负责人邮箱申请独立项目。平台核验后，请在 24 小时内回到这里领取 Key。此处仅可办理本人的首次接入申请。</p>
    <RequestCenter mode="first" email={email} unread={alerts.count} onChanged={alerts.refresh} />
  </main>;
}

function Workspace({ account, company, projectName, onProjectChange, onLogout, onBound, bindingError, dismissError, onSwitch }: {
  account: CustomerAccount; company?: CustomerAccount["enterprise"]; onLogout: () => void;
  projectName: string; onProjectChange: (name: string) => void;
  onBound: (phoneMasked: string) => void; onSwitch?: () => void;
  bindingError: string; dismissError: () => void;
}) {
  const { activeView, modelId, filters, mobileNav, setMobileNav, content, updateFilters, changeView, navigateCatalog } =
    useWorkspaceNavigation(false, Boolean(company));
  const menuButton = useRef<HTMLButtonElement>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [usageFilters, setUsageFilters] = useState<UsageFilters>({});
  const [availableOnly, setAvailableOnly] = useState(false);
  const enterprise = useEnterprise(Boolean(company), projectName);
  const [keyVersion, setKeyVersion] = useState(0);
  const wallet = useCustomerData<WalletResponse>(enterprise ? null : "/api/customer/wallet");
  const catalog = useCustomerData<{ month: string | null; data: TocModel[]; accountOnly?: boolean }>(
    enterprise ? "/api/public/models" : "/api/customer/models",
  );
  const accountOnly = !enterprise && catalog.data?.accountOnly === true;
  const alerts = useRequestAlerts(company?.isMember ? null : enterprise ? "enterprise" : "personal");
  const grants = enterprise?.details.data?.models;
  const models = useMemo(() => {
    const all = catalog.data?.data.filter(item => item.modality !== "video") ?? [];
    return company ? projectCatalog(all, grants) : all;
  }, [catalog.data, company, grants]);
  const catalogState = {
    accountOnly, loading: catalog.loading, error: catalog.error, month: catalog.data?.month ?? null, onRetry: catalog.reload,
  };
  const aggregate = activeView === "projects" || activeView === "billing";
  const projectData = enterprise?.details.data;
  const needsProject = activeView === "keys" || activeView === "usage";
  const requestPanel = activeView === "keys" && !company?.isMember && <RequestCenter company={company?.name} key={projectData?.name ?? account.id}
    mode={enterprise ? "enterprise" : "personal"} project={projectData?.name} email={account.email}
    canApplyFirst={!account.enterprise && Boolean(account.email)}
    unread={alerts.count} onChanged={() => {
      alerts.refresh();
      if (!enterprise) wallet.reload();
    }} onIssued={() => {
      if (enterprise) enterprise.refresh();
      else setKeyVersion((v) => v + 1);
    }} />;

  function chooseProject(name: string) {
    onProjectChange(name);
    setUsageFilters({});
    setAvailableOnly(false);
  }

  function openProject(name: string) {
    chooseProject(name);
    changeView("keys");
  }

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
        <Sidebar active={activeView} onChange={changeView} mobileNav={mobileNav} enterprise={Boolean(enterprise)} />
        <AppHeader account={account} availableYuan={wallet.data?.wallet.availableYuan ?? null} loadingBalance={wallet.loading}
          enterprise={Boolean(enterprise)} active={activeView} onProjects={() => changeView("projects")}
          onCreateKey={!enterprise && !account.keyApprovalRequired && catalog.data && !accountOnly ? newKey : undefined}
          onShowWallet={() => changeView(enterprise ? "billing" : "usage")} onShowSecurity={() => changeView("security")} />
      </header>}
      {mobileNav && <button className="mobileNavBackdrop" tabIndex={-1} aria-label="收起导航" onClick={() => setMobileNav(false)} />}
      <div className="workspaceMain">
        {account.enterprise && activeView !== "mcp" && <WorkspaceContext company={account.enterprise.name} scope={enterprise} member={company?.isMember}
          aggregate={aggregate} onSelect={chooseProject} onSwitch={onSwitch} onLogout={onLogout} />}
        <main className={modelId ? "modelDetailPage" : "workspaceContent"} tabIndex={-1} ref={content}>
          {!modelId && activeView !== "keys" && alerts.count > 0 && <div className="requestAlerts" role="status">
            <span className="requestBadge">{alerts.count}</span>开通申请有新进展
            <button className="textButton" onClick={() => { if (!enterprise) wallet.reload(); changeView("keys"); }}>查看我的申请 →</button>
          </div>}
          {enterprise?.project && company && !aggregate && activeView !== "security" && activeView !== "mcp" &&
            (activeView === "marketplace" || grants?.some(item => item.modality === "video")) &&
            <ProjectAccess key={"notice:" + enterprise.project.name} company={company.name} project={enterprise.project.name}
              displayName={enterprise.project.displayName} refresh={enterprise.refresh} noticeOnly
              modelId={models.find(item => item.modality === "video" && item.id === modelId)?.id} />}
          {enterprise && aggregate && <PortfolioPage scope={enterprise} billing={activeView === "billing"} open={openProject} />}
          {enterprise && !aggregate && activeView !== "security" && activeView !== "mcp" &&
            <ProjectStatus scope={enterprise} required={needsProject} onBills={() => changeView("billing")} />}
          {accountOnly && !modelId && (activeView === "marketplace" || activeView === "quickstart") &&
            <div className="inlineNotice pageAlert" role="status">你可以浏览模型和价格。个人 API Key 创建与模型调用暂未开放。
              <button className="textButton" onClick={() => changeView("keys")}>提前申请开通</button>
            </div>}
          {modelId ? (
            <ModelDetailPage model={models.find((item) => item.id === modelId)} {...catalogState}
              returnSearch={catalogSearch(filters)} onNavigate={navigateCatalog}
              onKeys={() => changeView("keys")} onUsage={(model) => showUsage({ model })} />
          ) : activeView === "marketplace" && (
            <MarketplacePage models={models} {...catalogState} filters={filters} onFilters={updateFilters}
              projectOnly={enterprise && projectData?.models ? availableOnly : undefined} onProjectOnly={enterprise ? setAvailableOnly : undefined}
              selected={selected} onSelect={setSelected} onNavigate={navigateCatalog} />
          )}
          {activeView === "keys" && enterprise && !projectData && !enterprise.details.loading && requestPanel}
          {activeView === "keys" && (!enterprise || projectData) && (
            accountOnly ? <section className="standardPage">
              <h1>API Keys</h1>
              <p className="pageSubtitle">个人 API Key 暂未开放创建。可先提交申请，平台完成配置并审核通过后即可领取。</p>
              {requestPanel}
              <a className="textButton" href="/workspace/docs/">查看 API 文档 →</a>
            </section> : !enterprise && !catalog.data ? <Feedback error={catalog.error} retry={catalog.reload} /> :
              <KeysPage member={company?.isMember} key={keyVersion} project={projectData} approvalRequired={account.keyApprovalRequired}
                onQuickstart={() => changeView("quickstart")} onUsage={(keyId) => showUsage({ keyId })}>{requestPanel}</KeysPage>
          )}
          {activeView === "usage" && (!enterprise || projectData) && (
            <UsagePage key={projectData?.name} filters={usageFilters} onFilters={setUsageFilters} walletData={wallet} models={models}
              enterprise={enterprise} onBilling={() => changeView("billing")} onKeys={() => changeView("keys")}
              catalogError={catalog.error} onReloadModels={catalog.reload} />
          )}
          {activeView === "quickstart" && (
            <QuickstartPage key={enterprise?.project?.name} enterprise={Boolean(enterprise)} models={models}
              {...catalogState} onKeys={() => changeView("keys")} />
          )}
          {activeView === "security" && bindingError && <div className="inlineError pageAlert" role="alert">{bindingError}
            <button type="button" className="textButton" onClick={dismissError}>关闭提示</button></div>}
          {activeView === "security" && <SecurityPage account={account} enterprise={enterprise} onLogout={onLogout} onBound={onBound} />}
          {activeView === "mcp" && <McpPage key={account.id} member={account.enterprise?.isMember} account={accountName(account)} />}
        </main>
      </div>
    </div>
  );
}

function ProjectStatus({ scope, required, onBills }: { scope: Enterprise; required: boolean; onBills: () => void }) {
  const { overview, details, project, refresh } = scope;
  const error = overview.error || details.error;
  if (error || (required && !details.data && (overview.loading || details.loading))) {
    return <Feedback error={error} retry={refresh} />;
  }
  if (overview.data?.arkKeyCount && !project) return <div className="inlineNotice pageAlert">
    当前企业已获 {overview.data.arkKeyCount} 把火山官 Key 的查账权限。
    <button className="textButton" onClick={onBills}>查看方舟分账 →</button>
  </div>;
  if (overview.data && !project) return <div role="status" className="inlineNotice pageAlert">
    暂无可查看的企业项目，请联系管理员核对授权。
    <button className="textButton" onClick={refresh}>刷新</button>
  </div>;
  if (!required && details.data?.models === null) return <Feedback error="暂时无法获取项目模型权限，仍可浏览公开目录。" retry={refresh} />;
  return null;
}

export default App;
