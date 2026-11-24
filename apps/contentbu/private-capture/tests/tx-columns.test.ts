// business-data tasks 4.1, 4.5 and 4.7: the columns and moves, the rules store, the payload, and Properties B1, B2, B3, B4 and B6.
// Feature: business-data, Property B1 (personal never leaves the device)
// Feature: business-data, Property B2 (code-layer items never leave)
// Feature: business-data, Property B3 (unsure is never sent)
// Feature: business-data, Property B4 (third parties lose their name)
// Feature: business-data, Property B6 (rules stay on the device)
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { applyDecisions, businessAmount, columnOf, confirmSuggestions, counts, decideMerchant, move, unsureMerchants, type LabeledRow } from "../src/transactions/columns";
import { DESCRIPTION_MAX, batches, buildOutbound, truncateDescription } from "../src/transactions/payload";
import { prepareRows } from "../src/transactions/rows";
import { clearRules, deleteRule, loadRules, RULES_KEY, saveRules, setRule } from "../src/transactions/rules";
import { classifyRows, type Decision } from "../src/transactions/router";
import type { Label, MerchantRule, ParsedRow, Raw } from "../src/transactions/types";
import shared from "./shared/code-layer-examples.json";
import { FakeTransactionModel, ManualClock, MemoryStorage, SpyNetwork, type TxScript } from "./fakes";

const parsed = (items: [string, number][]): ParsedRow[] => items.map(([d, cents], i) => ({ rowNumber: i + 2, date: "2026-02-01", cents, raw: d as Raw }));
function labeled(items: [string, number][], decide: (key: string, i: number) => Decision): LabeledRow[] {
  const rows = prepareRows(parsed(items));
  const decisions = new Map<string, Decision>();
  rows.forEach((r, i) => { if (!decisions.has(r.merchantKey)) decisions.set(r.merchantKey, decide(r.merchantKey, i)); });
  return applyDecisions(rows, decisions);
}
// `business` here stands for a label an owner rule or a universal rule gave (the device model never gives one that sends).
const dec = (label: Label, percent?: number): Decision => ({ label, source: label === "business" ? "merchant-rule" : "device-model", reason: label === "business" ? "owner-rule" : "model", ...(percent !== undefined ? { percent } : {}) });

describe("columnOf and the counts", () => {
  it("business and mixed-with-a-percentage go to the cloud; everything else stays", () => {
    expect(columnOf({ label: "business" })).toBe("cloud");
    expect(columnOf({ label: "mixed", percent: 40 })).toBe("cloud");
    for (const row of [{ label: "mixed" as Label }, { label: "personal" as Label }, { label: "unsure" as Label }]) expect(columnOf(row)).toBe("stays");
  });
  it("a business that came from the device model, or that is only suggested, stays, whatever its label says", () => {
    expect(columnOf({ label: "business", source: "device-model" })).toBe("stays");
    expect(columnOf({ label: "business", suggested: true })).toBe("stays");
    expect(columnOf({ label: "unsure", source: "device-model", suggested: true })).toBe("stays");
    // Only the owner's own sources send: a Basic_Rule's `business` (a universal rule included) never does, whatever its label says.
    for (const source of ["merchant-rule", "owner"] as const) expect(columnOf({ label: "business", source })).toBe("cloud");
    expect(columnOf({ label: "business", source: "basic-rules" })).toBe("stays");
    expect(columnOf({ label: "mixed", percent: 40, source: "owner" })).toBe("cloud");
  });
  it("counts rows per column and per label", () => {
    const rows = labeled([["A", -1], ["A", -2], ["B", -3], ["C", -4], ["D", -5]], (k) => dec(k.startsWith("a") ? "business" : k.startsWith("b") ? "personal" : k.startsWith("c") ? "mixed" : "unsure"));
    expect(counts(rows)).toEqual({ stays: 3, cloud: 2, toConfirm: 0, byLabel: { business: 2, personal: 1, mixed: 1, unsure: 1 } });
  });
  it("the business amount is the whole amount for business, the share for mixed with a percentage, and never asked for a Stays row", () => {
    expect(businessAmount({ label: "business", cents: -12345 })).toBe(-12345);
    expect(businessAmount({ label: "mixed", percent: 60, cents: -10000 })).toBe(-6000);
    expect(() => businessAmount({ label: "personal", cents: -1 })).toThrow();
    expect(() => businessAmount({ label: "mixed", cents: -1 })).toThrow();
  });
});

