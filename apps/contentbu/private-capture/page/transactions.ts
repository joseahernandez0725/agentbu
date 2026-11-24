// The transactions screen (business-data tasks 1.4 and 4.2 to 4.4). DOM code lives here and nowhere else in the feature.
// Every owner-facing string comes from the strings tables (English and Spanish); text from the file is always inserted as text,
// never as HTML. Descriptions as written in the file never get here: the screen only ever holds cleaned descriptions.
import type { ClockPort, CloudSummaryPort, RemotePort, StoragePort, TransactionModelPort } from "../src/ports";
import { makeCancelToken } from "../src/summary/summarize";
import { readSummaryConsent, summarizeBusinessColumn, writeSummaryConsent } from "../src/transactions/summary";
import { buildOutbound } from "../src/transactions/payload";
import { readSendConsent, writeSendConsent } from "../src/transactions/sendConsent";
import { MAX_ROWS_PER_REQUEST, type TransactionSendPort, type TxSendFailure } from "../src/transactions/sendClient";
import type { SummaryTotals } from "../src/transactions/summaryPayload";
import type { DeviceState } from "../src/types";
import { readBusinessLine, saveBusinessLine, BUSINESS_LINE_MAX, clearBusinessLine } from "../src/transactions/businessLine";
import { applyDecisions, businessAmount, columnOf, confirmSuggestions, counts, isConfirmable, decideMerchant, mixedMerchants, move, setPercent, unsureMerchants, validPercent, type Column, type LabeledRow } from "../src/transactions/columns";
import { DATE_FORMATS, type DateFormat } from "../src/transactions/csv/dates";
import type { Mapping } from "../src/transactions/csv/mapping";
import { DELIMITERS, type Delimiter } from "../src/transactions/csv/parse";
import { EXAMPLE } from "../src/transactions/example";
import { Intake, MAX_ROW_ERRORS, type IntakeState } from "../src/transactions/intake";
import { formatMoney } from "../src/transactions/money";
import { clearRules, loadRules, saveRules } from "../src/transactions/rules";
import { classifyRows, makeCancel, type CancelToken, type ReasonId, type RouterStats } from "../src/transactions/router";
import { prepareRows } from "../src/transactions/rows";
import type { MerchantRule, TxnRow } from "../src/transactions/types";
import { en, type TxStrings } from "./strings.tx.en";
import { es } from "./strings.tx.es";

export const LANG_KEY = "pc.lang";
export const TABLES: Record<"en" | "es", TxStrings> = { en, es };
const PAGE = 300;

export interface TransactionsDeps {
  storage: StoragePort;
  /** Fixes the language (tests). Without it the saved choice, then the browser's language, decide. */
  strings?: TxStrings;
  /** Reads a chosen file as text. Replaced in tests (jsdom has no `File.text`). */
  readFile?: (file: File) => Promise<string>;
  /** The on-device model, or none: then simple rules and the owner decide. */
  model?: TransactionModelPort | null;
  clock?: ClockPort;
  /** The cloud model for the summary of the business column, and Remote Config for its region parameter. Absent: the button says it is not available. */
  cloud?: CloudSummaryPort | null;
  /** The client that sends the rows of the cloud column to the owner's business (task 8). Absent: the button says it is not set up. */
  send?: TransactionSendPort | null;
  remote?: RemotePort | null;
  /** The date written in a rule. */
  today?: () => string;
}

const systemClock: ClockPort = {
  setTimeout: (fn, ms) => setTimeout(fn, ms),
  clearTimeout: (h) => clearTimeout(h as ReturnType<typeof setTimeout>),
  setInterval: (fn, ms) => setInterval(fn, ms),
  clearInterval: (h) => clearInterval(h as ReturnType<typeof setInterval>),
  now: () => Date.now(),
};

function el<K extends keyof HTMLElementTagNameMap>(tag: K, props: Partial<HTMLElementTagNameMap[K]> & { class?: string; aria?: Record<string, string> } = {}, ...children: (Node | string)[]): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  const { class: cls, aria, ...rest } = props as Record<string, unknown>;
  if (cls) node.className = String(cls);
  Object.assign(node, rest);
  if (aria) for (const [k, v] of Object.entries(aria as Record<string, string>)) node.setAttribute(`aria-${k}`, v);
  for (const c of children) node.append(c);
  return node;
}

function initialLanguage(storage: StoragePort): "en" | "es" {
  // A link from the capture page can say which language to open in (`?lang=es`); the choice is then kept like a click on the buttons.
  const asked = typeof location !== "undefined" ? new URLSearchParams(location.search).get("lang") : null;
  if (asked === "en" || asked === "es") { storage.set(LANG_KEY, asked); return asked; }
  const saved = storage.get(LANG_KEY);
  if (saved === "en" || saved === "es") return saved;
  return typeof navigator !== "undefined" && /^es\b/i.test(navigator.language ?? "") ? "es" : "en";
}

/** "the home depot|out" is shown as the merchant and its direction. */
const merchantName = (key: string) => key.slice(0, key.lastIndexOf("|"));
const merchantDirection = (key: string): "in" | "out" => (key.endsWith("|in") ? "in" : "out");

