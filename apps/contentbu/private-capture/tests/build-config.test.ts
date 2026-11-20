// @vitest-environment node
// A production build carries only the public part of the configuration file, and refuses the debug provider.
// The build runs on a fixture with fictional values (written to the module folder, git-ignored, removed after), never on the
// owner's files.
import { mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "vite";
import { afterAll, describe, expect, it } from "vitest";
import { pickPublicConfig, publicFirebaseConfig } from "../build/publicConfig";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const FIXTURE = "firebase-config.build-test.json";
const PUBLIC = { apiKey: "fixture-public-api-key", projectId: "fixture-project", appId: "1:2:web:fixture", siteKey: "fixture-site-key" };
const PRIVATE = ["fixture-secret-debug-token-1", "fixture-recaptcha-secret-2", "fixture-private-note-3", "fixture-unknown-firebase-field-4"];
const fixture = (provider: string) => ({
  firebase: { apiKey: PUBLIC.apiKey, projectId: PUBLIC.projectId, appId: PUBLIC.appId, authDomain: "", unknownField: PRIVATE[3] },
  appCheck: { provider, siteKey: PUBLIC.siteKey, secretKey: PRIVATE[1], debugToken: PRIVATE[0] },
  backendUrl: "https://contentbu.web.app",
  notes: PRIVATE[2],
});
const outDirs: string[] = [];
afterAll(() => {
  rmSync(join(ROOT, FIXTURE), { force: true });
  for (const d of outDirs) rmSync(d, { recursive: true, force: true });
});
async function buildWith(config: unknown): Promise<string> {
  writeFileSync(join(ROOT, FIXTURE), JSON.stringify(config));
  const outDir = mkdtempSync(join(tmpdir(), "pc-build-"));
  outDirs.push(outDir);
  await build({
    configFile: false,
    logLevel: "silent",
    root: join(ROOT, "page"),
    base: "/",
    plugins: [publicFirebaseConfig(FIXTURE)],
    build: { outDir, emptyOutDir: true, sourcemap: false },
  });
  return outDir;
}
const allText = (dir: string): string =>
  readdirSync(dir, { recursive: true, encoding: "utf-8" })
    .map((f) => join(dir, f))
    .filter((p) => statSync(p).isFile())
    .map((p) => readFileSync(p, "utf-8"))
    .join("\n");

describe("pickPublicConfig", () => {
  it("keeps the public Firebase web config, the provider, the site key and the backend; drops everything else", () => {
    expect(pickPublicConfig(fixture("recaptcha-enterprise"))).toEqual({
      firebase: { apiKey: PUBLIC.apiKey, projectId: PUBLIC.projectId, appId: PUBLIC.appId },
      appCheck: { provider: "recaptcha-enterprise", siteKey: PUBLIC.siteKey },
      backendUrl: "https://contentbu.web.app",
    });
  });
  it("refuses the debug provider, an unknown one and a missing one, and the message carries no value", () => {
    for (const p of ["debug", "recaptcha-v3", ""]) {
      expect(() => pickPublicConfig(fixture(p))).toThrow(/appCheck\.provider/);
      try { pickPublicConfig(fixture(p)); } catch (e) { for (const v of [...PRIVATE, PUBLIC.apiKey]) expect(String(e)).not.toContain(v); }
    }
    expect(() => pickPublicConfig(null)).toThrow();
  });
});

describe("the production build of the Minimal_Page", () => {
  it("contains the public values the SDK needs and none of the other values of the file", async () => {
    const text = allText(await buildWith(fixture("recaptcha-enterprise")));
    for (const v of [PUBLIC.apiKey, PUBLIC.projectId, PUBLIC.siteKey]) expect(text.includes(v), "a public value is missing").toBe(true);
    PRIVATE.forEach((v, i) => expect(text.includes(v), `private value ${i + 1} is in the build`).toBe(false));
    expect(/["'`]?provider["'`]?\s*:\s*["'`]debug["'`]/.test(text), "the debug provider is in the build").toBe(false);
    expect(/FIREBASE_APPCHECK_DEBUG_TOKEN\s*=\s*["'`]/.test(text), "a debug token literal is in the build").toBe(false);
  }, 180_000);
  it("stops with the debug provider", async () => {
    await expect(buildWith(fixture("debug"))).rejects.toThrow(/appCheck\.provider/);
  }, 180_000);
});
