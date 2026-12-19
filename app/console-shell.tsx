"use client";

import { useEffect, useLayoutEffect, useRef } from "react";
import { KeyRound, LogOut, Menu, RefreshCw, ShieldCheck, X } from "lucide-react";
import type { ConsoleNavGroup } from "./admin-sections";
import { ConsoleBrand } from "./console-ui";
import { MingCuteIcon } from "./mingcute-icons";

export type ConsoleIdentity = {
  displayName: string;
  username: string;
  roleLabel: string;
  secureLabel: string;
};

type ConsoleShellProps = {
  activeId: string;
  title: string;
  description: string;
  groups: readonly ConsoleNavGroup[];
  identity: ConsoleIdentity;
  menuOpen: boolean;
  authPresentation?: boolean;
  error?: string;
  refreshBusy?: boolean;
  pendingRequests?: number;
  onMenuOpenChange: (open: boolean) => void;
  onSelect: (id: string) => void;
  onDismissError: () => void;
  onRefresh?: () => void;
  onChangePassword: () => void;
  onLogout: () => void;
  children: React.ReactNode;
};

export default function ConsoleShell({
  activeId,
  title,
  description,
  groups,
  identity,
  menuOpen,
  authPresentation = false,
  error,
  refreshBusy = false,
  pendingRequests = 0,
  onMenuOpenChange,
  onSelect,
  onDismissError,
  onRefresh,
  onChangePassword,
  onLogout,
  children,
}: ConsoleShellProps) {
  const drawerRef = useRef<HTMLElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const previousId = useRef(activeId);

  function focusPage() {
    titleRef.current?.focus({ preventScroll: true });
    // Start the new section at its heading, even when the old page was very long.
    if (window.scrollY) window.scrollTo({ top: 0, behavior: "instant" });
  }

  useLayoutEffect(() => {
    if (!authPresentation && previousId.current !== activeId) focusPage();
    previousId.current = activeId;
  }, [activeId, authPresentation]);

  useEffect(() => {
    if (!menuOpen) return;
    const drawer = drawerRef.current;
    const current = drawer?.querySelector<HTMLElement>('[aria-current="page"]');
    (current ?? drawer?.querySelector<HTMLElement>("button[data-console-nav]"))?.focus();

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onMenuOpenChange(false);
        menuButtonRef.current?.focus();
        return;
      }
      if (event.key !== "Tab" || !drawer) return;
      const controls = [...drawer.querySelectorAll<HTMLElement>("button[data-console-nav], button[data-console-close]")];
      if (!controls.length) return;
      const firstControl = controls[0];
      const lastControl = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === firstControl) {
        event.preventDefault();
        lastControl.focus();
      } else if (!event.shiftKey && document.activeElement === lastControl) {
        event.preventDefault();
        firstControl.focus();
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [menuOpen, onMenuOpenChange]);

  function selectSection(id: string) {
    if (activeId === id) focusPage();
    else onSelect(id);
    onMenuOpenChange(false);
  }

  return (
    <main className={"consoleRoot" + (authPresentation ? " consoleRootAuth" : "")}>
      <button
        className={"consoleScrim" + (menuOpen ? " is-visible" : "")}
        type="button"
        aria-label="关闭导航"
        tabIndex={menuOpen ? 0 : -1}
        onClick={() => onMenuOpenChange(false)}
      />
      <aside
        id="console-navigation"
        ref={drawerRef}
        className={"consoleRail" + (menuOpen ? " is-open" : "")}
        aria-label="管理控制台"
      >
        <div className="consoleBrand">
          <ConsoleBrand />
          <button className="consoleNavClose" type="button" data-console-close onClick={() => onMenuOpenChange(false)} aria-label="关闭导航"><X size={18} /></button>
        </div>
        <div className="consoleWorkspaceBadge">
          <ShieldCheck size={19} />
          <span>{identity.roleLabel}</span>
        </div>
        <nav className="consoleNav" aria-label="控制台导航">
          {groups.map((group) => (
            <section className="consoleNavGroup" key={group.id} aria-label={group.label}>
              <h2>{group.label}</h2>
              <ul>
                {group.items.map((item) => {
                  const selected = activeId === item.id;
                  return (
                    <li key={item.id}>
                      <button
                        type="button"
                        data-console-nav
                        className={"consoleNavItem" + (selected ? " is-active" : "")}
                        aria-current={selected ? "page" : undefined}
                        onClick={() => selectSection(item.id)}
                      >
                        <MingCuteIcon name={item.id} active={selected} size={20} />
                        <span>{item.label}</span>
                        {item.id === "key-requests" && pendingRequests > 0 &&
                          <b className="pendingRequests" aria-label={pendingRequests + " 件待处理"}>{pendingRequests}</b>}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </nav>
      </aside>

      <section className="consoleWorkspace">
        <header className="consoleHeader">
          <div className="consoleHeaderTitle">
            <button
              ref={menuButtonRef}
              className="consoleMenuButton"
              type="button"
              aria-expanded={menuOpen}
              aria-controls="console-navigation"
              aria-label={menuOpen ? "关闭导航" : "打开导航"}
              onClick={() => onMenuOpenChange(!menuOpen)}
            >
              <Menu size={19} />
              <span>{menuOpen ? "关闭导航" : "打开导航"}</span>
            </button>
            <div>
              <p className="consoleBreadcrumb">{"控制台 / " + (identity.roleLabel === "超级管理员" ? "安全管理" : "业务管理")}</p>
              <h1 ref={titleRef} tabIndex={-1} title={description}>{title}</h1>
            </div>
          </div>
          <div className="consoleHeaderActions">
            <div className="consoleIdentity">
              <span className="consoleAvatar" aria-hidden="true">{identity.displayName.slice(0, 1)}</span>
              <span><b>{identity.displayName}</b><small>{identity.username}</small></span>
            </div>
            <span className="consoleSecureLabel"><ShieldCheck size={15} />{identity.secureLabel}</span>
            {onRefresh && (
              <button className="consoleIconButton" type="button" onClick={onRefresh} disabled={refreshBusy} aria-label="刷新数据">
                <RefreshCw size={16} className={refreshBusy ? "spin" : ""} />
              </button>
            )}
            <button className="consoleButton consoleButtonQuiet consolePassword" type="button" onClick={onChangePassword} aria-label="修改密码" title="修改密码">
              <KeyRound size={17} /><span>修改密码</span>
            </button>
            <button className="consoleIconButton consoleLogout" type="button" onClick={onLogout} aria-label="退出登录" title="退出登录"><LogOut size={16} /></button>
          </div>
        </header>
        {error && (
          <div className="consoleGlobalError" role="alert">
            <span>{error}</span>
            <button className="consoleIconButton" type="button" onClick={onDismissError} aria-label="关闭错误提示"><X size={16} /></button>
          </div>
        )}
        <div className="consoleCanvas">{children}</div>
      </section>
    </main>
  );
}
