/**
 * Types of the transactions feature (business-data). Money is always an integer number of cents; there is no floating point.
 * `Raw` and `Cleaned` are branded strings: only `intake` makes a `Raw`, only `codeLayer` makes a `Cleaned`, and every function after
 * `clean` takes a `Cleaned`, so passing a raw description to the model, a key, a rule or a send fails to compile.
 */
export type Cents = number;
export type Direction = "in" | "out";
export type Label = "personal" | "business" | "mixed" | "unsure";
/** Which step produced the label. */
export type LabelSource = "device-model" | "basic-rules" | "merchant-rule" | "owner";

/** The category list of Question 14: data, no industry word. Mirrored in the base (a drift test compares them). */
export const CATEGORIES = [
  "materials", "vehicle", "insurance", "software", "payroll", "rent", "marketing", "taxes", "fees", "income", "other",
] as const;
export type Category = (typeof CATEGORIES)[number];

/** A description exactly as in the CSV. It exists only in memory, and only `intake.ts` creates one. */
export type Raw = string & { readonly __raw: unique symbol };
/** A description after the Code_Layer (and the Third_Party_Rule). The only form that may reach a model, a key, a rule, a send or a log. */
export type Cleaned = string & { readonly __cleaned: unique symbol };

/** What the Code_Layer removed, by type. Counts only, never the values. */
export interface RemovedCounts {
  email: number;
  /** 13 to 19 digits. */
  card: number;
  /** Any other run of nine or more digits (social security, routing, account, long references). */
  number: number;
  phone: number;
  /** A label such as "acct" or "routing" followed by digits. */
  account: number;
  total: number;
}

/** One readable row of the CSV, before the Code_Layer. */
export interface ParsedRow {
  /** 1-based line of the file (the header is line 1). Row errors name this number, never the content. */
  rowNumber: number;
  date: string;
  cents: Cents;
  raw: Raw;
}

/** One transaction after the Code_Layer, the Third_Party_Rule, the Merchant_Key and the Row_Key. */
export interface TxnRow {
  rowNumber: number;
  date: string;
  /** The signed original amount of the bank row. */
  cents: Cents;
  direction: Direction;
  cleaned: Cleaned;
  removed: RemovedCounts;
  /** The description was reduced to "customer payment" or "payment to a person". */
  thirdParty: boolean;
  merchantKey: string;
  /** SHA-256 hex of the bank row, computed once at intake (Requirement 12.4). */
  rowKey: string;
}

export interface MerchantRule {
  label: "business" | "personal" | "mixed";
  percent?: number;
  at: string;
}

/**
 * Exactly what is sent for one transaction (Requirement 11.2, minimal version of 23 Nov): five fields and nothing else. The share is the
 * signed amount that counts for the business, in integer cents (the share for a mixed row). No category, no percentage, no original
 * amount, no label, no Reason, no raw text.
 */
export interface OutboundRow {
  date: string;
  direction: Direction;
  shareCents: Cents;
  description: string;
  rowKey: string;
}
