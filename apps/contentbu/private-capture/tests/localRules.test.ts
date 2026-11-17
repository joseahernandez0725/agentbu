// @vitest-environment node
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { localVerdict, topicTerms, normalize, personalRulesFired } from "../src/filter/localRules";
import {
  BUSINESS_EN, BUSINESS_ES, PERSONAL_EN, PERSONAL_ES, UNSURE_EN, UNSURE_ES,
} from "./examples";

// A business supplies its own vocabulary (its profile topics); the rules themselves name no industry.
const TRADE = ["contractor", "contratista", "subcontractor", "subcontratista", "cslb"];

describe("local rules: examples", () => {
  it.each(BUSINESS_EN.map((t) => [t]))("business (EN): %s", (t) => expect(localVerdict(t, TRADE)).toBe("business"));
  it.each(BUSINESS_ES.map((t) => [t]))("business (ES): %s", (t) => expect(localVerdict(t, TRADE)).toBe("business"));
  it.each(PERSONAL_EN.map((t) => [t]))("personal (EN): %s", (t) => expect(localVerdict(t)).toBe("personal"));
  it.each(PERSONAL_ES.map((t) => [t]))("personal (ES): %s", (t) => expect(localVerdict(t)).toBe("personal"));
  it.each(UNSURE_EN.map((t) => [t]))("unsure (EN): %s", (t) => expect(localVerdict(t)).toBe("unsure"));
  it.each(UNSURE_ES.map((t) => [t]))("unsure (ES): %s", (t) => expect(localVerdict(t)).toBe("unsure"));

  it("has at least 25 examples per outcome and language", () => {
    for (const list of [BUSINESS_EN, BUSINESS_ES, PERSONAL_EN, PERSONAL_ES, UNSURE_EN, UNSURE_ES]) {
      expect(list.length).toBeGreaterThanOrEqual(25);
    }
  });
});

describe("local rules: the business's own vocabulary", () => {
  it("a trade word alone does not count, but counts once the business supplies it", () => {
    const t = "Permit delays are hurting our contractor schedule this quarter.";
    expect(localVerdict(t)).toBe("unsure");
    expect(localVerdict(t, ["contractor"])).toBe("business");
  });
  it("extra terms never override a personal rule", () => {
    expect(localVerdict("My doctor and the contractor", ["contractor", "doctor"])).toBe("personal");
  });
});

describe("local rules: traps", () => {
  it("a client's license is business; a doctor's appointment is personal", () => {
    expect(localVerdict("Check my client's license before the quote")).toBe("business");
    expect(localVerdict("My doctor's appointment is at nine")).toBe("personal");
  });
  it("personal wins over business when both appear (privacy first)", () => {
    expect(localVerdict("My wife is also our bookkeeping contractor, send the invoice")).toBe("personal");
  });
  it("one trade term is not enough", () => {
    expect(localVerdict("The invoice")).toBe("unsure");
    expect(localVerdict("La factura")).toBe("unsure");
  });
  it("a business phone number or invoice number is not a card number", () => {
    expect(localVerdict("Invoice 20260314 for the permit, contractor call 555-123-4567")).toBe("business");
  });
  it("accents and case do not matter", () => {
    expect(normalize("MÉDICO  Ñandú")).toBe("medico  nandu");
    expect(localVerdict("MI MÉDICO me llamó")).toBe("personal");
  });
  it("reports which personal rule fired, never the text", () => {
    expect(personalRulesFired("My doctor called")).toEqual(["my-private-life-en"]);
  });
  it("empty, whitespace, symbols and very long text give an answer", () => {
    expect(localVerdict("")).toBe("unsure");
    expect(localVerdict("   \n\t ")).toBe("unsure");
    expect(localVerdict("!!! ??? ###")).toBe("unsure");
    expect(localVerdict("word ".repeat(200_000))).toBe("unsure");
  });
  it("is total: any string gives one of three values and never throws", () => {
    fc.assert(
      fc.property(fc.string({ unit: "binary" }), (s) => {
        expect(["personal", "business", "unsure"]).toContain(localVerdict(s));
      }),
      { numRuns: 300 },
    );
  });
});

describe("the business's own topics (a real profile topic)", () => {
  const TOPIC = "Kitchen remodeling: what changes the cost and what can stay";
  const TEXT = "Kitchen remodeling costs go up when the cabinets have to be custom built instead of stock sizes.";
  it("the text is unsure without the topic and business with it (the whole topic is never inside a text)", () => {
    expect(localVerdict(TEXT)).toBe("unsure");
    expect(localVerdict(TEXT, [TOPIC])).toBe("business");
  });
  it("a topic becomes its head phrase and its content words", () => {
    expect(topicTerms(TOPIC)).toEqual({ phrase: "kitchen remodeling", words: ["kitchen", "remodeling", "changes", "cost", "stay"] });
    expect(topicTerms("Tax").phrase).toBeNull();
    expect(topicTerms("Quarterly estimated taxes").words).toEqual(["quarterly", "estimated"]); // "taxes" is already a generic term
  });
  it("one word of a topic is not enough, and a repeated word counts once", () => {
    expect(localVerdict("The kitchen is blue.", [TOPIC])).toBe("unsure");
    expect(localVerdict("Costs, costs and more costs.", [TOPIC])).toBe("unsure");
  });
  it("the phrase and one more word are enough; so are two words without the phrase", () => {
    expect(localVerdict("Why a remodeling job runs over cost.", [TOPIC])).toBe("business");
  });
  it("Spanish topics work the same way", () => {
    const topic = "Remodelación de cocinas: qué cambia el costo";
    expect(localVerdict("La remodelación de cocinas sube el costo con gabinetes a medida.", [topic])).toBe("business");
    expect(localVerdict("La cocina quedó linda.", [topic])).toBe("unsure");
  });
  it("personal evidence still wins over a matching topic", () => {
    expect(localVerdict("My doctor says kitchen remodeling cost too much stress.", [TOPIC])).toBe("personal");
  });
  it("is total: odd topics never throw", () => {
    for (const t of ["", "  ", "a", "(", "[x", "\\", ".*", "💥 emoji topic"]) expect(() => localVerdict(TEXT, [t])).not.toThrow();
    expect(() => localVerdict(TEXT, [5 as never, null as never])).not.toThrow();
  });
});
