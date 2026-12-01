// Feature: skeleton-theme, Requirements 9 and 10 (the AgentBu startup site and the SupportBu page)
// The sites have no test runner of their own, so this suite reads deploy/sites/ from disk (read only).
import { describe, expect, it } from "vitest";
import agentbuEn from "../../../../deploy/sites/agentbu/index.html?raw";
import agentbuEs from "../../../../deploy/sites/agentbu/es/index.html?raw";
import agentbuLogo from "../../../../deploy/sites/agentbu/logo.svg?raw";
import supportbu from "../../../../deploy/sites/supportbu/index.html?raw";
import supportbuLogo from "../../../../deploy/sites/supportbu/logo.svg?raw";
import master from "../public/icons/logo.svg?raw";
import css from "./styles.css?raw";
import { contrast, rootTokens } from "./theme/contrast";

const PAGES = { "agentbu/index.html": agentbuEn, "agentbu/es/index.html": agentbuEs, "supportbu/index.html": supportbu };
const pwa = rootTokens(css);

describe("the site pages", () => {
  it.each(Object.entries(PAGES))("%s uses the PWA's token values", (_, html) => {
    const tokens = rootTokens(/<style>([\s\S]*?)<\/style>/.exec(html)![1]);
    expect(Object.keys(tokens).length).toBeGreaterThan(5);
    for (const [name, value] of Object.entries(tokens)) expect(value, name).toBe(pwa[name]);
  });

  it.each(Object.entries(PAGES))("%s loads nothing from another host and runs no script", (_, html) => {
    expect(html).not.toMatch(/<script\b/i);
    expect(html).not.toMatch(/\bsrc="(?:https?:)?\/\//i);
    expect(html).not.toMatch(/<link[^>]+rel="stylesheet"/i);
    expect(html).not.toMatch(/@import|url\(/i);
  });

  it.each(Object.entries(PAGES))("%s gives every image a text alternative", (_, html) => {
    for (const img of html.match(/<img\b[^>]*>/g) ?? []) expect(img).toMatch(/\balt="/);
    for (const svg of html.match(/<svg\b[\s\S]*?<\/svg>/g) ?? []) expect(svg).toMatch(/<title\b/);
  });

  it("are in English and Spanish, each pointing to the other", () => {
    expect(agentbuEn).toMatch(/<html lang="en">/);
    expect(agentbuEs).toMatch(/<html lang="es">/);
    for (const html of [agentbuEn, agentbuEs]) {
      expect(html).toContain('hreflang="en" href="https://agentbu.web.app/"');
      expect(html).toContain('hreflang="es" href="https://agentbu.web.app/es/"');
    }
    expect(agentbuEn).toMatch(/href="\/es\/"[^>]*>Español</);
    expect(agentbuEs).toMatch(/href="\/"[^>]*>English</);
  });

  it("keep the founder's LinkedIn as a marked placeholder, with no live link", () => {
    for (const html of [agentbuEn, agentbuEs]) {
      expect(html).toContain("TODO(owner)");
      const outsideComments = html.replace(/<!--[\s\S]*?-->/g, "");
      expect(outsideComments).not.toMatch(/linkedin\.com/i);
    }
  });

  it("link the hero to ContentBu as the one primary action", () => {
    for (const html of [agentbuEn, agentbuEs]) {
      expect(html.match(/class="button primary"/g)).toHaveLength(1);
      expect(html).toMatch(/class="button primary" href="https:\/\/contentbu\.web\.app"/);
    }
  });

  it("draw the skeleton's colours with enough contrast", () => {
    for (const [stroke] of [["#7BC79A"], ["#B3AA95"]]) expect(contrast(stroke, pwa["--surface"])).toBeGreaterThanOrEqual(3);
  });

  it("draw the two built apps' ribs solid and only the invitation to a new app dashed, saying so in the title and the text", () => {
    for (const [html, solid, dashed] of [
      [agentbuEn, /solid rib[^<]*ContentBu and SupportBu[^<]*dashed rib for your app/, /The dashed rib is your app/],
      [agentbuEs, /costilla sólida[^<]*ContentBu y SupportBu[^<]*costilla punteada para tu app/, /La costilla punteada es tu app/],
    ] as const) {
      const svg = /<svg\b[\s\S]*?<\/svg>/.exec(html)![0];
      expect(svg).toMatch(solid);
      expect(html).toMatch(dashed);
      const ribs = svg.match(/<path\b[^>]*>/g) ?? [];
      expect(ribs).toHaveLength(6);
      // Two ribs (a pair) for each app: the first four solid, the last two dashed.
      expect(ribs.map((r) => r.includes("stroke-dasharray"))).toEqual([false, false, false, false, true, true]);
    }
  });

  it("each site has an index.html (what check_static.py requires)", () => {
    expect(agentbuEn.length).toBeGreaterThan(0);
    expect(supportbu.length).toBeGreaterThan(0);
  });
});

describe("the site logos", () => {
  it("are byte copies of the PWA's master logo", () => {
    expect(agentbuLogo).toBe(master);
    expect(supportbuLogo).toBe(master);
  });
});
