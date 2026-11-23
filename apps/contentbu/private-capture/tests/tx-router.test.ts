// business-data tasks 3.4 and 3.6: the basic rules, the router and the Decision_Order. Properties B3 and B7 (pure part).
// Feature: business-data, Property B3
// Feature: business-data, Property B7
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { TX_CASES, TUNED_CASES } from "../check/transactions";
import { matchOther, matchUniversal, OTHER_RULES, UNIVERSAL_RULES } from "../src/transactions/basicRules";
import { applyDecisions, columnOf, counts, decideMerchant, unsureMerchants } from "../src/transactions/columns";
import { buildOutbound } from "../src/transactions/payload";
import { clean } from "../src/transactions/codeLayer";
import { classifyRows, groupByMerchant, makeCancel, MODEL_TIMEOUT_MS, type RouterDeps } from "../src/transactions/router";
import { prepareRows } from "../src/transactions/rows";
import type { Cleaned, Label, MerchantRule, ParsedRow, Raw } from "../src/transactions/types";
import { VERDICTS } from "../src/transactions/prompt";
import { FakeTransactionModel, ManualClock, type TxScript } from "./fakes";

const cl = (s: string) => clean(s as Raw).cleaned;
const parsed = (items: [string, number][]): ParsedRow[] => items.map(([d, cents], i) => ({ rowNumber: i + 2, date: "2026-01-05", cents, raw: d as Raw }));
const rowsOf = (items: [string, number][]) => prepareRows(parsed(items));

function deps(model: FakeTransactionModel | null, over: Partial<RouterDeps> = {}): RouterDeps {
  return { model, clock: new ManualClock(), rules: {}, businessLine: "I repair homes.", useModel: true, ...over };
}
const label = async (description: string, d: RouterDeps, cents = -1000) => {
  const rows = rowsOf([[description, cents]]);
  const r = await classifyRows(rows, d);
  return r.decisions.get(rows[0].merchantKey)!;
};

