/**
 * Local rules: the basic filter, used when the on-device model is not available or failed. Plain code, no model, no network.
 * English and Spanish. They only say `personal` or `business` on strong evidence and return `unsure` otherwise; then the
 * owner decides. `personal` always wins over `business` (privacy first; the owner can override). The rules never see the link.
 */
import type { Verdict } from "../types";

/** Lower-case, no accents, straight apostrophes: rules are written against this form. */
export function normalize(text: string): string {
  return text.normalize("NFD").replace(/\p{M}/gu, "").replace(/[\u2018\u2019\u00b4`]/g, "'").toLowerCase();
}

interface Rule {
  name: string;
  pattern: RegExp;
}

/** Strong evidence of private life or private data. One match is enough. */
export const PERSONAL_RULES: readonly Rule[] = [
  // "4111 1111 1111 1111" (a card number written in groups).
  { name: "card-number", pattern: /\b\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{1,7}\b/ },
  // "123-45-6789" (a US social security number).
  { name: "ssn", pattern: /\b\d{3}-\d{2}-\d{4}\b/ },
  // "GB82 WEST 1234 5698 7654 32" (an IBAN).
  { name: "iban", pattern: /\b[a-z]{2}\d{2}(?: ?[a-z0-9]{4}){3,7}\b/ },
  // "password: x", "contrasena = x", "clave: x".
  { name: "password", pattern: /\b(?:password|passcode|contrasena|clave)\s*(?:is|es)?\s*[:=]\s*\S+/ },
  // "my doctor", "my wife", "my son's birthday", "my health".
  {
    name: "my-private-life-en",
    pattern:
      /\bmy\s+(?:doctor|dentist|therapist|wife|husband|girlfriend|boyfriend|mom|mother|dad|father|son|daughter|kid|kids|baby|brother|sister|parents|divorce|medication|meds|prescription|surgery|diagnosis|therapy|health|vacation|birthday|wedding)\b/,
  },
  // "mi medico", "mi esposa", "mis hijos", "mi salud".
  {
    name: "my-private-life-es",
    pattern:
      /\bmis?\s+(?:medico|medica|doctor|doctora|dentista|terapeuta|esposa|esposo|novia|novio|mama|papa|madre|padre|padres|hijo|hija|hijos|bebe|hermano|hermana|divorcio|medicacion|medicina|receta|cirugia|diagnostico|terapia|salud|vacaciones|cumpleanos|boda)\b/,
  },
  // "I feel tired", "I am sick", "I have a fever".
  { name: "feelings-en", pattern: /\bi (?:feel|felt|am feeling|am sick|got sick|have a (?:cold|fever|headache))\b/ },
  // "me siento", "estoy enferma", "tengo fiebre".
  { name: "feelings-es", pattern: /\bme siento\b|\bestoy (?:enfermo|enferma|triste|deprimido|deprimida)\b|\btengo (?:fiebre|gripe|dolor de)\b/ },
  // "dear diary", "querido diario", "I love you", "te quiero".
  { name: "diary-love", pattern: /\b(?:dear diary|querido diario|i love you|te quiero|te amo)\b/ },
];

/**
 * Generic business terms. Strong business evidence needs two different ones. The skeleton names no industry: an industry's own
 * vocabulary (from the business profile's topics) is passed in as `extraTerms`.
 */
export const BUSINESS_TERMS: readonly Rule[] = [
  { name: "customer", pattern: /\b(?:customers?|clientes?)\b/ },
  { name: "client", pattern: /\bclients?\b/ },
  { name: "invoice", pattern: /\b(?:invoices?|facturas?)\b/ },
  { name: "quote", pattern: /\b(?:quotes?|cotizacion(?:es)?|presupuestos?)\b/ },
  { name: "estimate", pattern: /\bestimates?\b/ },
  { name: "license", pattern: /\b(?:licen[cs]es?|licencias?)\b/ },
  { name: "permit", pattern: /\b(?:permits?|permisos?)\b/ },
  { name: "tax", pattern: /\b(?:tax|taxes|impuestos?|irs|deduction|deductions|deduccion|deducciones)\b/ },
  { name: "bookkeeping", pattern: /\b(?:bookkeeping|contabilidad|payroll|nomina)\b/ },
  { name: "revenue", pattern: /\b(?:revenue|ingresos)\b/ },
  { name: "supplier", pattern: /\b(?:suppliers?|vendors?|proveedor(?:es)?)\b/ },
  { name: "marketing", pattern: /\b(?:marketing|mercadeo)\b/ },
  { name: "proposal", pattern: /\b(?:proposals?|propuestas?|bids?)\b/ },
  { name: "contract", pattern: /\b(?:contracts?|contratos?)\b/ },
  { name: "price", pattern: /\b(?:prices?|pricing|precios?)\b/ },
  { name: "regulation", pattern: /\b(?:regulations?|reglamento|compliance|cumplimiento)\b/ },
  { name: "business", pattern: /\b(?:business|businesses|negocios?|empresas?)\b/ },
];

/** How many different trade terms the text uses. */
export function businessTermCount(normalized: string, extraTerms: readonly string[] = []): number {
  const extra = extraTerms.map(normalize).filter((term) => term.trim().length >= 3 && normalized.includes(term.trim())).length;
  return BUSINESS_TERMS.filter((rule) => rule.pattern.test(normalized)).length + extra;
}

/** Names of the personal rules that fire (for tests and explanations; never shown with the text). */
export function personalRulesFired(text: string): string[] {
  const n = normalize(text);
  return PERSONAL_RULES.filter((rule) => rule.pattern.test(n)).map((rule) => rule.name);
}

/**
 * The basic filter. Total: any string gives one of three values, and it never throws.
 * `extraTerms`: the business's own vocabulary (for example its profile topics); each one found counts as a trade term.
 */
export function localVerdict(text: string, extraTerms: readonly string[] = []): Verdict {
  const n = normalize(String(text ?? ""));
  if (PERSONAL_RULES.some((rule) => rule.pattern.test(n))) return "personal";
  if (businessTermCount(n, extraTerms) >= 2) return "business";
  return "unsure";
}
