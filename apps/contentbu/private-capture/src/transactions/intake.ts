/**
 * The intake: choose a file (or the example), confirm the column mapping once, read the rows. A small state machine with no DOM.
 *
 * What it keeps: the parsed table, in memory only, for as long as the page is open. It never writes the file text, a row or a
 * description to storage, a cookie, the URL, the console or an error message; the one thing it saves is the mapping (column
 * positions and choices) under the header's signature. This is the only file that makes a `Raw` description.
 */
import type { StoragePort } from "../ports";
import { parseDate, type DateFormat } from "./csv/dates";
import {
  guessMapping, headerSignature, loadMapping, saveMapping, validMapping, type AmountMapping, type Mapping,
} from "./csv/mapping";
import { MAX_DATA_ROWS, MAX_FILE_CHARS, parseCsv, type CsvProblem, type Delimiter } from "./csv/parse";
import { parseAmountToCents } from "./money";
import type { ParsedRow, Raw } from "./types";

export const MAX_ROW_ERRORS = 20;
const PREVIEW_ROWS = 5;

export type IntakeProblem = CsvProblem | "not-csv" | "no-rows" | "mapping-incomplete" | "mapping-invalid" | "no-readable-rows";
export type RowErrorKind = "columns" | "date" | "amount" | "description";
export interface RowError { row: number; kind: RowErrorKind }

export type IntakeState =
  | { kind: "choose" }
  | { kind: "loading" }
  | { kind: "error"; problem: IntakeProblem }
  | {
      kind: "mapping";
      /** The header cells, to name the columns on screen. */
      header: string[];
      /** The first five data rows, to check the choice by eye. */
      preview: string[][];
      delimiter: Delimiter;
      mapping: Mapping | null;
      /** Where the mapping came from. */
      source: "saved" | "guessed" | "none" | "example";
      missing: ("date" | "description" | "amount")[];
      dataRows: number;
    }
  | { kind: "ready"; rows: ParsedRow[]; errors: RowError[]; errorCount: number; ambiguousAmounts: number };

/** The invented example: a CSV text and the mapping that is already confirmed for it (Requirement 3.7). */
export interface ExampleFile { text: string; mapping: Mapping }

const asRaw = (s: string) => s as Raw;

function readAmount(cells: string[], amount: AmountMapping, flip: boolean): { cents: number; ambiguous: boolean } | null {
  if (amount.kind === "signed") {
    const r = parseAmountToCents(cells[amount.col] ?? "", { flip });
    return r.ok ? { cents: r.cents, ambiguous: r.ambiguous } : null;
  }
  const inText = (cells[amount.in] ?? "").trim();
  const outText = (cells[amount.out] ?? "").trim();
  const inn = inText === "" ? null : parseAmountToCents(inText);
  const out = outText === "" ? null : parseAmountToCents(outText);
  if (inn && !inn.ok) return null;
  if (out && !out.ok) return null;
  const a = inn?.ok ? Math.abs(inn.cents) : 0;
  const b = out?.ok ? Math.abs(out.cents) : 0;
  if (inn === null && out === null) return null;
  if (a !== 0 && b !== 0) return null; // money in and money out on one row: the owner must look at it
  const ambiguous = Boolean((inn?.ok && inn.ambiguous) || (out?.ok && out.ambiguous));
  return { cents: a !== 0 ? a : b !== 0 ? -b : 0, ambiguous };
}

export class Intake {
  state: IntakeState = { kind: "choose" };
  private table: string[][] = [];
  private delimiter: Delimiter = ",";
  private text: string | null = null;

  constructor(private readonly storage: StoragePort) {}

  reset(): void {
    this.table = [];
    this.text = null;
    this.state = { kind: "choose" };
  }

  /** `byteLength` is the file's size, to refuse a large file before reading it (File.size). */
  loadText(text: string, options: { delimiter?: Delimiter; example?: ExampleFile } = {}): IntakeState {
    this.text = text;
    return this.parse(options.delimiter, options.example?.mapping, options.example !== undefined);
  }

  /** Refuse by size before reading. Returns true when the file is too large (and sets the state). */
  refuseBySize(sizeInBytes: number): boolean {
    if (sizeInBytes > MAX_FILE_CHARS) {
      this.state = { kind: "error", problem: "too-large" };
      return true;
    }
    return false;
  }

