// business-data tasks 2.1 and 2.3: the Code_Layer, and Property B2 (the pure part): code-layer items never leave a description.
// Feature: business-data, Property B2
import fc from "fast-check";
import { readdirSync, readFileSync } from "node:fs";
import { basename, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { clean, MARKER, MAX_DESCRIPTION_CHARS } from "../src/transactions/codeLayer";
import type { Raw } from "../src/transactions/types";
import shared from "./shared/code-layer-examples.json";

const raw = (s: string) => s as Raw;
const out = (s: string) => clean(raw(s)).cleaned as string;

interface Example { input: string; expected: string; kind: string; value: string }
const examples = shared.remove as Example[];

describe("the shared examples (invented): 60 to remove, 20 to keep", () => {
  it("has the sizes the task asks for and says every value is invented", () => {
    expect(examples).toHaveLength(60);
    expect(shared.keep).toHaveLength(20);
    expect(shared._note).toMatch(/INVENTED/);
  });
  it("lists every number-shaped value as invented (a fixture that is not in the list fails)", () => {
    const invented = new Set(shared.invented as string[]);
    for (const e of examples) {
      expect(invented.has(e.value), e.value).toBe(true);
      // Every run of nine or more digits in an input belongs to a listed value.
      for (const run of e.input.match(/\+?\d(?:[ .-]?\d)*/g) ?? []) {
        if (run.replace(/\D/g, "").length >= 9) expect([...invented].some((v) => v.includes(run.trim()) || run.includes(v)), run).toBe(true);
      }
    }
    for (const k of shared.keep as string[]) for (const run of k.match(/\d(?:[ .-]?\d)*/g) ?? []) expect(run.replace(/\D/g, "").length).toBeLessThan(9);
  });
  it.each(examples.map((e) => [e.kind, e.input, e.expected] as const))("removes (%s): %s", (_kind, input, expected) => {
    expect(out(input)).toBe(expected);
  });
  it.each((shared.keep as string[]).map((s) => [s] as const))("leaves a safe description unchanged: %s", (input) => {
    const r = clean(raw(input));
    expect(r.cleaned).toBe(input);
    expect(r.removed.total).toBe(0);
  });
  it("counts what it removed by type, never the values", () => {
    for (const e of examples.filter((x) => x.kind !== "combo")) {
      const r = clean(raw(e.input));
      expect(r.removed.total, e.input).toBe(1);
      const type = e.kind === "number" || e.kind === "card" || e.kind === "phone" || e.kind === "email" || e.kind === "account" ? e.kind : "number";
      // A ten-digit phone with no brackets is a run of nine or more digits, so it is counted as a number: either count is right.
      if (type === "phone") expect(r.removed.phone + r.removed.number, e.input).toBe(1);
      else expect(r.removed[type], e.input).toBe(1);
      expect(JSON.stringify(r.removed)).not.toContain(e.value);
    }
    const combo = clean(raw("PAYMENT 4000 1234 5678 9010 AND jane.doe@example.test"));
    expect(combo.removed).toMatchObject({ card: 1, email: 1, total: 2 });
  });
});

describe("the Code_Layer rules", () => {
  it("removes a run of nine or more digits, even a reference code, with or without separators", () => {
    expect(out("REF 123456789")).toBe(`REF ${MARKER}`);
    expect(out("REF 123-45-6789 PAID")).toBe(`REF ${MARKER} PAID`);
    expect(out("REF 12345678")).toBe("REF 12345678");
  });
  it("removes full-width digits, which would otherwise hide a number", () => {
    expect(out("REF \uff11\uff12\uff13\uff14\uff15\uff16\uff17\uff18\uff19\uff10")).toBe(`REF ${MARKER}`);
  });
  it("keeps store numbers, check numbers and dates", () => {
    expect(out("STORE 0623 CHECK 1042 ON 2026-11-05")).toBe("STORE 0623 CHECK 1042 ON 2026-11-05");
  });
  it("collapses whitespace and trims", () => {
    expect(out("  A    B \t C  ")).toBe("A B C");
  });
  it("cuts very long text, so the patterns stay linear", () => {
    const long = "x".repeat(MAX_DESCRIPTION_CHARS * 5);
    expect(out(long).length).toBe(MAX_DESCRIPTION_CHARS);
  });
});

describe("items that touch each other are all removed in one call (review finding, 22 Nov)", () => {
  // Found by fast-check (seed -1400498837, path "273:7:6:15"): one pass left the second account number in the output.
  const cases: [string, string, Partial<Record<"email" | "card" | "number" | "phone" | "account", number>>][] = [
    ["acct 55555acct 55555", "[removed] [removed]", { account: 2 }],
    ["jane.doe@example.testops@shop.example.test", "[removed] [removed]", { email: 2 }],
    ["PAY a@b.example.test,c@d.example.test DONE", "PAY [removed] [removed] DONE", { email: 2 }],
    ["ACCT4000 1234 5678 9010", "ACCT [removed]", { card: 1 }],
    ["4000 1234 5678 9010acct 4821", "[removed] [removed]", { card: 1, account: 1 }],
    // A phone glued to more digits is one run of 14 digits: it goes, counted by its length (13 to 19 digits count as a card).
    ["CALL (555) 555-01421234", "CALL [removed]", { card: 1 }],
    ["CALL 1234(555) 555-0142", "CALL [removed]", { card: 1 }],
    ["CALL (555) 555-0142 1", "CALL [removed]", { number: 1 }],
    ["ACCT55555 ROUTING9999", "[removed] [removed]", { account: 2 }],
  ];
  it.each(cases)("%j", (input, expected, counts) => {
    const r = clean(input as Raw);
    expect(r.cleaned).toBe(expected);
    expect(r.removed).toMatchObject(counts);
    expect(r.removed.total).toBe(Object.values(counts).reduce((a, b) => a + b, 0));
    // No account number, card, phone, `@` or nine-digit run survives the first call, and a second call changes nothing.
    expect(r.cleaned).not.toMatch(/\d/);
    expect(r.cleaned).not.toContain("@");
    expect(clean(r.cleaned as unknown as Raw)).toEqual({ cleaned: r.cleaned, removed: { email: 0, card: 0, number: 0, phone: 0, account: 0, total: 0 } });
  });
  it("a long chain of glued account tokens is removed in one call, and counted once each", () => {
    const chain = Array.from({ length: 40 }, () => "acct 55555").join("");
    const r = clean(chain as Raw);
    expect(r.cleaned).not.toMatch(/\d/);
    expect(r.removed.account).toBe(40);
  });
  it("a word that only contains a label is not an account label", () => {
    expect(clean("ACCOUNTANT 1234 FEES" as Raw).cleaned).toBe("ACCOUNTANT 1234 FEES");
    expect(clean("TACCT 1234" as Raw).cleaned).toBe("TACCT 1234");
  });
});

describe("pure, total, idempotent", () => {
  it("never throws and is idempotent for any string (fast-check)", () => {
    fc.assert(
      fc.property(fc.string({ maxLength: 300 }), (s) => {
        const once = out(s);
        expect(out(once)).toBe(once);
        expect(clean(raw(s)).removed.total).toBeGreaterThanOrEqual(0);
      }),
      { numRuns: Number(process.env.TX_CODE_LAYER_RUNS ?? 300) },
    );
  });
  it("is idempotent and total for strings built from the pieces that matter (digits, separators, @, labels, brackets)", () => {
    const piece = fc.constantFrom("1", "2", "9", "0", " ", "-", ".", "+", "(", ")", "@", "a", "acct ", "[removed]", "x@y", "1234 ", "55555");
    fc.assert(
      fc.property(fc.array(piece, { maxLength: 40 }), (parts) => {
        const s = parts.join("");
        const once = out(s);
        expect(out(once)).toBe(once);
        // The leak the review found: after ONE call no item is left (an account token, a run of nine digits, an address with `@`).
        expect(once).not.toMatch(/(?<![a-z])acct(?![a-z])[\s#:.-]*\d{4,}/i);
        // Oracle written from Requirement 4.3, not from the code: digit groups joined by at most three separators count as one run.
        const runs = once.split(/[^\d .()+-]|[ .()+-]{4,}/).map((piece) => piece.replace(/\D/g, ""));
        expect(runs.some((run) => run.length >= 9), once).toBe(false);
        expect(once).not.toMatch(/[^\s@]*@[^\s@]+/);
      }),
      { numRuns: Number(process.env.TX_CODE_LAYER_RUNS ?? 400) },
    );
  });
  it("gives the same result on every call", () => {
    expect(out("CARD 4000 1234 5678 9010")).toBe(out("CARD 4000 1234 5678 9010"));
  });
});

describe("Property B2 (pure part): planted items never survive, in any position", () => {
  const invented = shared.invented as string[];
  const word = fc.stringMatching(/^[a-z]{2,8}$/);
  it("for any description with planted Code_Layer_Items, the cleaned text holds none of them, no run of nine digits and no @", () => {
    fc.assert(
      fc.property(fc.array(word, { minLength: 0, maxLength: 4 }), fc.array(word, { minLength: 0, maxLength: 4 }), fc.constantFrom(...invented), fc.constantFrom(" ", " - ", ": "), (before, after, planted, glue) => {
        const text = `${before.join(" ")}${before.length ? glue : ""}${planted}${after.length ? glue : ""}${after.join(" ")}`;
        const cleaned = out(text);
        expect(cleaned.includes(planted), `${planted} in ${cleaned}`).toBe(false);
        expect(cleaned).not.toMatch(/\d(?:[ .-]?\d){8,}/);
        expect(cleaned).not.toContain("@");
        expect(cleaned).toContain(MARKER);
      }),
      { numRuns: 300 },
    );
  });
  it("two planted items in one description are both gone", () => {
    fc.assert(
      fc.property(fc.constantFrom(...invented), fc.constantFrom(...invented), (a, b) => {
        const cleaned = out(`PAY ${a} THEN ${b} DONE`);
        expect(cleaned.includes(a) && a.length > 8).toBe(false);
        expect(cleaned.includes(b) && b.length > 8).toBe(false);
        expect(cleaned).not.toContain("@");
      }),
      { numRuns: 200 },
    );
  });
});

describe("raw descriptions stay out of the pipeline", () => {
  const dir = resolve(__dirname, "../src/transactions");
  const files: string[] = [];
  const walk = (d: string) => {
    for (const e of readdirSync(d, { withFileTypes: true })) {
      if (e.isDirectory()) walk(resolve(d, e.name));
      else if (e.name.endsWith(".ts")) files.push(resolve(d, e.name));
    }
  };
  walk(dir);
  walk(resolve(__dirname, "../page"));
  it("only the type file, the intake and the Code_Layer name the `Raw` type", () => {
    const naming = files.filter((f) => /\bRaw\b/.test(readFileSync(f, "utf8"))).map((f) => basename(f));
    expect(naming.sort()).toEqual(["codeLayer.ts", "intake.ts", "types.ts"]);
  });
  it("no later step takes a raw description: a plain string does not compile where a `Cleaned` is asked (checked by tsc)", async () => {
    const { merchantKey } = await import("../src/transactions/merchantKey");
    // @ts-expect-error a plain string is not a Cleaned description
    expect(typeof merchantKey("NOT CLEANED", "out")).toBe("string");
  });
});
