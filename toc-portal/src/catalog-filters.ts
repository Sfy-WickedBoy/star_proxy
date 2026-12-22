import type { TocModel } from "./api";
import { modelBranding } from "./model-brand-icons";
import { capabilityLabels, catalogPricing, modalityLabels } from "./model-catalog";

export type CatalogFilters = {
  query: string;
  modality: TocModel["modality"] | "all";
  vendor: string;
  capability: string;
  priced: boolean;
  list: boolean;
  expanded: boolean;
};

export function readCatalogFilters(search: string): CatalogFilters {
  const params = new URLSearchParams(search);
  const modality = params.get("modality");
  return {
    query: params.get("q") ?? "",
    modality: modality === "text" || modality === "image" || modality === "video" ||
      modality === "audio" || modality === "embedding" ? modality : "all",
    vendor: params.get("vendor") ?? "",
    capability: params.get("capability") ?? "",
    priced: params.get("priced") === "1",
    list: params.get("layout") === "list",
    // Expansion belongs to the current history entry, not to shared catalog URLs.
    expanded: false,
  };
}

export function catalogSearch(filters: CatalogFilters) {
  const params = new URLSearchParams();
  const query = filters.query.trim();
  if (query && !/vap_live_|sk-|bearer\s/i.test(query)) params.set("q", query);
  if (filters.modality !== "all") params.set("modality", filters.modality);
  if (filters.vendor) params.set("vendor", filters.vendor);
  if (filters.capability) params.set("capability", filters.capability);
  if (filters.priced) params.set("priced", "1");
  if (filters.list) params.set("layout", "list");
  return params.size ? `?${params.toString()}` : "";
}

// Preserve the old detail URL and existing project grants without presenting a
// rolling compatibility ID as another fixed release.
export function listedModel(model: TocModel) {
  return !model.compatibilityOnly || model.projectAccess === true;
}

function compactName(value: string) {
  return value.toLowerCase().replace(/[\s._-]+/g, "");
}

export function catalogItem(model: TocModel) {
  const brand = modelBranding(model);
  const vendor = brand?.label || model.manufacturer?.trim() || "其他厂商";
  const capabilities = capabilityLabels(model);
  const features = capabilities.filter((label) => !/\d/.test(label));
  const searchable = [model.id, model.displayName, compactName(model.id), compactName(model.displayName),
    model.releaseDate && "标准版", model.releaseDate, compactName(model.releaseDate ?? ""),
    vendor, model.manufacturer, modalityLabels[model.modality], ...capabilities]
    .join(" ").toLocaleLowerCase();
  return { model, brand, vendor, searchable, features };
}

export function filterCatalog(catalog: ReturnType<typeof catalogItem>[], filters: CatalogFilters) {
  const terms = filters.query.toLocaleLowerCase().trim().split(/\s+/).map((term) => [term, compactName(term) || term]);
  return catalog.filter(({ model, vendor, searchable, features }) =>
    (filters.modality === "all" || model.modality === filters.modality) &&
    (!filters.vendor || vendor === filters.vendor) &&
    (!filters.capability || features.includes(filters.capability)) &&
    (!filters.priced || catalogPricing(model).kind !== "unavailable") &&
    terms.every(([term, compact]) => searchable.includes(term) || searchable.includes(compact)));
}
