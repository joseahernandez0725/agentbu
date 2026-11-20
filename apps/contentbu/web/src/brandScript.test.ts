// Feature: lean-base, Requirement 13 (the brand script's pure logic, and every brand.json in the repository)
import fc from "fast-check";
import { describe, expect, it } from "vitest";
// The pure module of .kiro/scripts/brand_from_logo.mjs and the allowlist it reads (vite.config.ts lets the tests read that folder).
import {
  buildBrand,
  chooseAccent,
  extractColors,
  fromHex,
  fromHsl,
  isDemoBusiness,
  MIN_CONTRAST,
  parseLogoPath,
  toHex,
  toHsl,
} from "../../../../.kiro/scripts/brand_core.mjs";
import allowlistRaw from "../../../../.kiro/scripts/demo_businesses.json?raw";
import css from "./styles.css?raw";
import { contrast, rootTokens } from "./theme/contrast";

const allowlist = JSON.parse(allowlistRaw) as { businesses: string[] };
const tokens = rootTokens(css);
const [BG, SURFACE] = [tokens["--bg"], tokens["--surface"]];

/** RGBA pixels: `count` of each `[r, g, b, a]`. */
const pixels = (...groups: [number, number, number, number, number][]) =>
  groups.flatMap(([n, r, g, b, a]) => Array.from({ length: n }, () => [r, g, b, a]).flat());

const hexColour = fc.tuple(fc.integer({ min: 0, max: 255 }), fc.integer({ min: 0, max: 255 }), fc.integer({ min: 0, max: 255 })).map(([r, g, b]) => toHex(r, g, b));

describe("the logo path", () => {
  it.each([
    ["agentbu/industries/a-trade/businesses/a-shop/brand/logo.svg", { industry: "a-trade", business: "a-shop", extension: "svg" }],
    ["D:\\x\\agentbu\\industries\\a-trade\\businesses\\a-shop\\brand\\logo.png", { industry: "a-trade", business: "a-shop", extension: "png" }],
    ["/home/runner/agentbu/industries/a-trade/businesses/a-shop/brand/logo.svg", { industry: "a-trade", business: "a-shop", extension: "svg" }],
  ])("is read from %s", (path, expected) => expect(parseLogoPath(path)).toEqual(expected));

  it.each([
    "agentbu/industries/a-trade/businesses/a-shop/logo.svg",
    "agentbu/industries/a-trade/businesses/a-shop/brand/logo.jpg",
    "agentbu/industries/a-trade/businesses/a-shop/brand/logo.svg.bak",
    "agentbu/industries/a-trade/businesses/a-shop/brand/other/logo.svg",
    "myagentbu/industries/a-trade/businesses/a-shop/brand/logo.svg",
    "apps/contentbu/backend/.local/brand/logo.svg",
  ])("does not accept %s", (path) => expect(parseLogoPath(path)).toBeNull());
});

describe("the demo allowlist", () => {
  it("names only businesses that exist as folders, and is read as a list of names", () => {
    expect(Array.isArray(allowlist.businesses) && allowlist.businesses.length).toBeGreaterThan(0);
    for (const name of allowlist.businesses) expect(name).toMatch(/^[a-z0-9]+(?:-[a-z0-9]+)*$/);
  });

  it("refuses every business that is not on it (property)", () => {
    fc.assert(
      fc.property(fc.string(), (name) => {
        fc.pre(!(allowlist.businesses as string[]).includes(name));
        return !isDemoBusiness(name, allowlist);
      }),
    );
    expect(isDemoBusiness("x", {})).toBe(false);
    expect(isDemoBusiness("x", null)).toBe(false);
    for (const name of allowlist.businesses) expect(isDemoBusiness(name, allowlist)).toBe(true);
  });
});

describe("colour conversions", () => {
  it("round-trip a hex colour through HSL within one step per channel (property)", () => {
    fc.assert(
      fc.property(hexColour, (hex) => {
        const [h, s, l] = toHsl(hex);
        const back = fromHex(fromHsl(h, s, l));
        return fromHex(hex).every((c, i) => Math.abs(c - back[i]) <= 1);
      }),
    );
  });
});

