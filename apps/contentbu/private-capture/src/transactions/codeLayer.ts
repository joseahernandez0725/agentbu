/**
 * The Code_Layer: plain code that removes private numbers from a description before any model, rule key, screen, send or log sees
 * it, whatever the model says. Pure, total (any string gives a result, it never throws) and idempotent (cleaning twice is cleaning once).
 *
 * It is deliberately blunt: any run of nine or more digits goes, even a reference code. A reference number lost from a description
 * costs nothing; a card number kept costs the product its promise. Rules and examples are written for this product.
 * The base repeats the same rule on receipt (agentbu/privacy.py); a drift test compares both on `tests/shared/code-layer-examples.json`.
 */
import type { Cleaned, Raw, RemovedCounts } from "./types";

export const MARKER = "[removed]";
/** Longer text is cut before cleaning: a description is a line of a bank statement, and it keeps every pattern below linear. */
export const MAX_DESCRIPTION_CHARS = 2000;

const EMAIL = /[^\s@]+@[^\s@]+/g;
// Digits joined by one space, dash or dot between groups.
const DIGIT_RUN = /\+?\d(?:[ .-]?\d)*/g;
// Phone shapes: ten digits with optional country code, parentheses, dots, dashes or spaces; and seven digits with a dash or dot.
const PHONE_TEN = /(?:\+\d{1,3}[ .-]?)?(?:\(\d{3}\)|\b\d{3})[ .-]?\d{3}[ .-]?\d{4}\b/g;
const PHONE_SEVEN = /\b\d{3}[-.]\d{4}\b/g;
// A label that says "this is an account" followed by four or more digits (the "last four" shapes included).
const ACCOUNT_TOKEN = /\b(?:acct|account|acc|routing|rtn|iban|cuenta|ruta)\b[\s#:.-]*\d{4,}/gi;

export function emptyCounts(): RemovedCounts {
  return { email: 0, card: 0, number: 0, phone: 0, account: 0, total: 0 };
}

export interface CleanResult {
  cleaned: Cleaned;
  removed: RemovedCounts;
}

function countDigits(s: string): number {
  let n = 0;
  for (let i = 0; i < s.length; i += 1) {
    const c = s.charCodeAt(i);
    if (c >= 48 && c <= 57) n += 1;
  }
  return n;
}

/** Removes the Code_Layer_Items of a raw description. The only function that makes a `Cleaned` from a `Raw`. */
export function clean(raw: Raw): CleanResult {
  const removed = emptyCounts();
  // Full-width digits and similar forms become plain ones first, so they cannot hide a number.
  let text = String(raw).slice(0, MAX_DESCRIPTION_CHARS).normalize("NFKC");
  text = text.replace(EMAIL, () => { removed.email += 1; return ` ${MARKER} `; });
  text = text.replace(DIGIT_RUN, (m) => {
    const digits = countDigits(m);
    if (digits < 9) return m;
    if (digits >= 13 && digits <= 19) removed.card += 1;
    else removed.number += 1;
    return ` ${MARKER} `;
  });
  text = text.replace(PHONE_TEN, () => { removed.phone += 1; return ` ${MARKER} `; });
  text = text.replace(PHONE_SEVEN, () => { removed.phone += 1; return ` ${MARKER} `; });
  text = text.replace(ACCOUNT_TOKEN, () => { removed.account += 1; return ` ${MARKER} `; });
  text = text.replace(/\s+/g, " ").trim();
  removed.total = removed.email + removed.card + removed.number + removed.phone + removed.account;
  return { cleaned: text as Cleaned, removed };
}

/** Cleans a line the owner wrote (the business line): the same rules as a description. Returns the text only. */
export function cleanFreeText(text: string): string {
  return clean(text as Raw).cleaned;
}

/**
 * The two generic descriptions of a person-to-person payment (Requirement 5.1). They are made here, with `clean`'s brand, so that
 * `thirdParty.ts` needs no way to make a `Cleaned` of its own.
 */
export const CUSTOMER_PAYMENT = "customer payment" as Cleaned;
export const PAYMENT_TO_A_PERSON = "payment to a person" as Cleaned;
