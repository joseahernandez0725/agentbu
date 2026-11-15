/**
 * The capture flow: one state machine that connects the steps. Framework-free; the page and the PWA wrap it.
 * The transition table is data, and `go()` refuses any move that is not in it, so a text cannot reach the summary or the send
 * step without a business verdict or the owner's confirmation.
 */
import { classifyOnDevice } from "./filter/classify";
import { localVerdict } from "./filter/localRules";
import { Ledger } from "./privacy/ledger";
import type { DeviceModelPort, UiPort } from "./ports";
import type { DeviceState, FilterMode, ModeReport } from "./types";

export type FlowState =
  | { kind: "idle" }
  | { kind: "filtering" }
  | { kind: "personal"; mode: FilterMode; fellBack: boolean }
  | { kind: "needs-owner"; fellBack: boolean }
  | { kind: "ready"; mode: FilterMode; ownerDecided: boolean; fellBack: boolean }
  | { kind: "summarizing" }
  | { kind: "review" }
  | { kind: "sending" }
  | { kind: "sent" };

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
  sending: ["sent", "review"],
  sent: ["idle"],
};

export interface FlowDeps {
  device: DeviceModelPort;
  ui: UiPort;
  ledger?: Ledger;
  /** Timeout for the device verdict (default 20 s). */
  classifyTimeoutMs?: number;
}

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

  constructor(private readonly deps: FlowDeps) {
    this.ledger = deps.ledger ?? new Ledger();
  }

  subscribe(listener: () => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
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

  /** What actually ran, for the line on screen. */
  modeReport(): ModeReport | null {
    const s = this.state;
    if (s.kind === "ready") return { filter: s.mode, ownerDecided: s.ownerDecided, fellBack: s.fellBack };
    if (s.kind === "personal") return { filter: s.mode, ownerDecided: false, fellBack: s.fellBack };
    if (s.kind === "needs-owner") return { filter: "basic-rules", ownerDecided: false, fellBack: s.fellBack };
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
  async check(text: string): Promise<void> {
    if (this.state.kind !== "idle" || !text.trim()) return;
    this.held = text;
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
    this.apply(localVerdict(text), "basic-rules", fellBack);
  }

  private apply(verdict: "business" | "personal" | "unsure", mode: FilterMode, fellBack: boolean): void {
    if (verdict === "personal") this.drop(mode, fellBack);
    else if (verdict === "business") this.go({ kind: "ready", mode, ownerDecided: false, fellBack });
    else this.go({ kind: "needs-owner", fellBack });
  }

  /** Personal: empty the field, count it, keep nothing but the text in memory for the owner's override. */
  private drop(mode: FilterMode, fellBack: boolean): void {
    this.deps.ui.clearText();
    this.ledger.discarded();
    this.go({ kind: "personal", mode, fellBack });
  }

  /** The owner answers "Is this about your business?" after the simple rules were unsure. */
  ownerSays(answer: "business" | "personal"): void {
    if (this.state.kind !== "needs-owner") return;
    const fellBack = this.state.fellBack;
    if (answer === "business") this.go({ kind: "ready", mode: "basic-rules", ownerDecided: true, fellBack });
    else this.drop("basic-rules", fellBack);
  }

  /** "It's for my business": the owner overrides a personal verdict. */
  overrideBusiness(): void {
    if (this.state.kind !== "personal") return;
    this.go({ kind: "ready", mode: this.state.mode, ownerDecided: true, fellBack: this.state.fellBack });
  }

  /** Drop everything held and go back to the start. Also used when the owner leaves the page. */
  reset(): void {
    this.held = "";
    this.run += 1;
    if (this.state.kind !== "idle") this.go({ kind: "idle" });
  }
}
