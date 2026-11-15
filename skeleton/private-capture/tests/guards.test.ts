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
    if (SKIP.has(name) || name === "firebase-config.local.json") continue;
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
    expect(exported).toEqual(["deviceOnlyModel", "hybridModel"]);
  });
});
