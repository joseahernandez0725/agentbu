// @vitest-environment node
import { describe, expect, it } from "vitest";
import { CaptureFlow, TRANSITIONS, type FlowKind } from "../src/flow";
import { FakeDeviceModel, FakeUi } from "./fakes";

const kinds = Object.keys(TRANSITIONS) as FlowKind[];
const entries = (to: FlowKind) => kinds.filter((from) => TRANSITIONS[from].includes(to));

describe("transition table", () => {
  it("only a business verdict or an owner confirmation can reach the next steps", () => {
    expect(entries("ready").sort()).toEqual(["filtering", "needs-owner", "personal"]);
    expect(entries("summarizing")).toEqual(["ready"]);
    expect(entries("review").sort()).toEqual(["sending", "summarizing"]);
    expect(entries("sending")).toEqual(["review"]);
    expect(entries("sent")).toEqual(["sending"]);
  });
  it("every state has an exit", () => {
    for (const k of kinds) expect(TRANSITIONS[k].length).toBeGreaterThan(0);
  });
  it("every state is reachable from idle", () => {
    const seen = new Set<FlowKind>(["idle"]);
    const queue: FlowKind[] = ["idle"];
    while (queue.length) for (const next of TRANSITIONS[queue.shift()!]) if (!seen.has(next)) { seen.add(next); queue.push(next); }
    expect([...seen].sort()).toEqual([...kinds].sort());
  });
});

function make(device = new FakeDeviceModel()) {
  const ui = new FakeUi();
  const flow = new CaptureFlow({ device, ui, classifyTimeoutMs: 50 });
  return { flow, ui, device };
}

describe("flow", () => {
  it("a personal verdict from the device clears the field, counts it, and offers the override", async () => {
    const { flow, ui } = make(new FakeDeviceModel("available", { kind: "answer", text: "personal" }));
    ui.value = "something private";
    await flow.check("something private");
    expect(flow.state).toEqual({ kind: "personal", mode: "device-model", fellBack: false });
    expect(ui.value).toBe("");
    expect(flow.ledger.snapshot().discardedOnDevice).toBe(1);
    expect(flow.businessText()).toBe("");
    flow.overrideBusiness();
    expect(flow.state).toMatchObject({ kind: "ready", mode: "device-model", ownerDecided: true });
    expect(flow.businessText()).toBe("something private");
  });

  it("a business verdict from the device is ready, not decided by the owner", async () => {
    const { flow } = make();
    await flow.check("a quote for a repaint");
    expect(flow.state).toEqual({ kind: "ready", mode: "device-model", ownerDecided: false, fellBack: false });
    expect(flow.modeReport()).toEqual({ filter: "device-model", ownerDecided: false, fellBack: false });
  });

  it("without a model the simple rules decide, and unsure asks the owner", async () => {
    const { flow, device } = make(new FakeDeviceModel("unavailable"));
    await flow.check("Interesting article about birds");
    expect(flow.state.kind).toBe("needs-owner");
    expect(device.classifyCalls).toHaveLength(0);
    expect(flow.businessText()).toBe("");
    flow.ownerSays("business");
    expect(flow.state).toMatchObject({ kind: "ready", mode: "basic-rules", ownerDecided: true });
  });

  it("the owner can say personal after an unsure question: the text is dropped", async () => {
    const { flow, ui } = make(new FakeDeviceModel("unavailable"));
    await flow.check("Interesting article about birds");
    flow.ownerSays("personal");
    expect(flow.state.kind).toBe("personal");
    expect(ui.clears).toBe(1);
    expect(flow.ledger.snapshot().discardedOnDevice).toBe(1);
  });

  it("a model failure falls back to the rules and says so", async () => {
    const { flow } = make(new FakeDeviceModel("available", { kind: "throw" }));
    await flow.check("The supplier sent the quote and the invoice");
    expect(flow.state).toEqual({ kind: "ready", mode: "basic-rules", ownerDecided: false, fellBack: true });
  });

  it("a hanging model falls back after the timeout", async () => {
    const { flow } = make(new FakeDeviceModel("available", { kind: "hang" }));
    await flow.check("Interesting article about birds");
    expect(flow.state).toEqual({ kind: "needs-owner", fellBack: true });
  });

  it("downloadable and downloading use the rules and never call the device", async () => {
    for (const s of ["downloadable", "downloading"] as const) {
      const { flow, device } = make(new FakeDeviceModel(s));
      await flow.check("Interesting article about birds");
      expect(flow.state.kind).toBe("needs-owner");
      expect(device.classifyCalls).toHaveLength(0);
    }
  });

  it("downloading the model reports progress and refreshes the state", async () => {
    const { flow, device } = make(new FakeDeviceModel("downloadable"));
    const seen: (number | null)[] = [];
    flow.subscribe(() => seen.push(flow.downloadProgress));
    await flow.downloadModel();
    expect(device.downloads).toBe(1);
    expect(flow.deviceState).toBe("available");
    expect(seen).toContain(0.5);
    expect(flow.downloadProgress).toBeNull();
  });

  it("reset drops the text, and a late answer from an old check is ignored", async () => {
    const { flow } = make(new FakeDeviceModel("available", { kind: "hang" }));
    const pending = flow.check("Interesting article about birds");
    flow.reset();
    await pending;
    expect(flow.state.kind).toBe("idle");
    expect(flow.businessText()).toBe("");
  });

  it("ignores a second check while one runs and an empty text", async () => {
    const { flow, device } = make();
    await flow.check("   ");
    expect(flow.state.kind).toBe("idle");
    const first = flow.check("a quote");
    await flow.check("another");
    await first;
    expect(device.classifyCalls).toHaveLength(1);
  });

  it("a failing availability check is read as unavailable", async () => {
    const { flow } = make(new FakeDeviceModel("available", { kind: "answer", text: "business" }, true));
    await flow.check("Interesting article about birds");
    expect(flow.deviceState).toBe("unavailable");
    expect(flow.state.kind).toBe("needs-owner");
  });
});
