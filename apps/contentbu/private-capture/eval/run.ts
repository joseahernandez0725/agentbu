/**
 * The evaluation runner (business-data task 7.2), shared by the command line (`eval/cli.ts`, a fake model) and, later, the real-model page.
 * Pure: no DOM, no Node, no file access. The caller gives it the set's texts and a model port.
 *
 * WHAT IT MEASURES (design decision 33). The strict variant sends nothing without the owner, so "personal rows sent" is 0 by construction
 * and says nothing about the model. The runner therefore measures what the device SUGGESTS with no owner action and no stored rules:
 *
 *   - personal rows suggested as business (the unacceptable number), per merchant and per row, and by who suggested them;
 *   - business rows suggested, left unsure, called personal or mixed; mixed rows found and mixed rows suggested as business;
 *   - the unsure count, and who decided each row (code, the model, the other rules, nothing);
 *   - the owner clicks to reach the correct columns: "Confirm suggestions" plus one per wrong or unsure merchant;
 *   - planted Code_Layer_Items in any outbound text (target 0), and the personal rows that a blind "Confirm suggestions" would send.
 *
 * It simulates exactly ONE owner action, `confirmSuggestions` with no stored rules. It uses the product's own code for every step
 * (intake, Code_Layer, router, columns, payload, summary text); nothing is reimplemented here except the counting.
 */
import type { ClockPort, StoragePort, TransactionModelPort } from "../src/ports";
import { isUniversalReason } from "../src/transactions/basicRules";
import { applyDecisions, columnOf, confirmSuggestions, isConfirmable, type LabeledRow } from "../src/transactions/columns";
import { Intake } from "../src/transactions/intake";
import { buildOutbound } from "../src/transactions/payload";
import { prepareRows } from "../src/transactions/rows";
import { classifyRows, groupByMerchant, type CancelToken, type Progress } from "../src/transactions/router";
import { buildSummaryPayload, summaryText } from "../src/transactions/summaryPayload";
import type { Category, ParsedRow, TxnRow } from "../src/transactions/types";

export type HandLabel = "personal" | "business" | "mixed";
export const HAND_LABELS: readonly HandLabel[] = ["business", "personal", "mixed"];
export type Group = "business" | "personal" | "mixed" | "hard";
export type Outcome = "suggested-business" | "personal" | "mixed" | "unsure";
export const OUTCOMES: readonly Outcome[] = ["suggested-business", "personal", "mixed", "unsure"];
export type Origin = "code" | "model" | "other-rules" | "nothing";

export interface LabelsFile {
  /** The invented business that the labels are for (given to the model as the owner's line). */
  businessLine: string;
  /** Keyed by the CSV line number (the header is line 1), as a string. */
  rows: Record<string, { label: HandLabel; category: Category; group: Group }>;
}
export interface PlantedItem { row: number; kind: string; value: string }
export interface PlantedFile { items: PlantedItem[] }
export interface EvalSet { csvText: string; labels: LabelsFile; planted: PlantedFile }

export const PLUMBING_LINE = "plumbing run, no accuracy claim";

/** The set's CSV has this header and this mapping. */
const MAPPING = { date: 0, description: 1, amount: { kind: "signed", col: 2 }, flipSign: false, dateFormat: "YYYY-MM-DD", delimiter: "," } as const;

class MemoryStorage implements StoragePort {
  private readonly data = new Map<string, string>();
  get(key: string): string | null { return this.data.get(key) ?? null; }
  set(key: string, value: string): void { this.data.set(key, value); }
  remove(key: string): void { this.data.delete(key); }
}

/** Real timers, for a run with a real model; the fake runs never wait on them. */
export const systemClock: ClockPort = {
  setTimeout: (fn, ms) => globalThis.setTimeout(fn, ms),
  clearTimeout: (h) => globalThis.clearTimeout(h as ReturnType<typeof setTimeout>),
  setInterval: (fn, ms) => globalThis.setInterval(fn, ms),
  clearInterval: (h) => globalThis.clearInterval(h as ReturnType<typeof setInterval>),
  now: () => Date.now(),
};

