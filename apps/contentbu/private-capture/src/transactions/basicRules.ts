/**
 * The basic rules: pure code that labels only the obvious rows. English and Spanish, written for this product (no list or pattern
 * is copied from another project). They see the cleaned description and the direction, never the amount or the date. Two groups:
 *
 *  - UNIVERSAL_RULES say `business` for ANY business: rent to a landlord or property manager, utilities, insurance, bank fees,
 *    payroll services and tax agencies. They run BEFORE the model, in every Device_State, so the model is never asked about them.
 *  - OTHER_RULES run after the model, or alone when there is no model: a known consumer pattern is `personal`, a phone or fuel
 *    bill is `mixed`, an invoice or a card processor's payout is `business`. Everything else is left to `unsure`.
 *
 * Each rule has a name. The name is the Reason shown on screen (made by code, never by the model). Rent to a PERSON is already
 * "payment to a person" before these rules run, so no rule here matches it.
 */
import type { Cleaned, Direction, Label } from "./types";

export interface BasicRule {
  /** Shown on screen as the reason; the strings table has a sentence for each name. */
  name: string;
  label: Label;
  pattern: RegExp;
  /** An invented description that the rule matches (a test checks every example). */
  example: string;
}

export const UNIVERSAL_RULES: readonly BasicRule[] = [
  { name: "rent", label: "business", pattern: /\b(?:rent|lease|property management|prop mgmt|alquiler|renta|arrendamiento)\b(?![- ]a\b)/i, example: "PROPERTY MANAGEMENT RENT PAYMENT" },
  { name: "utilities", label: "business", pattern: /\b(?:electric|electricity|utility|utilities|water and power|water & power|sewer|internet service|electricidad|servicios p[uú]blicos|luz y agua|agua y luz|pago de luz)\b/i, example: "CITY WATER AND POWER UTILITY BILL" },
  { name: "insurance", label: "business", pattern: /\b(?:insurance|seguro|seguros|p[oó]liza)\b/i, example: "GENERAL LIABILITY INSURANCE PREMIUM" },
  { name: "bank fees", label: "business", pattern: /\b(?:service fee|monthly fee|maintenance fee|wire fee|overdraft|nsf fee|bank fee|comisi[oó]n bancaria|cuota de mantenimiento)\b/i, example: "MONTHLY SERVICE FEE" },
  { name: "payroll", label: "business", pattern: /\b(?:payroll|paychex|n[oó]mina)\b/i, example: "ACME PAYROLL SVCS" },
  { name: "tax agency", label: "business", pattern: /\b(?:irs|eftps|franchise tax|sales tax|state tax|dept of revenue|department of revenue|hacienda|impuestos?)\b/i, example: "EFTPS TAX PAYMENT" },
];

export const OTHER_RULES: readonly BasicRule[] = [
  { name: "health", label: "personal", pattern: /\b(?:doctor|clinic|copay|pharmacy|farmacia|hospital|medical|m[eé]dic[oa]|dentist)\b/i, example: "FAMILY CLINIC DOCTOR COPAY" },
  { name: "groceries", label: "personal", pattern: /\b(?:grocery|groceries|safeway|kroger|trader joe|whole foods|supermercado)\b/i, example: "SAFEWAY #1189 GROCERY" },
  { name: "streaming", label: "personal", pattern: /\b(?:netflix|spotify|hulu|disney ?plus|disney\+|hbo|apple music|youtube premium|prime video)\b/i, example: "NETFLIX.COM" },
  { name: "food delivery", label: "personal", pattern: /\b(?:doordash|uber ?eats|grubhub)\b/i, example: "DOORDASH ORDER" },
  { name: "phone", label: "mixed", pattern: /\b(?:verizon|at&t|t-mobile|tmobile|wireless|celular|tel[eé]fono)\b/i, example: "VERIZON WIRELESS PAYMENT" },
  { name: "fuel", label: "mixed", pattern: /\b(?:fuel|gas station|gasolina|shell oil|chevron|exxon)\b/i, example: "SHELL OIL 57444 FUEL" },
  { name: "invoice", label: "business", pattern: /\b(?:invoice|factura)\b/i, example: "WHOLESALE SUPPLY INVOICE 2002" },
  { name: "card processor", label: "business", pattern: /\b(?:square (?:inc )?(?:payout|deposit)|stripe)\b/i, example: "SQUARE INC PAYOUT" },
];

export interface RuleMatch { name: string; label: Label }

function firstMatch(rules: readonly BasicRule[], cleaned: string): RuleMatch | null {
  for (const r of rules) if (r.pattern.test(cleaned)) return { name: r.name, label: r.label };
  return null;
}

/** Step 2 of the Decision_Order: a universal rule says `business`. The direction is not used today; it is in the signature so a rule can use it. */
export function matchUniversal(cleaned: Cleaned, _direction: Direction): RuleMatch | null {
  return firstMatch(UNIVERSAL_RULES, cleaned);
}

/** Step 4 of the Decision_Order: the other rules, after the model or when there is none. */
export function matchOther(cleaned: Cleaned, _direction: Direction): RuleMatch | null {
  return firstMatch(OTHER_RULES, cleaned);
}
