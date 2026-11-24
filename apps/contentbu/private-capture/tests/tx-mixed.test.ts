// business-data task 6: mixed bills and the owner's percentage. Property B5 (mixed arithmetic is code's).
// Feature: business-data, Property B5
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { applyDecisions, columnOf, mixedMerchants, setPercent, validPercent } from "../src/transactions/columns";
import { formatCents, shareCents } from "../src/transactions/money";
import { buildOutbound } from "../src/transactions/payload";
import { prepareRows } from "../src/transactions/rows";
import { classifyRows, type Decision } from "../src/transactions/router";
import { loadRules, RULES_KEY, saveRules } from "../src/transactions/rules";
import type { MerchantRule, ParsedRow, Raw } from "../src/transactions/types";
import { ModelFailure, parseTxVerdict } from "../src/transactions/verdict";
import { FakeTransactionModel, ManualClock, MemoryStorage } from "./fakes";

const parsed = (items: [string, number][]): ParsedRow[] => items.map(([d, cents], i) => ({ rowNumber: i + 2, date: "2026-02-01", cents, raw: d as Raw }));
const mixedRows = (items: [string, number][]) => {
  const rows = prepareRows(parsed(items));
  const decisions = new Map<string, Decision>();
  for (const r of rows) if (!decisions.has(r.merchantKey)) decisions.set(r.merchantKey, { label: "mixed", source: "device-model", reason: "model" });
  return applyDecisions(rows, decisions);
};
const NOW = "2026-02-02";

describe("the percentage: a whole number from 1 to 99", () => {
  it("0, 100, a fraction, a negative number, NaN and text are refused; 1 and 99 are accepted", () => {
    for (const p of [0, 100, -1, 1.5, 0.5, 99.5, 101, NaN, Infinity, "40", null, undefined]) expect(validPercent(p), String(p)).toBe(false);
    for (const p of [1, 2, 50, 98, 99]) expect(validPercent(p), String(p)).toBe(true);
    const rows = mixedRows([["VERIZON WIRELESS", -10000]]);
    for (const p of [0, 100, 1.5, NaN]) expect(setPercent(rows, { merchantKey: rows[0].merchantKey }, p, "merchant", {}, NOW)).toEqual({ ok: false, problem: "bad-percent" });
  });
});

