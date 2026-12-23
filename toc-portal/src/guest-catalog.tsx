import { useEffect, useMemo, useState, type MouseEventHandler } from "react";
import type { TocModel } from "./api";
import { catalogSearch } from "./catalog-filters";
import { MarketplacePage } from "./marketplace-page";
import { capabilityLabels, modalityLabels } from "./model-catalog";
import { ModelDetailPage } from "./model-detail-page";
import { PublicHeader, PublicFooter } from "./public-header";
import { modelPath, type PublicCatalog, updateModelHead } from "./public-model-seo";
import { useCustomerData } from "./use-customer-data";
import { useWorkspaceNavigation } from "./workspace-navigation";

type Props = { origin?: string; initialCatalog?: PublicCatalog; initialModelId?: string };

function embeddedCatalog(): PublicCatalog | undefined {
  if (typeof document === "undefined") return;
  const text = document.getElementById("public-models")?.textContent;
  if (!text) return;
  try {
    const snapshot = JSON.parse(text);
    if (Array.isArray(snapshot?.data)) return snapshot;
  } catch { /* A broken snapshot must not prevent the normal visitor request. */ }
}

const empty: TocModel[] = [];

// A native disclosure keeps every model reachable even if interactive cards are paged
// or the visitor has JavaScript disabled.
function ModelDirectory({ models, onNavigate }: { models: TocModel[]; onNavigate: MouseEventHandler<HTMLAnchorElement> }) {
  const current = models.filter(item => !item.compatibilityOnly);
  const compatibility = models.filter(item => item.compatibilityOnly);
  return <details className="modelDirectory">
    <summary>按类型速查全部 {current.length} 个模型{compatibility.length > 0 && "及兼容 ID"}</summary>
    {[...Object.entries(modalityLabels), ["compatibility", "兼容 ID"]].map(([type, label]) => {
      const group = type === "compatibility" ? compatibility : current.filter(item => item.modality === type);
      if (!group.length) return null;
      return <section key={type}>
        <h2>{label}{type !== "compatibility" && "模型"} · {group.length}</h2>
        <ul>{group.map(model => <li key={model.id}>
          <a href={modelPath(model.id)} onClick={onNavigate}>
            <strong>{model.displayName}</strong>
            <code>{model.id}</code>
            <span>{capabilityLabels(model).join(" · ")}</span>
          </a>
        </li>)}</ul>
      </section>;
    })}
  </details>;
}

export function GuestCatalog({ origin, initialCatalog, initialModelId }: Props) {
  const { filters, modelId: routeId, content, updateFilters, navigateCatalog } = useWorkspaceNavigation(true);
  const modelId = initialModelId ?? routeId;
  const [selected, setSelected] = useState<string[]>([]);
  const [seed] = useState(() => ({ data: initialCatalog ?? embeddedCatalog(), detail: modelId }));
  const catalog = useCustomerData<PublicCatalog>("/api/public/models");
  // A detail document only carries its own public row. It cannot stand in for the full list.
  const cached = !seed.detail || seed.detail === modelId ? seed.data : undefined;
  const data = catalog.data ?? cached;
  const models = useMemo(() => data?.data.filter(item => item.modality !== "video") ?? empty, [data]);
  const model = models.find((item) => item.id === modelId);
  const shared = {
    loading: !data && catalog.loading, error: data ? "" : catalog.error, month: data?.month ?? null,
    onRetry: catalog.reload, onNavigate: navigateCatalog,
  };

  useEffect(() => {
    if (data) updateModelHead(modelId, models);
  }, [data, modelId, models]);

  return (
    <div className="publicSite guestCatalog">
      <PublicHeader current="models" />
      <main className={modelId ? "modelDetailPage" : "workspaceContent"} ref={content} tabIndex={-1}>
        {cached && catalog.error && <div className="inlineError pageAlert" role="alert">
          暂时无法刷新，当前显示发布时的公开资料。请以项目实际价格为准。
          <button className="textButton" onClick={catalog.reload}>重新加载</button>
        </div>}
        {modelId ? (
          <ModelDetailPage {...shared} origin={origin} model={model} returnSearch={catalogSearch(filters)} />
        ) : (
          <MarketplacePage {...shared} guest models={models} filters={filters} onFilters={updateFilters}
            selected={selected} onSelect={setSelected} />
        )}
        {!modelId && models.length > 20 && !catalogSearch(filters) &&
          <ModelDirectory models={models} onNavigate={navigateCatalog} />}
      </main>
      <PublicFooter />
    </div>
  );
}