describe("the main colours of a logo", () => {
  it("ignore transparent, near-white and near-black pixels", () => {
    const rgba = pixels([50, 31, 95, 168, 255], [400, 244, 239, 227, 255], [100, 10, 10, 10, 255], [300, 217, 130, 43, 0]);
    expect(extractColors(rgba).map((c) => c.hex)).toEqual(["#1f5fa8"]);
  });

  it("order by weight, merge nearby colours and drop edge blends under 5 %", () => {
    const rgba = pixels([60, 31, 95, 168, 255], [35, 217, 130, 43, 255], [3, 94, 138, 185, 255], [2, 33, 97, 170, 255]);
    const colors = extractColors(rgba);
    expect(colors.map((c) => c.hex)).toEqual(["#1f5fa8", "#d9822b"]);
    expect(colors[0].weight).toBeGreaterThan(colors[1].weight);
  });

  it("find nothing in a logo of only transparent, white or black pixels", () => {
    expect(extractColors(pixels([10, 0, 0, 0, 0], [10, 255, 255, 255, 255], [10, 0, 0, 0, 255]))).toEqual([]);
  });

  it("are the same for the same pixels, and at most five (property)", () => {
    const pixel = fc.tuple(fc.integer({ min: 0, max: 255 }), fc.integer({ min: 0, max: 255 }), fc.integer({ min: 0, max: 255 }), fc.integer({ min: 0, max: 255 }));
    fc.assert(
      fc.property(fc.array(pixel, { maxLength: 300 }), (list) => {
        const rgba = list.flat();
        const a = extractColors(rgba);
        return JSON.stringify(a) === JSON.stringify(extractColors(rgba)) && a.length <= 5 && a.every((c) => /^#[0-9a-f]{6}$/.test(c.hex));
      }),
    );
  });
});

describe("the accent", () => {
  it("is the logo's own colour, unchanged, when it already passes on --bg and --surface", () => {
    const choice = chooseAccent([{ hex: "#d9822b", weight: 1 }], BG, SURFACE);
    expect(choice).toEqual({ accent: "#d9822b", adjusted: false });
  });

  it("has its lightness raised, and says so, when the logo's colour fails", () => {
    const choice = chooseAccent([{ hex: "#1f5fa8", weight: 1 }], BG, SURFACE);
    expect(choice.adjusted).toBe(true);
    expect(choice.original).toBe("#1f5fa8");
    expect(choice.accent).not.toBe("#1f5fa8");
    const [h0, s0] = toHsl("#1f5fa8");
    const [h1, s1, l1] = toHsl(choice.accent);
    expect(Math.abs(h1 - h0)).toBeLessThan(3); // the hue stays: only the lightness moves
    expect(Math.abs(s1 - s0)).toBeLessThan(0.05);
    expect(l1).toBeGreaterThan(toHsl("#1f5fa8")[2]);
  });

  it("is the most saturated of the colours that pass", () => {
    const choice = chooseAccent([{ hex: "#c0c0c0", weight: 0.9 }, { hex: "#d9822b", weight: 0.1 }], BG, SURFACE);
    expect(choice.accent).toBe("#d9822b");
  });

  it("always reaches the text ratio on --bg and --surface, and says whether it moved (property)", () => {
    fc.assert(
      fc.property(fc.array(hexColour, { minLength: 1, maxLength: 5 }), (list) => {
        const colors = list.map((hex) => ({ hex, weight: 1 / list.length }));
        const choice = chooseAccent(colors, BG, SURFACE);
        const passes = contrast(choice.accent, BG) >= MIN_CONTRAST && contrast(choice.accent, SURFACE) >= MIN_CONTRAST;
        return passes && (choice.adjusted ? choice.original !== undefined : colors.some((c) => c.hex === choice.accent));
      }),
      { numRuns: 300 },
    );
  });

  it("refuses a logo with no colour", () => {
    expect(() => chooseAccent([], BG, SURFACE)).toThrow(/no usable colour/);
  });

  it("builds a brand.json of the documented shape", () => {
    const brand = buildBrand([{ hex: "#d9822b", weight: 1 }], BG, SURFACE, "logo.svg");
    expect(brand).toEqual({ version: 1, colors: ["#d9822b"], accent: "#d9822b", adjusted: false, source: "logo.svg" });
    const moved = buildBrand([{ hex: "#1f5fa8", weight: 1 }], BG, SURFACE, "logo.png");
    expect(Object.keys(moved)).toEqual(["version", "colors", "accent", "adjusted", "original", "source"]);
  });
});

// -- every brand in the repository -----------------------------------------------------------------------------------

const BRANDS = import.meta.glob("../../../../agentbu/industries/*/businesses/*/brand/brand.json", { eager: true, import: "default" }) as Record<
  string,
  { version: number; colors: string[]; accent: string; adjusted: boolean; original?: string; source: string }
>;
const FOLDERS = import.meta.glob("../../../../agentbu/industries/*/businesses/*/brand/*", { query: "?raw", import: "default", eager: true });

describe("every brand.json of the repository", () => {
  const entries = Object.entries(BRANDS);

  it("exists for at least one demo business", () => {
    expect(entries.length).toBeGreaterThan(0);
  });

  it.each(entries)("%s passes the contrast table and changes no meaning colour", (path, brand) => {
    expect(brand.version).toBe(1);
    expect(brand.accent).toMatch(/^#[0-9a-f]{6}$/);
    expect(contrast(brand.accent, BG)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(brand.accent, SURFACE)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(tokens["--on-accent"], brand.accent)).toBeGreaterThanOrEqual(4.5); // the label of a primary button
    expect(contrast(brand.accent, BG)).toBeGreaterThanOrEqual(3); // controls
    // The brand sets --accent only: the meaning colours are not part of it, and styles.css still defines each one once.
    for (const name of ["--green", "--amber", "--danger"]) expect(tokens[name]).toMatch(/^#[0-9a-f]{6}$/i);
    expect(tokens["--ok"]).toBe(tokens["--green"]);
    expect(tokens["--warn"]).toBe(tokens["--amber"]);
    expect(brand.adjusted).toBe(brand.original !== undefined);
    const business = /businesses\/([^/]+)\/brand\//.exec(path)![1];
    expect(allowlist.businesses).toContain(business);
  });

  it("sits next to a logo of the same business, and says which file it came from", () => {
    for (const [path, brand] of entries) {
      const folder = path.replace(/brand\.json$/, "");
      expect(Object.keys(FOLDERS)).toContain(`${folder}${brand.source}`);
    }
  });

  it("is what the script would write from that logo's colours (the accent follows chooseAccent)", () => {
    for (const [, brand] of entries) {
      const choice = chooseAccent(brand.colors.map((hex) => ({ hex, weight: 1 })), BG, SURFACE);
      expect(choice.accent).toBe(brand.accent);
      expect(choice.adjusted).toBe(brand.adjusted);
    }
  });
});