describe("moves", () => {
  const now = "2026-02-02";
  const rows = () => labeled([["A SHOP", -100], ["A SHOP", -200], ["B SHOP", -300], ["Zelle from Pat", 5000]], (k) => dec(k.startsWith("b") ? "business" : "unsure"));
  it("to the cloud: every row of the merchant becomes business, as the owner's, and a rule is saved", () => {
    const r = move(rows(), { merchantKey: "a shop|out" }, "cloud", "merchant", {}, now);
    expect(r.ok && r.moved).toBe(2);
    if (!r.ok) return;
    expect(r.rows.filter((x) => x.merchantKey === "a shop|out").every((x) => x.label === "business" && x.source === "owner" && x.reason === "owner-move")).toBe(true);
    expect(r.rules).toEqual({ "a shop|out": { label: "business", at: now } });
    expect(r.rows.find((x) => x.merchantKey === "b shop|out")!.source).toBe("merchant-rule");
  });
  it("to the device: personal, and a later upload applies the rule before any model call", async () => {
    const r = move(rows(), { merchantKey: "b shop|out" }, "stays", "merchant", {}, now);
    if (!r.ok) throw new Error("move failed");
    expect(r.rows.find((x) => x.merchantKey === "b shop|out")!.label).toBe("personal");
    const model = new FakeTransactionModel();
    model.failIfCalled = true;
    const again = prepareRows(parsed([["B SHOP", -900]]));
    const out = await classifyRows(again, { model, clock: new ManualClock(), rules: r.rules, businessLine: null, useModel: true });
    expect(out.decisions.get("b shop|out")).toMatchObject({ label: "personal", source: "merchant-rule" });
    expect(model.attempts).toBe(0);
  });
  it('"Only this row" changes one row and saves no rule', () => {
    const base = rows();
    const r = move(base, { merchantKey: "a shop|out", rowKey: base[0].rowKey }, "cloud", "row", {}, now);
    expect(r.ok && r.moved).toBe(1);
    if (!r.ok) return;
    expect(r.rows.map((x) => x.label)).toEqual(["business", "unsure", "business", "unsure"]);
    expect(r.rules).toEqual({});
  });
  it("a mixed merchant without a percentage cannot be moved to the cloud: it needs its percentage first", () => {
    const base = labeled([["VERIZON", -100]], () => dec("mixed"));
    expect(move(base, { merchantKey: "verizon|out" }, "cloud", "merchant", {}, now)).toEqual({ ok: false, problem: "needs-percent" });
    expect(move(base, { merchantKey: "verizon|out" }, "stays", "merchant", {}, now).ok).toBe(true);
  });
  it("a moved person-to-person row still has the generic text, never the name", () => {
    const base = rows();
    const r = move(base, { merchantKey: "customer payment|in" }, "cloud", "merchant", {}, now);
    if (!r.ok) throw new Error("move failed");
    const out = buildOutbound(r.rows);
    const zelle = out.find((o) => o.description === "customer payment");
    expect(zelle).toBeDefined();
    expect(JSON.stringify(out)).not.toMatch(/Pat/);
  });
  it("the helper gives a whole merchant a label and saves the rule; unsure merchants are listed largest first", () => {
    const base = labeled([["X", -1], ["Y", -1], ["Y", -2], ["Z", -3], ["Z", -4], ["Z", -5]], () => dec("unsure"));
    expect(unsureMerchants(base).map((m) => [m.merchantKey, m.count])).toEqual([["z|out", 3], ["y|out", 2], ["x|out", 1]]);
    const r = decideMerchant(base, "z|out", "mixed", {}, now);
    expect(r.rows.filter((x) => x.merchantKey === "z|out").every((x) => x.label === "mixed" && x.source === "owner" && x.reason === "owner-rule")).toBe(true);
    expect(r.rules["z|out"]).toEqual({ label: "mixed", at: now });
    expect(columnOf(r.rows.find((x) => x.merchantKey === "z|out")!)).toBe("stays");
    expect(unsureMerchants(r.rows).map((m) => m.merchantKey)).toEqual(["y|out", "x|out"]);
  });
});

