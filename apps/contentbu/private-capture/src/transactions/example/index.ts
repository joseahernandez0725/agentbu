/**
 * The invented example for "Use the example business" (Requirement 16.2): one year of a fictional home-repair business, "Demo Home
 * Repairs" (2025). Every merchant, person, number and item in it is INVENTED; no real brand or store name appears anywhere.
 *
 * The year is in `example-year.json`: a slow winter, a busy summer, a few mixed bills (a phone, fuel), personal spending, two
 * person-to-person payments, one bank-transfer (ACH) row and three planted items (an email, an account number, a card number) that the
 * code layer removes. Each row carries a `kind` (business, mixed or personal) that only the tests read; it is NOT part of the CSV text,
 * so the screen and the router see a plain bank file with the header `Date,Description,Amount`. The business rows are also the seed of
 * the base (`transactions.csv` next to the demo profile); a test in the app's backend suite compares the two, Row_Keys included.
 *
 * The mapping is already confirmed (Requirement 3.7). Nothing here is uploaded or stored.
 */
import type { ExampleFile } from "../intake";
import year from "./example-year.json";

export type ExampleKind = "business" | "mixed" | "personal";

export interface ExampleRow {
  date: string;
  description: string;
  /** Signed, in dollars with two decimals, as a bank file writes it. */
  amount: string;
  kind: ExampleKind;
  /** Only for business rows (the base's seed file carries it). */
  category: string | null;
}

export const EXAMPLE_ROWS: readonly ExampleRow[] = year.rows as ExampleRow[];

const cell = (s: string): string => (/[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);

export const EXAMPLE: ExampleFile = {
  text: ["Date,Description,Amount", ...EXAMPLE_ROWS.map((r) => `${r.date},${cell(r.description)},${r.amount}`)].join("\n"),
  mapping: { date: 0, description: 1, amount: { kind: "signed", col: 2 }, flipSign: false, dateFormat: "YYYY-MM-DD", delimiter: "," },
};