describe("the basic rules", () => {
  it("every rule matches its own invented example, and the groups are what the spec says", () => {
    for (const r of [...UNIVERSAL_RULES, ...OTHER_RULES]) expect(r.pattern.test(r.example), r.name).toBe(true);
    expect(UNIVERSAL_RULES.every((r) => r.label === "business")).toBe(true);
    expect(UNIVERSAL_RULES.map((r) => r.name)).toEqual(["rent", "utilities", "insurance", "bank fees", "payroll", "tax agency"]);
  });
  it("universal: rent, utilities, insurance, bank fees, payroll services and tax agencies, in English and Spanish, are business", () => {
    const business = [
      "PROPERTY MANAGEMENT RENT PAYMENT", "Pago de alquiler del local", "LEASE PAYMENT OFFICE", "CITY WATER AND POWER UTILITY BILL", "Pago de luz y agua del local", "ELECTRICITY BILL",
      "GENERAL LIABILITY INSURANCE PREMIUM", "Seguro del negocio", "Póliza de seguro", "MONTHLY SERVICE FEE", "WIRE FEE", "Comisión bancaria", "ACME PAYROLL SVCS", "PAYCHEX", "Nómina quincenal",
      "PAYROLL TAX DEPOSIT EFTPS", "IRS USATAXPYMT", "FRANCHISE TAX BOARD", "STATE TAX PAYMENT", "Pago de impuestos",
    ];
    for (const d of business) expect(matchUniversal(cl(d), "out")?.label, d).toBe("business");
  });
  it("universal rules do not match the other rows of the check, nor rent to a person", () => {
    for (const c of TUNED_CASES) expect(matchUniversal(cl(c.description), c.direction), c.id).toBeNull();
    for (const d of ["payment to a person", "customer payment", "RENT A CAR", "RENT-A-CAR AIRPORT", "CURRENT ACCOUNT", "PLEASE PAY"]) expect(matchUniversal(cl(d), "out"), d).toBeNull();
  });
  it("the check's four universal rows are universal, and the two person-to-person rows are not (code handles them earlier)", () => {
    const decided = TX_CASES.filter((c) => c.decidedByCode);
    expect(decided.map((c) => c.id)).toEqual(["c09", "c10", "c11", "c12", "c19", "c20"]);
    for (const c of decided.filter((x) => x.why.startsWith("universal"))) expect(matchUniversal(cl(c.description), c.direction)?.label, c.id).toBe("business");
  });
  it("other rules: consumer rows are personal, phone and fuel are mixed, invoices and payouts are business; the rest is left alone", () => {
    const table: [string, Label][] = [
      ["NETFLIX.COM", "personal"], ["SAFEWAY #1189 GROCERY", "personal"], ["FAMILY CLINIC DOCTOR COPAY", "personal"], ["DOORDASH ORDER", "personal"], ["Farmacia San Martín receta médica", "personal"],
      ["VERIZON WIRELESS PAYMENT", "mixed"], ["SHELL OIL 57444 FUEL", "mixed"], ["Pago mensual de teléfono celular", "mixed"],
      ["WHOLESALE SUPPLY INVOICE 2002", "business"], ["SQUARE INC PAYOUT", "business"], ["Pago de factura al proveedor", "business"],
    ];
    for (const [d, l] of table) expect(matchOther(cl(d), "out")?.label, d).toBe(l);
    for (const d of ["THE HOME DEPOT #0623", "COLOR WORKS PAINT STORE", "MYSTERY MERCHANT"]) expect(matchOther(cl(d), "out"), d).toBeNull();
  });
  it("they see only the cleaned description and the direction (the signature takes nothing else)", () => {
    expect(matchOther.length).toBe(2);
    expect(matchUniversal.length).toBe(2);
  });
  it("name no industry word the app scan forbids", async () => {
    const { readFileSync } = await import("node:fs");
    const { resolve } = await import("node:path");
    for (const f of ["basicRules.ts", "router.ts", "prompt.ts", "columns.ts"]) {
      expect(readFileSync(resolve(__dirname, "../src/transactions", f), "utf8")).not.toMatch(/["']construction["']|\bCSLB\b|Instagram|Facebook|contractor|Master of the Fixes/i);
    }
  });
});

describe("the Decision_Order", () => {
  it("1. a merchant rule wins, makes no model call, and carries its percentage", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: "business" });
    model.failIfCalled = true;
    const rows = rowsOf([["NETFLIX.COM", -1299]]);
    const rules: Record<string, MerchantRule> = { [rows[0].merchantKey]: { label: "mixed", percent: 40, at: "2026-01-01" } };
    const r = await classifyRows(rows, deps(model, { rules }));
    expect(r.decisions.get(rows[0].merchantKey)).toEqual({ label: "mixed", source: "merchant-rule", reason: "owner-rule", percent: 40 });
    expect(model.attempts).toBe(0);
    expect(r.stats.decidedBy["merchant-rule"]).toBe(1);
  });
  it("a merchant rule beats the person-to-person rule and the universal rules", async () => {
    const model = new FakeTransactionModel();
    model.failIfCalled = true;
    const rows = rowsOf([["Zelle from Maria Garcia", 5000], ["GENERAL LIABILITY INSURANCE", -9000]]);
    const rules = Object.fromEntries(rows.map((r) => [r.merchantKey, { label: "personal", at: "x" } as MerchantRule]));
    const r = await classifyRows(rows, deps(model, { rules }));
    expect([...r.decisions.values()].map((d) => [d.label, d.source])).toEqual([["personal", "merchant-rule"], ["personal", "merchant-rule"]]);
    expect(model.attempts).toBe(0);
  });
  it("2a. person-to-person rows are unsure by code and never reach the model", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: "business" });
    model.failIfCalled = true;
    for (const [d, cents] of [["customer payment", 5000], ["payment to a person", -5000], ["Zelle payment from John Smith kitchen deposit", 12000], ["Venmo to Pat", -800]] as [string, number][]) {
      const out = await label(d, deps(model), cents);
      expect(out, d).toEqual({ label: "unsure", source: "basic-rules", reason: "person-to-person" });
    }
    expect(model.attempts).toBe(0);
  });
  it("2b. the four universal rows of the check (insurance, rent, utilities, payroll tax) never reach the model, in every Device_State", async () => {
    for (const state of ["available", "downloadable", "downloading", "unavailable"] as const) {
      const model = new FakeTransactionModel(state, { kind: "answer", text: "personal" });
      model.failIfCalled = true;
      for (const c of TX_CASES.filter((x) => x.decidedByCode && x.why.startsWith("universal"))) {
        const out = await label(c.description, deps(model), c.direction === "in" ? 1000 : -1000);
        expect(out.label, `${c.id} ${state}`).toBe("business");
        expect(out.reason).toMatch(/^rule:/);
        expect(out.source).toBe("basic-rules");
      }
      expect(model.attempts).toBe(0);
    }
  });
  it("2b. rent to a person is not a universal rule: it is person-to-person", async () => {
    const model = new FakeTransactionModel();
    model.failIfCalled = true;
    expect(await label("Zelle to landlord Pat Lee rent", deps(model))).toMatchObject({ label: "unsure", reason: "person-to-person" });
  });
  it("3. the model decides the rest, with the cleaned description, the direction and the business line, and nothing else", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: "mixed" });
    const rows = rowsOf([["THE HOME DEPOT #0623 SAN JOSE CA ref 123456789012", -4500]]);
    const r = await classifyRows(rows, deps(model));
    expect(r.decisions.get(rows[0].merchantKey)).toEqual({ label: "mixed", source: "device-model", reason: "model" });
    expect(model.turns).toHaveLength(1);
    expect(model.turns[0]).toContain("I repair homes.");
    expect(model.turns[0]).toContain("THE HOME DEPOT #0623 SAN JOSE CA ref [removed]");
    expect(model.turns[0]).not.toMatch(/45\.00|4500|2026-01-05|123456789012/);
  });
  it("one call per merchant, not per row, and the answer applies to every row of the key", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: "personal" });
    const rows = rowsOf([["COFFEE SHOP #1", -450], ["COFFEE SHOP #2", -500], ["COFFEE SHOP", -300], ["OTHER SHOP", -100]]);
    const r = await classifyRows(rows, deps(model));
    expect(model.turns).toHaveLength(2);
    expect(r.stats).toMatchObject({ merchants: 2, modelCalls: 2 });
    expect(applyDecisions(rows, r.decisions).map((x) => x.label)).toEqual(["personal", "personal", "personal", "personal"]);
  });
  it("merchants are asked largest first, one at a time", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: "personal" });
    const rows = rowsOf([["B SHOP", -1], ["A SHOP", -1], ["A SHOP", -2], ["A SHOP", -3], ["B SHOP", -4], ["C SHOP", -5]]);
    expect(groupByMerchant(rows).map((g) => [g.key, g.count])).toEqual([["a shop|out", 3], ["b shop|out", 2], ["c shop|out", 1]]);
    await classifyRows(rows, deps(model));
    expect(model.turns.map((t) => /\n(\w) SHOP\n/.exec(t)![1])).toEqual(["A", "B", "C"]);
  });
  it("4. with no model (or none available), the other rules decide, and the rest is unsure", async () => {
    for (const model of [null, new FakeTransactionModel("unavailable"), new FakeTransactionModel("downloadable"), new FakeTransactionModel("downloading"), new FakeTransactionModel("available", { kind: "answer", text: "business" }, true)]) {
      const d = deps(model);
      expect(await label("NETFLIX.COM", d)).toEqual({ label: "personal", source: "basic-rules", reason: "rule:streaming" });
      expect(await label("MYSTERY MERCHANT", d)).toEqual({ label: "unsure", source: "basic-rules", reason: "none" });
      if (model) expect(model.attempts).toBe(0);
    }
  });
  it("the model is not used until the owner starts it", async () => {
    const model = new FakeTransactionModel();
    model.failIfCalled = true;
    expect(await label("MYSTERY MERCHANT", deps(model, { useModel: false }))).toMatchObject({ label: "unsure" });
    expect(model.attempts).toBe(0);
  });
  it("5. a failing model decides nothing: a description no rule matches is unsure, never business", async () => {
    for (const script of [{ kind: "throw" }, { kind: "answer", text: "I think business" }, { kind: "answer", text: "" }, { kind: "answer", text: '{"verdict":"business"}' }] as TxScript[]) {
      const model = new FakeTransactionModel("available", script);
      const rows = rowsOf([["THE HOME DEPOT #0623", -4500]]);
      const r = await classifyRows(rows, deps(model));
      expect(r.decisions.get(rows[0].merchantKey), JSON.stringify(script)).toEqual({ label: "unsure", source: "basic-rules", reason: "none" });
      expect(r.stats).toMatchObject({ modelCalls: 1, modelFailures: 1 });
    }
  });
  it("a failing model followed by a rule: an other-rule business is only a suggestion; personal and mixed decide as before", async () => {
    const model = new FakeTransactionModel("available", { kind: "throw" });
    expect(await label("WHOLESALE SUPPLY INVOICE 2002", deps(model))).toEqual({ label: "unsure", source: "basic-rules", reason: "rule:invoice", suggested: true });
    expect(await label("NETFLIX.COM", deps(model))).toMatchObject({ label: "personal", source: "basic-rules" });
    expect(await label("VERIZON WIRELESS PAYMENT", deps(model))).toMatchObject({ label: "mixed", source: "basic-rules" });
  });
  it("a model `business` never sends by itself: it is unsure and suggested, it stays on the device and counts as to confirm", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: "business" });
    const rows = rowsOf([["SAFEWAY #1042 SAN JOSE CA", -8640], ["SAFEWAY #1042 SAN JOSE CA", -1000], ["MYSTERY MERCHANT", -700]]);
    const r = await classifyRows(rows, deps(model, { businessLine: null }));
    expect(r.stats.toConfirm).toBe(2);
    const labeled = applyDecisions(rows, r.decisions);
    expect(labeled.every((x) => x.label === "unsure" && x.suggested === true && columnOf(x) === "stays")).toBe(true);
    expect(buildOutbound(labeled)).toEqual([]);
    expect(counts(labeled)).toMatchObject({ stays: 3, cloud: 0, toConfirm: 2 });
  });
  it("the owner's confirmation turns the suggestion into the owner's rule, and only then the rows go", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: "business" });
    const rows = rowsOf([["LUMBER YARD OF SAN JOSE", -64000], ["LUMBER YARD OF SAN JOSE", -2000]]);
    const r = await classifyRows(rows, deps(model));
    const labeled = applyDecisions(rows, r.decisions);
    expect(unsureMerchants(labeled)).toEqual([expect.objectContaining({ merchantKey: rows[0].merchantKey, count: 2, suggested: true })]);
    const done = decideMerchant(labeled, rows[0].merchantKey, "business", {}, "2026-11-22");
    expect(done.rows.every((x) => x.label === "business" && x.source === "owner" && x.suggested === undefined && columnOf(x) === "cloud")).toBe(true);
    expect(done.rules).toEqual({ [rows[0].merchantKey]: { label: "business", at: "2026-11-22" } });
    expect(buildOutbound(done.rows)).toHaveLength(2);
    expect(counts(done.rows).toConfirm).toBe(0);
  });
  it("a hanging model is a failure after 30 seconds, then the rules decide", async () => {
    const clock = new ManualClock();
    const model = new FakeTransactionModel("available", { kind: "hang" });
    const rows = rowsOf([["NETFLIX.COM", -1299]]);
    let result: Awaited<ReturnType<typeof classifyRows>> | null = null;
    const p = classifyRows(rows, deps(model, { clock })).then((r) => { result = r; });
    await new Promise((r) => setTimeout(r, 0));
    expect(result).toBeNull();
    clock.advance(MODEL_TIMEOUT_MS - 1);
    await new Promise((r) => setTimeout(r, 0));
    expect(result).toBeNull();
    clock.advance(1);
    await p;
    expect(result!.stats.modelFailures).toBe(1);
    expect(result!.decisions.get(rows[0].merchantKey)).toMatchObject({ label: "personal", source: "basic-rules" });
    expect(clock.pending).toBe(0);
  });
  it("the time-out is 30 seconds", () => expect(MODEL_TIMEOUT_MS).toBe(30_000));
  it("a low-confidence idea does not exist: the answer is the verdict as given, quoted or not", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: '"business"' });
    expect(await label("THE HOME DEPOT #0623", deps(model))).toEqual({ label: "unsure", source: "device-model", reason: "model", suggested: true });
  });
  it("Cancel keeps what is done and decides the rest without the model", async () => {
    const cancel = makeCancel();
    const model = new FakeTransactionModel("available", { kind: "by-turn", answer: () => { cancel.cancelled = true; return "personal"; } });
    const rows = rowsOf([["A SHOP", -1], ["A SHOP", -2], ["B SHOP", -3], ["NETFLIX.COM", -4], ["MYSTERY", -5]]);
    const r = await classifyRows(rows, deps(model), { cancel });
    expect(model.turns).toHaveLength(1);
    expect(r.stats.cancelled).toBe(true);
    const by = (k: string) => r.decisions.get(k)!;
    expect(by("a shop|out")).toMatchObject({ label: "personal", source: "device-model" });
    expect(by("b shop|out")).toMatchObject({ label: "unsure", source: "basic-rules" });
    expect(by("netflix.com|out")).toMatchObject({ label: "personal", source: "basic-rules" });
    expect(by("mystery|out")).toMatchObject({ label: "unsure" });
  });
  it("reports progress after every merchant", async () => {
    const seen: number[][] = [];
    await classifyRows(rowsOf([["A", -1], ["B", -1], ["C", -1]]), deps(new FakeTransactionModel("available", { kind: "answer", text: "unsure" })), { onProgress: (p) => seen.push([p.done, p.total]) });
    expect(seen).toEqual([[1, 3], [2, 3], [3, 3]]);
  });
  it("calls the model once even when the state check fails or the model is reused across runs", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: "personal" });
    const rows = rowsOf([["A SHOP", -1]]);
    await classifyRows(rows, deps(model));
    await classifyRows(rows, deps(model));
    expect(model.turns).toHaveLength(2);
  });
});

