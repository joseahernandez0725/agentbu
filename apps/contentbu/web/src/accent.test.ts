// Feature: skeleton-theme, Requirement 2 (one accent per industry, from one place)
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { ACCENTS, accentFor, DEFAULT_ACCENT, THEMES, themesFromFiles } from "./theme/accent";

// Every ContentBu industry, found by its pack (tests may name industries; the app code may not, K9).
const PACKS = import.meta.glob("../../industries/*/pack.py", { query: "?raw", import: "default", eager: true });
const INDUSTRIES = Object.keys(PACKS).map((p) => /industries\/([^/]+)\/pack\.py$/.exec(p)![1]);

describe("the accent of an industry", () => {
  it("is valid for every industry of the app, and the declared one where there is a theme", () => {
    expect(INDUSTRIES.length).toBeGreaterThanOrEqual(2);
    for (const industry of INDUSTRIES) {
      const accent = accentFor(industry, THEMES);
      expect(ACCENTS).toContain(accent);
      const declared = (THEMES[industry] as { accent?: unknown } | undefined)?.accent;
      if (typeof declared === "string" && (ACCENTS as readonly string[]).includes(declared)) expect(accent).toBe(declared);
    }
  });

  it("is orange for construction and green for professional services (the owner's choice)", () => {
    expect(accentFor("construction", THEMES)).toBe("orange");
    expect(accentFor("professional-services", THEMES)).toBe("green");
  });

  it("is the default for any industry without a theme (property)", () => {
    fc.assert(
      fc.property(fc.string(), (industry) => {
        fc.pre(!Object.hasOwn(THEMES, industry));
        return accentFor(industry, THEMES) === DEFAULT_ACCENT;
      }),
      { numRuns: 200 },
    );
    expect(accentFor("", THEMES)).toBe(DEFAULT_ACCENT);
    expect(accentFor("__proto__", THEMES)).toBe(DEFAULT_ACCENT);
    expect(accentFor("constructor", THEMES)).toBe(DEFAULT_ACCENT);
  });

  it("is the default for a theme whose value is not a known accent (property)", () => {
    const notAnAccent = fc.anything().filter((v) => !(ACCENTS as readonly unknown[]).includes(v));
    fc.assert(
      fc.property(notAnAccent, fc.boolean(), (value, wrapped) => {
        const themes = { x: wrapped ? { accent: value } : value };
        return accentFor("x", themes) === DEFAULT_ACCENT;
      }),
      { numRuns: 200 },
    );
  });

  it("returns every known accent when a theme declares it (property)", () => {
    fc.assert(fc.property(fc.constantFrom(...ACCENTS), (accent) => accentFor("x", { x: { accent } }) === accent));
  });
});

describe("reading the theme files", () => {
  it("keeps only paths shaped like an industry's theme.json", () => {
    const themes = themesFromFiles({
      "../../../industries/construction/theme.json": { accent: "orange" },
      "../../../industries/new-trade/theme.json": { accent: "green" },
      "../../../industries/Bad_Slug/theme.json": { accent: "orange" },
      "../../../industries/a/b/theme.json": { accent: "orange" },
      "../../../industries/x/pack.json": { accent: "orange" },
      "./theme.json": { accent: "orange" },
    });
    expect(Object.keys(themes).sort()).toEqual(["construction", "new-trade"]);
  });

  it("ignores any generated path that is not an industry theme (property)", () => {
    fc.assert(
      fc.property(fc.string(), (path) => {
        fc.pre(!/industries\/[a-z0-9-]+\/theme\.json$/.test(path));
        return Object.keys(themesFromFiles({ [path]: { accent: "orange" } })).length === 0;
      }),
      { numRuns: 200 },
    );
  });
});