  loadExample(example: ExampleFile): IntakeState {
    return this.loadText(example.text, { example });
  }

  setDelimiter(d: Delimiter): IntakeState {
    if (this.text === null) return this.state;
    return this.parse(d);
  }

  private parse(delimiter?: Delimiter, fixedMapping?: Mapping, isExample = false): IntakeState {
    const text = this.text ?? "";
    const parsed = parseCsv(text, delimiter ? { delimiter } : {});
    if (!parsed.ok) return (this.state = { kind: "error", problem: parsed.problem });
    if (parsed.rows.length < 2) return (this.state = { kind: "error", problem: "no-rows" });
    const [header, ...data] = parsed.rows;
    if (header.length < 2) return (this.state = { kind: "error", problem: "not-csv" });
    this.table = parsed.rows;
    this.delimiter = parsed.delimiter;
    const preview = data.slice(0, PREVIEW_ROWS);
    let mapping: Mapping | null = null;
    let source: "saved" | "guessed" | "none" | "example" = "none";
    let missing: ("date" | "description" | "amount")[] = [];
    if (fixedMapping && validMapping(fixedMapping, header.length)) {
      mapping = { ...fixedMapping, delimiter: parsed.delimiter };
      source = isExample ? "example" : "saved";
    } else {
      const saved = loadMapping(this.storage, headerSignature(header), header.length);
      if (saved) { mapping = { ...saved, delimiter: parsed.delimiter }; source = "saved"; }
      else {
        const guess = guessMapping(header, preview, parsed.delimiter);
        mapping = guess.mapping;
        missing = guess.missing;
        source = guess.mapping ? "guessed" : "none";
      }
    }
    return (this.state = { kind: "mapping", header, preview, delimiter: parsed.delimiter, mapping, source, missing, dataRows: data.length });
  }

  /** The owner changes a choice (a column, the sign, the date format). Nothing is applied until `confirm`. */
  setMapping(mapping: Mapping | null): IntakeState {
    if (this.state.kind !== "mapping") return this.state;
    return (this.state = { ...this.state, mapping, source: mapping ? "guessed" : "none", missing: [] });
  }

  /** The owner confirmed the mapping: read every row. A row that cannot be read is an error naming its number, never its content. */
  confirm(): IntakeState {
    if (this.state.kind !== "mapping") return this.state;
    const mapping = this.state.mapping;
    // An incomplete or invalid mapping is reported without leaving the mapping screen.
    if (!mapping) return { kind: "error", problem: "mapping-incomplete" };
    const header = this.table[0];
    if (!validMapping(mapping, header.length)) return { kind: "error", problem: "mapping-invalid" };
    const rows: ParsedRow[] = [];
    const errors: RowError[] = [];
    let errorCount = 0;
    let ambiguousAmounts = 0;
    const fail = (row: number, kind: RowErrorKind) => {
      errorCount += 1;
      if (errors.length < MAX_ROW_ERRORS) errors.push({ row, kind });
    };
    for (let i = 1; i < this.table.length; i += 1) {
      const cells = this.table[i];
      const rowNumber = i + 1;
      if (cells.length < 2) { fail(rowNumber, "columns"); continue; }
      const date = parseDate(cells[mapping.date] ?? "", mapping.dateFormat as DateFormat);
      if (date === null) { fail(rowNumber, "date"); continue; }
      const description = (cells[mapping.description] ?? "").trim();
      if (description === "") { fail(rowNumber, "description"); continue; }
      const amount = readAmount(cells, mapping.amount, mapping.flipSign);
      if (amount === null) { fail(rowNumber, "amount"); continue; }
      if (amount.ambiguous) ambiguousAmounts += 1;
      rows.push({ rowNumber, date, cents: amount.cents, raw: asRaw(description) });
    }
    // Like the other problems of this step, these are reported without leaving the mapping screen.
    if (rows.length > MAX_DATA_ROWS) return { kind: "error", problem: "too-many-rows" };
    if (rows.length === 0) return { kind: "error", problem: "no-readable-rows" };
    saveMapping(this.storage, headerSignature(header), mapping);
    return (this.state = { kind: "ready", rows, errors, errorCount, ambiguousAmounts });
  }
}