describe("Property B3 (pure part): unsure and mixed without a percentage never reach the Cloud_Column, whatever the model returns", () => {
  const description = fc.constantFrom("THE HOME DEPOT #1", "NETFLIX.COM", "COLOR WORKS PAINT", "ACME", "Zelle from Pat", "GENERAL INSURANCE", "VERIZON WIRELESS", "MYSTERY", "SQUARE INC PAYOUT");
  const script = fc.oneof(
    fc.constantFrom(...VERDICTS).map((t): TxScript => ({ kind: "answer", text: t })),
    fc.string({ maxLength: 20 }).map((t): TxScript => ({ kind: "answer", text: t })),
    fc.constant<TxScript>({ kind: "throw" }),
  );
  const state = fc.constantFrom("available", "downloadable", "downloading", "unavailable" as const);
  it("for any rows, model answers and Device_State, the Cloud_Column holds only business rows (and mixed with a percentage)", async () => {
    await fc.assert(
      fc.asyncProperty(fc.array(fc.tuple(description, fc.integer({ min: -99999, max: 99999 }).filter((n) => n !== 0)), { minLength: 1, maxLength: 8 }), script, state, async (items, s, st) => {
        const model = new FakeTransactionModel(st as never, s);
        const rows = rowsOf(items);
        const r = await classifyRows(rows, deps(model));
        const labeled = applyDecisions(rows, r.decisions);
        for (const row of labeled) {
          if (columnOf(row) === "cloud") expect(row.label === "business" || (row.label === "mixed" && row.percent !== undefined)).toBe(true);
          if (row.label === "unsure") expect(columnOf(row)).toBe("stays");
          if (row.label === "mixed" && row.percent === undefined) expect(columnOf(row)).toBe("stays");
          if (row.thirdParty) expect(row.label).toBe("unsure");
        }
        const c = counts(labeled);
        expect(c.stays + c.cloud).toBe(labeled.length);
      }),
      { numRuns: 150 },
    );
  });
  it("a failed merchant's label comes from the other rules or is unsure, never from the failure (the Decision_Order as a table)", async () => {
    const table: [string, Label][] = [
      ["MYSTERY MERCHANT", "unsure"], ["THE HOME DEPOT #0623", "unsure"], ["NETFLIX.COM", "personal"], ["VERIZON WIRELESS PAYMENT", "mixed"], ["WHOLESALE SUPPLY INVOICE 2002", "unsure"], ["Zelle from Pat", "unsure"],
    ];
    for (const [d, expected] of table) {
      const model = new FakeTransactionModel("available", { kind: "throw" });
      expect((await label(d, deps(model))).label, d).toBe(expected);
    }
  });
});

