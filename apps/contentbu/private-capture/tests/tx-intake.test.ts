// business-data tasks 1.3 and 1.4: the intake state machine and the first screen. Every file here is invented.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MAPPING_KEY_PREFIX, type Mapping } from "../src/transactions/csv/mapping";
import { EXAMPLE, EXAMPLE_ROWS } from "../src/transactions/example";
import { Intake, MAX_ROW_ERRORS } from "../src/transactions/intake";
import { mountTransactions } from "../page/transactions";
import { en } from "../page/strings.tx.en";
import { MemoryStorage, SpyNetwork } from "./fakes";

const SECRET = "ZEBRAQUOTE7731 SECRET DESCRIPTION";
const csv = (lines: string[]) => lines.join("\n");

describe("Intake: from a text to rows", () => {
  it("reads the example with its mapping already confirmed", () => {
    const store = new MemoryStorage();
    const intake = new Intake(store);
    const s = intake.loadExample(EXAMPLE);
    expect(s).toMatchObject({ kind: "mapping", source: "example", dataRows: EXAMPLE_ROWS.length });
    const ready = intake.confirm();
    expect(ready.kind).toBe("ready");
    if (ready.kind !== "ready") return;
    expect(ready.rows).toHaveLength(EXAMPLE_ROWS.length);
    expect(ready.rows.slice(0, 3).map((r) => [r.rowNumber, r.date])).toEqual(EXAMPLE_ROWS.slice(0, 3).map((r, i) => [i + 2, r.date]));
    expect(ready.rows.every((r, i) => r.cents === Math.round(Number(EXAMPLE_ROWS[i].amount) * 100))).toBe(true);
    expect(ready.errorCount).toBe(0);
    expect(ready.ambiguousAmounts).toBe(0);
  });

  it("guesses the mapping from the header, and applies nothing until the owner confirms", () => {
    const intake = new Intake(new MemoryStorage());
    const s = intake.loadText(csv(["Date,Description,Amount", "01/05/2026,SHOP,-4.50"]));
    expect(s).toMatchObject({ kind: "mapping", source: "guessed", missing: [] });
    expect(intake.state.kind).toBe("mapping");
  });

  it("saves the mapping on confirm, and the same header needs no confirmation next time", () => {
    const store = new MemoryStorage();
    const text = csv(["Fecha;Concepto;Importe", "05/01/2026;PAGO LUZ;-45,10"]);
    const first = new Intake(store);
    first.loadText(text);
    first.confirm();
    expect(store.writes).toHaveLength(1);
    expect(store.writes[0].key.startsWith(MAPPING_KEY_PREFIX)).toBe(true);
    const second = new Intake(store);
    expect(second.loadText(text)).toMatchObject({ kind: "mapping", source: "saved" });
  });

  it("a changed header gives a new signature, so a saved mapping is not applied to it", () => {
    const store = new MemoryStorage();
    const a = new Intake(store);
    a.loadText(csv(["Date,Description,Amount", "2026-01-05,X,1.00"]));
    a.confirm();
    const b = new Intake(store);
    expect(b.loadText(csv(["Date,Description,Amount,Balance", "2026-01-05,X,1.00,5.00"]))).toMatchObject({ source: "guessed" });
  });

  it("reads split money-in and money-out columns", () => {
    const intake = new Intake(new MemoryStorage());
    intake.loadText(csv(["Date,Description,Debit,Credit", "2026-01-05,RENT,900.00,", "2026-01-06,DEPOSIT,,250.00", "2026-01-07,BOTH,1.00,2.00", "2026-01-08,NONE,,"]));
    const r = intake.confirm();
    expect(r.kind === "ready" && r.rows.map((x) => x.cents)).toEqual([-90000, 25000]);
    expect(r.kind === "ready" && r.errors).toEqual([{ row: 4, kind: "amount" }, { row: 5, kind: "amount" }]);
  });

  it("flips the sign when expenses are written as positive numbers", () => {
    const intake = new Intake(new MemoryStorage());
    intake.loadText(csv(["Date,Description,Amount", "2026-01-05,SHOP,12.00"]));
    intake.setMapping({ ...(intake.state as { mapping: Mapping }).mapping, flipSign: true });
    const r = intake.confirm();
    expect(r.kind === "ready" && r.rows[0].cents).toBe(-1200);
  });

  it("reads semicolons, a changed delimiter, day-first dates and decimal commas", () => {
    const intake = new Intake(new MemoryStorage());
    intake.loadText(csv(["Fecha;Concepto;Importe", "13/01/2026;COMPRA;-1.234,56"]));
    const r = intake.confirm();
    expect(r.kind === "ready" && r.rows[0]).toMatchObject({ date: "2026-01-13", cents: -123456 });
    const again = new Intake(new MemoryStorage());
    again.loadText("a;b;c\n1;2;3");
    expect(again.setDelimiter(",")).toMatchObject({ kind: "error", problem: "not-csv" });
  });

  it("row errors name the row number and the kind, never the content, and only the first 20 are listed", () => {
    const lines = ["Date,Description,Amount"];
    for (let i = 0; i < 30; i += 1) lines.push(`2026-02-30,${SECRET} ${i},-1.00`); // impossible date
    lines.push(`2026-01-05,${SECRET},abc`, `2026-01-05,,1.00`, `2026-01-05,${SECRET} fine,-2.00`);
    const intake = new Intake(new MemoryStorage());
    intake.loadText(csv(lines));
    const r = intake.confirm();
    expect(r.kind).toBe("ready");
    if (r.kind !== "ready") return;
    expect(r.rows).toHaveLength(1);
    expect(r.errorCount).toBe(32);
    expect(r.errors).toHaveLength(MAX_ROW_ERRORS);
    expect(r.errors[0]).toEqual({ row: 2, kind: "date" });
    expect(JSON.stringify(r.errors)).not.toContain("ZEBRAQUOTE");
    expect(Object.keys(r.errors[0]).sort()).toEqual(["kind", "row"]);
  });

  it("problems: too large (by file size, before reading), empty, not a CSV, header only, unclosed quote, no readable rows", () => {
    const intake = new Intake(new MemoryStorage());
    expect(intake.refuseBySize(2 * 1024 * 1024 + 1)).toBe(true);
    expect(intake.state).toEqual({ kind: "error", problem: "too-large" });
    expect(intake.refuseBySize(1000)).toBe(false);
    expect(new Intake(new MemoryStorage()).loadText("")).toEqual({ kind: "error", problem: "empty" });
    expect(new Intake(new MemoryStorage()).loadText("just one line of text")).toEqual({ kind: "error", problem: "no-rows" });
    expect(new Intake(new MemoryStorage()).loadText("onecolumn\nvalue")).toEqual({ kind: "error", problem: "not-csv" });
    expect(new Intake(new MemoryStorage()).loadText("Date,Description,Amount")).toEqual({ kind: "error", problem: "no-rows" });
    expect(new Intake(new MemoryStorage()).loadText('a,b\n1,"open')).toEqual({ kind: "error", problem: "unclosed-quote" });
    const bad = new Intake(new MemoryStorage());
    bad.loadText(csv(["Date,Description,Amount", "nope,X,1.00"]));
    expect(bad.confirm()).toEqual({ kind: "error", problem: "no-readable-rows" });
    expect(bad.state.kind).toBe("mapping");
  });

  it("an incomplete or invalid mapping is reported without leaving the mapping screen", () => {
    const intake = new Intake(new MemoryStorage());
    intake.loadText(csv(["When,What,How much", "x,y,z"]));
    expect(intake.state).toMatchObject({ kind: "mapping", mapping: null, missing: ["date", "description", "amount"] });
    expect(intake.confirm()).toEqual({ kind: "error", problem: "mapping-incomplete" });
    expect(intake.state.kind).toBe("mapping");
    intake.setMapping({ date: 0, description: 9, amount: { kind: "signed", col: 2 }, flipSign: false, dateFormat: "YYYY-MM-DD", delimiter: "," });
    expect(intake.confirm()).toEqual({ kind: "error", problem: "mapping-invalid" });
    expect(intake.state.kind).toBe("mapping");
  });

  it("counts amounts like 1,234 as ambiguous so the screen can say so", () => {
    const intake = new Intake(new MemoryStorage());
    intake.loadText(csv(["Date,Description,Amount", '2026-01-05,X,"1,234"', "2026-01-06,Y,5.00"]));
    const r = intake.confirm();
    expect(r.kind === "ready" && r.ambiguousAmounts).toBe(1);
  });
});