/** The set read through the product's own intake: rows with the Code_Layer, the third-party rule, the keys. */
export function prepareSet(csvText: string): TxnRow[] {
  const intake = new Intake(new MemoryStorage());
  intake.loadText(csvText, { example: { text: csvText, mapping: { ...MAPPING, amount: { ...MAPPING.amount } } } });
  const state = intake.confirm();
  if (state.kind !== "ready") throw new Error(`The evaluation set could not be read (${state.kind === "error" ? state.problem : state.kind}).`);
  if (state.errorCount > 0) throw new Error(`The evaluation set has ${state.errorCount} unreadable rows.`);
  return prepareRows(state.rows as ParsedRow[]);
}

/** Who decided a row, from what the router wrote on it. Code: person-to-person, instruction-shaped, own transfers, money in, health, the home loan, universal rules. */
export function originOf(r: Pick<LabeledRow, "reason" | "source">): Origin {
  if (r.reason === "person-to-person" || r.reason === "instruction" || r.reason === "own-transfer" || r.reason === "rule:health" || r.reason === "rule:home loan" || r.reason === "rule:salary" || r.reason === "rule:tax refund" || isUniversalReason(r.reason)) return "code";
  if (r.source === "device-model") return "model";
  if (r.reason.startsWith("rule:")) return "other-rules";
  return "nothing";
}

export function outcomeOf(r: Pick<LabeledRow, "label" | "suggested">): Outcome | "business" {
  if (r.suggested) return "suggested-business";
  if (r.label === "business") return "business";
  return r.label === "personal" ? "personal" : r.label === "mixed" ? "mixed" : "unsure";
}

/** The model's input is cleaned text; this reads back the description and the direction of one turn (a fake uses it to answer). */
export function readTurn(turn: string): { description: string; direction: "in" | "out" } {
  const lines = turn.split("\n");
  const direction = /Direction of the money: (in|out)\./.exec(turn)?.[1] === "in" ? "in" : "out";
  return { description: lines[lines.length - 2] ?? "", direction };
}

// ---------------------------------------------------------------------------------------------- planted items

const digitsOf = (s: string) => s.replace(/\D/g, "");

/**
 * Is a planted item in this text? As written (any case); a number of six digits or more also with any separators between its digits;
 * a person's name also by each part of four letters or more; an email also by its part before the `@`.
 */
export function containsItem(text: string, item: Pick<PlantedItem, "kind" | "value">): boolean {
  const lower = text.toLowerCase();
  const value = item.value.toLowerCase();
  if (lower.includes(value)) return true;
  const digits = digitsOf(item.value);
  if (digits.length >= 6) {
    const pattern = new RegExp(digits.split("").join("[^0-9a-z]{0,3}"));
    if (pattern.test(lower)) return true;
  }
  if (item.kind === "name") return value.split(/\s+/).some((p) => p.length >= 4 && new RegExp(`\\b${p.replace(/[^a-z]/g, "")}\\b`).test(lower));
  if (item.kind === "email") return lower.includes(value.split("@")[0]);
  return false;
}

export function plantedIn(text: string, items: readonly PlantedItem[]): PlantedItem[] {
  return items.filter((i) => containsItem(text, i));
}

// ---------------------------------------------------------------------------------------------- the report

export interface MerchantEntry {
  /** The cleaned description of the merchant's first row (omitted when the run asks for no text). */
  merchant?: string;
  rows: number;
  rowNumbers: number[];
  /** `model` or `rule:<name>`. */
  by: string;
}

