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

// Every pattern below also matches an item that TOUCHES another one (no `\b` next to a letter or a digit that may belong to the
// item before): "acct 55555acct 55555" or two glued emails are two items, not one item and a survivor. `clean` also repeats the
// steps until nothing changes, so an item that only shows once its neighbour is gone is removed in the same call.
// An email: something, `@`, something. The part before `@` may be empty, so a glued second address ("a@b.testc@d.test") leaves no `@`.
const EMAIL = /[^\s@]*@[^\s@]+/g;
// Digits joined by up to three separators between groups: spaces, dashes, dots, plus signs or parentheses ("55555..1234",
// "(555) 555-0142", "+1 (555)5550142"). Blunt on purpose (Requirement 4.3).
const DIGIT_RUN = /\+?\(?\d(?:[ .()+-]{0,3}\d)*\)?/g;
// Phone shapes: ten digits with optional country code, parentheses, dots, dashes or spaces; and seven digits with a dash or dot.
const PHONE_TEN = /(?:\+\d{1,3}[ .-]?)?(?:\(\d{3}\)|(?<!\d)\d{3})[ .-]?\d{3}[ .-]?\d{4}(?!\d)/g;
const PHONE_SEVEN = /(?<!\d)\d{3}[-.]\d{4}(?!\d)/g;
// A label that says "this is an account" followed by four or more digits (the "last four" shapes included). The label may touch
// digits before it ("55555acct") or after it ("ACCT55555"); only a letter next to it makes it part of another word ("account" in "accountant").
const ACCOUNT_TOKEN = /(?<![a-z])(?:acct|account|acc|routing|rtn|iban|cuenta|ruta)(?![a-z])[\s#:.-]*\d{4,}/gi;
/** A bound on the passes. Each pass that changes the text removes at least one digit or `@` and adds none, so it always ends far sooner. */
const MAX_PASSES = MAX_DESCRIPTION_CHARS + 1;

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
  // Whitespace is collapsed BEFORE the passes: collapsing after them could join two digit groups into a new run of nine.
  let text = String(raw).slice(0, MAX_DESCRIPTION_CHARS).normalize("NFKC").replace(/\s+/g, " ").trim();
  // One pass of the four steps; repeated until a pass changes nothing (a fixed point). The marker has no digit and no `@`, so a
  // pass never makes a new item, and each item is counted once, in the pass that removes it.
  for (let pass = 0; pass < MAX_PASSES; pass += 1) {
    const before = text;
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
    if (text === before) break;
  }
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