describe("Intake keeps nothing outside memory", () => {
  const spies: (() => void)[] = [];
  let net: SpyNetwork;
  beforeEach(() => { net = new SpyNetwork(); net.install(); });
  afterEach(() => { net.uninstall(); spies.splice(0).forEach((f) => f()); vi.restoreAllMocks(); });

  it("a full run (file, mapping, rows, errors) writes only the mapping, and no text reaches storage, cookies, the URL, the console or the network", () => {
    const store = new MemoryStorage();
    const local = vi.spyOn(Storage.prototype, "setItem");
    const logs = (["log", "info", "warn", "error", "debug"] as const).map((m) => vi.spyOn(console, m).mockImplementation(() => {}));
    const cookie = vi.spyOn(document, "cookie", "set");
    const url = location.href;
    const hist = vi.spyOn(history, "pushState");
    const intake = new Intake(store);
    intake.loadText(csv(["Date,Description,Amount", `2026-01-05,${SECRET},-4.50`, `bad date,${SECRET},1.00`]));
    intake.confirm();
    intake.reset();
    expect(store.writes).toHaveLength(1);
    expect(store.writes[0].key.startsWith(MAPPING_KEY_PREFIX)).toBe(true);
    expect(store.writes[0].value).not.toContain("ZEBRAQUOTE");
    expect(store.writes[0].value).not.toMatch(/Description|Amount|Date"/);
    expect(local).not.toHaveBeenCalled();
    expect(sessionStorage.length).toBe(0);
    expect(cookie).not.toHaveBeenCalled();
    expect(hist).not.toHaveBeenCalled();
    expect(location.href).toBe(url);
    for (const l of logs) expect(l).not.toHaveBeenCalled();
    expect(net.calls).toHaveLength(0);
  });

  it("the state after a confirm holds rows in memory only, and reset drops them", () => {
    const intake = new Intake(new MemoryStorage());
    intake.loadText(csv(["Date,Description,Amount", "2026-01-05,X,1.00"]));
    intake.confirm();
    expect(intake.state.kind).toBe("ready");
    intake.reset();
    expect(intake.state).toEqual({ kind: "choose" });
  });
});

describe("the first screen (intake only)", () => {
  let root: HTMLElement;
  let store: MemoryStorage;
  beforeEach(() => { document.body.innerHTML = '<main id="app"></main>'; root = document.getElementById("app")!; store = new MemoryStorage(); });
  const mount = (readFile?: (f: File) => Promise<string>) => mountTransactions(root, { storage: store, readFile });
  const click = (id: string) => (root.querySelector(`#${id}`) as HTMLElement).click();
  const set = (id: string, value: string) => {
    const s = root.querySelector(`#${id}`) as HTMLSelectElement;
    s.value = value;
    s.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const flush = () => new Promise((r) => setTimeout(r, 0));

  it("shows the empty state first, with the file chooser, the example button and the privacy note", () => {
    mount();
    expect(root.querySelector("h1")!.textContent).toBe(en.title);
    expect(root.textContent).toContain(en.emptyState);
    expect(root.textContent).toContain(en.privacyNote);
    expect(root.querySelector("#tx-example")!.textContent).toBe(en.useExample);
    expect((root.querySelector("#tx-file") as HTMLInputElement).type).toBe("file");
    expect(root.querySelector('label[for="tx-file"]')!.textContent).toBe(en.chooseFile);
  });

  it("the example goes to the mapping screen with everything set and Continue enabled, then to the ready screen", () => {
    mount();
    click("tx-example");
    expect(root.textContent).toContain(en.mappingTitle);
    expect(root.textContent).toContain(en.sourceExample);
    expect(root.querySelectorAll(".tx-preview tbody tr")).toHaveLength(5);
    expect((root.querySelector("#tx-continue") as HTMLButtonElement).disabled).toBe(false);
    click("tx-continue");
    expect(root.querySelector("#tx-ready")!.textContent).toBe(en.readyTitle(EXAMPLE_ROWS.length));
    click("tx-reset");
    expect(root.textContent).toContain(en.emptyState);
  });

  it("a chosen file shows the loading state, then the mapping, and text from the file is inserted as text, never as HTML", async () => {
    let release: (t: string) => void = () => {};
    const app = mount(() => new Promise<string>((r) => { release = r; }));
    const file = new File(["x"], "bank.csv", { type: "text/csv" });
    const p = app.chooseFile(file);
    expect(root.querySelector(".tx-loading")!.textContent).toBe(en.loading);
    release('Date,Description,Amount\n2026-01-05,"<img src=x onerror=alert(1)>",-4.50');
    await p;
    expect(root.querySelector("img")).toBeNull();
    expect(root.querySelector(".tx-preview")!.textContent).toContain("<img src=x onerror=alert(1)>");
  });

  it("a file that is too large is refused by its size, with a plain message, before it is read", async () => {
    const readFile = vi.fn(async () => "");
    const app = mount(readFile);
    const big = new File(["x"], "big.csv");
    Object.defineProperty(big, "size", { value: 3 * 1024 * 1024 });
    await app.chooseFile(big);
    expect(readFile).not.toHaveBeenCalled();
    expect(root.querySelector(".tx-error")!.textContent).toBe(en.problems["too-large"]);
    expect(root.querySelector(".tx-error")!.getAttribute("role")).toBe("alert");
    click("tx-again");
    expect(root.textContent).toContain(en.emptyState);
  });

  it("an unreadable file is a plain error with a way back", async () => {
    const app = mount(async () => { throw new Error("boom"); });
    await app.chooseFile(new File(["x"], "a.csv"));
    expect(root.querySelector(".tx-error")!.textContent).toBe(en.problems["not-csv"]);
    expect(root.querySelector(".tx-error")!.textContent).not.toContain("boom");
  });

  it("when the header cannot be guessed, Continue is disabled until the owner picks the columns", async () => {
    const app = mount(async () => "When,What,How much\n2026-01-05,SHOP,-4.50");
    await app.chooseFile(new File(["x"], "a.csv"));
    expect(root.textContent).toContain(en.sourceNone);
    const cont = () => root.querySelector("#tx-continue") as HTMLButtonElement;
    expect(cont().disabled).toBe(true);
    set("tx-date", "0");
    set("tx-desc", "1");
    expect(cont().disabled).toBe(true);
    set("tx-amount", "2");
    set("tx-format", "YYYY-MM-DD");
    expect(cont().disabled).toBe(false);
    click("tx-continue");
    expect(root.querySelector("#tx-ready")!.textContent).toBe(en.readyTitle(1));
  });

  it("two money columns can be chosen, and the same column twice keeps Continue disabled", async () => {
    const app = mount(async () => "Day,Memo,Out,In\n2026-01-05,RENT,900.00,\n2026-01-06,PAY,,50.00");
    await app.chooseFile(new File(["x"], "a.csv"));
    set("tx-kind", "split");
    set("tx-date", "0");
    set("tx-desc", "1");
    set("tx-format", "YYYY-MM-DD");
    set("tx-in", "2");
    set("tx-out", "2");
    expect((root.querySelector("#tx-continue") as HTMLButtonElement).disabled).toBe(true);
    set("tx-out", "3");
    set("tx-in", "3");
    set("tx-out", "2");
    expect((root.querySelector("#tx-continue") as HTMLButtonElement).disabled).toBe(false);
    click("tx-continue");
    expect(root.querySelector("#tx-ready")!.textContent).toBe(en.readyTitle(2));
  });

  it("the ready screen lists the rows that could not be read by number and kind only, and says when amounts were ambiguous", async () => {
    const app = mount(async () => 'Date,Description,Amount\n2026-01-05,A,"1,234"\n2026-13-45,SECRETWORD,2.00\n2026-01-07,B,3.00');
    await app.chooseFile(new File(["x"], "a.csv"));
    click("tx-continue");
    expect(root.textContent).toContain(en.errorsTitle(1, 1));
    expect(root.querySelector(".tx-errors li")!.textContent).toBe(en.rowError(3, "date"));
    expect(root.textContent).not.toContain("SECRETWORD");
    expect(root.textContent).toContain(en.ambiguousNote(1));
  });

  it("a wrong choice shows the plain message and stays on the mapping screen", async () => {
    const app = mount(async () => "Date,Description,Amount\nnope,X,1.00");
    await app.chooseFile(new File(["x"], "a.csv"));
    click("tx-continue");
    expect(root.querySelector(".tx-error")!.textContent).toBe(en.problems["no-readable-rows"]);
    expect(app.intake.state.kind).toBe("mapping");
  });

  it("changing the separator re-reads the file", async () => {
    const app = mount(async () => "a;b;c\n1;2;3");
    await app.chooseFile(new File(["x"], "a.csv"));
    expect(root.querySelectorAll(".tx-preview thead th")).toHaveLength(3);
    set("tx-delimiter", ",");
    expect(root.querySelector(".tx-error")).not.toBeNull();
  });

  it("every control has a label, and the file, example and continue buttons are real buttons", async () => {
    mount();
    expect(root.querySelector("#tx-example")!.tagName).toBe("BUTTON");
    click("tx-example");
    for (const id of ["tx-date", "tx-desc", "tx-kind", "tx-amount", "tx-format", "tx-delimiter", "tx-flip"]) {
      expect(root.querySelector(`label[for="${id}"]`), id).not.toBeNull();
    }
    expect(root.querySelector("#tx-continue")!.tagName).toBe("BUTTON");
  });

  it("holds no literal owner-facing string of its own: the source takes its text from the table", async () => {
    const { readFileSync } = await import("node:fs");
    const { resolve } = await import("node:path");
    const src = readFileSync(resolve(__dirname, "../page/transactions.ts"), "utf8");
    const literals = [...src.matchAll(/["'`]([A-Z][a-z]+(?: [a-z]+){1,}[.!?]?)["'`]/g)].map((m) => m[1]);
    expect(literals).toEqual([]);
  });
});
