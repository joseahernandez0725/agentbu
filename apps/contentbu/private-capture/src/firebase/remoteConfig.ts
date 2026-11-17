/**
 * Remote Config: the cloud model id, the summary instructions and the region switch, without a release. Defaults live in code and
 * every fetched value is validated; a failed or slow fetch gives the defaults and `regionAllowed = false` (fails closed), and never
 * throws. Fetching makes network requests, so this is called only when a cloud decision is needed (never for the filter, and never
 * when the device model can summarize).
 *
 * The template serves `cloud_summary_allowed = true`, with a condition on Country/Region (the EEA countries, CH and GB) that serves
 * `false`. The decision is IP-based, so it is a best effort.
 */
import type { PrivateCaptureConfig } from "../config";
import type { RemotePort, RemoteSettings } from "../ports";
import { DEFAULT_SUMMARY_INSTRUCTIONS } from "../summary/prompt";
import { getDefaultApp } from "./lazy";
/** Chosen in task 1: `gemini-3.8-flash` answered 500 "high demand" after 17 s, `gemini-3.5-flash-lite` worked. */
export const DEFAULT_CLOUD_MODEL = "gemini-3.5-flash-lite";
export const MODEL_ID_PATTERN = /^gemini-[a-z0-9.-]{1,64}$/;
export const MAX_INSTRUCTION_CHARS = 2000;
export const FETCH_TIMEOUT_MS = 8000;
export const DEFAULT_REMOTE: RemoteSettings = {
  modelId: DEFAULT_CLOUD_MODEL,
  instructions: DEFAULT_SUMMARY_INSTRUCTIONS,
  regionAllowed: false,
};
export function validModelId(value: unknown): value is string {
  return typeof value === "string" && MODEL_ID_PATTERN.test(value);
}
export function validInstructions(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0 && value.length <= MAX_INSTRUCTION_CHARS;
}
/** Raw values as Remote Config returns them (strings), or anything at all. Invalid values become the defaults. */
export function resolveRemote(raw: { model_name?: unknown; summary_instructions?: unknown; cloud_summary_allowed?: unknown }): RemoteSettings {
  return {
    modelId: validModelId(raw.model_name) ? raw.model_name : DEFAULT_REMOTE.modelId,
    instructions: validInstructions(raw.summary_instructions) ? raw.summary_instructions : DEFAULT_REMOTE.instructions,
    regionAllowed: raw.cloud_summary_allowed === true || raw.cloud_summary_allowed === "true",
  };
}
/** The Firebase implementation. The SDK is imported inside `load`, so nothing is loaded until it is needed. Only a successful fetch is kept for the page. */
export function createFirebaseRemote(config: PrivateCaptureConfig, timeoutMs: number = FETCH_TIMEOUT_MS): RemotePort {
  let fetched: RemoteSettings | null = null;
  async function attempt(): Promise<RemoteSettings | null> {
    try {
      const [app, sdk] = await Promise.all([getDefaultApp(config), import("firebase/remote-config")]);
      const rc = sdk.getRemoteConfig(app);
      rc.settings.minimumFetchIntervalMillis = import.meta.env?.DEV ? 0 : 3_600_000;
      rc.settings.fetchTimeoutMillis = timeoutMs;
      rc.defaultConfig = {
        model_name: DEFAULT_REMOTE.modelId,
        summary_instructions: DEFAULT_REMOTE.instructions,
        cloud_summary_allowed: "false",
      };
      await sdk.fetchAndActivate(rc);
      return resolveRemote({
        model_name: sdk.getValue(rc, "model_name").asString(),
        summary_instructions: sdk.getValue(rc, "summary_instructions").asString(),
        cloud_summary_allowed: sdk.getValue(rc, "cloud_summary_allowed").asString(),
      });
    } catch {
      return null;
    }
  }
  return {
    async load() {
      if (fetched) return fetched;
      let timer: ReturnType<typeof setTimeout> | undefined;
      const timeout = new Promise<null>((resolve) => {
        timer = setTimeout(() => resolve(null), timeoutMs);
      });
      try {
        fetched = await Promise.race([attempt(), timeout]);
      } finally {
        clearTimeout(timer);
      }
      return fetched ?? DEFAULT_REMOTE;
    },
  };
}
