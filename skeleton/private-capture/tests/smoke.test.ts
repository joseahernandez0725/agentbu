// @vitest-environment node
// Smoke tests of the scaffold (task 1). The real behaviour is checked by hand with check/.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const read = (p: string) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

describe("scaffold", () => {
  it("the example configuration has the expected keys and no values", () => {
    const example = JSON.parse(read("firebase-config.example.json"));
    expect(Object.keys(example.firebase).sort()).toEqual(
      ["apiKey", "appId", "authDomain", "messagingSenderId", "projectId", "storageBucket"],
    );
    for (const v of Object.values(example.firebase)) expect(v).toBe("");
    expect(example.appCheck.siteKey).toBe("");
    expect(example.backendUrl).toBe("");
  });

  it("the real configuration file is git-ignored", () => {
    expect(read(".gitignore")).toContain("firebase-config.local.json");
  });

  it("pins firebase to an exact version of 12.5.0 or later", () => {
    const v = JSON.parse(read("package.json")).dependencies.firebase as string;
    expect(v).toMatch(/^\d+\.\d+\.\d+$/);
    const [major, minor] = v.split(".").map(Number);
    expect(major > 12 || (major === 12 && minor >= 5)).toBe(true);
  });

  it("the check page contains no token-shaped or key-shaped string", () => {
    const text = read("check/check.ts") + read("check/index.html");
    expect(text).not.toMatch(/cbt_[0-9a-f]{32}_/);
    expect(text).not.toMatch(/AIza[0-9A-Za-z_-]{35}/);
  });
});
