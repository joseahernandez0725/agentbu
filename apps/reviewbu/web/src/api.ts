// The owner's calls. The token goes only in the Authorization header. The review and the replies are never written to a storage or a log.
import type { Lang } from "./strings";

export const REVIEW_MAX = 1500;
export const REPLY_MAX = 900;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export type Status = "open" | "seen" | "done";
export interface Reply {
  id: string;
  status: Status;
  summary: string;
  created_at: string;
  language: Lang;
  rating: number | null;
  review: string;
  own: boolean;
  demo: boolean;
  draft: string | null;
}
export interface DraftBody {
  review: string;
  rating?: number;
  reviewer_name?: string;
  language?: Lang;
  own_text?: string;
}
export type DraftResult =
  | { outcome: "drafted"; language: Lang; reply: Reply }
  | { outcome: "refused"; language: Lang; rules: string[] };
export type ApproveResult =
  | { outcome: "approved"; language: Lang; text: string }
  | { outcome: "refused"; language: Lang; rules: string[] };

export type FailureKind = "unauthorized" | "limit" | "too_many_open" | "conflict" | "invalid" | "unavailable";
export class ApiFailure extends Error {
  constructor(readonly kind: FailureKind, readonly retryAfterSeconds = 0) {
    super(kind);
  }
}

/** The business id of `?b=<uuid>`, or null. */
export function businessFromLocation(search: string): string | null {
  const value = new URLSearchParams(search).get("b");
  return value && UUID.test(value) ? value : null;
}

function failure(status: number, body: { code?: string } | null, headers: Headers): ApiFailure {
  if (status === 401 || status === 403 || status === 404) return new ApiFailure("unauthorized");
  if (status === 429) return new ApiFailure("limit", Number(headers.get("retry-after")) || 60);
  if (status === 409) return new ApiFailure(body?.code === "too_many_open" ? "too_many_open" : "conflict");
  if (status === 422) return new ApiFailure("invalid");
  return new ApiFailure("unavailable");
}

async function call<T>(businessId: string, token: string, path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/reviewbu/businesses/${businessId}/replies${path}`, {
      ...init,
      headers: { Authorization: `Bearer ${token}`, ...(init.body ? { "Content-Type": "application/json" } : {}) },
    });
  } catch {
    throw new ApiFailure("unavailable");
  }
  if (!response.ok) {
    let body: { code?: string } | null = null;
    try { body = await response.json(); } catch { /* no body */ }
    throw failure(response.status, body, response.headers);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export const listReplies = (b: string, token: string) => call<Reply[]>(b, token, "");
export const draftReply = (b: string, token: string, body: DraftBody) =>
  call<DraftResult>(b, token, "", { method: "POST", body: JSON.stringify(body) });
export const approveReply = (b: string, token: string, id: string, text: string) =>
  call<ApproveResult>(b, token, `/${id}/approve`, { method: "POST", body: JSON.stringify({ text }) });
export const deleteReply = (b: string, token: string, id: string) => call<void>(b, token, `/${id}`, { method: "DELETE" });
