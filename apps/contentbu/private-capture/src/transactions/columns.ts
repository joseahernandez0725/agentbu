/**
 * The two columns, pure. A row is in the Cloud_Column ("Goes to the cloud") only if its label is `business`, or `mixed` with a
 * percentage set. Everything else, `unsure` included, is in the Stays_Column ("Stays on this device"). A move is the owner's: it
 * applies to every row with the same Merchant_Key (which includes the direction) and saves a rule, or to one row and saves nothing.
 * A move never touches a description: a person-to-person row moved to the cloud still says "customer payment".
 */
import { shareCents } from "./money";
import type { Decision, ReasonId } from "./router";
import type { Category, Cents, Label, LabelSource, MerchantRule, TxnRow } from "./types";

export type Column = "stays" | "cloud";

export interface LabeledRow extends TxnRow {
  label: Label;
  source: LabelSource;
  reason: ReasonId;
  /** The owner's business percentage for a mixed merchant (1 to 99). Set by the owner only. */
  percent?: number;
  /** A `business` suggested by the model or by an "other" rule, not yet confirmed by the owner. The row stays on the device. */
  suggested?: true;
  /** Always `other` in this version: the device variant gives no category. */
  category: Category;
}

export function applyDecisions(rows: readonly TxnRow[], decisions: ReadonlyMap<string, Decision>): LabeledRow[] {
  return rows.map((r) => {
    const d = decisions.get(r.merchantKey) ?? { label: "unsure" as Label, source: "basic-rules" as LabelSource, reason: "none" as ReasonId };
    return { ...r, label: d.label, source: d.source, reason: d.reason, ...(d.percent !== undefined ? { percent: d.percent } : {}), ...(d.suggested ? { suggested: true as const } : {}), category: "other" };
  });
}

export function columnOf(row: Pick<LabeledRow, "label" | "percent"> & Partial<Pick<LabeledRow, "source" | "suggested">>): Column {
  // Defence in depth: a verdict of the device model never sends by itself, whatever its label says.
  if (row.suggested || row.source === "device-model") return row.label === "mixed" && row.percent !== undefined ? "cloud" : "stays";
  if (row.label === "business") return "cloud";
  if (row.label === "mixed" && row.percent !== undefined) return "cloud";
  return "stays";
}

/** The signed amount that would be sent for a row in the Cloud_Column. Never called for a row in the Stays_Column. */
export function businessAmount(row: Pick<LabeledRow, "label" | "percent" | "cents">): Cents {
  if (row.label === "business") return row.cents;
  if (row.label === "mixed" && row.percent !== undefined) return shareCents(row.cents, row.percent);
  throw new Error("A row in the Stays_Column has no business amount.");
}

export interface Counts {
  stays: number;
  cloud: number;
  /** Merchants (not rows) with a suggested `business` that the owner has not confirmed. */
  toConfirm: number;
  byLabel: Record<Label, number>;
}
export function counts(rows: readonly LabeledRow[]): Counts {
  const c: Counts = { stays: 0, cloud: 0, toConfirm: 0, byLabel: { personal: 0, business: 0, mixed: 0, unsure: 0 } };
  const suggested = new Set<string>();
  for (const r of rows) {
    c[columnOf(r)] += 1;
    c.byLabel[r.label] += 1;
    if (r.suggested) suggested.add(r.merchantKey);
  }
  c.toConfirm = suggested.size;
  return c;
}

export type MoveResult =
  | { ok: true; rows: LabeledRow[]; rules: Record<string, MerchantRule>; moved: number }
  | { ok: false; problem: "needs-percent" };

/**
 * Moves rows to the other column. To the cloud: `business` (a mixed merchant needs its percentage first, which the owner sets before
 * this can move it). To the device: `personal`. Scope `merchant` changes every row with the key and saves a rule; scope `row` changes
 * the one row with that Row_Key and saves nothing.
 */
export function move(
  rows: readonly LabeledRow[],
  target: { merchantKey: string; rowKey?: string },
  to: Column,
  scope: "merchant" | "row",
  rules: Readonly<Record<string, MerchantRule>>,
  now: string,
): MoveResult {
  const label: "business" | "personal" = to === "cloud" ? "business" : "personal";
  const hit = (r: LabeledRow) => (scope === "merchant" ? r.merchantKey === target.merchantKey : r.rowKey === target.rowKey);
  if (to === "cloud" && rows.some((r) => hit(r) && r.label === "mixed" && r.percent === undefined)) return { ok: false, problem: "needs-percent" };
  let moved = 0;
  const next = rows.map((r) => {
    if (!hit(r)) return r;
    moved += 1;
    const { percent: _dropped, suggested: _suggested, ...rest } = r;
    return { ...rest, label, source: "owner" as LabelSource, reason: "owner-move" as ReasonId };
  });
  const nextRules = scope === "merchant" ? { ...rules, [target.merchantKey]: { label, at: now } } : { ...rules };
  return { ok: true, rows: next, rules: nextRules, moved };
}

/** The label the owner gives a whole merchant in the helper (Business, Personal, Mixed): a rule for every row of the key. */
export function decideMerchant(
  rows: readonly LabeledRow[],
  merchantKey: string,
  label: "business" | "personal" | "mixed",
  rules: Readonly<Record<string, MerchantRule>>,
  now: string,
): { rows: LabeledRow[]; rules: Record<string, MerchantRule> } {
  const next = rows.map((r) => {
    if (r.merchantKey !== merchantKey) return r;
    const { percent: _dropped, suggested: _suggested, ...rest } = r;
    return { ...rest, label, source: "owner" as LabelSource, reason: "owner-rule" as ReasonId };
  });
  return { rows: next, rules: { ...rules, [merchantKey]: { label, at: now } } };
}

/** The merchants to confirm, for the review list: the ones with a suggested `business` first, then the unsure ones, largest count first. */
export function unsureMerchants(rows: readonly LabeledRow[]): { merchantKey: string; count: number; sample: string; suggested: boolean }[] {
  const groups = new Map<string, { merchantKey: string; count: number; sample: string; suggested: boolean }>();
  for (const r of rows) {
    if (r.label !== "unsure") continue;
    const g = groups.get(r.merchantKey);
    if (g) { g.count += 1; g.suggested = g.suggested || r.suggested === true; }
    else groups.set(r.merchantKey, { merchantKey: r.merchantKey, count: 1, sample: r.cleaned, suggested: r.suggested === true });
  }
  return [...groups.values()].sort((a, b) => Number(b.suggested) - Number(a.suggested) || b.count - a.count || (a.merchantKey < b.merchantKey ? -1 : 1));
}
