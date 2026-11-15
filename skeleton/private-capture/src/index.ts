/** Public entry of the private-capture module. The PWA and the minimal page import from here only. */
export { CaptureFlow, TRANSITIONS } from "./flow";
export type { FlowState, FlowKind, FlowDeps } from "./flow";
export { Ledger } from "./privacy/ledger";
export { localVerdict } from "./filter/localRules";
export { detectDeviceState } from "./device/availability";
export type { DeviceModelPort, UiPort, StoragePort } from "./ports";
export type { DeviceState, FilterMode, LedgerSnapshot, ModeReport, SummarySource, Verdict } from "./types";
