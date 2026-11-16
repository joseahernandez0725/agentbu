/** Shared types of the private-capture module. No import from outside this folder. */

/** The answer of the on-device model to "can it run here?". */
export type DeviceState = "available" | "downloadable" | "downloading" | "unavailable";

/** What a filter decided about a text. */
export type Verdict = "business" | "personal" | "unsure";

/** Which kind of filter produced the verdict. Shown on screen every time. */
export type FilterMode = "device-model" | "basic-rules";

/** Where a Note came from. */
export type SummarySource = "device" | "cloud" | "original";

/** Four counters for the session. Numbers only: never any content. */
export interface LedgerSnapshot {
  discardedOnDevice: number;
  summarizedOnDevice: number;
  summarizedInCloud: number;
  sent: number;
}

/** What actually ran, for the line on screen. Derived from the flow's record, not from a request. */
export interface ModeReport {
  filter: FilterMode;
  /** The owner made or confirmed the decision. */
  ownerDecided: boolean;
  /** The model was tried and failed, so the simple rules were used. */
  fellBack: boolean;
  /** Where the Note came from. Present once a summary step has run. */
  summary?: SummarySource;
}