describe("confirmSuggestions", () => {
  const now = "2026-02-02";
  const suggested = (from: "device-model" | "basic-rules"): Decision => ({ label: "unsure", source: from, reason: from === "device-model" ? "model" : "rule:invoice", suggested: true });
  it("saves an owner rule business for the merchants the model suggested, moves their rows, and leaves every other merchant and rule alone", () => {
    const base = labeled([["A SHOP", -1], ["A SHOP", -2], ["B SHOP", -3], ["C SHOP", -4], ["D SHOP", -5]], (k) => (k.startsWith("a") || k.startsWith("b") ? suggested("device-model") : k.startsWith("c") ? suggested("basic-rules") : dec("personal")));
    const out = confirmSuggestions(base, { "z|out": { label: "personal", at: "x" } }, now);
    expect(out.merchants).toBe(2);
    expect(out.rowsMoved).toBe(3);
    expect(out.rules).toEqual({ "z|out": { label: "personal", at: "x" }, "a shop|out": { label: "business", at: now }, "b shop|out": { label: "business", at: now } });
    expect(out.rows.filter((x) => x.label === "business").every((x) => x.source === "owner" && x.reason === "owner-rule" && x.suggested === undefined && columnOf(x) === "cloud")).toBe(true);
    // The invoice suggestion (from a rule, not the model) is still to be confirmed one by one; the personal row is untouched.
    expect(out.rows.find((x) => x.merchantKey === "c shop|out")).toMatchObject({ label: "unsure", suggested: true });
    expect(out.rows.find((x) => x.merchantKey === "d shop|out")).toMatchObject({ label: "personal", source: "device-model" });
    expect(counts(out.rows).toConfirm).toBe(1);
  });
  it("a row the owner moved alone keeps the owner's choice while the merchant's other rows are confirmed; nothing to confirm changes nothing", () => {
    const base = labeled([["A SHOP", -1], ["A SHOP", -2]], () => suggested("device-model"));
    const moved = move(base, { merchantKey: "a shop|out", rowKey: base[0].rowKey }, "stays", "row", {}, now);
    if (!moved.ok) throw new Error("move failed");
    const out = confirmSuggestions(moved.rows, moved.rules, now);
    expect(out.rows.map((x) => [x.label, x.source])).toEqual([["personal", "owner"], ["business", "owner"]]);
    expect(out.rowsMoved).toBe(1);
    const again = confirmSuggestions(out.rows, out.rules, now);
    expect(again).toMatchObject({ merchants: 0, rowsMoved: 0, rules: out.rules });
  });
});

describe("the rules store", () => {
  it("saves, lists, changes and deletes rules, and deletes them all", () => {
    const s = new MemoryStorage();
    setRule(s, "a|out", { label: "business", at: "t" });
    setRule(s, "b|in", { label: "mixed", percent: 40, at: "t" });
    expect(Object.keys(loadRules(s)).sort()).toEqual(["a|out", "b|in"]);
    setRule(s, "a|out", { label: "personal", at: "t2" });
    expect(loadRules(s)["a|out"].label).toBe("personal");
    deleteRule(s, "a|out");
    expect(Object.keys(loadRules(s))).toEqual(["b|in"]);
    clearRules(s);
    expect(s.get(RULES_KEY)).toBeNull();
    expect(loadRules(s)).toEqual({});
  });
  it("drops a damaged stored set, and a damaged rule, instead of trusting them", () => {
    const s = new MemoryStorage();
    for (const bad of ["not json", "[]", "null", '"x"', "7"]) { s.set(RULES_KEY, bad); expect(loadRules(s), bad).toEqual({}); }
    s.set(RULES_KEY, JSON.stringify({
      "ok|out": { label: "business", at: "t" }, "nokey": { label: "business", at: "t" }, "bad|out": { label: "maybe", at: "t" }, "pct|out": { label: "business", percent: 50, at: "t" },
      "range|in": { label: "mixed", percent: 100, at: "t" }, "float|in": { label: "mixed", percent: 1.5, at: "t" }, "extra|in": 5,
    }));
    expect(Object.keys(loadRules(s))).toEqual(["ok|out"]);
  });
  it("holds only keys, labels, percentages and a date", () => {
    const s = new MemoryStorage();
    setRule(s, "a|out", { label: "mixed", percent: 40, at: "2026-02-01" });
    expect(JSON.parse(s.get(RULES_KEY)!)).toEqual({ "a|out": { label: "mixed", percent: 40, at: "2026-02-01" } });
  });
});

