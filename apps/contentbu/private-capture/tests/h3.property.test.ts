// @vitest-environment node
// Feature: hybrid-capture, Property H3: Honest summary
// The oracle is written from the rule, not from the implementation: the Note has every number (as written) of the original, or it is the
// trimmed original and the report says `original`; and at most two summary calls happen per capture.
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { CaptureFlow } from "../src/flow";
import { FakeDeviceModel, FakeRemote, FakeSummaryModel, FakeUi, ManualClock, MemoryStorage, type SummaryScript } from "./fakes";

const NUMBER = /[0-9]+(?:[.,][0-9]+)*/g;
const numbersOf = (t: string) => new Set(t.match(NUMBER) ?? []);
const POOL = ["1,200", "1.200", "2.5", "15%", "05", "5", "$1,000", "12", "3", "0", "100", "7,5", "2026"];
const WORDS = ["quote", "invoice", "the", "supplier", "repaint", "rooms", "three", "twelve", "due", "on", "Mar", "price", "covers", "prep"];
const piece = fc.oneof(fc.constantFrom(...WORDS), fc.constantFrom(...POOL));
const textArb = fc.array(piece, { minLength: 3, maxLength: 40 }).map((p) => p.join(" ") + ".");
const summaryArb = fc.array(piece, { minLength: 0, maxLength: 20 }).map((p) => p.join(" "));
const stepArb: fc.Arbitrary<SummaryScript> = fc.oneof(
  { weight: 6, arbitrary: summaryArb.map((text): SummaryScript => ({ kind: "answer", text })) },
  { weight: 1, arbitrary: fc.constant<SummaryScript>({ kind: "throw" }) },
  { weight: 1, arbitrary: fc.constant<SummaryScript>({ kind: "answer", text: "" }) },
);

describe("H3: honest summary", () => {
  it("the Note has no number the original lacks, or it is the trimmed original; at most two calls", async () => {
    await fc.assert(
      fc.asyncProperty(textArb, fc.array(stepArb, { minLength: 1, maxLength: 3 }), async (text, script) => {
        const model = new FakeSummaryModel(script);
        const flow = new CaptureFlow({
          device: new FakeDeviceModel("available"),
          ui: new FakeUi(),
          summary: { model, remote: new FakeRemote(), storage: new MemoryStorage(), clock: new ManualClock() },
        });
        await flow.check(text);
        await flow.settled();
        expect(flow.state.kind).toBe("review");
        const { note } = flow.draft();
        const report = flow.modeReport()!;
        expect(model.calls.length).toBeLessThanOrEqual(2);
        if (report.summary === "original") {
          expect(note).toBe(text.trim()); // short texts: the trimmed original is the text itself
        } else {
          expect(report.summary).toBe("device");
          const known = numbersOf(text);
          for (const n of numbersOf(note)) expect(known.has(n)).toBe(true);
          expect(note.length).toBeGreaterThan(0);
          // It really is what the model said (trimmed), not something else.
          expect(model.answers.some((a) => a !== null && a.text.trim() === note)).toBe(true);
        }
        // Oracle for the other direction: when some attempt was fully honest, one of the first two is used.
        const honest = (t: string) => t.trim() !== "" && [...numbersOf(t)].every((n) => numbersOf(text).has(n));
        const first = model.answers[0];
        if (first && honest(first.text)) expect(report.summary).toBe("device");
      }),
      { numRuns: 300 },
    );
  });
});
