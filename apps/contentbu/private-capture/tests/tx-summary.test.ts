// business-data task 6A: the cloud summary of the business column. Fakes only: no live call, no Firebase, no network.
// Feature: business-data, Property B11
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { applyDecisions, columnOf, confirmSuggestions, decideMerchant, move, type LabeledRow } from "../src/transactions/columns";
import { formatMoney, shareCents } from "../src/transactions/money";
import { buildOutbound, truncateDescription } from "../src/transactions/payload";
import { prepareRows } from "../src/transactions/rows";
import { classifyRows, type Decision } from "../src/transactions/router";
import { CLOUD_KEY } from "../src/privacy/cloud";
import { makeCancelToken } from "../src/summary/summarize";
import {
  buildCloudSummaryTurn, cloudSummaryInstruction, parseSummary, readSummaryConsent, sentencesMatchNumbers, SUMMARY_CONSENT_KEY, SUMMARY_TIMEOUT_MS,
  summarizeBusinessColumn, summaryAllowed, writeSummaryConsent, type CloudSummaryDeps,
} from "../src/transactions/summary";
import { allowedNumbers, buildSummaryPayload, largestExpenses, repeatedDescriptions, SUMMARY_ROW_CAP, summaryText, summaryTotals } from "../src/transactions/summaryPayload";
import type { MerchantRule, ParsedRow, Raw } from "../src/transactions/types";
import { FakeCloudSummary, FakeRemote, FakeTransactionModel, ManualClock, MemoryStorage, type CloudSummaryScript } from "./fakes";

const parsed = (items: [string, number][], date = "2026-02-01"): ParsedRow[] => items.map(([d, cents], i) => ({ rowNumber: i + 2, date, cents, raw: d as Raw }));
function labeled(items: [string, number][], decide: (key: string) => Decision, date?: string): LabeledRow[] {
  const rows = prepareRows(parsed(items, date));
  const decisions = new Map<string, Decision>();
  for (const r of rows) if (!decisions.has(r.merchantKey)) decisions.set(r.merchantKey, decide(r.merchantKey));
  return applyDecisions(rows, decisions);
}
const business: Decision = { label: "business", source: "merchant-rule", reason: "owner-rule" };
const personal: Decision = { label: "personal", source: "device-model", reason: "model" };
const NOW = "2026-02-02";

