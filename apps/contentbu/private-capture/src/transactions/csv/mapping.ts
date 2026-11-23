/**
 * The column mapping: which column is the date, the description and the amount. It is guessed from the header names (English and
 * Spanish), confirmed by the owner, and saved under a signature of the header row, so the same bank's next file needs no new
 * confirmation. What is saved holds column positions and choices only, never a row, a header text or a description.
 */
import type { StoragePort } from "../../ports";
import { DATE_FORMATS, guessDateFormat, type DateFormat } from "./dates";
import { DELIMITERS, type Delimiter } from "./parse";

export type AmountMapping = { kind: "signed"; col: number } | { kind: "split"; in: number; out: number };
export interface Mapping {
  date: number;
  description: number;
  amount: AmountMapping;
  /** Expenses are written as positive numbers: change the sign. Only for a signed column. */
  flipSign: boolean;
  dateFormat: DateFormat;
  delimiter: Delimiter;
}

export const MAPPING_KEY_PREFIX = "pc.tx.mapping.";

const fold = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

const DATE_WORDS = ["date", "fecha", "posted", "posting date", "transaction date", "fecha de operacion", "fecha de movimiento", "fecha valor"];
const DESCRIPTION_WORDS = ["description", "descripcion", "memo", "details", "detail", "detalle", "concepto", "payee", "narrative", "referencia"];
const AMOUNT_WORDS = ["amount", "monto", "importe", "valor", "cantidad", "total"];
const DEBIT_WORDS = ["debit", "debito", "withdrawal", "withdrawals", "retiro", "retiros", "cargo", "cargos", "money out", "paid out", "salidas"];
const CREDIT_WORDS = ["credit", "credito", "deposit", "deposits", "deposito", "depositos", "abono", "abonos", "money in", "paid in", "entradas"];

function find(header: string[], words: string[], taken: Set<number>): number {
  const folded = header.map(fold);
  for (const exact of [true, false]) {
    for (let i = 0; i < folded.length; i += 1) {
      if (taken.has(i)) continue;
      if (words.some((w) => (exact ? folded[i] === w : folded[i].includes(w)))) return i;
    }
  }
  return -1;
}

export interface Guess {
  mapping: Mapping | null;
  /** What could not be guessed: the owner fills these in. */
  missing: ("date" | "description" | "amount")[];
}

/** A guess from the header names and the sample rows. Never applied without the owner's confirmation. */
export function guessMapping(header: string[], sampleRows: string[][], delimiter: Delimiter): Guess {
  const taken = new Set<number>();
  const take = (i: number) => { if (i >= 0) taken.add(i); return i; };
  const date = take(find(header, DATE_WORDS, taken));
  const debit = find(header, DEBIT_WORDS, taken);
  const credit = find(header, CREDIT_WORDS, taken);
  const description = take(find(header, DESCRIPTION_WORDS, taken));
  const amountCol = find(header, AMOUNT_WORDS, taken);
  const missing: Guess["missing"] = [];
  if (date < 0) missing.push("date");
  if (description < 0) missing.push("description");
  let amount: AmountMapping | null = null;
  if (amountCol >= 0) amount = { kind: "signed", col: amountCol };
  else if (debit >= 0 && credit >= 0) amount = { kind: "split", in: credit, out: debit };
  else missing.push("amount");
  if (missing.length > 0 || amount === null) return { mapping: null, missing };
  const samples = sampleRows.map((r) => r[date] ?? "");
  return { mapping: { date, description, amount, flipSign: false, dateFormat: guessDateFormat(samples), delimiter }, missing: [] };
}

/** A short signature of the header row: a 64-bit FNV-1a hash of the lowercased, trimmed cells. No cell text is kept. */
export function headerSignature(header: string[]): string {
  const text = header.map((h) => h.trim().toLowerCase()).join("\u001f");
  let h1 = 0x811c9dc5;
  let h2 = 0x9747b28c;
  for (let i = 0; i < text.length; i += 1) {
    const c = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 0x01000193) >>> 0;
    h2 = Math.imul(h2 ^ (c + i), 0x85ebca6b) >>> 0;
  }
  const hex = (n: number) => n.toString(16).padStart(8, "0");
  return hex(h1) + hex(h2);
}

const isCol = (n: unknown, count: number): n is number => typeof n === "number" && Number.isInteger(n) && n >= 0 && n < count;

/** True when every position is a real column and the choices are known values. */
export function validMapping(m: unknown, columnCount: number): m is Mapping {
  if (!m || typeof m !== "object") return false;
  const x = m as Record<string, unknown>;
  if (!isCol(x.date, columnCount) || !isCol(x.description, columnCount)) return false;
  if (typeof x.flipSign !== "boolean") return false;
  if (!(DATE_FORMATS as readonly unknown[]).includes(x.dateFormat)) return false;
  if (!(DELIMITERS as readonly unknown[]).includes(x.delimiter)) return false;
  const a = x.amount as Record<string, unknown> | undefined;
  if (!a || typeof a !== "object") return false;
  if (a.kind === "signed") return isCol(a.col, columnCount);
  if (a.kind === "split") return isCol(a.in, columnCount) && isCol(a.out, columnCount) && a.in !== a.out;
  return false;
}

export function saveMapping(storage: StoragePort, signature: string, mapping: Mapping): void {
  storage.set(MAPPING_KEY_PREFIX + signature, JSON.stringify(mapping));
}

/** The saved mapping for this header, or null (nothing saved, damaged, or not valid for this many columns). */
export function loadMapping(storage: StoragePort, signature: string, columnCount: number): Mapping | null {
  const raw = storage.get(MAPPING_KEY_PREFIX + signature);
  if (raw === null) return null;
  try {
    const value: unknown = JSON.parse(raw);
    return validMapping(value, columnCount) ? value : null;
  } catch {
    return null;
  }
}
