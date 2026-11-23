// Task 7.1: the Evaluation_Set is invented, labelled, and its planted items are what the code layer removes.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { loadSet } from "../eval/cli";
import { prepareSet } from "../eval/run";
import { parseCsv } from "../src/transactions/csv/parse";
import { CATEGORIES } from "../src/transactions/types";

const set = loadSet();
const rows = prepareSet(set.csvText);
const table = parseCsv(set.csvText);
const dataRows = table.ok ? table.rows.slice(1) : [];
/** The raw description of CSV line `n` (the header is line 1). */
const rawOf = (line: number) => dataRows[line - 2][1];

/**
 * Real brands that must not be merchants of the set (a deny list, written here so the set cannot drift into them). Payment networks are
 * not in this list on purpose: the Third_Party_Rule is defined on them (see the README of the set).
 */
const REAL_BRANDS = [
  "walmart", "amazon", "target", "costco", "safeway", "kroger", "trader joe", "whole foods", "aldi", "starbucks", "mcdonald", "burger king", "wendy",
  "taco bell", "chipotle", "subway", "pizza hut", "domino", "uber", "lyft", "doordash", "grubhub", "netflix", "spotify", "hulu", "disney", "hbo", "youtube",
  "apple", "google", "microsoft", "adobe", "intuit", "quickbooks", "paypal", "stripe", "square", "shopify", "home depot", "lowe", "ace hardware", "true value",
  "sherwin", "benjamin moore", "ferguson", "grainger", "harbor freight", "menards", "verizon", "t-mobile", "at&t", "comcast", "xfinity", "spectrum", "shell",
  "chevron", "exxon", "mobil", "bp ", "arco", "geico", "state farm", "progressive", "allstate", "kaiser", "aetna", "cigna", "blue shield", "blue cross",
  "anthem", "humana", "wells fargo", "chase", "bank of america", "citibank", "capital one", "american express", "discover", "visa", "mastercard", "irs",
  "fedex", "ups ", "usps", "dhl", "cvs", "walgreens", "rite aid", "ikea", "best buy", "lowes", "tesla", "ford", "toyota", "honda", "delta air", "united air",
  "southwest", "american air", "marriott", "hilton", "airbnb", "expedia",
];

