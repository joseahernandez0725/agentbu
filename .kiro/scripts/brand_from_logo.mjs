// Build a demo business's brand.json from its logo (the work of the new-brand hook, made deterministic).
//
//     node .kiro/scripts/brand_from_logo.mjs <path to agentbu/industries/<industry>/businesses/<business>/brand/logo.svg|png>
//
// Draws the logo in the Chromium that @playwright/test already finds (no new dependency; Playwright's own Chromium when installed,
// else Edge or Chrome already on the computer; nothing is downloaded), takes its main colours, chooses the accent that passes the
// skeleton theme's contrast rules (adjusting the lightness when the logo's own colour fails, and saying so), and writes brand.json
// next to the logo. It reads the theme's colours from apps/contentbu/web/src/styles.css.
//
// It refuses (exit code 1, nothing written) a path that is not such a logo and a business that is not in
// .kiro/scripts/demo_businesses.json: a real business's logo is a trademark and never goes in the repository.
// The pure logic is in brand_core.mjs.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { rootTokens } from "../../apps/contentbu/web/src/theme/contrast.ts";
import { buildBrand, extractColors, isDemoBusiness, parseLogoPath } from "./brand_core.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = resolve(HERE, "..", "..");
const WEB = join(REPO, "apps", "contentbu", "web");
const SIZE = 256; // the logo is drawn on a 256 x 256 canvas, whole and centred

function stop(message) {
  console.log(`STOP: ${message}`);
  process.exit(1);
}

const argument = process.argv[2];
if (!argument) stop("give the path of the logo: node .kiro/scripts/brand_from_logo.mjs <.../brand/logo.svg>");
const logo = resolve(argument);
const parsed = parseLogoPath(logo);
if (!parsed) stop(`${logo} is not a logo.svg or logo.png in agentbu/industries/<industry>/businesses/<business>/brand/`);
const allowlist = JSON.parse(readFileSync(join(HERE, "demo_businesses.json"), "utf8"));
if (!isDemoBusiness(parsed.business, allowlist)) {
  stop(
    `${parsed.business} is not a demo business (.kiro/scripts/demo_businesses.json). A real business's logo is a trademark: keep it in ` +
      "apps/contentbu/backend/.local/ (git-ignored), never in the repository. Nothing was written.",
  );
}
if (!existsSync(logo)) stop(`${logo} does not exist`);

const tokens = rootTokens(readFileSync(join(WEB, "src", "styles.css"), "utf8"));
const [bg, surface] = [tokens["--bg"], tokens["--surface"]];
if (!bg || !surface) stop("styles.css has no --bg or --surface token");

const { chromium } = createRequire(join(WEB, "package.json"))("@playwright/test");

async function launch() {
  const tried = [];
  for (const channel of [undefined, "msedge", "chrome"]) {
    try {
      return await chromium.launch(channel ? { channel } : {});
    } catch (error) {
      tried.push(`${channel ?? "playwright chromium"}: ${String(error.message).split("\n")[0]}`);
    }
  }
  throw new Error(`no browser to draw the logo:\n${tried.join("\n")}`);
}

const mime = parsed.extension === "svg" ? "image/svg+xml" : "image/png";
const dataUrl = `data:${mime};base64,${readFileSync(logo).toString("base64")}`;
const started = Date.now();
const browser = await launch();
let pixels;
try {
  const page = await browser.newPage();
  pixels = await page.evaluate(
    async ({ url, size }) => {
      const image = new Image();
      await new Promise((ok, fail) => {
        image.onload = ok;
        image.onerror = () => fail(new Error("the browser could not draw the logo"));
        image.src = url;
      });
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = size;
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      const scale = Math.min(size / image.naturalWidth, size / image.naturalHeight);
      const [w, h] = [image.naturalWidth * scale, image.naturalHeight * scale];
      ctx.drawImage(image, (size - w) / 2, (size - h) / 2, w, h);
      return Array.from(ctx.getImageData(0, 0, size, size).data);
    },
    { url: dataUrl, size: SIZE },
  );
} finally {
  await browser.close();
}

const colors = extractColors(pixels);
if (colors.length === 0) stop(`${logo} has no usable colour (only transparent, white or black pixels)`);
const brand = buildBrand(colors, bg, surface, `logo.${parsed.extension}`);
const target = join(dirname(logo), "brand.json");
writeFileSync(target, JSON.stringify(brand, null, 2) + "\n", { encoding: "utf8" });

console.log(`logo:    ${parsed.business} (${parsed.industry}), logo.${parsed.extension}`);
console.log(`colours: ${colors.map((c) => `${c.hex} (${Math.round(c.weight * 100)}%)`).join(", ")}`);
console.log(
  brand.adjusted
    ? `accent:  ${brand.accent}  ADJUSTED: the logo's own ${brand.original} did not reach ${4.5}:1 on --bg and --surface, so its lightness was raised`
    : `accent:  ${brand.accent}  (a colour of the logo, unchanged; it passes on --bg and --surface)`,
);
console.log(`wrote ${target} in ${((Date.now() - started) / 1000).toFixed(1)} s`);
