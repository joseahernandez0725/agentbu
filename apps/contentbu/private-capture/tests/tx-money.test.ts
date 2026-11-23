// business-data task 1.1: types and money. Integers only.
import fc from "fast-check";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { formatCents, formatMoney, parseAmountToCents, shareCents } from "../src/transactions/money";
import { CATEGORIES } from "../src/transactions/types";

const cents = (text: string, flip = false) => {
  const r = parseAmountToCents(text, { flip });
  return r.ok ? r.cents : null;
};

describe("parseAmountToCents: 40 amount formats (invented)", () => {
  const good: [string, number][] = [
    ["1234.56", 123456], ["$1,234.56", 123456], ["1.234,56", 123456], ["(12.00)", -1200], ["-12", -1200], ["12-", -1200], ["1,234", 123400],
    ["0.5", 50], ["0,5", 50], ["12", 1200], ["$12", 1200], ["\u20ac 12,50", 1250], ["\u00a31,000.00", 100000], ["1 234,56", 123456], ["-$5.25", -525],
    ["$-5.25", -525], ["+12.30", 1230], ["\u221212.30", -1230], ["12.30-", -1230], ["(1,234.56)", -123456], ["1,234,567.89", 123456789],
    ["1.234.567,89", 123456789], ["0.00", 0], ["-0.00", 0], [".50", 50], ["100", 10000], ["1,00", 100], ["999999999.99", 99999999999], ["12.5", 1250],
    ["  7.07  ", 707], ["12.345.678", 1234567800], ["(0.99)", -99],
  ];
  it.each(good)("reads %s as %i cents", (text, expected) => {
    expect(cents(text)).toBe(expected);
  });
  const bad = ["", "   ", "abc", "12abc", "1,2,3", "1.234,5678", "--5", "1000000000", "1,23,456", "$", "()", "1e5", "5.", "1,234.5.6", "12,34.56,78", "NaN"];
  it.each(bad)("refuses %j", (text) => {
    expect(cents(text)).toBeNull();
  });
  it("flips the sign on request, and a zero stays zero (never -0)", () => {
    expect(cents("12.00", true)).toBe(-1200);
    expect(cents("(12.00)", true)).toBe(1200);
    expect(Object.is(cents("0.00", true), 0)).toBe(true);
    expect(Object.is(cents("-0.00"), 0)).toBe(true);
  });
  it("flags a single separator with three digits as ambiguous, and nothing else", () => {
    expect(parseAmountToCents("1,234")).toMatchObject({ ok: true, cents: 123400, ambiguous: true });
    expect(parseAmountToCents("1.234")).toMatchObject({ ok: true, cents: 123400, ambiguous: true });
    expect(parseAmountToCents("1,234,567")).toMatchObject({ ambiguous: false });
    expect(parseAmountToCents("1,234.50")).toMatchObject({ ambiguous: false });
  });
});

describe("formatCents and formatMoney", () => {
  it("round trip: parse(format(x)) is x for any safe amount", () => {
    fc.assert(
      fc.property(fc.integer({ min: -99_999_999_999, max: 99_999_999_999 }), (c) => {
        expect(cents(formatCents(c))).toBe(c);
        expect(cents(formatMoney(c))).toBe(c);
      }),
      { numRuns: 200 },
    );
  });
  it("writes two places and a sign", () => {
    expect(formatCents(5)).toBe("0.05");
    expect(formatCents(-5)).toBe("-0.05");
    expect(formatCents(123456)).toBe("1234.56");
    expect(formatCents(0)).toBe("0.00");
    expect(formatMoney(-123456789)).toBe("-1,234,567.89");
    expect(formatMoney(100)).toBe("1.00");
    expect(formatMoney(100000)).toBe("1,000.00");
  });
});

describe("shareCents: round half away from zero, integers only", () => {
  it("examples", () => {
    expect(shareCents(10000, 60)).toBe(6000);
    expect(shareCents(-10000, 60)).toBe(-6000);
    expect(shareCents(1, 50)).toBe(1); // 0.5 rounds away from zero
    expect(shareCents(-1, 50)).toBe(-1);
    expect(shareCents(3, 50)).toBe(2); // 1.5 rounds to 2
    expect(shareCents(1, 49)).toBe(0);
    expect(shareCents(999, 33)).toBe(330);
    expect(shareCents(0, 70)).toBe(0);
    expect(Object.is(shareCents(0, 70), 0)).toBe(true);
  });
  it("refuses a percentage that is not a whole number from 1 to 99", () => {
    for (const p of [0, 100, -5, 1.5, NaN, 1000]) expect(() => shareCents(100, p)).toThrow(RangeError);
  });
  it("has the sign of the original, is at most the original, is an integer and grows with the percent", () => {
    fc.assert(
      fc.property(fc.integer({ min: -99_999_999_999, max: 99_999_999_999 }), fc.integer({ min: 1, max: 98 }), (c, p) => {
        const s = shareCents(c, p);
        expect(Number.isInteger(s)).toBe(true);
        expect(Math.abs(s)).toBeLessThanOrEqual(Math.abs(c));
        expect(s === 0 || Math.sign(s) === Math.sign(c)).toBe(true);
        expect(Math.abs(shareCents(c, p + 1))).toBeGreaterThanOrEqual(Math.abs(s));
      }),
      { numRuns: 200 },
    );
  });
});

describe("no floating point in money.ts", () => {
  it("never uses a float parser, the Number constructor or a fixed-decimals method", () => {
    const src = readFileSync(resolve(__dirname, "../src/transactions/money.ts"), "utf8");
    expect(src).not.toMatch(/parseFloat|Number\(|toFixed|parseInt/);
  });
});

describe("types", () => {
  it("the category list is the one of Question 14 and holds no industry word", () => {
    expect([...CATEGORIES]).toEqual(["materials", "vehicle", "insurance", "software", "payroll", "rent", "marketing", "taxes", "fees", "income", "other"]);
    expect(CATEGORIES.join(" ")).not.toMatch(/construction|CSLB|contractor/i);
  });
});
