// business-data tasks 1.2 and 1.3 (first half): the CSV parser, the dates and the column mapping. All samples are invented.
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { guessDateFormat, parseDate } from "../src/transactions/csv/dates";
import {
  guessMapping, headerSignature, loadMapping, MAPPING_KEY_PREFIX, saveMapping, validMapping, type Mapping,
} from "../src/transactions/csv/mapping";
import { detectDelimiter, MAX_DATA_ROWS, MAX_FILE_CHARS, parseCsv, serializeCsv, type Delimiter } from "../src/transactions/csv/parse";
import { MemoryStorage } from "./fakes";

const rows = (text: string, delimiter?: Delimiter) => {
  const r = parseCsv(text, delimiter ? { delimiter } : {});
  if (!r.ok) throw new Error(`parse failed: ${r.problem}`);
  return r;
};

describe("parseCsv: 15 bank-style samples (invented)", () => {
  const samples: [string, string, string[][], string][] = [
    ["plain comma", "Date,Description,Amount\n2026-01-05,COFFEE SHOP,-4.50\n2026-01-06,DEPOSIT,100.00", [["Date", "Description", "Amount"], ["2026-01-05", "COFFEE SHOP", "-4.50"], ["2026-01-06", "DEPOSIT", "100.00"]], ","],
    ["CRLF", "a,b\r\n1,2\r\n3,4\r\n", [["a", "b"], ["1", "2"], ["3", "4"]], ","],
    ["quoted comma", 'Date,Description,Amount\n01/05/2026,"SHOP, INC",-10.00', [["Date", "Description", "Amount"], ["01/05/2026", "SHOP, INC", "-10.00"]], ","],
    ["doubled quotes", 'a,b\n1,"say ""hi"" now"', [["a", "b"], ["1", 'say "hi" now']], ","],
    ["newline inside quotes", 'a,b\n1,"line one\nline two"\n2,x', [["a", "b"], ["1", "line one\nline two"], ["2", "x"]], ","],
    ["semicolon", "Fecha;Concepto;Importe\n05/01/2026;PAGO LUZ;-45,10", [["Fecha", "Concepto", "Importe"], ["05/01/2026", "PAGO LUZ", "-45,10"]], ";"],
    ["tab", "Date\tDetails\tAmount\n2026-01-05\tSHOP\t-3.00", [["Date", "Details", "Amount"], ["2026-01-05", "SHOP", "-3.00"]], "\t"],
    ["BOM", "\ufeffDate,Description,Amount\n2026-01-05,X,1.00", [["Date", "Description", "Amount"], ["2026-01-05", "X", "1.00"]], ","],
    ["empty trailing lines", "a,b\n1,2\n\n\n", [["a", "b"], ["1", "2"]], ","],
    ["no final newline", "a,b\n1,2", [["a", "b"], ["1", "2"]], ","],
    ["empty cells", "a,b,c\n1,,3\n,,", [["a", "b", "c"], ["1", "", "3"], ["", "", ""]], ","],
    ["split columns", "Date,Description,Debit,Credit\n2026-01-05,RENT,900.00,\n2026-01-06,DEPOSIT,,250.00", [["Date", "Description", "Debit", "Credit"], ["2026-01-05", "RENT", "900.00", ""], ["2026-01-06", "DEPOSIT", "", "250.00"]], ","],
    ["quoted amounts", 'Date,Description,Amount\n2026-01-05,SHOP,"-1,234.56"', [["Date", "Description", "Amount"], ["2026-01-05", "SHOP", "-1,234.56"]], ","],
    ["spaces kept inside cells", "a,b\n x , y ", [["a", "b"], [" x ", " y "]], ","],
    ["semicolons inside a comma file", "a,b\nx;y,z", [["a", "b"], ["x;y", "z"]], ","],
  ];
  it.each(samples)("%s", (_name, text, expected, delimiter) => {
    const r = rows(text);
    expect(r.rows).toEqual(expected);
    expect(r.delimiter).toBe(delimiter);
  });
  it("a delimiter given by the owner wins over the detected one", () => {
    expect(rows("a;b,c\n1;2,3", ",").rows[0]).toEqual(["a;b", "c"]);
    expect(rows("a;b,c\n1;2,3", ";").rows[0]).toEqual(["a", "b,c"]);
  });
  it("detects the delimiter outside quotes and prefers the one that splits the lines the same way", () => {
    expect(detectDelimiter('a,"x;y;z",b\n1,2,3')).toBe(",");
    expect(detectDelimiter("a;b;c\n1;2;3\n4;5;6")).toBe(";");
    expect(detectDelimiter("just text")).toBe(",");
  });
});