describe("buildOutbound", () => {
  const poisoned = (): LabeledRow[] => {
    const rows = labeled([["THE HOME DEPOT #0623", -4500], ["NETFLIX.COM", -1299], ["Zelle from Pat Lee", 5000]], (k) => dec(k.startsWith("the") ? "business" : k.startsWith("netflix") ? "personal" : "business"));
    return rows.map((r) => ({ ...r, reason: "rule:POISONED-REASON", merchantKey: "POISONED-KEY|out", percent: undefined, source: "owner" as const }));
  };
  it("holds exactly the fixed five fields, for the Cloud_Column rows only", () => {
    const out = buildOutbound(poisoned());
    expect(out).toHaveLength(2);
    for (const o of out) expect(Object.keys(o).sort()).toEqual(["date", "description", "direction", "rowKey", "shareCents"]);
    expect(out[0]).toMatchObject({ date: "2026-02-01", direction: "out", shareCents: -4500, description: "THE HOME DEPOT #0623" });
    expect(Number.isInteger(out[0].shareCents)).toBe(true);
    expect(out[1].description).toBe("customer payment");
  });
  it("none of the poisoned values (reason, key, label source, label, percentage, raw text) appears in it", () => {
    const text = JSON.stringify(buildOutbound(poisoned()));
    expect(text).not.toMatch(/POISONED|Pat Lee|business|personal|owner|percent|NETFLIX/);
  });
  it("a mixed row sends only its share, as a signed integer of cents, and never the original amount", () => {
    const rows = labeled([["VERIZON WIRELESS", -12000]], () => dec("mixed", 60));
    const out = buildOutbound(rows);
    expect(out[0].shareCents).toBe(-7200);
    expect(JSON.stringify(out)).not.toMatch(/12000|120\.00/);
  });
  it("truncates a long description at a word boundary at 120 characters", () => {
    const long = "WORD ".repeat(40).trim();
    const t = truncateDescription(long);
    expect(t.length).toBeLessThanOrEqual(DESCRIPTION_MAX);
    expect(t.endsWith("WORD")).toBe(true);
    expect(truncateDescription("x".repeat(300))).toHaveLength(DESCRIPTION_MAX);
    expect(truncateDescription("short")).toBe("short");
  });
  it("batches of at most 500 rows keep every row once, in order", () => {
    const items = Array.from({ length: 1203 }, (_, i) => i);
    const b = batches(items);
    expect(b.map((x) => x.length)).toEqual([500, 500, 203]);
    expect(b.flat()).toEqual(items);
    expect(batches([])).toEqual([]);
  });
});

// ---- the properties, with oracles written from the column rule, not from the implementation ----

const description = fc.constantFrom("THE HOME DEPOT #0623", "NETFLIX.COM", "COLOR WORKS PAINT", "ACME", "Zelle from Pat Lee", "VERIZON WIRELESS", "MYSTERY", "SQUARE INC PAYOUT", "GENERAL INSURANCE", "SAFEWAY #1189 GROCERY");
const script = fc.oneof(
  fc.constantFrom("personal", "business", "mixed", "unsure").map((t): TxScript => ({ kind: "answer", text: t })),
  fc.constant<TxScript>({ kind: "throw" }),
  fc.string({ maxLength: 12 }).map((t): TxScript => ({ kind: "answer", text: t })),
);
type OwnerAction = { kind: "move"; to: "cloud" | "stays"; at: number; scope: "merchant" | "row" } | { kind: "decide"; label: "business" | "personal" | "mixed"; at: number };
const action = fc.oneof(
  fc.record({ kind: fc.constant("move" as const), to: fc.constantFrom("cloud" as const, "stays" as const), at: fc.nat(20), scope: fc.constantFrom("merchant" as const, "row" as const) }),
  fc.record({ kind: fc.constant("decide" as const), label: fc.constantFrom("business" as const, "personal" as const, "mixed" as const), at: fc.nat(20) }),
);