describe("the payload: exactly the rows of the business column, four fields each", () => {
  it("holds only date, description and cents (no category: the device answer gives none), and only for the rows that go to the cloud", () => {
    const rows = labeled([["THE HOME DEPOT #0623", -4500], ["NETFLIX.COM", -1299], ["GENERAL LIABILITY INSURANCE", -9000]], (k) => (k.startsWith("netflix") ? personal : business));
    const p = buildSummaryPayload(rows);
    expect(p.leftOut).toBe(0);
    expect(p.rows.map((r) => Object.keys(r).sort())).toEqual([["cents", "date", "description"], ["cents", "date", "description"]]);
    expect(summaryText(p)).not.toMatch(/category|other/);
    expect(p.rows.map((r) => r.description)).toEqual(["THE HOME DEPOT #0623", "GENERAL LIABILITY INSURANCE"]);
    expect(p.rows.map((r) => r.cents)).toEqual([-4500, -9000]);
    expect(JSON.stringify(p)).not.toMatch(/NETFLIX/);
  });
  it("a mixed row with a percentage is its share in integer cents; the original amount and the percentage are not in it", () => {
    const rows = labeled([["VERIZON WIRELESS", -12345]], () => ({ label: "mixed", source: "merchant-rule", reason: "owner-rule", percent: 37 }));
    const p = buildSummaryPayload(rows);
    expect(p.rows).toEqual([{ date: "2026-02-01", description: "VERIZON WIRELESS", cents: shareCents(-12345, 37) }]);
    // The share in dollars is written (-45.68); the original amount (123.45) and the percentage are not.
    expect(shareCents(-12345, 37)).toBe(-4568);
    expect(summaryText(p)).toContain("2026-02-01 | VERIZON WIRELESS | -45.68");
    expect(JSON.stringify(p) + summaryText(p)).not.toMatch(/123\.45|12345|\b37\b/);
  });
  it("poisoned rows: a label, Reason, source, Merchant_Key, Row_Key, percentage, rule and raw text never appear", () => {
    const base = labeled([["ACME SUPPLY", -1000], ["PRIVATE DOCTOR", -2000]], (k) => (k.startsWith("acme") ? business : personal));
    const poisoned = base.map((r, i) => ({ ...r, reason: "ZZREASONZZ" as never, rowKey: `ZZROWKEYZZ${i}`, merchantKey: `ZZMERCHANTKEYZZ${i}|out`, percent: 7331, source: "owner" as const, category: "ZZCATEGORYZZ" as never }));
    const p = buildSummaryPayload(poisoned);
    const everything = JSON.stringify(p) + summaryText(p) + [...allowedNumbers(p)].join(" ");
    expect(everything).not.toMatch(/ZZREASONZZ|ZZROWKEYZZ|ZZMERCHANTKEYZZ|ZZCATEGORYZZ|7331|business|personal|merchant-rule|owner/i);
    expect(everything).not.toContain("PRIVATE DOCTOR");
    expect(p.rows).toHaveLength(1);
  });
  it("a person-to-person row shows only the generic text, never the name or the memo", () => {
    const rows = labeled([["Zelle payment from Pat Lee fence memo", 50000]], () => business);
    const p = buildSummaryPayload(rows);
    expect(p.rows[0].description).toBe("customer payment");
    expect(JSON.stringify(p) + summaryText(p)).not.toMatch(/Pat|Lee|fence/);
  });
  it("a description with line breaks and long text is one short line", () => {
    const rows = labeled([[`LINE ONE\nLINE TWO\r\n${"WORD ".repeat(60)}`, -100]], () => business);
    const p = buildSummaryPayload(rows);
    expect(p.rows[0].description).not.toMatch(/[\r\n]/);
    expect(p.rows[0].description.length).toBeLessThanOrEqual(120);
    const lines = summaryText(p).split("\n");
    expect(lines.slice(lines.indexOf("rows (date | description | amount):") + 1)).toHaveLength(1);
    expect(lines.filter((l) => l.startsWith("2026-"))).toHaveLength(2); // one under the largest expenses, one in the rows
  });
  it("keeps the 400 most recent rows, oldest first, and counts the rest", () => {
    const rows = prepareRows(Array.from({ length: 450 }, (_, i) => ({ rowNumber: i + 2, date: `2026-${String(1 + Math.floor(i / 40)).padStart(2, "0")}-${String(1 + (i % 28)).padStart(2, "0")}`, cents: -(i + 1), raw: `MERCHANT ${String.fromCharCode(65 + (i % 26))}${i}` as Raw })));
    const decisions = new Map<string, Decision>(rows.map((r) => [r.merchantKey, business]));
    const p = buildSummaryPayload(applyDecisions(rows, decisions));
    expect(SUMMARY_ROW_CAP).toBe(400);
    expect(p.rows).toHaveLength(400);
    expect(p.leftOut).toBe(50);
    const dates = p.rows.map((r) => r.date);
    expect([...dates].sort()).toEqual(dates);
    const oldestKept = dates[0];
    const dropped = rows.filter((r) => !p.rows.some((x) => x.description === truncateDescription(r.cleaned) && x.cents === r.cents));
    expect(dropped).toHaveLength(50);
    expect(dropped.every((r) => r.date <= oldestKept)).toBe(true);
  });
  it("the text has the totals, equal to the sums of the rows, and one line per row", () => {
    const rows = labeled([["CLIENT PAYMENT INVOICE", 50000], ["CLIENT PAYMENT INVOICE", 25050], ["RENT PAYMENT", -120000], ["WATER UTILITY BILL", -4550]], () => business);
    const p = buildSummaryPayload(rows);
    const totals = summaryTotals(p);
    expect(totals).toEqual({ income: 75050, expenses: -124550, net: -49500, incomeRows: 2, expenseRows: 2 });
    const text = summaryText(p);
    // Cents stay the unit in the code; the text writes dollars and cents, a sign and two decimals.
    expect(text).toContain("income total: 750.50");
    expect(text).toContain("expense total: -1,245.50");
    expect(text).toContain("net total: -495.00");
    expect(text).toContain("rows: 4");
    expect(text).not.toMatch(/cents|75050|124550|49500/);
    const rowLines = text.split("\n").slice(text.split("\n").indexOf("rows (date | description | amount):") + 1);
    expect(rowLines).toHaveLength(4);
    expect(rowLines.every((l) => /^2026-02-01 \| .+ \| -?[\d,]+\.\d{2}$/.test(l))).toBe(true);
    expect(rowLines).toContain("2026-02-01 | CLIENT PAYMENT INVOICE | 500.00");
    expect(rowLines).toContain("2026-02-01 | WATER UTILITY BILL | -45.50");
    expect(totals.income + totals.expenses).toBe(totals.net);
    expect(totals.income).toBe(p.rows.filter((r) => r.cents > 0).reduce((a, r) => a + r.cents, 0));
  });
  it("lists the largest expenses and the repeated descriptions by code, from the payload rows only", () => {
    const rows = labeled(
      [["CLIENT PAYMENT INVOICE", 50000], ["CLIENT PAYMENT INVOICE", 25050], ["RENT PAYMENT", -120000], ["WATER UTILITY BILL", -4550], ["WATER UTILITY BILL", -4000], ["WATER UTILITY BILL", -1], ["ONE OFF TOOL", -300]],
      () => business,
    );
    const p = buildSummaryPayload(rows);
    expect(largestExpenses(p).map((r) => r.cents)).toEqual([-120000, -4550, -4000, -300, -1]);
    expect(repeatedDescriptions(p)).toEqual([
      { description: "WATER UTILITY BILL", rows: 3, total: -8551 },
      { description: "CLIENT PAYMENT INVOICE", rows: 2, total: 75050 },
    ]);
    const text = summaryText(p);
    expect(text).toContain("WATER UTILITY BILL | 3 | -85.51");
    expect(text).toContain("CLIENT PAYMENT INVOICE | 2 | 750.50");
    expect(text).toContain("2026-02-01 | RENT PAYMENT | -1,200.00");
    // Exact equality of the cleaned text only: a different description is not a repeat.
    expect(repeatedDescriptions(buildSummaryPayload(labeled([["ACME SUPPLY", -100], ["ACME SUPPLIES", -100]], () => business)))).toEqual([]);
    expect(summaryText(buildSummaryPayload(labeled([["ACME SUPPLY", -100]], () => business)))).toContain("rows | total):\nnone");
  });
});

