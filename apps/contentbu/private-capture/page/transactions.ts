// The transactions screen, intake only (business-data task 1.4). DOM code lives here and nowhere else in the feature.
// Every owner-facing string comes from the strings table; text from the file is always inserted as text, never as HTML.
import type { StoragePort } from "../src/ports";
import { DATE_FORMATS, type DateFormat } from "../src/transactions/csv/dates";
import type { Mapping } from "../src/transactions/csv/mapping";
import { DELIMITERS, type Delimiter } from "../src/transactions/csv/parse";
import { EXAMPLE } from "../src/transactions/example";
import { Intake, MAX_ROW_ERRORS, type IntakeState } from "../src/transactions/intake";
import { en, type TxStrings } from "./strings.tx.en";

export interface TransactionsDeps {
  storage: StoragePort;
  strings?: TxStrings;
  /** Reads a chosen file as text. Replaced in tests (jsdom has no `File.text`). */
  readFile?: (file: File) => Promise<string>;
}

function el<K extends keyof HTMLElementTagNameMap>(tag: K, props: Partial<HTMLElementTagNameMap[K]> & { class?: string } = {}, ...children: (Node | string)[]): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  const { class: cls, ...rest } = props as Record<string, unknown>;
  if (cls) node.className = String(cls);
  Object.assign(node, rest);
  for (const c of children) node.append(c);
  return node;
}

