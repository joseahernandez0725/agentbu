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

/** The dates of the payload as numbers, once each. */
export function payloadDates(payload: SummaryPayload): { y: number; m: number; d: number }[] {
  const seen = new Set<string>();
  const out: { y: number; m: number; d: number }[] = [];
  for (const r of payload.rows) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(r.date);
    if (!m || seen.has(r.date)) continue;
    seen.add(r.date);
    out.push({ y: Number(m[1]), m: Number(m[2]), d: Number(m[3]) });
  }
  return out;
}

/**
 * The numbers a sentence may write BY THEMSELVES, as written: those of the text given to the model (counts, amounts, descriptions), the same
 * amounts the way the screen writes them (`1,234.56`), and the years of the payload's dates. The days and months of the dates are NOT
 * here: a day or a month is honest only inside a date written as a date that is one of the payload's dates (`sentencesMatchNumbers` in
 * `summary.ts`), never as a bare number. Built by code from the payload only.
 */
export function allowedNumbers(payload: SummaryPayload): Set<string> {
  const t = summaryTotals(payload);
  const amounts = [t.income, t.expenses, t.net, ...payload.rows.map((r) => r.cents), ...repeatedDescriptions(payload).map((g) => g.total)];
  // The text writes each date once as `2026-03-07`; its day and month are removed here so that `03` and `07` are not bare numbers.
  const text = [summaryText(payload).replace(/\b\d{4}-\d{2}-\d{2}\b/g, " "), ...amounts.map(formatMoney), ...amounts.map((c) => formatMoney(Math.abs(c))), ...amounts.map(formatCents), ...amounts.map((c) => formatCents(Math.abs(c)))].join("\n");
  const set = new Set(writtenNumbers(text));
  for (const d of payloadDates(payload)) set.add(String(d.y));
  return set;
}
