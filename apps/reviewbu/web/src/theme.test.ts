// The page uses the skeleton theme from one source (agentbu/web-kit), writes no colour of its own, and every pair in use has
// enough contrast (WCAG 2.x AA: 4.5:1 for text, 3:1 for borders and controls).
import { describe, expect, it } from "vitest";
import kitLogo from "@agentbu/kit/logo.svg?raw";
import tokensCss from "@agentbu/kit/tokens.css?raw";
import app from "./App.tsx?raw";
import main from "./main.tsx?raw";
import styles from "./styles.css?raw";

const channel = (c: number) => { const s = c / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
function luminance(hex: string) {
  const n = parseInt(hex.slice(1), 16);
  return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
}
function contrast(a: string, b: string) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}
function tokens(css: string): Record<string, string> {
  const block = /:root\s*\{([^}]*)\}/.exec(css)?.[1] ?? "";
  const raw: Record<string, string> = {};
  for (const m of block.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/gi)) raw[m[1]] = m[2].trim();
  const resolve = (v: string, d = 0): string => { const r = /^var\((--[a-z0-9-]+)\)$/.exec(v); return r && d < 10 && raw[r[1]] ? resolve(raw[r[1]], d + 1) : v; };
  return Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, resolve(v)]));
}
const kit = tokens(tokensCss);

describe("the theme", () => {
  it("comes from the kit: the page's stylesheet has no :root and no colour of its own", () => {
    expect(Object.keys(kit).length).toBeGreaterThan(15);
    expect(styles).not.toMatch(/:root/);
    expect(styles).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/i);
    expect(app).not.toMatch(/#[0-9a-f]{6}\b/i);
  });

  it("uses the kit's tokens and logo", () => {
    expect(kitLogo).toMatch(/<svg/);
    expect(app).toContain('from "@agentbu/kit/logo.svg"');
    expect(main).toContain('import "@agentbu/kit/tokens.css"');
  });

  it("loads no third-party script and no Firebase", () => {
    for (const source of [app, main]) expect(source).not.toMatch(/firebase|https?:\/\/(?!localhost)/i);
  });

  it.each([
    ["--text", "--bg", 4.5], ["--text", "--surface", 4.5], ["--muted", "--bg", 4.5], ["--muted", "--surface", 4.5],
    ["--on-accent", "--accent", 4.5], ["--accent", "--bg", 4.5], ["--accent", "--surface", 4.5],
    ["--edge", "--bg", 3], ["--edge", "--surface", 3], ["--danger", "--bg", 3], ["--warn", "--surface", 3],
  ])("%s on %s reaches %s:1", (fg, bg, min) => {
    expect(contrast(kit[fg], kit[bg])).toBeGreaterThanOrEqual(min as number);
  });
});
