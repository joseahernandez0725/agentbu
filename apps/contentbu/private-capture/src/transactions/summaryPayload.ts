/**
 * What the cloud summary may see (business-data task 6A): ONE pure function builds it from the rows of "Goes to the cloud" and from
 * nothing else. Per row exactly four fields: the date, the cleaned description, the signed business amount as an integer number of cents
 * (the share for a mixed row), and the category. No Stays row, no raw text, no label, Reason, Merchant_Key, Row_Key, percentage, rule,
 * Business_Line or token has a path into it. At most 400 rows, the most recent; the payload says how many were left out.
 *
 * `summaryText` is the only text given to the model, one line per row, with the totals computed by code. `allowedNumbersText` is what the
 * number check compares the sentences with (the text plus the same amounts as the screen writes them); it is never sent.
 */
import { businessAmount, columnOf, type LabeledRow } from "./columns";
import { formatMoney } from "./money";
import { truncateDescription } from "./payload";
import type { Category, Cents } from "./types";

export const SUMMARY_ROW_CAP = 400;

export interface SummaryRow {
  date: string;
  description: string;
  /** The signed business amount in integer cents (the share for a mixed row). */
  cents: Cents;
  category: Category;
}
export interface SummaryPayload {
  /** Oldest first. */
  rows: SummaryRow[];
  /** Cloud rows that are not in `rows` because only the 400 most recent are used. */
  leftOut: number;
}
export interface SummaryTotals {
  income: Cents;
  expenses: Cents;
  net: Cents;
  incomeRows: number;
  expenseRows: number;
}

export function buildSummaryPayload(rows: readonly LabeledRow[]): SummaryPayload {
  const cloud = rows.filter((r) => columnOf(r) === "cloud");
  // The most recent first: by date, then by position in the file (both only for ordering; neither is exported).
  const recent = [...cloud].sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : b.rowNumber - a.rowNumber)).slice(0, SUMMARY_ROW_CAP);
  recent.reverse();
  const out: SummaryRow[] = recent.map((row) => {
    // Read the fields one by one: no spread of a row.
    const { date, category, cleaned } = row;
    return { date, description: truncateDescription(cleaned).replace(/\s+/g, " ").trim(), cents: businessAmount(row), category };
  });
  return { rows: out, leftOut: cloud.length - out.length };
}

/** The totals, by code (sums of integers). Income is the positive amounts, expenses the negative ones. */
export function summaryTotals(payload: SummaryPayload): SummaryTotals {
  let income = 0;
  let expenses = 0;
  let incomeRows = 0;
  let expenseRows = 0;
  for (const r of payload.rows) {
    if (r.cents > 0) { income += r.cents; incomeRows += 1; }
    else if (r.cents < 0) { expenses += r.cents; expenseRows += 1; }
  }
  return { income, expenses, net: income + expenses, incomeRows, expenseRows };
}

/** One line per row, signed integer cents, and the totals. This is the whole text the model receives (inside the marker lines). */
export function summaryText(payload: SummaryPayload): string {
  const t = summaryTotals(payload);
  const first = payload.rows[0]?.date ?? "none";
  const last = payload.rows[payload.rows.length - 1]?.date ?? "none";
  return [
    `rows: ${payload.rows.length}`,
    `older rows not included: ${payload.leftOut}`,
    `first date: ${first}`,
    `last date: ${last}`,
    `income rows: ${t.incomeRows}`,
    `expense rows: ${t.expenseRows}`,
    `income total in cents: ${t.income}`,
    `expense total in cents: ${t.expenses}`,
    `net total in cents: ${t.net}`,
    "rows (date | description | amount in cents | category):",
    ...payload.rows.map((r) => `${r.date} | ${r.description} | ${r.cents} | ${r.category}`),
  ].join("\n");
}

/**
 * The text the number check compares with: the text given to the model plus the totals and row amounts as the screen writes them
 * (`1,234.56`). Built by code from the payload only, so a number is covered only if it is a number the owner could see.
 */
export function allowedNumbersText(payload: SummaryPayload): string {
  const t = summaryTotals(payload);
  const shown = [t.income, t.expenses, t.net, ...payload.rows.map((r) => r.cents)].map(formatMoney);
  const unsigned = [t.income, t.expenses, t.net, ...payload.rows.map((r) => r.cents)].map((c) => formatMoney(Math.abs(c)));
  return [summaryText(payload), ...shown, ...unsigned].join("\n");
}
