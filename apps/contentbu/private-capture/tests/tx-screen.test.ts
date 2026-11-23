// business-data tasks 4.2 to 4.4: the check, the two columns, the corrections and the rules on screen, in both languages. Fakes only.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { en } from "../page/strings.tx.en";
import { es } from "../page/strings.tx.es";
import { LANG_KEY, mountTransactions } from "../page/transactions";
import { BUSINESS_LINE_KEY } from "../src/transactions/businessLine";
import { RULES_KEY } from "../src/transactions/rules";
import { FakeTransactionModel, MemoryStorage, SpyNetwork, type TxScript } from "./fakes";

const CSV = [
  "Date,Description,Amount",
  "2026-01-05,THE HOME DEPOT #0623 SAN JOSE CA,-45.00",
  "2026-01-06,THE HOME DEPOT #0623 SAN JOSE CA,-80.00",
  "2026-01-07,NETFLIX.COM,-12.99",
  "2026-01-08,Zelle payment from Pat Lee fence memo,500.00",
  "2026-01-09,GENERAL LIABILITY INSURANCE PREMIUM,-90.00",
  "2026-01-10,MYSTERY MERCHANT,-7.00",
  "2026-01-11,VERIZON WIRELESS PAYMENT,-120.00",
  "2026-01-12,PAYMENT 4000 1234 5678 9010 COFFEE SHOP,-4.50",
  '2026-01-13,"<img src=x onerror=alert(1)>",-1.00',
].join("\n");

const answerByWord = (turn: string): string => {
  const d = turn.split("\n").slice(-2, -1)[0] ?? "";
  if (/home depot/i.test(d)) return "business";
  if (/netflix/i.test(d)) return "personal";
  if (/verizon/i.test(d)) return "mixed";
  return "unsure";
};
const script: TxScript = { kind: "by-turn", answer: answerByWord };

let root: HTMLElement;
let store: MemoryStorage;
let net: SpyNetwork;
beforeEach(() => { document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!; store = new MemoryStorage(); net = new SpyNetwork(); net.install(); });
afterEach(() => { net.uninstall(); vi.restoreAllMocks(); });

const click = (sel: string) => (root.querySelector(sel) as HTMLElement).click();
const text = () => root.textContent ?? "";
async function open(model: FakeTransactionModel | null, opts: { csv?: string; strings?: typeof en } = {}) {
  const app = mountTransactions(root, { storage: store, model, readFile: async () => opts.csv ?? CSV, ...(opts.strings ? { strings: opts.strings } : {}) });
  await app.chooseFile(new File(["x"], "a.csv"));
  click("#tx-continue");
  await vi.waitFor(() => expect(root.querySelector("#tx-model-state")?.textContent).not.toBe(""));
  return app;
}
async function check(app: ReturnType<typeof mountTransactions>) {
  click("#tx-check");
  await vi.waitFor(() => expect(root.querySelector("#tx-counts")).not.toBeNull());
  return app;
}

describe("the business line and the model state (before the check)", () => {
  it("asks the question with a label, a 200-character limit and a counter, and says what to do when it is empty", async () => {
    await open(new FakeTransactionModel("available", script));
    expect(root.querySelector('label[for="tx-line"]')!.textContent).toBe(en.businessLineLabel);
    const line = root.querySelector("#tx-line") as HTMLInputElement;
    expect(line.maxLength).toBe(200);
    expect(text()).toContain(en.businessLineEmpty);
    line.value = "I repair homes.";
    line.dispatchEvent(new Event("input", { bubbles: true }));
    expect(root.querySelector("#tx-line-count")!.textContent).toBe(en.businessLineCount(15));
    expect(root.querySelector("#tx-line-empty")!.textContent).toBe("");
  });
  it("says what the model state is: ready, not downloaded, downloading, or not available", async () => {
    for (const [state, expected] of [["available", en.stateAvailable], ["downloadable", en.stateDownloadable], ["downloading", en.stateDownloading], ["unavailable", en.stateUnavailable]] as const) {
      document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!;
      await open(new FakeTransactionModel(state, script));
      expect(root.querySelector("#tx-model-state")!.textContent, state).toBe(expected);
    }
    document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!;
    await open(null);
    expect(root.querySelector("#tx-model-state")!.textContent).toBe(en.stateUnavailable);
  });
  it("offers a download only when the model is downloadable, and the download needs a click", async () => {
    const model = new FakeTransactionModel("downloadable", script);
    await open(model);
    expect(model.downloads).toBe(0);
    expect(root.querySelector("#tx-download")!.textContent).toBe(en.downloadButton);
    click("#tx-download");
    await vi.waitFor(() => expect(root.querySelector("#tx-model-state")!.textContent).toBe(en.stateAvailable));
    expect(model.downloads).toBe(1);
    expect(root.querySelector("#tx-download")).toBeNull();
  });
  it("the model is not asked anything before the owner clicks the check", async () => {
    const model = new FakeTransactionModel("available", script);
    await open(model);
    expect(model.attempts).toBe(0);
  });
});

