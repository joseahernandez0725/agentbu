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
 * Generic business terms. Strong business evidence needs two different ones. The app code names no industry: an industry's own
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

const STOPWORDS = new Set(
  ("about after again also and are because been before between both but can could does doing each for from have how into its more most much not only other over same should some such than that the their them then there these they this those through under until upon very want what when where which while who whom why will with without would your " +
    "como con cual cuales cuando del donde entre esta este esto estos hace hacen las los muy para pero por que quien sobre sin son sus una unas uno unos puede pueden solo tambien").split(" "),
);
/** "Kitchen remodeling: what changes the cost" becomes the head phrase "kitchen remodeling" and the words kitchen, remodeling, changes, cost. */
export interface TopicTerms {
  /** The part before a colon, dash or bracket, when it has more than one word. */
  phrase: string | null;
  /** Content words of the whole topic: 4 letters or more, not a stop word, not already a generic term. */
  words: string[];
}
const wordsOf = (text: string) => normalize(text).match(/[\p{L}\p{N}]+/gu) ?? [];
export function topicTerms(topic: string): TopicTerms {
  const head = normalize(topic).split(/[:;(\u2014\u2013]|\s-\s/)[0].trim();
  const headWords = wordsOf(head);
  const phrase = headWords.length > 1 ? headWords.join(" ") : null;
  const words = [...new Set(wordsOf(topic))].filter(
    (w) => (w.length >= 4 || (headWords.length === 1 && w === headWords[0] && w.length >= 3)) && !STOPWORDS.has(w) && !BUSINESS_TERMS.some((r) => r.pattern.test(w)),
  );
  return { phrase, words };
}
/** A topic word also matches its simple forms: cost, costs; remodel, remodeling. Written against normalized text. */
function wordPattern(word: string): RegExp {
  const stem = word.replace(/(?:ing|es|ed|s)$/, "");
  return new RegExp(`\\b${(stem.length >= 3 ? stem : word).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?:ing|es|ed|e|s)?\\b`);
}
/**
 * How many different trade terms the text uses: the generic ones, plus the business's own, read from its profile topics.
 * A topic counts once for its head phrase ("kitchen remodeling") and once for each other word of it that the text uses
 * ("cost" for "costs"); words inside a matched phrase are not counted again. Two are needed for strong evidence.
 */
export function businessTermCount(normalized: string, extraTerms: readonly string[] = []): number {
  let extra = 0;
  const seen = new Set<string>();
  for (const topic of extraTerms) {
    if (typeof topic !== "string" || topic.trim().length < 3) continue;
    const { phrase, words } = topicTerms(topic);
    const phraseHit = phrase !== null && normalized.includes(phrase);
    if (phraseHit) extra += 1;
    const inPhrase = new Set(phraseHit ? wordsOf(phrase) : []);
    for (const w of words) {
      if (inPhrase.has(w) || seen.has(w)) continue;
      if (wordPattern(w).test(normalized)) {
        seen.add(w);
        extra += 1;
      }
    }
  }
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
