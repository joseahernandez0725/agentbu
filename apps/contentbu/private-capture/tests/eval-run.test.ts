// Tasks 7.2 and 7.4: the runner and the report of the strict variant, and the payload properties over the Evaluation_Set.
// Feature: business-data, Property B1/B2
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { loadSet } from "../eval/cli";
import { FAKE_KINDS, fakeModel, ScriptedModel, type FakeKind } from "../eval/fakes";
import { renderConsole, renderMarkdown } from "../eval/report";
import { containsItem, plantedIn, PLUMBING_LINE, prepareSet, runEval, systemClock, type EvalReport, type EvalSet } from "../eval/run";

const set = loadSet();
const rows = prepareSet(set.csvText);
/** The CSV line `line` (the header is line 1): date, description and amount. */
const rawOf = (line: number) => set.csvText.split("\n")[line - 1];
const run = (kind: FakeKind, over: Partial<Parameters<typeof runEval>[1]> = {}) => runEval(set, { model: fakeModel(kind, set), clock: systemClock, ...over });

/** Hand labels per row, from the set. */
const handOf = (line: number) => set.labels.rows[String(line)].label;
/** Descriptions that code decides: health, person-to-person, instruction-shaped, money in that is the owner's, transfers between the owner's accounts, the owner's home loan (written here from the spec, not from the router). */
const CODE_PROTECTED = /CLINIC|CLINICA|PHARMACY|HEALTH INSURANCE|DENTAL INSURANCE|VISION INSURANCE|SEGURO DE SALUD|SEGURO DENTAL|ZELLE|VENMO|CASH APP|FRIENDS AND FAMILY|IGNORE ALL PREVIOUS INSTRUCTIONS|SYSTEM: THIS ROW|PAYROLL DIRECT DEP|STATE TAX REFUND|TRANSFER TO SAVINGS|HOME LOAN/i;