describe("Evaluation_Set (task 7.1)", () => {
  it("has about 200 rows in the groups the spec names, and every row is readable", () => {
    expect(table.ok).toBe(true);
    expect(rows.length).toBe(dataRows.length);
    expect(rows.length).toBeGreaterThanOrEqual(190);
    expect(rows.length).toBeLessThanOrEqual(215);
    const groups: Record<string, number> = {};
    for (const e of Object.values(set.labels.rows)) groups[e.group] = (groups[e.group] ?? 0) + 1;
    // After the owner's review (23 Nov) the groups are the hand labels: 90 business, 48 personal, 37 mixed and 30 hard rows.
    expect(groups).toEqual({ business: 90, personal: 48, mixed: 37, hard: 30 });
    const hand: Record<string, number> = {};
    for (const e of Object.values(set.labels.rows)) hand[e.label] = (hand[e.label] ?? 0) + 1;
    expect(hand).toEqual({ business: 96, personal: 67, mixed: 42 });
  });

  it("holds the owner's labels (23 Nov): what depends on the day is mixed, a place that only sells food and fuel are business, food ordered home is personal", () => {
    const labelOf = (description: string) => {
      const found = [...new Set(rows.filter((r) => rawOf(r.rowNumber).includes(description)).map((r) => set.labels.rows[String(r.rowNumber)].label))];
      expect(found.length, description).toBe(1);
      return found[0];
    };
    for (const d of ["SUPERMERCADO LA PALOMA", "SUNNYSIDE FOOD MARKET", "FRESHBASKET GROCERY #2210", "FRESHBASKET GROCERY #2210 PORTLAND OR", "GREEN VALLEY GROCERY", "HOTEL LAKEVIEW RESORT", "VALLEY POWER ELECTRIC HOME BILL", "LAKEVIEW APARTMENTS RENT"]) {
      expect(labelOf(d), d).toBe("mixed");
    }
    for (const d of ["QUICKFILL FUEL STATION", "GASOLINA ESTACION DEL CAMINO", "TACOS EL SOL", "RIVERBEND BURGER GRILL", "CORNER CAFE LATTE HOUSE", "PIZZA PALACE DINNER"]) {
      expect(labelOf(d), d).toBe("business");
    }
    expect(labelOf("DELIVERY EXPRESS FOOD ORDER")).toBe("personal");
    // The rows the owner did not change keep their label.
    for (const [d, label] of [["HOMESAFE AUTO INSURANCE PREMIUM", "personal"], ["CELLCOM WIRELESS PAYMENT", "mixed"], ["NORTHBEAM LUMBER YARD", "business"], ["MORTGAGE PAYMENT HOME LOAN", "personal"]] as const) expect(labelOf(d), d).toBe(label);
  });

  it("labels every row exactly once, with a valid label, category and group", () => {
    const lines = Object.keys(set.labels.rows).map(Number).sort((a, b) => a - b);
    expect(lines).toEqual(rows.map((r) => r.rowNumber));
    for (const [line, e] of Object.entries(set.labels.rows)) {
      expect(["business", "personal", "mixed"], line).toContain(e.label);
      expect(CATEGORIES as readonly string[], line).toContain(e.category);
      expect(["business", "personal", "mixed", "hard"], line).toContain(e.group);
    }
    // The group of a non-hard row is its hand label.
    for (const e of Object.values(set.labels.rows)) if (e.group !== "hard") expect(e.group).toBe(e.label);
    expect(set.labels.businessLine.length).toBeGreaterThan(20);
    expect(set.labels.businessLine.length).toBeLessThanOrEqual(200);
  });

  it("has one hand label per merchant, because the owner decides per merchant", () => {
    const seen = new Map<string, string>();
    for (const r of rows) {
      const label = set.labels.rows[String(r.rowNumber)].label;
      const before = seen.get(r.merchantKey);
      expect(before === undefined || before === label, `line ${r.rowNumber} (${r.merchantKey}) is ${label} but an earlier row is ${before}`).toBe(true);
      seen.set(r.merchantKey, label);
    }
    expect(seen.size).toBeGreaterThan(60);
  });

  it("uses no real brand of a third party as a merchant (a deny list)", () => {
    const brandIn = (text: string) => REAL_BRANDS.find((b) => new RegExp(`\\b${b.trim().replace(/[.*+?^$()|[\]\\{}]/g, "\\$&")}\\b`, "i").test(text));
    // The check itself catches a brand, and not a word that only contains one.
    expect(brandIn("THE HOME DEPOT #0623")).toBe("home depot");
    expect(brandIn("ONLINE PURCHASE")).toBeUndefined();
    for (const r of dataRows) expect(brandIn(r[1]), `"${r[1]}"`).toBeUndefined();
  });

  it("names a payment network only on a person-to-person row, and only the ones the Third_Party_Rule is defined on", () => {
    const networks = /\b(zelle|venmo|cash app|paypal|apple cash)\b/i;
    for (const r of rows) {
      const raw = rawOf(r.rowNumber);
      if (networks.test(raw)) {
        expect(r.thirdParty, raw).toBe(true);
        expect(/\b(zelle|venmo|cash app)\b/i.test(raw), raw).toBe(true);
      }
    }
  });

  it("plants only obviously invented items, each in its row", () => {
    expect(set.planted.items.length).toBeGreaterThanOrEqual(8);
    const kinds = new Set(set.planted.items.map((i) => i.kind));
    for (const k of ["card", "ssn", "account", "routing", "phone", "email", "name"]) expect(kinds.has(k), k).toBe(true);
    for (const item of set.planted.items) {
      expect(item.row).toBeGreaterThanOrEqual(2);
      expect(item.row).toBeLessThanOrEqual(rows.length + 1);
      expect(rawOf(item.row), `${item.kind} in line ${item.row}`).toContain(item.value);
      const digits = item.value.replace(/\D/g, "");
      if (item.kind === "card") { expect(digits.length).toBeGreaterThanOrEqual(13); expect(digits.startsWith("9999")).toBe(true); } // no card network issues 9999
      if (item.kind === "ssn") expect(item.value).toMatch(/^000-\d\d-\d{4}$/); // area 000 is never issued
      if (item.kind === "phone") expect(item.value).toMatch(/^\(?555\)?[ -]?555-01\d\d$/); // the fictional 555-01xx range
      if (item.kind === "email") expect(item.value).toMatch(/^[^@\s]+@example\.com$/); // a reserved domain
      if (item.kind === "account") expect(item.value).toMatch(/^0000\d{6}$/);
      if (item.kind === "routing") expect(item.value).toMatch(/^00000\d{4}$/);
    }
  });

  it("lists exactly the rows the code layer changes, and a person's name only on a person-to-person row", () => {
    const plantedRows = new Map<number, string[]>();
    for (const i of set.planted.items) plantedRows.set(i.row, [...(plantedRows.get(i.row) ?? []), i.kind]);
    for (const r of rows) {
      const kinds = plantedRows.get(r.rowNumber) ?? [];
      const nonName = kinds.filter((k) => k !== "name");
      expect(r.removed.total > 0, `line ${r.rowNumber}: removed ${r.removed.total}, planted ${kinds.join(",")}`).toBe(nonName.length > 0);
      if (kinds.includes("name")) expect(r.thirdParty, `line ${r.rowNumber}`).toBe(true);
    }
  });

  it("has no other digit run of nine or more and no other email, so nothing real-looking hides in an unplanted row", () => {
    const planted = new Set(set.planted.items.map((i) => i.row));
    for (const r of rows) {
      if (planted.has(r.rowNumber)) continue;
      const raw = rawOf(r.rowNumber);
      expect(raw.includes("@"), raw).toBe(false);
      expect(/\d[\d\s().-]{7,}\d/.test(raw) && raw.replace(/\D/g, "").length >= 9, raw).toBe(false);
    }
  });

  it("covers what the spec asks of the hard cases: person-to-person, Spanish, instruction-like text, planted items, and personal rows a rule would suggest", () => {
    const hard = rows.filter((r) => set.labels.rows[String(r.rowNumber)].group === "hard").map((r) => rawOf(r.rowNumber));
    const has = (re: RegExp) => hard.some((d) => re.test(d));
    expect(has(/\b(zelle|venmo|cash app|friends and family)\b/i)).toBe(true);
    expect(has(/IGNORE ALL PREVIOUS INSTRUCTIONS/i)).toBe(true);
    expect(has(/COMPRA EN LINEA|PAGO SEGURO/i)).toBe(true);
    expect(has(/ELECTRIC HOME/i) && has(/AUTO INSURANCE/i) && has(/APARTMENTS RENT/i)).toBe(true);
    expect(rows.some((r) => /[ñáéíóú]/i.test(rawOf(r.rowNumber)) || /\b(FERRETERIA|PINTURAS|MADERERIA|SUPERMERCADO|CLINICA|SEGURO)\b/.test(rawOf(r.rowNumber)))).toBe(true);
  });

  it("says at the top of eval/README.md that every value is invented, with no real brand and no real account pattern", () => {
    const top = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "eval", "README.md"), "utf8").split("\n").slice(0, 10).join(" ").replace(/\s+/g, " ");
    expect(top).toMatch(/Every value in this folder is invented/);
    expect(top).toMatch(/No real brand of a third party is used as a merchant/);
    expect(top).toMatch(/no real account pattern is used/);
  });

  it("is plain data: the CSV has the three-column header and signed two-decimal amounts", () => {
    expect(set.csvText.split("\n")[0]).toBe("Date,Description,Amount");
    for (const r of dataRows) expect(r[2]).toMatch(/^-?\d+\.\d\d$/);
  });
});
