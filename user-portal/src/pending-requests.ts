import type { Asset } from "./api";
import { openTabValue, PENDING_PREFIX, sealTabValue } from "./tab-access";

const operations = ["create", "image", "video", "asr"] as const;
type Operation = typeof operations[number];

// Deliberately list the form fields. Never persist headers, a raw request,
// the user's safety_identifier or a response body.
export type VideoDraft = {
  kind: "create";
  action: string;
  model: string;
  prompt: string;
  promptDocument?: string;
  assets?: Asset[];
  ratio: string;
  resolution: string;
  duration?: number;
  generateAudio: boolean;
  needsIdentifier: boolean;
};
export type TestDraft =
  | { kind: "image"; model: string; prompt: string; image?: string }
  | { kind: "video"; model: string; prompt: string; image?: string; duration?: number; needsIdentifier: boolean }
  | { kind: "asr"; model: string; url: string };
type Draft = VideoDraft | TestDraft;

export type Attempt = {
  draft: Draft;
  fingerprint: string;
  batchId: string;
  total: number;
  remaining: number;
  startedAt: number;
  restored?: boolean;
};
type State = { entries: Partial<Record<Operation, Attempt>>; warning?: string };
type Tab = { scope: string; signal: AbortSignal };

const memoryWarning = "浏览器无法保存未确认的请求。请留在本页，刷新后先核对任务和用量，避免重复计费。";
const mismatch = "与上次提交的参数或脱敏 ID 不一致，已停止发送。请核对原参数，如需新建请先放弃恢复。";

function hex(bytes: Uint8Array) {
  return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
}

export function newRequestId() {
  return hex(crypto.getRandomValues(new Uint8Array(16)));
}

// The remaining count is part of the key, so even a refresh between receiving
// an ID and recording progress can only replay that same item.
export function attemptKey(attempt: Attempt) {
  return `portal-${attempt.draft.kind}-${attempt.batchId}-${attempt.remaining}`;
}

export class PendingRequests {
  private state: State = { entries: {} };
  private listeners = new Set<() => void>();
  private revisions: Partial<Record<Operation, number>> = {};
  private memoryOnly = new Set<Operation>();
  constructor(private readonly tab?: Tab) {}

  snapshot = () => this.state;

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => { this.listeners.delete(listener); };
  };

  private update(kind: Operation, entry?: Attempt, warning = this.state.warning) {
    const entries = { ...this.state.entries };
    if (entry) entries[kind] = entry;
    else delete entries[kind];
    this.state = { entries, warning };
    this.listeners.forEach(listener => listener());
  }

  private context(kind: Operation) {
    return JSON.stringify([PENDING_PREFIX, this.tab?.scope, kind]);
  }

  async restore() {
    if (!this.tab) return;
    for (const kind of operations) {
      if (this.tab.signal.aborted) return;
      try {
        const raw = sessionStorage.getItem(PENDING_PREFIX + kind);
        if (!raw) continue;
        const item: Attempt = JSON.parse(await openTabValue(JSON.parse(raw), this.context(kind)));
        if (item?.draft?.kind !== kind || !/^[a-f0-9]{32}$/.test(item.batchId) ||
            !/^[a-f0-9]{64}$/.test(item.fingerprint) || !Number.isInteger(item.total) ||
            !Number.isInteger(item.remaining) || item.remaining < 1 || item.remaining > item.total ||
            item.total > (kind === "create" ? 8 : 1)) throw new Error();
        if (!this.tab.signal.aborted) this.update(kind, { ...item, restored: true });
      } catch {
        if (this.tab.signal.aborted) return;
        this.update(kind, undefined, "无法恢复上次的请求。请先核对任务和用量，避免重复提交。");
      }
    }
  }

  current(entry: Attempt) {
    return !this.tab?.signal.aborted && this.state.entries[entry.draft.kind] === entry;
  }

  clear(kind: Operation) {
    if (this.tab?.signal.aborted) return;
    this.revisions[kind] = (this.revisions[kind] ?? 0) + 1;
    this.memoryOnly.delete(kind);
    this.update(kind);
    if (this.tab) {
      try { sessionStorage.removeItem(PENDING_PREFIX + kind); }
      catch { this.update(kind, undefined, memoryWarning); }
    }
  }

  private async save(entry: Attempt) {
    if (!this.tab || !this.current(entry)) return;
    const kind = entry.draft.kind;
    if (!this.memoryOnly.has(kind)) {
      try {
        const sealed = await sealTabValue(JSON.stringify(entry), this.context(kind));
        // A new conversation, logout or navigation may have happened during encryption.
        if (this.current(entry)) sessionStorage.setItem(PENDING_PREFIX + kind, JSON.stringify(sealed));
        return;
      } catch { /* Keep the current request available in memory. */ }
    }
    if (!this.current(entry)) return;
    // Never restore a different batch if overwriting it failed. Within one
    // batch the older checkpoint is still safe because its keys are stable.
    if (entry.remaining === entry.total) {
      try { sessionStorage.removeItem(PENDING_PREFIX + kind); } catch { /* Storage blocked. */ }
    }
    this.update(kind, entry, memoryWarning);
  }

  async prepare(draft: Draft, identity: string, count = 1) {
    const { kind } = draft;
    const revision = this.revisions[kind];
    const previous = this.state.entries[kind];
    let fingerprint = identity;
    if (this.tab && !this.memoryOnly.has(kind)) {
      try {
        fingerprint = hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(identity))));
      } catch {
        // The unprocessed comparison string must never go into browser storage.
        if (previous) throw new Error("暂时无法核对上次的请求。请保留当前页面，稍后重试。");
        this.memoryOnly.add(kind);
      }
    }
    if (this.tab?.signal.aborted || this.revisions[kind] !== revision || this.state.entries[kind] !== previous)
      throw new DOMException("", "AbortError");
    if (previous?.fingerprint === fingerprint && previous.remaining === count) return previous;
    if (previous?.restored) throw new Error(mismatch);
    const entry = { draft, fingerprint, total: count, remaining: count, batchId: newRequestId(), startedAt: Date.now() };
    this.update(kind, entry);
    if (this.tab) await this.save(entry);
    return entry;
  }

  async acknowledge(entry: Attempt) {
    if (!this.current(entry)) return;
    if (entry.remaining === 1) {
      this.clear(entry.draft.kind);
      return;
    }
    const next = { ...entry, remaining: entry.remaining - 1 };
    this.update(entry.draft.kind, next);
    await this.save(next);
    return next;
  }
}
