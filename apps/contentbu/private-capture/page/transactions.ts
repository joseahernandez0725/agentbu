// The transactions screen (business-data tasks 1.4 and 4.2 to 4.4). DOM code lives here and nowhere else in the feature.
// Every owner-facing string comes from the strings tables (English and Spanish); text from the file is always inserted as text,
// never as HTML. Descriptions as written in the file never get here: the screen only ever holds cleaned descriptions.
import type { ClockPort, StoragePort, TransactionModelPort } from "../src/ports";
import type { DeviceState } from "../src/types";
import { readBusinessLine, saveBusinessLine, BUSINESS_LINE_MAX, clearBusinessLine } from "../src/transactions/businessLine";
import { applyDecisions, columnOf, confirmSuggestions, counts, decideMerchant, move, unsureMerchants, type Column, type LabeledRow } from "../src/transactions/columns";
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
  const limit: Record<Column, number> = { stays: PAGE, cloud: PAGE };
  let progressText: HTMLElement | null = null;
  let progressBar: HTMLProgressElement | null = null;

  const directionText = (key: string) => (merchantDirection(key) === "in" ? t().directionIn : t().directionOut);

  function resetResults(): void {
    txn = null; rows = null; stats = null; cancelled = false; checking = null; status = ""; tab = "stays"; limit.stays = PAGE; limit.cloud = PAGE;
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
    root.append(header(), el("h1", {}, t().title));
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
    root.append(
      el("p", {}, t().intro),
      el("label", { htmlFor: "tx-file" }, t().chooseFile), input,
      el("p", {}, el("button", { type: "button", id: "tx-example", onclick: () => { resetResults(); intake.loadExample(EXAMPLE); working = intake.state.kind === "mapping" ? intake.state.mapping : null; render(); } }, t().useExample)),
      el("p", { class: "tx-empty" }, t().emptyState),
      el("p", { class: "tx-note" }, t().privacyNote),
    );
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
    if (!model) { modelState = "unavailable"; return; }
    try { modelState = await model.state(); } catch { modelState = "unavailable"; }
    if (intake.state.kind === "ready" && !rows && !checking) render();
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
    const ms = modelState;
    root.append(el("p", { class: "tx-model-state", id: "tx-model-state" }, ms === "available" ? s.stateAvailable : ms === "downloadable" ? s.stateDownloadable : ms === "downloading" ? s.stateDownloading : ms === "unavailable" ? s.stateUnavailable : ""));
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
      root.append(el("p", {}, dl));
    }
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
    if (row.label === "mixed" && row.percent === undefined) li.append(el("div", { class: "tx-note" }, s.mixedStays));
    const target: Column = column === "cloud" ? "stays" : "cloud";
    const all = el("button", { type: "button", class: "tx-move" }, target === "cloud" ? s.moveToCloud(name, n) : s.moveToStays(name, n));
    all.addEventListener("click", () => doMove(row, target, "merchant"));
    const one = el("button", { type: "button", class: "secondary tx-move-one" }, s.onlyThisRow(name));
    one.addEventListener("click", () => doMove(row, target, "row"));
    li.append(el("div", { class: "tx-actions" }, all, " ", one));
    return li;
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

    // The helper: unsure merchants, largest first, three buttons each.
    const unsure = unsureMerchants(rows);
    const unsureReason = new Map<string, ReasonId>();
    for (const r of rows) if (r.suggested && !unsureReason.has(r.merchantKey)) unsureReason.set(r.merchantKey, r.reason);
    if (unsure.length > 0) {
      const list = el("ul", { class: "tx-helper-list" });
      for (const m of unsure.slice(0, 50)) {
        const name = merchantName(m.merchantKey);
        const li = el("li", { class: m.suggested ? "tx-suggested" : "" }, el("strong", {}, m.sample), " ", el("span", { class: "tx-note" }, `(${directionText(m.merchantKey)}, ${s.helperRows(m.count)})`));
        if (m.suggested) li.append(el("div", { class: "tx-note tx-suggestion" }, reasonText(unsureReason.get(m.merchantKey) ?? "model")));
        const buttons = el("div", { class: "tx-actions" });
        for (const label of ["business", "personal", "mixed"] as const) {
          // The suggestion is shown as already selected: one click on "Business" confirms it and saves the owner's rule.
          const preselected = m.suggested && label === "business";
          const b = el("button", { type: "button", class: preselected ? "tx-decide tx-preselected" : "secondary tx-decide", id: `tx-decide-${label}-${m.merchantKey}` }, s.labels[label]);
          if (m.suggested) b.setAttribute("aria-pressed", String(preselected));
          b.setAttribute("aria-label", s.helperChoose(s.labels[label], name));
          b.addEventListener("click", () => {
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
      if (rows.some((r) => r.suggested && r.source === "device-model" && !rules[r.merchantKey])) {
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
      columns.append(section);
    }
    root.append(tabs, columns);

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
        ul.append(el("li", {}, s.ruleLine(name, directionText(key), s.labels[rules[key].label]), " ", del));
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


