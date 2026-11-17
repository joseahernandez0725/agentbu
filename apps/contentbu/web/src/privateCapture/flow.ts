import {
  browserStorage,
  CaptureFlow,
  createFirebaseDevice,
  createFirebaseRemote,
  createFirebaseSummarizer,
  type DeviceModelPort,
  type PrivateCaptureConfig,
  type RemotePort,
  type SendFailure,
  type SendPort,
  type StoragePort,
  type SummaryModelPort,
} from "private-capture";
import type { Api } from "../api/client";
import { ApiError } from "../api/client";
/** What the PWA's own error says, as one of the plain failures of the module. */
export function failureFor(error: unknown): SendFailure {
  if (!(error instanceof ApiError)) return "unexpected";
  switch (error.code) {
    case "unauthorized":
      return "unauthorized";
    case "forbidden":
      return "forbidden";
    case "rate_limited":
      return "rate-limited";
    case "validation":
    case "override_not_allowed":
      return "invalid";
    case "network":
      return "unreachable";
    default:
      return error.status >= 500 ? "unreachable" : "unexpected";
  }
}
/**
 * The send of private capture inside the PWA: the PWA's own client, its PWA_Token and its own route. The text is not put in any
 * query or mutation cache: it goes through this call and the answer (an idea's title) comes back.
 */
export function pwaSend(api: Api): SendPort {
  return {
    async send(payload, options) {
      try {
        const result = await api.submitCapture(payload.content, options?.ownerOverride ?? false, {
          source_url: payload.source_url,
          source_title: payload.source_title,
        });
        if (result.idea) return { kind: "saved", title: result.idea.title };
        return { kind: "discarded", overrideAvailable: result.override_available === true };
      } catch (error) {
        return { kind: "error", reason: failureFor(error) };
      }
    },
  };
}
export interface FlowParts {
  api: Api;
  config: PrivateCaptureConfig;
  clearText: () => void;
  extraTerms: () => readonly string[];
  /** Tests replace the Firebase ports and the storage. */
  overrides?: { device?: DeviceModelPort; model?: SummaryModelPort; remote?: RemotePort | null; storage?: StoragePort };
}
export function createPrivateFlow(parts: FlowParts): CaptureFlow {
  const storage = parts.overrides?.storage ?? browserStorage();
  return new CaptureFlow({
    device: parts.overrides?.device ?? createFirebaseDevice(parts.config),
    ui: { clearText: parts.clearText },
    extraTerms: parts.extraTerms,
    summary: {
      model: parts.overrides?.model ?? createFirebaseSummarizer(parts.config),
      remote: parts.overrides && "remote" in parts.overrides ? parts.overrides.remote ?? null : createFirebaseRemote(parts.config),
      storage,
    },
    send: pwaSend(parts.api),
  });
}
export { browserStorage };
