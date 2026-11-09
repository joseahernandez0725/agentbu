import { API_BASE_URL, BUSINESS_ID } from "../config";
import type {
  Capture,
  CaptureSubmitResult,
  ContentPost,
  GeneratedPost,
  Idea,
  Network,
} from "./types";

/** An HTTP error from the API, carrying the status and a human-readable message. */
export class ApiError extends Error {
  readonly status: number;
  readonly currentStatus?: string;
  constructor(status: number, message: string, currentStatus?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.currentStatus = currentStatus;
  }
}

const GENERIC_ERROR = "Something went wrong. Please try again.";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    let detail = GENERIC_ERROR;
    let currentStatus: string | undefined;
    try {
      const body = (await res.json()) as { detail?: unknown; current_status?: string };
      if (typeof body.detail === "string") detail = body.detail;
      currentStatus = body.current_status;
    } catch {
      /* non-JSON error body: keep the generic message */
    }
    throw new ApiError(res.status, detail, currentStatus);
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
    listCaptures: () => request<Capture[]>(`${base}/captures`),
    listNetworks: () => request<Network[]>(`${base}/networks`),
    listIdeas: (status?: string) =>
      request<Idea[]>(`${base}/ideas${status ? `?status=${encodeURIComponent(status)}` : ""}`),
    rejectIdea: (ideaId: string) => post<Idea>(`${base}/ideas/${ideaId}/reject`),
    generatePost: (ideaId: string, network: string) =>
      post<GeneratedPost>(`${base}/ideas/${ideaId}/generate`, { network }),
    getPost: (postId: string) => request<ContentPost>(`${base}/posts/${postId}`),
    editPost: (postId: string, postText: string) =>
      request<ContentPost>(`${base}/posts/${postId}`, {
        method: "PUT",
        body: JSON.stringify({ post_text: postText }),
      }),
    approvePost: (postId: string) => post<ContentPost>(`${base}/posts/${postId}/approve`),
    markPosted: (postId: string) => post<ContentPost>(`${base}/posts/${postId}/post`),
  };
}

export type Api = ReturnType<typeof createApi>;
