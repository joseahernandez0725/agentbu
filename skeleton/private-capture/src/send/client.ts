/**
 * The send client of the Minimal_Page: one `fetch` to `POST {backend}/api/extension/captures` with the Extension_Token in an
 * `Authorization: Bearer` header. The token is never put in a URL, a log line, an error or a Firebase call; headers are never logged;
 * a failed response's body is never shown (the status alone decides the sentence). One call makes one request.
 */
import type { SendFailure, SendPayload, SendPort, SendResult } from "../ports";
export const EXTENSION_CAPTURES_PATH = "/api/extension/captures";
export interface SendClientOptions {
  /** The backend address, read at send time (it can change in settings). Empty means not configured. */
  backendUrl: () => string;
  /** The Extension_Token, read at send time. Empty means not configured. */
  token: () => string;
  fetchFn?: typeof fetch;
}
/** The status of a failed answer to one of the plain failures of Requirement 6.6. */
export function failureForStatus(status: number): SendFailure {
  if (status === 401) return "unauthorized";
  if (status === 403) return "forbidden";
  if (status === 429) return "rate-limited";
  if (status === 422 || status === 413) return "invalid";
  if (status >= 500) return "unreachable";
  return "unexpected";
}
export function endpoint(backendUrl: string): string | null {
  const base = backendUrl.trim().replace(/\/+$/, "");
  if (!/^https?:\/\/[^\s/]+/i.test(base)) return null;
  return `${base}${EXTENSION_CAPTURES_PATH}`;
}
export function createSendClient(options: SendClientOptions): SendPort {
  return {
    async send(payload: SendPayload): Promise<SendResult> {
      const url = endpoint(options.backendUrl());
      const token = options.token().trim();
      if (!url || !token) return { kind: "error", reason: "not-configured" };
      const doFetch = options.fetchFn ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
      let response: Response;
      try {
        response = await doFetch(url, {
          method: "POST",
          headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
          body: JSON.stringify(payload),
          credentials: "omit",
          referrerPolicy: "no-referrer",
        });
      } catch {
        return { kind: "error", reason: "unreachable" }; // the cause (and with it any URL or header) is dropped
      }
      if (response.status === 200 || response.status === 201) {
        try {
          const body: unknown = await response.json();
          const record = (body ?? {}) as { idea?: { title?: unknown }; discarded_count?: unknown; override_available?: unknown };
          if (record.idea && typeof record.idea.title === "string") return { kind: "saved", title: record.idea.title };
          if (typeof record.discarded_count === "number") return { kind: "discarded", overrideAvailable: record.override_available === true };
        } catch {
          /* falls through */
        }
        return { kind: "error", reason: "unexpected" };
      }
      return { kind: "error", reason: failureForStatus(response.status) };
    },
  };
}