describe("parseCsv: limits and problems, checked early", () => {
  it("refuses a file over 2 MB before parsing it", () => {
    expect(parseCsv("a".repeat(MAX_FILE_CHARS + 1))).toEqual({ ok: false, problem: "too-large" });
  });
  it("accepts exactly 10,000 data rows and refuses one more", () => {
    const body = (n: number) => "a,b\n" + Array.from({ length: n }, () => "1,2").join("\n");
    expect(rows(body(MAX_DATA_ROWS)).rows).toHaveLength(MAX_DATA_ROWS + 1);
    expect(parseCsv(body(MAX_DATA_ROWS + 1))).toEqual({ ok: false, problem: "too-many-rows" });
  });
  it("says empty for nothing, whitespace or only a BOM, and an unclosed quote is a problem", () => {
    for (const t of ["", "  \n ", "\ufeff"]) expect(parseCsv(t)).toEqual({ ok: false, problem: "empty" });
    expect(parseCsv('a,b\n1,"never closed')).toEqual({ ok: false, problem: "unclosed-quote" });
  });
  it("never throws and never echoes the text in its answer, for any string", () => {
    fc.assert(
      fc.property(fc.string({ maxLength: 200 }), (text) => {
        const r = parseCsv(text);
        if (!r.ok) expect(Object.keys(r)).toEqual(["ok", "problem"]);
      }),
      { numRuns: 200 },
    );
  });
});

describe("serializeCsv and parseCsv round trip", () => {
  const cell = fc.string({ maxLength: 12 }).filter((s) => !s.includes("\ufeff"));
  // A file with no visible character at all is "empty" by design (`parseCsv` trims first), and with a tab delimiter a table of empty or
  // blank cells serializes to exactly such a file. The round trip is about files that have content, so the generator needs one.
  const hasContent = (table: string[][]) => table.some((r) => r.some((c) => c.trim() !== ""));
  it("a file of only blank cells is empty, not a table (found with numRuns 5000: [[\"\",\"\"]] with a tab)", () => {
    for (const [table, delimiter] of [[[["", ""]], "\t"], [[[" ", " "]], "\t"], [[["", ""], ["", ""]], "\t"]] as [string[][], Delimiter][]) {
      expect(parseCsv(serializeCsv(table, delimiter), { delimiter })).toEqual({ ok: false, problem: "empty" });
    }
    // With a visible delimiter the same cells are a table.
    expect(parseCsv(serializeCsv([["", ""]], ","), { delimiter: "," })).toMatchObject({ ok: true, rows: [["", ""]] });
  });
  it("parse(serialize(rows)) = rows for generated rows, with any of the three delimiters", () => {
    fc.assert(
      fc.property(
        fc.array(fc.array(cell, { minLength: 2, maxLength: 5 }), { minLength: 1, maxLength: 8 }).filter(hasContent),
        fc.constantFrom<Delimiter>(",", ";", "\t"),
        (table, delimiter) => {
          const r = parseCsv(serializeCsv(table, delimiter), { delimiter });
          expect(r.ok && r.rows).toEqual(table);
        },
      ),
      { numRuns: 200 },
    );
  });
});

describe("parseDate", () => {
  it("reads the three formats to YYYY-MM-DD", () => {
    expect(parseDate("2026-11-05", "YYYY-MM-DD")).toBe("2026-11-05");
    expect(parseDate("2026/1/5", "YYYY-MM-DD")).toBe("2026-01-05");
    expect(parseDate("11/05/2026", "MM/DD/YYYY")).toBe("2026-11-05");
    expect(parseDate("1/5/2026", "MM/DD/YYYY")).toBe("2026-01-05");
    expect(parseDate("11/05/26", "MM/DD/YYYY")).toBe("2026-11-05");
    expect(parseDate("05/11/2026", "DD/MM/YYYY")).toBe("2026-11-05");
    expect(parseDate("05-11-2026", "DD/MM/YYYY")).toBe("2026-11-05");
    expect(parseDate(" 05.11.2026 ", "DD/MM/YYYY")).toBe("2026-11-05");
  });
  it("checks the calendar: impossible dates and leap years", () => {
    for (const [t, f] of [["02/30/2026", "MM/DD/YYYY"], ["30/02/2026", "DD/MM/YYYY"], ["2026-02-29", "YYYY-MM-DD"], ["2026-04-31", "YYYY-MM-DD"], ["13/01/2026", "MM/DD/YYYY"],
      ["2026-00-10", "YYYY-MM-DD"], ["2026-10-00", "YYYY-MM-DD"], ["2100-02-29", "YYYY-MM-DD"], ["1999-12-31", "YYYY-MM-DD"], ["abc", "YYYY-MM-DD"], ["", "MM/DD/YYYY"]] as const) {
      expect(parseDate(t, f), `${t} ${f}`).toBeNull();
    }
    expect(parseDate("2028-02-29", "YYYY-MM-DD")).toBe("2028-02-29");
    expect(parseDate("2000-02-29", "YYYY-MM-DD")).toBe("2000-02-29");
    expect(parseDate("02/29/2024", "MM/DD/YYYY")).toBe("2024-02-29");
  });
  it("guesses the format from the samples", () => {
    expect(guessDateFormat(["2026-01-05", "2026-02-10"])).toBe("YYYY-MM-DD");
    expect(guessDateFormat(["13/01/2026", "05/02/2026"])).toBe("DD/MM/YYYY");
    expect(guessDateFormat(["01/13/2026", "05/02/2026"])).toBe("MM/DD/YYYY");
    expect(guessDateFormat(["01/02/2026"])).toBe("MM/DD/YYYY");
    expect(guessDateFormat([])).toBe("MM/DD/YYYY");
  });
});

