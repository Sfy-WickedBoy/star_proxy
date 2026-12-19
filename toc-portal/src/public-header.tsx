import { useEffect, useState } from "react";
import { accountName, CustomerApiError, customerApi, type CustomerAccount } from "./api";
import { BrandWordmark } from "./portal-brand";

export function PublicHeader({ current }: { current: "home" | "models" | "studio" | "docs" }) {
  // Static HTML stays anonymous. The presence of a cookie is just a hint;
  // only the existing same-origin session endpoint can establish identity.
  const [account, setAccount] = useState<CustomerAccount | null>();
  useEffect(() => {
    let pending: AbortController | undefined;
    const refresh = async () => {
      pending?.abort();
      const { signal } = pending = new AbortController();
      await Promise.resolve();
      if (signal.aborted) return;
      try {
        if (!/(?:^|;\s*)toc_csrf=/.test(document.cookie)) return setAccount(null);
        const session = await customerApi<{ account: CustomerAccount }>("/api/customer/auth/session", { signal });
        if (!signal.aborted) setAccount(session.account);
      } catch (error) {
        if (!signal.aborted) setAccount(error instanceof CustomerApiError && error.status === 401 ? null : undefined);
      }
    };
    const visible = () => { if (document.visibilityState === "visible") void refresh(); };
    const restored = (event: PageTransitionEvent) => { if (event.persisted) void refresh(); };
    void refresh();
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("pageshow", restored);
    return () => {
      pending?.abort();
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("pageshow", restored);
    };
  }, []);
  const name = account && accountName(account);
  return (
    <header className="publicNav">
      <BrandWordmark />
      <nav aria-label="主导航">
        <a href="/workspace/models/" aria-current={current === "models" ? "page" : undefined}>模型广场</a>
        <a href="/workspace/studio/" aria-current={current === "studio" ? "page" : undefined}>创作空间</a>
        <a href="/workspace/docs/" aria-current={current === "docs" ? "page" : undefined}>接入文档</a>
        <a className="publicButton publicButtonPrimary" title={name || undefined}
          href={account === null && current === "studio" ? "/workspace/app/?studio=home" : "/workspace/app/"}>
          {name && <span className="accountMark" aria-label={"已登录 " + name}>{name[0].toUpperCase()}</span>}
          {account === null ? "登录" : "工作台"}
        </a>
      </nav>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="publicFooter">
      <BrandWordmark />
      <nav aria-label="页脚导航">
        <a href="/workspace/models/">模型广场</a>
        <a href="/workspace/docs/">API 文档</a>
        <a href="/workspace/app/">工作台</a>
      </nav>
    </footer>
  );
}
