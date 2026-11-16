// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { en } from "../src/strings";
import type { SendResult } from "../src/ports";
import { FakeDeviceModel, FakeRemote, MemoryStorage } from "./fakes";
import { harness, settle, tick } from "./harness";

afterEach(() => { document.body.innerHTML = ""; });
const TEXT = "The supplier sent the quote and the invoice for 3 rooms on 12 Mar.";
const field = (el: HTMLElement) => el as HTMLTextAreaElement & HTMLInputElement;

describe("review screen", () => {
  it("shows the Note and the link editable, the original beside them read only, and what ran", async () => {
    const h = harness({ script: [{ kind: "answer", text: "Quote and invoice, 3 rooms, 12 Mar." }] });
    await h.check(TEXT, "https://example.com/a");
    expect(h.$("h2").textContent).toBe(en.reviewTitle);
    expect(field(h.$("#note")).value).toBe("Quote and invoice, 3 rooms, 12 Mar.");
    expect(field(h.$("#note")).disabled).toBe(false);
    expect(field(h.$("#review-link")).value).toBe("https://example.com/a");
    expect(field(h.$("#original")).value).toBe(TEXT);
    expect(field(h.$("#original")).readOnly).toBe(true);
    expect((h.$("details") as HTMLDetailsElement).open).toBe(true);
    expect(h.$(".mode").textContent).toBe("Checked by the model on this computer. Summarized on this computer.");
    expect(h.byText(en.send)).toBeTruthy();
    expect(h.root.textContent).not.toContain(en.noteIsOriginal["no-model"]);
  });
  it("without the model the Note is the original and says why", async () => {
    const h = harness({ device: new FakeDeviceModel("unavailable"), remote: null });
    await h.check(TEXT + " Quote and invoice.");
    expect(field(h.$("#note")).value).toBe(TEXT + " Quote and invoice.");
    expect(h.root.textContent).toContain(en.noteIsOriginal["no-model"]);
    expect(h.$(".mode").textContent).toBe("Checked by simple rules on this computer.");
    expect(h.byText(en.copyNote)).toBeTruthy(); // Copy note still works with no backend
    expect(h.root.querySelector(".problem")).toBeNull(); // basic mode is a finished screen, not an error
  });
  it("the cloud summary says so", async () => {
    const h = harness({ device: new FakeDeviceModel("unavailable"), consent: "on", script: [{ kind: "answer", text: "A quote for 3 rooms." }] });
    await h.check(TEXT);
    expect(h.$(".mode").textContent).toContain(en.summarizedCloud);
  });
  it("the original is shown as text, never as HTML", async () => {
    const h = harness({ device: new FakeDeviceModel("unavailable"), remote: null });
    await h.check("quote invoice <img src=x onerror=alert(1)> <b>bold</b>");
    expect(h.root.querySelector("img")).toBeNull();
    expect(h.root.querySelector("b")).toBeNull();
  });
});

describe("summarizing", () => {
  it("shows what is happening and a Cancel that keeps the original", async () => {
    const h = harness({ script: [{ kind: "hang" }] });
    await h.check(TEXT, "", false);
    expect(h.root.textContent).toContain(en.summarizingDevice);
    expect(h.root.textContent).toContain(en.summaryElapsed(0));
    h.byText(en.cancelSummary).click();
    await settle(h.flow);
    expect(field(h.$("#note")).value).toBe(TEXT);
    expect(h.root.textContent).toContain(en.noteIsOriginal["cancelled"]);
  });
});

describe("the cloud question", () => {
  it("is explained in plain words and asked once", async () => {
    const h = harness({ device: new FakeDeviceModel("unavailable"), script: [{ kind: "answer", text: "A quote for 3 rooms." }] });
    await h.check(TEXT);
    const text = h.root.textContent!;
    for (const part of [en.consentTitle, en.consentWhat, en.consentTo, en.consentTerms, en.consentRegion, en.consentChange]) expect(text).toContain(part);
    expect(h.model.calls).toHaveLength(0);
    h.byText(en.consentAllow).click();
    await settle(h.flow);
    expect(h.storage.get("pc.cloud")).toBe("on");
    expect(h.$(".mode").textContent).toContain(en.summarizedCloud);
  });
  it("Not now keeps the original and remembers the answer", async () => {
    const h = harness({ device: new FakeDeviceModel("unavailable") });
    await h.check(TEXT);
    h.byText(en.consentDecline).click();
    await settle(h.flow);
    expect(h.storage.get("pc.cloud")).toBe("off");
    expect(h.model.calls).toHaveLength(0);
    expect(field(h.$("#note")).value).toBe(TEXT);
  });
});

