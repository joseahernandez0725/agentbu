/**
 * The Third_Party_Rule: a person-to-person payment (Zelle, Venmo, Cash App and similar, in English and Spanish) loses its whole
 * description. Money in becomes "customer payment", money out "payment to a person". The name, the memo and any reference are dropped,
 * so a pattern that misses a name cannot leak it through a description that was kept. It is code, not the model, and neither the
 * model, a Merchant_Rule nor the owner's move between columns can change it (Requirement 5.2).
 *
 * Conservative on purpose: "Zelle from ACME LLC" is treated as a person (the code cannot tell). A plain "PAYPAL *SHOP" is a merchant
 * and is not matched. A bank transfer with a name in it ("transferencia de ...") is a different case and is not matched here.
 * The patterns are written for this product.
 */
import { CUSTOMER_PAYMENT, PAYMENT_TO_A_PERSON } from "./codeLayer";
import type { Cleaned, Direction } from "./types";

const PATTERNS: RegExp[] = [
  /\bzelle\b/i,
  /\bvenmo\b/i,
  /\bcash\s?app\b/i,
  /\bapple\s?cash\b/i,
  /\bpaypal\b.*\b(?:friends|family|amigos|familia|inst(?:ant)?\s?xfer|instant transfer|p2p)\b/i,
  /\b(?:friends|family)\s*(?:and|&)\s*(?:friends|family)\b/i,
  /\bpago\s+(?:a|de)\b.*\b(?:zelle|venmo|cashapp)\b/i,
  /\benv[ií]o\s+(?:a|de)\b.*\b(?:zelle|venmo|cashapp)\b/i,
];

/** True when the description has the shape of a person-to-person payment. */
export function isPersonToPerson(cleaned: string): boolean {
  return PATTERNS.some((p) => p.test(cleaned));
}

/** The generic description for a person-to-person payment, or null when the description is not one. */
export function applyThirdParty(cleaned: Cleaned, direction: Direction): Cleaned | null {
  if (!isPersonToPerson(cleaned)) return null;
  return direction === "in" ? CUSTOMER_PAYMENT : PAYMENT_TO_A_PERSON;
}
