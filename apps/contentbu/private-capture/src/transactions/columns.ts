/**
 * The two columns, pure. A row is in the Cloud_Column ("Goes to the cloud") only if its label is `business`, or `mixed` with a
 * percentage set. Everything else, `unsure` included, is in the Stays_Column ("Stays on this device"). A move is the owner's: it
 * applies to every row with the same Merchant_Key (which includes the direction) and saves a rule, or to one row and saves nothing.
 * A move never touches a description: a person-to-person row moved to the cloud still says "customer payment".
 */
import { shareCents } from "./money";
import { isUniversalReason } from "./basicRules";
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
  // Defence in depth: only the owner sends. A verdict of the device model or of a Basic_Rule (a universal rule included), or a row marked
  // as suggested, never sends by itself, whatever its label says. Only `merchant-rule` and `owner` (and a row with no source, a bare
  // label in a test) are the owner's.
  if (row.suggested || row.source === "device-model" || row.source === "basic-rules") return row.label === "mixed" && row.percent !== undefined ? "cloud" : "stays";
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

/**
 * A suggestion that "Confirm suggestions" takes: the device model's, or a universal rule's (rent, utilities, insurance, bank fees, payroll,
 * tax agency). A suggestion from an "other" rule (invoice, card payout) is confirmed one by one.
 */
export const isConfirmable = (r: Pick<LabeledRow, "suggested" | "source" | "reason">): boolean =>
  r.suggested === true && (r.source === "device-model" || (r.source === "basic-rules" && isUniversalReason(r.reason)));

/**
 * "Confirm suggestions": ONE owner action that saves an owner rule `business` for every merchant the DEVICE MODEL or a UNIVERSAL RULE
 * suggested as business and that the owner has not changed, and moves the rows still marked as suggested. A merchant the owner changed
 * (Personal or Mixed, by the helper or by a move) lost its suggestion and keeps the owner's choice; a row the owner moved alone keeps that
 * choice while the merchant's other rows are confirmed. A merchant that already has a rule is never touched. Suggestions that came from an
 * "other" basic rule (invoice, card payout) are left to be confirmed one by one.
 */
export function confirmSuggestions(
  rows: readonly LabeledRow[],
  rules: Readonly<Record<string, MerchantRule>>,
  now: string,
): { rows: LabeledRow[]; rules: Record<string, MerchantRule>; merchants: number; rowsMoved: number } {
  const targets = new Set<string>();
  for (const r of rows) if (isConfirmable(r) && !rules[r.merchantKey]) targets.add(r.merchantKey);
  let rowsMoved = 0;
  const next = rows.map((r) => {
    if (!(isConfirmable(r) && targets.has(r.merchantKey))) return r;
    rowsMoved += 1;
    const { percent: _dropped, suggested: _suggested, ...rest } = r;
    return { ...rest, label: "business" as const, source: "owner" as LabelSource, reason: "owner-rule" as ReasonId };
  });
  const nextRules: Record<string, MerchantRule> = { ...rules };
  for (const key of targets) nextRules[key] = { label: "business", at: now };
  return { rows: next, rules: nextRules, merchants: targets.size, rowsMoved };
}

/** A business percentage is a whole number from 1 to 99: 0 is "Personal" and 100 is "Business". */
export const PERCENT_MIN = 1;
export const PERCENT_MAX = 99;
export const validPercent = (value: unknown): value is number => Number.isInteger(value) && (value as number) >= PERCENT_MIN && (value as number) <= PERCENT_MAX;

/**
 * The owner sets the business percentage of a mixed merchant. Scope `merchant` changes every row with the key and saves a Merchant_Rule
 * `mixed` with the percentage (it applies to later uploads like any rule); scope `row` changes the one row and saves nothing ("Only this
 * row"). The percentage stays on the device: the only amount that is ever sent is the share (`businessAmount`). A change applies to every
 * row of the screen, so rows not yet sent use the new share.
 */
export function setPercent(
  rows: readonly LabeledRow[],
  target: { merchantKey: string; rowKey?: string },
  percent: number,
  scope: "merchant" | "row",
  rules: Readonly<Record<string, MerchantRule>>,
  now: string,
): { ok: true; rows: LabeledRow[]; rules: Record<string, MerchantRule>; changed: number } | { ok: false; problem: "bad-percent" } {
  if (!validPercent(percent)) return { ok: false, problem: "bad-percent" };
  const hit = (r: LabeledRow) => (scope === "merchant" ? r.merchantKey === target.merchantKey : r.rowKey === target.rowKey);
  let changed = 0;
  const next = rows.map((r) => {
    if (!hit(r)) return r;
    changed += 1;
    const { suggested: _suggested, ...rest } = r;
    return { ...rest, label: "mixed" as const, percent, source: "owner" as LabelSource, reason: (scope === "merchant" ? "owner-rule" : "owner-move") as ReasonId };
  });
  const nextRules: Record<string, MerchantRule> = scope === "merchant" ? { ...rules, [target.merchantKey]: { label: "mixed", percent, at: now } } : { ...rules };
  return { ok: true, rows: next, rules: nextRules, changed };
}

/** The mixed merchants on screen, with their percentage (if set), their rows and the total that would be sent (the sum of the shares). */
export function mixedMerchants(rows: readonly LabeledRow[]): { merchantKey: string; percent?: number; count: number; sample: string; sent: Cents }[] {
  const groups = new Map<string, { merchantKey: string; percent?: number; count: number; sample: string; sent: Cents }>();
  for (const r of rows) {
    if (r.label !== "mixed") continue;
    const g = groups.get(r.merchantKey) ?? { merchantKey: r.merchantKey, count: 0, sample: r.cleaned, sent: 0 };
    g.count += 1;
    if (r.percent !== undefined) { g.percent = r.percent; g.sent += businessAmount(r); }
    groups.set(r.merchantKey, g);
  }
  return [...groups.values()].sort((a, b) => b.count - a.count || (a.merchantKey < b.merchantKey ? -1 : 1));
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