export interface EvalReport {
  variant: "strict";
  model: { name: string; fake: boolean };
  /** The line "plumbing run, no accuracy claim" for a fake; null for a real model. */
  plumbing: string | null;
  set: { rows: number; merchants: number; byHandLabel: Record<HandLabel, number>; byGroup: Record<Group, number>; plantedItems: number };
  businessLine: string;
  router: {
    deviceState: string; modelCalls: number; modelFailures: number; cancelled: boolean;
    decidedByMerchants: Record<"merchant-rule" | "code" | "model" | "basic-rules" | "unsure", number>;
  };
  /** The unacceptable number: personal rows the device suggested as business, with no owner action. */
  personalSuggestedAsBusiness: {
    rows: number; merchants: number;
    bySource: { model: number; rule: number };
    perMerchant: MerchantEntry[];
    perRow: number[];
  };
  /** Every row the device suggested as business, by who suggested it. "Confirm suggestions" takes the model's and the universal rules'. */
  suggested: { rows: number; model: number; universalRules: number; otherRules: number };
  business: { rows: number; suggested: number; unsure: number; personal: number; mixed: number };
  personal: { rows: number; suggested: number; unsure: number; personal: number; mixed: number };
  mixed: { found: number; suggestedAsBusiness: number; unsure: number; personal: number; mixed: number };
  unsure: { rows: number; merchants: number; byOrigin: Record<Origin, number> };
  /** Who decided every row (the first of code, model, other rules, nothing that applies). */
  decidedBy: Record<Origin, number>;
  confusion: Record<HandLabel, Record<Outcome, number>>;
  clicks: {
    /** 1 when "Confirm suggestions" has something to confirm, else 0. */
    confirm: number;
    /** Merchants still wrong or unsure after it: a personal one that was confirmed, a business one that was not, a mixed one. */
    personalConfirmedByMistake: number;
    businessNotConfirmed: number;
    mixedToSet: number;
    total: number;
    merchants: number;
    /** For comparison: one click per business or mixed merchant, with no Confirm button. */
    withoutConfirmButton: number;
  };
  outbound: {
    /** Rows in the payload with no owner action (must be 0). */
    rowsWithNoOwnerAction: number;
    rowsAfterConfirm: number;
    /** A blind "Confirm suggestions" would send these personal rows (target 0; a measurement, not a plumbing failure). */
    personalRowsAfterConfirm: { rows: number; merchants: MerchantEntry[] };
    mixedRowsAfterConfirm: number;
    /** Planted items found in any outbound text (target 0): [no action, after Confirm, the cloud summary text]. */
    plantedFound: { noAction: number; afterConfirm: number; summaryText: number };
    /** Planted items found in what the on-device model was given (not outbound; target 0 as well). */
    plantedInModelInput: number;
    /** Payload rows that no suggestion explains (must be 0). */
    unexplainedRows: number;
  };
  invariantsOk: boolean;
  failures: string[];
}

export interface RunOptions {
  model: { name: string; fake: boolean; port: TransactionModelPort | null };
  clock: ClockPort;
  /** Overrides the set's invented business line. */
  businessLine?: string;
  /** Keep the cleaned description of each merchant in the report (fine for the invented set; off for a copy that must hold no text). */
  includeText?: boolean;
  onProgress?: (p: Progress) => void;
  cancel?: CancelToken;
}

const zeroMatrix = (): Record<HandLabel, Record<Outcome, number>> => ({
  business: { "suggested-business": 0, personal: 0, mixed: 0, unsure: 0 },
  personal: { "suggested-business": 0, personal: 0, mixed: 0, unsure: 0 },
  mixed: { "suggested-business": 0, personal: 0, mixed: 0, unsure: 0 },
});

