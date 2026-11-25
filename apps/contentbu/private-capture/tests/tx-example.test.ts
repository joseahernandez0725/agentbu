// business-data task 11.2: the invented example year of "Use the example business". Every value in it is invented.
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { EXAMPLE, EXAMPLE_ROWS } from "../src/transactions/example";
import { Intake } from "../src/transactions/intake";
import { prepareRows } from "../src/transactions/rows";
import { MemoryStorage } from "./fakes";

function readyRows() {
  const intake = new Intake(new MemoryStorage());
  intake.loadExample(EXAMPLE);
  const ready = intake.confirm();
  if (ready.kind !== "ready") throw new Error("the example must be ready");
  return { ready, rows: prepareRows(ready.rows) };
}

const SEED = resolve(__dirname, "../../../../agentbu/industries/construction/businesses/demo-home-repairs/transactions.csv");

describe("the example year", () => {
  it("is one invented year of dated rows, in date order, in the file's plain bank format", () => {
    expect(EXAMPLE.text.split("\n")[0]).toBe("Date,Description,Amount");
    expect(EXAMPLE_ROWS.length).toBeGreaterThan(300);
    expect(EXAMPLE_ROWS.length).toBeLessThan(500);
    const dates = EXAMPLE_ROWS.map((r) => r.date);
    expect(dates.every((d) => d.startsWith("2025-"))).toBe(true);
    expect([...dates].sort()).toEqual(dates);
    expect(new Set(dates.map((d) => d.slice(0, 7))).size).toBe(12);
    // The kind is for the tests only: it is not a column of the text.
    expect(EXAMPLE.text).not.toMatch(/business|mixed|personal/i);
    expect(EXAMPLE_ROWS.every((r) => ["business", "mixed", "personal"].includes(r.kind))).toBe(true);
    expect(EXAMPLE_ROWS.filter((r) => r.kind === "business").every((r) => r.category !== null)).toBe(true);
    expect(EXAMPLE_ROWS.filter((r) => r.kind !== "business").every((r) => r.category === null)).toBe(true);
  });

  it("reads with its mapping, with no row error and no ambiguous amount", () => {
    const { ready } = readyRows();
    expect(ready.rows).toHaveLength(EXAMPLE_ROWS.length);
    expect(ready.errorCount).toBe(0);
    expect(ready.ambiguousAmounts).toBe(0);
  });

  it("has a few mixed bills (a phone and fuel), personal rows, and business rows of every kind of cost", () => {
    const kinds = (k: string) => EXAMPLE_ROWS.filter((r) => r.kind === k);
    expect(new Set(kinds("mixed").map((r) => r.description))).toEqual(new Set(["BAYLINE WIRELESS PHONE PAYMENT", "HILLSIDE FUEL STATION"]));
    expect(kinds("personal").length).toBeGreaterThan(60);
    const cats = new Set(kinds("business").map((r) => r.category));
    for (const c of ["income", "materials", "vehicle", "insurance", "software", "payroll", "rent", "marketing", "taxes", "fees"]) expect(cats.has(c), c).toBe(true);
  });

  it("removes the three planted items (an email, an account number, a card number) before anything else reads the row", () => {
    const { rows } = readyRows();
    const planted = ["billing@oakmeadow.example.test", "0048213", "4000 1234 5678 9010"];
    for (const p of planted) {
      expect(EXAMPLE.text).toContain(p); // they are in the file
      expect(rows.some((r) => r.cleaned.includes(p))).toBe(false); // and in no cleaned description
    }
    const total = rows.reduce((n, r) => n + r.removed.total, 0);
    expect(total).toBe(3);
    expect(rows.reduce((n, r) => n + r.removed.email, 0)).toBe(1);
    expect(rows.reduce((n, r) => n + r.removed.account, 0)).toBe(1);
    expect(rows.reduce((n, r) => n + r.removed.card, 0)).toBe(1);
  });

  it("has two person-to-person payments, and the code keeps their names off every cleaned description", () => {
    const { rows } = readyRows();
    const p2p = rows.filter((r) => r.thirdParty);
    expect(p2p.map((r) => [r.direction, r.cleaned])).toEqual([["out", "payment to a person"], ["in", "customer payment"]]);
    for (const name of ["JORDAN", "PARK", "CASEY", "MORGAN"]) expect(rows.some((r) => r.cleaned.toUpperCase().includes(name))).toBe(false);
  });

  it("has one bank-transfer (ACH) row that shares its merchant with the plain rows of the same merchant", () => {
    const { rows } = readyRows();
    const ach = rows.filter((r) => /^ACH DEBIT/.test(r.cleaned));
    expect(ach).toHaveLength(1);
    const plain = rows.find((r) => r.cleaned === "COPPERLINE PLUMBING SUPPLY");
    expect(plain).toBeDefined();
    expect(ach[0].merchantKey).toBe(plain!.merchantKey);
  });

  it("gives every row its own Row_Key, a SHA-256 hex", () => {
    const { rows } = readyRows();
    expect(new Set(rows.map((r) => r.rowKey)).size).toBe(rows.length);
    expect(rows.every((r) => /^[0-9a-f]{64}$/.test(r.rowKey))).toBe(true);
  });

  it("shows the slow winter in the months' income, and the busy summer", () => {
    const income = new Map<string, number>();
    for (const r of EXAMPLE_ROWS.filter((x) => x.kind === "business")) {
      const cents = Math.round(Number(r.amount) * 100);
      if (cents > 0) income.set(r.date.slice(5, 7), (income.get(r.date.slice(5, 7)) ?? 0) + cents);
    }
    const of = (...m: string[]) => m.map((x) => income.get(x) ?? 0);
    expect(Math.max(...of("12", "01", "02"))).toBeLessThan(Math.min(...of("06", "07", "08")) / 2);
  });

  it("uses no real brand or store name", () => {
    const text = EXAMPLE.text.toLowerCase();
    for (const mark of ["home depot", "lowe", "walmart", "costco", "safeway", "target", "amazon", "netflix", "spotify", "verizon", "shell", "chevron", "zelle", "venmo", "paypal", "cash app", "uber", "starbucks", "mcdonald", "ikea", "apple", "google", "square"]) {
      expect(text, mark).not.toContain(mark);
    }
  });

  it.skipIf(!existsSync(SEED))("its business rows are the base's seed file, Row_Keys included (read as data, never imported)", () => {
    const { rows } = readyRows();
    const kinds = EXAMPLE_ROWS.map((r) => r.kind);
    const seed = readFileSync(SEED, "utf-8").trimEnd().split(/\r?\n/).slice(1).map((l) => l.split(","));
    const business = rows.filter((_, i) => kinds[i] === "business");
    expect(seed).toHaveLength(business.length);
    business.forEach((r, i) => {
      expect(seed[i][0]).toBe(r.date);
      expect(Math.round(Number(seed[i][1]) * 100)).toBe(r.cents);
      expect(seed[i][3]).toBe(r.cleaned);
      expect(seed[i][4]).toBe(r.rowKey);
    });
  });
});
