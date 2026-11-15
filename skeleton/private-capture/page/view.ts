/**
 * The Minimal_Page's screen. It builds the DOM once and re-renders the result area only when the flow's state changes, so the
 * owner's edits are not lost. Text is always set with textContent, never as HTML.
 */
import { CaptureFlow } from "../src/flow";
import type { Strings } from "../src/strings";
import type { ModeReport } from "../src/types";

type Child = Node | string | null | false;

function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Record<string, string | boolean | ((e: Event) => void)> = {},
  ...children: Child[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (typeof value === "function") el.addEventListener(name.replace(/^on/, ""), value);
    else if (typeof value === "boolean") (el as any)[name] = value;
    else el.setAttribute(name, value);
  }
  for (const child of children) if (child) el.append(child);
  return el;
}

export interface ViewDeps {
  flow: CaptureFlow;
  strings: Strings;
  /** A plain sentence when the module has no Firebase setup, else null. */
  setupNote: string | null;
  copy?: (text: string) => Promise<void>;
}

export function modeLine(strings: Strings, report: ModeReport): string {
  const parts = [report.filter === "device-model" ? strings.modeDevice : strings.modeRules];
  if (report.ownerDecided) parts.push(strings.modeOwner);
  const line = parts.join(". ") + ".";
  return report.fellBack ? `${line} ${strings.modeFellBack}` : line;
}

const percent = (fraction: number) => Math.round(fraction * 100);