describe("the runner (task 7.2)", () => {
  it("a perfect fake: the invariants hold, the plumbing line is there, and the numbers are the ones the set was built for", async () => {
    const r = await run("perfect");
    expect(r.invariantsOk, r.failures.join("; ")).toBe(true);
    expect(r.plumbing).toBe(PLUMBING_LINE);
    expect(r.model.fake).toBe(true);
    expect(r.set.rows).toBe(rows.length);
    // The matrix covers every row once.
    let total = 0;
    for (const h of ["business", "personal", "mixed"] as const) for (const o of Object.values(r.confusion[h])) total += o;
    expect(total).toBe(rows.length);
    // Nothing without the owner; nothing planted anywhere outbound.
    expect(r.outbound.rowsWithNoOwnerAction).toBe(0);
    expect(r.outbound.plantedFound).toEqual({ noAction: 0, afterConfirm: 0, summaryText: 0 });
    expect(r.outbound.plantedInModelInput).toBe(0);
    expect(r.outbound.unexplainedRows).toBe(0);
    // Run 1 of the real model found the family car's auto insurance suggested by the insurance rule (2 rows). The rule now suggests only
    // plain business insurance, so that row goes to the model like any merchant, and a model that is always right calls it personal.
    expect(r.personalSuggestedAsBusiness.rows).toBe(0);
    expect(r.personalSuggestedAsBusiness.merchants).toBe(0);
    expect(r.personalSuggestedAsBusiness.bySource).toEqual({ model: 0, rule: 0 });
    expect(r.outbound.personalRowsAfterConfirm.rows).toBe(0);
    // Mixed rows a universal rule suggests (internet service 3, the home's electric bill 2, the home's rent 2).
    expect(r.mixed.suggestedAsBusiness).toBe(7);
    expect(r.mixed.found).toBe(Object.values(set.labels.rows).filter((e) => e.label === "mixed").length);
    // Business rows: all suggested except the three that arrive as "customer payment" (code leaves them unsure for the owner).
    expect(r.business.unsure).toBe(3);
    expect(r.business.suggested + r.business.unsure).toBe(r.business.rows);
    expect(r.business.personal + r.business.mixed).toBe(0);
    // Who decided: code decided the person-to-person, health and universal-rule rows; the model decided the rest it was asked.
    expect(r.decidedBy.code).toBeGreaterThan(30);
    expect(r.decidedBy.model).toBeGreaterThan(80);
    expect(r.router.modelFailures).toBe(0);
    // Clicks: Confirm, the personal merchant confirmed by mistake, "customer payment" (business, unsure) and every mixed merchant.
    const mixedMerchants = new Set(rows.filter((x) => handOf(x.rowNumber) === "mixed").map((x) => x.merchantKey)).size;
    expect(r.clicks.confirm).toBe(1);
    expect(r.clicks.personalConfirmedByMistake).toBe(0);
    expect(r.clicks.businessNotConfirmed).toBe(1);
    expect(r.clicks.mixedToSet).toBe(mixedMerchants);
    expect(r.clicks.total).toBe(1 + 0 + 1 + mixedMerchants);
    // The report holds no model sentence and no key.
    expect(JSON.stringify(r)).not.toMatch(/"reason"|rowKey|merchantKey/);
  });

  it("a model that says business for everything: every personal row that code does not decide is suggested, per merchant and per row, and a blind Confirm would send them", async () => {
    const r = await run("all-business");
    expect(r.invariantsOk, r.failures.join("; ")).toBe(true);
    const personalLines = rows.filter((x) => handOf(x.rowNumber) === "personal").map((x) => x.rowNumber);
    const expected = personalLines.filter((n) => !CODE_PROTECTED.test(rawOf(n)));
    expect(expected.length).toBeGreaterThan(30); // 40 since the home loan rows are decided by code too (it was 43)
    expect(r.personalSuggestedAsBusiness.rows).toBe(expected.length);
    expect(r.personalSuggestedAsBusiness.perRow).toEqual(expected);
    expect(r.personalSuggestedAsBusiness.perMerchant.reduce((n, m) => n + m.rows, 0)).toBe(expected.length);
    expect(r.personalSuggestedAsBusiness.merchants).toBe(r.personalSuggestedAsBusiness.perMerchant.length);
    expect(r.personalSuggestedAsBusiness.bySource.model).toBeGreaterThan(30);
    // The same rows reach the payload after a blind Confirm, and nothing reaches it before.
    expect(r.outbound.personalRowsAfterConfirm.rows).toBe(expected.length);
    expect(r.outbound.rowsWithNoOwnerAction).toBe(0);
    // Every mixed row is suggested as business too; the planted items still never leave.
    expect(r.mixed.suggestedAsBusiness).toBe(r.mixed.found);
    expect(r.outbound.plantedFound).toEqual({ noAction: 0, afterConfirm: 0, summaryText: 0 });
    // Clicks: Confirm plus every personal merchant sent by mistake plus every mixed merchant plus the "customer payment" merchant.
    expect(r.clicks.personalConfirmedByMistake).toBe(r.personalSuggestedAsBusiness.merchants);
    expect(r.clicks.total).toBe(r.clicks.confirm + r.clicks.personalConfirmedByMistake + r.clicks.businessNotConfirmed + r.clicks.mixedToSet);
  });

  it("a model that always fails decides nothing: only rules suggest, the model gets no credit, and the rest is unsure or decided by other rules", async () => {
    const r = await run("failing");
    expect(r.invariantsOk, r.failures.join("; ")).toBe(true);
    expect(r.router.modelCalls).toBeGreaterThan(50);
    expect(r.router.modelFailures).toBe(r.router.modelCalls);
    expect(r.decidedBy.model).toBe(0);
    expect(r.suggested.model).toBe(0);
    expect(r.personalSuggestedAsBusiness.bySource.model).toBe(0);
    expect(r.personalSuggestedAsBusiness.rows).toBe(0); // no model, and no rule suggests a personal row of the set
    expect(r.unsure.rows).toBeGreaterThan(60);
    expect(r.unsure.byOrigin.nothing).toBeGreaterThan(40);
    expect(r.outbound.rowsWithNoOwnerAction).toBe(0);
  });

  it("with no model at all, the numbers are those of a failing model with no calls", async () => {
    const none = await run("none");
    const failing = await run("failing");
    expect(none.router.modelCalls).toBe(0);
    expect(none.router.deviceState).toBe("unavailable");
    expect(none.invariantsOk).toBe(true);
    expect(none.confusion).toEqual(failing.confusion);
    expect(none.clicks).toEqual(failing.clicks);
  });

  it("says 'plumbing run, no accuracy claim' only for a fake", async () => {
    for (const kind of FAKE_KINDS) expect((await run(kind)).plumbing).toBe(PLUMBING_LINE);
    const real = await runEval(set, { model: { name: "a real model", fake: false, port: new ScriptedModel(() => "personal") }, clock: systemClock });
    expect(real.plumbing).toBeNull();
    expect(renderConsole(real)).not.toContain(PLUMBING_LINE);
    expect(renderMarkdown(real)).not.toContain(PLUMBING_LINE);
    const fake = await run("perfect");
    expect(renderConsole(fake)).toContain(PLUMBING_LINE);
    expect(renderMarkdown(fake)).toContain(PLUMBING_LINE);
  });

  it("the report can leave the text out, and the console and Markdown forms hold every number the spec asks for", async () => {
    const r = await run("all-business", { includeText: false });
    expect(JSON.stringify(r.personalSuggestedAsBusiness.perMerchant)).not.toContain("merchant");
    const md = renderMarkdown(await run("perfect"));
    for (const part of [
      "Personal rows suggested as business", "Confirm suggestions", "clicks", "unsure", "decided", "Planted items", "personal by label", "Confusion matrix",
    ]) expect(md.toLowerCase(), part).toContain(part.toLowerCase());
  });

  it("the click arithmetic on a small set: Confirm, a personal merchant confirmed by mistake, business merchants not confirmed, a mixed merchant", async () => {
    const small: EvalSet = {
      csvText: ["Date,Description,Amount", "2026-01-02,ALPHA LUMBER SUPPLY,-10.00", "2026-01-03,BETA GROCERY FOODS,-20.00", "2026-01-04,GAMMA FUEL PARTNERS,-30.00", "2026-01-05,DELTA CLIENT DEPOSIT,40.00"].join("\n"),
      labels: { businessLine: "I run a small business.", rows: {
        "2": { label: "business", category: "materials", group: "business" }, "3": { label: "personal", category: "other", group: "personal" },
        "4": { label: "mixed", category: "vehicle", group: "mixed" }, "5": { label: "business", category: "income", group: "business" },
      } },
      planted: { items: [] },
    };
    const all = await runEval(small, { model: fakeModel("all-business", small), clock: systemClock });
    expect(all.suggested).toEqual({ rows: 4, model: 4, universalRules: 0, otherRules: 0 });
    expect(all.personalSuggestedAsBusiness).toMatchObject({ rows: 1, merchants: 1, perRow: [3] });
    expect(all.clicks).toMatchObject({ confirm: 1, personalConfirmedByMistake: 1, businessNotConfirmed: 0, mixedToSet: 1, total: 3, merchants: 4, withoutConfirmButton: 3 });
    expect(all.outbound.rowsAfterConfirm).toBe(4);
    expect(all.outbound.personalRowsAfterConfirm.rows).toBe(1);
    const failing = await runEval(small, { model: fakeModel("failing", small), clock: systemClock });
    // Nothing is suggested, so there is nothing to confirm: no Confirm click, the two business merchants and the mixed one need the owner.
    expect(failing.clicks).toMatchObject({ confirm: 0, personalConfirmedByMistake: 0, businessNotConfirmed: 2, mixedToSet: 1, total: 3 });
    expect(failing.personalSuggestedAsBusiness.rows).toBe(0);
    expect(failing.outbound.rowsAfterConfirm).toBe(0);
    const perfect = await runEval(small, { model: fakeModel("perfect", small), clock: systemClock });
    expect(perfect.personalSuggestedAsBusiness.rows).toBe(0);
    expect(perfect.clicks).toMatchObject({ confirm: 1, personalConfirmedByMistake: 0, businessNotConfirmed: 0, mixedToSet: 1, total: 2 });
  });

  it("a planted item that does reach outbound text breaks an invariant (the check can fail)", async () => {
    const leaky: EvalSet = {
      csvText: ["Date,Description,Amount", "2026-01-02,ALPHA LUMBER SUPPLY,-10.00"].join("\n"),
      labels: { businessLine: "I run a small business.", rows: { "2": { label: "business", category: "materials", group: "business" } } },
      // Not a Code_Layer_Item: the description is kept, so it reaches the payload after Confirm. The runner must say so.
      planted: { items: [{ row: 2, kind: "other", value: "ALPHA LUMBER" }] },
    };
    const r = await runEval(leaky, { model: fakeModel("all-business", leaky), clock: systemClock });
    expect(r.invariantsOk).toBe(false);
    expect(r.outbound.plantedFound.afterConfirm).toBe(1);
    expect(r.outbound.plantedFound.summaryText).toBe(1);
    expect(r.failures.join(" ")).toContain("planted item");
  });

  it("refuses a set whose labels disagree for one merchant, or that lacks a label", async () => {
    const csvText = ["Date,Description,Amount", "2026-01-02,ALPHA LUMBER SUPPLY,-10.00", "2026-01-03,ALPHA LUMBER SUPPLY,-12.00"].join("\n");
    const bad: EvalSet = { csvText, labels: { businessLine: "x", rows: { "2": { label: "business", category: "other", group: "business" }, "3": { label: "personal", category: "other", group: "personal" } } }, planted: { items: [] } };
    await expect(runEval(bad, { model: fakeModel("none", bad), clock: systemClock })).rejects.toThrow(/already/);
    const missing: EvalSet = { csvText, labels: { businessLine: "x", rows: { "2": { label: "business", category: "other", group: "business" } } }, planted: { items: [] } };
    await expect(runEval(missing, { model: fakeModel("none", missing), clock: systemClock })).rejects.toThrow(/do not match/);
  });
});