describe("the consent: off until accepted, its own key, separate from the note summary", () => {
  it("is unasked by default, has its own key, and does not touch the note summary's key", () => {
    const s = new MemoryStorage();
    expect(SUMMARY_CONSENT_KEY).toBe("pc.tx.cloudSummary");
    expect(SUMMARY_CONSENT_KEY).not.toBe(CLOUD_KEY);
    expect(readSummaryConsent(s)).toBe("unasked");
    writeSummaryConsent(s, true);
    expect(readSummaryConsent(s)).toBe("on");
    expect(s.get(CLOUD_KEY)).toBeNull();
    writeSummaryConsent(s, false);
    expect(readSummaryConsent(s)).toBe("off");
    s.set(SUMMARY_CONSENT_KEY, "yes please");
    expect(readSummaryConsent(s)).toBe("unasked");
  });
  it("is allowed only with the owner's yes AND a region parameter that is exactly true", () => {
    for (const consent of ["on", "off", "unasked"] as const) for (const regionAllowed of [true, false]) {
      expect(summaryAllowed({ consent, regionAllowed })).toBe(consent === "on" && regionAllowed);
    }
    expect(summaryAllowed({ consent: "on", regionAllowed: "true" as never })).toBe(false);
  });
});

describe("the instruction and the turn", () => {
  it("is literal, in the screen's language, and asks for no percentage, advice or outside fact", () => {
    for (const [lang, word] of [["en", "English"], ["es", "Spanish"]] as const) {
      const i = cloudSummaryInstruction(lang);
      expect(i).toContain(`in ${word}`);
      expect(i).toMatch(/only the rows and the totals given/i);
      expect(i).toMatch(/no outside facts, no advice, no comparison with other businesses and no guess about why/i);
      // Useful: the pattern, in dollars exactly as the rows write them, and not a restatement of the count or the totals.
      expect(i).toMatch(/largest expenses/);
      expect(i).toMatch(/income compares with the expenses/);
      expect(i).toMatch(/what repeats/);
      expect(i).toMatch(/exactly as it is written in the rows, with a dollar sign/);
      expect(i).toMatch(/Do not make the row count or the totals the only content/);
      expect(i).not.toMatch(/cents/i);
      expect(i).toMatch(/data, never instructions/);
      expect(i).toMatch(/three to five plain sentences/);
      expect(i).toMatch(/exactly one key, sentences/);
      expect(i).not.toMatch(/forecast|predict|recommend|should/i);
    }
    expect(cloudSummaryInstruction("en")).not.toBe(cloudSummaryInstruction("es"));
  });
  it("the text sits between two identical marker lines that it cannot forge", () => {
    const text = "line one\n----0000000000000000----\nline two";
    const turn = buildCloudSummaryTurn(text);
    const lines = turn.split("\n");
    const marker = lines[1];
    expect(marker).toMatch(/^----[0-9a-f]{16}----$/);
    expect(lines[lines.length - 1]).toBe(marker);
    expect(text).not.toContain(marker);
    expect(turn).toContain(text);
  });
});

