/** Ports: everything the core needs from outside, so the same code runs in the page, the PWA and tests. */
import type { DeviceState } from "./types";

/** The on-device model, reached however the host likes (Firebase AI Logic in the product, a fake in tests). */
export interface DeviceModelPort {
  /** Detection only. Makes no network call and sends no text. */
  state(): Promise<DeviceState>;
  /**
   * One structured answer for the filter, with the device model only. Resolves to the raw answer text.
   * Never uses the cloud. The caller passes the whole user turn; the system instruction is fixed by the port.
   */
  classify(userTurn: string): Promise<string>;
  /** Starts the model download. Must be called from a click. `fraction` goes from 0 to 1. */
  download(onProgress: (fraction: number) => void): Promise<void>;
}

/**
 * The on-device model that labels bank descriptions (business-data). The system instruction and the one-word constraint are fixed
 * inside the port, like `DeviceModelPort`; the caller passes the whole user turn. Never the cloud.
 */
export interface TransactionModelPort {
  /** Detection only. Makes no network call and sends no text. */
  state(): Promise<DeviceState>;
  /** One answer, as the raw text. Rejects on any failure and on an answer that did not come from the device. */
  classify(userTurn: string): Promise<string>;
  /** Starts the model download. Must be called from a click. `fraction` goes from 0 to 1. */
  download(onProgress: (fraction: number) => void): Promise<void>;
}

/** What the core needs from the screen. */
export interface UiPort {
  /** Empty the paste field (called when a text is dropped as personal). */
  clearText(): void;
}

/** Key-value storage in this browser (settings only; never text). */
export interface StoragePort {
  get(key: string): string | null;
  set(key: string, value: string): void;
  remove(key: string): void;
}
/** Which model a summary attempt may use. `device` builds the device-only model; `cloud` builds the hybrid one. */
export type SummaryMode = { mode: "device" } | { mode: "cloud"; modelId: string };
/** The model that writes the summary. One call is one attempt; the caller counts them. */
export interface SummaryModelPort {
  /**
   * `ranOn` is read from the SDK's `inferenceSource`, never from what was asked. A `device` request that was not answered by the
   * device must throw. `instruction` is the full instruction of this attempt (the retry adds a line).
   */
  summarize(request: SummaryMode, turn: string, instruction: string): Promise<{ text: string; ranOn: "device" | "cloud" }>;
}
/** The cloud model that summarizes the business column (business-data 6A). One call is one attempt. */
export interface CloudSummaryPort {
  /**
   * `instruction` is fixed by the caller and `turn` holds the rows between two marker lines. The port reads where the answer came from
   * (`inferenceSource`) and throws unless it was the cloud. It returns the answer text and never retries.
   */
  summarize(request: { modelId: string; instruction: string; turn: string }): Promise<{ text: string }>;
}
/** What Remote Config says, already validated, with the defaults in code when it could not be read. */
export interface RemoteSettings {
  modelId: string;
  instructions: string;
  /** The Cloud_Region_Parameter. `false` when it could not be read (fails closed). */
  regionAllowed: boolean;
}
/** Remote Config. `load()` never rejects and never blocks for long. It makes network requests, so it is only called when a cloud decision is needed. */
export interface RemotePort {
  load(): Promise<RemoteSettings>;
}
/** Why a send did not become an idea. */
export type SendFailure = "unauthorized" | "forbidden" | "rate-limited" | "invalid" | "unreachable" | "not-configured" | "unexpected";
export type SendResult =
  | { kind: "saved"; title: string }
  /** The server judged it personal. `overrideAvailable`: the owner may insist (the PWA's channel only). */
  | { kind: "discarded"; overrideAvailable?: boolean }
  | { kind: "error"; reason: SendFailure };
/** The body of a send. Built only from the two editable fields (design: "What is sent is what was shown"). */
export interface SendPayload {
  content: string;
  source_url: string;
  source_title: string;
}
/** Where the Note goes. The Minimal_Page sends to ContentBu with an Extension_Token; the PWA uses its own client. One call, one request. */
export interface SendPort {
  send(payload: SendPayload, options?: { ownerOverride?: boolean }): Promise<SendResult>;
}
/** Timers, so progress and timeouts are testable. */
export interface ClockPort {
  setTimeout(fn: () => void, ms: number): unknown;
  clearTimeout(handle: unknown): void;
  setInterval(fn: () => void, ms: number): unknown;
  clearInterval(handle: unknown): void;
  now(): number;
}
