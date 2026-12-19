// Account-based access remembers only a selection. A manual key is never
// saved in clear text. Browser storage can be unavailable in private windows.
const STORAGE = "star-studio:selection:v1";
const LEGACY = "avatar-studio:api-key";

export type Choice = { accountId: string; keyId: string };
export type TabAccess = Choice | string;

export function clearSelection() {
  try {
    sessionStorage.removeItem(STORAGE);
    sessionStorage.removeItem(LEGACY);
  } catch { /* Memory-only mode. */ }
}

export function hasSelection() {
  try { return Boolean(sessionStorage.getItem(STORAGE) || sessionStorage.getItem(LEGACY)); }
  catch { return false; }
}

// IndexedDB stores one non-extractable, random wrapping key per origin. Only
// sessionStorage holds the ciphertext, and only for manual entry. This cannot
// protect a running page from malicious same-origin JavaScript.
async function wrappingKey(): Promise<CryptoKey> {
  const candidate = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  return new Promise((resolve, reject) => {
    const open = indexedDB.open("star-studio-device", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("keys");
    open.onerror = open.onblocked = () => reject(new Error("无法使用浏览器存储"));
    open.onsuccess = () => {
      const db = open.result;
      try {
        const tx = db.transaction("keys", "readwrite");
        const store = tx.objectStore("keys");
        const read = store.get("manual");
        read.onsuccess = () => { if (!read.result) store.put(candidate, "manual"); };
        tx.oncomplete = () => resolve(read.result || candidate);
        tx.onabort = () => reject(tx.error);
      } catch (error) { reject(error); }
      finally { db.close(); }
    };
  });
}

export async function saveSelection(access: TabAccess, signal: AbortSignal) {
  try {
    let value;
    if (typeof access === "string") {
      const iv = crypto.getRandomValues(new Uint8Array(12));
      const encrypted = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await wrappingKey(),
        new TextEncoder().encode(access));
      value = { iv: Array.from(iv), encrypted: Array.from(new Uint8Array(encrypted)) };
    } else {
      value = { accountId: access.accountId, keyId: access.keyId };
    }
    if (signal.aborted) return false;
    sessionStorage.setItem(STORAGE, JSON.stringify(value));
    sessionStorage.removeItem(LEGACY);
    return true;
  } catch {
    if (!signal.aborted) clearSelection();
    return false;
  }
}

export async function readSelection(allowManual: boolean): Promise<TabAccess | null> {
  const raw = sessionStorage.getItem(STORAGE);
  if (!raw) return allowManual ? sessionStorage.getItem(LEGACY)?.trim() || null : null;
  const value = JSON.parse(raw);
  if (typeof value?.accountId === "string" && typeof value.keyId === "string") {
    return { accountId: value.accountId, keyId: value.keyId };
  }
  if (!allowManual) return null;
  const decrypted = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: new Uint8Array(value.iv) }, await wrappingKey(), new Uint8Array(value.encrypted),
  );
  return new TextDecoder().decode(decrypted);
}
