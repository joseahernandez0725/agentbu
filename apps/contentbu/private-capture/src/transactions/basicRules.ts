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
  /** When set, the rule matches only money in that direction (payroll services and tax agencies: money out only). */
  direction?: Direction;
}

/**
 * The Universal_Rules SUGGEST `business` for any business; they never send by themselves (a second-opinion review, 22 Nov: payroll and
 * tax rows coming in, a home's electric bill, an auto insurance premium and a Spanish "pago seguro" all matched). The router turns a
 * match into a Suggestion (`unsure` + suggested); only the owner makes a row go to the cloud. Spanish `seguro`, `seguros` and
 * `impuesto(s)` alone are not enough ("PAGO SEGURO" is a secure payment, "IMPUESTO INCLUIDO" is a purchase with tax); phrases are.
 */
export const UNIVERSAL_RULES: readonly BasicRule[] = [
  { name: "rent", label: "business", pattern: /\b(?:rent|lease|property management|prop mgmt|alquiler|renta|arrendamiento)\b(?![- ]a\b)/i, example: "PROPERTY MANAGEMENT RENT PAYMENT" },
  { name: "utilities", label: "business", pattern: /\b(?:electric|electricity|utility|utilities|water and power|water & power|sewer|internet service|electricidad|servicios p[uú]blicos|luz y agua|agua y luz|pago de luz)\b/i, example: "CITY WATER AND POWER UTILITY BILL" },
  // Only insurance that is plainly of a business (23 Nov, first real evaluation: plain auto insurance was suggested as business). Auto, home,
  // renters, life and health insurance is often personal, so it goes to the model like any merchant.
  { name: "insurance", label: "business", pattern: /\b(?:(?:general|professional|product|products|public|cyber|employer'?s?) liability|liability insurance|workers'? ?comp(?:ensation)?|commercial (?:insurance|auto|property|general|umbrella|liability|policy|premium)|business (?:insurance|owner'?s?|policy|auto|liability|property)|businessowner'?s?|(?:surety|fidelity|performance|license) bond|bond (?:premium|insurance)|fleet (?:insurance|auto|policy|premium)|errors (?:and|&) omissions|p[oó]liza de responsabilidad|seguro (?:del|de) (?:negocio|empresa|flotilla)|seguro (?:de )?responsabilidad|seguro comercial|compensaci[oó]n (?:de )?trabajadores)\b/i, example: "GENERAL LIABILITY INSURANCE PREMIUM" },
  { name: "bank fees", label: "business", pattern: /\b(?:service fee|monthly fee|maintenance fee|wire fee|overdraft|nsf fee|bank fee|comisi[oó]n bancaria|cuota de mantenimiento)\b/i, example: "MONTHLY SERVICE FEE" },
  { name: "payroll", label: "business", pattern: /\b(?:payroll|paychex|n[oó]mina)\b/i, example: "ACME PAYROLL SVCS", direction: "out" },
  { name: "tax agency", label: "business", pattern: /\b(?:irs|eftps|franchise tax|sales tax|state tax|dept of revenue|department of revenue|hacienda|pago de impuestos?|declaraci[oó]n de impuestos|impuestos? (?:federal(?:es)?|estatal(?:es)?|de ventas|sobre la renta))\b/i, example: "EFTPS TAX PAYMENT", direction: "out" },
];

/**
 * HEALTH_RULES say `personal` for ANY business, in code, before the model (the model never sees the row). Health and medical spending is
 * the owner's, not the business's, so it stays on the device unless the owner made a rule for that merchant (the owner's rule is step 1).
 *
 * Decided and documented here:
 *  - Only money going OUT. A `copay` or a clinic name on money coming IN is a customer paying a health business; that is not personal.
 *  - A name that also says the merchant SELLS TO BUSINESSES (supply, wholesale, equipment, distributor, vendor, and the Spanish
 *    mayorista, suministros, insumos, equipo, distribuidora, proveedor, materiales) is not a health row: "MEDICAL SUPPLY WHOLESALE" is a
 *    supplier. It is not decided by this rule; it goes on to the model and, if the model says `business`, to "To confirm".
 *  - When a description matches a health pattern AND a universal rule ("MEDICAL ... INSURANCE"), health wins: the row stays on the device
 *    and the owner can move it. Wrongly keeping a row is safe; wrongly sending one is not.
 *  - Health insurance is health money (23 Nov): "health / dental / vision insurance" and "seguro de salud / dental / de visión" match here, so
 *    they are decided before the universal insurance rule and are personal, not even suggested. "medical insurance" and "seguro médico"
 *    are already matched by `medical` and `médico`. Generic phrases only: no insurer's name. Other insurance ("GENERAL LIABILITY INSURANCE",
 *    "seguro de auto") is not health and stays a universal Suggestion.
 * Generic English and Spanish words, no industry word, written for this product.
 */
export const HEALTH_RULES: readonly BasicRule[] = [
  {
    name: "health",
    label: "personal",
    pattern: /\b(?:copay|co-pay|copago|clinic|cl[ií]nica|hospital|pharmacy|farmacia|doctor|doctora|m[eé]dic[oa]|medical|consulta|urgent care|physician|dentist|dentista|(?:health|dental|vision) insurance|seguro (?:de salud|dental|de visi[oó]n))\b/i,
    example: "FAMILY CLINIC DOCTOR COPAY",
  },
];
/**
 * HOME_RULES say `personal` for ANY business, in code, before the model: a phrase that names the owner's own home loan (24 Nov, the
 * owner's check of the published page: the real model suggested a home mortgage payment as business, it was confirmed, and the cloud
 * summary called it the business's largest expense). Money OUT only.
 *
 * Decided and documented here:
 *  - The phrase must name the HOME: `home loan`, `home mortgage`, `mortgage` with `home` near it (either order), and the Spanish
 *    `hipoteca de la casa` (also `del`, `para`, `mi`, `nuestra`), `hipoteca ... casa` and `préstamo de la casa`.
 *  - A plain `mortgage` with no home word is NOT matched: a business's own loan goes on to the model like any merchant.
 *  - Words only: `HOMEWORKS`, `HOME DEPOT`, a `home improvement loan` or a `casa` of another kind do not match.
 *  - A wrong match only keeps a row on the device, which the owner can move (and then a rule wins); a wrong miss would not be safe.
 */
export const HOME_RULES: readonly BasicRule[] = [
  {
    name: "home loan",
    label: "personal",
    pattern: /\bhome\s+(?:loan|mortgage)s?\b|\bmortgage\b.{0,30}?\bhome\b|\bhome\b.{0,30}?\bmortgage\b|\bhipoteca\s+(?:de|del|para)\s+(?:la\s+|mi\s+|nuestra\s+)?casa\b|\bhipoteca\b.{0,20}?\bcasa\b|\bpr[eé]stamo\s+(?:de|para)\s+(?:la\s+|mi\s+|nuestra\s+)?casa\b/i,
    example: "MORTGAGE PAYMENT HOME LOAN",
    direction: "out",
  },
];
/** A merchant that sells to businesses is not a health row (see above). */
export const HEALTH_SUPPLIER_WORDS = /\b(?:suppl(?:y|ies)|wholesale|equipment|distribut\w*|vendors?|inventory|mayorista|suministros?|insumos|equipos?|distribuidora|proveedor(?:es)?|materiales)\b/i;

export const OTHER_RULES: readonly BasicRule[] = [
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

/**
 * Money coming IN that is the owner's own (23 Nov, first real evaluation: the model called the owner's salary and a tax refund business).
 * Payroll, a direct deposit, a paycheck or a salary coming in, and a tax refund coming in, are `personal` by code and never reach the
 * model. (A customer's direct deposit that is income for the business is moved by the owner, who then has a rule.)
 */
export const PERSONAL_IN_RULES: readonly BasicRule[] = [
  { name: "salary", label: "personal", pattern: /\b(?:payroll|paychex|direct dep(?:osit)?|paycheck|pay check|salary|wages?|n[oó]mina|sueldo|salario|dep[oó]sito directo)\b/i, example: "ACME CORP PAYROLL DIRECT DEP", direction: "in" },
  { name: "tax refund", label: "personal", pattern: /\b(?:tax refund|tax ref|irs treas|treas \d+|devoluci[oó]n de impuestos|reembolso de impuestos)\b/i, example: "STATE TAX REFUND", direction: "in" },
];
export function matchPersonalIn(cleaned: Cleaned, direction: Direction): RuleMatch | null {
  if (direction !== "in") return null;
  return firstMatch(PERSONAL_IN_RULES, cleaned);
}

/**
 * A transfer between the owner's own accounts, in either direction: a transfer word with savings or checking (or the Spanish accounts),
 * in either order. It is not income or spending of the business, so the row is `unsure` by code and the model never sees it.
 */
const TRANSFER_WORD = "(?:transfer|xfer|transferencia)";
const OWN_ACCOUNT = "(?:savings|saving|checking|ahorros|cuenta corriente|cuenta de cheques|cuenta de ahorros)";
export const OWN_TRANSFER_PATTERN = new RegExp(`\\b${TRANSFER_WORD}\\b.{0,30}?\\b${OWN_ACCOUNT}\\b|\\b${OWN_ACCOUNT}\\b.{0,30}?\\b${TRANSFER_WORD}\\b`, "i");
export const OWN_TRANSFER_EXAMPLE = "TRANSFER TO SAVINGS";
export function matchOwnTransfer(cleaned: Cleaned, _direction: Direction): RuleMatch | null {
  return OWN_TRANSFER_PATTERN.test(cleaned) ? { name: "own transfer", label: "unsure" } : null;
}

/** The names of the Universal_Rules. A Suggestion whose Reason is `rule:<one of these>` can be confirmed with "Confirm suggestions". */
export const UNIVERSAL_RULE_NAMES: readonly string[] = UNIVERSAL_RULES.map((r) => r.name);
export const isUniversalReason = (reason: string): boolean => reason.startsWith("rule:") && UNIVERSAL_RULE_NAMES.includes(reason.slice(5));

/**
 * Step 2 of the Decision_Order: a universal rule matched, so `business` is SUGGESTED (the router makes it `unsure` + suggested). Payroll
 * services and tax agencies match money out only: a payroll deposit or a tax refund coming in is the owner's own money.
 */
export function matchUniversal(cleaned: Cleaned, direction: Direction): RuleMatch | null {
  for (const r of UNIVERSAL_RULES) if ((r.direction === undefined || r.direction === direction) && r.pattern.test(cleaned)) return { name: r.name, label: r.label };
  return null;
}

/** Step 2 of the Decision_Order, after the person-to-person rule: health and medical money OUT is `personal` for any business (see `HEALTH_RULES`). */
export function matchHealth(cleaned: Cleaned, direction: Direction): RuleMatch | null {
  if (direction !== "out") return null;
  if (HEALTH_SUPPLIER_WORDS.test(cleaned)) return null;
  return firstMatch(HEALTH_RULES, cleaned);
}

/** Step 2, next to health: a phrase that names the owner's home loan, money OUT, is `personal` for any business (see `HOME_RULES`). */
export function matchHome(cleaned: Cleaned, direction: Direction): RuleMatch | null {
  if (direction !== "out") return null;
  return firstMatch(HOME_RULES, cleaned);
}
/** Step 4 of the Decision_Order: the other rules, after the model or when there is none. */
export function matchOther(cleaned: Cleaned, _direction: Direction): RuleMatch | null {
  return firstMatch(OTHER_RULES, cleaned);
}
