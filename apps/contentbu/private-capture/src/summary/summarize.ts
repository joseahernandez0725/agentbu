/**
 * The summary step. Pure orchestration over ports: which model may run (`chooseSummaryMode`), at most two attempts, the Honest_Summary_Check,
 * a timeout, a Cancel, and the trimmed original as the Note whenever nothing can be trusted.
 *
 * - Device ready: the device-only model, whatever the cloud switch says. Nothing reaches the network.
 * - Device not ready: the owner is asked first. Only after a yes is the region read from Remote Config; the cloud is used only if the
 *   region allows it, otherwise the original text.
 * - The first attempt that fails honesty is retried once with a line added to the instruction. A thrown error, a timeout, an empty answer
 *   or a safety block gives the original at once (no second call).
 */
import { chooseSummaryMode, readConsent, type CloudConsent } from "../privacy/cloud";
import type { ClockPort, RemotePort, StoragePort, SummaryMode, SummaryModelPort } from "../ports";
import type { DeviceState } from "../types";
import { isHonest } from "./honesty";
import { buildSummaryTurn, DEFAULT_SUMMARY_INSTRUCTIONS, summaryInstruction } from "./prompt";
import { NOTE_LIMIT, trimOriginal } from "./trim";
export const SUMMARY_TIMEOUT_MS = 60_000;
/** Why the Note is the original text. */
export type OriginalReason =
  | "no-model" // the device model cannot run here and there is no cloud summary
  | "model-not-ready" // the device model is downloading or not downloaded, and there is no cloud summary
  | "region" // the region parameter does not allow the cloud summary, or it could not be read
  | "cancelled"
  | "timeout"
  | "model-error" // a thrown error, a safety block, an answer from the wrong place
  | "empty"
  | "not-honest"; // the summary held a number the text does not
export type SummaryOutcome =
  | { kind: "summary"; note: string; source: "device" | "cloud"; calls: number }
  | { kind: "original"; note: string; reason: OriginalReason; calls: number }
  /** The owner must answer the cloud question before anything runs. No model has been called. */
  | { kind: "needs-consent" };
export interface SummaryDeps {
  model: SummaryModelPort;
  /** Absent: this copy has no Firebase setup, so there is no cloud to ask about. */
  remote: RemotePort | null;
  storage: StoragePort;
  clock: ClockPort;
  /** Device state now (the flow passes what it detected). */
  deviceState: () => DeviceState;
  timeoutMs?: number;
  /** Told which model is about to run, so the screen can say "on this computer" or "in the cloud" while it works. */
  onMode?: (mode: "device" | "cloud") => void;
}
/** A cancel switch the caller flips. */
export interface CancelToken {
  readonly cancelled: boolean;
  onCancel(listener: () => void): void;
}
export function makeCancelToken(): CancelToken & { cancel(): void } {
  const listeners: (() => void)[] = [];
  let cancelled = false;
  return {
    get cancelled() { return cancelled; },
    onCancel(listener) { if (cancelled) listener(); else listeners.push(listener); },
    cancel() { if (cancelled) return; cancelled = true; for (const l of listeners) l(); },
  };
}
const original = (text: string, reason: OriginalReason, calls: number): SummaryOutcome => ({ kind: "original", note: trimOriginal(text), reason, calls });
type Raced =
  | { tag: "ok"; value: { text: string; ranOn: "device" | "cloud" } }
  | { tag: "failed" }
  | { tag: "timeout" }
  | { tag: "cancelled" };
export async function summarize(
  deps: SummaryDeps,
  text: string,
  cancel: CancelToken = makeCancelToken(),
): Promise<SummaryOutcome> {
  const device = deps.deviceState();
  const consent: CloudConsent = readConsent(deps.storage);
  let request: SummaryMode = { mode: "device" };
  let instructions = DEFAULT_SUMMARY_INSTRUCTIONS;
  if (device !== "available") {
    // Whether a cloud call is even possible is decided before any model is built or any request is made.
    const noModel: OriginalReason = device === "unavailable" ? "no-model" : "model-not-ready";
    if (consent === "off" || !deps.remote) return original(text, noModel, 0);
    // Ask the owner first: nothing is requested from Google (not even Remote Config) before the owner has said yes.
    if (consent === "unasked") return { kind: "needs-consent" };
    const remote = await Promise.race([deps.remote.load(), whenCancelled(cancel)]);
    if (remote === "cancelled") return original(text, "cancelled", 0);
    if (chooseSummaryMode({ device, regionAllowed: remote.regionAllowed, consent }) !== "cloud") return original(text, "region", 0);
    request = { mode: "cloud", modelId: remote.modelId };
    instructions = remote.instructions;
  }
  deps.onMode?.(request.mode);
  const clock = deps.clock;
  let timer: unknown;
  const timeout = new Promise<Raced>((resolve) => {
    timer = clock.setTimeout(() => resolve({ tag: "timeout" }), deps.timeoutMs ?? SUMMARY_TIMEOUT_MS);
  });
  const cancelled = whenCancelled(cancel).then((): Raced => ({ tag: "cancelled" }));
  try {
    let dishonest = false;
    let calls = 0;
    for (let attempt = 1; attempt <= 2; attempt += 1) {
      calls += 1;
      const call: Promise<Raced> = deps.model
        .summarize(request, buildSummaryTurn(text), summaryInstruction(instructions, attempt === 2))
        .then((value): Raced => ({ tag: "ok", value }), (): Raced => ({ tag: "failed" }));
      const answer = await Promise.race([call, timeout, cancelled]);
      if (answer.tag === "cancelled") return original(text, "cancelled", calls);
      if (answer.tag === "timeout") return original(text, "timeout", calls);
      if (answer.tag === "failed") return original(text, "model-error", calls);
      // The device request must be answered by the device. The reverse cannot be asked for.
      if (request.mode === "device" && answer.value.ranOn !== "device") return original(text, "model-error", calls);
      const note = typeof answer.value.text === "string" ? answer.value.text.trim() : "";
      if (!note) return original(text, "empty", calls);
      dishonest = note.length > NOTE_LIMIT || !isHonest(note, text);
      if (!dishonest) return { kind: "summary", note, source: answer.value.ranOn, calls };
    }
    return original(text, "not-honest", calls);
  } finally {
    clock.clearTimeout(timer);
  }
}
/** Resolves with `"cancelled"` as soon as the token is flipped; never otherwise. */
function whenCancelled(cancel: CancelToken): Promise<"cancelled"> {
  return new Promise((resolve) => cancel.onCancel(() => resolve("cancelled")));
}