describe("the check with the model", () => {
  it("saves the line on the device only, shows the columns, the mode line and the counts, and the business rows are in the cloud column", async () => {
    const model = new FakeTransactionModel("available", script);
    const app = await open(model);
    (root.querySelector("#tx-line") as HTMLInputElement).value = "I repair homes. Card 4000 1234 5678 9010";
    await check(app);
    expect(store.get(BUSINESS_LINE_KEY)).toBe("I repair homes. Card [removed]");
    expect(model.turns[0]).toContain("I repair homes. Card [removed]");
    expect(root.querySelector("#tx-mode")!.textContent).toContain(en.modeModel);
    expect(root.querySelector("#tx-mode")!.textContent).toContain(en.answeredOnDevice);
    expect(root.querySelector("#tx-counts")!.textContent).toBe(en.countsLine(6, 3));
    const cloud = root.querySelector("#tx-list-cloud")!;
    expect(cloud.querySelectorAll("li")).toHaveLength(3);
    expect(cloud.textContent).toContain("THE HOME DEPOT #0623 SAN JOSE CA");
    expect(root.querySelector("#tx-list-stays")!.textContent).not.toContain("HOME DEPOT");
  });
  it("one call per merchant, in the order of the Decision_Order: universal and person-to-person rows never reach the model", async () => {
    const model = new FakeTransactionModel("available", script);
    model.script = { kind: "by-turn", answer: (turn) => { if (/INSURANCE|Zelle|customer payment/i.test(turn)) throw new Error("TEST: must not reach the model"); return answerByWord(turn); } };
    await check(await open(model));
    expect(model.turns.some((t) => /INSURANCE|customer payment|Pat Lee/i.test(t))).toBe(false);
    const stays = root.querySelector("#tx-list-cloud")!;
    expect(stays.textContent).toContain("GENERAL LIABILITY INSURANCE PREMIUM");
  });
  it("a row shows its date, amount, cleaned description, label, source and a reason made by code", async () => {
    await check(await open(new FakeTransactionModel("available", script)));
    const li = [...root.querySelectorAll("#tx-list-cloud li")].find((x) => x.textContent!.includes("HOME DEPOT"))!;
    expect(li.textContent).toContain("2026-01-05");
    expect(li.textContent).toContain("-45.00");
    expect(li.textContent).toContain(en.labels.business);
    expect(li.textContent).toContain(en.sources["device-model"]);
    expect(li.textContent).toContain(en.reasons.model);
    const insurance = [...root.querySelectorAll("#tx-list-cloud li")].find((x) => x.textContent!.includes("INSURANCE"))!;
    expect(insurance.textContent).toContain(en.ruleReason(en.ruleNames.insurance));
    expect(insurance.textContent).toContain(en.sources["basic-rules"]);
  });
  it("the person-to-person row stays, says why, and never shows the name or the memo anywhere on the screen", async () => {
    await check(await open(new FakeTransactionModel("available", script)));
    const li = [...root.querySelectorAll("#tx-list-stays li")].find((x) => x.textContent!.includes("customer payment"))!;
    expect(li.textContent).toContain(en.reasons["person-to-person"]);
    expect(text()).not.toMatch(/Pat Lee|fence memo/);
  });
  it("a number the code layer removed shows as a count, and the number is nowhere on the screen", async () => {
    await check(await open(new FakeTransactionModel("available", script)));
    const li = [...root.querySelectorAll("li.tx-row")].find((x) => x.textContent!.includes("COFFEE SHOP"))!;
    expect(li.textContent).toContain(en.removedCount(1));
    expect(li.textContent).toContain("[removed]");
    expect(text()).not.toContain("4000 1234");
  });
  it("text from the file is inserted as text, never as HTML", async () => {
    await check(await open(new FakeTransactionModel("available", script)));
    expect(root.querySelector("img")).toBeNull();
    expect(text()).toContain("<img src=x onerror=alert(1)>");
  });
  it("makes no request while it checks, and writes nothing but the line, the rules and the saved mapping", async () => {
    const app = await open(new FakeTransactionModel("available", script));
    await check(app);
    expect(net.calls).toEqual([]);
    const keys = new Set(store.writes.map((w) => w.key));
    for (const k of keys) expect(k === BUSINESS_LINE_KEY || k === RULES_KEY || k.startsWith("pc.tx.mapping.") || k === LANG_KEY, k).toBe(true);
    expect(JSON.stringify(store.writes)).not.toMatch(/Pat Lee|NETFLIX|HOME DEPOT/);
  });
  it("shows progress and a Cancel while it checks; Cancel keeps what is done and the simple rules decide the rest", async () => {
    let release: (v: string) => void = () => {};
    const model = new FakeTransactionModel("available", { kind: "by-turn", answer: answerByWord });
    const slow = { ...model, state: model.state.bind(model), download: model.download.bind(model), classify: () => new Promise<string>((r) => { release = r; }) };
    const app = mountTransactions(root, { storage: store, model: slow, readFile: async () => CSV });
    await app.chooseFile(new File(["x"], "a.csv"));
    click("#tx-continue");
    await vi.waitFor(() => expect(root.querySelector("#tx-model-state")?.textContent).not.toBe(""));
    click("#tx-check");
    await vi.waitFor(() => expect(root.querySelector("#tx-progress")).not.toBeNull());
    expect(root.querySelector("#tx-progress-text")!.textContent).toContain(" of ");
    click("#tx-cancel");
    release("business");
    await vi.waitFor(() => expect(root.querySelector("#tx-counts")).not.toBeNull());
    expect(text()).toContain(en.cancelled);
  });
});