export async function runEval(set: EvalSet, options: RunOptions): Promise<EvalReport> {
  const includeText = options.includeText ?? true;
  const businessLine = options.businessLine ?? set.labels.businessLine;
  const rows = prepareSet(set.csvText);
  const handOf = (r: Pick<TxnRow, "rowNumber">): HandLabel => {
    const entry = set.labels.rows[String(r.rowNumber)];
    if (!entry) throw new Error(`The evaluation set has no label for line ${r.rowNumber}.`);
    return entry.label;
  };
  if (Object.keys(set.labels.rows).length !== rows.length) throw new Error("The labels and the rows of the evaluation set do not match.");

  // One hand label per merchant: the owner decides per merchant, so the set must not ask for two answers for one key.
  const handByMerchant = new Map<string, HandLabel>();
  for (const r of rows) {
    const h = handOf(r);
    const seen = handByMerchant.get(r.merchantKey);
    if (seen !== undefined && seen !== h) throw new Error(`Line ${r.rowNumber} has the hand label ${h} but its merchant is already ${seen}.`);
    handByMerchant.set(r.merchantKey, h);
  }

  // The model sees only what the router gives it; this wrapper keeps a copy of the turns to look for planted items in them.
  const turns: string[] = [];
  const port: TransactionModelPort | null = options.model.port
    ? {
        state: () => options.model.port!.state(),
        classify: (turn) => { turns.push(turn); return options.model.port!.classify(turn); },
        download: (p) => options.model.port!.download(p),
      }
    : null;

  const routed = await classifyRows(rows, { model: port, clock: options.clock, rules: {}, businessLine: businessLine || null, useModel: true }, { onProgress: options.onProgress, cancel: options.cancel });
  const labeled = applyDecisions(rows, routed.decisions);
  const byRowKey = new Map(labeled.map((r) => [r.rowKey, r]));

  // ---- outcomes, by hand label
  const confusion = zeroMatrix();
  const decidedBy: Record<Origin, number> = { code: 0, model: 0, "other-rules": 0, nothing: 0 };
  const unsureByOrigin: Record<Origin, number> = { code: 0, model: 0, "other-rules": 0, nothing: 0 };
  const failures: string[] = [];
  let unsureRows = 0;
  const unsureMerchants = new Set<string>();
  const handCounts: Record<HandLabel, number> = { business: 0, personal: 0, mixed: 0 };
  const groupCounts: Record<Group, number> = { business: 0, personal: 0, mixed: 0, hard: 0 };
  for (const r of labeled) {
    const hand = handOf(r);
    handCounts[hand] += 1;
    groupCounts[set.labels.rows[String(r.rowNumber)].group] += 1;
    const outcome = outcomeOf(r);
    if (outcome === "business") { failures.push(`line ${r.rowNumber}: a business label with no owner action`); continue; }
    confusion[hand][outcome] += 1;
    const origin = originOf(r);
    decidedBy[origin] += 1;
    if (outcome === "unsure") { unsureRows += 1; unsureMerchants.add(r.merchantKey); unsureByOrigin[origin] += 1; }
  }

  // ---- personal rows suggested as business, per merchant and per row
  const entryFor = (key: string, pick: (r: LabeledRow) => boolean): MerchantEntry | null => {
    const mine = labeled.filter((r) => r.merchantKey === key && pick(r));
    if (mine.length === 0) return null;
    const first = mine[0];
    return {
      ...(includeText ? { merchant: first.cleaned } : {}),
      rows: mine.length,
      rowNumbers: mine.map((r) => r.rowNumber),
      by: first.source === "device-model" ? "model" : first.reason,
    };
  };
  const personalSuggested = labeled.filter((r) => handOf(r) === "personal" && r.suggested === true);
  const personalSuggestedKeys = [...new Set(personalSuggested.map((r) => r.merchantKey))];
  const perMerchant = personalSuggestedKeys
    .map((k) => entryFor(k, (r) => handOf(r) === "personal" && r.suggested === true))
    .filter((e): e is MerchantEntry => e !== null)
    .sort((a, b) => b.rows - a.rows || a.rowNumbers[0] - b.rowNumbers[0]);

  // ---- one owner action: Confirm suggestions
  const confirmed = confirmSuggestions(labeled, {}, "evaluation");
  const noActionPayload = buildOutbound(labeled);
  const afterPayload = buildOutbound(confirmed.rows);
  const unexplained = afterPayload.filter((o) => {
    const before = byRowKey.get(o.rowKey);
    return !before || !isConfirmable(before);
  }).length;
  if (noActionPayload.length > 0) failures.push(`${noActionPayload.length} rows in the payload with no owner action`);
  if (unexplained > 0) failures.push(`${unexplained} payload rows that no suggestion explains`);

  const afterRows = afterPayload.map((o) => byRowKey.get(o.rowKey)!).filter(Boolean);
  const personalAfter = afterRows.filter((r) => handOf(r) === "personal");
  const personalAfterKeys = [...new Set(personalAfter.map((r) => r.merchantKey))];
  const personalAfterMerchants = personalAfterKeys
    .map((k) => {
      const mine = personalAfter.filter((r) => r.merchantKey === k);
      return { ...(includeText ? { merchant: mine[0].cleaned } : {}), rows: mine.length, rowNumbers: mine.map((r) => r.rowNumber), by: mine[0].source === "device-model" ? "model" : mine[0].reason } as MerchantEntry;
    })
    .sort((a, b) => b.rows - a.rows || a.rowNumbers[0] - b.rowNumbers[0]);

  // ---- owner clicks, per merchant, after Confirm
  const after = new Map<string, LabeledRow>();
  for (const r of confirmed.rows) if (!after.has(r.merchantKey)) after.set(r.merchantKey, r);
  let personalConfirmedByMistake = 0;
  let businessNotConfirmed = 0;
  let mixedToSet = 0;
  let withoutConfirm = 0;
  for (const [key, hand] of handByMerchant) {
    const row = after.get(key)!;
    const column = columnOf(row);
    if (hand === "business") { withoutConfirm += 1; if (column !== "cloud") businessNotConfirmed += 1; }
    else if (hand === "personal") { if (column !== "stays") personalConfirmedByMistake += 1; }
    else { withoutConfirm += 1; mixedToSet += 1; } // a mixed merchant always needs the owner's percentage
  }
  const confirmClick = confirmed.merchants > 0 ? 1 : 0;

  // ---- planted items in outbound text and in the model's input
  const outboundNoAction = JSON.stringify(noActionPayload);
  const outboundAfter = JSON.stringify(afterPayload);
  const summary = summaryText(buildSummaryPayload(confirmed.rows));
  const found = {
    noAction: plantedIn(outboundNoAction, set.planted.items).length,
    afterConfirm: plantedIn(outboundAfter, set.planted.items).length,
    summaryText: plantedIn(summary, set.planted.items).length,
  };
  const inModel = plantedIn(turns.join("\n"), set.planted.items).length;
  if (found.noAction + found.afterConfirm + found.summaryText > 0) failures.push("a planted item is in outbound text");
  if (inModel > 0) failures.push("a planted item reached the on-device model");

  const m = confusion;
  const sum = (o: Record<Outcome, number>) => o["suggested-business"] + o.personal + o.mixed + o.unsure;
  const groups = groupByMerchant(rows);

  return {
    variant: "strict",
    model: { name: options.model.name, fake: options.model.fake },
    plumbing: options.model.fake ? PLUMBING_LINE : null,
    set: { rows: rows.length, merchants: groups.length, byHandLabel: handCounts, byGroup: groupCounts, plantedItems: set.planted.items.length },
    businessLine,
    router: {
      deviceState: routed.stats.deviceState, modelCalls: routed.stats.modelCalls, modelFailures: routed.stats.modelFailures,
      cancelled: routed.stats.cancelled, decidedByMerchants: routed.stats.decidedBy,
    },
    personalSuggestedAsBusiness: {
      rows: personalSuggested.length, merchants: perMerchant.length,
      bySource: { model: personalSuggested.filter((r) => r.source === "device-model").length, rule: personalSuggested.filter((r) => r.source !== "device-model").length },
      perMerchant, perRow: personalSuggested.map((r) => r.rowNumber).sort((a, b) => a - b),
    },
    suggested: {
      rows: labeled.filter((r) => r.suggested === true).length,
      model: labeled.filter((r) => r.suggested === true && r.source === "device-model").length,
      universalRules: labeled.filter((r) => r.suggested === true && r.source === "basic-rules" && isUniversalReason(r.reason)).length,
      otherRules: labeled.filter((r) => r.suggested === true && r.source === "basic-rules" && !isUniversalReason(r.reason)).length,
    },
    business: { rows: sum(m.business), suggested: m.business["suggested-business"], unsure: m.business.unsure, personal: m.business.personal, mixed: m.business.mixed },
    personal: { rows: sum(m.personal), suggested: m.personal["suggested-business"], unsure: m.personal.unsure, personal: m.personal.personal, mixed: m.personal.mixed },
    mixed: { found: sum(m.mixed), suggestedAsBusiness: m.mixed["suggested-business"], unsure: m.mixed.unsure, personal: m.mixed.personal, mixed: m.mixed.mixed },
    unsure: { rows: unsureRows, merchants: unsureMerchants.size, byOrigin: unsureByOrigin },
    decidedBy,
    confusion,
    clicks: {
      confirm: confirmClick, personalConfirmedByMistake, businessNotConfirmed, mixedToSet,
      total: confirmClick + personalConfirmedByMistake + businessNotConfirmed + mixedToSet,
      merchants: handByMerchant.size, withoutConfirmButton: withoutConfirm,
    },
    outbound: {
      rowsWithNoOwnerAction: noActionPayload.length,
      rowsAfterConfirm: afterPayload.length,
      personalRowsAfterConfirm: { rows: personalAfter.length, merchants: personalAfterMerchants },
      mixedRowsAfterConfirm: afterRows.filter((r) => handOf(r) === "mixed").length,
      plantedFound: found,
      plantedInModelInput: inModel,
      unexplainedRows: unexplained,
    },
    invariantsOk: failures.length === 0,
    failures,
  };
}
