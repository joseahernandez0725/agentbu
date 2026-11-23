// business-data tasks 2.2, 2.4 and 2.5: the Third_Party_Rule, the Merchant_Key and the Row_Key. All descriptions are invented.
// Feature: business-data, Property B4 (the pure part)
import fc from "fast-check";
import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import { clean, CUSTOMER_PAYMENT, PAYMENT_TO_A_PERSON } from "../src/transactions/codeLayer";
import { merchantKey } from "../src/transactions/merchantKey";
import { prepareRows } from "../src/transactions/rows";
import { assignRowKeys, ordinals, rowKey, sha256Hex } from "../src/transactions/rowKey";
import { applyThirdParty, isPersonToPerson } from "../src/transactions/thirdParty";
import type { Cleaned, Direction, ParsedRow, Raw } from "../src/transactions/types";
import vectors from "./shared/row-key-vectors.json";

const c = (s: string) => clean(s as Raw).cleaned;
const withoutRowKey = <T extends { rowKey: string }>(row: T): Omit<T, "rowKey"> => { const { rowKey: _rowKey, ...rest } = row; return rest; };
const key = (s: string, d: Direction = "out") => merchantKey(c(s), d);

describe("the Third_Party_Rule", () => {
  const person: string[] = [
    "Zelle payment from John Smith kitchen deposit", "ZELLE FROM MARIA GARCIA", "Zelle to Pat Lee rent", "Venmo payment from Sam", "VENMO CASHOUT", "Venmo - Alex Rivera - dinner",
    "CASH APP*JANE DOE", "Cash App payment from Lee", "CASHAPP*TOM", "PAYPAL INST XFER FRIENDS AND FAMILY", "PayPal friends and family from Ana", "PAYPAL *JOE P2P",
    "Pago a Zelle Luis Perez", "Pago de Venmo Rosa Ortiz", "Envío a Zelle Carlos", "Envio de Venmo Elena", "zelle", "ZELLE ACME LLC", "Zelle from ACME LLC invoice 12",
    "ZELLE PAYMENT FROM JOSE", "Zelle transfer to roommate", "VENMO PAYMENT 1234 MEMO PIZZA", "APPLE CASH SENT TO KIM", "Apple Cash from Dad", "zelle payment to rosa lopez",
    "Zelle Payment To Mike Jones For Fence Repair", "Venmo from Chris (fence)", "CASH APP PAYMENT TO LUCIA", "Pago Zelle de Ana", "paypal instant transfer family",
  ];
  const merchants: string[] = [
    "PAYPAL *ETSY SHOP", "PAYPAL *UBER", "ZELLERS HARDWARE", "THE HOME DEPOT #0623", "SQ *COFFEE SHOP", "Transferencia de Juan Perez", "TRANSFER FROM SAVINGS", "WIRE TRANSFER IN",
    "INVOICE 4471 PAID", "DEPOSIT FROM CLIENT", "NETFLIX.COM", "Pago de luz", "VENMOS PIZZA", "CASHEW BAKERY", "APPLEBEES", "PAYPAL TRANSFER", "ACME PAYROLL", "ZELLEMAN LLC", "CAPP LUMBER", "Envío de paquete",
  ];
  it("recognizes 30 person-to-person descriptions in several spellings, English and Spanish", () => {
    expect(person).toHaveLength(30);
    for (const d of person) expect(isPersonToPerson(c(d)), d).toBe(true);
  });
  it("leaves 20 other descriptions alone (a supplier named like a person is not matched)", () => {
    expect(merchants).toHaveLength(20);
    for (const d of merchants) expect(isPersonToPerson(c(d)), d).toBe(false);
  });
  it("replaces the whole description: customer payment for money in, payment to a person for money out", () => {
    for (const d of person) {
      expect(applyThirdParty(c(d), "in")).toBe(CUSTOMER_PAYMENT);
      expect(applyThirdParty(c(d), "out")).toBe(PAYMENT_TO_A_PERSON);
    }
    expect(applyThirdParty(c("NETFLIX.COM"), "out")).toBeNull();
  });
  it("Property B4 (pure part): for any name and memo, in any case, the result is exactly the generic text and holds neither", () => {
    const name = fc.stringMatching(/^[A-Za-z]{3,10}$/);
    const memo = fc.stringMatching(/^[a-z ]{0,20}$/);
    const lead = fc.constantFrom("Zelle payment from", "ZELLE TO", "venmo", "Cash App payment to", "PayPal friends and family from", "Pago a Zelle", "Apple Cash from");
    fc.assert(
      fc.property(lead, name, memo, fc.constantFrom<Direction>("in", "out"), fc.constantFrom((s: string) => s, (s: string) => s.toUpperCase(), (s: string) => s.toLowerCase()), (l, n, m, direction, casing) => {
        const description = casing(`${l} ${n} ${m}`);
        const cleaned = clean(description as Raw).cleaned;
        const result = applyThirdParty(cleaned, direction)!;
        expect(result).toBe(direction === "in" ? "customer payment" : "payment to a person");
        const cents = direction === "in" ? 5000 : -5000;
        const rows = prepareRows([{ rowNumber: 2, date: "2026-01-05", cents, raw: description as Raw }]);
        expect(rows[0].cleaned).toBe(result);
        expect(rows[0].thirdParty).toBe(true);
        expect(rows[0].merchantKey).toBe(`${result}|${direction}`);
        // The oracle is exact, not a text search: the row is the same as the row of another name and memo (except its Row_Key, which
        // is the hash of the bank row), so nothing of the name or the memo is in it. A search for the name would also find it in the
        // generic text ("ust" in "customer", "aym" in "payment") and in the row's own field names ("card", "date"), which is not a leak.
        const other = prepareRows([{ rowNumber: 2, date: "2026-01-05", cents, raw: casing(`${l} Jo`) as Raw }]);
        expect(withoutRowKey(rows[0])).toEqual(withoutRowKey(other[0]));
        expect(rows[0].rowKey).toMatch(/^[0-9a-f]{64}$/);
      }),
      { numRuns: 200 },
    );
  });
  it("B4, found cases (22 Nov): a name that is part of the generic text or of a field name of the row is not a leak", () => {
    // Found with numRuns 5000: names "AYm", "meN" and "USt" are inside "payment" and "customer"; "card", "date" and "out" are field names or values.
    for (const [n, direction] of [["AYm", "in"], ["meN", "in"], ["USt", "in"], ["tom", "in"], ["card", "out"], ["date", "in"], ["out", "out"], ["total", "in"]] as const) {
      const raw = `Zelle payment from ${n}` as Raw;
      const cents = direction === "in" ? 5000 : -5000;
      const row = prepareRows([{ rowNumber: 2, date: "2026-01-05", cents, raw }])[0];
      const other = prepareRows([{ rowNumber: 2, date: "2026-01-05", cents, raw: "Zelle payment from Jo" as Raw }])[0];
      expect(row.cleaned, n).toBe(direction === "in" ? "customer payment" : "payment to a person");
      expect(withoutRowKey(row), n).toEqual(withoutRowKey(other));
    }
  });
});

