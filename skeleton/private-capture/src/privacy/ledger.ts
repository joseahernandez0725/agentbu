import type { LedgerSnapshot } from "../types";

/** Session counters. In memory only; never holds content. */
export class Ledger {
  private counts: LedgerSnapshot = { discardedOnDevice: 0, summarizedOnDevice: 0, summarizedInCloud: 0, sent: 0 };

  discarded(): void { this.counts.discardedOnDevice += 1; }
  summarizedOnDevice(): void { this.counts.summarizedOnDevice += 1; }
  summarizedInCloud(): void { this.counts.summarizedInCloud += 1; }
  sent(): void { this.counts.sent += 1; }

  /** A copy of the four numbers. */
  snapshot(): LedgerSnapshot { return { ...this.counts }; }
  isEmpty(): boolean { return Object.values(this.counts).every((n) => n === 0); }
}