describe("send", () => {
  const sendWith = (result: SendResult | (() => Promise<SendResult>)) => ({ send: async () => (typeof result === "function" ? result() : result) });
  it("a saved idea is confirmed with its title, the fields are empty and the counter moves", async () => {
    const h = harness({ send: sendWith({ kind: "saved", title: "Quarterly taxes" }) });
    await h.check(TEXT, "https://example.com/a");
    h.byText(en.send).click();
    await settle(h.flow);
    expect(h.root.textContent).toContain(en.sentTitle("Quarterly taxes"));
    expect(field(h.$("#text")).value).toBe("");
    expect(field(h.$("#link")).value).toBe("");
    expect(h.$("#ledger").textContent).toContain(en.ledgerSent);
    expect(h.root.querySelector("#note")).toBeNull();
  });
  it("a server discard is shown as such and does not move the sent counter", async () => {
    const h = harness({ send: sendWith({ kind: "discarded" }) });
    await h.check(TEXT);
    h.byText(en.send).click();
    await settle(h.flow);
    expect(h.root.textContent).toContain(en.sentDiscarded);
    expect(h.flow.ledger.snapshot().sent).toBe(0);
  });
  it.each(["unauthorized", "forbidden", "rate-limited", "invalid", "unreachable", "not-configured"] as const)(
    "the failure %s is a plain sentence and the Note stays, edits included", async (reason) => {
      const h = harness({ send: sendWith({ kind: "error", reason }) });
      await h.check(TEXT);
      h.type(h.$("#note"), "My edited note");
      h.byText(en.send).click();
      await settle(h.flow);
      expect(h.$(".problem").textContent).toBe(en.sendError[reason]);
      expect(field(h.$("#note")).value).toBe("My edited note");
      expect(field(h.$("#original")).value).toBe(TEXT);
      expect(h.byText(en.send).disabled).toBe(false); // the owner can try again
    });
  it("an empty note or a bad link is refused on the spot, with no request", async () => {
    let requests = 0;
    const h = harness({ send: { send: async () => { requests += 1; return { kind: "saved", title: "x" }; } } });
    await h.check(TEXT);
    h.type(h.$("#note"), "  ");
    h.byText(en.send).click();
    await settle(h.flow);
    expect(h.$(".problem").textContent).toBe(en.sendError["empty-note"]);
    h.type(h.$("#note"), "A note");
    h.type(h.$("#review-link"), "ftp://example.com");
    h.byText(en.send).click();
    await settle(h.flow);
    expect(h.$(".problem").textContent).toBe(en.sendError["bad-link"]);
    expect(requests).toBe(0);
  });
  it("the Send button is disabled while a send is in progress", async () => {
    let release!: (r: SendResult) => void;
    const h = harness({ send: sendWith(() => new Promise<SendResult>((r) => { release = r; })) });
    await h.check(TEXT);
    h.byText(en.send).click();
    await tick();
    expect(h.byText(en.sending).disabled).toBe(true);
    expect(field(h.$("#note")).disabled).toBe(true);
    release({ kind: "saved", title: "T" });
    await settle(h.flow);
    expect(h.root.textContent).toContain(en.sentTitle("T"));
  });
});

describe("settings", () => {
  it("saves the address and the token, never shows the token again, and clears both", async () => {
    const h = harness({ defaultBackend: "http://localhost:8101" });
    const settings = h.$("#settings");
    expect(settings).toBeTruthy();
    expect(field(h.$("#backend")).value).toBe("http://localhost:8101");
    expect(field(h.$("#token")).type).toBe("password");
    h.type(h.$("#backend"), "https://api.example.com/");
    h.type(h.$("#token"), "secret-token-value");
    h.byText(en.settingsSave).click();
    expect(h.storage.get("pc.backend")).toBe("https://api.example.com");
    expect(h.storage.get("pc.token")).toBe("secret-token-value");
    expect(field(h.$("#token")).value).toBe(""); // never shown again
    expect(h.$("#token-state").textContent).toBe(en.tokenSaved);
    expect(h.root.textContent).not.toContain("secret-token-value");
    h.byText(en.settingsClear).click();
    expect(h.storage.get("pc.token")).toBeNull();
    expect(h.storage.get("pc.backend")).toBeNull();
    expect(h.$("#token-state").textContent).toBe("");
  });
  it("refuses an address that is not http or https", async () => {
    const h = harness();
    h.type(h.$("#backend"), "api.example.com");
    h.byText(en.settingsSave).click();
    expect(h.$("#settings-feedback").textContent).toBe(en.backendInvalid);
    expect(h.storage.get("pc.backend")).toBeNull();
  });
  it("the cloud switch is off by default and writes the owner's answer", async () => {
    const h = harness();
    const cloud = field(h.$("#cloud-switch"));
    expect(cloud.checked).toBe(false);
    cloud.checked = true;
    cloud.dispatchEvent(new Event("change"));
    expect(h.storage.get("pc.cloud")).toBe("on");
    cloud.checked = false;
    cloud.dispatchEvent(new Event("change"));
    expect(h.storage.get("pc.cloud")).toBe("off");
  });
  it("where the region parameter is closed the switch is disabled and says why", async () => {
    const h = harness({ device: new FakeDeviceModel("unavailable"), remote: new FakeRemote({ regionAllowed: false }), storage: new MemoryStorage() });
    await h.check(TEXT);
    h.byText(en.consentAllow).click();
    await settle(h.flow);
    expect(h.root.textContent).toContain(en.noteIsOriginal.region);
    expect(field(h.$("#cloud-switch")).disabled).toBe(true);
    expect(h.$("#cloud-note").textContent).toBe(en.cloudUnavailable);
  });
});
