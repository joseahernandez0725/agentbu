/**
 * What the cloud summary may see (business-data task 6A): ONE pure function builds it from the rows of "Goes to the cloud" and from
 * nothing else. Per row exactly three fields: the date, the cleaned description and the signed business amount as an integer number of
 * cents (the share for a mixed row). No Stays row, no raw text, no label, Reason, Merchant_Key, Row_Key, percentage, rule, Business_Line,
 * category or token has a path into it. At most 400 rows, the most recent; the payload says how many were left out.
 *
 * The category is not in the payload (22 Nov): the device answer is one word, so no row has a category that a rule decided, and a column
 * that says `other` on every row only adds noise. It comes back only when code fills it from a rule.
 *
 * Cents stay the unit everywhere in the code. Only the TEXT given to the model writes amounts as dollars and cents, written exactly as
 * the screen writes them (`formatMoney`: a sign, a thousands separator and two decimals: `-1,800.00`, `500.00`), because a model does
 * not read a count of cents as money and the owner then sees the same figure in both places. `summaryText` is the only text the model
 * receives. `allowedNumbers` is what the number check compares the sentences with; it is never sent.
 */
import { businessAmount, columnOf, type LabeledRow } from "./columns";
import { formatCents, formatMoney } from "./money";
import { truncateDescription } from "./payload";
import { writtenNumbers } from "../summary/honesty";
import type { Cents } from "./types";

export const SUMMARY_ROW_CAP = 400;
/** How many of the largest expenses and of the repeated descriptions the text lists (by code, from the payload rows). */
export const SUMMARY_TOP = 5;

export interface SummaryRow {
  date: string;
  description: string;
  /** The signed business amount in integer cents (the share for a mixed row). */
  cents: Cents;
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
    const { date, cleaned } = row;
    return { date, description: truncateDescription(cleaned).replace(/\s+/g, " ").trim(), cents: businessAmount(row) };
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

export interface RepeatedDescription { description: string; rows: number; total: Cents }

/**
 * Descriptions that appear on more than one row, by exact equality of the cleaned text (case and spacing ignored), nothing fuzzier. The
 * count and the total are by code, so a sentence about a repeat can use numbers that are in the text.
 */
export function repeatedDescriptions(payload: SummaryPayload): RepeatedDescription[] {
  const groups = new Map<string, RepeatedDescription>();
  for (const r of payload.rows) {
    const key = r.description.toLowerCase();
    const g = groups.get(key) ?? { description: r.description, rows: 0, total: 0 };
    g.rows += 1;
    g.total += r.cents;
    groups.set(key, g);
  }
  return [...groups.values()]
    .filter((g) => g.rows > 1)
    .sort((a, b) => b.rows - a.rows || Math.abs(b.total) - Math.abs(a.total) || (a.description < b.description ? -1 : 1))
    .slice(0, SUMMARY_TOP);
}

/** The largest expenses by row (the most negative first), by code. */
export function largestExpenses(payload: SummaryPayload): SummaryRow[] {
  return payload.rows
    .filter((r) => r.cents < 0)
    .sort((a, b) => a.cents - b.cents || (a.date < b.date ? -1 : a.date > b.date ? 1 : a.description < b.description ? -1 : 1))
    .slice(0, SUMMARY_TOP);
}

/**
 * The whole text the model receives (inside the marker lines): the counts and the totals computed by code, the largest expenses, the
 * repeated descriptions, and one line per row. Every amount is dollars and cents with two decimals and a minus sign for money out.
 */
export function summaryText(payload: SummaryPayload): string {
  const t = summaryTotals(payload);
  const first = payload.rows[0]?.date ?? "none";
  const last = payload.rows[payload.rows.length - 1]?.date ?? "none";
  const top = largestExpenses(payload);
  const repeated = repeatedDescriptions(payload);
  return [
    `rows: ${payload.rows.length}`,
    `older rows not included: ${payload.leftOut}`,
    `first date: ${first}`,
    `last date: ${last}`,
    `income rows: ${t.incomeRows}`,
    `expense rows: ${t.expenseRows}`,
    `income total: ${formatMoney(t.income)}`,
    `expense total: ${formatMoney(t.expenses)}`,
    `net total: ${formatMoney(t.net)}`,
    "amounts are in dollars; a minus sign is money out",
    "largest expenses (date | description | amount):",
    ...(top.length > 0 ? top.map((r) => `${r.date} | ${r.description} | ${formatMoney(r.cents)}`) : ["none"]),
    "descriptions that appear on more than one row (description | rows | total):",
    ...(repeated.length > 0 ? repeated.map((g) => `${g.description} | ${g.rows} | ${formatMoney(g.total)}`) : ["none"]),
    "rows (date | description | amount):",
    ...payload.rows.map((r) => `${r.date} | ${r.description} | ${formatMoney(r.cents)}`),
  ].join("\n");
}

/** `2026-03-07` as the numbers a sentence may write for it: the year, and the day and the month with or without a leading zero. */
function dateNumbers(date: string): string[] {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  if (!m) return [];
  return [m[1], m[2], m[3], String(Number(m[2])), String(Number(m[3]))];
}

/**
 * The numbers a sentence may write, as written: those of the text given to the model, the same amounts the way the screen writes them
 * (`1,234.56`), and the parts of each payload date (so "7 de marzo de 2026" is honest where the text says 2026-03-07). Nothing else:
 * a number that is not here is refused. Built by code from the payload only.
 */
export function allowedNumbers(payload: SummaryPayload): Set<string> {
  const t = summaryTotals(payload);
  const amounts = [t.income, t.expenses, t.net, ...payload.rows.map((r) => r.cents), ...repeatedDescriptions(payload).map((g) => g.total)];
  // The text writes amounts as the screen does (`-1,800.00`). The same value without the thousands separator (`1800.00`) is the same
  // number, so it is accepted too; any other value is not.
  const text = [summaryText(payload), ...amounts.map(formatMoney), ...amounts.map((c) => formatMoney(Math.abs(c))), ...amounts.map(formatCents), ...amounts.map((c) => formatCents(Math.abs(c)))].join("\n");
  const set = new Set(writtenNumbers(text));
  for (const r of payload.rows) for (const n of dateNumbers(r.date)) set.add(n);
  return set;
}
