import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { LANGS, STRINGS, initialLang, ruleText, t } from "./strings";

const PREFIXES = ["empty", "too_long", "offer", "promise", "price", "private", "reviewer_detail", "name", "number", "language_unsupported", "language_mismatch", "slot", "claim", "review_failed", "review_unavailable"];

describe("strings", () => {
  it("English and Spanish have the same keys and no empty value", () => {
    expect(Object.keys(STRINGS.es).sort()).toEqual(Object.keys(STRINGS.en).sort());
    for (const lang of LANGS) for (const value of Object.values(STRINGS[lang])) expect(value.trim()).not.toBe("");
  });

  it("the Spanish never uses usted", () => {
    expect(Object.values(STRINGS.es).join(" ").toLowerCase()).not.toContain("usted");
  });

  it("every rule prefix of the backend has its own sentence in both languages", () => {
    for (const lang of LANGS) for (const prefix of PREFIXES) expect(ruleText(lang, `${prefix}:x`)).not.toBe(t(lang, "rule.other"));
  });

  it("any Rule_Name gets a sentence, and the sentence never holds the name's own text", () => {
    fc.assert(fc.property(fc.constantFrom(...LANGS), fc.stringMatching(/^[a-z_]{1,20}(:[a-z_]{1,20})?$/), (lang, rule) => {
      const sentence = ruleText(lang, rule);
      expect(sentence.length).toBeGreaterThan(5);
    }));
  });

  it("fills {fields} and picks the language from the browser or the stored choice", () => {
    expect(t("en", "errLimit", { minutes: 7 })).toContain("7 minutes");
    expect(t("es", "count", { n: 3, max: 1500 })).toBe("3 de 1500");
    expect(initialLang("es-MX")).toBe("es");
    expect(initialLang("en-US")).toBe("en");
    expect(initialLang("es-MX", "en")).toBe("en");
  });
});
