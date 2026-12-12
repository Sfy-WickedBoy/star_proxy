import { useEffect, useLayoutEffect, useRef, useState, type MouseEvent } from "react";
import { catalogSearch, readCatalogFilters, type CatalogFilters } from "./catalog-filters";

export type WorkspaceView = "marketplace" | "keys" | "usage" | "quickstart" | "security";

function readWorkspaceView(): WorkspaceView {
  const value = new URLSearchParams(window.location.search).get("view");
  return value === "keys" || value === "usage" || value === "quickstart" || value === "security" ? value : "marketplace";
}

export function detailId(pathname: string) {
  const match = pathname.match(/^\/workspace\/app\/models\/([^/]+)\/*$/);
  if (!match) return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return null;
  }
}

export function useWorkspaceNavigation() {
  const [modelId, setModelId] = useState(() => detailId(window.location.pathname));
  const [activeView, setActiveView] = useState<WorkspaceView>(() => modelId ? "marketplace" : readWorkspaceView());
  const [filters, setFilters] = useState(() => readCatalogFilters(window.location.search));
  const [mobileNav, setMobileNav] = useState(false);
  const content = useRef<HTMLElement>(null);
  const restoreScroll = useRef<number | null>(null);
  const catalogUrl = `/workspace/app/${catalogSearch(filters)}`;

  useEffect(() => {
    const previous = window.history.scrollRestoration;
    window.history.scrollRestoration = "manual";
    function restore() {
      const id = detailId(window.location.pathname);
      const view = id ? "marketplace" : readWorkspaceView();
      if (!id && !/^\/workspace\/app\/?$/.test(window.location.pathname)) return;
      restoreScroll.current = window.history.state?.scrollY ?? 0;
      if (view === "marketplace") setFilters(readCatalogFilters(window.location.search));
      setActiveView(view);
      setModelId(id);
      setMobileNav(false);
    }
    window.addEventListener("popstate", restore);
    return () => {
      window.history.scrollRestoration = previous;
      window.removeEventListener("popstate", restore);
    };
  }, []);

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
      window.history.replaceState(window.history.state, "", `/workspace/app/${catalogSearch(next)}`);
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
    window.history.replaceState({ ...window.history.state, scrollY: window.scrollY }, "", currentUrl);
    window.history.pushState({ fromCatalog: Boolean(id) }, "", href);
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
    const id = detailId(event.currentTarget.pathname);
    if (!id && window.history.state?.fromCatalog) {
      window.history.back();
      return;
    }
    navigate("marketplace", id, event.currentTarget.href);
  }

  return { activeView, modelId, filters, mobileNav, setMobileNav, content, updateFilters, changeView, navigateCatalog };
}