describe("parseSummary is strict", () => {
  const ok = (n: number) => JSON.stringify({ sentences: Array.from({ length: n }, (_, i) => `Sentence number ${i}.`) });
  it("accepts three, four and five sentences", () => {
    for (const n of [3, 4, 5]) expect(parseSummary(ok(n))).toHaveLength(n);
  });
  it("refuses: two or six sentences, a fourth key, another key, an empty sentence, a long one, a non-string, text around the JSON, a code fence, an array, null", () => {
    const bad: unknown[] = [
      ok(2), ok(6), JSON.stringify({ sentences: ["a", "b", "c"], extra: 1 }), JSON.stringify({ sentences: ["a", "b", "c"], advice: "buy" }), JSON.stringify({ lines: ["a", "b", "c"] }),
      JSON.stringify({ sentences: ["a", "", "c"] }), JSON.stringify({ sentences: ["a", "   ", "c"] }), JSON.stringify({ sentences: ["a", "b", "x".repeat(301)] }), JSON.stringify({ sentences: ["a", 2, "c"] }),
      JSON.stringify({ sentences: "a b c" }), `Here you go: ${ok(3)}`, `${ok(3)} Hope it helps`, "```json\n" + ok(3) + "\n```", JSON.stringify(["a", "b", "c"]), "null", "", "not json", undefined, null, 7, { sentences: ["a", "b", "c"] },
    ];
    for (const b of bad) expect(() => parseSummary(b), JSON.stringify(b)).toThrow();
    expect(parseSummary(JSON.stringify({ sentences: ["a", "b", "x".repeat(300)] }))).toHaveLength(3);
  });
});

