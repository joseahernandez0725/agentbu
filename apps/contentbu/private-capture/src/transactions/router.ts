/**
 * The router: gives every merchant a label, one merchant (Merchant_Key and direction) at a time, in ONE order, the Decision_Order:
 *
 *   1. the owner's Merchant_Rule;
 *   2. code decides and the model never sees the row: a person-to-person row is `unsure`, so is a description that looks like an
 *      instruction and a transfer between the owner's own accounts, payroll, direct deposits and tax refunds coming in are `personal`,
 *      health and medical money out is `personal`,
 *      a universal rule only SUGGESTS `business` (`unsure` + suggested);
 *   3. the device model (tuned enum), when it is available and the owner started it: a valid answer decides;
 *   4. the other basic rules;
 *   5. `unsure`, when none of the four decides.
 *
 * ASYMMETRIC SAFETY RULE: only the owner's rule (step 1) gives `business` on its own. A `business` from the model, from a universal rule or
 * from an "other" rule is turned into `unsure` with `suggested: true`: the row stays on the device until the owner confirms.
 * A model failure (a time-out, an error, an answer that is not one of the four words) decides nothing: the merchant goes on to step 4,
 * exactly as if there were no model. A failure is never turned into `business` by itself; a `business` after a failure exists only
 * because a basic rule matched the description. Cancel stops the model; the merchants not yet reached go through steps 1, 2, 4 and 5.
 * Only the cleaned description and the direction reach the model, never the amount, the date or another row. Never the cloud.
 */
import type { ClockPort, TransactionModelPort } from "../ports";
import type { DeviceState } from "../types";
import { matchHealth, matchHome, matchOther, matchOwnTransfer, matchPersonalIn, matchUniversal } from "./basicRules";
import { looksLikeInstruction } from "./instructionShape";
import { CUSTOMER_PAYMENT, PAYMENT_TO_A_PERSON } from "./codeLayer";
import { buildTurn } from "./prompt";
import { ModelFailure, parseTxVerdict } from "./verdict";
import type { Label, LabelSource, MerchantRule, TxnRow } from "./types";

export const MODEL_TIMEOUT_MS = 30_000;

/** Why a label is what it is. Made by code. The screen turns it into a sentence in its language. */
export type ReasonId = "owner-rule" | "owner-move" | "person-to-person" | "instruction" | "own-transfer" | "model" | "none" | `rule:${string}`;

export interface Decision {
  label: Label;
  source: LabelSource;
  reason: ReasonId;
  /** From the owner's rule, for a mixed merchant. */
  percent?: number;
  /**
   * A `business` that no universal rule and no owner rule gave (the model, or an "other" basic rule) is only a suggestion: the label is
   * `unsure`, so the row stays on the device, and the merchant goes to the "To confirm" list with Business pre-selected.
   */
  suggested?: true;
}

export interface Progress { done: number; total: number; elapsedMs: number }
export interface CancelToken { cancelled: boolean }
export const makeCancel = (): CancelToken => ({ cancelled: false });

export interface RouterDeps {
  /** The device model, or null when there is none. */
  model: TransactionModelPort | null;
  clock: ClockPort;
  rules: Readonly<Record<string, MerchantRule>>;
  /** The owner's business line, already cleaned, or null. */
  businessLine: string | null;
  /** The owner clicked "check": the model may be used. */
  useModel: boolean;
  timeoutMs?: number;
}

export interface RouterStats {
  /** The Device_State found at the start (`unavailable` with no model). */
  deviceState: DeviceState;
  merchants: number;
  modelCalls: number;
  /** Merchants the model failed on (they went on to the other rules). */
  modelFailures: number;
  decidedBy: Record<"merchant-rule" | "code" | "model" | "basic-rules" | "unsure", number>;
  /** Merchants whose `business` is only a suggestion (model or an "other" rule). */
  toConfirm: number;
  cancelled: boolean;
}
export interface RouterResult { decisions: Map<string, Decision>; stats: RouterStats }

interface Group { key: string; first: TxnRow; count: number }

export function groupByMerchant(rows: readonly TxnRow[]): Group[] {
  const groups = new Map<string, Group>();
  for (const r of rows) {
    const g = groups.get(r.merchantKey);
    if (g) g.count += 1;
    else groups.set(r.merchantKey, { key: r.merchantKey, first: r, count: 1 });
  }
  return [...groups.values()].sort((a, b) => b.count - a.count || (a.key < b.key ? -1 : 1));
}

async function withTimeout<T>(clock: ClockPort, promise: Promise<T>, ms: number): Promise<T> {
  let handle: unknown;
  const timeout = new Promise<never>((_, reject) => { handle = clock.setTimeout(() => reject(new ModelFailure("The model took too long.")), ms); });
  try {
    return await Promise.race([promise, timeout]);
  } finally {
    clock.clearTimeout(handle);
  }
}

