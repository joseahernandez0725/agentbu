import { API_BASE_URL, BUSINESS_ID } from "../config";
import { loadDevice, tokenFor } from "../devices";
import type { Strings } from "../i18n";
import type {
  AppSetup,
  BusinessInfo,
  Capture,
  CaptureSubmitResult,
  ContentPost,
  DemoBusiness,
  GeneratedPost,
  Idea,
  Network,
  Profile,
} from "./types";

/** Values some error codes carry (the rate limit, the note length). Never text to show. */
export interface ErrorParams {
  limit?: unknown;
  retry_after_s?: unknown;
  max_chars?: unknown;
  /** Why a capture cannot be added as research (`research_not_eligible`). */
  reason?: unknown;
}
/**
 * An HTTP error from the API: the status, a stable `code` and its params. It carries no text for the owner;
 * `describeError` turns it into a sentence in the language of the app.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly currentStatus?: string;
  /** The server's stable error code (`photo_needs_note`, `rate_limited`, ...), or one derived from the status. */
  readonly code: string;
  readonly params: ErrorParams;
  constructor(status: number, code: string, params: ErrorParams = {}, currentStatus?: string) {
    super(code);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.params = params;
    this.currentStatus = currentStatus;
  }
}
/** The code for a failure that sent none, from its status. */
function codeFromStatus(status: number): string {
  if (status === 0) return "network";
  if (status === 401) return "unauthorized";
  if (status === 403) return "forbidden";
  if (status === 404) return "not_found";
  if (status === 429) return "rate_limited";
  return "generic";
}
/** "Try again in N minutes": from the API's `retry_after_s`, rounded up, at least one minute. */
function retryMinutes(retryAfterS: unknown): number {
  const seconds = typeof retryAfterS === "number" && retryAfterS > 0 ? retryAfterS : 3600;
  return Math.max(1, Math.ceil(seconds / 60));
}
/** The plain-language text of an error, in the language of `t`. Anything unknown gets the generic sentence. */
export function describeError(t: Strings, error: unknown): string {
  if (!(error instanceof ApiError)) return t.errors.generic;
  const e = t.errors;
  switch (error.code) {
    case "network":
      return e.network;
    case "unauthorized":
      return e.unauthorized;
    case "forbidden":
      return e.forbidden;
    case "rate_limited":
      return e.rateLimited(error.params.limit === "generations" ? "generations" : "captures", retryMinutes(error.params.retry_after_s));
    case "not_found":
      return e.notFound;
    case "conflict":
      return e.conflict;
    case "validation":
      return e.validation;
    case "override_not_allowed":
      return e.overrideNotAllowed;
    case "photo_not_accepted":
      return e.photoNotAccepted;
    case "photo_invalid":
      return e.photoInvalid;
    case "photo_too_large":
      return e.photoTooLarge;
    case "photo_needs_note":
      return e.photoNeedsNote;
    case "note_too_long":
      return typeof error.params.max_chars === "number" ? e.noteTooLong(error.params.max_chars) : e.validation;
    case "research_not_eligible":
      switch (error.params.reason) {
        case "photo":
          return e.researchPhoto;
        case "search_query":
          return e.researchSearchQuery;
        case "not_business":
          return e.researchNotBusiness;
        case "already_attached":
          return e.researchAlreadyAttached;
        default:
          return e.researchNotEligible;
      }
    case "ai_unavailable":
      return e.aiUnavailable;
    case "daily_limit_reached":
      return e.dailyLimitReached;
    case "style_pack_unavailable":
      return e.styleUnavailable;
    default:
      return e.generic;
  }
}

/**
 * One request. `token` is the token the caller chose for the business in `path`; it goes on writes only, and reads stay open and
 * never carry it. The one read that carries a token is `GET /me`, which passes it in `headers` itself.
 */
async function request<T>(path: string, init?: RequestInit, token = ""): Promise<T> {
  let res: Response;
  const method = (init?.method ?? "GET").toUpperCase();
  if (method === "GET") token = "";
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
    throw new ApiError(0, "network");
  }
  if (!res.ok) {
    let body: { current_status?: string; code?: unknown } & ErrorParams = {};
    try {
      body = (await res.json()) as typeof body;
    } catch {
      /* non-JSON error body: the code comes from the status */
    }
    const code = typeof body.code === "string" && body.code ? body.code : codeFromStatus(res.status);
    const { limit, retry_after_s, max_chars, reason } = body;
    throw new ApiError(res.status, code, { limit, retry_after_s, max_chars, reason }, body.current_status);
  }
  return (await res.json()) as T;
}

/** The token this device holds for a business ("" when none). */
const deviceToken = (businessId: string): string => tokenFor(loadDevice(BUSINESS_ID), businessId);

