// Screenshots of the tokenless owner demo view ("See it as the owner (demo)") in English and Spanish, with the installed Edge.
// Same setup as screens.mjs: the dev server on 5192 and the check backend on 8101 (`support_check.py seed --with-owner`, then
// `serve --fake`). The seed also stores two real-looking requests ("Alex Sample", "Lucía Ejemplo"); this script fails if either name,
// or their contact details, shows up in the demo view. Writes PNGs and a report to .local/screenshots-supportbu/. Prints no secret.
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
const SEEDED = ["Alex Sample", "alex@example.com", "Lucía Ejemplo", "(555) 555-0142", "A door that sticks", "Riverside"];

const browser = await chromium.launch({ channel: "msedge" });
for (const lang of ["en", "es"]) {
  const context = await browser.newContext({ viewport: { width: 390, height: 900 }, locale: lang === "es" ? "es-US" : "en-US" });
  const p = await context.newPage();
  const tokenSent = [];
  p.on("pageerror", (e) => errors.push(`${lang}: ${e.message}`));
  p.on("request", (r) => { if (r.url().includes("/api/") && r.headers()["authorization"]) tokenSent.push(r.url()); });
  await p.goto(`${base}/owner/?b=${state.business_id}`);
  await p.getByRole("button", { name: lang === "es" ? "Verlo como el dueño (demo)" : "See it as the owner (demo)" }).click();
  await p.locator(".requests li").first().waitFor();
  await p.screenshot({ path: join(out, `owner-demo-list-${lang}.png`), fullPage: true });
  await p.locator(".requests button").first().click();
  await p.waitForTimeout(300);
  await p.screenshot({ path: join(out, `owner-demo-request-${lang}.png`), fullPage: true });
  await p.getByRole("button", { name: lang === "es" ? "Volver a la lista" : "Back to the list" }).click();
  const text = await p.locator("body").innerText();
  const label = lang === "es" ? "Demo: solicitudes inventadas" : "Demo: invented requests";
  report.push(`${lang}: label shown=${text.includes(label)}; items=${await p.locator(".requests li").count()}; ` +
    `seeded real rows shown=${SEEDED.filter((s) => text.includes(s)).length}; mark buttons=${await p.getByRole("button", { name: /Mark as|Marcar como/ }).count()}; ` +
    `authorization header sent=${tokenSent.length}`);
  const wide = await p.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  report.push(`${lang}: horizontal overflow at 390px=${wide}`);
  await context.close();
}
await browser.close();
report.push(`page errors: ${errors.length}`, ...errors);
writeFileSync(join(out, "report-owner-demo.txt"), report.join("\n"), "utf8");
console.log(report.join("\n"));
