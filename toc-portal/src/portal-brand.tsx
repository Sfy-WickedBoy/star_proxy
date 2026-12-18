import "./portal-brand.css";
import site from "./site-brand.json";

export function Brand() {
  return (
    <span className="platformBrand">
      <svg width="32" height="32" viewBox="0 0 36 36" aria-hidden="true" fill="#155eef">
        <path d="M15 4C17 15 19 17 30 19C19 21 17 23 15 34C13 23 11 21 0 19C11 17 13 15 15 4Z" />
        <path d="M29 0C30 5 31 6 36 7C31 8 30 9 29 14C28 9 27 8 22 7C27 6 28 5 29 0Z" />
      </svg>
      <span className="brandName">{site.name} <span lang="en">{site.alternateName}</span></span>
    </span>
  );
}

export function BrandWordmark() {
  return (
    <a className="publicWordmark" href="/workspace/" aria-label={`${site.name} ${site.alternateName} 首页`}>
      <Brand />
    </a>
  );
}
