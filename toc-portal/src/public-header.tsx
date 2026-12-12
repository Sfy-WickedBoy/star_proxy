import { BrandWordmark } from "./portal-brand";

export function PublicHeader({ current }: { current: "home" | "models" | "docs" }) {
  return (
    <header className="publicNav">
      <BrandWordmark href="/workspace/" ariaLabel="星辰模型开放平台首页" />
      <nav aria-label="主导航">
        <a href="/workspace/models/" aria-current={current === "models" ? "page" : undefined}>模型广场</a>
        <a href="/workspace/docs/" aria-current={current === "docs" ? "page" : undefined}>接入文档</a>
        <a className="publicButton publicButtonPrimary" href="/workspace/app/">打开工作台</a>
      </nav>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="publicFooter">
      <BrandWordmark href="/workspace/" />
      <nav aria-label="页脚导航">
        <a href="/workspace/models/">模型广场</a>
        <a href="/workspace/docs/">API 文档</a>
        <a href="/workspace/app/">登录</a>
      </nav>
    </footer>
  );
}