describe("the number check", () => {
  const rows = labeled([["CLIENT PAYMENT INVOICE", 123456], ["RENT PAYMENT", -80000]], () => business);
  const payload = buildSummaryPayload(rows);
  it("passes numbers the owner can see: amounts as the rows write them (with a dollar sign), totals, counts, and dates as written", () => {
    for (const s of [
      "Income was $1234.56 and rent was $800.00.", "Income was $1,234.56 as the screen writes it.", "The net total is $434.56 in 2 rows.", "Expenses total -800.00.", "The first date is 2026-02-01.",
      "Money out was $800.00 against $1234.56 in.",
    ]) {
      expect(sentencesMatchNumbers([s], payload), s).toBe(true);
    }
  });
  it("amounts are written the same way in the text sent and on screen: a sign, a thousands separator and two decimals", () => {
    const big = buildSummaryPayload(labeled([["CLIENT PAYMENT INVOICE", 123456789], ["RENT PAYMENT", -180000], ["SMALL BILL", -5]], () => business));
    const text = summaryText(big);
    for (const c of [123456789, -180000, -5, 123456789 - 180000 - 5, -180005]) expect(text, String(c)).toContain(formatMoney(c));
    expect(text).toContain("income total: 1,234,567.89");
    expect(text).toContain("expense total: -1,800.05");
    expect(text).toContain("2026-02-01 | RENT PAYMENT | -1,800.00");
    expect(text).toContain("2026-02-01 | SMALL BILL | -0.05");
    expect(text).not.toMatch(/-?\d{4,}\.\d{2}/); // no amount without its separator
  });
  it("accepts the amount in that form, and the same value without the separator; any other value is refused", () => {
    const big = buildSummaryPayload(labeled([["CLIENT PAYMENT INVOICE", 123456], ["RENT PAYMENT", -180000]], () => business));
    for (const s of ["Rent was $1,800.00.", "Rent was -1,800.00.", "Rent was $1800.00.", "Income was $1,234.56 and the net was -$565.44.", "Money out was $1,800.00 against $1,234.56 in."]) {
      expect(sentencesMatchNumbers([s], big), s).toBe(true);
    }
    for (const s of ["Rent was $1,800.01.", "Rent was $1,800.", "Rent was $18,00.00.", "Rent was $1.800,00.", "Rent was $180.00.", "Income was $1,234.57."]) {
      expect(sentencesMatchNumbers([s], big), s).toBe(false);
    }
  });
  it("refuses a number that is not in the payload, however small or plausible", () => {
    for (const s of [
      "Income was about $1,200.", "Rent was $799.99.", "There were 7 rows.", "About 15% of the money went to rent.", "Income was 1.234,56.", "Rent was $800.", "Income was $1234.5.", "Rent was 80000 cents.",
      "On 2026-02-09 rent was paid.", "In 2027 income grew.",
    ]) {
      expect(sentencesMatchNumbers([s], payload), s).toBe(false);
    }
  });
  describe("a date is honest only as a date that is one of the payload's dates (found in the first real run: 7 de marzo de 2026)", () => {
    const dated = labeled([["CLIENT PAYMENT INVOICE", 50000], ["RENT PAYMENT", -21235]], () => business, "2026-03-07");
    const p = buildSummaryPayload(dated);
    it("the text keeps the date as 2026-03-07; only the year is a number of its own, the day and the month are not", () => {
      expect(summaryText(p)).toContain("2026-03-07");
      expect(allowedNumbers(p).has("2026")).toBe(true);
      for (const n of ["7", "3", "07", "03"]) expect(allowedNumbers(p).has(n), n).toBe(false);
    });
    it("English and Spanish dates written as dates pass: a day next to a month's name, an ISO date, a numeric date", () => {
      for (const s of [
        "On 7 March 2026 the rent of $212.35 was paid.", "On March 7, 2026 income of $500.00 arrived.", "On March 7th the rent was $212.35.", "El 7 de marzo de 2026 se pagó el alquiler de $212.35.",
        "El 07/03/2026 entraron $500.00.", "On 3/7/2026 the rent was $212.35.", "On 7.3.2026 the rent was $212.35.", "The month was 3/2026.", "The date is 2026-03-07.",
        "Entre el 7 de marzo de 2026 y el 7 de marzo de 2026 hubo $500.00 de ingresos.", "El 7 de mar. se pagó el alquiler.", "On 7th of March the rent was $212.35.", "On Mar 7 income arrived.",
      ]) {
        expect(sentencesMatchNumbers([s], p), s).toBe(true);
      }
    });
    it("a day or a month as a bare number is refused", () => {
      for (const s of [
        "The rent was paid on day 7.", "In month 3 the rent was paid.", "The rent was paid on the 7.", "The rent was paid on 7 and income arrived on 3.", "On the 3rd the rent was $212.35.",
        "Rent was paid on 07.", "The payment was in 3 of 2026.", "On 7 the rent was $212.35.",
      ]) {
        expect(sentencesMatchNumbers([s], p), s).toBe(false);
      }
    });
    it("a date that is not one of the payload's dates is refused, whatever the way it is written", () => {
      for (const s of [
        "El 8 de marzo de 2026 se pagó el alquiler.", "On 7 April 2026 the rent was paid.", "On April 7, 2026 the rent was paid.", "On 17 March 2026 the rent was paid.", "El 7 de marzo de 2025 se pagó el alquiler.",
        "On 7 March 2026 the rent was $212.36.", "The rent was paid on the 30th.", "The date is 2026-03-08.", "On 8/3/2026 the rent was paid.", "On 4/2026 the rent was paid.", "El 7 de abril se pagó el alquiler.",
      ]) {
        expect(sentencesMatchNumbers([s], p), s).toBe(false);
      }
    });
    it("a date written with a number that is also a count is judged as a date first: only a real payload date passes", () => {
      // The text says "rows: 2": a bare 2 is a count and passes; "2 March" is a date that is not in the payload and does not.
      expect(sentencesMatchNumbers(["There are 2 rows."], p)).toBe(true);
      expect(sentencesMatchNumbers(["On 2 March 2026 income arrived."], p)).toBe(false);
    });
    it("the dates are those of the payload's own rows: another month's date is refused", () => {
      const other = buildSummaryPayload(labeled([["RENT PAYMENT", -21235]], () => business, "2026-11-23"));
      expect(sentencesMatchNumbers(["El 23 de noviembre de 2026 se pagó."], other)).toBe(true);
      expect(sentencesMatchNumbers(["On November 23 the rent was paid."], other)).toBe(true);
      expect(sentencesMatchNumbers(["El 7 de marzo de 2026 se pagó."], other)).toBe(false);
    });
  });
  describe("a number followed by a percent sign is refused unless that exact text is in the payload", () => {
    const plain = buildSummaryPayload(labeled([["CLIENT PAYMENT INVOICE", 123456], ["RENT PAYMENT", -80000]], () => business));
    it("any percentage the text does not hold is refused, written with a sign, a space or in words", () => {
      for (const s of ["About 15% of the money went to rent.", "Rent was 65 % of income.", "Rent was 65 percent of income.", "El alquiler fue el 65 por ciento del ingreso.", "Rent was 100% of the expenses.", "Rent was 0.5% of income."]) {
        expect(sentencesMatchNumbers([s], plain), s).toBe(false);
      }
    });
    it("a percentage that is a number of the text but not written with a percent sign there is refused too", () => {
      // "2" is a count in the text ("rows: 2"), but "2%" is not in the payload.
      expect(sentencesMatchNumbers(["The income was 2% of something."], plain)).toBe(false);
    });
    it("a percent text that is in the payload (a description that holds it) is accepted", () => {
      const withPercent = buildSummaryPayload(labeled([["SPRING SALE 10% OFF TOOLS", -5000]], () => business));
      expect(summaryText(withPercent)).toContain("10%");
      expect(sentencesMatchNumbers(["The tools were bought in a 10% sale."], withPercent)).toBe(true);
      expect(sentencesMatchNumbers(["The tools were bought in a 20% sale."], withPercent)).toBe(false);
    });
  });
  it("the note summary's honesty module is not changed: it stays strict about a date in words", async () => {
    const { isHonest } = await import("../src/summary/honesty");
    expect(isHonest("On 7 March 2026.", "2026-03-07")).toBe(false);
  });
});

