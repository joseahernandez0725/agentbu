// Feature: skeleton-theme, Requirement 7 (the bone "B" logo and the icons)
import { describe, expect, it } from "vitest";
import html from "../index.html?raw";
import manifest from "../public/manifest.json";
import css from "./styles.css?raw";
import { rootTokens } from "./theme/contrast";

// Every file under public/icons, as text (SVG) and as a data URL (PNG), read through Vite so no Node API is needed.
const SVGS = import.meta.glob("../public/icons/*.svg", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const PNGS = import.meta.glob("../public/icons/*.png", { query: "?inline", import: "default", eager: true }) as Record<string, string>;
const file = (src: string) => `../public${src}`;
const bg = rootTokens(css)["--bg"].toLowerCase();

/** Width and height from a PNG's IHDR chunk. */
function pngSize(dataUrl: string): [number, number] {
  const bytes = Uint8Array.from(atob(dataUrl.split(",")[1]), (c) => c.charCodeAt(0));
  const view = new DataView(bytes.buffer);
  expect(Array.from(bytes.slice(1, 4)).map((b) => String.fromCharCode(b)).join("")).toBe("PNG");
  return [view.getUint32(16), view.getUint32(20)];
}

describe("the icons", () => {
  it("named by the manifest exist with their stated sizes", () => {
    for (const icon of manifest.icons) {
      const data = PNGS[file(icon.src)];
      expect(data, icon.src).toBeDefined();
      const [w, h] = icon.sizes.split("x").map(Number);
      expect(pngSize(data), icon.src).toEqual([w, h]);
    }
  });

  it("have a maskable icon of its own", () => {
    const maskable = manifest.icons.filter((i) => i.purpose === "maskable");
    const any = manifest.icons.filter((i) => i.purpose === "any").map((i) => i.src);
    expect(maskable).toHaveLength(1);
    expect(any).not.toContain(maskable[0].src);
  });

  it("named by index.html exist", () => {
    const refs = [...html.matchAll(/<link rel="(?:icon|apple-touch-icon)" href="([^"]+)"/g)].map((m) => m[1]);
    expect(refs.length).toBe(2);
    for (const ref of refs) expect(SVGS[file(ref)] ?? PNGS[file(ref)], ref).toBeDefined();
  });

  it("use the background token as the app's colours", () => {
    expect(manifest.theme_color.toLowerCase()).toBe(bg);
    expect(manifest.background_color.toLowerCase()).toBe(bg);
    expect(/<meta name="theme-color" content="([^"]+)"/.exec(html)?.[1].toLowerCase()).toBe(bg);
    expect(SVGS["../public/icons/icon.svg"].toLowerCase()).toContain(`fill="${bg}"`);
  });

  it("are hand-drawn shapes: no text, no image, no external reference", () => {
    expect(Object.keys(SVGS).sort()).toEqual(["../public/icons/icon.svg", "../public/icons/logo.svg"]);
    for (const [name, svg] of Object.entries(SVGS)) {
      expect(svg, name).not.toMatch(/<text\b|<image\b|<use\b|<foreignObject\b/);
      expect(svg, name).not.toMatch(/(?:xlink:)?href=/);
    }
  });

  it("are built from the current master (run scripts/icons.mjs after editing logo.svg)", () => {
    const master = SVGS["../public/icons/logo.svg"];
    const icon = SVGS["../public/icons/icon.svg"];
    const shapes = [...master.matchAll(/<(?:rect|circle|path)\b[^>]*\/>/g)].map((m) => m[0]);
    expect(shapes.length).toBeGreaterThan(5);
    for (const shape of shapes) expect(icon).toContain(shape);
  });
});