export function mountApp(root: HTMLElement, deps: ViewDeps): { text: HTMLTextAreaElement } {
  const { flow, strings: t } = deps;
  const copy = deps.copy ?? ((text: string) => navigator.clipboard.writeText(text));

  const text = h("textarea", { id: "text", rows: "7", autocomplete: "off", spellcheck: "false", placeholder: t.pastePlaceholder });
  const link = h("input", { id: "link", type: "url", autocomplete: "off", inputmode: "url" });
  const checkButton = h("button", { type: "submit", id: "check" }, t.check);
  const status = h("p", { id: "status", role: "status" });
  const download = h("div", { id: "download" });
  const result = h("section", { id: "result", "aria-live": "polite" });
  const ledger = h("section", { id: "ledger", "aria-labelledby": "ledger-title" });

  const form = h(
    "form",
    {
      onsubmit: (e) => {
        e.preventDefault();
        void flow.check(text.value);
      },
    },
    h("label", { for: "text" }, t.pasteLabel),
    text,
    h("label", { for: "link" }, t.linkLabel),
    link,
    h("div", { class: "row" }, checkButton),
  );

  root.replaceChildren(
    h("header", {}, h("h1", {}, t.title), h("p", { class: "tagline" }, t.tagline)),
    h("section", { "aria-label": "Status" }, status, download),
    form,
    result,
    ledger,
    h("footer", {}, h("p", { class: "muted" }, t.about)),
  );

  function startOver() {
    flow.reset();
    text.value = "";
    link.value = "";
    text.focus();
  }

  function renderStatus() {
    const s = flow.deviceState;
    let line: string;
    if (deps.setupNote) line = deps.setupNote;
    else if (flow.downloadProgress !== null) line = t.downloadProgress(percent(flow.downloadProgress));
    else if (s === "available") line = t.deviceAvailable;
    else if (s === "downloadable") line = t.deviceDownloadable;
    else if (s === "downloading") line = t.deviceDownloading;
    else line = t.deviceUnavailable;
    status.textContent = line;

    download.replaceChildren();
    if (!deps.setupNote && s === "downloadable" && flow.downloadProgress === null) {
      download.append(
        h("button", { type: "button", class: "secondary", onclick: () => void flow.downloadModel() }, t.downloadButton),
      );
    }
    if (flow.downloadProgress !== null) {
      download.append(
        h("progress", { max: "100", value: String(percent(flow.downloadProgress)), "aria-label": t.downloadButton }),
      );
    }
  }

  function renderLedger() {
    const c = flow.ledger.snapshot();
    const rows: [string, number][] = [
      [t.ledgerDiscarded, c.discardedOnDevice],
      [t.ledgerSummarizedDevice, c.summarizedOnDevice],
      [t.ledgerSummarizedCloud, c.summarizedInCloud],
      [t.ledgerSent, c.sent],
    ];
    ledger.replaceChildren(
      h("h2", { id: "ledger-title" }, t.ledgerTitle),
      flow.ledger.isEmpty()
        ? h("p", { class: "muted" }, t.ledgerEmpty)
        : h("ul", { class: "ledger", "aria-labelledby": "ledger-title" }, ...rows.map(([label, n]) => h("li", {}, h("span", {}, label), h("strong", {}, String(n))))),
    );
  }

  function retryButton(report: ModeReport | null): Node | false {
    if (!report?.fellBack || deps.setupNote || !text.value.trim()) return false;
    return h(
      "button",
      { type: "button", class: "secondary", onclick: () => { const original = text.value; flow.reset(); void flow.check(original); } },
      t.tryModelAgain,
    );
  }

  function renderResult() {
    const state = flow.state;
    const report = flow.modeReport();
    const mode = report ? h("p", { class: "mode" }, modeLine(t, report)) : false;
    switch (state.kind) {
      case "idle":
      case "summarizing":
      case "review":
      case "sending":
      case "sent":
        result.replaceChildren();
        break;
      case "filtering":
        result.replaceChildren(h("p", { class: "state", role: "status" }, t.checking));
        break;
      case "personal":
        result.replaceChildren(
          h(
            "div",
            { class: "state" },
            h("p", {}, h("strong", {}, t.personalTitle)),
            mode,
            h("p", { class: "muted" }, t.personalHelp),
            h(
              "div",
              { class: "row" },
              h("button", { type: "button", onclick: () => flow.overrideBusiness() }, t.forMyBusiness),
              h("button", { type: "button", class: "secondary", onclick: startOver }, t.startOver),
            ),
          ),
        );
        break;
      case "needs-owner":
        result.replaceChildren(
          h(
            "div",
            { class: "state" },
            h("h2", {}, t.askTitle),
            h("p", { class: "muted" }, t.askHelp),
            mode,
            h(
              "div",
              { class: "row choices" },
              h("button", { type: "button", onclick: () => flow.ownerSays("business") }, t.askYes),
              h("button", { type: "button", class: "secondary", onclick: () => flow.ownerSays("personal") }, t.askNo),
            ),
            retryButton(report),
          ),
        );
        break;
      case "ready": {
        const note = h("textarea", { id: "note", rows: "6", autocomplete: "off" });
        note.value = flow.businessText();
        const feedback = h("span", { class: "muted", role: "status" });
        result.replaceChildren(
          h(
            "div",
            { class: "state" },
            h("h2", {}, t.readyTitle),
            h("p", {}, t.readyBody),
            mode,
            state.mode === "basic-rules" ? h("p", { class: "muted" }, t.readyBasic) : false,
            h("label", { for: "note" }, t.noteLabel),
            note,
            h(
              "div",
              { class: "row" },
              h(
                "button",
                {
                  type: "button",
                  onclick: () => {
                    copy(note.value).then(
                      () => { feedback.textContent = t.copied; },
                      () => { feedback.textContent = t.copyFailed; },
                    );
                  },
                },
                t.copyNote,
              ),
              h("button", { type: "button", class: "secondary", onclick: startOver }, t.startOver),
              feedback,
            ),
            retryButton(report),
          ),
        );
        break;
      }
    }
    const editable = state.kind === "idle";
    text.readOnly = !editable;
    checkButton.disabled = !editable;
  }

  let lastKey = "";
  function render() {
    renderStatus();
    renderLedger();
    const key = JSON.stringify(flow.state);
    if (key !== lastKey) {
      lastKey = key;
      renderResult();
    }
  }
  flow.subscribe(render);
  render();
  void flow.refreshDeviceState();
  addEventListener("pagehide", () => flow.reset());
  return { text };
}
