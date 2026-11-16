// @vitest-environment node
import { describe, expect, it } from "vitest";
import { CaptureFlow, type SummarySetup } from "../src/flow";
import type { SendResult } from "../src/ports";
import { FakeDeviceModel, FakeRemote, FakeSend, FakeSummaryModel, FakeUi, ManualClock, MemoryStorage, flush, type SummaryScript } from "./fakes";

const TEXT = "The supplier sent the quote and the invoice for 3 rooms on 12 Mar.";
interface Opts {
  device?: FakeDeviceModel;
  script?: SummaryScript[];
  consent?: "on" | "off";
  remote?: FakeRemote | null;
  send?: SendResult | (() => Promise<SendResult>);
}
function make(o: Opts = {}) {
  const storage = new MemoryStorage();
  if (o.consent) storage.set("pc.cloud", o.consent);
  const model = new FakeSummaryModel(o.script);
  const remote = o.remote === undefined ? new FakeRemote() : o.remote;
  const clock = new ManualClock();
  const send = new FakeSend(o.send);
  const summary: SummarySetup = { model, remote, storage, clock };
  const flow = new CaptureFlow({ device: o.device ?? new FakeDeviceModel("available"), ui: new FakeUi(), summary, send, classifyTimeoutMs: 50 });
  return { flow, model, remote, storage, clock, send };
}

describe("a business text goes on to the summary by itself", () => {
  it("device summary: review with the Note, the original beside it, and the mode report", async () => {
    const { flow, model } = make({ script: [{ kind: "answer", text: "Quote and invoice for 3 rooms on 12 Mar." }] });
    await flow.check(TEXT, "https://example.com/a");
    await flow.settled();
    expect(flow.state).toEqual({ kind: "review", source: "device", reason: null, sendError: null });
    expect(flow.draft()).toEqual({ note: "Quote and invoice for 3 rooms on 12 Mar.", link: "https://example.com/a" });
    expect(flow.originalText()).toBe(TEXT);
    expect(flow.modeReport()).toEqual({ filter: "device-model", ownerDecided: false, fellBack: false, summary: "device" });
    expect(flow.ledger.snapshot()).toMatchObject({ summarizedOnDevice: 1, summarizedInCloud: 0 });
    expect(model.calls).toHaveLength(1);
  });
  it("without the model the Note is the trimmed original and no counter moves", async () => {
    const { flow, model } = make({ device: new FakeDeviceModel("unavailable"), remote: null });
    await flow.check(TEXT + " Quote and invoice.");
    await flow.settled();
    expect(flow.state).toMatchObject({ kind: "review", source: "original", reason: "no-model" });
    expect(flow.draft().note).toBe(TEXT + " Quote and invoice.");
    expect(flow.ledger.snapshot()).toMatchObject({ summarizedOnDevice: 0, summarizedInCloud: 0 });
    expect(model.calls).toHaveLength(0);
  });
  it("the owner's confirmation also goes on to the summary", async () => {
    const { flow } = make({ device: new FakeDeviceModel("unavailable"), remote: null });
    await flow.check("Interesting article about birds");
    expect(flow.state.kind).toBe("needs-owner");
    flow.ownerSays("business");
    await flow.settled();
    expect(flow.state.kind).toBe("review");
    expect(flow.modeReport()).toMatchObject({ filter: "basic-rules", ownerDecided: true, summary: "original" });
  });
  it("a personal text never reaches the summary", async () => {
    const { flow, model } = make({ device: new FakeDeviceModel("available", { kind: "answer", text: "personal" }) });
    await flow.check("my doctor changed my medication", "https://example.com/private");
    await flow.settled();
    expect(flow.state.kind).toBe("personal");
    expect(model.calls).toHaveLength(0);
    expect(flow.originalText()).toBe("");
    expect(flow.draft()).toEqual({ note: "", link: "" });
  });
  it("shows the running seconds and which model works", async () => {
    const { flow, clock } = make({ script: [{ kind: "hang" }] });
    await flow.check(TEXT);
    await flush();
    expect(flow.state).toEqual({ kind: "summarizing", asking: false });
    expect(flow.summaryMode).toBe("device");
    clock.advance(3000);
    expect(flow.summaryElapsed).toBe(3);
    clock.advance(57_000);
    await flow.settled();
    expect(flow.state).toMatchObject({ kind: "review", source: "original", reason: "timeout" });
    expect(clock.pending).toBe(0);
  });
  it("Cancel keeps the original as the Note", async () => {
    const { flow } = make({ script: [{ kind: "hang" }] });
    await flow.check(TEXT);
    await flush();
    flow.cancelSummary();
    await flow.settled();
    expect(flow.state).toMatchObject({ kind: "review", source: "original", reason: "cancelled" });
    expect(flow.draft().note).toBe(TEXT);
  });
  it("reset during the summary drops everything and ignores the late answer", async () => {
    const { flow, clock } = make({ script: [{ kind: "hang" }] });
    await flow.check(TEXT);
    await flush();
    flow.reset();
    await flow.settled();
    expect(flow.state.kind).toBe("idle");
    expect(flow.originalText()).toBe("");
    expect(flow.draft()).toEqual({ note: "", link: "" });
    expect(clock.pending).toBe(0);
  });
});