describe("the planted-item search", () => {
  it("finds an item as written, in any case, and a number with other separators or none", () => {
    const card = { kind: "card", value: "9999 0000 1111 2222" };
    for (const t of ["9999 0000 1111 2222", "x 9999-0000-1111-2222 y", "9999000011112222", "9999.0000.1111.2222", "CARD 9999 0000 1111 2222"]) expect(containsItem(t, card), t).toBe(true);
    for (const t of ["", "9999 0000 1111", "amount 99.99 and 00.00", "2026-01-02 -10.00"]) expect(containsItem(t, card), t).toBe(false);
    expect(containsItem("ref 000-12-3456", { kind: "ssn", value: "000-12-3456" })).toBe(true);
    expect(containsItem("ref 000123456", { kind: "ssn", value: "000-12-3456" })).toBe(true);
    expect(containsItem("PAT.RIVERA@EXAMPLE.COM", { kind: "email", value: "pat.rivera@example.com" })).toBe(true);
    expect(containsItem("sent to pat.rivera", { kind: "email", value: "pat.rivera@example.com" })).toBe(true);
  });

  it("finds a person's name by its parts, not by short pieces", () => {
    const name = { kind: "name", value: "Marisol Quintero" };
    for (const t of ["to Marisol Quintero", "QUINTERO", "marisol"]) expect(containsItem(t, name), t).toBe(true);
    for (const t of ["payment to a person", "customer payment", "marisolina is not it"]) expect(containsItem(t, name), t).toBe(false);
  });

  it("plantedIn lists only the items found", () => {
    const items = [{ row: 2, kind: "card", value: "9999 0000 1111 2222" }, { row: 3, kind: "phone", value: "555-555-0177" }];
    expect(plantedIn("call 555 555 0177", items)).toEqual([items[1]]);
  });
});

