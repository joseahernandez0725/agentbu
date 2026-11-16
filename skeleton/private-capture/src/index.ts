/** Public entry of the private-capture module. The PWA and the minimal page import from here only. */
export { CaptureFlow, TRANSITIONS } from "./flow";
export type { FlowState, FlowKind, FlowDeps } from "./flow";
export { Ledger } from "./privacy/ledger";
export { localVerdict } from "./filter/localRules";
export { detectDeviceState } from "./device/availability";
export type { DeviceModelPort, UiPort, StoragePort } from "./ports";
export type { DeviceState, FilterMode, LedgerSnapshot, ModeReport, SummarySource, Verdict } from "./types";
export { summarize, makeCancelToken } from "./summary/summarize";
export type { SummaryDeps, SummaryOutcome, OriginalReason } from "./summary/summarize";
export { isHonest, invented, writtenNumbers, digitRuns } from "./summary/honesty";
export { trimOriginal, NOTE_LIMIT } from "./summary/trim";
export { cloudAllowed, chooseSummaryMode, readConsent, writeConsent, CLOUD_KEY } from "./privacy/cloud";
export { buildPayload, draftProblem, isValidLink, CAPTURE_MAX_CHARS } from "./send/payload";
export { createSendClient, failureForStatus } from "./send/client";
export { BACKEND_KEY, TOKEN_KEY, browserStorage } from "./settings";
export type {
  ClockPort, RemotePort, RemoteSettings, SendFailure, SendPayload, SendPort, SendResult, SummaryMode, SummaryModelPort,
} from "./ports";
export type { SummarySetup } from "./flow";