export function mountTransactions(root: HTMLElement, deps: TransactionsDeps) {
  const fixed = deps.strings ?? null;
  let lang: "en" | "es" = initialLanguage(deps.storage);
  const t = (): TxStrings => fixed ?? TABLES[lang];
  const intake = new Intake(deps.storage);
  const readFile = deps.readFile ?? ((f: File) => f.text());
  const model = deps.model ?? null;
  const clock = deps.clock ?? systemClock;
  const today = deps.today ?? (() => new Date().toISOString().slice(0, 10));

  // The mapping the owner is editing on screen. It is applied only when the owner continues.
  let working: Mapping | null = null;
  // What the check produced.
  let txn: TxnRow[] | null = null;
  let rows: LabeledRow[] | null = null;
  let rules: Record<string, MerchantRule> = {};
  let stats: RouterStats | null = null;
  let cancelled = false;
  let checking: { done: number; total: number; cancel: CancelToken } | null = null;
  let modelState: DeviceState | null = null;
  let downloadPercent: number | null = null;
  let status = "";
  let tab: Column = "stays";
  /** The percentage dialog: for one merchant (all its rows, saved as a rule) or for one row only (no rule saved). */
  let percentFor: { merchantKey: string; rowKey?: string; scope: "merchant" | "row"; invalid: boolean } | null = null;
  /** The cloud summary: only ever in memory. */
  let summaryUi:
    | { kind: "idle" }
    | { kind: "consent" }
    | { kind: "running"; cancel: ReturnType<typeof makeCancelToken> }
    | { kind: "done"; sentences: string[]; leftOut: number; totals: SummaryTotals }
    | { kind: "problem"; problem: keyof TxStrings["summaryProblems"] } = { kind: "idle" };
  const limit: Record<Column, number> = { stays: PAGE, cloud: PAGE };
  let progressText: HTMLElement | null = null;
  let progressBar: HTMLProgressElement | null = null;

  const directionText = (key: string) => (merchantDirection(key) === "in" ? t().directionIn : t().directionOut);

  function resetResults(): void {
    txn = null; rows = null; stats = null; cancelled = false; checking = null; status = ""; tab = "stays"; limit.stays = PAGE; limit.cloud = PAGE; percentFor = null; dropSummary(); dropSend();
  }

  function header(): HTMLElement {
    const bar = el("div", { class: "tx-lang" });
    for (const code of ["en", "es"] as const) {
      const b = el("button", { type: "button", class: "secondary", id: `tx-lang-${code}` }, TABLES[code].languageName);
      b.setAttribute("aria-pressed", String(!fixed && lang === code));
      b.addEventListener("click", () => { lang = code; deps.storage.set(LANG_KEY, code); render(); });
      bar.append(b);
    }
    return bar;
  }

  function render(state: IntakeState = intake.state): void {
    root.replaceChildren();
    root.lang = fixed ? "en" : lang;
    // "./" is the capture page next to this one: /private-capture/ when hosted, /page/ on the development server.
    root.append(header(), el("p", { class: "tx-note" }, el("a", { href: "./", id: "tx-to-capture" }, t().backToCapture)), el("h1", {}, t().title));
    if (status) root.append(el("p", { class: "tx-status", role: "status" }, status));
    if (checking) return renderChecking();
    if (rows) return renderColumns();
    switch (state.kind) {
      case "choose": return renderChoose();
      case "loading": return void root.append(el("p", { class: "tx-loading", role: "status" }, t().loading));
      case "error": return renderError(state.problem);
      case "mapping": return renderMapping(state);
      case "ready": return renderReady(state);
    }
  }

  async function chooseFile(file: File): Promise<void> {
    resetResults();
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
    // The example comes first: a visitor with no bank file (a judge) sees it before anything else. The model strip tells, before a file
    // is chosen, whether the model on this computer can be used and, if not, that the page still works and how to turn it on.
    root.append(
      el("p", {}, t().intro),
      el("p", {}, el("button", { type: "button", id: "tx-example", onclick: () => { resetResults(); intake.loadExample(EXAMPLE); working = intake.state.kind === "mapping" ? intake.state.mapping : null; render(); } }, t().useExample)),
      el("p", { class: "tx-note", id: "tx-example-note" }, t().exampleNote),
      el("label", { htmlFor: "tx-file" }, t().chooseFile), input,
      el("p", { class: "tx-empty" }, t().emptyState),
      ...modelStrip(),
      el("p", { class: "tx-note" }, t().privacyNote),
    );
  }

  /** The state of the model on this computer, the help when it is not available, and the download button when it can be downloaded. */
  function modelStrip(): HTMLElement[] {
    const s = t();
    const ms = modelState;
    const nodes: HTMLElement[] = [el("p", { class: "tx-model-state", id: "tx-model-state" }, ms === "available" ? s.stateAvailable : ms === "downloadable" ? s.stateDownloadable : ms === "downloading" ? s.stateDownloading : ms === "unavailable" ? s.stateUnavailable : "")];
    if (ms === "unavailable") {
      nodes.push(el("p", { class: "tx-note", id: "tx-model-works" }, s.stateUnavailableWorks), el("p", { class: "tx-note", id: "tx-model-how" }, s.stateUnavailableHow));
    }
    if (ms === "downloadable" && model) {
      const dl = el("button", { type: "button", class: "secondary", id: "tx-download" }, downloadPercent === null ? s.downloadButton : s.downloadProgress(downloadPercent));
      dl.addEventListener("click", async () => {
        dl.disabled = true;
        try {
          await model.download((f) => { downloadPercent = Math.round(f * 100); dl.textContent = t().downloadProgress(downloadPercent); });
        } catch { /* the state below says what is possible */ }
        downloadPercent = null;
        await refreshState();
        render();
      });
      nodes.push(el("p", {}, dl));
    }
    return nodes;
  }

  function renderError(problem: keyof TxStrings["problems"]): void {
    root.append(
      el("p", { class: "tx-error", role: "alert" }, t().problems[problem]),
      el("button", { type: "button", id: "tx-again", onclick: () => { intake.reset(); resetResults(); render(); } }, t().chooseAnother),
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
    const s = t();
    const cols = state.header.map((h, i) => ({ value: String(i), text: h.trim() === "" ? `(${i + 1})` : h }));
    const colOptions = [{ value: "", text: s.pickColumn }, ...cols];
    const m = working;
    const cont = el("button", { type: "button", id: "tx-continue" }, s.continue);
    const refresh = () => { cont.disabled = !(working && validWorking(working, state.header.length)); };
    const setWorking = (patch: (m: Mapping) => Mapping) => {
      const base: Mapping = working ?? { date: -1, description: -1, amount: { kind: "signed", col: -1 }, flipSign: false, dateFormat: "MM/DD/YYYY", delimiter: state.delimiter };
      working = patch(base);
      refresh();
    };
    const num = (v: string) => (v === "" ? -1 : Number(v));
    const amountKind = m?.amount.kind ?? "signed";

    const table = el("table", { class: "tx-preview" });
    table.append(el("caption", {}, s.previewTitle));
    table.append(el("thead", {}, el("tr", {}, ...state.header.map((h) => el("th", { scope: "col" }, h)))));
    table.append(el("tbody", {}, ...state.preview.map((r) => el("tr", {}, ...state.header.map((_, i) => el("td", {}, r[i] ?? ""))))));

    const amountBox = el("div", { id: "tx-amount-box" });
    const drawAmount = (kind: string) => {
      amountBox.replaceChildren();
      if (kind === "signed") {
        amountBox.append(
          select("tx-amount", s.colAmount, colOptions, m?.amount.kind === "signed" ? String(m.amount.col) : "", (v) => setWorking((x) => ({ ...x, amount: { kind: "signed", col: num(v) } }))),
        );
        const flip = el("input", { type: "checkbox", id: "tx-flip", checked: m?.flipSign ?? false });
        flip.addEventListener("change", () => setWorking((x) => ({ ...x, flipSign: flip.checked })));
        amountBox.append(el("p", { class: "tx-check" }, flip, " ", el("label", { htmlFor: "tx-flip" }, s.flipSign)));
      } else {
        const cur = working?.amount.kind === "split" ? working.amount : null;
        amountBox.append(
          select("tx-in", s.colIn, colOptions, cur ? String(cur.in) : "", (v) => setWorking((x) => ({ ...x, amount: { kind: "split", in: num(v), out: x.amount.kind === "split" ? x.amount.out : -1 } }))),
          select("tx-out", s.colOut, colOptions, cur ? String(cur.out) : "", (v) => setWorking((x) => ({ ...x, amount: { kind: "split", out: num(v), in: x.amount.kind === "split" ? x.amount.in : -1 } }))),
        );
      }
      refresh();
    };
    const kindSelect = select("tx-kind", s.amountKind, [{ value: "signed", text: s.amountSigned }, { value: "split", text: s.amountSplit }], amountKind, (v) => {
      setWorking((x) => ({ ...x, amount: v === "signed" ? { kind: "signed", col: -1 } : { kind: "split", in: -1, out: -1 } }));
      drawAmount(v);
    });
    drawAmount(amountKind);

    const delimiterSelect = select("tx-delimiter", s.delimiter, DELIMITERS.map((d) => ({ value: d, text: s.delimiterNames[d] })), state.delimiter, (v) => {
      intake.setDelimiter(v as Delimiter);
      working = intake.state.kind === "mapping" ? intake.state.mapping : null;
      render();
    });

    const sourceText = state.source === "saved" ? s.sourceSaved : state.source === "guessed" ? s.sourceGuessed : state.source === "example" ? s.sourceExample : s.sourceNone;
    cont.addEventListener("click", () => {
      if (!working) return;
      intake.setMapping(working);
      const result = intake.confirm();
      afterConfirm();
      render();
      // A problem keeps the mapping screen and says what is wrong above it.
      if (result.kind === "error") root.querySelector("h1")!.after(el("p", { class: "tx-error", role: "alert" }, t().problems[result.problem]));
    });
    refresh();

    root.append(
      el("h2", {}, s.mappingTitle),
      el("p", {}, s.mappingHelp),
      el("p", { class: "tx-source" }, sourceText),
      el("p", { class: "tx-count" }, s.dataRows(state.dataRows)),
      table,
      select("tx-date", s.colDate, colOptions, m ? String(m.date) : "", (v) => setWorking((x) => ({ ...x, date: num(v) }))),
      select("tx-desc", s.colDescription, colOptions, m ? String(m.description) : "", (v) => setWorking((x) => ({ ...x, description: num(v) }))),
      kindSelect, amountBox,
      select("tx-format", s.dateFormat, DATE_FORMATS.map((f) => ({ value: f, text: f })), m?.dateFormat ?? "MM/DD/YYYY", (v) => setWorking((x) => ({ ...x, dateFormat: v as DateFormat }))),
      delimiterSelect,
      el("p", {}, el("button", { type: "button", id: "tx-back", onclick: () => { intake.reset(); resetResults(); render(); } }, s.back), " ", cont),
    );
  }

  /** When the mapping is confirmed, the rows go through the Code_Layer, the Third_Party_Rule and the keys, once. */
  function afterConfirm(): void {
    const st = intake.state;
    if (st.kind === "ready") {
      txn = prepareRows(st.rows);
      rules = loadRules(deps.storage);
      void refreshState();
    }
  }

  async function refreshState(): Promise<void> {
    if (!model) modelState = "unavailable";
    else {
      try { modelState = await model.state(); } catch { modelState = "unavailable"; }
    }
    if ((intake.state.kind === "ready" || intake.state.kind === "choose") && !rows && !checking) render();
  }

  function renderReady(state: Extract<IntakeState, { kind: "ready" }>): void {
    const s = t();
    root.append(el("h2", { id: "tx-ready" }, s.readyTitle(state.rows.length)));
    if (state.ambiguousAmounts > 0) root.append(el("p", { class: "tx-note" }, s.ambiguousNote(state.ambiguousAmounts)));
    if (state.errorCount > 0) {
      root.append(el("h3", {}, s.errorsTitle(Math.min(state.errorCount, MAX_ROW_ERRORS), state.errorCount)), el("ul", { class: "tx-errors" }, ...state.errors.map((e) => el("li", {}, s.rowError(e.row, e.kind)))));
    }

    // The business line, asked once before the first check (Requirement 6.9).
    const saved = readBusinessLine(deps.storage) ?? "";
    const line = el("input", { type: "text", id: "tx-line", maxLength: BUSINESS_LINE_MAX, value: saved });
    line.setAttribute("autocomplete", "off");
    const count = el("span", { class: "tx-line-count", id: "tx-line-count" }, s.businessLineCount(saved.length));
    const emptyNote = el("p", { class: "tx-note", id: "tx-line-empty" }, saved === "" ? s.businessLineEmpty : "");
    line.addEventListener("input", () => { count.textContent = t().businessLineCount(line.value.length); emptyNote.textContent = line.value.trim() === "" ? t().businessLineEmpty : ""; });
    root.append(
      el("label", { htmlFor: "tx-line", class: "tx-line-label" }, s.businessLineLabel),
      line, " ", count,
      el("p", { class: "tx-note" }, s.businessLineHelp),
      el("p", { class: "tx-note" }, s.businessLineExample),
      emptyNote,
    );

    // The model on this computer.
    root.append(...modelStrip());
    root.append(
      el("p", {}, el("button", { type: "button", id: "tx-check", onclick: () => void runCheck(line.value) }, s.checkButton)),
      el("p", { class: "tx-note" }, s.privacyNote),
      el("button", { type: "button", class: "secondary", id: "tx-reset", onclick: () => { intake.reset(); resetResults(); working = null; render(); } }, s.startOver),
    );
  }

  async function runCheck(lineText: string): Promise<void> {
    if (intake.state.kind !== "ready" || !txn) return;
    saveBusinessLine(deps.storage, lineText);
    const cancel = makeCancel();
    checking = { done: 0, total: 0, cancel };
    cancelled = false;
    status = "";
    render();
    const result = await classifyRows(txn, {
      model, clock, rules, businessLine: readBusinessLine(deps.storage), useModel: true,
    }, {
      cancel,
      onProgress: (p) => {
        if (checking) { checking.done = p.done; checking.total = p.total; }
        if (progressText) progressText.textContent = t().checking(p.done, p.total);
        if (progressBar) { progressBar.max = p.total; progressBar.value = p.done; }
      },
    });
    cancelled = result.stats.cancelled;
    stats = result.stats;
    rows = applyDecisions(txn, result.decisions);
    checking = null;
    status = cancelled ? t().cancelled : "";
    render();
  }

  function renderChecking(): void {
    const s = t();
    progressText = el("p", { id: "tx-progress-text", role: "status" }, s.checking(checking?.done ?? 0, checking?.total ?? 0));
    progressBar = el("progress", { id: "tx-progress", max: Math.max(1, checking?.total ?? 1), value: checking?.done ?? 0 });
    root.append(progressText, progressBar, el("p", { class: "tx-note" }, s.checkingNote),
      el("button", { type: "button", id: "tx-cancel", onclick: () => { if (checking) checking.cancel.cancelled = true; } }, s.cancel));
  }

  // ---- the columns ----

  function reasonText(reason: ReasonId): string {
    const s = t();
    if (reason.startsWith("rule:")) {
      const name = reason.slice(5);
      return s.ruleReason(s.ruleNames[name] ?? name);
    }
    return s.reasons[reason as keyof TxStrings["reasons"]] ?? "";
  }

  /** Who suggested it: the model on this device, or the named rule. */
  function suggestionText(reason: ReasonId): string {
    const s = t();
    if (reason.startsWith("rule:")) { const name = reason.slice(5); return s.suggestedByRule(s.ruleNames[name] ?? name); }
    return reasonText(reason);
  }

  function modeLine(): string {
    const s = t();
    if (!stats) return "";
    const usedModel = stats.modelCalls > 0 && stats.modelFailures < stats.modelCalls;
    return usedModel ? s.modeModel : s.modeRules;
  }

  function changeRows(next: LabeledRow[], nextRules: Record<string, MerchantRule>): void {
    rows = next;
    rules = nextRules;
    saveRules(deps.storage, rules);
    dropSummary(); // the sentences were about other rows
    dropSend(); // the answer of a send was about other rows
  }

  // ---- the cloud summary of the business column (task 6A) ----

  /** The sentences are kept in memory only, for as long as the rows they describe are unchanged. */
  // ---- sending the rows of the cloud column to the owner's business (task 8, minimal version) ----

  /** The answer of the last send, in memory only; a number says which send it belongs to, so a late answer is ignored. */
  let sendUi:
    | { kind: "idle" }
    | { kind: "consent" }
    | { kind: "sending" }
    | { kind: "done"; saved: number; already: number }
    | { kind: "problem"; problem: TxSendFailure | "declined" } = { kind: "idle" };
  let sendRun = 0;
  function dropSend(): void { sendRun += 1; sendUi = { kind: "idle" }; }

  async function runSend(): Promise<void> {
    if (!rows) return;
    // The ONE payload function: exactly the rows of the cloud column, five fields each, and nothing else.
    const out = buildOutbound(rows);
    if (out.length === 0) return;
    if (!deps.send) { sendUi = { kind: "problem", problem: "not-configured" }; render(); return; }
    if (out.length > MAX_ROWS_PER_REQUEST) { sendUi = { kind: "problem", problem: "too-many" }; render(); return; }
    const run = (sendRun += 1);
    sendUi = { kind: "sending" };
    render();
    const result = await deps.send.send(out);
    if (run !== sendRun) return; // the rows changed while it was sending: this answer is about other rows
    sendUi = result.kind === "saved" ? { kind: "done", saved: result.stored + result.replaced, already: result.unchanged } : { kind: "problem", problem: result.reason };
    render();
  }

  /** The panel under the cloud column: the button (disabled until there is something to send), its own consent, and the answer. */
  function renderSend(count: number): HTMLElement {
    const s = t();
    const ui = sendUi;
    const box = el("div", { class: "tx-send", id: "tx-send" }, el("h4", {}, s.sendTitle), el("p", { class: "tx-note" }, s.sendNote));
    if (ui.kind === "consent") {
      const allow = el("button", { type: "button", id: "tx-send-allow" }, s.sendConsentAllow);
      allow.addEventListener("click", () => { writeSendConsent(deps.storage, true); void runSend(); });
      const decline = el("button", { type: "button", class: "secondary", id: "tx-send-decline" }, s.sendConsentDecline);
      decline.addEventListener("click", () => { writeSendConsent(deps.storage, false); sendUi = { kind: "problem", problem: "declined" }; render(); });
      box.append(el("div", { class: "tx-consent", id: "tx-send-consent-panel", role: "group", aria: { labelledby: "tx-send-consent-title" } },
        el("h4", { id: "tx-send-consent-title" }, s.sendConsentTitle), el("p", {}, s.sendConsentWhat), el("p", {}, s.sendConsentTo),
        el("p", { class: "tx-note" }, s.sendConsentReplace), el("p", { class: "tx-note" }, s.sendConsentChange), el("p", {}, allow, " ", decline)));
      return box;
    }
    const button = el("button", { type: "button", id: "tx-send-button" }, ui.kind === "sending" ? s.sendSending : s.sendButton);
    button.disabled = count === 0 || ui.kind === "sending";
    button.addEventListener("click", () => {
      if (button.disabled) return;
      const answer = readSendConsent(deps.storage);
      if (answer === "unasked") { sendUi = { kind: "consent" }; render(); return; }
      if (answer === "off") { sendUi = { kind: "problem", problem: "declined" }; render(); return; }
      void runSend();
    });
    box.append(el("p", {}, button));
    if (count === 0) box.append(el("p", { class: "tx-note", id: "tx-send-nothing" }, s.sendNothing));
    const consent = readSendConsent(deps.storage);
    if (consent !== "unasked") {
      const toggle = el("input", { type: "checkbox", id: "tx-send-consent", checked: consent === "on" });
      toggle.addEventListener("change", () => { writeSendConsent(deps.storage, toggle.checked); sendUi = { kind: "idle" }; render(); });
      box.append(el("p", { class: "tx-check" }, toggle, " ", el("label", { htmlFor: "tx-send-consent" }, s.sendConsentToggle)));
    }
    if (ui.kind === "problem") box.append(el("p", { class: "tx-error", id: "tx-send-problem", role: "alert" }, s.sendProblems[ui.problem]));
    if (ui.kind === "done") box.append(el("p", { class: "tx-status", id: "tx-send-result", role: "status" }, s.sendSaved(ui.saved, ui.already)), el("p", { class: "tx-note" }, s.sendStays));
    return box;
  }

  function dropSummary(): void {
    if (summaryUi.kind === "running") summaryUi.cancel.cancel();
    summaryUi = { kind: "idle" };
  }

  async function runSummary(): Promise<void> {
    if (!rows) return;
    if (!deps.cloud || !deps.remote) { summaryUi = { kind: "problem", problem: "unavailable" }; render(); return; }
    const cancel = makeCancelToken();
    summaryUi = { kind: "running", cancel };
    render();
    const out = await summarizeBusinessColumn({ model: deps.cloud, remote: deps.remote, storage: deps.storage, clock, language: fixed ? "en" : lang }, rows, cancel);
    if (summaryUi.kind !== "running" || summaryUi.cancel !== cancel) return; // the rows changed meanwhile: this answer is about other rows
    if (out.kind === "summary") summaryUi = { kind: "done", sentences: out.sentences, leftOut: out.leftOut, totals: out.totals };
    else if (out.kind === "needs-consent") summaryUi = { kind: "consent" };
    else summaryUi = { kind: "problem", problem: out.problem };
    render();
  }

  function renderSummary(): HTMLElement {
    const s = t();
    const box = el("section", { class: "tx-summary", id: "tx-summary" }, el("h3", {}, s.summaryTitle), el("p", { class: "tx-note" }, s.summaryNote));
    const ui = summaryUi;
    if (ui.kind === "consent") {
      const allow = el("button", { type: "button", id: "tx-summary-allow" }, s.summaryConsentAllow);
      allow.addEventListener("click", () => { writeSummaryConsent(deps.storage, true); void runSummary(); });
      const decline = el("button", { type: "button", class: "secondary", id: "tx-summary-decline" }, s.summaryConsentDecline);
      decline.addEventListener("click", () => { writeSummaryConsent(deps.storage, false); summaryUi = { kind: "problem", problem: "declined" }; render(); });
      box.append(el("div", { class: "tx-consent", id: "tx-summary-consent-panel", role: "group", aria: { labelledby: "tx-summary-consent-title" } },
        el("h4", { id: "tx-summary-consent-title" }, s.summaryConsentTitle),
        el("p", {}, s.summaryConsentWhat), el("p", {}, s.summaryConsentTo),
        el("p", { class: "tx-note" }, s.summaryConsentTerms), el("p", { class: "tx-note" }, s.summaryConsentRegion), el("p", { class: "tx-note" }, s.summaryConsentChange),
        el("p", {}, allow, " ", decline)));
      return box;
    }
    if (ui.kind === "running") {
      box.append(el("p", { id: "tx-summary-running", role: "status" }, s.summaryRunning),
        el("button", { type: "button", class: "secondary", id: "tx-summary-cancel", onclick: () => ui.cancel.cancel() }, s.cancel));
      return box;
    }
    const button = el("button", { type: "button", id: "tx-summarize" }, s.summaryButton);
    button.addEventListener("click", () => {
      summaryUi = { kind: "idle" };
      if (!deps.cloud || !deps.remote) { summaryUi = { kind: "problem", problem: "unavailable" }; render(); return; }
      // The consent question comes first and needs no call: nothing is asked of anyone until the owner has said yes.
      const answer = readSummaryConsent(deps.storage);
      const hasRows = (rows ?? []).some((r) => columnOf(r) === "cloud");
      if (hasRows && answer === "unasked") { summaryUi = { kind: "consent" }; render(); return; }
      if (hasRows && answer === "off") { summaryUi = { kind: "problem", problem: "declined" }; render(); return; }
      void runSummary();
    });
    box.append(el("p", {}, button));
    const consent = readSummaryConsent(deps.storage);
    if (consent !== "unasked") {
      const toggle = el("input", { type: "checkbox", id: "tx-summary-consent", checked: consent === "on" });
      toggle.addEventListener("change", () => { writeSummaryConsent(deps.storage, toggle.checked); summaryUi = { kind: "idle" }; render(); });
      box.append(el("p", { class: "tx-check" }, toggle, " ", el("label", { htmlFor: "tx-summary-consent" }, s.summaryConsentToggle)));
    }
    if (ui.kind === "problem") box.append(el("p", { class: "tx-error", id: "tx-summary-problem", role: "alert" }, s.summaryProblems[ui.problem]));
    if (ui.kind === "done") {
      const list = el("ol", { class: "tx-summary-sentences" });
      for (const sentence of ui.sentences) list.append(el("li", {}, sentence)); // text, never HTML
      box.append(
        el("div", { class: "tx-answer", id: "tx-summary-answer" },
          el("p", { class: "tx-answer-label" }, el("strong", {}, s.summaryLabel)), list,
          el("p", { class: "tx-note" }, s.summaryTotals(formatMoney(ui.totals.income), formatMoney(ui.totals.expenses), formatMoney(ui.totals.net))),
          ...(ui.leftOut > 0 ? [el("p", { class: "tx-note", id: "tx-summary-left-out" }, s.summaryLeftOut(ui.leftOut))] : []),
          el("p", { class: "tx-note" }, s.summaryNotStored)),
      );
    }
    return box;
  }

  function rowItem(row: LabeledRow, perMerchant: Map<string, number>): HTMLElement {
    const s = t();
    const column = columnOf(row);
    const name = merchantName(row.merchantKey);
    const n = perMerchant.get(row.merchantKey) ?? 1;
    const li = el("li", { class: `tx-row tx-${row.label}` });
    li.append(
      el("div", { class: "tx-row-top" }, el("span", { class: "tx-date" }, row.date), " ", el("span", { class: "tx-amount" }, formatMoney(row.cents))),
      el("div", { class: "tx-desc" }, row.cleaned),
      el("div", { class: "tx-meta" },
        el("strong", {}, row.suggested ? s.toConfirmLabel : s.labels[row.label]), " · ", s.sources[row.source], " · ", reasonText(row.reason),
        row.removed.total > 0 ? ` · ${s.removedCount(row.removed.total)}` : ""),
    );
    if (row.label === "mixed") {
      li.append(el("div", { class: "tx-note tx-mixed-note" }, row.percent === undefined ? s.mixedStays : s.mixedRowLine(row.percent, formatMoney(businessAmount(row)))));
    }
    const target: Column = column === "cloud" ? "stays" : "cloud";
    const all = el("button", { type: "button", class: "tx-move" }, target === "cloud" ? s.moveToCloud(name, n) : s.moveToStays(name, n));
    all.addEventListener("click", () => doMove(row, target, "merchant"));
    const one = el("button", { type: "button", class: "secondary tx-move-one" }, s.onlyThisRow(name));
    one.addEventListener("click", () => doMove(row, target, "row"));
    const actions = el("div", { class: "tx-actions" }, all, " ", one);
    if (row.label === "mixed") {
      const setAll = el("button", { type: "button", class: "secondary tx-set-percent" }, row.percent === undefined ? s.setPercentButton(name) : s.changePercentButton(name));
      setAll.addEventListener("click", () => openPercent(row.merchantKey, "merchant", row.rowKey));
      actions.append(" ", setAll);
    }
    // Every row, in either column, can have a percentage of its own for that one row (it saves no rule).
    const setOne = el("button", { type: "button", class: "secondary tx-set-percent-one" }, s.setPercentOneRow(name));
    setOne.addEventListener("click", () => openPercent(row.merchantKey, "row", row.rowKey));
    actions.append(" ", setOne);
    // Every row, in either column, lets the owner choose Business, Personal or Mixed for its merchant, as the review list does.
    const choose = el("div", { class: "tx-actions tx-choose" });
    for (const label of ["business", "personal", "mixed"] as const) {
      const b = el("button", { type: "button", class: "secondary tx-decide tx-row-decide" }, s.labels[label]);
      b.setAttribute("aria-label", s.helperChoose(s.labels[label], name));
      b.setAttribute("aria-pressed", String(!row.suggested && row.label === label));
      b.addEventListener("click", () => decideRow(row, label));
      choose.append(b, " ");
    }
    li.append(choose, actions);
    return li;
  }

  /**
   * The owner's choice for the whole merchant of a row (a rule). Mixed only opens the percentage dialog: no row changes and no rule is
   * saved until a percentage is saved, so cancelling saves nothing and the dialog opens again next time (requirement 9.8).
   */
  function decideRow(row: LabeledRow, label: "business" | "personal" | "mixed"): void {
    if (!rows) return;
    if (label === "mixed") { openPercent(row.merchantKey, "merchant", row.rowKey); return; }
    const r = decideMerchant(rows, row.merchantKey, label, rules, today());
    changeRows(r.rows, r.rules);
    status = t().movedN(r.rows.filter((x) => x.merchantKey === row.merchantKey).length);
    render();
  }

  function openPercent(merchantKey: string, scope: "merchant" | "row", rowKey?: string): void {
    percentFor = { merchantKey, scope, ...(rowKey !== undefined ? { rowKey } : {}), invalid: false };
    render();
    (root.querySelector("#tx-percent-input") as HTMLInputElement | null)?.focus();
  }

  /** The percentage dialog: a labelled number input from 1 to 99, a way to confirm and a way to cancel. 0 and 100 are refused. */
  function percentDialog(): HTMLElement | null {
    if (!percentFor || !rows) return null;
    const s = t();
    const pf = percentFor;
    const name = merchantName(pf.merchantKey);
    const current = rows.find((r) => r.merchantKey === pf.merchantKey && r.percent !== undefined)?.percent;
    const input = el("input", { type: "number", id: "tx-percent-input", min: "1", max: "99", step: "1", value: current === undefined ? "" : String(current) });
    input.setAttribute("inputmode", "numeric");
    input.setAttribute("aria-describedby", "tx-percent-help");
    const error = el("p", { class: "tx-error", id: "tx-percent-error", role: "alert" }, pf.invalid ? s.percentInvalid : "");
    const save = (): void => {
      const text = input.value.trim();
      const value = /^\d{1,3}$/.test(text) ? Number(text) : NaN;
      if (!validPercent(value) || !rows) { percentFor = { ...pf, invalid: true }; render(); (root.querySelector("#tx-percent-input") as HTMLInputElement | null)?.focus(); return; }
      const r = setPercent(rows, { merchantKey: pf.merchantKey, ...(pf.rowKey !== undefined ? { rowKey: pf.rowKey } : {}) }, value, pf.scope, rules, today());
      if (!r.ok) return;
      changeRows(r.rows, r.rules);
      percentFor = null;
      status = t().percentSaved(name, value, r.changed);
      render();
    };
    const saveButton = el("button", { type: "button", id: "tx-percent-save" }, pf.scope === "merchant" ? s.percentSave : s.percentSaveOne);
    saveButton.addEventListener("click", save);
    input.addEventListener("keydown", (e) => { if ((e as KeyboardEvent).key === "Enter") { e.preventDefault(); save(); } if ((e as KeyboardEvent).key === "Escape") { percentFor = null; render(); } });
    const cancel = el("button", { type: "button", class: "secondary", id: "tx-percent-cancel" }, s.percentCancel);
    cancel.addEventListener("click", () => { percentFor = null; render(); });
    return el("section", { class: "tx-percent", id: "tx-percent", role: "group", aria: { labelledby: "tx-percent-title" } },
      el("h3", { id: "tx-percent-title" }, s.percentTitle(name)),
      el("label", { htmlFor: "tx-percent-input" }, s.percentLabel), " ", input,
      el("p", { class: "tx-note", id: "tx-percent-help" }, s.percentHelp), error,
      el("p", {}, saveButton, " ", cancel));
  }

  function doMove(row: LabeledRow, to: Column, scope: "merchant" | "row"): void {
    if (!rows) return;
    const r = move(rows, { merchantKey: row.merchantKey, rowKey: row.rowKey }, to, scope, rules, today());
    if (!r.ok) { status = t().needsPercent; render(); return; }
    changeRows(r.rows, r.rules);
    status = t().movedN(r.moved);
    render();
  }

  function renderColumns(): void {
    if (!rows) return;
    const s = t();
    const c = counts(rows);
    const perMerchant = new Map<string, number>();
    for (const r of rows) perMerchant.set(r.merchantKey, (perMerchant.get(r.merchantKey) ?? 0) + 1);

    root.append(
      el("h2", {}, s.columnsTitle),
      el("p", { class: "tx-mode", id: "tx-mode" }, `${modeLine()}. `, el("strong", {}, s.answeredOnDevice)),
      el("p", { class: "tx-counts", id: "tx-counts" }, s.countsLine(c.stays, c.cloud, c.toConfirm)),
      el("p", { class: "tx-note" }, s.labelsLine(c.byLabel.business, c.byLabel.personal, c.byLabel.mixed, c.byLabel.unsure)),
    );
    if (stats && stats.modelFailures > 0) root.append(el("p", { class: "tx-note" }, s.modeFailed(stats.modelFailures)));
    if (c.cloud === 0) root.append(el("p", { class: "tx-note", id: "tx-all-stay" }, s.everythingStays));
    const dialog = percentDialog();
    if (dialog) root.append(dialog);

    // The helper: unsure merchants, largest first, three buttons each.
    const unsure = unsureMerchants(rows);
    const unsureReason = new Map<string, ReasonId>();
    for (const r of rows) if (r.suggested && !unsureReason.has(r.merchantKey)) unsureReason.set(r.merchantKey, r.reason);
    if (unsure.length > 0) {
      const list = el("ul", { class: "tx-helper-list" });
      for (const m of unsure.slice(0, 50)) {
        const name = merchantName(m.merchantKey);
        const li = el("li", { class: m.suggested ? "tx-suggested" : "" }, el("strong", {}, m.sample), " ", el("span", { class: "tx-note" }, `(${directionText(m.merchantKey)}, ${s.helperRows(m.count)})`));
        if (m.suggested) li.append(el("div", { class: "tx-note tx-suggestion" }, suggestionText(unsureReason.get(m.merchantKey) ?? "model")));
        const buttons = el("div", { class: "tx-actions" });
        for (const label of ["business", "personal", "mixed"] as const) {
          // The suggestion is shown as already selected: one click on "Business" confirms it and saves the owner's rule.
          const preselected = m.suggested && label === "business";
          const b = el("button", { type: "button", class: preselected ? "tx-decide tx-preselected" : "secondary tx-decide", id: `tx-decide-${label}-${m.merchantKey}` }, s.labels[label]);
          if (m.suggested) b.setAttribute("aria-pressed", String(preselected));
          b.setAttribute("aria-label", s.helperChoose(s.labels[label], name));
          b.addEventListener("click", () => {
            // A mixed merchant needs its percentage: only the dialog opens; nothing is saved until a percentage is.
            if (label === "mixed") { openPercent(m.merchantKey, "merchant"); return; }
            const r = decideMerchant(rows!, m.merchantKey, label, rules, today());
            changeRows(r.rows, r.rules);
            status = s.movedN(m.count);
            render();
          });
          buttons.append(b, " ");
        }
        li.append(buttons);
        list.append(li);
      }
      const section = el("section", { class: "tx-helper", id: "tx-helper" }, el("h3", {}, s.helperTitle), el("p", { class: "tx-note" }, s.helperHelp));
      // One button for every merchant the model suggested as business (a real button: Tab, Enter and Space work). It is one owner action
      // that saves owner rules, so the rows it moves say "your rule".
      if (rows.some((r) => isConfirmable(r) && !rules[r.merchantKey])) {
        const confirmAll = el("button", { type: "button", id: "tx-confirm-suggestions", class: "tx-confirm-all" }, s.confirmSuggestions);
        confirmAll.setAttribute("aria-describedby", "tx-confirm-hint");
        confirmAll.addEventListener("click", () => {
          const r = confirmSuggestions(rows!, rules, today());
          changeRows(r.rows, r.rules);
          status = t().suggestionsConfirmed(r.merchants, r.rowsMoved);
          render();
        });
        section.append(el("p", { class: "tx-note", id: "tx-confirm-hint" }, s.confirmSuggestionsHint), el("p", {}, confirmAll));
      }
      section.append(list);
      root.append(section);
    }

    // The two columns: tabs on a phone, side by side from 900 px.
    const tabs = el("div", { class: "tx-tabs", role: "tablist" });
    for (const col of ["stays", "cloud"] as const) {
      const b = el("button", { type: "button", class: "secondary tx-tab", id: `tx-tab-${col}`, role: "tab" }, col === "stays" ? s.staysTab(c.stays) : s.cloudTab(c.cloud));
      b.setAttribute("aria-selected", String(tab === col));
      b.addEventListener("click", () => { tab = col; render(); });
      tabs.append(b);
    }
    const columns = el("div", { class: "tx-columns" });
    for (const col of ["stays", "cloud"] as const) {
      const headingId = `tx-heading-${col}`;
      const list = el("ul", { class: "tx-list", id: `tx-list-${col}` });
      list.setAttribute("aria-labelledby", headingId);
      const inColumn = rows.filter((r) => columnOf(r) === col);
      for (const r of inColumn.slice(0, limit[col])) list.append(rowItem(r, perMerchant));
      const section = el("section", { class: `tx-column${tab === col ? " tx-active" : ""}`, id: `tx-col-${col}` }, el("h3", { id: headingId }, col === "stays" ? s.staysHeading : s.cloudHeading), list);
      if (inColumn.length === 0) list.append(el("li", { class: "tx-empty-item" }, s.emptyColumn));
      if (inColumn.length > limit[col]) {
        section.append(el("button", { type: "button", class: "secondary", onclick: () => { limit[col] += PAGE; render(); } }, s.showMore));
      }
      if (col === "cloud") section.append(renderSend(buildOutbound(rows).length));
      columns.append(section);
    }
    root.append(tabs, columns, renderSummary());

    // The mixed bills: per merchant the percentage and the total that counts (and can be sent), and a way to change it.
    const mixed = mixedMerchants(rows);
    if (mixed.length > 0) {
      const ul = el("ul", { class: "tx-mixed-list" });
      for (const m of mixed) {
        const name = merchantName(m.merchantKey);
        const change = el("button", { type: "button", class: "secondary tx-set-percent-merchant" }, m.percent === undefined ? s.setPercentButton(name) : s.changePercentButton(name));
        change.addEventListener("click", () => openPercent(m.merchantKey, "merchant"));
        ul.append(el("li", {}, m.percent === undefined ? `${name}: ${s.mixedNoPercent}` : s.mixedLine(name, m.percent, m.count, formatMoney(m.sent)), " ", change));
      }
      root.append(el("section", { class: "tx-mixed", id: "tx-mixed" }, el("h3", {}, s.mixedTitle), el("p", { class: "tx-note" }, s.mixedHelp), ul));
    }

    // The rules.
    const ruleKeys = Object.keys(rules);
    const rulesBox = el("section", { class: "tx-rules", id: "tx-rules" }, el("h3", {}, s.rulesTitle));
    if (ruleKeys.length === 0) rulesBox.append(el("p", { class: "tx-note" }, s.rulesEmpty));
    else {
      const ul = el("ul", {});
      for (const key of ruleKeys) {
        const name = merchantName(key);
        const del = el("button", { type: "button", class: "secondary tx-delete-rule" }, "×");
        del.setAttribute("aria-label", s.deleteRule(name));
        del.addEventListener("click", () => {
          const next = { ...rules };
          delete next[key];
          rules = next;
          saveRules(deps.storage, rules);
          render();
        });
        ul.append(el("li", {}, s.ruleLine(name, directionText(key), rules[key].percent !== undefined ? s.mixedRuleLabel(s.labels.mixed, rules[key].percent!) : s.labels[rules[key].label]), " ", del));
      }
      rulesBox.append(ul);
    }
    rulesBox.append(el("p", {}, el("button", { type: "button", class: "secondary", id: "tx-delete-all", onclick: () => {
      clearRules(deps.storage);
      clearBusinessLine(deps.storage);
      rules = {};
      status = t().rulesDeleted;
      render();
    } }, s.deleteAllRules)));
    root.append(
      rulesBox,
      el("p", {}, el("button", { type: "button", id: "tx-check-again", onclick: () => { rows = null; stats = null; status = ""; void refreshState(); render(); } }, s.checkAgain), " ",
        el("button", { type: "button", class: "secondary", id: "tx-reset", onclick: () => { intake.reset(); resetResults(); working = null; render(); } }, s.startOver)),
    );
  }

  render();
  // The state of the model is read once on opening (a browser check, no request and no model call), so the first screen can say it.
  void refreshState();
  return {
    intake, render, chooseFile,
    /** For tests: the labeled rows and the rules the screen holds. */
    snapshot: () => ({ rows, rules, stats, status }),
  };
}


function validWorking(m: Mapping, columns: number): boolean {
  const ok = (n: number) => Number.isInteger(n) && n >= 0 && n < columns;
  if (!ok(m.date) || !ok(m.description)) return false;
  return m.amount.kind === "signed" ? ok(m.amount.col) : ok(m.amount.in) && ok(m.amount.out) && m.amount.in !== m.amount.out;
}


