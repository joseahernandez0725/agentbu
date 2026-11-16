/** The few settings kept in this browser (never a text). The token is write-only: it is saved, sent as a header, and never shown again. */
import type { StoragePort } from "./ports";
export const BACKEND_KEY = "pc.backend";
export const TOKEN_KEY = "pc.token";
/** `http(s)://host[:port][/path]`, nothing else. */
export function isValidBackend(value: string): boolean {
  return /^https?:\/\/[^\s/?#]+[^\s?#]*$/i.test(value.trim());
}
export function readBackend(storage: StoragePort, fallback: string): string {
  return storage.get(BACKEND_KEY) || fallback;
}
export function readToken(storage: StoragePort): string {
  return storage.get(TOKEN_KEY) ?? "";
}
export function hasToken(storage: StoragePort): boolean {
  return readToken(storage) !== "";
}
/** `localStorage` behind the port, or an in-memory map when storage is blocked (private modes, some embedded browsers). */
export function browserStorage(): StoragePort {
  const memory = new Map<string, string>();
  const ls = (() => {
    try {
      return globalThis.localStorage ?? null;
    } catch {
      return null;
    }
  })();
  return {
    get: (key) => {
      try { return ls ? ls.getItem(key) : (memory.get(key) ?? null); } catch { return memory.get(key) ?? null; }
    },
    set: (key, value) => {
      try { if (ls) { ls.setItem(key, value); return; } } catch { /* falls to memory */ }
      memory.set(key, value);
    },
    remove: (key) => {
      try { ls?.removeItem(key); } catch { /* ignore */ }
      memory.delete(key);
    },
  };
}
