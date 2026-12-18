import { useEffect, useState } from "react";
import type { TocModel } from "./api";
import { catalogSearch } from "./catalog-filters";
import { MarketplacePage } from "./marketplace-page";
import { ModelDetailPage } from "./model-detail-page";
import { PublicHeader, PublicFooter } from "./public-header";
import site from "./site-brand.json";
import { useCustomerData } from "./use-customer-data";
import { useWorkspaceNavigation } from "./workspace-navigation";

export function GuestCatalog() {
  const { filters, modelId, content, updateFilters, navigateCatalog } = useWorkspaceNavigation(true);
  const [selected, setSelected] = useState<string[]>([]);
  const catalog = useCustomerData<{ month: string | null; data: TocModel[] }>("/api/public/models");
  const models = catalog.data?.data ?? [];
  const model = models.find((item) => item.id === modelId);
  const shared = {
    loading: catalog.loading, error: catalog.error, month: catalog.data?.month ?? null,
    onRetry: catalog.reload, onNavigate: navigateCatalog,
  };

  useEffect(() => {
    document.title = `${model ? model.displayName + " 的能力与价格" : "模型广场"} | ${site.name}`;
  }, [model]);

  return (
    <div className="publicSite guestCatalog">
      <PublicHeader current="models" />
      <main className={modelId ? "modelDetailPage" : "workspaceContent"} ref={content} tabIndex={-1}>
        {modelId ? (
          <ModelDetailPage {...shared} model={model} returnSearch={catalogSearch(filters)} />
        ) : (
          <MarketplacePage {...shared} guest models={models} filters={filters} onFilters={updateFilters}
            selected={selected} onSelect={setSelected} />
        )}
      </main>
      <PublicFooter />
    </div>
  );
}