export function mountTransactions(root: HTMLElement, deps: TransactionsDeps) {
  const t = deps.strings ?? en;
  const intake = new Intake(deps.storage);
  const readFile = deps.readFile ?? ((f: File) => f.text());
  // The mapping the owner is editing on screen. It is applied only when the owner continues.
  let working: Mapping | null = null;

  const live = el("p", { class: "tx-live" });
  live.setAttribute("aria-live", "polite");

  function render(state: IntakeState = intake.state): void {
    root.replaceChildren();
    root.append(el("h1", {}, t.title));
    switch (state.kind) {
      case "choose": return renderChoose();
      case "loading": return void root.append(el("p", { class: "tx-loading", role: "status" }, t.loading));
      case "error": return renderError(state.problem);
      case "mapping": return renderMapping(state);
      case "ready": return renderReady(state);
    }
  }

  async function chooseFile(file: File): Promise<void> {
    if (intake.refuseBySize(file.size)) return render();
    intake.state = { kind: "loading" };
    render();
    let text: string;
    try {
      text = await readFile(file);
    } catch {
      intake.state = { kind: "error", problem: "not-csv" };
      return render();
    }
    const loaded = intake.loadText(text);
    working = loaded.kind === "mapping" ? loaded.mapping : null;
    render();
  }

  function renderChoose(): void {
    const input = el("input", { type: "file", id: "tx-file", accept: ".csv,text/csv,text/plain" });
    input.addEventListener("change", () => { const f = input.files?.[0]; if (f) void chooseFile(f); });
    root.append(
      el("p", {}, t.intro),
      el("label", { htmlFor: "tx-file" }, t.chooseFile), input,
      el("p", {}, el("button", { type: "button", id: "tx-example", onclick: () => { intake.loadExample(EXAMPLE); working = intake.state.kind === "mapping" ? intake.state.mapping : null; render(); } }, t.useExample)),
      el("p", { class: "tx-empty" }, t.emptyState),
      el("p", { class: "tx-note" }, t.privacyNote),
    );
  }

  function renderError(problem: keyof TxStrings["problems"]): void {
    root.append(
      el("p", { class: "tx-error", role: "alert" }, t.problems[problem]),
      el("button", { type: "button", id: "tx-again", onclick: () => { intake.reset(); render(); } }, t.chooseAnother),
    );
  }

  function select(id: string, label: string, options: { value: string; text: string }[], value: string, onchange: (v: string) => void): HTMLElement {
    const s = el("select", { id });
    for (const o of options) s.append(el("option", { value: o.value }, o.text));
    s.value = value;
    s.addEventListener("change", () => onchange(s.value));
    return el("p", {}, el("label", { htmlFor: id }, label), " ", s);
  }

  function renderMapping(state: Extract<IntakeState, { kind: "mapping" }>): void {
    const cols = state.header.map((h, i) => ({ value: String(i), text: h.trim() === "" ? `(${i + 1})` : h }));
    const colOptions = [{ value: "", text: t.pickColumn }, ...cols];
    const m = working;
    const cont = el("button", { type: "button", id: "tx-continue" }, t.continue);
    const refresh = () => { cont.disabled = !(working && validWorking(working, state.header.length)); };
    const setWorking = (patch: (m: Mapping) => Mapping) => {
      const base: Mapping = working ?? { date: -1, description: -1, amount: { kind: "signed", col: -1 }, flipSign: false, dateFormat: "MM/DD/YYYY", delimiter: state.delimiter };
      working = patch(base);
      refresh();
    };
    const num = (v: string) => (v === "" ? -1 : Number(v));
    const amountKind = m?.amount.kind ?? "signed";

    const table = el("table", { class: "tx-preview" });
    table.append(el("caption", {}, t.previewTitle));
    table.append(el("thead", {}, el("tr", {}, ...state.header.map((h) => el("th", { scope: "col" }, h)))));
    table.append(el("tbody", {}, ...state.preview.map((r) => el("tr", {}, ...state.header.map((_, i) => el("td", {}, r[i] ?? ""))))));

    const amountBox = el("div", { id: "tx-amount-box" });
    const drawAmount = (kind: string) => {
      amountBox.replaceChildren();
      if (kind === "signed") {
        amountBox.append(
          select("tx-amount", t.colAmount, colOptions, m?.amount.kind === "signed" ? String(m.amount.col) : "", (v) => setWorking((x) => ({ ...x, amount: { kind: "signed", col: num(v) } }))),
        );
        const flip = el("input", { type: "checkbox", id: "tx-flip", checked: m?.flipSign ?? false });
        flip.addEventListener("change", () => setWorking((x) => ({ ...x, flipSign: flip.checked })));
        amountBox.append(el("p", { class: "tx-check" }, flip, " ", el("label", { htmlFor: "tx-flip" }, t.flipSign)));
      } else {
        const cur = working?.amount.kind === "split" ? working.amount : null;
        amountBox.append(
          select("tx-in", t.colIn, colOptions, cur ? String(cur.in) : "", (v) => setWorking((x) => ({ ...x, amount: { kind: "split", in: num(v), out: x.amount.kind === "split" ? x.amount.out : -1 } }))),
          select("tx-out", t.colOut, colOptions, cur ? String(cur.out) : "", (v) => setWorking((x) => ({ ...x, amount: { kind: "split", out: num(v), in: x.amount.kind === "split" ? x.amount.in : -1 } }))),
        );
      }
      refresh();
    };
    const kindSelect = select("tx-kind", t.amountKind, [{ value: "signed", text: t.amountSigned }, { value: "split", text: t.amountSplit }], amountKind, (v) => {
      setWorking((x) => ({ ...x, amount: v === "signed" ? { kind: "signed", col: -1 } : { kind: "split", in: -1, out: -1 } }));
      drawAmount(v);
    });
    drawAmount(amountKind);

    const delimiterSelect = select("tx-delimiter", t.delimiter, DELIMITERS.map((d) => ({ value: d, text: t.delimiterNames[d] })), state.delimiter, (v) => {
      intake.setDelimiter(v as Delimiter);
      working = intake.state.kind === "mapping" ? intake.state.mapping : null;
      render();
    });

    const sourceText = state.source === "saved" ? t.sourceSaved : state.source === "guessed" ? t.sourceGuessed : state.source === "example" ? t.sourceExample : t.sourceNone;
    cont.addEventListener("click", () => {
      if (!working) return;
      intake.setMapping(working);
      const result = intake.confirm();
      render();
      // A problem keeps the mapping screen and says what is wrong above it.
      if (result.kind === "error") root.querySelector("h1")!.after(el("p", { class: "tx-error", role: "alert" }, t.problems[result.problem]));
    });
    refresh();

    root.append(
      el("h2", {}, t.mappingTitle),
      el("p", {}, t.mappingHelp),
      el("p", { class: "tx-source" }, sourceText),
      el("p", { class: "tx-count" }, t.dataRows(state.dataRows)),
      table,
      select("tx-date", t.colDate, colOptions, m ? String(m.date) : "", (v) => setWorking((x) => ({ ...x, date: num(v) }))),
      select("tx-desc", t.colDescription, colOptions, m ? String(m.description) : "", (v) => setWorking((x) => ({ ...x, description: num(v) }))),
      kindSelect, amountBox,
      select("tx-format", t.dateFormat, DATE_FORMATS.map((f) => ({ value: f, text: f })), m?.dateFormat ?? "MM/DD/YYYY", (v) => setWorking((x) => ({ ...x, dateFormat: v as DateFormat }))),
      delimiterSelect,
      el("p", {}, el("button", { type: "button", id: "tx-back", onclick: () => { intake.reset(); render(); } }, t.back), " ", cont),
    );
  }

  function renderReady(state: Extract<IntakeState, { kind: "ready" }>): void {
    root.append(el("h2", { id: "tx-ready" }, t.readyTitle(state.rows.length)));
    if (state.ambiguousAmounts > 0) root.append(el("p", { class: "tx-note" }, t.ambiguousNote(state.ambiguousAmounts)));
    if (state.errorCount > 0) {
      root.append(el("h3", {}, t.errorsTitle(Math.min(state.errorCount, MAX_ROW_ERRORS), state.errorCount)), el("ul", { class: "tx-errors" }, ...state.errors.map((e) => el("li", {}, t.rowError(e.row, e.kind)))));
    }
    root.append(el("p", { class: "tx-note" }, t.readyNext), el("button", { type: "button", id: "tx-reset", onclick: () => { intake.reset(); working = null; render(); } }, t.startOver));
  }

  render();
  return { intake, render, chooseFile };
}

function validWorking(m: Mapping, columns: number): boolean {
  const ok = (n: number) => Number.isInteger(n) && n >= 0 && n < columns;
  if (!ok(m.date) || !ok(m.description)) return false;
  return m.amount.kind === "signed" ? ok(m.amount.col) : ok(m.amount.in) && ok(m.amount.out) && m.amount.in !== m.amount.out;
}
