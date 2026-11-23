/**
 * Money as integer cents. There is no floating point in this file: amounts are read digit by digit and never converted with
 * a float parser, a number constructor or a fixed-decimals method (a test scans this file for them).
 */
import type { Cents } from "./types";

/** At most nine digits before the decimal mark (under a billion dollars), so every product below stays a safe integer. */
const MAX_INTEGER_DIGITS = 9;

export type AmountResult = { ok: true; cents: Cents; ambiguous: boolean } | { ok: false };

const MINUS = /[\u2212\u2013\u2014]/g; // unicode minus and dashes

function digitsToInt(digits: string): number {
  let n = 0;
  for (let i = 0; i < digits.length; i += 1) n = n * 10 + (digits.charCodeAt(i) - 48);
  return n;
}

/** Groups of a thousands separator: one to three digits, then groups of exactly three. */
function isGrouped(text: string, sep: string): boolean {
  const parts = text.split(sep);
  if (parts.length < 2) return false;
  if (!/^\d{1,3}$/.test(parts[0])) return false;
  return parts.slice(1).every((p) => /^\d{3}$/.test(p));
}

/**
 * Reads a bank amount: currency signs, thousands separators, a decimal comma or point, a leading minus, a trailing minus and
 * parentheses for negatives. `flip` changes the sign (for banks that write expenses as positive numbers).
 * `ambiguous` is true for one separator followed by exactly three digits (`1,234`): read as a thousands separator, flagged to the owner.
 */
export function parseAmountToCents(text: string, options: { flip?: boolean } = {}): AmountResult {
  let s = text.replace(MINUS, "-").trim();
  if (s === "") return { ok: false };
  let negative = false;
  if (/^\(.*\)$/.test(s)) {
    negative = true;
    s = s.slice(1, -1).trim();
  }
  s = s.replace(/[$\u20ac\u00a3\s]/g, "");
  if (s.startsWith("-")) { negative = true; s = s.slice(1); }
  else if (s.startsWith("+")) s = s.slice(1);
  if (s.endsWith("-")) { negative = true; s = s.slice(0, -1); }
  if (s === "" || !/^[\d.,]+$/.test(s) || !/\d/.test(s)) return { ok: false };

  let integerPart: string;
  let fraction = "";
  let ambiguous = false;
  const lastSep = Math.max(s.lastIndexOf("."), s.lastIndexOf(","));
  if (lastSep === -1) {
    integerPart = s;
  } else {
    const sep = s[lastSep];
    const before = s.slice(0, lastSep);
    const after = s.slice(lastSep + 1);
    if (after.length === 0 || !/^\d+$/.test(after)) return { ok: false };
    if (after.length <= 2) {
      // The last separator is the decimal mark. What is before it is plain digits, nothing (".50"), or grouped by the other separator.
      const other = sep === "." ? "," : ".";
      if (before === "") integerPart = "0";
      else if (/^\d+$/.test(before)) integerPart = before;
      else if (isGrouped(before, other)) integerPart = before.split(other).join("");
      else return { ok: false };
      fraction = after;
    } else if (after.length === 3) {
      // Thousands separators only: every separator is the same and the groups are right.
      if (!isGrouped(s, sep)) return { ok: false };
      integerPart = s.split(sep).join("");
      ambiguous = s.split(sep).length === 2;
    } else {
      return { ok: false };
    }
  }
  if (integerPart.length === 0 || integerPart.length > MAX_INTEGER_DIGITS) return { ok: false };
  let cents = digitsToInt(integerPart) * 100 + digitsToInt(fraction.padEnd(2, "0"));
  if (negative) cents = -cents;
  if (options.flip) cents = -cents;
  return { ok: true, cents: cents === 0 ? 0 : cents, ambiguous };
}

/** `-1234.56`: the plain two-place decimal string used on the wire and in the receipt. Exact for any safe integer. */
export function formatCents(cents: Cents): string {
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(cents);
  const whole = (abs - (abs % 100)) / 100;
  const frac = abs % 100;
  return `${sign}${whole}.${frac < 10 ? "0" : ""}${frac}`;
}

/** `-1,234.56`: the same with thousands separators, for the screen. */
export function formatMoney(cents: Cents): string {
  const plain = formatCents(cents);
  const sign = plain.startsWith("-") ? "-" : "";
  const [whole, frac] = plain.replace("-", "").split(".");
  let grouped = "";
  for (let i = 0; i < whole.length; i += 1) {
    if (i > 0 && (whole.length - i) % 3 === 0) grouped += ",";
    grouped += whole[i];
  }
  return `${sign}${grouped}.${frac}`;
}

/**
 * The business share of a mixed row: `sign * round_half_away_from_zero(|cents| * percent / 100)`, integer arithmetic only.
 * `percent` is a whole number from 1 to 99 (the owner's rule); anything else is a programming error.
 */
export function shareCents(cents: Cents, percent: number): Cents {
  if (!Number.isInteger(percent) || percent < 1 || percent > 99) throw new RangeError("percent must be a whole number from 1 to 99");
  const abs = Math.abs(cents);
  const scaled = abs * percent + 50;
  const share = (scaled - (scaled % 100)) / 100;
  // A negative amount whose share rounds to zero is 0, never -0.
  return cents < 0 && share !== 0 ? -share : share;
}