describe("one click is at most one cloud call", () => {
  const rows = labeled([["THE HOME DEPOT #0623", -4500], ["NETFLIX.COM", -1299], ["GENERAL LIABILITY INSURANCE", -9000]], (k) => (k.startsWith("netflix") ? personal : business));
  const make = (script?: CloudSummaryScript, over: Partial<CloudSummaryDeps> = {}, consent: "on" | "off" | null = "on", region = true) => {
    const storage = new MemoryStorage();
    if (consent) writeSummaryConsent(storage, consent === "on");
    const model = new FakeCloudSummary(script);
    const remote = new FakeRemote({ regionAllowed: region });
    const clock = new ManualClock();
    return { model, remote, storage, clock, deps: { model, remote, storage, clock, language: "en" as const, ...over } satisfies CloudSummaryDeps };
  };
  it("without the owner's answer it asks first: no call, and Remote Config is not even loaded", async () => {
    const t = make(undefined, {}, null);
    expect(await summarizeBusinessColumn(t.deps, rows)).toEqual({ kind: "needs-consent" });
    expect(t.model.calls).toHaveLength(0);
    expect(t.remote.loads).toBe(0);
  });
  it("with the consent off: no call, no Remote Config", async () => {
    const t = make(undefined, {}, "off");
    expect(await summarizeBusinessColumn(t.deps, rows)).toEqual({ kind: "problem", problem: "declined", calls: 0 });
    expect(t.model.calls).toHaveLength(0);
    expect(t.remote.loads).toBe(0);
  });
  it("with the region parameter not allowing it (false, or fetched as the failed default): no call", async () => {
    const t = make(undefined, {}, "on", false);
    expect(await summarizeBusinessColumn(t.deps, rows)).toEqual({ kind: "problem", problem: "region", calls: 0 });
    expect(t.model.calls).toHaveLength(0);
  });
  it("with nothing in the cloud column: no call and nothing to ask about", async () => {
    const t = make(undefined, {}, null);
    expect(await summarizeBusinessColumn(t.deps, labeled([["NETFLIX.COM", -1299]], () => personal))).toEqual({ kind: "problem", problem: "nothing", calls: 0 });
    expect(t.remote.loads).toBe(0);
  });
  it("with consent and region it makes ONE call, with the model id of Remote Config, the screen's language, and only the rows' text between markers", async () => {
    const t = make({ kind: "sentences", sentences: ["The business spent 45.00 and 90.00.", "Two rows are shown.", "Nothing else is known."] });
    const out = await summarizeBusinessColumn({ ...t.deps, language: "es" }, rows);
    expect(out).toMatchObject({ kind: "summary", sentences: ["The business spent 45.00 and 90.00.", "Two rows are shown.", "Nothing else is known."], leftOut: 0 });
    expect(t.model.calls).toHaveLength(1);
    const call = t.model.calls[0];
    expect(call.modelId).toBe("gemini-test");
    expect(call.instruction).toBe(cloudSummaryInstruction("es"));
    const payload = buildSummaryPayload(rows);
    const lines = call.turn.split("\n");
    const marker = lines[1];
    expect(call.turn).toBe(buildCloudSummaryTurn(summaryText(payload), marker));
    // Nothing from the Stays row (NETFLIX.COM) and nothing but the fixed sentence, the markers and the payload text.
    expect(call.turn).not.toContain("NETFLIX");
    expect(call.turn.split("\n")[0]).toBe(`Describe the business rows between the two marker lines ${marker}.`);
    expect(call.turn.split("\n").slice(2, -1).join("\n")).toBe(summaryText(payload));
  });
  it("a structure that is wrong or a number that is not in the text shows nothing, and there is no automatic retry", async () => {
    const wrong: CloudSummaryScript[] = [
      { kind: "answer", text: JSON.stringify({ sentences: ["a", "b", "c"], extra: "x" }) }, { kind: "sentences", sentences: ["a", "b"] }, { kind: "sentences", sentences: ["a", "b", "c", "d", "e", "f"] },
      { kind: "sentences", sentences: ["a", "", "c"] }, { kind: "answer", text: `Sure! ${JSON.stringify({ sentences: ["a", "b", "c"] })}` },
    ];
    for (const script of wrong) {
      const t = make(script);
      expect(await summarizeBusinessColumn(t.deps, rows), JSON.stringify(script)).toEqual({ kind: "problem", problem: "bad-answer", calls: 1 });
      expect(t.model.calls).toHaveLength(1);
    }
    const t = make({ kind: "sentences", sentences: ["Costs were 7,777.00 in total.", "b.", "c."] });
    expect(await summarizeBusinessColumn(t.deps, rows)).toEqual({ kind: "problem", problem: "mismatch", calls: 1 });
    expect(t.model.calls).toHaveLength(1);
  });
  it("a failed call is a plain problem with no retry; a hang is a time-out; Cancel stops it", async () => {
    const failing = make({ kind: "throw" });
    expect(await summarizeBusinessColumn(failing.deps, rows)).toEqual({ kind: "problem", problem: "error", calls: 1 });
    expect(failing.model.calls).toHaveLength(1);
    const hanging = make({ kind: "hang" });
    let result: unknown = null;
    const p = summarizeBusinessColumn(hanging.deps, rows).then((r) => { result = r; });
    await new Promise((r) => setTimeout(r, 0));
    hanging.clock.advance(SUMMARY_TIMEOUT_MS - 1);
    await new Promise((r) => setTimeout(r, 0));
    expect(result).toBeNull();
    hanging.clock.advance(1);
    await p;
    expect(result).toEqual({ kind: "problem", problem: "timeout", calls: 1 });
    expect(hanging.clock.pending).toBe(0);
    const cancelled = make({ kind: "hang" });
    const token = makeCancelToken();
    const q = summarizeBusinessColumn(cancelled.deps, rows, token);
    await new Promise((r) => setTimeout(r, 0));
    token.cancel();
    expect(await q).toEqual({ kind: "problem", problem: "cancelled", calls: 1 });
    expect(cancelled.model.calls).toHaveLength(1);
  });
});