describe("the cloud question", () => {
  const phone = () => new FakeDeviceModel("unavailable");
  it("is asked once, at the moment a cloud summary is needed, and no model is called before the answer", async () => {
    const { flow, model, storage, remote } = make({ device: phone(), script: [{ kind: "answer", text: "Quote for 3 rooms on 12 Mar." }] });
    await flow.check(TEXT);
    await flow.settled();
    expect(flow.state).toEqual({ kind: "summarizing", asking: true });
    expect(model.calls).toHaveLength(0);
    expect(remote!.loads).toBe(0);
    flow.answerConsent(true);
    await flow.settled();
    expect(storage.get("pc.cloud")).toBe("on");
    expect(flow.state).toMatchObject({ kind: "review", source: "cloud" });
    expect(model.calls[0].request.mode).toBe("cloud");
    expect(flow.ledger.snapshot().summarizedInCloud).toBe(1);
    // The next capture does not ask again.
    flow.reset();
    await flow.check(TEXT);
    await flow.settled();
    expect(flow.state.kind).toBe("review");
  });
  it("declining is kept, the Note is the original, and nothing asks again", async () => {
    const { flow, model, storage } = make({ device: phone() });
    await flow.check(TEXT);
    await flow.settled();
    flow.answerConsent(false);
    await flow.settled();
    expect(storage.get("pc.cloud")).toBe("off");
    expect(flow.state).toMatchObject({ kind: "review", source: "original", reason: "no-model" });
    expect(model.calls).toHaveLength(0);
    flow.reset();
    await flow.check(TEXT);
    await flow.settled();
    expect(flow.state.kind).toBe("review"); // no question
  });
  it("asks first even where the region is closed; after a yes the region is read, the owner is told, and the original is kept", async () => {
    const { flow, model, remote } = make({ device: phone(), remote: new FakeRemote({ regionAllowed: false }) });
    await flow.check(TEXT);
    await flow.settled();
    expect(flow.state).toEqual({ kind: "summarizing", asking: true });
    expect(remote!.loads).toBe(0); // nothing read before the owner answers
    flow.answerConsent(true);
    await flow.settled();
    expect(remote!.loads).toBe(1);
    expect(flow.state).toMatchObject({ kind: "review", source: "original", reason: "region" });
    expect(flow.regionBlocked).toBe(true);
    expect(flow.draft().note).toBe(TEXT);
    expect(model.calls).toHaveLength(0);
  });
  it("Cancel while the question is on screen keeps the original", async () => {
    const { flow } = make({ device: phone() });
    await flow.check(TEXT);
    await flow.settled();
    flow.cancelSummary();
    expect(flow.state).toMatchObject({ kind: "review", source: "original", reason: "cancelled" });
  });
});

