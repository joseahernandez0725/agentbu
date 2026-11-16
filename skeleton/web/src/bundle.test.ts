// @vitest-environment node
// The Firebase SDK must load only when the owner acts on private capture, never with the app or the other screens.
import { build } from "vite";
import { describe, expect, it } from "vitest";
interface OutputChunk { type: "chunk"; fileName: string; code: string; imports: string[]; isEntry: boolean }
interface Output { output: { type: string }[] }
const SDK = /firebaseappcheck|recaptcha\/api\.js|generativelanguage|firebaseinstallations|firebase-heartbeat/;
describe("the production bundle", () => {
  it("keeps the Firebase SDK out of the entry chunk and of everything it imports at start-up", async () => {
    const result = (await build({
      logLevel: "silent",
      define: { "import.meta.env.VITE_BUSINESS_ID": JSON.stringify("demo") },
      build: { write: false, minify: false, outDir: "/tmp/contentbu-bundle-test" },
    })) as unknown as Output | Output[];
    const outputs = Array.isArray(result) ? result.flatMap((r) => r.output) : result.output;
    const chunks: OutputChunk[] = outputs.filter((o): o is OutputChunk => o.type === "chunk");
    const byName = new Map(chunks.map((c) => [c.fileName, c]));
    const entry = chunks.find((c) => c.isEntry)!;
    // Everything loaded statically from the entry.
    const loaded = new Set<string>();
    const walk = (c: OutputChunk) => {
      if (loaded.has(c.fileName)) return;
      loaded.add(c.fileName);
      for (const i of c.imports) if (byName.has(i)) walk(byName.get(i)!);
    };
    walk(entry);
    const sdkChunks = chunks.filter((c) => SDK.test(c.code)).map((c) => c.fileName);
    expect(sdkChunks.length).toBeGreaterThan(0); // the check can see the SDK at all
    for (const name of sdkChunks) expect(loaded.has(name), `${name} is loaded at start-up`).toBe(false);
  }, 120_000);
});
