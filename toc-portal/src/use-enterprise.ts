import { useState } from "react";
import type { CustomerApiKey, TocModel } from "./api";
import { useCustomerData } from "./use-customer-data";

type Usage = {
  model: string; calls: number; tokens: number | null; images: number | null;
  videoSeconds: number | null; audioSeconds: number | null; characters: number | null;
};
type Statement = {
  number: string | null; status: "estimated" | "confirmed" | "paid"; updatedAt: string;
  subtotalYuan: string; discountYuan: string; adjustmentYuan: string; totalYuan: string; pendingCount: number;
};
export type Project = {
  name: string; displayName: string; fullProject: boolean; keyCount: number; usage: Usage[]; statement: Statement | null;
};
export type Overview = {
  month: string; currentMonth: string; projects: Project[];
  arkKeyCount?: number;
  billing: { count: number; pendingCount: number; totalYuan: string | null; paidYuan: string | null; unpaidYuan: string | null };
};
export type Quota = Record<string, number | null> | null;
export type Details = {
  name: string; displayName: string; fullProject: boolean; month: string; keys: (CustomerApiKey & { quota: Quota })[];
  quota: Quota; usage: Usage[]; dailyUsage: Omit<Usage, "model">[]; nextBefore: number | null;
  models: (Pick<TocModel, "id" | "displayName" | "modality"> & { capabilities?: TocModel["capabilities"] })[] | null;
  logs: { id: number; keyId: string; requestId: string | null; createdAt: string; action: string;
    model: string | null; statusCode: number; durationMs: number }[];
};

export type Enterprise = NonNullable<ReturnType<typeof useEnterprise>>;

export function useEnterprise(enabled: boolean, selection: string) {
  const [month, setMonth] = useState("");
  const overview = useCustomerData<Overview>(enabled
    ? "/api/customer/enterprise/overview" + (month ? "?month=" + encodeURIComponent(month) : "")
    : null);
  const projects = overview.data?.projects;
  const project = projects?.find((p) => p.name === selection) ?? projects?.[0];
  const period = overview.data?.month;
  const path = project && period
    ? "/api/customer/enterprise/project?" + new URLSearchParams({ projectName: project.name, month: period })
    : null;
  const details = useCustomerData<Details>(path);

  function refresh() {
    overview.reload();
    details.reload();
  }

  return enabled ? {
    overview, project, details, path, refresh, month: period ?? month, setMonth,
  } : null;
}

// Catalog visibility does not imply permission to call a model. Published
// rates are for comparison only and the personal wallet ceiling never applies.
export function projectCatalog(publicModels: TocModel[], grants: Details["models"] | undefined): TocModel[] {
  const enabled = grants && new Map(grants.map((model) => [model.id, model]));
  const all = publicModels.map((model): TocModel => {
    const allowed = enabled?.get(model.id);
    enabled?.delete(model.id);
    return {
      ...model,
      projectAccess: enabled ? Boolean(allowed) : null,
      capabilities: allowed?.capabilities ?? model.capabilities,
      requestLimits: model.requestLimits && { ...model.requestLimits, maxReservationYuan: undefined },
    };
  });
  // The public catalog can be cached briefly. Keep newly authorized aliases
  // visible without inventing a price, vendor or capability.
  for (const model of enabled?.values() ?? []) {
    all.push({ ...model, manufacturer: null, capabilities: model.capabilities ?? {}, prices: [], projectAccess: true });
  }
  return all;
}
