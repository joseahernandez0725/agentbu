// @vitest-environment jsdom
// Feature: hybrid-capture, Property H2: No filter, no cloud
import fc from "fast-check";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { localVerdict } from "../src/filter/localRules";
import { CaptureFlow } from "../src/flow";
import type { DeviceState } from "../src/types";
import { FakeDeviceModel, FakeUi, SpyNetwork, type Behaviour } from "./fakes";
import { BUSINESS_EN, PERSONAL_ES, UNSURE_EN } from "./examples";

const net = new SpyNetwork();
beforeEach(() => net.install());
afterEach(() => net.uninstall());

const stateArb = fc.constantFrom<DeviceState>("available", "downloadable", "downloading", "unavailable");
const behaviourArb: fc.Arbitrary<Behaviour> = fc.oneof(
  fc.constantFrom<Behaviour>(
    { kind: "answer", text: "business" }, { kind: "answer", text: "personal" }, { kind: "answer", text: '"business"' },
    { kind: "answer", text: "I think it is business" }, { kind: "answer", text: "" }, { kind: "throw" }, { kind: "hang" },
  ),
);
const textArb = fc.oneof(
  fc.constantFrom(...BUSINESS_EN, ...PERSONAL_ES, ...UNSURE_EN),
  fc.string({ minLength: 1, maxLength: 200 }).filter((t) => t.trim().length > 0),
);
const ownerArb = fc.constantFrom<"business" | "personal" | "none">("business", "personal", "none");

describe("H2: no filter, no cloud", () => {
  it("never classifies outside the device model and never lets text go on without a verdict or the owner", async () => {
    await fc.assert(
      fc.asyncProperty(stateArb, behaviourArb, fc.boolean(), textArb, ownerArb, async (state, behaviour, stateThrows, text, owner) => {
        net.calls.length = 0;
        const device = new FakeDeviceModel(state, behaviour, stateThrows);
        const flow = new CaptureFlow({ device, ui: new FakeUi(), classifyTimeoutMs: 5 });
        await flow.check(text);

        // The model is asked only when it is available, and only to classify through the device port.
        for (const call of device.classifyCalls) expect(call.stateAtCall).toBe("available");
        if (state !== "available" || stateThrows) expect(device.classifyCalls).toHaveLength(0);

        // Expected verdict: a valid device answer, else the simple rules.
        const deviceVerdict =
          state === "available" && !stateThrows && behaviour.kind === "answer" && ["business", "personal", '"business"'].includes(behaviour.text)
            ? behaviour.text.replaceAll('"', "")
            : null;
        const expected = deviceVerdict ?? localVerdict(text);
        const expectedKind = expected === "personal" ? "personal" : expected === "business" ? "ready" : "needs-owner";
        expect(flow.state.kind).toBe(expectedKind);

        // Text is available for the next step only after a business verdict or the owner's confirmation.
        if (expectedKind === "needs-owner") {
          expect(flow.businessText()).toBe("");
          if (owner === "none") expect(flow.state.kind).toBe("needs-owner");
          if (owner === "business") { flow.ownerSays("business"); expect(flow.businessText()).toBe(text); }
          if (owner === "personal") { flow.ownerSays("personal"); expect(flow.businessText()).toBe(""); }
        }
        if (expectedKind === "personal") expect(flow.businessText()).toBe("");
        if (expectedKind === "ready") expect(flow.businessText()).toBe(text);

        // Nothing reached any network, whatever the model did.
        expect(net.calls).toHaveLength(0);
      }),
      { numRuns: 200 },
    );
  });

  it("with the rules unsure and no owner answer, nothing is sent after any amount of time", async () => {
    const flow = new CaptureFlow({ device: new FakeDeviceModel("unavailable"), ui: new FakeUi() });
    await flow.check("Interesting article about birds");
    await new Promise((r) => setTimeout(r, 50));
    expect(flow.state.kind).toBe("needs-owner");
    expect(flow.businessText()).toBe("");
    expect(net.calls).toHaveLength(0);
  });
});
