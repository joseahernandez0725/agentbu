// Screenshots of the SupportBu page at 390 and 1280 px in English and Spanish, with the installed Edge (no browser is downloaded).
// Needs the dev server on 5192 and the check backend on 8101 (`support_check.py seed --with-owner`, then `serve --fake`).
// Reads the throwaway business id, judges' code and owner token from .local/support-check/state.json; writes PNGs and a report
// (page errors, horizontal overflow at 320, 390 and 1280 px) to .local/screenshots-supportbu/. Prints no secret.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "..");
const out = join(root, ".local", "screenshots-supportbu");
mkdirSync(out, { recursive: true });
const state = JSON.parse(readFileSync(join(root, ".local", "support-check", "state.json"), "utf8"));
const base = "http://localhost:5192";
const report = [];
const errors = [];

const browser = await chromium.launch({ channel: "msedge" });

async function page(width, lang) {
  const context = await browser.newContext({ viewport: { width, height: 900 }, locale: lang === "es" ? "es-US" : "en-US" });
  const p = await context.newPage();
  p.on("pageerror", (e) => errors.push(`${lang} ${width}: ${e.message}`));
  return { context, p };
}

async function overflow(p, name) {
  for (const w of [320, 390, 1280]) {
    await p.setViewportSize({ width: w, height: 900 });
    const wide = await p.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    if (wide) report.push(`OVERFLOW ${name} at ${w}px`);
  }
}

async function shot(p, name) {
  await p.screenshot({ path: join(out, `${name}.png`), fullPage: true });
  report.push(`saved ${name}.png`);
}

for (const lang of (process.env.LANGS ?? "en,es").split(",")) {
  for (const width of [390, 1280]) {
    const tag = `${lang}-${width}`;
    // Customer, demo mode: first screen, a price question, the quote steps, the owner's card preview.
    {
      const { context, p } = await page(width, lang);
      await p.goto(`${base}/?b=${state.business_id}`);
      await p.getByRole("heading", { level: 1 }).waitFor();
      await shot(p, `customer-demo-start-${tag}`);
      await p.locator(".options button").nth(3).click(); // the price question
      await p.waitForTimeout(400);
      await shot(p, `customer-demo-price-${tag}`);
      await p.locator(".options button").last().click(); // "I'd like a quote"
      for (let step = 0; step < 5; step += 1) {
        await p.waitForTimeout(300);
        await p.locator(".options button").first().click();
      }
      await p.getByText(lang === "es" ? "Lo que vería el dueño" : "What the owner would see").waitFor();
      await shot(p, `customer-demo-preview-${tag}`);
      if (width === 390) await overflow(p, `customer demo ${lang}`);
      await context.close();
    }
    // Customer, live mode with the judges' code (fake model on the backend).
    {
      const { context, p } = await page(width, lang);
      await p.goto(`${base}/?b=${state.business_id}`);
      await p.locator("#code").fill(state.judges_code);
      await p.locator("#code").press("Enter");
      await p.locator("#message").waitFor();
      await p.locator("#message").fill(lang === "es" ? "Hola, ¿cuánto cuesta arreglar una puerta?" : "Hi, how much is it to fix a door?");
      await p.getByRole("button", { name: lang === "es" ? "Enviar" : "Send" }).click();
      await p.waitForTimeout(800);
      await shot(p, `customer-live-${tag}`);
      if (width === 390) await overflow(p, `customer live ${lang}`);
      await context.close();
    }
    // Customer, not available.
    {
      const { context, p } = await page(width, lang);
      await p.goto(`${base}/?b=00000000-0000-0000-0000-000000000000`);
      await p.getByRole("alert").waitFor();
      await shot(p, `customer-not-available-${tag}`);
      await context.close();
    }
    // Owner: sign in, the list, one request.
    {
      const { context, p } = await page(width, lang);
      await p.goto(`${base}/owner/?b=${state.business_id}`);
      await shot(p, `owner-sign-in-${tag}`);
      await p.locator("#token").fill(state.owner_token);
      await p.locator("#token").press("Enter");
      await p.locator(".requests li").first().waitFor();
      await shot(p, `owner-list-${tag}`);
      await p.locator(".requests button").first().click();
      await p.waitForTimeout(300);
      await shot(p, `owner-request-${tag}`);
      if (width === 390) await overflow(p, `owner ${lang}`);
      await context.close();
    }
  }
}

await browser.close();
report.push(`page errors: ${errors.length}`, ...errors);
writeFileSync(join(out, `report-${(process.env.LANGS ?? "en,es").replace(",", "-")}.txt`), report.join("\n"), "utf8");
console.log(`screens: ${report.filter((r) => r.startsWith("saved")).length} saved, ${errors.length} page errors, ${report.filter((r) => r.startsWith("OVERFLOW")).length} overflow`);