describe("Property B7 (pure part): only the device classifies", () => {
  it("the router is given a device port and nothing cloud-capable: its source names no cloud model, and the check's 14 rows reach only the fake", async () => {
    const { readFileSync } = await import("node:fs");
    const { resolve } = await import("node:path");
    for (const f of ["router.ts", "prompt.ts", "verdict.ts", "basicRules.ts", "columns.ts", "rules.ts", "payload.ts"]) {
      expect(readFileSync(resolve(__dirname, "../src/transactions", f), "utf8"), f).not.toMatch(/hybridModel|cloudOnlyModel|ONLY_IN_CLOUD|PREFER_|getCloudFirebase|firebase\//);
    }
    const model = new FakeTransactionModel("available", { kind: "answer", text: "unsure" });
    const rows = rowsOf(TUNED_CASES.map((c) => [c.description, c.direction === "in" ? 100 : -100] as [string, number]));
    await classifyRows(rows, deps(model));
    expect(model.turns.length).toBeGreaterThan(0);
  });
  it("with the model unavailable nothing is asked of any model", async () => {
    const model = new FakeTransactionModel("unavailable");
    model.failIfCalled = true;
    await classifyRows(rowsOf(TUNED_CASES.map((c) => [c.description, -100] as [string, number])), deps(model));
    expect(model.attempts).toBe(0);
  });
  it("the cleaned description is the only form of a description the model sees", async () => {
    const model = new FakeTransactionModel("available", { kind: "answer", text: "personal" });
    const raw = "CARD 4000 1234 5678 9010 jane.doe@example.test (555) 555-0142 COFFEE";
    await classifyRows(rowsOf([[raw, -100]]), deps(model));
    expect(model.turns[0]).not.toMatch(/4000 1234|jane\.doe|555-0142/);
    expect(model.turns[0]).toContain(cl(raw) as Cleaned);
  });
});

// Feature: business-data, Property B12
describe("Property B12: only a rule puts a row in the cloud without the owner", () => {
  const description = fc.constantFrom(
    "SAFEWAY #1042 SAN JOSE CA", "TARGET #2210", "COSTCO WHOLESALE #0482", "MYSTERY MERCHANT", "AUTO PARTS DEPOT #55", "THE HOME DEPOT #0623", "FERGUSON PLUMBING SUPPLY #118",
    "NETFLIX.COM", "VERIZON WIRELESS PAYMENT", "WHOLESALE SUPPLY INVOICE 2002", "SQUARE INC PAYOUT", "Zelle payment from Pat Lee", "MONTHLY RENT STUDIO LEASE PAYMENT", "PG&E ELECTRIC BILL",
    "GENERAL LIABILITY INSURANCE PREMIUM", "MONTHLY SERVICE FEE", "ADP PAYROLL FEES", "IRS USATAXPYMT",
  );
  const script = fc.oneof(
    fc.constantFrom(...VERDICTS).map((t): TxScript => ({ kind: "answer", text: t })),
    fc.constant<TxScript>({ kind: "answer", text: "business" }),
    fc.string({ maxLength: 20 }).map((t): TxScript => ({ kind: "answer", text: t })),
    fc.constant<TxScript>({ kind: "throw" }),
  );
  const ruleArb = fc.option(
    fc.oneof(
      fc.constantFrom("business", "personal").map((l) => ({ label: l as "business" | "personal", at: "t" }) as MerchantRule),
      fc.integer({ min: 1, max: 99 }).map((p) => ({ label: "mixed", percent: p, at: "t" }) as MerchantRule),
    ),
    { nil: undefined },
  );
  it("whatever the device model returns for any merchant, no row reaches the payload unless a universal rule or an owner rule says business (or an owner percentage)", async () => {
    await fc.assert(
      fc.asyncProperty(
        fc.array(fc.tuple(description, fc.integer({ min: -99999, max: 99999 }).filter((n) => n !== 0), ruleArb), { minLength: 1, maxLength: 10 }),
        script, fc.constantFrom("available", "downloadable", "downloading", "unavailable" as const), fc.option(fc.constant("I repair homes."), { nil: null }),
        async (items, s, st, line) => {
          const rows = rowsOf(items.map(([d, c]) => [d, c] as [string, number]));
          const rules: Record<string, MerchantRule> = {};
          items.forEach(([, , rule], i) => { if (rule && !rules[rows[i].merchantKey]) rules[rows[i].merchantKey] = rule; });
          const r = await classifyRows(rows, deps(new FakeTransactionModel(st as never, s), { rules, businessLine: line }));
          const labeled = applyDecisions(rows, r.decisions);
          const sent = new Set(buildOutbound(labeled).map((o) => o.rowKey));
          for (const row of labeled) {
            const rule = rules[row.merchantKey];
            const allowed = rule
              ? rule.label === "business" || (rule.label === "mixed" && rule.percent !== undefined)
              : !row.thirdParty && matchUniversal(row.cleaned, row.direction) !== null;
            if (!allowed) expect(sent.has(row.rowKey), `${row.cleaned} ${JSON.stringify(s)}`).toBe(false);
            if (row.suggested) expect(columnOf(row)).toBe("stays");
          }
        }),
      { numRuns: 200 },
    );
  });
});
