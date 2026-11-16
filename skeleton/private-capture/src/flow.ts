/**
 * The capture flow: one state machine that connects the steps. Framework-free; the page and the PWA wrap it.
 * The transition table is data, and `go()` refuses any move that is not in it, so a text cannot reach the summary or the send
 * step without a business verdict or the owner's confirmation.
 */
import { classifyOnDevice } from "./filter/classify";
import { localVerdict } from "./filter/localRules";
import { Ledger } from "./privacy/ledger";
import { writeConsent } from "./privacy/cloud";
import type { ClockPort, DeviceModelPort, SendFailure, SendPort, StoragePort, SummaryModelPort, RemotePort, UiPort } from "./ports";
import { buildPayload, draftProblem, type DraftProblem } from "./send/payload";
import { makeCancelToken, summarize, type OriginalReason, type SummaryOutcome } from "./summary/summarize";
import { trimOriginal } from "./summary/trim";
import type { DeviceState, FilterMode, ModeReport, SummarySource } from "./types";

export type FlowState =
  | { kind: "idle" }
  | { kind: "filtering" }
  | { kind: "personal"; mode: FilterMode; fellBack: boolean }
  | { kind: "needs-owner"; fellBack: boolean }
  | { kind: "ready"; mode: FilterMode; ownerDecided: boolean; fellBack: boolean }
  /** `asking`: the cloud question is on screen and no model has been called. */
  | { kind: "summarizing"; asking: boolean }
  | { kind: "review"; source: SummarySource; reason: OriginalReason | null; sendError: SendFailure | DraftProblem | null }
  | { kind: "sending" }
  | { kind: "sent"; outcome: "saved"; title: string }
  /** `overrideAvailable`: the owner may insist (the Note is still held for that). `error`: the last override failed. */
  | { kind: "sent"; outcome: "discarded"; overrideAvailable: boolean; working: boolean; error: SendFailure | null };

export type FlowKind = FlowState["kind"];

/** Every allowed move. `ready` is the only way into `summarizing`; `review` is the only way into `sending`. */
export const TRANSITIONS: Readonly<Record<FlowKind, readonly FlowKind[]>> = {
  idle: ["filtering"],
  filtering: ["personal", "needs-owner", "ready", "idle"],
  personal: ["ready", "idle"], // "It's for my business" is the owner's confirmation
  "needs-owner": ["ready", "personal", "idle"],
  ready: ["summarizing", "idle"],
  summarizing: ["review", "idle"],
  review: ["sending", "idle"],
  sending: ["sent", "review", "idle"], // "idle": the owner left the page while the request was in flight
  sent: ["idle"],
};

/** What the summary step needs. Without it the flow stops at `ready` (a host with no summary support). */
export interface SummarySetup {
  model: SummaryModelPort;
  /** Absent: this copy has no Firebase setup, so there is no cloud to ask about. */
  remote: RemotePort | null;
  storage: StoragePort;
  clock?: ClockPort;
  /** Summary timeout (default 60 s). */
  timeoutMs?: number;
}
export interface FlowDeps {
  device: DeviceModelPort;
  ui: UiPort;
  ledger?: Ledger;
  /** Timeout for the device verdict (default 20 s). */
  classifyTimeoutMs?: number;
  /** The business's own vocabulary (for example its profile topics), read at each check; each one found counts as a business term. */
  extraTerms?: () => readonly string[];
  /** With it, a business verdict goes on to the summary by itself. */
  summary?: SummarySetup;
  /** Where the Note is sent. Without it a send reports `not-configured`. */
  send?: SendPort;
}
const realClock: ClockPort = {
  setTimeout: (fn, ms) => setTimeout(fn, ms),
  clearTimeout: (h) => clearTimeout(h as ReturnType<typeof setTimeout>),
  setInterval: (fn, ms) => setInterval(fn, ms),
  clearInterval: (h) => clearInterval(h as ReturnType<typeof setInterval>),
  now: () => Date.now(),
};

export class CaptureFlow {
  readonly ledger: Ledger;
  state: FlowState = { kind: "idle" };
  deviceState: DeviceState = "unavailable";
  /** 0 to 1 while a download runs, otherwise null. */
  downloadProgress: number | null = null;

  /** The pasted text, held in memory only while a decision or a later step needs it. Never stored anywhere. */
  private held = "";
  /** Counts checks and resets, so a late answer from an old check is ignored. */
  private run = 0;
  private listeners = new Set<() => void>();

