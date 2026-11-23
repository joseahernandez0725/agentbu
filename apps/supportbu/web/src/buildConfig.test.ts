// @vitest-environment node
// A production build carries only the four public App Check values, refuses a provider that is not the production one, and stops
// without the file. The build runs on a fixture with fictional values (written to this folder, git-ignored, removed after).
import { mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { build } from "vite";
import { afterAll, describe, expect, it } from "vitest";
import { pickPublicConfig, productionAppCheckConfig, productionEnv } from "../build-config/publicConfig";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const KIT = fileURLToPath(new URL("../../../../agentbu/web-kit", import.meta.url));
const FIXTURE = join(ROOT, "firebase-config.build-test.json");
const PUBLIC = { apiKey: "fixture-public-api-key", projectId: "fixture-project", appId: "1:2:web:fixture", siteKey: "fixture-site-key" };
const PRIVATE = ["fixture-secret-debug-token-1", "fixture-recaptcha-secret-2", "fixture-private-note-3", "fixture-unknown-field-4"];
const fixture = (provider: string) => ({
  firebase: { apiKey: PUBLIC.apiKey, projectId: PUBLIC.projectId, appId: PUBLIC.appId, unknownField: PRIVATE[3] },
  appCheck: { provider, siteKey: PUBLIC.siteKey, secretKey: PRIVATE[1], debugToken: PRIVATE[0] },
  notes: PRIVATE[2],
});
const outDirs: string[] = [];
afterAll(() => {
  rmSync(FIXTURE, { force: true });
  for (const d of outDirs) rmSync(d, { recursive: true, force: true });
});
const KEYS = ["VITE_FIREBASE_API_KEY", "VITE_FIREBASE_APP_ID", "VITE_FIREBASE_PROJECT_ID", "VITE_RECAPTCHA_SITE_KEY", "VITE_APPCHECK_DEBUG"];

async function buildWith(config: unknown | null): Promise<string> {
  rmSync(FIXTURE, { force: true });
  if (config !== null) writeFileSync(FIXTURE, JSON.stringify(config));
  const outDir = mkdtempSync(join(tmpdir(), "sb-build-"));
  outDirs.push(outDir);
  // The environment the build sets is process-wide: put it back, so no other test sees it.
  const saved = Object.fromEntries(KEYS.map((k) => [k, process.env[k]]));
  process.env.VITE_APPCHECK_DEBUG = "1"; // a local .env or shell value that the build must empty
  try {
    await build({
      configFile: false,
      logLevel: "silent",
      root: ROOT,
      envDir: tmpdir(),
      plugins: [react(), productionAppCheckConfig(FIXTURE)],
      resolve: { alias: { "@agentbu/kit": KIT } },
      build: {
        outDir, emptyOutDir: true, sourcemap: false,
        rollupOptions: { input: { customer: join(ROOT, "index.html") }, output: { manualChunks: (id: string) => (/[\\/]node_modules[\\/](firebase|@firebase)[\\/]/.test(id) ? "firebase" : undefined) } },
      },
    });
  } finally {
    for (const k of KEYS) saved[k] === undefined ? delete process.env[k] : (process.env[k] = saved[k]);
  }
  return outDir;
}
const allText = (dir: string): string =>
  readdirSync(dir, { recursive: true, encoding: "utf-8" })
    .map((f) => join(dir, f))
    .filter((p) => statSync(p).isFile())
    .map((p) => readFileSync(p, "utf-8"))
    .join("\n");

describe("pickPublicConfig", () => {
  it("keeps the four public values and drops everything else", () => {
    expect(pickPublicConfig(fixture("recaptcha-enterprise"))).toEqual(PUBLIC);
  });
  it("refuses the debug provider, an unknown one and a missing one, and the message carries no value", () => {
    for (const p of ["debug", "recaptcha-v3", ""]) {
      expect(() => pickPublicConfig(fixture(p))).toThrow(/appCheck\.provider/);
      try { pickPublicConfig(fixture(p)); } catch (e) { for (const v of [...PRIVATE, PUBLIC.apiKey]) expect(String(e)).not.toContain(v); }
    }
    expect(() => pickPublicConfig(null)).toThrow();
  });
  it("refuses a file with a public value missing, naming the field and not the others' values", () => {
    const raw = fixture("recaptcha-enterprise");
    raw.appCheck.siteKey = "";
    expect(() => pickPublicConfig(raw)).toThrow(/appCheck\.siteKey/);
    try { pickPublicConfig(raw); } catch (e) { expect(String(e)).not.toContain(PUBLIC.apiKey); }
  });
  it("sets the four variables the page reads and empties the debug switch", () => {
    expect(productionEnv(PUBLIC)).toEqual({
      VITE_FIREBASE_API_KEY: PUBLIC.apiKey, VITE_FIREBASE_APP_ID: PUBLIC.appId, VITE_FIREBASE_PROJECT_ID: PUBLIC.projectId,
      VITE_RECAPTCHA_SITE_KEY: PUBLIC.siteKey, VITE_APPCHECK_DEBUG: "",
    });
  });
});

describe("the production build of the customer page", () => {
  it("contains the four public values, none of the other values of the file, and no debug provider", async () => {
    const text = allText(await buildWith(fixture("recaptcha-enterprise")));
    for (const v of [PUBLIC.apiKey, PUBLIC.projectId, PUBLIC.appId, PUBLIC.siteKey]) expect(text.includes(v), "a public value is missing").toBe(true);
    PRIVATE.forEach((v, i) => expect(text.includes(v), `private value ${i + 1} is in the build`).toBe(false));
    expect(/["'`]?provider["'`]?\s*:\s*["'`]debug["'`]/.test(text), "the debug provider is in the build").toBe(false);
  }, 180_000);
  it("stops with the debug provider and without the file", async () => {
    await expect(buildWith(fixture("debug"))).rejects.toThrow(/appCheck\.provider/);
    await expect(buildWith(null)).rejects.toThrow(/missing/);
  }, 180_000);
});
