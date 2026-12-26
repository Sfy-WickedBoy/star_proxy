import { useEffect, useLayoutEffect, useRef, useState, type MouseEvent } from "react";
import { catalogSearch, readCatalogFilters, type CatalogFilters } from "./catalog-filters";

export type WorkspaceView = "marketplace" | "keys" | "usage" | "quickstart" | "security" | "projects" | "billing" | "mcp";

function readWorkspaceView(enterprise: boolean): WorkspaceView {
  const value = new URLSearchParams(window.location.search).get("view");
  if (value === "mcp") return value;
  if (enterprise && (value === "projects" || value === "billing")) return value;
  return value === "keys" || value === "usage" || value === "quickstart" || value === "security" ? value : "marketplace";
}

export function detailId(pathname: string, guest = false) {
  const match = pathname.match(guest ? /^\/workspace\/models\/([^/]+)\/*$/ : /^\/workspace\/app\/models\/([^/]+)\/*$/);
  if (!match) return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return null;
  }
}

export function useWorkspaceNavigation(guest = false, enterprise = false) {
  const root = guest ? "/workspace/models/" : "/workspace/app/";
  const [modelId, setModelId] = useState(() => typeof window === "undefined" ? null : detailId(window.location.pathname, guest));
  const [activeView, setActiveView] = useState<WorkspaceView>(() => guest || modelId ? "marketplace" : readWorkspaceView(enterprise));
  const [filters, setFilters] = useState(() => readCatalogFilters(typeof window === "undefined" ? "" : window.location.search));
  const [mobileNav, setMobileNav] = useState(false);
  const content = useRef<HTMLElement>(null);
  const restoreScroll = useRef<number | null>(null);
  const catalogUrl = `${root}${catalogSearch(filters)}`;

  useEffect(() => {
    const previous = window.history.scrollRestoration;
    window.history.scrollRestoration = "manual";
    function restore() {
      const id = detailId(window.location.pathname, guest);
      const view = guest || id ? "marketplace" : readWorkspaceView(enterprise);
      if (!id && window.location.pathname.replace(/\/?$/, "/") !== root) return;
      restoreScroll.current = window.history.state?.scrollY ?? 0;
      if (view === "marketplace") {
        setFilters({ ...readCatalogFilters(window.location.search), expanded: window.history.state?.catalogExpanded === true });
      }
      setActiveView(view);
      setModelId(id);
      setMobileNav(false);
    }
    window.addEventListener("popstate", restore);
    return () => {
      window.history.scrollRestoration = previous;
      window.removeEventListener("popstate", restore);
    };
  }, [guest, root, enterprise]);

  useLayoutEffect(() => {
    if (restoreScroll.current === null) return;
    content.current?.focus({ preventScroll: true });
    if (window.scrollY !== restoreScroll.current) {
      window.scrollTo({ top: restoreScroll.current, behavior: "instant" });
    }
    restoreScroll.current = null;
  }, [activeView, modelId, filters]);

  // Avoid a history write on each keystroke. Leaving the catalog flushes
  // the current filters synchronously, including the last typed character.
  useEffect(() => {
    if (activeView !== "marketplace" || modelId || window.location.pathname + window.location.search === catalogUrl) return;
    const timer = window.setTimeout(() => {
      window.history.replaceState(window.history.state, "", catalogUrl);
    }, 180);
    return () => window.clearTimeout(timer);
  }, [activeView, modelId, catalogUrl]);

  function updateFilters(next: CatalogFilters) {
    setFilters(next);
    if (next.query === filters.query || !next.query) {
      window.history.replaceState(window.history.state, "", `${root}${catalogSearch(next)}`);
    }
  }

  function navigate(view: WorkspaceView, id: string | null, href: string) {
    setMobileNav(false);
    if (activeView === view && id === modelId) {
      content.current?.focus({ preventScroll: true });
      if (window.scrollY) window.scrollTo({ top: 0 });
      return;
    }
    const currentUrl = activeView === "marketplace" && !modelId ? catalogUrl : window.location.href;
    window.history.replaceState({
      ...window.history.state, scrollY: window.scrollY, catalogExpanded: filters.expanded,
    }, "", currentUrl);
    window.history.pushState({ fromCatalog: Boolean(id), personal: window.history.state?.personal === true }, "", href);
    restoreScroll.current = 0;
    setActiveView(view);
    setModelId(id);
  }

  function changeView(view: WorkspaceView) {
    navigate(view, null, view === "marketplace" ? catalogUrl : `/workspace/app/?view=${view}`);
  }

  function navigateCatalog(event: MouseEvent<HTMLAnchorElement>) {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    event.preventDefault();
    const id = detailId(event.currentTarget.pathname, guest);
    if (!id && window.history.state?.fromCatalog) {
      window.history.back();
      return;
    }
    navigate("marketplace", id, event.currentTarget.href);
  }

  return { activeView, modelId, filters, mobileNav, setMobileNav, content, updateFilters, changeView, navigateCatalog };
}
