/**
 * What is sent: ONE pure function builds it from the Cloud_Column rows, with a fixed list of five fields (the date, the direction, the share
 * in integer cents, the cleaned description, the Row_Key) and nothing else. The Reason, the
 * label, the percentage, the Merchant_Key, the raw text, the rules and the original amount of a mixed row have no path into it.
 * A test feeds poisoned values in every other field and checks that none of them appears.
 */
import { businessAmount, columnOf, type LabeledRow } from "./columns";
import type { OutboundRow } from "./types";

export const DESCRIPTION_MAX = 120;
export const BATCH_SIZE = 500;

/** At most 120 characters, cut at a word boundary when there is one. */
export function truncateDescription(text: string): string {
  if (text.length <= DESCRIPTION_MAX) return text;
  const cut = text.slice(0, DESCRIPTION_MAX);
  const space = cut.lastIndexOf(" ");
  return (space > 0 ? cut.slice(0, space) : cut).trimEnd();
}

/** A control character cannot be sent (the base refuses it): it becomes a space. */
const CONTROL = /[\u0000-\u001f\u007f]/g;

export function buildOutbound(rows: readonly LabeledRow[]): OutboundRow[] {
  const out: OutboundRow[] = [];
  for (const row of rows) {
    if (columnOf(row) !== "cloud") continue;
    // Read the fields one by one: no spread of a row.
    const { date, direction, cleaned, rowKey } = row;
    out.push({ date, direction, shareCents: businessAmount(row), description: truncateDescription(cleaned).replace(CONTROL, " "), rowKey });
  }
  return out;
}

export function batches<T>(rows: readonly T[], size = BATCH_SIZE): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < rows.length; i += size) out.push(rows.slice(i, i + size));
  return out;
}
