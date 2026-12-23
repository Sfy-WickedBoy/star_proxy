import { useCallback, useEffect, useRef, useState } from "react";
import { listRelayModels, type VideoModelOption, API_BASE_URL, authenticateApiKey, connectTool, EMBEDDED, type ToolConnection } from "./api";
import { PendingRequests } from "./pending-requests";
import { clearSelection, hasSelection, readSelection, saveSelection } from "./tab-access";

export type StudioKey = {
  id: string;
  name: string;
  keyPrefix: string;
  scope: "personal" | "enterprise";
  project?: string;
  availableYuan?: string;
  reviewRequired?: boolean;
  unavailableReason?: string | null;
};

type Workspace = { id: string; name: string; csrfToken: string; keys: StudioKey[] };
type Connected = {
  videos: VideoModelOption[];
  access: ToolConnection;
  pending: PendingRequests;
  safetyRequired: boolean;
  choice?: StudioKey;
  warning?: string;
};

function hasWorkspace() {
  if (!EMBEDDED) return false;
  try { return /(?:^|;\s*)toc_csrf=/.test(document.cookie); }
  catch { return false; }
}

async function loadWorkspace(signal: AbortSignal): Promise<Workspace | null> {
  if (!hasWorkspace()) return null;
  const options = { signal, credentials: "same-origin", cache: "no-store", redirect: "error" } as const;
  const response = await fetch("/api/customer/auth/session", options);
  if (response.status === 401) return null;
  if (!response.ok) throw new Error();
  const { account, csrfToken, authenticated } = await response.json();
  if (!authenticated || !account?.id || !csrfToken) throw new Error();
  const list = await fetch("/api/customer/studio/keys", options);
  if (!list.ok) throw new Error();
  const { keys, accountId } = await list.json();
  if (!Array.isArray(keys) || accountId !== account.id) throw new Error();
  const name = account.username || account.email || account.phoneMasked || "工作台用户";
  return { id: account.id, name, csrfToken, keys };
}

