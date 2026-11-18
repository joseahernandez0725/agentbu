// Feature: skeleton-theme, Requirement 1 (tokens and contrast)
import { describe, expect, it } from "vitest";
import css from "./styles.css?raw";
import { contrast, rootTokens } from "./theme/contrast";

const tokens = rootTokens(css);
const TEXT = 4.5;
const UI = 3;

// The pairs the theme draws, with the threshold each needs (design.md, "Contrast").
const PAIRS: [fg: string, bg: string, min: number, use: string][] = [
  ["--text", "--bg", TEXT, "body text"],
  ["--text", "--surface", TEXT, "text in cards"],
  ["--muted", "--bg", TEXT, "secondary text"],
  ["--muted", "--surface", TEXT, "secondary text in cards, bone mark"],
  ["--green", "--bg", TEXT, "green accent, passed"],
  ["--green", "--surface", TEXT, "green accent in cards"],
  ["--orange", "--bg", TEXT, "orange accent"],
  ["--orange", "--surface", TEXT, "orange accent in cards"],
  ["--amber", "--bg", TEXT, "warnings"],
  ["--amber", "--surface", TEXT, "warnings in cards"],
  ["--danger", "--bg", TEXT, "errors"],
  ["--danger", "--surface", TEXT, "errors in cards, broken bone"],
  ["--on-accent", "--green", TEXT, "label of a green primary button"],
  ["--on-accent", "--orange", TEXT, "label of an orange primary button"],
  ["--edge", "--bg", UI, "control borders"],
  ["--edge", "--surface", UI, "control borders in cards"],
  ["--text", "--bg", UI, "focus ring in the neutral shell"],
];

describe("the design tokens", () => {
  it("define every colour token as #rrggbb", () => {
    for (const name of ["--bg", "--surface", "--line", "--edge", "--text", "--muted", "--green", "--amber", "--danger", "--orange"]) {
      expect(tokens[name], name).toMatch(/^#[0-9a-fA-F]{6}$/);
    }
    expect(tokens["--accent"]).toBe(tokens["--green"]);
    expect(tokens["--on-accent"]).toBe(tokens["--bg"]);
  });

  it.each(PAIRS)("%s on %s reaches %d:1 (%s)", (fg, bg, min) => {
    expect(contrast(tokens[fg], tokens[bg])).toBeGreaterThanOrEqual(min);
  });

  it("match the measured ratios of the design", () => {
    expect(contrast(tokens["--text"], tokens["--bg"]).toFixed(2)).toBe("15.17");
    expect(contrast(tokens["--edge"], tokens["--surface"]).toFixed(2)).toBe("3.65");
    expect(contrast(tokens["--line"], tokens["--bg"]).toFixed(2)).toBe("1.58");
  });

  it("leave none of the purple ghost palette", () => {
    for (const old of ["#1f1b2e", "#2a2540", "#9b8cff", "#a8a2c4", "#ece9f7", "#14101f", "#ffb4a8"]) {
      expect(css.toLowerCase()).not.toContain(old);
    }
  });

  it("are the only colours in the stylesheet", () => {
    const outsideRoot = css.replace(/:root\s*\{[^}]*\}/, "");
    expect(outsideRoot.match(/#[0-9a-fA-F]{3,8}\b/g) ?? []).toEqual([]);
  });

  it("make the accent follow data-accent, with a neutral shell", () => {
    expect(css).toMatch(/\.app\[data-accent="orange"\]\s*\{\s*--accent:\s*var\(--orange\);/);
    expect(css).toMatch(/\.app\[data-accent="none"\]\s*\{\s*--accent:\s*var\(--text\);/);
  });

  it("stop all motion when the device asks for less", () => {
    expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\)[\s\S]*animation: none/);
  });
});

const SCREENS = import.meta.glob(["./**/*.tsx", "!./**/*.test.tsx"], { query: "?raw", import: "default", eager: true }) as Record<
  string,
  string
>;

describe("the screens", () => {
  it("use tokens, never raw colours", () => {
    const found = Object.entries(SCREENS).flatMap(([file, source]) =>
      (source.match(/#[0-9a-fA-F]{6}\b/g) ?? []).map((c) => `${file}: ${c}`),
    );
    expect(found).toEqual([]);
  });
});
