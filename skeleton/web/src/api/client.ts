import { API_BASE_URL, BUSINESS_ID } from "../config";
import { getToken } from "../auth";
import type {
  AppSetup,
  Capture,
  CaptureSubmitResult,
  ContentPost,
  GeneratedPost,
  Idea,
  Network,
  Profile,
} from "./types";

/** An HTTP error from the API, carrying the status and a human-readable message. */
export class ApiError extends Error {
  readonly status: number;
  readonly currentStatus?: string;
  /** The server's stable error code (`photo_needs_note`, `rate_limited`, ...), when it sent one. */
  readonly code?: string;
  constructor(status: number, message: string, currentStatus?: string, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.currentStatus = currentStatus;
    this.code = code;
  }
}

const GENERIC_ERROR = "Something went wrong. Please try again.";
export const MISSING_TOKEN_MESSAGE = "Add your access token in Settings.";
export const FORBIDDEN_MESSAGE = "This token cannot do that.";

/** Plain "Try again in N minutes" for a 429, from the API's `limit` and `retry_after_s`. */
export function rateLimitMessage(limit: unknown, retryAfterS: unknown): string {
  const what = limit === "generations" ? "generations" : "captures";
  const seconds = typeof retryAfterS === "number" && retryAfterS > 0 ? retryAfterS : 3600;
  const minutes = Math.max(1, Math.ceil(seconds / 60));
  return `You reached the hourly limit for ${what}. Try again in ${minutes} ${
    minutes === 1 ? "minute" : "minutes"
  }.`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  // The token goes on writes only; reads stay open and never carry it.
  const method = (init?.method ?? "GET").toUpperCase();
  const token = method === "GET" ? "" : getToken();
  try {
    // A FormData body gets its multipart Content-Type (with the boundary) from the browser: never set it here.
    const json = !(init?.body instanceof FormData);
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        ...(json ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    let detail = GENERIC_ERROR;
    let currentStatus: string | undefined;
    let body: {
      detail?: unknown;
      current_status?: string;
      limit?: unknown;
      retry_after_s?: unknown;
      code?: unknown;
    } = {};
    try {
      body = (await res.json()) as typeof body;
      if (typeof body.detail === "string") detail = body.detail;
      currentStatus = body.current_status;
    } catch {
      /* non-JSON error body: keep the generic message */
    }
    if (res.status === 401) detail = MISSING_TOKEN_MESSAGE;
    else if (res.status === 403) detail = FORBIDDEN_MESSAGE;
    else if (res.status === 429) detail = rateLimitMessage(body.limit, body.retry_after_s);
    throw new ApiError(
      res.status,
      detail,
      currentStatus,
      typeof body.code === "string" ? body.code : undefined,
    );
  }
  return (await res.json()) as T;
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

/** API calls for one business. The id is a parameter so tests can use any value. */
export function createApi(businessId: string = BUSINESS_ID) {
  const base = `/businesses/${encodeURIComponent(businessId)}`;
  return {
    submitCapture: (content: string, ownerOverride = false) =>
      post<CaptureSubmitResult>(`${base}/captures`, { content, owner_override: ownerOverride }),
    submitPhoto: (photo: Blob, note: string, ownerOverride = false) => {
      const form = new FormData();
      form.append("photo", photo, "photo.jpg");
      form.append("note", note);
      form.append("owner_override", ownerOverride ? "true" : "false");
      return request<CaptureSubmitResult>(`${base}/captures/photo`, { method: "POST", body: form });
    },
    getAppSetup: () => request<AppSetup>(`${base}/app`),
    getProfile: () => request<Profile>(`${base}/profile`),
    updateProfile: (profile: Profile) =>
      request<Profile>(`${base}/profile`, { method: "PUT", body: JSON.stringify(profile) }),
    listCaptures: () => request<Capture[]>(`${base}/captures`),
    listNetworks: () => request<Network[]>(`${base}/networks`),
    listIdeas: (status?: string) =>
      request<Idea[]>(`${base}/ideas${status ? `?status=${encodeURIComponent(status)}` : ""}`),
    rejectIdea: (ideaId: string) => post<Idea>(`${base}/ideas/${ideaId}/reject`),
    /** `languages` is sent only when the owner chose them (an industry with one language sends none). */
    generatePost: (ideaId: string, network: string, languages?: string[]) =>
      post<GeneratedPost>(
        `${base}/ideas/${ideaId}/generate`,
        languages === undefined ? { network } : { network, languages },
      ),
    getPost: (postId: string) => request<ContentPost>(`${base}/posts/${postId}`),
    /** A string edits the first language (`post_text`); an object edits the named languages (`texts`). */
    editPost: (postId: string, edit: string | Record<string, string>) =>
      request<ContentPost>(`${base}/posts/${postId}`, {
        method: "PUT",
        body: JSON.stringify(typeof edit === "string" ? { post_text: edit } : { texts: edit }),
      }),
    approvePost: (postId: string) => post<ContentPost>(`${base}/posts/${postId}/approve`),
    addSource: (captureId: string, url: string, title = "") =>
      post<Capture>(`${base}/captures/${captureId}/sources`, { sources: [{ url, title }] }),
    markPosted: (postId: string) => post<ContentPost>(`${base}/posts/${postId}/post`),
  };
}

export type Api = ReturnType<typeof createApi>;

/** The address of a stored photo (`photo_url` is relative to the API base); `download` asks for an attachment. */
export function photoSrc(photoUrl: string, download = false): string {
  return `${API_BASE_URL}${photoUrl}${download ? "?download=1" : ""}`;
}