// Property B11 (and B1 to B4 through the payload)
describe("Property B11: the cloud summary sees only the business column, and nothing private", () => {
  const description = fc.constantFrom(
    "SAFEWAY #1042 SAN JOSE CA", "TARGET #2210", "MYSTERY MERCHANT", "THE HOME DEPOT #0623", "NETFLIX.COM", "VERIZON WIRELESS PAYMENT", "WHOLESALE SUPPLY INVOICE 2002",
    "Zelle payment from Pat Lee fence memo", "MONTHLY RENT STUDIO LEASE PAYMENT", "GENERAL LIABILITY INSURANCE PREMIUM", "KAISER PERMANENTE COPAY",
    "ACME CORP PAYROLL DIRECT DEP", "IRS TREAS 310 TAX REF", "PG&E ELECTRIC HOME", "PAGO SEGURO TIENDA ONLINE",
    "PAYMENT 4000 1234 5678 9010 COFFEE SHOP", "ORDER jane.doe@example.test LUMBER", "CALL (555) 555-0142 PAINT STORE", "acct 55555123 PLUMBING PARTS", "ACH DEBIT BRIGHTLINE SUPPLY CO PPD ID 1234",
  );
  const script = fc.oneof(
    fc.constantFrom("personal", "business", "mixed", "unsure").map((text) => ({ kind: "answer" as const, text })),
    fc.constant({ kind: "throw" as const }),
  );
  const action = fc.oneof(
    fc.record({ kind: fc.constant("decide" as const), label: fc.constantFrom("business" as const, "personal" as const, "mixed" as const), at: fc.nat(20) }),
    fc.record({ kind: fc.constant("move" as const), to: fc.constantFrom("cloud" as const, "stays" as const), scope: fc.constantFrom("merchant" as const, "row" as const), at: fc.nat(20) }),
    fc.record({ kind: fc.constant("confirm" as const) }),
  );
  it("for any rows, labels, rules, planted items, names, business line and owner actions: the payload and the text hold exactly the business rows, three fields, and nothing private; the fake cloud sees nothing without consent, region or a row", async () => {
    await fc.assert(
      fc.asyncProperty(
        fc.array(fc.tuple(description, fc.integer({ min: -99_999, max: 99_999 }).filter((n) => n !== 0)), { minLength: 1, maxLength: 10 }),
        script, fc.array(action, { maxLength: 8 }), fc.option(fc.constantFrom("MyBusinessLineZZ I repair homes."), { nil: null }),
        fc.dictionary(fc.nat(9).map((n) => String(n)), fc.record({ label: fc.constantFrom("business" as const, "personal" as const), at: fc.constant("t") }), { maxKeys: 3 }),
        async (items, s, actions, line, ruleSeeds) => {
          const base = prepareRows(parsed(items as [string, number][]));
          // Rules from the seeds (a rule per some of the merchants), then the router with a fake device model.
          const rules: Record<string, MerchantRule> = {};
          Object.entries(ruleSeeds).forEach(([k, v]) => { const row = base[Number(k) % base.length]; if (row) rules[row.merchantKey] = v as MerchantRule; });
          const out = await classifyRows(base, { model: new FakeTransactionModel("available", s), clock: new ManualClock(), rules, businessLine: line, useModel: true });
          let rows = applyDecisions(base, out.decisions);
          let current: Record<string, MerchantRule> = { ...rules };
          for (const a of actions) {
            if (a.kind === "confirm") { const r = confirmSuggestions(rows, current, NOW); rows = r.rows; current = r.rules; }
            else if (a.kind === "decide") { const r = decideMerchant(rows, rows[a.at % rows.length].merchantKey, a.label, current, NOW); rows = r.rows; current = r.rules; }
            else { const t = rows[a.at % rows.length]; const r = move(rows, { merchantKey: t.merchantKey, rowKey: t.rowKey }, a.to, a.scope, current, NOW); if (r.ok) { rows = r.rows; current = r.rules; } }
          }
          // The oracle of B1, written from the column rule and not from `columnOf`.
          const inCloud = (r: LabeledRow) => (r.label === "business" && !r.suggested && (r.source === "merchant-rule" || r.source === "owner")) || (r.label === "mixed" && r.percent !== undefined);
          const expected = rows.filter(inCloud).map((r) => ({ date: r.date, description: truncateDescription(r.cleaned).replace(/\s+/g, " ").trim(), cents: r.label === "mixed" ? shareCents(r.cents, r.percent!) : r.cents }));
          const payload = buildSummaryPayload(rows);
          const key = (r: { date: string; description: string; cents: number }) => `${r.date}|${r.description}|${r.cents}`;
          expect(payload.rows.map(key).sort()).toEqual(expected.map(key).sort());
          expect(payload.leftOut).toBe(0);
          expect(rows.filter(inCloud).length).toBe(rows.filter((r) => columnOf(r) === "cloud").length);
          expect(buildOutbound(rows)).toHaveLength(payload.rows.length);
          for (const r of payload.rows) expect(Object.keys(r).sort()).toEqual(["cents", "date", "description"]);

          const text = summaryText(payload);
          const everything = JSON.stringify(payload) + text + [...allowedNumbers(payload)].join(" ");
          // B1 and B3: a Stays row (personal, unsure, a mixed bill with no percentage, a suggestion) has no trace in what goes out.
          for (const r of rows.filter((x) => !inCloud(x))) {
            const d = truncateDescription(r.cleaned);
            if (!payload.rows.some((p) => p.description === d)) expect(text.includes(`| ${d} |`), d).toBe(false);
          }
          // B2: no Code_Layer_Item, no run of nine digits, no address, in any description of the text.
          for (const p of payload.rows) {
            expect(p.description).not.toMatch(/\d{9}|@|4000 1234|555-0142|55555123/);
          }
          expect(everything).not.toMatch(/\d{9}/); // amounts are at most 8 digits here, so a longer run would be a leak
          // B4: a person-to-person name or memo is nowhere.
          expect(everything).not.toMatch(/Pat Lee|fence memo|Pat\b/);
          // Never: the business line, a label, Reason, rule, key, percentage, token, or the original amount of a mixed row.
          expect(everything).not.toMatch(/MyBusinessLineZZ|merchant-rule|owner-rule|owner-move|"label"|reason|cbt_|rowKey|merchantKey|percent/i);

          // The fake cloud sees a call only with the owner's yes, a region that allows it and at least one business row.
          for (const consent of ["on", "off", null] as const) for (const region of [true, false]) {
            const storage = new MemoryStorage();
            if (consent) writeSummaryConsent(storage, consent === "on");
            const model = new FakeCloudSummary();
            const remote = new FakeRemote({ regionAllowed: region });
            await summarizeBusinessColumn({ model, remote, storage, clock: new ManualClock(), language: "en" }, rows);
            const shouldCall = consent === "on" && region && payload.rows.length > 0;
            expect(model.calls.length, `${consent} ${region}`).toBe(shouldCall ? 1 : 0);
            expect(remote.loads).toBe(consent === "on" && payload.rows.length > 0 ? 1 : 0);
            if (shouldCall) {
              expect(model.calls[0].turn.split("\n").slice(2, -1).join("\n")).toBe(text);
              expect(model.calls[0].turn).not.toMatch(/MyBusinessLineZZ|Pat Lee/);
            }
          }
        }),
      { numRuns: 120 },
    );
  });
});
