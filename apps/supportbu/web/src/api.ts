// The page talks to the API on its own origin (`/api`): the base's CORS allows only Authorization and Content-Type, so the App Check
// and judges' code headers cannot cross origins. The judges' code is held by the caller in memory and sent only when one was entered.

export type Mode = "demo" | "live";
export type Role = "customer" | "assistant";
export interface Turn { role: Role; text: string }
export interface Option { id: string; label: string }
export interface Preview { summary: string; job: string; area: string; when: string; name: string; contact: string; language: string; demo: boolean }
export interface BusinessInfo {
  name: string; phone: string | null; website: string | null; email: string | null;
  services: string[]; hours: string[]; areas: string[]; mode: Mode; languages: string[]; max_customer_turns: number; max_turn_chars: number;
}
export interface Reply {
  reply: string; language: "en" | "es"; mode: Mode; done: boolean; sent: boolean | null; turns_left: number; options: Option[]; preview: Preview | null;
}
export interface OwnerRequest {
  id: string; status: "open" | "seen" | "done"; summary: string; created_at: string;
  job: string | null; area: string | null; when: string | null; name: string | null; phone: string | null; email: string | null;
  language: "en" | "es"; demo: boolean; incomplete: boolean;
}

export type ApiError =
  | { kind: "not_found" }
  | { kind: "rate_limited"; retryAfterS: number }
  | { kind: "too_long" }
  | { kind: "unauthorized" }
  | { kind: "conflict" }
  | { kind: "unavailable"; code: string };

export class ApiFailure extends Error {
  constructor(readonly error: ApiError) { super(error.kind); }
}

export interface PublicHeaders { appCheckToken?: string | null; judgesCode?: string | null }

export function publicHeaders({ appCheckToken, judgesCode }: PublicHeaders): Record<string, string> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (appCheckToken) headers["X-Firebase-AppCheck"] = appCheckToken;
  if (judgesCode && judgesCode.trim()) headers["X-Judges-Code"] = judgesCode.trim();
  return headers;
}

async function failure(response: Response): Promise<ApiFailure> {
  let code = "";
  try { code = String(((await response.json()) as { code?: unknown }).code ?? ""); } catch { /* no body */ }
  if (response.status === 404) return new ApiFailure({ kind: "not_found" });
  if (response.status === 429) return new ApiFailure({ kind: "rate_limited", retryAfterS: Number(response.headers.get("Retry-After") ?? 60) || 60 });
  if (response.status === 413 || response.status === 422) return new ApiFailure({ kind: "too_long" });
  if (response.status === 401 || response.status === 403) return new ApiFailure({ kind: "unauthorized" });
  if (response.status === 409) return new ApiFailure({ kind: "conflict" });
  return new ApiFailure({ kind: "unavailable", code: code || String(response.status) });
}

async function call<T>(fetcher: typeof fetch, url: string, init: RequestInit): Promise<T> {
  let response: Response;
  try { response = await fetcher(url, init); } catch { throw new ApiFailure({ kind: "unavailable", code: "network" }); }
  if (!response.ok) throw await failure(response);
  return (await response.json()) as T;
}

const publicBase = (businessId: string) => `/api/public/businesses/${encodeURIComponent(businessId)}/supportbu`;

/** The public facts, in `language`: the server shows a fact stored as "English / Spanish" in that language only. */
export function getInfo(businessId: string, language: "en" | "es", headers: PublicHeaders, fetcher: typeof fetch = fetch): Promise<BusinessInfo> {
  return call(fetcher, `${publicBase(businessId)}?language=${language}`, { method: "GET", headers: publicHeaders(headers) });
}

export function converse(
  businessId: string, body: { language: "en" | "es"; turns: Turn[]; choices: string[] }, headers: PublicHeaders, fetcher: typeof fetch = fetch,
): Promise<Reply> {
  return call(fetcher, `${publicBase(businessId)}/conversation`, { method: "POST", headers: publicHeaders(headers), body: JSON.stringify(body) });
}

/** The tokenless demo view: four invented requests from the server's constants, never rows. No Authorization header, no cookie. */
export function listDemoRequests(businessId: string, fetcher: typeof fetch = fetch): Promise<OwnerRequest[]> {
  return call(fetcher, `/api/supportbu/businesses/${encodeURIComponent(businessId)}/demo-requests`, { method: "GET", credentials: "omit" });
}

const ownerBase = (businessId: string) => `/api/supportbu/businesses/${encodeURIComponent(businessId)}/requests`;
const ownerHeaders = (token: string) => ({ Authorization: `Bearer ${token}` });

export function listRequests(businessId: string, token: string, status: string | null, fetcher: typeof fetch = fetch): Promise<OwnerRequest[]> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return call(fetcher, `${ownerBase(businessId)}${query}`, { method: "GET", headers: ownerHeaders(token) });
}

export function markRequest(businessId: string, token: string, id: string, status: "seen" | "done", fetcher: typeof fetch = fetch): Promise<OwnerRequest> {
  return call(fetcher, `${ownerBase(businessId)}/${encodeURIComponent(id)}/${status}`, { method: "POST", headers: ownerHeaders(token) });
}

/**
 * The public demo business the build was given (`VITE_DEMO_BUSINESS_ID`, read by `deploy/build_static.sh` from `PUBLIC_BUSINESS_IDS`
 * in `deploy/service.env.yaml`), or null when there is none or it is not an id. The id is never written in the source.
 */
export function demoBusinessFromEnv(value: string | undefined): string | null {
  const id = (value ?? "").trim();
  return /^[0-9a-fA-F-]{36}$/.test(id) ? id : null;
}

/** The business id of the link (`?b=<id>`), or null. Only the shape is checked here; the server answers 404 for anything not public. */
export function businessFromLocation(search: string): string | null {
  const value = new URLSearchParams(search).get("b");
  return value && /^[0-9a-fA-F-]{36}$/.test(value) ? value : null;
}