describe("without the model: simple rules and the owner decide", () => {
  it("says so, keeps unsure merchants on the device, and lists them largest first with three buttons each", async () => {
    await check(await open(null));
    expect(root.querySelector("#tx-mode")!.textContent).toContain(en.modeRules);
    const helper = root.querySelector("#tx-helper")!;
    expect(helper.querySelectorAll("li").length).toBeGreaterThan(0);
    expect(helper.querySelector("li")!.textContent).toContain("HOME DEPOT"); // two rows, so first
    for (const label of ["business", "personal", "mixed"]) expect(helper.querySelectorAll(`.tx-decide[id^="tx-decide-${label}-"]`).length).toBeGreaterThan(0);
    expect(root.querySelector("#tx-counts")!.textContent).toBe(en.countsLine(8, 1));
  });
  it("a merchant answer applies to all its rows, saves a rule, and the next file uses the rule", async () => {
    const app = await open(null);
    await check(app);
    click(`[id="tx-decide-business-the home depot|out"]`);
    expect(root.querySelector("#tx-list-cloud")!.textContent).toContain("HOME DEPOT");
    expect(JSON.parse(store.get(RULES_KEY)!)["the home depot|out"]).toMatchObject({ label: "business" });
    // A new page load with the same storage: the rule is applied with no model call.
    document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!;
    const model = new FakeTransactionModel("available", script);
    model.failIfCalled = true;
    await check(await open(model));
    expect(root.querySelector("#tx-list-cloud")!.textContent).toContain("HOME DEPOT");
    expect([...root.querySelectorAll("#tx-list-cloud li")].find((x) => x.textContent!.includes("HOME DEPOT"))!.textContent).toContain(en.sources["merchant-rule"]);
    expect(model.turns.some((t) => /HOME DEPOT/.test(t))).toBe(false);
  });
});

