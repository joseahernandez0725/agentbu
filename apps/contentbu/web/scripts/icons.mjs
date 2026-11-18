// Builds every icon from the hand-drawn master, public/icons/logo.svg (skeleton-theme spec, Requirement 7):
//   public/icons/icon.svg              the favicon: the logo on a rounded --bg square
//   public/icons/icon-192.png, -512    the logo on a full --bg square (purpose "any"; 192 is also the apple-touch-icon)
//   public/icons/icon-maskable-512.png the logo inside the central 80 % safe zone of a full --bg square
//   deploy/sites/{agentbu,supportbu}/logo.svg   byte copies of the master
//   .local/screenshots-skeleton-theme/icons/    previews at 16, 32, 192 and 512 px (git-ignored)
// Dev only: the PNGs are committed. Renders with the Chromium that @playwright/test already uses (no new dependency).
// Run from apps/contentbu/web: `node scripts/icons.mjs`.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const WEB = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const REPO = resolve(WEB, "..", "..", "..");
const ICONS = join(WEB, "public", "icons");
const PREVIEWS = join(REPO, ".local", "screenshots-skeleton-theme", "icons");
const BG = "#121016"; // the --bg token; src/icons.test.ts checks it against styles.css

const master = readFileSync(join(ICONS, "logo.svg"), "utf8");
const viewBox = /viewBox="([^"]+)"/.exec(master)[1].split(/\s+/).map(Number);
// The drawing: everything inside <svg>, without the title and comments.
const shapes = master
  .replace(/^[\s\S]*?<svg[^>]*>/, "")
  .replace(/<\/svg>\s*$/, "")
  .replace(/<title>[\s\S]*?<\/title>/, "")
  .replace(/<!--[\s\S]*?-->/g, "")
  .trim();

/** The logo centred on a square of `size`, its height `share` of the side, on --bg with corner radius `radius` (fraction). */
function square(size, share, radius) {
  const [vx, vy, vw, vh] = viewBox;
  const s = (size * share) / vh;
  const tx = (size - vw * s) / 2 - vx * s;
  const ty = (size - vh * s) / 2 - vy * s;
  const r = Math.round(size * radius);
  return [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${size} ${size}" width="${size}" height="${size}">`,
    `  <rect width="${size}" height="${size}" rx="${r}" fill="${BG}"/>`,
    `  <g transform="translate(${tx.toFixed(2)} ${ty.toFixed(2)}) scale(${s.toFixed(4)})">`,
    shapes.replace(/^/gm, "    "),
    "  </g>",
    "</svg>",
    "",
  ].join("\n");
}

const favicon = square(512, 0.8, 0.22);
const full = square(512, 0.8, 0);
// The mask keeps at least a circle of radius 40 % of the side; the logo's box (w:h about 0.79) fits inside it at 64 % height.
const maskable = square(512, 0.64, 0);
writeFileSync(join(ICONS, "icon.svg"), favicon);

/** Playwright's own Chromium when it is installed, else a Chromium-based browser already on the computer. Nothing is downloaded. */
async function launch() {
  const tried = [];
  for (const channel of [undefined, "msedge", "chrome"]) {
    try {
      return await chromium.launch(channel ? { channel } : {});
    } catch (error) {
      tried.push(`${channel ?? "playwright chromium"}: ${String(error.message).split("\n")[0]}`);
    }
  }
  throw new Error(`no browser to render the icons:\n${tried.join("\n")}`);
}

const browser = await launch();
try {
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  async function render(svg, size, path) {
    await page.setViewportSize({ width: size, height: size });
    const sized = svg.replace(/width="\d+" height="\d+"/, `width="${size}" height="${size}"`);
    await page.setContent(`<!doctype html><html><body style="margin:0;background:transparent">${sized}</body></html>`);
    await page.screenshot({ path, omitBackground: true, clip: { x: 0, y: 0, width: size, height: size } });
  }
  await render(full, 192, join(ICONS, "icon-192.png"));
  await render(full, 512, join(ICONS, "icon-512.png"));
  await render(maskable, 512, join(ICONS, "icon-maskable-512.png"));

  mkdirSync(PREVIEWS, { recursive: true });
  for (const size of [16, 32, 192, 512]) await render(favicon, size, join(PREVIEWS, `favicon-${size}.png`));
  await render(maskable, 192, join(PREVIEWS, "maskable-192.png"));
  // The master on a light page, where the cartoon outline shows.
  await page.setViewportSize({ width: 340, height: 432 });
  await page.setContent(
    `<!doctype html><html><body style="margin:0;background:#ffffff">${master.replace(/width="\d+" height="\d+"/, 'width="340" height="432"')}</body></html>`,
  );
  await page.screenshot({ path: join(PREVIEWS, "logo-on-light.png") });
} finally {
  await browser.close();
}

for (const site of ["agentbu", "supportbu"]) copyFileSync(join(ICONS, "logo.svg"), join(REPO, "deploy", "sites", site, "logo.svg"));
console.log("icons written");