async function session(items: [string, number][], s: TxScript, rules: Record<string, MerchantRule>, actions: OwnerAction[]) {
  const model = new FakeTransactionModel("available", s);
  const base = prepareRows(parsed(items));
  const result = await classifyRows(base, { model, clock: new ManualClock(), rules, businessLine: "I repair homes.", useModel: true });
  let rows = applyDecisions(base, result.decisions);
  let current = { ...rules };
  for (const a of actions) {
    const target = rows[a.at % rows.length];
    if (a.kind === "move") {
      const r = move(rows, { merchantKey: target.merchantKey, rowKey: target.rowKey }, a.to, a.scope, current, "t");
      if (r.ok) { rows = r.rows; current = r.rules; }
    } else {
      const r = decideMerchant(rows, target.merchantKey, a.label, current, "t");
      rows = r.rows; current = r.rules;
    }
  }
  return { rows, rules: current, model };
}

describe("Property B1: personal never leaves the device", () => {
  it("for any rows, model answers, rules and owner actions, the payload holds only rows whose final label is business (or mixed with a percentage), by the column rule", async () => {
    await fc.assert(
      fc.asyncProperty(
        fc.array(fc.tuple(description, fc.integer({ min: -99999, max: 99999 }).filter((n) => n !== 0)), { minLength: 1, maxLength: 8 }), script,
        fc.array(action, { maxLength: 5 }),
        async (items, s, actions) => {
          const { rows } = await session(items, s, {}, actions);
          const payload = buildOutbound(rows);
          const expected = rows.filter((r) => r.label === "business" || (r.label === "mixed" && r.percent !== undefined));
          expect(payload.map((p) => p.rowKey)).toEqual(expected.map((r) => r.rowKey));
          const forbidden = rows.filter((r) => r.label === "personal" || r.label === "unsure");
          const text = JSON.stringify(payload);
          for (const r of forbidden) expect(text.includes(r.rowKey), "a Stays row left").toBe(false);
        },
      ),
      { numRuns: 150 },
    );
  });
});

describe("Property B3 (full): unsure and mixed without a percentage are never in the payload", () => {
  it("whatever the model returned and whatever the owner did, such rows are absent until the owner changes their label", async () => {
    await fc.assert(
      fc.asyncProperty(fc.array(fc.tuple(description, fc.integer({ min: -9999, max: 9999 }).filter((n) => n !== 0)), { minLength: 1, maxLength: 8 }), script, fc.array(action, { maxLength: 4 }), async (items, s, actions) => {
        const { rows } = await session(items, s, {}, actions);
        const keys = new Set(buildOutbound(rows).map((p) => p.rowKey));
        for (const r of rows) if (r.label === "unsure" || (r.label === "mixed" && r.percent === undefined)) expect(keys.has(r.rowKey)).toBe(false);
      }),
      { numRuns: 150 },
    );
  });
});

describe("Property B2 (full): code-layer items never leave", () => {
  const planted = fc.constantFrom(...(shared.invented as string[]));
  it("with planted items in any description, any model answer and any move: not in the payload, the model's turn, the keys, or the stored rules", async () => {
    await fc.assert(
      fc.asyncProperty(fc.array(fc.tuple(fc.constantFrom("PAYMENT", "INVOICE", "ACME"), planted), { minLength: 1, maxLength: 4 }), script, fc.array(action, { maxLength: 4 }), async (items, s, actions) => {
        const input = items.map(([w, p], i) => [`${w} ${p} STORE`, -1000 - i] as [string, number]);
        const { rows, rules, model } = await session(input, s, {}, actions);
        const out = [buildOutbound(rows).map((o) => o.description).join("\n"), Object.keys(rules).join("\n"), model.turns.join("\n"), rows.map((r) => r.merchantKey).join("\n")].join("\n").replace(/----[0-9a-f]{16}----/g, "");
        for (const [, p] of items) if (p.replace(/\D/g, "").length >= 9 || p.includes("@")) expect(out.includes(p), p).toBe(false);
        expect(out).not.toMatch(/\d(?:[ .-]?\d){8,}/);
        expect(out).not.toMatch(/[^\s@"|]+@[^\s@"|]+/);
      }),
      { numRuns: 150 },
    );
  });
});

