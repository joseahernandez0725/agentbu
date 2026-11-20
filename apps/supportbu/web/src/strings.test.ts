import { describe, expect, it } from "vitest";
import { STRINGS, initialLang, t } from "./strings";

const placeholders = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

describe("the two string tables", () => {
  it("have the same keys, the same placeholders and no empty string", () => {
    expect(Object.keys(STRINGS.es).sort()).toEqual(Object.keys(STRINGS.en).sort());
    for (const key of Object.keys(STRINGS.en) as (keyof typeof STRINGS.en)[]) {
      expect(placeholders(STRINGS.es[key]), key).toEqual(placeholders(STRINGS.en[key]));
      expect(STRINGS.en[key].trim(), key).not.toBe("");
      expect(STRINGS.es[key].trim(), key).not.toBe("");
    }
  });

  it("state no amount of money anywhere", () => {
    for (const table of [STRINGS.en, STRINGS.es]) {
      for (const text of Object.values(table)) expect(text).not.toMatch(/[$€£]|\b\d+\s*(dollars?|d[oó]lares|usd)\b/i);
    }
  });

  it("fill placeholders and pick the language from the browser", () => {
    expect(t("en", "turnsLeft", { n: 3 })).toBe("Messages left: 3");
    expect(t("es", "turnsLeft", { n: 3 })).toBe("Mensajes restantes: 3");
    expect(initialLang("es-MX")).toBe("es");
    expect(initialLang("en-US")).toBe("en");
    expect(initialLang(undefined)).toBe("en");
  });
});