/**
 * API calls for one business. The id is a parameter so tests can use any value. Every write carries the token of THIS business
 * (`tokenOf(businessId)`) or none: the client has no other source of a token, so it cannot send one business's token to another's
 * routes (publishing spec, property P3).
 */
export function createApi(businessId: string = BUSINESS_ID, tokenOf: (businessId: string) => string = deviceToken) {
  const base = `/businesses/${encodeURIComponent(businessId)}`;
  const write = <T>(path: string, init: RequestInit) => request<T>(path, init, tokenOf(businessId));
  const post = <T>(path: string, body?: unknown) =>
    write<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
  return {
    submitCapture: (content: string, ownerOverride = false, origin?: { source_url: string; source_title: string }) =>
      post<CaptureSubmitResult>(`${base}/captures`, {
        content,
        owner_override: ownerOverride,
        // The link of private capture; without one the body is exactly what it always was.
        ...(origin?.source_url ? { source_url: origin.source_url, source_title: origin.source_title } : {}),
      }),
    submitPhoto: (photo: Blob, note: string, ownerOverride = false) => {
      const form = new FormData();
      form.append("photo", photo, "photo.jpg");
      form.append("note", note);
      form.append("owner_override", ownerOverride ? "true" : "false");
      return write<CaptureSubmitResult>(`${base}/captures/photo`, { method: "POST", body: form });
    },
    /** The post's photo as a file, ready for `navigator.share` (fetched before the tap, never inside it). */
    getPhotoFile: async (photoUrl: string): Promise<File> => {
      let res: Response;
      try {
        res = await fetch(photoSrc(photoUrl));
      } catch {
        throw new ApiError(0, "network");
      }
      if (!res.ok) throw new ApiError(res.status, codeFromStatus(res.status));
      return new File([await res.blob()], "photo.jpg", { type: "image/jpeg" });
    },
    getAppSetup: () => request<AppSetup>(`${base}/app`),
    getProfile: () => request<Profile>(`${base}/profile`),
    updateProfile: (profile: Profile) =>
      write<Profile>(`${base}/profile`, { method: "PUT", body: JSON.stringify(profile) }),
    listCaptures: () => request<Capture[]>(`${base}/captures`),
    listNetworks: () => request<Network[]>(`${base}/networks`),
    listIdeas: (status?: string) =>
      request<Idea[]>(`${base}/ideas${status ? `?status=${encodeURIComponent(status)}` : ""}`),
    rejectIdea: (ideaId: string) => post<Idea>(`${base}/ideas/${ideaId}/reject`),
    /** Adds one of the owner's research captures to a `new` idea; answers the idea with all its captures. */
    attachResearch: (ideaId: string, captureId: string) =>
      post<Idea>(`${base}/ideas/${ideaId}/captures`, { capture_id: captureId }),
    /** `languages` is sent only when the owner chose them (an industry with one language sends none). */
    generatePost: (ideaId: string, network: string, languages?: string[]) =>
      post<GeneratedPost>(
        `${base}/ideas/${ideaId}/generate`,
        languages === undefined ? { network } : { network, languages },
      ),
    getPost: (postId: string) => request<ContentPost>(`${base}/posts/${postId}`),
    /** A string edits the first language (`post_text`); an object edits the named languages (`texts`). */
    editPost: (postId: string, edit: string | Record<string, string>) =>
      write<ContentPost>(`${base}/posts/${postId}`, {
        method: "PUT",
        body: JSON.stringify(typeof edit === "string" ? { post_text: edit } : { texts: edit }),
      }),
    approvePost: (postId: string) => post<ContentPost>(`${base}/posts/${postId}/approve`),
    addSource: (captureId: string, url: string, title = "") =>
      post<Capture>(`${base}/captures/${captureId}/sources`, { sources: [{ url, title }] }),
    listPosts: (status?: string) =>
      request<ContentPost[]>(`${base}/posts${status ? `?status=${encodeURIComponent(status)}` : ""}`),
    /** The optional public link goes in the body only when there is one: a plain "mark as posted" sends no body. */
    markPosted: (postId: string, url?: string) =>
      post<ContentPost>(`${base}/posts/${postId}/post`, url ? { url } : undefined),
    /** Which business a pasted token belongs to. The candidate token goes to this route and to no other. */
    checkToken: (candidate: string) =>
      request<BusinessInfo>("/me", { headers: { Authorization: `Bearer ${candidate.trim()}` } }),
    /** The businesses the deployment declares as public demos (id and name; empty when none). */
    listDemoBusinesses: () => request<DemoBusiness[]>("/demo-businesses"),
  };
}

export type Api = ReturnType<typeof createApi>;

/** The address of a stored photo (`photo_url` is relative to the API base); `download` asks for an attachment. */
export function photoSrc(photoUrl: string, download = false): string {
  return `${API_BASE_URL}${photoUrl}${download ? "?download=1" : ""}`;
}
