/**
 * From parsed rows to transactions: the Code_Layer, the Third_Party_Rule, the Merchant_Key and the Row_Key, in that order. This is
 * the one place where a raw description is read; everything after `clean` takes the cleaned text.
 */
import { clean } from "./codeLayer";
import { merchantKey } from "./merchantKey";
import { ordinals, rowKey } from "./rowKey";
import { applyThirdParty } from "./thirdParty";
import type { Cleaned, Direction, ParsedRow, RemovedCounts, TxnRow } from "./types";

export const directionOf = (cents: number): Direction => (cents < 0 ? "out" : "in");

export function prepareRows(parsed: readonly ParsedRow[]): TxnRow[] {
  const staged = parsed.map((p) => {
    const direction = directionOf(p.cents);
    const result = clean(p.raw);
    const generic = applyThirdParty(result.cleaned, direction);
    const cleaned: Cleaned = generic ?? result.cleaned;
    const removed: RemovedCounts = result.removed;
    return { p, direction, cleaned, removed, thirdParty: generic !== null };
  });
  const ord = ordinals(staged.map((s) => ({ date: s.p.date, direction: s.direction, cents: s.p.cents, cleaned: s.cleaned })));
  return staged.map((s, i) => ({
    rowNumber: s.p.rowNumber,
    date: s.p.date,
    cents: s.p.cents,
    direction: s.direction,
    cleaned: s.cleaned,
    removed: s.removed,
    thirdParty: s.thirdParty,
    merchantKey: merchantKey(s.cleaned, s.direction),
    rowKey: rowKey({ date: s.p.date, direction: s.direction, originalCents: s.p.cents, cleaned: s.cleaned, ordinal: ord[i] }),
  }));
}