describe("setPercent", () => {
  it("for the merchant: every row of the key gets the percentage, the owner's source, and a rule `mixed` with the percentage is saved; the rows now go to the cloud", () => {
    const rows = mixedRows([["VERIZON WIRELESS", -10000], ["VERIZON WIRELESS", -15000], ["OTHER BILL", -500]]);
    expect(rows.every((r) => columnOf(r) === "stays")).toBe(true); // a mixed row with no percentage stays
    const r = setPercent(rows, { merchantKey: "verizon wireless|out" }, 60, "merchant", {}, NOW);
    if (!r.ok) throw new Error("setPercent failed");
    expect(r.changed).toBe(2);
    expect(r.rules).toEqual({ "verizon wireless|out": { label: "mixed", percent: 60, at: NOW } });
    const verizon = r.rows.filter((x) => x.merchantKey === "verizon wireless|out");
    expect(verizon.every((x) => x.label === "mixed" && x.percent === 60 && x.source === "owner" && x.reason === "owner-rule" && columnOf(x) === "cloud")).toBe(true);
    expect(r.rows.find((x) => x.merchantKey === "other bill|out")).toMatchObject({ label: "mixed", source: "device-model" });
    expect(columnOf(r.rows.find((x) => x.merchantKey === "other bill|out")!)).toBe("stays");
  });
  it("for one row only: that row changes, no rule is saved", () => {
    const rows = mixedRows([["VERIZON WIRELESS", -10000], ["VERIZON WIRELESS", -15000]]);
    const r = setPercent(rows, { merchantKey: "verizon wireless|out", rowKey: rows[0].rowKey }, 25, "row", {}, NOW);
    if (!r.ok) throw new Error("setPercent failed");
    expect(r.changed).toBe(1);
    expect(r.rules).toEqual({});
    expect(r.rows.map((x) => [x.percent, columnOf(x)])).toEqual([[25, "cloud"], [undefined, "stays"]]);
    expect(r.rows[0].reason).toBe("owner-move");
  });
  it("a changed percentage updates every row of the merchant on screen, and the amount sent is the new share", () => {
    const rows = mixedRows([["VERIZON WIRELESS", -10000], ["VERIZON WIRELESS", -3333]]);
    const first = setPercent(rows, { merchantKey: "verizon wireless|out" }, 60, "merchant", {}, NOW);
    if (!first.ok) throw new Error("failed");
    expect(buildOutbound(first.rows).map((o) => o.shareCents)).toEqual([-6000, -2000]);
    const second = setPercent(first.rows, { merchantKey: "verizon wireless|out" }, 30, "merchant", first.rules, NOW);
    if (!second.ok) throw new Error("failed");
    expect(buildOutbound(second.rows).map((o) => o.shareCents)).toEqual([-3000, -1000]);
    expect(second.rules["verizon wireless|out"].percent).toBe(30);
  });
  it("per mixed merchant: the percentage, the rows and the total that counts (the sum of the shares)", () => {
    const rows = mixedRows([["VERIZON WIRELESS", -10000], ["VERIZON WIRELESS", -3333], ["OTHER BILL", -500]]);
    const r = setPercent(rows, { merchantKey: "verizon wireless|out" }, 60, "merchant", {}, NOW);
    if (!r.ok) throw new Error("failed");
    expect(mixedMerchants(r.rows)).toEqual([
      { merchantKey: "verizon wireless|out", percent: 60, count: 2, sample: "VERIZON WIRELESS", sent: -8000 },
      { merchantKey: "other bill|out", count: 1, sample: "OTHER BILL", sent: 0 },
    ]);
  });
  it("a rule with a percentage is applied at the next upload with no model call, and the percentage is not sent", async () => {
    const storage = new MemoryStorage();
    saveRules(storage, { "verizon wireless|out": { label: "mixed", percent: 40, at: NOW } });
    expect(loadRules(storage)["verizon wireless|out"]).toEqual({ label: "mixed", percent: 40, at: NOW });
    const model = new FakeTransactionModel();
    model.failIfCalled = true;
    const rows = prepareRows(parsed([["VERIZON WIRELESS", -12345]]));
    const out = await classifyRows(rows, { model, clock: new ManualClock(), rules: loadRules(storage), businessLine: null, useModel: true });
    const labeled = applyDecisions(rows, out.decisions);
    expect(model.attempts).toBe(0);
    expect(labeled[0]).toMatchObject({ label: "mixed", percent: 40, source: "merchant-rule" });
    const sent = buildOutbound(labeled);
    expect(sent).toHaveLength(1);
    expect(sent[0].shareCents).toBe(shareCents(-12345, 40));
    expect(JSON.stringify(sent)).not.toMatch(/percent|12345|123\.45/);
  });
  it("a stored rule with 0, 100 or a percentage on a non-mixed label is dropped on read", () => {
    const storage = new MemoryStorage();
    storage.set(RULES_KEY, JSON.stringify({
      "a|out": { label: "mixed", percent: 0, at: "t" }, "b|out": { label: "mixed", percent: 100, at: "t" }, "c|out": { label: "business", percent: 50, at: "t" }, "d|out": { label: "mixed", percent: 50, at: "t" },
    }));
    expect(Object.keys(loadRules(storage))).toEqual(["d|out"]);
  });
});

describe("the model only says `mixed`: it never proposes a percentage", () => {
  it("an answer with a percent key, or any extra text, is a failure, never a share", () => {
    for (const bad of ['{"verdict":"mixed","percent":40}', '{"verdict":"mixed"}', "mixed 40%", "mixed, 40", "40", "mixed\npercent: 40", '"mixed" 40']) {
      expect(() => parseTxVerdict(bad), bad).toThrow(ModelFailure);
    }
    expect(parseTxVerdict("mixed")).toBe("mixed");
  });
  it("a model `mixed` stays on the device until the owner sets a percentage", async () => {
    const rows = prepareRows(parsed([["VERIZON WIRELESS", -10000]]));
    const out = await classifyRows(rows, { model: new FakeTransactionModel("available", { kind: "answer", text: "mixed" }), clock: new ManualClock(), rules: {}, businessLine: null, useModel: true });
    const labeled = applyDecisions(rows, out.decisions);
    expect(labeled[0].label).toBe("mixed");
    expect(labeled[0].percent).toBeUndefined();
    expect(buildOutbound(labeled)).toEqual([]);
  });
});

