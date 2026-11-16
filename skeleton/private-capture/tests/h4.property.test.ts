// @vitest-environment node
// Feature: hybrid-capture, Property H4: The mode shown is the mode used
// What the screen reports (the ModeReport) is compared with the call log of the fakes, never with what was requested.
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { CaptureFlow } from "../src/flow";
import { modeLine } from "../src/modeLine";
import { en } from "../src/strings";
import type { DeviceState } from "../src/types";
import { FakeDeviceModel, FakeRemote, FakeSummaryModel, FakeUi, ManualClock, MemoryStorage, type Behaviour, type SummaryScript } from "./fakes";

const stateArb = fc.constantFrom<DeviceState>("available", "downloadable", "downloading", "unavailable");
const verdictArb = fc.constantFrom<Behaviour>(
  { kind: "answer", text: "business" }, { kind: "answer", text: '"business"' }, { kind: "answer", text: "personal" },
  { kind: "answer", text: "maybe business" }, { kind: "throw" }, { kind: "hang" },
);
const scriptArb: fc.Arbitrary<SummaryScript> = fc.constantFrom<SummaryScript>(
  { kind: "answer", text: "A short note." },
  { kind: "answer", text: "A short note.", ranOn: "cloud" },
  { kind: "answer", text: "A short note.", ranOn: "device" },
  { kind: "answer", text: "A note with 999." },
  { kind: "throw" },
);
const consentArb = fc.constantFrom<"on" | "off" | undefined>("on", "off", undefined);
const BUSINESS = "The supplier sent the quote and the invoice for the order.";

describe("H4: the mode shown is the mode used", () => {
  it("the filter and the summary source match the call log, including failure then fallback", async () => {
    await fc.assert(
      fc.asyncProperty(
        stateArb, verdictArb, fc.array(scriptArb, { minLength: 1, maxLength: 3 }), consentArb, fc.boolean(), fc.boolean(),
        async (state, verdict, script, consent, regionAllowed, ownerSaysYes) => {
          const device = new FakeDeviceModel(state, verdict);
          const model = new FakeSummaryModel(script);
          const storage = new MemoryStorage();
          if (consent) storage.set("pc.cloud", consent);
          const flow = new CaptureFlow({
            device, ui: new FakeUi(), classifyTimeoutMs: 5,
            summary: { model, remote: new FakeRemote({ regionAllowed }), storage, clock: new ManualClock() },
          });
          await flow.check(BUSINESS);
          await flow.settled();
          if (flow.state.kind === "personal") flow.overrideBusiness();
          await flow.settled();
          if (flow.state.kind === "needs-owner") flow.ownerSays("business");
          await flow.settled();
          if (flow.state.kind === "summarizing" && flow.state.asking) flow.answerConsent(ownerSaysYes);
          await flow.settled();
          expect(flow.state.kind).toBe("review");
          const report = flow.modeReport()!;

          // Filter: the device model only when it was available AND it returned a valid answer.
          const validAnswer = verdict.kind === "answer" && ["business", '"business"', "personal"].includes(verdict.text);
          const deviceDecided = state === "available" && validAnswer;
          expect(report.filter).toBe(deviceDecided ? "device-model" : "basic-rules");
          expect(report.fellBack).toBe(state === "available" && !validAnswer);
          // The call log agrees: the model was asked exactly when the state allowed it.
          expect(device.classifyCalls.length).toBe(state === "available" ? 1 : 0);
          const overridden = deviceDecided && verdict.kind === "answer" && verdict.text === "personal";
          if (overridden) expect(report.ownerDecided).toBe(true);

          // Summary source: where the answer that became the Note actually ran; `original` when no answer was used.
          const { note } = flow.draft();
          const used = model.answers.find((a) => a !== null && a.text.trim() === note) ?? null;
          expect(report.summary).toBe(used ? used.ranOn : "original");
          if (!used) expect(note).toBe(BUSINESS);
          // The line on screen says the same thing.
          const line = modeLine(en, report);
          expect(line.includes(en.summarizedDevice)).toBe(report.summary === "device");
          expect(line.includes(en.summarizedCloud)).toBe(report.summary === "cloud");
          expect(line.includes(en.modeDevice)).toBe(report.filter === "device-model");
          expect(line.includes(en.modeRules)).toBe(report.filter === "basic-rules");
          expect(line.includes(en.modeFellBack)).toBe(report.fellBack);
          // A cloud summary needs the owner's yes and the device not ready.
          if (report.summary === "cloud") expect(state !== "available" && (consent === "on" || ownerSaysYes)).toBe(true);
          if (state === "available") expect(model.calls.every((c) => c.request.mode === "device")).toBe(true);
        },
      ),
      { numRuns: 300 },
    );
  });
  it("a filter that fails midway changes what is shown", async () => {
    const flow = new CaptureFlow({ device: new FakeDeviceModel("available", { kind: "throw" }), ui: new FakeUi() });
    await flow.check(BUSINESS);
    expect(modeLine(en, flow.modeReport()!)).toContain(en.modeFellBack);
    const ok = new CaptureFlow({ device: new FakeDeviceModel("available"), ui: new FakeUi() });
    await ok.check(BUSINESS);
    expect(modeLine(en, ok.modeReport()!)).not.toContain(en.modeFellBack);
  });
});