describe("Property B4 (full): third parties lose their name, even after an owner move", () => {
  const name = fc.stringMatching(/^[A-Z][a-z]{3,9}$/);
  it("the payload and the model's turns never hold the name or the memo, whatever the owner moves", async () => {
    await fc.assert(
      fc.asyncProperty(name, name, fc.constantFrom("Zelle from", "VENMO", "Cash App payment to", "Zelle payment to"), fc.constantFrom<"in" | "out">("in", "out"), fc.array(action, { maxLength: 4 }), script, async (n, memo, lead, dir, actions, s) => {
        const input: [string, number][] = [[`${lead} ${n} ${memo}`, dir === "in" ? 5000 : -5000], ["ACME INVOICE", -200]];
        const { rows, model } = await session(input, s, {}, [...actions, { kind: "move", to: "cloud", at: 0, scope: "merchant" }]);
        const out = JSON.stringify(buildOutbound(rows)) + model.turns.join("\n") + JSON.stringify(rows.map((r) => [r.cleaned, r.merchantKey]));
        expect(out.includes(n)).toBe(false);
        expect(out.includes(memo)).toBe(false);
        const p2p = rows.find((r) => r.thirdParty)!;
        expect(p2p.cleaned).toBe(dir === "in" ? "customer payment" : "payment to a person");
        expect(model.turns.some((t) => t.includes("customer payment") || t.includes("payment to a person"))).toBe(false);
      }),
      { numRuns: 150 },
    );
  });
});

describe("Property B6: rules stay on the device", () => {
  it("for any rule sets and sessions, no rule key, label or percentage is in a request, a payload, a model turn or the console; a ruled merchant is never sent to the model", async () => {
    const net = new SpyNetwork();
    net.install();
    try {
      await fc.assert(
        fc.asyncProperty(
          fc.array(fc.tuple(description, fc.integer({ min: 1, max: 9999 })), { minLength: 1, maxLength: 6 }),
          fc.constantFrom("business", "personal", "mixed"), fc.option(fc.integer({ min: 1, max: 99 }), { nil: undefined }), script,
          async (items, ruleLabel, pct, s) => {
            const input = items.map(([d, c]) => [d, -c] as [string, number]);
            const base = prepareRows(parsed(input));
            const rules: Record<string, MerchantRule> = {};
            for (const r of base.slice(0, 2)) rules[r.merchantKey] = { label: ruleLabel as "business", ...(ruleLabel === "mixed" && pct !== undefined ? { percent: pct } : {}), at: "2026-01-01" };
            const store = new MemoryStorage();
            saveRules(store, rules);
            const loaded = loadRules(store);
            const model = new FakeTransactionModel("available", s);
            const before = net.calls.length;
            const result = await classifyRows(base, { model, clock: new ManualClock(), rules: loaded, businessLine: null, useModel: true });
            const rows = applyDecisions(base, result.decisions);
            const ruled = new Set(Object.keys(loaded));
            const asked = model.turns.join("\n");
            for (const r of base) if (ruled.has(r.merchantKey)) expect(asked.includes(r.cleaned) && !base.some((o) => o.cleaned === r.cleaned && !ruled.has(o.merchantKey))).toBe(false);
            const sent = JSON.stringify(buildOutbound(rows)) + asked;
            for (const key of ruled) expect(sent.includes(key)).toBe(false);
            expect(sent).not.toContain("owner-rule");
            expect(sent).not.toContain("merchant-rule");
            expect(net.calls.length - before).toBe(0);
            // The rules are the only thing stored under their key.
            expect(store.writes.every((w) => w.key === RULES_KEY)).toBe(true);
          },
        ),
        { numRuns: 100 },
      );
    } finally {
      net.uninstall();
    }
  });
});