export function useStudioConnection() {
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [connected, setConnected] = useState<Connected | null>(null);
  const [phase, setPhase] = useState<"loading" | "ready" | "retry">(
    () => hasWorkspace() || hasSelection() ? "loading" : "ready",
  );
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const current = useRef<ToolConnection | null>(null);
  const cycle = useRef<AbortController | null>(null);

  const restart = useCallback((forget: boolean, notice = "") => {
    cycle.current?.abort();
    current.current?.close();
    current.current = null;
    if (forget) clearSelection();
    setWorkspace(null);
    setConnected(null);
    setBusy(false);
    setMessage(notice);
    setPhase(hasWorkspace() || hasSelection() ? "loading" : "ready");
    setRevision(n => n + 1);
  }, []);

  const connect = useCallback(async (input: StudioKey | string, owner: Workspace | null, remember: boolean,
    signal: AbortSignal, restoring = false) => {
    if (signal.aborted || current.current) return;
    const choice = typeof input === "string" ? undefined : input;
    if (choice && (!owner || choice.unavailableReason)) return;
    const candidate = typeof input === "string" ? input.trim() :
      { accountId: owner!.id, keyId: input.id, csrfToken: owner!.csrfToken };
    if (typeof candidate === "string" && (!candidate.startsWith("vap_live_") || candidate.length <= 12)) {
      if (restoring) clearSelection();
      setMessage("请输入完整的 vap_live_ API Key");
      setPhase("ready");
      return;
    }
    const access = connectTool(candidate, reason => {
      if (!signal.aborted && current.current === access) restart(true, reason);
    });
    current.current = access;
    setMessage("");
    setBusy(true);
    try {
      const session = await authenticateApiKey(access);
      if (signal.aborted) return;
      if (choice && session.apiKeyId !== choice.id) throw new Error("Key 已变更，请刷新后重选。");
      const videos = session.videoAccess === true
        ? (await listRelayModels(access)).filter(m => m.modality === "video").map(m => ({
          id: m.id, label: m.displayName, supportsUserIdentifier: m.capabilities.supportsUserIdentifier === true,
          mediaReferences: m.capabilities.video === true && m.capabilities.audio === true,
          resolutions: Array.isArray(m.capabilities.resolutions) ? m.capabilities.resolutions.map(String) : ["720p"],
          durationMax: Number(m.capabilities.durationMax) || 15,
        })) : [];
      if (signal.aborted) return;
      const saved = remember && await saveSelection(candidate, signal, restoring);
      if (signal.aborted) return;
      if (!remember) clearSelection();
      // The connection's numeric requestScope changes on reload. Bind drafts
      // to the revalidated server key ID and selection instead.
      const scope = JSON.stringify([import.meta.env.BASE_URL, API_BASE_URL, access.scope, session.apiKeyId]);
      const pending = new PendingRequests(saved ? { scope, signal } : undefined);
      if (restoring) await pending.restore();
      if (signal.aborted) return;
      setConnected({
        access, pending, choice, videos, safetyRequired: session.arkVideoSafetyRequired === true,
        warning: remember && !saved ? "浏览器限制了临时存储。本页可继续使用，刷新后需重新连接。" : undefined,
      });
      setPhase("ready");
    } catch (error) {
      if (signal.aborted) return;
      current.current = null;
      access.close();
      setMessage(restoring ? "暂时无法恢复连接，请稍后重试。" :
        error instanceof Error ? error.message : "暂时无法验证业务 Key，请稍后重试。");
      setPhase(restoring ? "retry" : "ready");
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }, [restart]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    cycle.current = controller;
    async function load() {
      await Promise.resolve();
      if (signal.aborted) return;
      let owner;
      try {
        owner = await loadWorkspace(signal);
      } catch {
        if (!signal.aborted) {
          setPhase("retry");
          setMessage("暂时无法读取工作台的业务 Key，请重试。");
        }
        return;
      }
      if (signal.aborted) return;
      setWorkspace(owner);
      if (hasSelection()) {
        try {
          const saved = await readSelection(!owner);
          if (signal.aborted) return;
          if (typeof saved === "string" && !owner) return connect(saved, null, true, signal, true);
          if (saved && typeof saved !== "string" && owner && saved.accountId === owner.id) {
            const key = owner.keys.find(k => k.id === saved.keyId);
            if (key && !key.unavailableReason) return connect(key, owner, true, signal, true);
            setMessage("上次选择的 Key 已不可用，请重新选择。");
          }
          clearSelection();
        } catch {
          if (signal.aborted) return;
          clearSelection();
          setMessage("无法读取上次的选择，请重新连接。");
        }
      }
      if (!signal.aborted) setPhase("ready");
    }
    void load();
    // Browser back/forward caches a live React tree, including its old key.
    // Revalidate the current tab selection before reusing any private view.
    const restore = (event: PageTransitionEvent) => { if (event.persisted) restart(false); };
    window.addEventListener("pageshow", restore);
    return () => {
      controller.abort();
      current.current?.close();
      current.current = null;
      window.removeEventListener("pageshow", restore);
    };
  }, [revision, connect, restart]);

  useEffect(() => {
    if (!connected?.videos.length) return;
    let closed = false;
    const check = async () => {
      if (closed || document.visibilityState !== "visible") return;
      try {
        const session = await authenticateApiKey(connected.access);
        if (!closed && !session.videoAccess) restart(true, "项目权限已更新，请重新连接。");
      } catch { /* Network failures do not grant new rights. */ }
    };
    const timer = window.setInterval(check, 60000);
    document.addEventListener("visibilitychange", check);
    return () => {
      closed = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [connected, restart]);

  useEffect(() => {
    if (!workspace) return;
    const refresh = async () => {
      const signal = cycle.current?.signal;
      if (!signal || signal.aborted || document.visibilityState !== "visible") return;
      try {
        const account = await loadWorkspace(signal);
        if (signal.aborted) return;
        if (!account || account.id !== workspace.id || account.csrfToken !== workspace.csrfToken) restart(true);
        else if (connected?.choice && !account.keys.some(k => k.id === connected.choice?.id && !k.unavailableReason))
          restart(true, "当前 Key 已不可用，请重新选择。");
        else setWorkspace(account);
      } catch { /* A temporary outage must not drop a working key. */ }
    };
    document.addEventListener("visibilitychange", refresh);
    return () => document.removeEventListener("visibilitychange", refresh);
  }, [connected, workspace, restart]);

  return {
    workspace, connected, phase, busy, message,
    retry: () => restart(false),
    disconnect: () => restart(true),
    select: (input: StudioKey | string, remember = true) => {
      if (cycle.current) void connect(input, workspace, remember, cycle.current.signal);
    },
  };
}