describe("corrections: moves, undo and the rules list", () => {
  it("moving a merchant to the other column moves all its rows, says how many, and saves a rule", async () => {
    await check(await open(new FakeTransactionModel("available", script)));
    const move = [...root.querySelectorAll("#tx-list-cloud .tx-move")].find((b) => b.textContent!.includes("home depot"))! as HTMLButtonElement;
    expect(move.textContent).toBe(en.moveToStays("the home depot #0623 san jose ca".split(" #")[0], 2));
    move.click();
    expect(text()).toContain(en.movedN(2));
    expect(root.querySelector("#tx-list-cloud")!.textContent).not.toContain("HOME DEPOT");
    expect(root.querySelector("#tx-list-stays")!.textContent).toContain("HOME DEPOT");
    expect(JSON.parse(store.get(RULES_KEY)!)["the home depot|out"].label).toBe("personal");
  });
  it('"Only this row" moves one row and saves no rule', async () => {
    await check(await open(new FakeTransactionModel("available", script)));
    (root.querySelector("#tx-list-cloud .tx-move-one") as HTMLButtonElement).click();
    expect(text()).toContain(en.movedN(1));
    expect(store.get(RULES_KEY)).toBeNull();
  });
  it("every move button has an accessible text that names the merchant", async () => {
    await check(await open(new FakeTransactionModel("available", script)));
    for (const b of root.querySelectorAll(".tx-move, .tx-move-one")) expect((b as HTMLElement).textContent!.trim().length).toBeGreaterThan(8);
    for (const b of root.querySelectorAll(".tx-decide")) expect((b as HTMLElement).getAttribute("aria-label")).toMatch(/:/);
  });
  it("moving a person-to-person row to the cloud sends the generic text, never the name", async () => {
    const app = await open(new FakeTransactionModel("available", script));
    await check(app);
    const move = [...root.querySelectorAll("#tx-list-stays li")].find((x) => x.textContent!.includes("customer payment"))!.querySelector(".tx-move") as HTMLButtonElement;
    move.click();
    expect(root.querySelector("#tx-list-cloud")!.textContent).toContain("customer payment");
    expect(text()).not.toMatch(/Pat Lee|fence memo/);
  });
  it("a mixed bill cannot go to the cloud until it has a percentage: it says so and stays", async () => {
    await check(await open(new FakeTransactionModel("available", script)));
    const mixed = [...root.querySelectorAll("#tx-list-stays li")].find((x) => x.textContent!.includes("VERIZON"))!;
    expect(mixed.textContent).toContain(en.mixedStays);
    (mixed.querySelector(".tx-move") as HTMLButtonElement).click();
    expect(text()).toContain(en.needsPercent);
    expect(root.querySelector("#tx-list-cloud")!.textContent).not.toContain("VERIZON");
  });
  it("lists the rules, deletes one, and deletes all of them and the business line", async () => {
    const app = await open(new FakeTransactionModel("available", script));
    (root.querySelector("#tx-line") as HTMLInputElement).value = "I repair homes.";
    await check(app);
    (root.querySelector("#tx-list-cloud .tx-move") as HTMLButtonElement).click();
    expect(root.querySelectorAll("#tx-rules li")).toHaveLength(1);
    expect(root.querySelector("#tx-rules li")!.textContent).toContain(en.ruleLine("the home depot", en.directionOut, en.labels.personal));
    (root.querySelector("#tx-rules .tx-delete-rule") as HTMLButtonElement).click();
    expect(root.querySelector("#tx-rules")!.textContent).toContain(en.rulesEmpty);
    (root.querySelector("#tx-list-cloud .tx-move") as HTMLButtonElement)?.click();
    click("#tx-delete-all");
    expect(store.get(RULES_KEY)).toBeNull();
    expect(store.get(BUSINESS_LINE_KEY)).toBeNull();
    expect(text()).toContain(en.rulesDeleted);
  });
  it("check again goes back to the business line with the rules kept", async () => {
    const app = await open(new FakeTransactionModel("available", script));
    await check(app);
    click("#tx-check-again");
    await vi.waitFor(() => expect(root.querySelector("#tx-line")).not.toBeNull());
    expect(root.querySelector("#tx-check")).not.toBeNull();
  });
});