describe("the Merchant_Key", () => {
  describe("the same merchant gives the same key: 40 pairs", () => {
    const names = ["the home depot", "ace hardware", "coffee shop", "wholesale plumbing supply", "color works paint store", "safeway", "bright smile dental supply", "main street lumber"];
    const variants: ((n: string) => string)[] = [
      (n) => `${n.toUpperCase()} #0623 SAN JOSE CA`, (n) => `${n}, san jose, ca`, (n) => `${n} 11/05`, (n) => `SQ *${n}`, (n) => `${n}   #12`,
    ];
    const pairs = names.flatMap((n) => variants.map((v) => [n, v(n)] as const));
    it("has 40 pairs", () => expect(pairs).toHaveLength(40));
    it.each(pairs)("%s = %s", (a, b) => {
      expect(key(a)).toBe(key(b));
    });
  });
  describe("different merchants give different keys: 15 pairs", () => {
    const pairs: [string, string][] = [
      ["home depot", "home depo"], ["home depot", "home dep"], ["ace hardware", "ace hardware supply"], ["coffee shop", "coffee house"], ["safeway", "safeway gas"],
      ["the home depot", "home depot"], ["lumber supply", "lumber yard"], ["paint store", "paint stores"], ["wholesale plumbing supply", "wholesale electric supply"],
      ["dental supply", "dental supplies"], ["shell oil", "shell"], ["amzn mktp us", "amazon"], ["netflix", "netflix.com"], ["acme payroll", "acme payroll services"], ["bright smile", "bright smile dental"],
    ];
    it.each(pairs)("%s is not %s", (a, b) => {
      expect(key(a)).not.toBe(key(b));
    });
    it("the direction is part of the key", () => {
      expect(key("shell oil", "in")).not.toBe(key("shell oil", "out"));
      expect(key("shell oil", "in")).toBe("shell oil|in");
    });
  });

  describe("reviewer error 1: the city and state tail does not eat merchant words", () => {
    it.each(["home depot", "the home depot", "ace hardware", "the home depot san jose ca", "coffee co", "shell oil co", "lumber supply in", "true value hardware or", "main street pharmacy me",
      "city plumbing supply pa", "good coffee co", "ace hardware hi", "paint ma", "lumber ok", "bakery de", "tool rental id", "garden center oh"])("keeps every word of %j", (name) => {
      expect(key(name)).toBe(`${name.toLowerCase()}|out`);
    });
    it.each([
      ["the home depot #0623 san jose ca", "the home depot"],
      ["ace hardware #12 oakland ca", "ace hardware"],
      ["home depot, san jose, ca", "home depot"],
      ["home depot, san jose ca", "home depot"],
      ["home depot 0623 palo alto ca", "home depot"],
      ["home depot #0623 san luis obispo ca", "home depot"],
      ["coffee co #77 denver co", "coffee co"],
      ["lumber supply 4412 portland or", "lumber supply"],
      ["HOME DEPOT #0623 SAN JOSE CA", "home depot"],
    ])("drops the tail only behind a comma or a store number: %s", (input, expected) => {
      expect(key(input)).toBe(`${expected}|out`);
    });
    it("never drops a state code that is not on the list", () => {
      expect(key("home depot #0623 san jose zz")).toBe("home depot san jose zz|out");
      expect(key("home depot, san jose, zz")).toBe("home depot, san jose, zz|out");
    });
    it("Property: for a merchant name with no comma and no digit, the key is the lower-case name (words like depot, hardware, co, in, or, supply, lumber included)", () => {
      const words = ["home", "depot", "ace", "hardware", "co", "in", "or", "supply", "lumber", "coffee", "shop", "me", "pa", "hi", "oh", "paint", "store", "the", "main", "street"];
      fc.assert(
        fc.property(fc.array(fc.constantFrom(...words), { minLength: 1, maxLength: 5 }), fc.constantFrom<Direction>("in", "out"), (ws, direction) => {
          expect(merchantKey(c(ws.join(" ")), direction)).toBe(`${ws.join(" ")}|${direction}`);
        }),
        { numRuns: 300 },
      );
    });
    it("Property: the same name with a store number, a city and a state appended gives the same key", () => {
      const words = ["home", "depot", "ace", "hardware", "co", "supply", "lumber", "coffee", "shop", "paint", "store", "pharmacy"];
      const cities = ["san jose", "oakland", "palo alto", "denver", "portland"];
      const states = ["ca", "co", "or", "tx", "ny", "wa"];
      fc.assert(
        fc.property(fc.array(fc.constantFrom(...words), { minLength: 1, maxLength: 4 }), fc.integer({ min: 1, max: 99999 }), fc.constantFrom(...cities), fc.constantFrom(...states), (ws, n, city, st) => {
          const name = ws.join(" ");
          expect(key(`${name} #${n} ${city} ${st}`)).toBe(key(name));
          expect(key(`${name}, ${city}, ${st}`)).toBe(key(name));
        }),
        { numRuns: 300 },
      );
    });
  });

  describe("lesson 3: bank transfers (ACH and similar) give the key from the company name", () => {
    const ach = (company: string, id = "1234567", date = "1105", entry = "PAYMENT", sec = "PPD") =>
      `ORIG CO NAME:${company} ORIG ID:${id} DESC DATE:${date} CO ENTRY DESCR:${entry} SEC:${sec}`;
    const companies = ["ACME PAYROLL SVCS", "RIVERSIDE LUMBER CO", "BRIGHT SMILE DENTAL LAB", "CITY WATER AND POWER", "NORTHSIDE INSURANCE GROUP"];
    it("five invented ACH rows of five different companies give five different keys, each the company name", () => {
      const keys = companies.map((co) => key(ach(co)));
      expect(new Set(keys).size).toBe(5);
      expect(keys).toEqual(companies.map((co) => `${co.toLowerCase()}|out`));
    });
    it("the same company with other identifiers, dates and entry descriptions is one key", () => {
      const keys = [ach(companies[0]), ach(companies[0], "9990001", "0307", "PAYROLL", "CCD"), ach(companies[0], "77", "1231", "FEES", "WEB")].map((d) => key(d));
      expect(new Set(keys).size).toBe(1);
    });
    it("no format word or identifier is in a key", () => {
      for (const co of companies) {
        const k = key(ach(co, "5551234"));
        expect(k).not.toMatch(/orig|desc|entry|sec|ppd|payment|5551234|1105/);
      }
    });
    describe("the common unlabeled format: ACH DEBIT / ACH CREDIT / ACH PMT, company, PPD ID / CCD ID / WEB ID and a number", () => {
      const rows: [string, string][] = [
        ["ACH DEBIT BRIGHTLINE SUPPLY CO PPD ID 1234", "brightline supply co|out"],
        ["ACH CREDIT NORTHWIND PRINTING LLC CCD ID 98765", "northwind printing llc|out"],
        ["ACH PMT CEDAR RIDGE LANDSCAPING WEB ID 4412", "cedar ridge landscaping|out"],
        ["ACH DEBIT HARBOR LIGHT BAKERY PPD ID: 1234567890", "harbor light bakery|out"],
        ["ACH CREDIT SUNSET TILE AND STONE CTX ID 77", "sunset tile and stone|out"],
      ];
      it("the key is the company name for five invented companies, and they are five different keys", () => {
        expect(rows.map(([d]) => key(d))).toEqual(rows.map(([, k]) => k));
        expect(new Set(rows.map(([d]) => key(d))).size).toBe(5);
      });
      it("the same company with another ID, another transfer word or another class is one key", () => {
        const same = ["ACH DEBIT BRIGHTLINE SUPPLY CO PPD ID 1234", "ACH PMT BRIGHTLINE SUPPLY CO CCD ID 99", "ACH CREDIT BRIGHTLINE SUPPLY CO WEB ID 5", "ACH DEBIT BRIGHTLINE SUPPLY CO PPD ID 1234567890123", "ACH DEBIT BRIGHTLINE SUPPLY CO PPD ID"];
        expect(new Set(same.map((d) => key(d))).size).toBe(1);
        expect(key(same[0])).toBe("brightline supply co|out");
      });
      it("never merges by similarity: a longer, a shorter or a similar company name is its own key", () => {
        const names = ["ACH DEBIT BRIGHTLINE SUPPLY CO PPD ID 1", "ACH DEBIT BRIGHTLINE SUPPLY PPD ID 1", "ACH DEBIT BRIGHTLINE SUPPLIES CO PPD ID 1", "ACH DEBIT BRIGHT LINE SUPPLY CO PPD ID 1"];
        expect(new Set(names.map((d) => key(d))).size).toBe(4);
      });
      it("does not strip words of an ordinary description: a name with web or ach inside is left alone", () => {
        expect(key("WEB DESIGN STUDIO #12")).toBe("web design studio|out");
        expect(key("MACH AUTO PARTS")).toBe("mach auto parts|out");
        expect(key("ACHESON HARDWARE")).toBe("acheson hardware|out");
        expect(key("COOP ID CARDS PRINTING")).toBe("coop id cards printing|out");
      });
      it("a labeled transfer (ORIG CO NAME) is unchanged", () => {
        expect(key("ORIG CO NAME:BRIGHTLINE SUPPLY CO ORIG ID:1234 DESC DATE:1105 SEC:PPD")).toBe("brightline supply co|out");
      });
    });
    it("works with the company field in another place, other label spellings and money in", () => {
      expect(key("CO ENTRY DESCR:PAYROLL SEC:PPD CO NAME:ACME PAYROLL SVCS TRACE#:12345", "in")).toBe("acme payroll svcs|in");
      expect(key("ACH CREDIT ORIG CO NAME:RIVERSIDE LUMBER CO ORIG ID:1234 DESC DATE:", "in")).toBe("riverside lumber co|in");
      expect(key("Nombre de la empresa:ACME NOMINA ID de origen:1234 Fecha:1105 Descripción:PAGO")).toBe("acme nomina|out");
    });
    it("without a company name, the words before the first label are the key, and different leftovers differ", () => {
      const a = key("ACH DEBIT ORIG ID:123 DESC DATE:1105");
      const b = key("ACH CREDIT ORIG ID:123 DESC DATE:1105");
      expect(a).toBe("ach debit|out");
      expect(a).not.toBe(b);
      expect(key("ORIG ID:123 DESC DATE:1105")).toBe("unknown|out");
    });
    it("a single label is not a transfer: the description is treated as an ordinary one", () => {
      expect(key("SEC: NOTES ON LUMBER")).toBe("sec: notes on lumber|out");
    });
    it("a person-to-person transfer never reaches this step: it is already the generic text", () => {
      const rows = prepareRows([{ rowNumber: 2, date: "2026-01-05", cents: 5000, raw: "ORIG CO NAME:ZELLE JOHN SMITH ORIG ID:1" as Raw }]);
      expect(rows[0].merchantKey).toBe("customer payment|in");
    });
  });

  describe("lesson 4: never merge merchants that share no word", () => {
    const vocabA = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot"];
    const vocabB = ["golf", "hotel", "india", "juliet", "kilo", "lima"];
    it("Property: two descriptions with disjoint words never share a key (any direction pair)", () => {
      fc.assert(
        fc.property(
          fc.array(fc.constantFrom(...vocabA), { minLength: 1, maxLength: 4 }), fc.array(fc.constantFrom(...vocabB), { minLength: 1, maxLength: 4 }),
          fc.constantFrom("", " #0623", ", san jose, ca", " 11/05"), fc.constantFrom("", " #7", " 12/31"), fc.constantFrom<Direction>("in", "out"),
          (a, b, tailA, tailB, direction) => {
            expect(key(a.join(" ") + tailA, direction)).not.toBe(key(b.join(" ") + tailB, direction));
          },
        ),
        { numRuns: 300 },
      );
    });
    it("a truncated or garbled name stays a separate key", () => {
      const keys = ["home depot", "home depo", "home dep", "home de", "hme depot", "home  depot x"].map((n) => key(n));
      expect(new Set(keys).size).toBe(6);
    });
    it("the key is a pure function of one description: order and repetition change nothing", () => {
      const inputs = ["the home depot #0623 san jose ca", "ace hardware", "home depo", "coffee shop 11/05"];
      const first = inputs.map((d) => key(d));
      const again = [...inputs].reverse().map((d) => key(d)).reverse();
      expect(again).toEqual(first);
      expect(inputs.map((d) => key(d))).toEqual(first);
    });
    it("the source holds no similarity code", async () => {
      const { readFileSync } = await import("node:fs"); const { resolve } = await import("node:path");
      const src = readFileSync(resolve(__dirname, "../src/transactions/merchantKey.ts"), "utf8");
      expect(src).not.toMatch(/levenshtein|editDistance|startsWith\(other|similar\(|jaccard|fuzzy/i);
    });
  });

  describe("the rest of the rules", () => {
    it("drops processor prefixes, reference codes after an asterisk, dates and the removed marker", () => {
      expect(key("SQ *COFFEE SHOP")).toBe("coffee shop|out");
      expect(key("TST* TACO PLACE")).toBe("taco place|out");
      expect(key("PAYPAL *ETSY")).toBe("etsy|out");
      expect(key("AMZN MKTP US*2K4D1")).toBe("amzn mktp us|out");
      expect(key("COFFEE SHOP 11/05")).toBe("coffee shop|out");
      expect(key("COFFEE SHOP 2026-11-05")).toBe("coffee shop|out");
      expect(key("PAYMENT [removed] SHOP")).toBe("payment shop|out");
    });
    it("an empty key becomes unknown, and the key never holds a Code_Layer_Item or a run of nine digits", () => {
      expect(key("   ")).toBe("unknown|out");
      expect(key("#123 456", "in")).toBe("unknown|in");
      fc.assert(
        fc.property(fc.string({ maxLength: 80 }), (s) => {
          const k = merchantKey(c(s), "out");
          expect(k).not.toMatch(/\d(?:[ .-]?\d){8,}/);
          expect(k.slice(0, -4)).not.toMatch(/[^\s@]+@[^\s@]+/);
          expect(k.endsWith("|out")).toBe(true);
        }),
        { numRuns: 300 },
      );
    });
    it("is total: any string gives a key and never throws", () => {
      fc.assert(fc.property(fc.string({ maxLength: 300 }), (s) => typeof merchantKey(c(s), "in") === "string"), { numRuns: 300 });
    });
  });
});

describe("the Row_Key (reviewer error 2)", () => {
  it("sha256Hex matches known vectors and Node's own implementation", () => {
    expect(sha256Hex("abc")).toBe("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    expect(sha256Hex("")).toBe("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    fc.assert(
      fc.property(fc.string({ maxLength: 200 }), (s) => {
        expect(sha256Hex(s)).toBe(createHash("sha256").update(s, "utf8").digest("hex"));
      }),
      { numRuns: 200 },
    );
    expect(sha256Hex("x".repeat(1000))).toBe(createHash("sha256").update("x".repeat(1000)).digest("hex"));
  });
  it("matches the shared vectors made with Python's hashlib (the base checks the same file)", () => {
    expect(vectors.vectors).toHaveLength(12);
    for (const v of vectors.vectors) {
      expect(rowKey({ date: v.date, direction: v.direction as Direction, originalCents: v.originalCents, cleaned: v.cleaned, ordinal: v.ordinal }), v.cleaned).toBe(v.hash);
    }
  });
  const base = { date: "2026-02-01", direction: "out" as Direction, originalCents: -450, cleaned: "COFFEE SHOP", ordinal: 0 };
  it("is 64 lower-case hex characters", () => {
    expect(rowKey(base)).toMatch(/^[0-9a-f]{64}$/);
  });
  it("changes with any of its five inputs, and with nothing else", () => {
    const k = rowKey(base);
    expect(rowKey({ ...base, date: "2026-02-02" })).not.toBe(k);
    expect(rowKey({ ...base, direction: "in" })).not.toBe(k);
    expect(rowKey({ ...base, originalCents: -451 })).not.toBe(k);
    expect(rowKey({ ...base, cleaned: "COFFEE SHOP 2" })).not.toBe(k);
    expect(rowKey({ ...base, ordinal: 1 })).not.toBe(k);
    expect(rowKey({ ...base })).toBe(k);
  });
  it("Property: five inputs give one key, and a change of exactly one input changes it", () => {
    const input = fc.record({
      date: fc.constantFrom("2026-01-05", "2026-02-01", "2027-12-31"), direction: fc.constantFrom<Direction>("in", "out"),
      originalCents: fc.integer({ min: -99_999_999_999, max: 99_999_999_999 }), cleaned: fc.string({ maxLength: 30 }), ordinal: fc.integer({ min: 0, max: 20 }),
    });
    fc.assert(
      fc.property(input, input, (a, b) => {
        const same = a.date === b.date && a.direction === b.direction && a.originalCents === b.originalCents && a.cleaned === b.cleaned && a.ordinal === b.ordinal;
        expect(rowKey(a) === rowKey(b)).toBe(same);
      }),
      { numRuns: 300 },
    );
  });
  it("two identical bank rows get ordinals 0 and 1, and different keys; a different row in between changes nothing", () => {
    const r = (cents: number, cleaned: string) => ({ date: "2026-02-01", direction: "out" as Direction, cents, cleaned: cleaned as Cleaned });
    const rows = [r(-450, "COFFEE"), r(-100, "TEA"), r(-450, "COFFEE"), r(-450, "COFFEE")];
    expect(ordinals(rows)).toEqual([0, 0, 1, 2]);
    const keyed = assignRowKeys(rows);
    expect(new Set(keyed.map((x) => x.rowKey)).size).toBe(4);
  });
  it("the same bank row has the same key whatever the owner does with it afterwards (percentage, label, column, move): none of those is an input", () => {
    const parsed: ParsedRow[] = [
      { rowNumber: 2, date: "2026-03-10", cents: -12000, raw: "VERIZON WIRELESS PAYMENT" as Raw },
      { rowNumber: 3, date: "2026-03-10", cents: -12000, raw: "VERIZON WIRELESS PAYMENT" as Raw },
    ];
    const rows = prepareRows(parsed);
    const decorated = rows.map((r) => ({ ...r, label: "mixed", percent: 40, column: "cloud", moved: true }));
    const again = prepareRows(parsed);
    expect(decorated.map((r) => r.rowKey)).toEqual(again.map((r) => r.rowKey));
    expect(rows[0].rowKey).not.toBe(rows[1].rowKey);
    expect(rows.every((r) => /^[0-9a-f]{64}$/.test(r.rowKey))).toBe(true);
  });
  it("ordinals are counted over every row of the file, so removing a row from the Cloud_Column cannot shift them", () => {
    const parsed: ParsedRow[] = Array.from({ length: 4 }, (_, i) => ({ rowNumber: i + 2, date: "2026-02-01", cents: -450, raw: "COFFEE SHOP" as Raw }));
    const all = prepareRows(parsed).map((r) => r.rowKey);
    const withoutFirst = prepareRows(parsed.slice(1)).map((r) => r.rowKey);
    // The file is what counts: the last three rows of the whole file keep ordinals 1, 2 and 3.
    expect(all.slice(1)).not.toEqual(withoutFirst);
    expect(prepareRows(parsed).map((r) => r.rowKey)).toEqual(all);
  });
});