describe("shareCents rounding is documented: half away from zero", () => {
  it("ties go away from zero for both signs, and a share that rounds to zero is 0, never -0", () => {
    expect(shareCents(5, 10)).toBe(1); // 0.5 -> 1
    expect(shareCents(-5, 10)).toBe(-1); // -0.5 -> -1
    expect(shareCents(15, 10)).toBe(2); // 1.5 -> 2
    expect(shareCents(-15, 10)).toBe(-2);
    expect(shareCents(4, 10)).toBe(0); // 0.4 -> 0
    expect(Object.is(shareCents(-4, 10), 0)).toBe(true);
    expect(Object.is(shareCents(-1, 49), 0)).toBe(true);
  });
});

// Property B5
describe("Property B5: mixed arithmetic is code's", () => {
  const cents = fc.integer({ min: -100_000_000, max: 100_000_000 }).filter((n) => n !== 0);
  const percent = fc.integer({ min: 1, max: 99 });
  it("for any cents and percent: integer, the sign of the original, never above it, monotone in the percent", () => {
    fc.assert(
      fc.property(cents, percent, (c, p) => {
        const s = shareCents(c, p);
        expect(Number.isInteger(s)).toBe(true);
        expect(Object.is(s, -0)).toBe(false);
        if (s !== 0) expect(Math.sign(s)).toBe(Math.sign(c));
        expect(Math.abs(s)).toBeLessThanOrEqual(Math.abs(c));
        if (p < 99) expect(Math.abs(shareCents(c, p + 1))).toBeGreaterThanOrEqual(Math.abs(s));
        // The documented rule, written with integers: round half away from zero of |c| * p / 100.
        const exact = Math.abs(c) * p;
        expect(Math.abs(s)).toBe(Math.floor((exact + 50) / 100));
      }),
      { numRuns: 500 },
    );
  });
  it("for any mixed rows and percentages: the amount sent is exactly the share, the percentage and the original amount are in no sent field, and 0 or 100 never get in", () => {
    fc.assert(
      fc.property(fc.array(fc.tuple(cents, percent), { minLength: 1, maxLength: 8 }), (items) => {
        let rows = mixedRows(items.map(([c], i) => [`BILL ${String.fromCharCode(65 + i)}`, c] as [string, number]));
        const percents = new Map<string, number>();
        items.forEach(([, p], i) => {
          const key = rows[i].merchantKey;
          const r = setPercent(rows, { merchantKey: key }, p, "merchant", {}, NOW);
          if (!r.ok) throw new Error("valid percent refused");
          rows = r.rows;
          percents.set(key, p);
        });
        const sent = buildOutbound(rows);
        expect(sent).toHaveLength(rows.length);
        rows.forEach((row, i) => {
          const share = shareCents(row.cents, percents.get(row.merchantKey)!);
          expect(sent[i].shareCents).toBe(share);
          expect(Number.isInteger(sent[i].shareCents)).toBe(true);
          expect(Object.keys(sent[i]).sort()).toEqual(["date", "description", "direction", "rowKey", "shareCents"]);
          expect(JSON.stringify(sent[i])).not.toMatch(/percent|"label"|mixed/i);
          // The original amount is not a field of what is sent (a share can equal it only when it rounds to it).
          if (share !== row.cents) expect(sent[i].shareCents).not.toBe(row.cents);
        });
        // 0 and 100 are refused and change nothing.
        for (const bad of [0, 100]) expect(setPercent(rows, { merchantKey: rows[0].merchantKey }, bad, "merchant", {}, NOW).ok).toBe(false);
      }),
      { numRuns: 150 },
    );
  });
  it("a rule's percentage never appears in the payload or in anything but the rules store", () => {
    const rules: Record<string, MerchantRule> = { "verizon wireless|out": { label: "mixed", percent: 37, at: NOW } };
    const storage = new MemoryStorage();
    saveRules(storage, rules);
    expect([...new Set(storage.writes.map((w) => w.key))]).toEqual([RULES_KEY]);
  });
});