async function reviewedWith(result: SendResult) {
  const m = make({ script: [{ kind: "answer", text: "Quote for 3 rooms on 12 Mar." }], send: result });
  await m.flow.check(TEXT);
  await m.flow.settled();
  await m.flow.send("A note", "");
  return m;
}
describe("review and send", () => {
  async function reviewed(o: Opts = {}) {
    const m = make({ script: [{ kind: "answer", text: "Quote for 3 rooms on 12 Mar." }], ...o });
    await m.flow.check(TEXT, "https://example.com/a");
    await m.flow.settled();
    return m;
  }
  it("sends exactly the two fields, counts it, clears everything and shows the idea's title", async () => {
    const { flow, send } = await reviewed({ send: { kind: "saved", title: "Quote basics" } });
    await flow.send("My own wording of 12 Mar", "https://example.com/b");
    expect(send.payloads).toEqual([{ content: "My own wording of 12 Mar", source_url: "https://example.com/b", source_title: "" }]);
    expect(flow.state).toEqual({ kind: "sent", outcome: "saved", title: "Quote basics" });
    expect(flow.ledger.snapshot().sent).toBe(1);
    expect(flow.originalText()).toBe("");
    expect(flow.draft()).toEqual({ note: "", link: "" });
  });
  it("a server discard is shown as discarded and does not count as sent", async () => {
    const { flow } = await reviewed({ send: { kind: "discarded" } });
    await flow.send("A note", "");
    expect(flow.state).toEqual({ kind: "sent", outcome: "discarded", overrideAvailable: false, working: false, error: null });
    expect(flow.ledger.snapshot().sent).toBe(0);
  });
  it("an error keeps the Note and the edits, and the owner can try again", async () => {
    const { flow, send } = await reviewed({ send: { kind: "error", reason: "unreachable" } });
    await flow.send("Edited note", "https://example.com/c");
    expect(flow.state).toMatchObject({ kind: "review", sendError: "unreachable" });
    expect(flow.draft()).toEqual({ note: "Edited note", link: "https://example.com/c" });
    expect(flow.originalText()).toBe(TEXT);
    send.result = { kind: "saved", title: "Done" };
    await flow.send("Edited note", "https://example.com/c");
    expect(flow.state.kind).toBe("sent");
    expect(send.payloads).toHaveLength(2);
  });
  it("a thrown error from the port is a plain failure, not a crash", async () => {
    const { flow } = await reviewed({ send: async () => { throw new Error("boom"); } });
    await flow.send("A note", "");
    expect(flow.state).toMatchObject({ kind: "review", sendError: "unexpected" });
  });
  it.each([
    ["", "", "empty-note"],
    ["   \n", "", "empty-note"],
    ["A note", "ftp://example.com", "bad-link"],
    ["A note", "javascript:alert(1)", "bad-link"],
    ["A note", "https://example.com/a b", "bad-link"],
    ["A note", "not a link", "bad-link"],
    ["x".repeat(20_001), "", "note-too-long"],
  ])("fields %j and %j are refused with no request: %s", async (note, link, problem) => {
    const { flow, send } = await reviewed();
    await flow.send(note, link);
    expect(flow.state).toMatchObject({ kind: "review", sendError: problem });
    expect(send.payloads).toHaveLength(0);
  });
  it("one click makes one request even if the owner clicks again while it is in flight", async () => {
    let release!: (r: SendResult) => void;
    const { flow, send } = await reviewed({ send: () => new Promise<SendResult>((r) => { release = r; }) });
    const first = flow.send("A note", "");
    await flow.send("A note", "");
    await flow.send("A note again", "");
    expect(send.payloads).toHaveLength(1);
    expect(flow.state.kind).toBe("sending");
    release({ kind: "saved", title: "T" });
    await first;
    expect(flow.state.kind).toBe("sent");
  });
  it("without a send port the answer is 'not configured', and the Note stays", async () => {
    const flow = new CaptureFlow({ device: new FakeDeviceModel("unavailable"), ui: new FakeUi(), summary: { model: new FakeSummaryModel(), remote: null, storage: new MemoryStorage(), clock: new ManualClock() } });
    await flow.check(TEXT);
    await flow.settled();
    await flow.send("A note", "");
    expect(flow.state).toMatchObject({ kind: "review", sendError: "not-configured" });
  });
  it("reset while sending drops the late answer", async () => {
    let release!: (r: SendResult) => void;
    const { flow } = await reviewed({ send: () => new Promise<SendResult>((r) => { release = r; }) });
    const sending = flow.send("A note", "");
    flow.reset();
    release({ kind: "saved", title: "T" });
    await sending;
    expect(flow.state.kind).toBe("idle");
    expect(flow.ledger.snapshot().sent).toBe(0);
  });
  describe("owner override after a server discard (the PWA's channel)", () => {
    it("keeps the Note for the one choice, sends it again with the override, and counts it", async () => {
      const calls: (boolean | undefined)[] = [];
      let first = true;
      const port = { send: async (_p: unknown, o?: { ownerOverride?: boolean }) => { calls.push(o?.ownerOverride); const r: SendResult = first ? { kind: "discarded", overrideAvailable: true } : { kind: "saved", title: "Kept" }; first = false; return r; } };
      const m = make({ send: undefined });
      const flow = new CaptureFlow({ device: new FakeDeviceModel("unavailable"), ui: new FakeUi(), send: port as never, summary: { model: m.model, remote: null, storage: m.storage, clock: m.clock } });
      await flow.check(TEXT);
      await flow.settled();
      await flow.send("My note", "https://example.com/x");
      expect(flow.state).toMatchObject({ kind: "sent", outcome: "discarded", overrideAvailable: true });
      expect(flow.ledger.snapshot().sent).toBe(0);
      expect(flow.originalText()).toBe("");
      await flow.sendOverride();
      expect(calls).toEqual([undefined, true]);
      expect(flow.state).toEqual({ kind: "sent", outcome: "saved", title: "Kept" });
      expect(flow.ledger.snapshot().sent).toBe(1);
      expect(flow.draft()).toEqual({ note: "", link: "" });
    });
    it("does nothing where no override is offered, and keeps the choice after a failure", async () => {
      const { flow } = await reviewedWith({ kind: "discarded" });
      await flow.sendOverride();
      expect(flow.state).toMatchObject({ outcome: "discarded", overrideAvailable: false });
    });
  });
});
