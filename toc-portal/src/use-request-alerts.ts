import { useEffect, useState } from "react";
import { customerApi } from "./api";

// Poll just the count. Reading it must not keep an idle session alive.
export function useRequestAlerts(space: "enterprise" | "personal" | null) {
  const [version, setVersion] = useState(0);
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (!space) return;
    const controller = new AbortController();
    const signal = controller.signal;
    let pending = false;
    async function check() {
      if (pending || signal.aborted || document.hidden) return;
      pending = true;
      try {
        const data = await customerApi<{ unread: number }>("/api/customer/key-requests?space=" + space + "&summary=true", {
          signal, headers: { "X-Workspace-Poll": "1" },
        });
        if (!signal.aborted) setCount(data.unread || 0);
      } catch { /* Opening the panel offers an explicit retry. */ }
      finally { pending = false; }
    }
    void Promise.resolve().then(check);
    const timer = window.setInterval(check, 60000);
    document.addEventListener("visibilitychange", check);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [version, space]);
  return { count, refresh: () => setVersion((v) => v + 1) };
}
