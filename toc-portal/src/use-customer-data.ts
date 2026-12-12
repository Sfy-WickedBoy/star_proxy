import { useEffect, useState } from "react";
import { customerApi } from "./api";
import { friendlyError } from "./portal-utils";

type Result<T> = { path: string; version: number; data?: T; error?: string };

// Each consumer is scoped to the authenticated workspace. Never render the
// previous request's results under newly selected filters.
export function useCustomerData<T>(path: string | null) {
  const [version, setVersion] = useState(0);
  const [result, setResult] = useState<Result<T> | null>(null);
  const current = result?.path === path && result.version === version ? result : null;

  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const { signal } = controller;
    void Promise.resolve().then(async () => {
      if (signal.aborted) return;
      try {
        const data = await customerApi<T>(path, { signal });
        if (!signal.aborted) setResult({ path, version, data });
      } catch (error) {
        if (!signal.aborted) setResult({ path, version, error: friendlyError(error, "加载失败，请稍后重试。") });
      }
    });
    return () => controller.abort();
  }, [path, version]);

  return {
    data: current?.data,
    loading: Boolean(path && !current),
    error: current?.error ?? "",
    reload: () => setVersion((previous) => previous + 1),
  };
}
