/** The `pwa` access token: entered once in Settings and kept in this browser only. */
const KEY = "contentbu.pwa-token";

function storage(): Storage | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}

export function getToken(): string {
  return storage()?.getItem(KEY) ?? "";
}

export function setToken(token: string): void {
  const s = storage();
  if (!s) return;
  const clean = token.trim();
  if (clean) s.setItem(KEY, clean);
  else s.removeItem(KEY);
}

/** A masked form for display; the full token is never rendered back. */
export function maskToken(token: string): string {
  if (!token) return "";
  return token.length <= 8 ? "••••" : `${token.slice(0, 4)}••••${token.slice(-4)}`;
}