  /** The optional link the text came from. Never given to a model. */
  private heldLink = "";
  /** What the owner last saw in the two editable fields of the review. */
  private note = "";
  private link = "";
  /** What the filter said, kept for the line on screen through the later steps. */
  private filterReport: { filter: FilterMode; ownerDecided: boolean; fellBack: boolean } | null = null;
  private lastSource: SummarySource | null = null;
  private summaryRun = 0;
  private cancelToken: ReturnType<typeof makeCancelToken> | null = null;
  private ticker: unknown = null;
  /** Which model the running summary uses, once known. */
  summaryMode: "device" | "cloud" | null = null;
  /** Seconds since the summary started, while it runs. */
  summaryElapsed = 0;
  /** True once a summary attempt found the region parameter closed (the settings switch then says so). */
  regionBlocked = false;
  /** The summary or send work in flight, for hosts and tests that want to wait for it. */
  private pending: Promise<void> = Promise.resolve();
  constructor(private readonly deps: FlowDeps) {
    this.ledger = deps.ledger ?? new Ledger();
  }
  /** Resolves when the summary that is running has finished. */
  settled(): Promise<void> {
    return this.pending;
  }
  private get clock(): ClockPort {
    return this.deps.summary?.clock ?? realClock;
  }

  subscribe(listener: () => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  /** The current kind, read fresh (TypeScript would otherwise remember the kind from before an `await`). */
  private kind(): FlowKind {
    return this.state.kind;
  }
  private emit(): void {
    for (const listener of this.listeners) listener();
  }

  private go(next: FlowState): void {
    if (!TRANSITIONS[this.state.kind].includes(next.kind)) {
      throw new Error(`Move not allowed: ${this.state.kind} to ${next.kind}`);
    }
    this.state = next;
    this.emit();
  }

  /** The text of a business capture, only once it is ready for the next step. Otherwise empty. */
  businessText(): string {
    return this.state.kind === "ready" ? this.held : "";
  }
  /** The original business text, to show beside the Note (read only). Empty outside the summary and review steps. */
  originalText(): string {
    const k = this.state.kind;
    return k === "summarizing" || k === "review" || k === "sending" ? this.held : "";
  }
  /** The Note and the link as the owner last saw them in the review. */
  draft(): { note: string; link: string } {
    return { note: this.note, link: this.link };
  }
  /** What actually ran, for the line on screen. */
  modeReport(): ModeReport | null {
    const s = this.state;
    if (s.kind === "ready") return { filter: s.mode, ownerDecided: s.ownerDecided, fellBack: s.fellBack };
    if (s.kind === "personal") return { filter: s.mode, ownerDecided: false, fellBack: s.fellBack };
    if (s.kind === "needs-owner") return { filter: "basic-rules", ownerDecided: false, fellBack: s.fellBack };
    if (s.kind === "summarizing" && this.filterReport) return { ...this.filterReport };
    if (s.kind === "review" && this.filterReport) return { ...this.filterReport, summary: s.source };
    if ((s.kind === "sending" || s.kind === "sent") && this.filterReport && this.lastSource) {
      return { ...this.filterReport, summary: this.lastSource };
    }
    return null;
  }
  async refreshDeviceState(): Promise<DeviceState> {
    try {
      this.deviceState = await this.deps.device.state();
    } catch {
      this.deviceState = "unavailable";
    }
    this.emit();
    return this.deviceState;
  }

  /** Start the model download. Call from a click only. The text is not involved. */
  async downloadModel(): Promise<void> {
    this.downloadProgress = 0;
    this.emit();
    try {
      await this.deps.device.download((fraction) => {
        this.downloadProgress = Math.max(0, Math.min(1, fraction));
        this.emit();
      });
    } catch {
      /* the state below tells the owner what is true now */
    } finally {
      this.downloadProgress = null;
      await this.refreshDeviceState();
    }
  }

  /** Decide whether the text is personal. Nothing leaves the computer here. */
  async check(text: string, link = ""): Promise<void> {
    if (this.state.kind !== "idle" || !text.trim()) return;
    this.held = text;
    this.heldLink = link;
    const run = ++this.run;
    const stale = () => run !== this.run || this.state.kind !== "filtering";
    this.go({ kind: "filtering" });
    await this.refreshDeviceState();
    if (stale()) return; // reset while we waited: stop quietly

    let fellBack = false;
    if (this.deviceState === "available") {
      try {
        const verdict = await classifyOnDevice(this.deps.device, text, { timeoutMs: this.deps.classifyTimeoutMs });
        if (stale()) return;
        this.apply(verdict, "device-model", false);
        return;
      } catch {
        fellBack = true; // a model failure is never read as `business`: the simple rules and the owner decide
      }
    }
    if (stale()) return;
    this.apply(localVerdict(text, this.deps.extraTerms?.() ?? []), "basic-rules", fellBack);
  }

  private apply(verdict: "business" | "personal" | "unsure", mode: FilterMode, fellBack: boolean): void {
    if (verdict === "personal") this.drop(mode, fellBack);
    else if (verdict === "business") this.becomeReady({ kind: "ready", mode, ownerDecided: false, fellBack });
    else this.go({ kind: "needs-owner", fellBack });
  }
  /** A business verdict or the owner's confirmation. With summary support, the summary starts by itself. */
  private becomeReady(next: Extract<FlowState, { kind: "ready" }>): void {
    this.go(next);
    this.filterReport = { filter: next.mode, ownerDecided: next.ownerDecided, fellBack: next.fellBack };
    if (this.deps.summary) this.pending = this.startSummary();
  }

  /** Personal: empty the field, count it, keep nothing but the text in memory for the owner's override. */
  private drop(mode: FilterMode, fellBack: boolean): void {
    this.deps.ui.clearText();
    this.heldLink = ""; // the link of a text judged personal is dropped with it
    this.ledger.discarded();
    this.go({ kind: "personal", mode, fellBack });
  }

  /** The owner answers "Is this about your business?" after the simple rules were unsure. */
  ownerSays(answer: "business" | "personal"): void {
    if (this.state.kind !== "needs-owner") return;
    const fellBack = this.state.fellBack;
    if (answer === "business") this.becomeReady({ kind: "ready", mode: "basic-rules", ownerDecided: true, fellBack });
    else this.drop("basic-rules", fellBack);
  }

  /** "It's for my business": the owner overrides a personal verdict. */
  overrideBusiness(): void {
    if (this.state.kind !== "personal") return;
    this.becomeReady({ kind: "ready", mode: this.state.mode, ownerDecided: true, fellBack: this.state.fellBack });
  }

  // -- summary ---------------------------------------------------------------------------------------------

  /** Summarize the business text (or, without a model, keep the trimmed original). Starts by itself after a business verdict. */
  async startSummary(): Promise<void> {
    if (this.state.kind !== "ready" || !this.deps.summary) return;
    const run = ++this.summaryRun;
    this.go({ kind: "summarizing", asking: false });
    this.summaryElapsed = 0;
    this.summaryMode = null;
    this.stopTicker();
    this.ticker = this.clock.setInterval(() => {
      this.summaryElapsed += 1;
      this.emit();
    }, 1000);
    await this.refreshDeviceState(); // detection only: no network, no text
    if (run !== this.summaryRun || this.kind() !== "summarizing") return;
    await this.runSummary(run);
  }

  private async runSummary(run: number): Promise<void> {
    const setup = this.deps.summary!;
    const cancel = (this.cancelToken = makeCancelToken());
    let outcome: SummaryOutcome;
    try {
      outcome = await summarize(
        { ...setup, clock: this.clock, deviceState: () => this.deviceState, timeoutMs: setup.timeoutMs, onMode: (m) => { this.summaryMode = m; this.emit(); } },
        this.held,
        cancel,
      );
    } catch {
      outcome = { kind: "original", note: trimOriginal(this.held), reason: "model-error", calls: 0 };
    }
    if (run !== this.summaryRun || this.kind() !== "summarizing") return; // reset or restarted while we waited
    this.cancelToken = null;
    if (outcome.kind === "needs-consent") {
      this.state = { kind: "summarizing", asking: true };
      this.emit();
      return;
    }
    this.stopTicker();
    if (outcome.kind === "summary") {
      if (outcome.source === "device") this.ledger.summarizedOnDevice();
      else this.ledger.summarizedInCloud();
      this.toReview(outcome.note, outcome.source, null);
    } else {
      if (outcome.reason === "region") this.regionBlocked = true;
      this.toReview(outcome.note, "original", outcome.reason);
    }
  }

  private toReview(note: string, source: SummarySource, reason: OriginalReason | null): void {
    this.note = note;
    this.link = this.heldLink;
    this.lastSource = source;
    this.go({ kind: "review", source, reason, sendError: null });
  }

  private stopTicker(): void {
    if (this.ticker !== null) this.clock.clearInterval(this.ticker);
    this.ticker = null;
  }

  /** The owner's answer to the cloud question. It is kept in this browser and not asked again. */
  answerConsent(allow: boolean): void {
    if (this.state.kind !== "summarizing" || !this.state.asking || !this.deps.summary) return;
    writeConsent(this.deps.summary.storage, allow);
    this.state = { kind: "summarizing", asking: false };
    this.emit();
    this.pending = this.runSummary(this.summaryRun);
  }

  /** Cancel keeps the original text as the Note. */
  cancelSummary(): void {
    if (this.state.kind !== "summarizing") return;
    if (this.cancelToken) {
      this.cancelToken.cancel(); // `summarize` answers with the original; `runSummary` moves on
      return;
    }
    // Waiting for the cloud answer: nothing is running, so go straight to the original.
    this.summaryRun += 1;
    this.stopTicker();
    this.toReview(trimOriginal(this.held), "original", "cancelled");
  }

  // -- send ------------------------------------------------------------------------------------------------

  /**
   * Send exactly what the two fields held at the click. One click makes one request: a second call while sending does nothing.
   * A problem with the fields is reported without any request. Any failure keeps the Note.
   */
  async send(note: string, link: string): Promise<void> {
    if (this.state.kind !== "review") return;
    this.note = note;
    this.link = link;
    const review = this.state;
    const problem = draftProblem(note, link);
    if (problem) {
      this.state = { ...review, sendError: problem };
      this.emit();
      return;
    }
    this.go({ kind: "sending" });
    const port = this.deps.send;
    let result: Awaited<ReturnType<SendPort["send"]>>;
    try {
      result = port ? await port.send(buildPayload(note, link)) : { kind: "error", reason: "not-configured" };
    } catch {
      result = { kind: "error", reason: "unexpected" };
    }
    if (this.kind() !== "sending") return; // reset while the request was in flight
    if (result.kind === "error") {
      this.go({ kind: "review", source: review.source, reason: review.reason, sendError: result.reason });
      return;
    }
    if (result.kind === "discarded" && result.overrideAvailable) {
      // The owner may insist: keep the Note (and only the Note) for that one choice.
      this.held = "";
      this.go({ kind: "sent", outcome: "discarded", overrideAvailable: true, working: false, error: null });
      return;
    }
    // Delivered: nothing of the text is kept.
    this.held = "";
    this.heldLink = "";
    this.note = "";
    this.link = "";
    if (result.kind === "saved") {
      this.ledger.sent();
      this.go({ kind: "sent", outcome: "saved", title: result.title });
    } else {
      this.go({ kind: "sent", outcome: "discarded", overrideAvailable: false, working: false, error: null });
    }
  }

  /** "It's for my business" after the server discarded the Note (the PWA's channel). One more request, with the owner's override. */
  async sendOverride(): Promise<void> {
    const s = this.state;
    if (s.kind !== "sent" || s.outcome !== "discarded" || !s.overrideAvailable || s.working || !this.deps.send) return;
    this.state = { ...s, working: true, error: null };
    this.emit();
    let result: Awaited<ReturnType<SendPort["send"]>>;
    try {
      result = await this.deps.send.send(buildPayload(this.note, this.link), { ownerOverride: true });
    } catch {
      result = { kind: "error", reason: "unexpected" };
    }
    if (this.kind() !== "sent") return; // reset meanwhile
    if (result.kind === "saved") {
      this.note = "";
      this.link = "";
      this.ledger.sent();
      this.state = { kind: "sent", outcome: "saved", title: result.title };
    } else {
      this.state = { ...s, working: false, error: result.kind === "error" ? result.reason : "unexpected" };
    }
    this.emit();
  }

  /** Drop everything held and go back to the start. Also used when the owner leaves the page. */
  reset(): void {
    this.held = "";
    this.heldLink = "";
    this.note = "";
    this.link = "";
    this.filterReport = null;
    this.lastSource = null;
    this.run += 1;
    this.summaryRun += 1;
    this.cancelToken?.cancel();
    this.cancelToken = null;
    this.stopTicker();
    if (this.state.kind !== "idle") this.go({ kind: "idle" });
  }
}