export async function classifyRows(
  rows: readonly TxnRow[],
  deps: RouterDeps,
  options: { onProgress?: (p: Progress) => void; cancel?: CancelToken } = {},
): Promise<RouterResult> {
  const timeoutMs = deps.timeoutMs ?? MODEL_TIMEOUT_MS;
  const groups = groupByMerchant(rows);
  const decisions = new Map<string, Decision>();
  const stats: RouterStats = {
    deviceState: "unavailable", merchants: groups.length, modelCalls: 0, modelFailures: 0,
    decidedBy: { "merchant-rule": 0, code: 0, model: 0, "basic-rules": 0, unsure: 0 }, toConfirm: 0, cancelled: false,
  };
  let state: DeviceState = "unavailable";
  if (deps.model) {
    try { state = await deps.model.state(); } catch { state = "unavailable"; }
  }
  stats.deviceState = state;
  const modelUsable = deps.model !== null && deps.useModel && state === "available";
  const started = deps.clock.now();
  let done = 0;

  for (const g of groups) {
    const { cleaned, direction } = g.first;
    let decision: Decision | null = null;

    const rule = deps.rules[g.key];
    if (rule) {
      decision = { label: rule.label, source: "merchant-rule", reason: "owner-rule", ...(rule.percent !== undefined ? { percent: rule.percent } : {}) };
      stats.decidedBy["merchant-rule"] += 1;
    } else if (g.first.thirdParty || cleaned === CUSTOMER_PAYMENT || cleaned === PAYMENT_TO_A_PERSON) {
      decision = { label: "unsure", source: "basic-rules", reason: "person-to-person" };
      stats.decidedBy.code += 1;
    } else if (looksLikeInstruction(cleaned)) {
      // A description that reads like an instruction is never shown to the model (the real model obeyed two of them): `unsure`, no Suggestion.
      decision = { label: "unsure", source: "basic-rules", reason: "instruction" };
      stats.decidedBy.code += 1;
    } else if (matchOwnTransfer(cleaned, direction)) {
      // A transfer between the owner's own accounts is neither income nor spending of the business: `unsure`, decided by code.
      decision = { label: "unsure", source: "basic-rules", reason: "own-transfer" };
      stats.decidedBy.code += 1;
    } else if (matchPersonalIn(cleaned, direction)) {
      // The owner's own salary, direct deposit or tax refund coming in is personal, decided by code.
      const personalIn = matchPersonalIn(cleaned, direction)!;
      decision = { label: "personal", source: "basic-rules", reason: `rule:${personalIn.name}` };
      stats.decidedBy.code += 1;
    } else {
      // Health and medical money is personal for any business, decided by code before the model (and before the universal rules,
      // so that a health row never goes out by another rule: wrongly keeping a row is safe, wrongly sending one is not).
      // The owner's home loan is decided here too (`matchHome`): it is personal, the model never sees it, and the Reason is "home loan".
      const health = matchHealth(cleaned, direction) ?? matchHome(cleaned, direction);
      const universal = health ? null : matchUniversal(cleaned, direction);
      if (health) {
        decision = { label: health.label, source: "basic-rules", reason: `rule:${health.name}` };
        stats.decidedBy.code += 1;
      } else if (universal) {
        // A Universal_Rule only SUGGESTS `business` (a second-opinion review, 22 Nov): the row stays on the device, the model is not asked,
        // and the merchant waits in "To confirm" with the rule's name as the reason. Only the owner sends.
        decision = { label: "unsure", source: "basic-rules", reason: `rule:${universal.name}`, suggested: true };
        stats.decidedBy.code += 1;
        stats.toConfirm += 1;
      }
    }

    if (!decision && modelUsable && !options.cancel?.cancelled) {
      stats.modelCalls += 1;
      try {
        const answer = await withTimeout(deps.clock, deps.model!.classify(buildTurn(cleaned, direction, deps.businessLine)), timeoutMs);
        const verdict = parseTxVerdict(answer);
        // A model `business` never sends by itself (asymmetric safety rule): it is a suggestion for the owner to confirm.
        decision = verdict === "business"
          ? { label: "unsure", source: "device-model", reason: "model", suggested: true }
          : { label: verdict, source: "device-model", reason: "model" };
        stats.decidedBy.model += 1;
        if (decision.suggested) stats.toConfirm += 1;
      } catch {
        // A failure decides nothing: the merchant goes on to the other rules, as if there were no model.
        stats.modelFailures += 1;
      }
    }

    if (!decision) {
      const other = matchOther(cleaned, direction);
      if (other) {
        // Only a universal rule or the owner's rule may say `business` on its own; an "other" rule's `business` is a suggestion.
        decision = other.label === "business"
          ? { label: "unsure", source: "basic-rules", reason: `rule:${other.name}`, suggested: true }
          : { label: other.label, source: "basic-rules", reason: `rule:${other.name}` };
        stats.decidedBy["basic-rules"] += 1;
        if (decision.suggested) stats.toConfirm += 1;
      }
    }
    if (!decision) {
      decision = { label: "unsure", source: "basic-rules", reason: "none" };
      stats.decidedBy.unsure += 1;
    }

    decisions.set(g.key, decision);
    done += 1;
    options.onProgress?.({ done, total: groups.length, elapsedMs: deps.clock.now() - started });
    if (options.cancel?.cancelled) stats.cancelled = true;
  }
  return { decisions, stats };
}
