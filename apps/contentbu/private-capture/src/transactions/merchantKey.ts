/**
 * The Merchant_Key: a normalized key for a merchant, built from a Cleaned description and the direction. Rules are stored by it.
 *
 * It is a pure function of ONE description. It never looks at another description and never uses a prefix, an edit distance or any
 * similarity to join keys, so two descriptions can only share a key when they normalize to the same text, and two descriptions whose
 * words have nothing in common never do. A truncated or garbled name stays a separate key: a false merge labels a whole merchant
 * wrong, which is worse than asking the owner twice. Every list and pattern here is written for this product.
 */
import type { Cleaned, Direction } from "./types";

/** Two-letter US state and territory codes. The city and state tail is only dropped for one of these, never for "any two letters". */
const STATES = [
  "al", "ak", "az", "ar", "ca", "co", "ct", "de", "dc", "fl", "ga", "hi", "id", "il", "in", "ia", "ks", "ky", "la", "me", "md", "ma", "mi",
  "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok", "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt",
  "va", "wa", "wv", "wi", "wy", "pr", "vi", "gu", "as", "mp",
];
const ST = `(?:${STATES.join("|")})`;
const CITY = "[a-z][a-z.'-]*(?:\\s+[a-z][a-z.'-]*){0,2}";
// `, city[,] ST` at the end: the comma shows where the merchant's name stops.
const AFTER_COMMA = new RegExp(`,\\s*${CITY},?\\s+${ST}$`);
// `#123 city ST` or `123 city ST` at the end: the store or reference number shows where the name stops.
const AFTER_NUMBER = new RegExp(`(#\\s*\\d+|\\b\\d{3,}\\b)\\s+${CITY}\\s+${ST}$`);

// Bank transfer (ACH and similar) fields. A description with two or more of these labels, each followed by a colon, is a transfer.
const COMPANY_LABELS = ["orig co name", "orig company name", "originator name", "co name", "company name", "nombre de la empresa", "nombre de empresa"];
const OTHER_LABELS = [
  "orig id", "company id", "co id", "ind id", "individual id", "web id", "trace", "trace#", "trace number", "id de origen",
  "desc date", "settle date", "settlement date", "fecha", "co entry descr", "co entry description", "entry descr", "entry description",
  "entry desc", "sec", "ind name", "individual name", "descripcion", "descripción",
];
const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\#]/g, "\\$&");
const ALL_LABELS = [...COMPANY_LABELS, ...OTHER_LABELS].sort((a, b) => b.length - a.length);
const LABEL = new RegExp(`(?:^|[^a-z])(${ALL_LABELS.map(escape).join("|")})\\s*:`, "gi");

// The unlabeled format: leading "ACH DEBIT / ACH CREDIT / ACH PMT ..." and trailing "PPD ID / CCD ID / WEB ID / CTX ID / TEL ID" with
// their number (a long number is already "[removed]" by the code layer) or an optional colon. Written for this product.
const ACH_LEADING = /^ach\s+(?:debit|credit|pmt|payment|deposit|withdrawal|transfer)\s+(?=\S)/;
const ACH_TRAILING = /\s+(?:ppd|ccd|web|ctx|tel)\s*id\b.*$/;

interface Transfer { prefix: string; company: string | null }

function parseTransfer(text: string): Transfer | null {
  const hits: { label: string; start: number; end: number }[] = [];
  LABEL.lastIndex = 0;
  for (let m = LABEL.exec(text); m; m = LABEL.exec(text)) {
    const labelStart = m.index + m[0].indexOf(m[1]);
    hits.push({ label: m[1].toLowerCase(), start: labelStart, end: m.index + m[0].length });
  }
  if (hits.length < 2) return null;
  const prefix = text.slice(0, hits[0].start);
  const companyHit = hits.findIndex((h) => COMPANY_LABELS.includes(h.label));
  const company = companyHit >= 0 ? text.slice(hits[companyHit].end, hits[companyHit + 1]?.start ?? text.length) : null;
  return { prefix, company };
}

/** The key text of one description, before the direction is added. Exported for tests only through `merchantKey`. */
function normalize(cleaned: string): string {
  let text = cleaned;
  const transfer = parseTransfer(text);
  if (transfer) text = transfer.company !== null ? transfer.company : transfer.prefix;
  text = text.toLowerCase().replace(/\s+/g, " ").trim();
  // The common unlabeled bank format "ACH DEBIT <company> PPD ID 1234": the company is what is between the leading transfer words and the
  // trailing "<class> ID <number>". Only these exact format words are dropped, from this description alone; nothing is compared with
  // another description, so two different companies never share a key and the same company with another ID is one key.
  if (!transfer) text = text.replace(ACH_LEADING, "").replace(ACH_TRAILING, "");
  text = text.replace(/^(?:sq \*|tst\*|pp\*|paypal \*)\s*/, "");
  // A reference glued to a name with an asterisk ("us*2k4d1") is dropped from the asterisk on.
  text = text.replace(/(\S)\*\S*/g, "$1");
  // The city and state tail, only behind a comma or a store or reference number.
  const comma = AFTER_COMMA.exec(text);
  if (comma) text = text.slice(0, comma.index);
  else {
    const num = AFTER_NUMBER.exec(text);
    if (num) text = text.slice(0, num.index + num[1].length);
  }
  text = text
    .split("[removed]").join(" ")
    .replace(/#\s*\d+/g, " ")
    .replace(/\b\d{4}-\d{2}-\d{2}\b/g, " ")
    .replace(/\b\d{1,2}\/\d{1,2}(?:\/\d{2,4})?\b/g, " ")
    .replace(/(?:^|\s)\d+(?=\s|$)/g, " ")
    .replace(/\s+/g, " ")
    .replace(/^[\s*#:,.;/-]+|[\s*#:,.;/-]+$/g, "");
  return text;
}

export function merchantKey(cleaned: Cleaned, direction: Direction): string {
  const text = normalize(cleaned);
  return `${text === "" ? "unknown" : text}|${direction}`;
}