describe("the layout: tabs and two lists", () => {
  it("has two tabs with the counts, two labelled lists, and the tab switches the visible column", async () => {
    await check(await open(new FakeTransactionModel("available", script)));
    expect(root.querySelector("#tx-tab-stays")!.textContent).toBe(en.staysTab(6));
    expect(root.querySelector("#tx-tab-cloud")!.textContent).toBe(en.cloudTab(3));
    expect(root.querySelector("#tx-list-stays")!.getAttribute("aria-labelledby")).toBe("tx-heading-stays");
    expect(root.querySelector("#tx-heading-cloud")!.textContent).toBe(en.cloudHeading);
    expect(root.querySelector("#tx-col-stays")!.classList.contains("tx-active")).toBe(true);
    click("#tx-tab-cloud");
    expect(root.querySelector("#tx-col-cloud")!.classList.contains("tx-active")).toBe(true);
    expect(root.querySelector("#tx-tab-cloud")!.getAttribute("aria-selected")).toBe("true");
  });
  it("shows a finished empty state and the all-stays note when nothing goes to the cloud", async () => {
    await check(await open(null, { csv: "Date,Description,Amount\n2026-01-05,MYSTERY,-5.00" }));
    expect(root.querySelector("#tx-all-stay")!.textContent).toBe(en.everythingStays);
    expect(root.querySelector("#tx-list-cloud")!.textContent).toBe(en.emptyColumn);
  });
  it("shows 300 rows at first and more on request", async () => {
    const big = ["Date,Description,Amount", ...Array.from({ length: 350 }, (_, i) => `2026-01-05,MERCHANT ${i},-1.00`)].join("\n");
    await check(await open(null, { csv: big }));
    expect(root.querySelectorAll("#tx-list-stays li.tx-row")).toHaveLength(300);
    (root.querySelector("#tx-col-stays > button") as HTMLButtonElement).click();
    expect(root.querySelectorAll("#tx-list-stays li.tx-row")).toHaveLength(350);
  });
});

describe("both languages", () => {
  it("switches to Spanish, remembers the choice, and the whole screen is in Spanish", async () => {
    const app = await open(new FakeTransactionModel("available", script));
    click("#tx-lang-es");
    expect(store.get(LANG_KEY)).toBe("es");
    expect(root.querySelector("h1")!.textContent).toBe(es.title);
    expect(root.querySelector('label[for="tx-line"]')!.textContent).toBe(es.businessLineLabel);
    await check(app);
    expect(root.querySelector("#tx-counts")!.textContent).toBe(es.countsLine(6, 3));
    expect(root.querySelector("#tx-mode")!.textContent).toContain(es.answeredOnDevice);
    expect(root.querySelector("#tx-tab-stays")!.textContent).toBe(es.staysTab(6));
    expect(root.lang).toBe("es");
    click("#tx-lang-en");
    expect(root.querySelector("h1")!.textContent).toBe(en.title);
  });
  it("starts in the saved language", () => {
    store.set(LANG_KEY, "es");
    mountTransactions(root, { storage: store });
    expect(root.querySelector("h1")!.textContent).toBe(es.title);
  });
});

describe("the strings tables", () => {
  const flat = (o: unknown, path = ""): [string, unknown][] =>
    typeof o === "object" && o !== null ? Object.entries(o).flatMap(([k, v]) => flat(v, `${path}.${k}`)) : [[path, o]];
  const ALLOW_SAME = new Set([".labels.personal", ".delimiterNames.\t", ".delimiterNames.,", ".ruleNames.rent"]);
  it("have the same keys, with no empty value", () => {
    expect(flat(es).map(([k]) => k)).toEqual(flat(en).map(([k]) => k));
    for (const [k, v] of flat(en)) if (typeof v === "string") expect((v as string).length, `en ${k}`).toBeGreaterThan(0);
    for (const [k, v] of flat(es)) if (typeof v === "string") expect((v as string).length, `es ${k}`).toBeGreaterThan(0);
  });
  it("have no Spanish value equal to the English one, except the allow list", () => {
    const e = new Map(flat(en));
    const same = flat(es).filter(([k, v]) => typeof v === "string" && v === e.get(k) && !ALLOW_SAME.has(k)).map(([k]) => k);
    expect(same).toEqual([]);
  });
  it("have the same functions, and their results are never empty", () => {
    for (const key of Object.keys(en) as (keyof typeof en)[]) {
      expect(typeof es[key], key).toBe(typeof en[key]);
    }
    expect(es.checking(1, 2)).toMatch(/1.*2/);
    expect(es.removedCount(3)).toContain("3");
    expect(es.moveToCloud("tienda", 2).length).toBeGreaterThan(10);
    for (const kind of ["date", "amount", "description", "columns"] as const) expect(es.rowError(5, kind)).toContain("5");
  });
  it("hold no industry word the app scan forbids", () => {
    expect(JSON.stringify([flat(en), flat(es)])).not.toMatch(/construction|CSLB|Instagram|Facebook|contractor|Master of the Fixes/i);
  });
  it("the screen code holds no literal owner-facing string of its own", () => {
    const src = readFileSync(resolve(__dirname, "../page/transactions.ts"), "utf8");
    const literals = [...src.matchAll(/["'`]([A-Z][a-z]+(?: [a-z]+){1,}[.!?]?)["'`]/g)].map((m) => m[1]);
    expect(literals).toEqual([]);
  });
});