describe("the column mapping", () => {
  const sample = [["2026-01-05", "SHOP", "-4.50"]];
  const headers: [string, string[], Partial<Mapping>][] = [
    ["English signed", ["Date", "Description", "Amount"], { date: 0, description: 1, amount: { kind: "signed", col: 2 } }],
    ["English with posting date and memo", ["Posting Date", "Memo", "Amount", "Balance"], { date: 0, description: 1, amount: { kind: "signed", col: 2 } }],
    ["Spanish signed", ["Fecha", "Concepto", "Importe"], { date: 0, description: 1, amount: { kind: "signed", col: 2 } }],
    ["Spanish with accents", ["Fecha de operación", "Descripción", "Monto"], { date: 0, description: 1, amount: { kind: "signed", col: 2 } }],
    ["debit and credit", ["Date", "Description", "Debit", "Credit"], { date: 0, description: 1, amount: { kind: "split", in: 3, out: 2 } }],
    ["withdrawals and deposits", ["Transaction Date", "Details", "Withdrawals", "Deposits"], { date: 0, description: 1, amount: { kind: "split", in: 3, out: 2 } }],
    ["Spanish cargos and abonos", ["Fecha", "Detalle", "Cargos", "Abonos"], { date: 0, description: 1, amount: { kind: "split", in: 3, out: 2 } }],
    ["columns in another order", ["Amount", "Payee", "Date"], { date: 2, description: 1, amount: { kind: "signed", col: 0 } }],
    ["upper case", ["DATE", "DESCRIPTION", "AMOUNT"], { date: 0, description: 1, amount: { kind: "signed", col: 2 } }],
    ["a check number column in between", ["Date", "Check No", "Description", "Amount"], { date: 0, description: 2, amount: { kind: "signed", col: 3 } }],
  ];
  it.each(headers)("guesses %s", (_name, header, expected) => {
    const g = guessMapping(header, sample, ",");
    expect(g.missing).toEqual([]);
    expect(g.mapping).toMatchObject({ ...expected, flipSign: false, delimiter: "," });
  });
  it("says what it could not guess, and guesses nothing for it", () => {
    expect(guessMapping(["When", "What"], sample, ",")).toEqual({ mapping: null, missing: ["date", "description", "amount"] });
    expect(guessMapping(["Date", "Description"], sample, ",")).toEqual({ mapping: null, missing: ["amount"] });
  });
  it("guesses the date format from the sample rows", () => {
    expect(guessMapping(["Date", "Description", "Amount"], [["13/01/2026", "x", "1"]], ",").mapping?.dateFormat).toBe("DD/MM/YYYY");
  });

  it("the signature changes when the header changes, and is the same for the same header in any case and spacing", () => {
    const a = headerSignature(["Date", "Description", "Amount"]);
    expect(headerSignature([" date", "DESCRIPTION ", "amount"])).toBe(a);
    expect(headerSignature(["Date", "Description", "Amount", "Balance"])).not.toBe(a);
    expect(headerSignature(["Date", "Amount", "Description"])).not.toBe(a);
    expect(a).toMatch(/^[0-9a-f]{16}$/);
  });
  const mapping: Mapping = { date: 0, description: 1, amount: { kind: "signed", col: 2 }, flipSign: true, dateFormat: "MM/DD/YYYY", delimiter: ";" };
  it("saves under the signature and loads it back, and holds only positions and choices", () => {
    const store = new MemoryStorage();
    const sig = headerSignature(["Date", "UNIQUEHEADERWORD", "Amount"]);
    saveMapping(store, sig, mapping);
    expect(store.writes).toHaveLength(1);
    expect(store.writes[0].key).toBe(MAPPING_KEY_PREFIX + sig);
    expect(store.writes[0].value).not.toContain("UNIQUEHEADERWORD");
    expect(loadMapping(store, sig, 3)).toEqual(mapping);
  });
  it("drops a damaged, foreign or too-wide saved mapping instead of trusting it", () => {
    const store = new MemoryStorage();
    store.set(MAPPING_KEY_PREFIX + "bad", "not json");
    store.set(MAPPING_KEY_PREFIX + "wide", JSON.stringify({ ...mapping, description: 9 }));
    store.set(MAPPING_KEY_PREFIX + "kind", JSON.stringify({ ...mapping, amount: { kind: "magic", col: 1 } }));
    store.set(MAPPING_KEY_PREFIX + "format", JSON.stringify({ ...mapping, dateFormat: "YY" }));
    store.set(MAPPING_KEY_PREFIX + "split", JSON.stringify({ ...mapping, amount: { kind: "split", in: 1, out: 1 } }));
    for (const sig of ["bad", "wide", "kind", "format", "split", "none"]) expect(loadMapping(store, sig, 3), sig).toBeNull();
    expect(validMapping(null, 3)).toBe(false);
    expect(loadMapping(store, "wide", 12)).not.toBeNull(); // valid once the file has that many columns
  });
});
