// @vitest-environment node
// Guards that keep the folder honest (Requirements 1.2, 1.6, 8.7; design: model factories).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SKIP = new Set(["node_modules", "dist", ".local", ".firebase", "package-lock.json"]);

function walk(dir: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    if (SKIP.has(name) || name === "firebase-config.local.json" || name === "firebase-config.production.json") continue; // both git-ignored
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p, out);
    else out.push(p);
  }
  return out;
}
const codeFiles = (...dirs: string[]) =>
  dirs.flatMap((d) => walk(join(ROOT, d))).filter((f) => /\.(ts|tsx|html)$/.test(f));
const read = (f: string) => readFileSync(f, "utf8");

describe("folder guards", () => {
  it("no file imports a path that resolves outside the module folder", () => {
    const offenders: string[] = [];
    const importRe = /(?:from\s+|import\s*\(\s*|import\s+)["']([^"']+)["']/g;
    for (const file of codeFiles("src", "page", "check", "tests")) {
      for (const m of read(file).matchAll(importRe)) {
        const spec = m[1];
        if (!spec.startsWith(".")) continue; // third-party packages are allowed
        const target = resolve(dirname(file), spec);
        if (target !== ROOT && !target.startsWith(ROOT + sep)) offenders.push(`${relative(ROOT, file)} -> ${spec}`);
      }
    }
    expect(offenders).toEqual([]);
  });

  it("no tracked file holds a token-shaped, key-shaped or debug-token value", () => {
    const offenders: string[] = [];
    const files = walk(ROOT).filter((f) => !/\.test\.ts$/.test(f) && !f.endsWith(`${sep}.gitignore`));
    for (const file of files) {
      const text = read(file);
      if (/cbt_[0-9a-f]{32}_/.test(text)) offenders.push(`${relative(ROOT, file)}: token`);
      if (/AIza[0-9A-Za-z_-]{35}/.test(text)) offenders.push(`${relative(ROOT, file)}: api key`);
      if (/FIREBASE_APPCHECK_DEBUG_TOKEN\s*=\s*(?!true\b)\S/.test(text)) offenders.push(`${relative(ROOT, file)}: debug token`);
    }
    expect(offenders).toEqual([]);
  });

  it("only src/firebase/models.ts calls getGenerativeModel or uses InferenceMode", () => {
    // check/ is the developer's real-check tool (task 1) and is not part of the product code.
    const offenders = codeFiles("src", "page")
      .filter((f) => !f.endsWith(`${sep}firebase${sep}models.ts`))
      .filter((f) => /getGenerativeModel|InferenceMode/.test(read(f)))
      .map((f) => relative(ROOT, f));
    expect(offenders).toEqual([]);
  });

  it("the classification path never touches a cloud-capable model", () => {
    const device = read(join(ROOT, "src/firebase/device.ts"));
    expect(device).toMatch(/deviceOnlyModel/);
    expect(device).not.toMatch(/hybridModel/);
    const models = read(join(ROOT, "src/firebase/models.ts"));
    const exported = [...models.matchAll(/export (?:async )?function (\w+)/g)].map((m) => m[1]).sort();
    // Changed on purpose (business-data task 6A): the summary of the business column adds `cloudOnlyModel`, whose only caller is
    // `cloudSummary.ts` (checked below). Classification still has only the device-only factory.
    expect(exported).toEqual(["cloudOnlyModel", "deviceOnlyModel", "hybridModel"]);
    // The classification files and the transactions device port never mention a cloud-capable factory, in code or in comments.
    for (const f of ["src/firebase/device.ts", "src/firebase/transactionDevice.ts"]) {
      expect(read(join(ROOT, f)), f).not.toMatch(/hybridModel|cloudOnlyModel|ONLY_IN_CLOUD|getCloudFirebase/);
    }
    for (const f of codeFiles("src/transactions").filter((x) => !x.endsWith("summary.ts") && !x.endsWith("summaryPayload.ts"))) {
      expect(read(f), relative(ROOT, f)).not.toMatch(/hybridModel|cloudOnlyModel|ONLY_IN_CLOUD|getCloudFirebase|firebase\//);
    }
  });
  it("cloudOnlyModel is built only by the cloud summary port, and only that port asks for the cloud AI service of the transactions", () => {
    const callers = codeFiles("src", "page").filter((f) => /cloudOnlyModel/.test(read(f))).map((f) => relative(ROOT, f)).sort();
    expect(callers).toEqual([`src${sep}firebase${sep}cloudSummary.ts`, `src${sep}firebase${sep}models.ts`]);
    // The mode ONLY_IN_CLOUD appears in models.ts alone (the other guard already keeps `InferenceMode` there).
    expect(codeFiles("src", "page").filter((f) => /ONLY_IN_CLOUD/.test(read(f))).map((f) => relative(ROOT, f))).toEqual([`src${sep}firebase${sep}models.ts`]);
    // The port reaches the cloud only through getCloudFirebase (App Check first), never through the device-only handle.
    const port = read(join(ROOT, "src/firebase/cloudSummary.ts"));
    expect(port).toMatch(/getCloudFirebase/);
    expect(port).not.toMatch(/getFirebase\(|hybridModel|deviceOnlyModel/);
    expect(port).toMatch(/inferenceSource !== "in_cloud"/);
  });
  it("App Check starts only in getCloudFirebase, and the device-only path never reaches it", () => {
    const lazy = read(join(ROOT, "src/firebase/lazy.ts"));
    const beforeCloud = lazy.slice(0, lazy.indexOf("export function getCloudFirebase"));
    expect(beforeCloud).not.toMatch(/firebase\/app-check|\.\/appCheck/);
    const importers = codeFiles("src", "page")
      .filter((f) => /["']firebase\/app-check["']|\.\/appCheck["']/.test(read(f)))
      .map((f) => relative(ROOT, f))
      .sort();
    expect(importers).toEqual([`src${sep}firebase${sep}appCheck.ts`, `src${sep}firebase${sep}lazy.ts`]);
    for (const f of ["device.ts", "remoteConfig.ts"]) expect(read(join(ROOT, "src/firebase", f))).not.toMatch(/getCloudFirebase|activateAppCheck/);
  });
  it("the Remote Config SDK is imported only by remoteConfig.ts, and hybridModel is built only by the summary port", () => {
    const rc = codeFiles("src", "page").filter((f) => /["']firebase\/remote-config["']/.test(read(f))).map((f) => relative(ROOT, f));
    expect(rc).toEqual([`src${sep}firebase${sep}remoteConfig.ts`]);
    const hybrid = codeFiles("src", "page").filter((f) => /hybridModel/.test(read(f))).map((f) => relative(ROOT, f)).sort();
    expect(hybrid).toEqual([`src${sep}firebase${sep}models.ts`, `src${sep}firebase${sep}summarizer.ts`]);
  });
  it("the reCAPTCHA Enterprise provider is built only on its own branch, after the guard, and never next to the debug token", () => {
    const source = read(join(ROOT, "src/firebase/appCheck.ts"));
    const guard = source.indexOf("assertAppCheckAllowed(appCheck.provider");
    const branch = source.indexOf('if (appCheck.provider === "recaptcha-enterprise") {');
    const build = source.indexOf("new ReCaptchaEnterpriseProvider");
    const debugToken = source.indexOf("FIREBASE_APPCHECK_DEBUG_TOKEN = true");
    expect(guard).toBeGreaterThan(-1);
    expect(branch).toBeGreaterThan(guard);
    expect(build).toBeGreaterThan(branch);
    expect(source.indexOf("new ReCaptchaEnterpriseProvider", build + 1)).toBe(-1); // built once
    const branchEnd = source.indexOf("return () =>", build);
    expect(branchEnd).toBeGreaterThan(build);
    expect(debugToken).toBeGreaterThan(branchEnd); // the debug token is set only after the reCAPTCHA branch has returned
  });
  it("the Firebase SDK is statically imported only by models.ts (so it loads only when the owner acts)", () => {
    const offenders = codeFiles("src")
      .filter((f) => !f.endsWith(`${sep}firebase${sep}models.ts`))
      .filter((f) => /^\s*import\s+(?!type\b)[^;]*from\s+["']firebase\//m.test(read(f)) || /^\s*export\s+[^;]*from\s+["']firebase\//m.test(read(f)))
      .map((f) => relative(ROOT, f));
    expect(offenders).toEqual([]);
    const index = read(join(ROOT, "src/index.ts"));
    expect(index).not.toMatch(/firebase\/models|from\s+["']firebase\//);
  });
});
