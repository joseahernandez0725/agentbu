// The hosted demo (hybrid contest): what a judge sees on the first screen of the transactions page, with and without the on-device
// model, the links between the two pages, and the labels of where each answer came from. Fakes only; no request is made.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { en } from "../page/strings.tx.en";
import { es } from "../page/strings.tx.es";
import { LANG_KEY, mountTransactions } from "../page/transactions";
import { en as captureEn } from "../src/strings";
import { FakeTransactionModel, MemoryStorage, SpyNetwork } from "./fakes";
import { harness } from "./harness";

let root: HTMLElement;
let store: MemoryStorage;
let net: SpyNetwork;
beforeEach(() => { document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!; store = new MemoryStorage(); net = new SpyNetwork(); net.install(); });
afterEach(() => { net.uninstall(); history.replaceState(null, "", "/"); });
const text = () => root.textContent ?? "";
const click = (sel: string) => (root.querySelector(sel) as HTMLElement).click();
const flush = () => new Promise((r) => setTimeout(r, 0));

describe("the first screen, for a judge with no bank file", () => {
  it("shows the example button before the file chooser, with a line saying what the example is", async () => {
    mountTransactions(root, { storage: store, model: null });
    const example = root.querySelector("#tx-example")!;
    const file = root.querySelector("#tx-file")!;
    expect(example.textContent).toBe(en.useExample);
    expect(example.compareDocumentPosition(file) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(root.querySelector("#tx-example-note")!.textContent).toBe(en.exampleNote);
    expect(en.exampleNote).toMatch(/invented/);
    expect(es.exampleNote).toMatch(/inventado/);
  });

  it("without the on-device model it says so on the first screen: the page still works, nothing is sent, and how to turn the model on", async () => {
    mountTransactions(root, { storage: store, model: null });
    await vi.waitFor(() => expect(root.querySelector("#tx-model-state")?.textContent).toBe(en.stateUnavailable));
    expect(root.querySelector("#tx-model-works")!.textContent).toBe(en.stateUnavailableWorks);
    expect(en.stateUnavailableWorks).toMatch(/still works/);
    expect(en.stateUnavailableWorks).toMatch(/Nothing is sent/);
    const how = root.querySelector("#tx-model-how")!.textContent!;
    expect(how).toBe(en.stateUnavailableHow);
    expect(how).toMatch(/desktop Chrome/);
    expect(how).toContain("chrome://settings/ai");
    expect(how).toMatch(/On-device AI/);
    expect(root.querySelector("#tx-download")).toBeNull(); // nothing to download when the browser cannot run it
    expect(net.calls).toHaveLength(0);
  });

  it("says the same in Spanish, naming the same settings page", async () => {
    mountTransactions(root, { storage: store, model: null, strings: es });
    await vi.waitFor(() => expect(root.querySelector("#tx-model-state")?.textContent).toBe(es.stateUnavailable));
    expect(root.querySelector("#tx-model-works")!.textContent).toBe(es.stateUnavailableWorks);
    expect(root.querySelector("#tx-model-how")!.textContent).toBe(es.stateUnavailableHow);
    expect(es.stateUnavailableHow).toContain("chrome://settings/ai");
    expect(es.stateUnavailableHow).toMatch(/Chrome de escritorio/);
  });

  it("with the model ready it says that, and shows no how-to; with a model to download it offers the download", async () => {
    mountTransactions(root, { storage: store, model: new FakeTransactionModel("available") });
    await vi.waitFor(() => expect(root.querySelector("#tx-model-state")?.textContent).toBe(en.stateAvailable));
    expect(root.querySelector("#tx-model-how")).toBeNull();
    document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!;
    const model = new FakeTransactionModel("downloadable");
    mountTransactions(root, { storage: store, model });
    await vi.waitFor(() => expect(root.querySelector("#tx-download")).not.toBeNull());
    expect(model.downloads).toBe(0); // a download needs the click
    expect(root.querySelector("#tx-model-how")).toBeNull();
  });

  it("reading the model's state makes no request and asks the model nothing", async () => {
    const model = new FakeTransactionModel("available");
    mountTransactions(root, { storage: store, model });
    await vi.waitFor(() => expect(root.querySelector("#tx-model-state")?.textContent).toBe(en.stateAvailable));
    await flush();
    expect(model.attempts).toBe(0);
    expect(net.calls).toHaveLength(0);
  });

  it("the example works end to end with simple rules only, and the answer is labelled as made on this device", async () => {
    mountTransactions(root, { storage: store, model: null });
    click("#tx-example");
    click("#tx-continue");
    await vi.waitFor(() => expect(root.querySelector("#tx-model-how")).not.toBeNull());
    click("#tx-check");
    await vi.waitFor(() => expect(root.querySelector("#tx-counts")).not.toBeNull(), { timeout: 20_000 });
    const mode = root.querySelector("#tx-mode")!.textContent!;
    expect(mode).toContain(en.modeRules);
    expect(mode).toContain(en.answeredOnDevice);
    expect(text()).toContain(en.cloudHeading);
    expect(net.calls).toHaveLength(0); // nothing is sent while checking, with or without a model
  }, 30_000);
});

describe("the link back to the capture page, and the language a link asks for", () => {
  it("every screen has a link to the capture page next to this one, in both languages", () => {
    mountTransactions(root, { storage: store, model: null });
    const link = root.querySelector("#tx-to-capture") as HTMLAnchorElement;
    expect(link.textContent).toBe(en.backToCapture);
    expect(link.getAttribute("href")).toBe("./");
    click("#tx-example");
    expect(root.querySelector("#tx-to-capture")!.textContent).toBe(en.backToCapture); // also on the mapping screen
    document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!;
    mountTransactions(root, { storage: store, model: null, strings: es });
    expect(root.querySelector("#tx-to-capture")!.textContent).toBe(es.backToCapture);
  });

  it("?lang=es opens the page in Spanish and keeps the choice; ?lang=en opens it in English; anything else is ignored", () => {
    history.replaceState(null, "", "/page/transactions.html?lang=es");
    mountTransactions(root, { storage: store, model: null });
    expect(root.querySelector("h1")!.textContent).toBe(es.title);
    expect(store.get(LANG_KEY)).toBe("es");
    history.replaceState(null, "", "/page/transactions.html?lang=en");
    mountTransactions(root, { storage: store, model: null });
    expect(root.querySelector("h1")!.textContent).toBe(en.title);
    expect(store.get(LANG_KEY)).toBe("en");
    history.replaceState(null, "", "/page/transactions.html?lang=fr");
    mountTransactions(root, { storage: store, model: null });
    expect(root.querySelector("h1")!.textContent).toBe(en.title); // the saved choice stands
  });

  it("the capture page links to the transactions page in English and in Spanish, next to it, with the language in the link", () => {
    const h = harness();
    const links = [...h.root.querySelectorAll("#to-transactions a")] as HTMLAnchorElement[];
    expect(links.map((a) => a.textContent)).toEqual([captureEn.transactionsLink, captureEn.transactionsLinkEs]);
    expect(links.map((a) => a.getAttribute("href"))).toEqual(["./transactions.html?lang=en", "./transactions.html?lang=es"]);
    expect(links.map((a) => a.lang)).toEqual(["en", "es"]);
  });
});
