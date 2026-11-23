/**
 * A small CSV parser: a state machine over the text, not a regex. It handles quoted fields, doubled quotes, delimiters and
 * line breaks inside quotes, CRLF and LF, a byte-order mark and a last line with no line break. The limits (2 MB, 10,000 data rows)
 * are checked before and while parsing, so a huge file stops early. Errors name a problem, never the content.
 */
export type Delimiter = "," | ";" | "\t";
export const DELIMITERS: readonly Delimiter[] = [",", ";", "\t"];
export const MAX_FILE_CHARS = 2 * 1024 * 1024;
export const MAX_DATA_ROWS = 10_000;

export type CsvProblem = "too-large" | "too-many-rows" | "empty" | "unclosed-quote";
export type CsvResult = { ok: true; rows: string[][]; delimiter: Delimiter } | { ok: false; problem: CsvProblem };

/** The delimiter that splits the first lines most consistently, outside quotes. Comma wins ties. */
export function detectDelimiter(text: string): Delimiter {
  const lines: string[] = [];
  let line = "";
  let inQuotes = false;
  for (let i = 0; i < text.length && lines.length < 5; i += 1) {
    const ch = text[i];
    if (ch === '"') inQuotes = !inQuotes;
    if (!inQuotes && (ch === "\n" || ch === "\r")) {
      if (line !== "") lines.push(line);
      line = "";
    } else {
      line += ch;
    }
  }
  if (line !== "") lines.push(line);
  let best: Delimiter = ",";
  let bestScore = 0;
  for (const d of DELIMITERS) {
    const counts = lines.map((l) => {
      let n = 0;
      let q = false;
      for (const ch of l) {
        if (ch === '"') q = !q;
        else if (!q && ch === d) n += 1;
      }
      return n;
    });
    if (counts.length === 0 || counts[0] === 0) continue;
    const consistent = counts.filter((c) => c === counts[0]).length;
    const score = consistent * 1000 + counts[0];
    if (score > bestScore) { best = d; bestScore = score; }
  }
  return best;
}

export function parseCsv(input: string, options: { delimiter?: Delimiter } = {}): CsvResult {
  if (input.length > MAX_FILE_CHARS) return { ok: false, problem: "too-large" };
  const text = input.charCodeAt(0) === 0xfeff ? input.slice(1) : input;
  if (text.trim() === "") return { ok: false, problem: "empty" };
  const delimiter = options.delimiter ?? detectDelimiter(text);
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let inQuotes = false;
  let quotedField = false;
  const endField = () => { row.push(field); field = ""; quotedField = false; };
  const endRow = (): CsvProblem | null => {
    endField();
    // A line with one empty cell is an empty line: skipped.
    if (!(row.length === 1 && row[0] === "")) rows.push(row);
    row = [];
    return rows.length > MAX_DATA_ROWS + 1 ? "too-many-rows" : null;
  };
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') { field += '"'; i += 1; }
        else inQuotes = false;
      } else {
        field += ch;
      }
      continue;
    }
    if (ch === '"' && field === "" && !quotedField) { inQuotes = true; quotedField = true; continue; }
    if (ch === delimiter) { endField(); continue; }
    if (ch === "\r" || ch === "\n") {
      if (ch === "\r" && text[i + 1] === "\n") i += 1;
      const problem = endRow();
      if (problem) return { ok: false, problem };
      continue;
    }
    field += ch;
  }
  if (inQuotes) return { ok: false, problem: "unclosed-quote" };
  if (field !== "" || row.length > 0) {
    const problem = endRow();
    if (problem) return { ok: false, problem };
  }
  if (rows.length === 0) return { ok: false, problem: "empty" };
  return { ok: true, rows, delimiter };
}

/** The inverse of `parseCsv` for rows without a lone empty cell: used by the round-trip property. LF line endings. */
export function serializeCsv(rows: string[][], delimiter: Delimiter = ","): string {
  const cell = (c: string) => (/[",;\t\r\n]/.test(c) || c.startsWith('"') ? `"${c.replace(/"/g, '""')}"` : c);
  return rows.map((r) => r.map(cell).join(delimiter)).join("\n");
}
