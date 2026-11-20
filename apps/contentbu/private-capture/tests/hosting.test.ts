// @vitest-environment node
// The module's own Hosting configuration (for a copy of this folder on a site of its own): the security headers, and a drift check
// that every Google endpoint the installed Firebase SDK calls for the features this module uses is allowed by the CSP.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const hosting = JSON.parse(readFileSync(join(ROOT, "firebase.json"), "utf-8")).hosting;
type Rule = { source?: string; regex?: string; headers: { key: string; value: string }[] };
const header = (key: string, path: string): string[] =>
  (hosting.headers as Rule[])
    .filter((r) => (r.regex ? new RegExp(r.regex).test(path) : r.source === "**" || (r.source === "/assets/**" && path.startsWith("/assets/"))))
    .flatMap((r) => r.headers.filter((h) => h.key === key).map((h) => h.value));
const csp = header("Content-Security-Policy", "/")[0] ?? "";
const directive = (name: string): string[] =>
  (csp.split(";").map((d) => d.trim().split(/\s+/)).find(([n]) => n === name) ?? []).slice(1);

describe("firebase.json of the module", () => {
  it("serves dist with a single-page fallback and never serves a configuration file or a source map", () => {
    expect(hosting.public).toBe("dist");
    expect(hosting.rewrites).toEqual([{ source: "**", destination: "/index.html" }]);
    expect(hosting.ignore).toEqual(expect.arrayContaining(["**/firebase-config*.json", "**/*.map", "**/.*"]));
  });
  it("the page is never cached (no-store) and the hashed assets are", () => {
    for (const path of ["/", "/index.html", "/anything"]) expect(header("Cache-Control", path)).toEqual(["no-store"]);
    expect(header("Cache-Control", "/assets/index-abc.js")).toEqual(["public, max-age=31536000, immutable"]);
  });
  it("sends the security headers on every path", () => {
    for (const path of ["/", "/assets/a.js"]) {
      expect(header("Referrer-Policy", path)).toEqual(["no-referrer"]);
      expect(header("X-Content-Type-Options", path)).toEqual(["nosniff"]);
      expect(header("Content-Security-Policy", path)).toHaveLength(1);
    }
  });
  it("the CSP allows only self, the reCAPTCHA hosts, the SDK's endpoints and the backend", () => {
    expect(directive("default-src")).toEqual(["'self'"]);
    expect(directive("script-src")).toEqual(["'self'", "https://www.google.com/recaptcha/", "https://www.gstatic.com/recaptcha/"]);
    expect(csp).not.toMatch(/unsafe-eval|\*/);
    expect(directive("script-src")).not.toContain("'unsafe-inline'");
    for (const d of ["object-src", "base-uri", "form-action", "frame-ancestors", "worker-src"]) expect(directive(d)).toEqual(["'none'"]);
    expect(directive("frame-src")).toEqual(["https://www.google.com/recaptcha/", "https://recaptcha.google.com/recaptcha/"]);
    expect(directive("connect-src")).toContain("https://contentbu.web.app"); // the ContentBu backend (Hosting forwards /api/**)
    expect(directive("connect-src").every((s) => s === "'self'" || s.startsWith("https://"))).toBe(true);
  });
  it("every Google API host the installed SDK uses for AI, App Check, Remote Config and Installations is in connect-src", () => {
    const sdk = ["ai", "app-check", "remote-config", "installations"].map((p) =>
      readFileSync(join(ROOT, "node_modules/@firebase", p, "dist/esm/index.esm.js"), "utf-8"),
    );
    const hosts = new Set<string>();
    for (const code of sdk) {
      for (const m of code.matchAll(/(?:https:\/\/)?([a-z0-9-]+\.googleapis\.com)/g)) hosts.add(m[1]);
    }
    hosts.delete("firebaseremoteconfigrealtime.googleapis.com"); // realtime updates (onConfigUpdate) are not used by this module
    expect(hosts.size).toBeGreaterThan(0);
    const allowed = directive("connect-src");
    for (const host of hosts) expect(allowed, host).toContain(`https://${host}`);
  });
});

describe(".firebaserc of the module", () => {
  it("names only the public project id", () => {
    expect(JSON.parse(readFileSync(join(ROOT, ".firebaserc"), "utf-8"))).toEqual({ projects: { default: "contentbu-73210" } });
  });
});
