// @vitest-environment jsdom
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { CaptureFlow } from "../src/flow";
import { en } from "../src/strings";
import { mountApp } from "../page/view";
import { FakeDeviceModel } from "./fakes";

let root: HTMLElement;
beforeEach(() => { document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!; });
afterEach(() => { document.body.innerHTML = ""; });

const $ = (sel: string) => root.querySelector(sel) as HTMLElement;
const tick = () => new Promise((r) => setTimeout(r, 0));
const byText = (text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent === text) as HTMLButtonElement;

function mount(device: FakeDeviceModel, setupNote: string | null = null) {
  const flow = new CaptureFlow({
    device,
    ui: { clearText: () => { ($("#text") as HTMLTextAreaElement).value = ""; } },
    classifyTimeoutMs: 20,
  });
  const view = mountApp(root, { flow, strings: en, setupNote, copy: async () => {} });
  return { flow, view };
}
async function check(text: string) {
  ($("#text") as HTMLTextAreaElement).value = text;
  ($("form") as HTMLFormElement).requestSubmit();
  await tick(); await tick();
}

describe("basic mode screen", () => {
  it("says what this computer will do, and shows an empty ledger", async () => {
    mount(new FakeDeviceModel("unavailable"));
    await tick();
    expect($("#status").textContent).toBe(en.deviceUnavailable);
    expect($("#ledger").textContent).toContain(en.ledgerEmpty);
    expect(root.textContent).toContain(en.tagline);
  });

  it("a business text goes to ready with the note, the mode line and Copy note", async () => {
    mount(new FakeDeviceModel("unavailable"));
    await check("The contractor sent the quote and the invoice.");
    expect(($("#note") as HTMLTextAreaElement).value).toBe("The contractor sent the quote and the invoice.");
    expect($(".mode").textContent).toBe("Checked by simple rules on this computer.");
    expect(root.textContent).toContain(en.readyBasic);
    expect(byText(en.copyNote)).toBeTruthy();
    expect(($("#text") as HTMLTextAreaElement).readOnly).toBe(true);
  });

  it("an unsure text asks the owner, who answers yes", async () => {
    mount(new FakeDeviceModel("unavailable"));
    await check("Interesting article about birds");
    expect($("h2").textContent).toBe(en.askTitle);
    byText(en.askYes).click();
    expect($(".mode").textContent).toBe("Checked by simple rules on this computer. You decided.");
  });

  it("a personal text is dropped, the field is empty, the ledger counts it, and the owner can override", async () => {
    mount(new FakeDeviceModel("unavailable"));
    await check("My doctor changed my medication");
    expect(root.textContent).toContain(en.personalTitle);
    expect(($("#text") as HTMLTextAreaElement).value).toBe("");
    expect($("#ledger").textContent).toContain("1");
    expect(root.textContent).not.toContain("medication");
    byText(en.forMyBusiness).click();
    expect(($("#note") as HTMLTextAreaElement).value).toBe("My doctor changed my medication");
  });

  it("start over empties the fields and goes back to the start", async () => {
    mount(new FakeDeviceModel("unavailable"));
    await check("My doctor changed my medication");
    byText(en.startOver).click();
    expect(($("#text") as HTMLTextAreaElement).readOnly).toBe(false);
    expect(root.querySelector(".state")).toBeNull();
  });

  it("shows a plain sentence when there is no Firebase setup", async () => {
    mount(new FakeDeviceModel("unavailable"), en.noModelSetup);
    await tick();
    expect($("#status").textContent).toBe(en.noModelSetup);
  });

  it("the model path says so, and a model failure says it fell back and offers to try again", async () => {
    mount(new FakeDeviceModel("available", { kind: "answer", text: "business" }));
    await check("Interesting article about birds");
    expect($(".mode").textContent).toBe("Checked by the model on this computer.");
    document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!;
    mount(new FakeDeviceModel("available", { kind: "throw" }));
    await check("Interesting article about birds");
    expect($(".mode").textContent).toContain(en.modeFellBack);
    expect(byText(en.tryModelAgain)).toBeTruthy();
  });
});

describe("model states", () => {
  it("downloadable shows the download button, then progress, then the model is ready", async () => {
    const { flow } = mount(new FakeDeviceModel("downloadable"));
    await tick();
    expect($("#status").textContent).toBe(en.deviceDownloadable);
    byText(en.downloadButton).click();
    await tick();
    expect(flow.deviceState).toBe("available");
    expect($("#status").textContent).toBe(en.deviceAvailable);
    expect(root.querySelector("progress")).toBeNull();
  });
  it("downloading keeps working in basic mode", async () => {
    mount(new FakeDeviceModel("downloading"));
    await tick();
    expect($("#status").textContent).toBe(en.deviceDownloading);
    await check("The contractor sent the quote and the invoice.");
    expect($(".mode").textContent).toBe("Checked by simple rules on this computer.");
  });
});

describe("safety of the screen", () => {
  it("pasted markup is shown as text, never as HTML", async () => {
    mount(new FakeDeviceModel("unavailable"));
    await check("quote invoice <img src=x onerror=alert(1)> <b>bold</b>");
    expect(root.querySelector("img")).toBeNull();
    expect(root.querySelector("b")).toBeNull();
  });
  it("the view never uses innerHTML", () => {
    expect(readFileSync("page/view.ts", "utf8")).not.toMatch(/innerHTML|insertAdjacentHTML|outerHTML/);
  });
});