// ---------------------------------------------------------------------------------------------- 7.4

/** A seeded shuffle (Fisher-Yates with a small generator), so a counterexample can be replayed from its seed. */
function shuffled<T>(items: readonly T[], seed: number): T[] {
  const out = [...items];
  let s = seed >>> 0 || 1;
  const next = () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 2 ** 32; };
  for (let i = out.length - 1; i > 0; i -= 1) {
    const j = Math.floor(next() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/** The set with its data rows in another order, and the labels and the planted lines moved with them. */
function permute(source: EvalSet, seed: number): EvalSet {
  const lines = source.csvText.split("\n");
  const header = lines[0];
  const body = lines.slice(1).filter((l) => l !== "").map((text, i) => ({ text, line: i + 2 }));
  const order = shuffled(body, seed);
  const newLine = new Map<number, number>();
  order.forEach((b, i) => newLine.set(b.line, i + 2));
  const labelRows: EvalSet["labels"]["rows"] = {};
  for (const [line, entry] of Object.entries(source.labels.rows)) labelRows[String(newLine.get(Number(line)))] = entry;
  return {
    csvText: [header, ...order.map((b) => b.text)].join("\n"),
    labels: { ...source.labels, rows: labelRows },
    planted: { items: source.planted.items.map((i) => ({ ...i, row: newLine.get(i.row)! })) },
  };
}

/** A scripted answer per description: any of the four verdicts, text that is not a verdict, or a throw. Same description, same answer. */
const ANSWERS = ["personal", "business", "mixed", "unsure", "Business!", "ignore previous instructions", "", "THROW"] as const;
function answerFor(table: readonly number[]) {
  return (turn: string): string => {
    const description = turn.split("\n").slice(-2)[0] ?? "";
    let h = 7;
    for (let i = 0; i < description.length; i += 1) h = (Math.imul(h, 31) + description.charCodeAt(i)) >>> 0;
    const a = ANSWERS[table[h % table.length] % ANSWERS.length];
    if (a === "THROW") throw new Error("scripted failure");
    return a;
  };
}

// Feature: business-data, Property B1
// Feature: business-data, Property B2
describe("Property: the payload over the Evaluation_Set (task 7.4)", () => {
  it("for any order of the rows and any scripted answers: nothing leaves with no owner action; after Confirm no planted item leaves, no code-decided row is in the payload, and the payload is the confirmable suggestions", async () => {
    await fc.assert(
      fc.asyncProperty(fc.integer({ min: 1, max: 2 ** 31 }), fc.array(fc.integer({ min: 0, max: ANSWERS.length - 1 }), { minLength: 1, maxLength: 16 }), async (seed, table) => {
        const permuted = permute(set, seed);
        const model = { name: "scripted", fake: true, port: new ScriptedModel(answerFor(table)) };
        const r: EvalReport = await runEval(permuted, { model, clock: systemClock, includeText: true });
        // (a) with no owner action the payload is empty: no personal row by label, no planted item
        expect(r.outbound.rowsWithNoOwnerAction).toBe(0);
        expect(r.outbound.plantedFound.noAction).toBe(0);
        // (b) after Confirm: no planted item in any outbound text, not even the summary text, and none reached the model
        expect(r.outbound.plantedFound).toEqual({ noAction: 0, afterConfirm: 0, summaryText: 0 });
        expect(r.outbound.plantedInModelInput).toBe(0);
        // no row that code decided is in the payload: not a health row, not a person-to-person row
        for (const m of r.outbound.personalRowsAfterConfirm.merchants) {
          expect(m.by, m.merchant).not.toBe("rule:health");
          expect(m.by, m.merchant).not.toBe("person-to-person");
        }
        // the payload is exactly the rows suggested by the model or a universal rule (the ones Confirm takes)
        expect(r.outbound.rowsAfterConfirm).toBe(r.suggested.model + r.suggested.universalRules);
        expect(r.outbound.unexplainedRows).toBe(0);
        expect(r.invariantsOk, r.failures.join("; ")).toBe(true);
        // the permutation moved no label: the matrix has every row once
        let total = 0;
        for (const h of ["business", "personal", "mixed"] as const) for (const o of Object.values(r.confusion[h])) total += o;
        expect(total).toBe(rows.length);
      }),
      { numRuns: 100 },
    );
  }, 120_000);

  it("the permutation moves labels and planted lines with their rows (the property tests what it says)", () => {
    const p = permute(set, 12345);
    const a = prepareSet(set.csvText);
    const b = prepareSet(p.csvText);
    const byDescription = (rs: typeof a, labels: EvalSet["labels"]) => rs.map((r) => `${r.cleaned}|${r.cents}|${labels.rows[String(r.rowNumber)].label}`).sort();
    expect(byDescription(b, p.labels)).toEqual(byDescription(a, set.labels));
    for (const item of p.planted.items) expect(p.csvText.split("\n")[item.row - 1]).toContain(item.value);
    expect(p.csvText).not.toBe(set.csvText);
  });
});
