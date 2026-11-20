// The pure part of brand_from_logo.mjs: no browser, no file writes. Tested by apps/contentbu/web/src/brandScript.test.ts.
//
// A logo's pixels in, a brand out: the main colours by weight, and one accent that passes the skeleton theme's contrast rules.
// The contrast function is the one `theme.test.ts` uses (imported from the PWA's theme folder, not copied).
import { contrast } from "../../apps/contentbu/web/src/theme/contrast.ts";

/** The accent is used as text (links, the active tab) and as a button fill with `--on-accent` (= `--bg`) on top, so it gets the TEXT ratio. */
export const MIN_CONTRAST = 4.5;
export const MAX_COLORS = 5;
const MERGE_DISTANCE = 48; // RGB distance under which two colours count as one
const MIN_SHARE = 0.05; // a colour needs 5 % of the counted pixels to be a main colour (anti-aliased edges blend into 1 to 4 % colours)

/** `.../agentbu/industries/<industry>/businesses/<business>/brand/logo.(svg|png)`, with `/` or `\`. */
export const LOGO_PATH = /(?:^|[\\/])agentbu[\\/]industries[\\/]([^\\/]+)[\\/]businesses[\\/]([^\\/]+)[\\/]brand[\\/]logo\.(svg|png)$/;

export function parseLogoPath(path) {
  const m = LOGO_PATH.exec(path);
  return m ? { industry: m[1], business: m[2], extension: m[3] } : null;
}

export function isDemoBusiness(business, allowlist) {
  return Array.isArray(allowlist?.businesses) && allowlist.businesses.includes(business);
}

// -- colour conversions ----------------------------------------------------------------------------------------------

const clamp255 = (n) => Math.max(0, Math.min(255, Math.round(n)));
export const toHex = (r, g, b) => "#" + [r, g, b].map((c) => clamp255(c).toString(16).padStart(2, "0")).join("");
export const fromHex = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

/** `#rrggbb` to `[h (0-360), s (0-1), l (0-1)]`. */
export function toHsl(hex) {
  const [r, g, b] = fromHex(hex).map((c) => c / 255);
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  const d = max - min;
  if (d === 0) return [0, 0, l];
  const s = d / (1 - Math.abs(2 * l - 1));
  let h;
  if (max === r) h = ((g - b) / d) % 6;
  else if (max === g) h = (b - r) / d + 2;
  else h = (r - g) / d + 4;
  return [(h * 60 + 360) % 360, s, l];
}

export function fromHsl(h, s, l) {
  const c = (1 - Math.abs(2 * l - 1)) * s;
  const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
  const m = l - c / 2;
  const [r, g, b] = h < 60 ? [c, x, 0] : h < 120 ? [x, c, 0] : h < 180 ? [0, c, x] : h < 240 ? [0, x, c] : h < 300 ? [x, 0, c] : [c, 0, x];
  return toHex((r + m) * 255, (g + m) * 255, (b + m) * 255);
}

// -- the main colours ------------------------------------------------------------------------------------------------

const nearWhite = (r, g, b) => Math.min(r, g, b) >= 200 && Math.max(r, g, b) - Math.min(r, g, b) <= 45;
const nearBlack = (r, g, b) => Math.max(r, g, b) <= 40;

/**
 * The main colours of RGBA pixels, by weight, most weighty first. Transparent, near-white and near-black pixels are ignored
 * (a logo's background and outline are not its colour). Nearby colours merge. Deterministic: the same pixels give the same list.
 * @param {ArrayLike<number>} rgba four numbers per pixel
 * @returns {{hex: string, weight: number}[]} at most MAX_COLORS, `weight` being the share of the counted pixels (0 to 1)
 */
export function extractColors(rgba, maxColors = MAX_COLORS) {
  const buckets = new Map();
  let counted = 0;
  for (let i = 0; i + 3 < rgba.length; i += 4) {
    const [r, g, b, a] = [rgba[i], rgba[i + 1], rgba[i + 2], rgba[i + 3]];
    if (a < 128 || nearWhite(r, g, b) || nearBlack(r, g, b)) continue;
    counted += 1;
    const key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4);
    const bucket = buckets.get(key) ?? { n: 0, r: 0, g: 0, b: 0 };
    bucket.n += 1;
    bucket.r += r;
    bucket.g += g;
    bucket.b += b;
    buckets.set(key, bucket);
  }
  if (counted === 0) return [];
  const ordered = [...buckets.entries()].sort((x, y) => y[1].n - x[1].n || x[0] - y[0]).map(([, v]) => v);
  const clusters = [];
  for (const v of ordered) {
    const mean = [v.r / v.n, v.g / v.n, v.b / v.n];
    const near = clusters.find((c) => Math.hypot(c.r / c.n - mean[0], c.g / c.n - mean[1], c.b / c.n - mean[2]) < MERGE_DISTANCE);
    if (near) {
      near.n += v.n;
      near.r += v.r;
      near.g += v.g;
      near.b += v.b;
    } else clusters.push({ ...v });
  }
  return clusters
    .sort((x, y) => y.n - x.n)
    .filter((c) => c.n / counted >= MIN_SHARE)
    .slice(0, maxColors)
    .map((c) => ({ hex: toHex(c.r / c.n, c.g / c.n, c.b / c.n), weight: Math.round((c.n / counted) * 1000) / 1000 }));
}

// -- the accent ------------------------------------------------------------------------------------------------------

const passes = (hex, bg, surface) => contrast(hex, bg) >= MIN_CONTRAST && contrast(hex, surface) >= MIN_CONTRAST;

/**
 * The accent: the most saturated main colour that passes on `bg` and `surface`. When none does, the most saturated main colour
 * with its lightness raised in 1 % steps until it passes (`adjusted: true`, with the colour it started from).
 * @returns {{accent: string, adjusted: boolean, original?: string}}
 */
export function chooseAccent(colors, bg, surface) {
  if (colors.length === 0) throw new Error("the logo has no usable colour (only transparent, white or black pixels)");
  const bySaturation = [...colors].sort((x, y) => toHsl(y.hex)[1] - toHsl(x.hex)[1] || y.weight - x.weight);
  const ok = bySaturation.find((c) => passes(c.hex, bg, surface));
  if (ok) return { accent: ok.hex, adjusted: false };
  const original = bySaturation[0].hex;
  const [h, s, l] = toHsl(original);
  for (let step = 1; step <= 100; step += 1) {
    const lightness = Math.min(1, l + step / 100);
    const candidate = fromHsl(h, s, lightness);
    if (passes(candidate, bg, surface)) return { accent: candidate, adjusted: true, original };
  }
  return { accent: "#ffffff", adjusted: true, original }; // unreachable on the theme's dark tokens; white passes on any dark background
}

/** The content of brand.json. */
export function buildBrand(colors, bg, surface, source) {
  const choice = chooseAccent(colors, bg, surface);
  const brand = { version: 1, colors: colors.map((c) => c.hex), accent: choice.accent, adjusted: choice.adjusted };
  if (choice.adjusted) brand.original = choice.original;
  brand.source = source;
  return brand;
}
