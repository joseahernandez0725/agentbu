/**
 * The Minimal_Page's screen. It builds the DOM once and re-renders the result area only when the flow's state changes, so the
 * owner's edits are not lost. Text is always set with textContent, never as HTML.
 */
import { CaptureFlow } from "../src/flow";
import { readConsent, writeConsent } from "../src/privacy/cloud";
import type { StoragePort } from "../src/ports";
import { BACKEND_KEY, hasToken, isValidBackend, TOKEN_KEY } from "../src/settings";
import type { Strings } from "../src/strings";
import { modeLine } from "../src/modeLine";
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
  /** Settings kept in this browser (cloud switch, backend address, token). Absent: no settings section. */
  storage?: StoragePort;
  /** The address used when the owner has not saved one. */
  defaultBackend?: string;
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
        void flow.check(text.value, link.value);
      },
    },
    h("label", { for: "text" }, t.pasteLabel),
    text,
    h("label", { for: "link" }, t.linkLabel),
    link,
    h("div", { class: "row" }, checkButton),
  );

  const settings = deps.storage ? buildSettings(deps.storage) : null;
  root.replaceChildren(
    h("header", {}, h("h1", {}, t.title), h("p", { class: "tagline" }, t.tagline)),
    h("section", { "aria-label": "Status" }, status, download),
    form,
    result,
    ledger,
    ...(settings ? [settings.node] : []),
    h("footer", {},
      h("p", { class: "muted" }, t.about),
      // The transactions page sits next to this one ("./transactions.html": /private-capture/ when hosted, /page/ in development).
      h("p", { class: "muted", id: "to-transactions" },
        h("a", { href: "./transactions.html?lang=en", lang: "en" }, t.transactionsLink), " · ",
        h("a", { href: "./transactions.html?lang=es", lang: "es" }, t.transactionsLinkEs)),
    ),
  );

  function buildSettings(storage: StoragePort) {
    const cloud = h("input", { id: "cloud-switch", type: "checkbox" });
    cloud.checked = readConsent(storage) === "on";
    cloud.addEventListener("change", () => writeConsent(storage, cloud.checked));
    const cloudNote = h("p", { class: "muted", id: "cloud-note" });
    const backend = h("input", { id: "backend", type: "url", autocomplete: "off", inputmode: "url" });
    backend.value = storage.get(BACKEND_KEY) ?? deps.defaultBackend ?? "";
    const token = h("input", { id: "token", type: "password", autocomplete: "off", spellcheck: "false" });
    const tokenState = h("p", { class: "muted", id: "token-state" });
    const feedback = h("p", { class: "muted", role: "status", id: "settings-feedback" });
    const showToken = () => { tokenState.textContent = hasToken(storage) ? t.tokenSaved : ""; };
    showToken();
    const node = h(
      "details",
      { id: "settings" },
      h("summary", {}, t.settingsTitle),
      h("div", { class: "state" },
        h("label", { class: "check", for: "cloud-switch" }, cloud, " ", t.cloudSwitch),
        h("p", { class: "muted" }, t.cloudSwitchHelp),
        cloudNote,
        h("label", { for: "backend" }, t.backendLabel),
        backend,
        h("label", { for: "token" }, t.tokenLabel),
        token,
        h("p", { class: "muted" }, t.tokenNote),
        tokenState,
        h("div", { class: "row" },
          h("button", { type: "button", onclick: () => {
            const address = backend.value.trim();
            if (address && !isValidBackend(address)) { feedback.textContent = t.backendInvalid; return; }
            if (address) storage.set(BACKEND_KEY, address.replace(/\/+$/, "")); else storage.remove(BACKEND_KEY);
            if (token.value.trim()) storage.set(TOKEN_KEY, token.value.trim());
            token.value = ""; // never shown again
            showToken();
            feedback.textContent = t.settingsSaved;
          } }, t.settingsSave),
          h("button", { type: "button", class: "secondary", onclick: () => {
            storage.remove(BACKEND_KEY); storage.remove(TOKEN_KEY);
            backend.value = deps.defaultBackend ?? ""; token.value = "";
            showToken();
            feedback.textContent = t.settingsCleared;
          } }, t.settingsClear),
        ),
        feedback,
      ),
    );
    return {
      node,
      refresh() {
        const blocked = flow.regionBlocked;
        cloud.disabled = blocked;
        cloudNote.textContent = blocked ? t.cloudUnavailable : "";
        cloud.checked = readConsent(storage) === "on";
      },
    };
  }
  let elapsedEl: HTMLElement | null = null;
  let summaryLineEl: HTMLElement | null = null;
  const summaryLine = () =>
    flow.summaryMode === "device" ? t.summarizingDevice : flow.summaryMode === "cloud" ? t.summarizingCloud : t.summarizingWaiting;
  function reviewFields(sending: boolean) {
    const draft = flow.draft();
    const note = h("textarea", { id: "note", rows: "6", autocomplete: "off" });
    note.value = draft.note;
    note.disabled = sending;
    const reviewLink = h("input", { id: "review-link", type: "url", autocomplete: "off", inputmode: "url" });
    reviewLink.value = draft.link;
    reviewLink.disabled = sending;
    const original = h("textarea", { id: "original", rows: "5", readOnly: true, "aria-label": t.originalLabel });
    original.value = flow.originalText();
    return { note, reviewLink, original };
  }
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
        elapsedEl = null;
        summaryLineEl = null;
        result.replaceChildren();
        break;
      case "summarizing": {
        elapsedEl = null;
        summaryLineEl = null;
        if (state.asking) {
          result.replaceChildren(
            h("div", { class: "state", role: "group", "aria-labelledby": "consent-title" },
              h("h2", { id: "consent-title" }, t.consentTitle),
              h("p", {}, t.consentWhat),
              h("p", {}, t.consentTo),
              h("p", { class: "muted" }, t.consentTerms),
              h("p", { class: "muted" }, t.consentRegion),
              h("p", { class: "muted" }, t.consentChange),
              h("div", { class: "row choices" },
                h("button", { type: "button", onclick: () => flow.answerConsent(true) }, t.consentAllow),
                h("button", { type: "button", class: "secondary", onclick: () => flow.answerConsent(false) }, t.consentDecline),
              ),
            ),
          );
          break;
        }
        summaryLineEl = h("p", { role: "status" }, summaryLine());
        elapsedEl = h("span", { class: "muted" }, t.summaryElapsed(flow.summaryElapsed));
        result.replaceChildren(
          h("div", { class: "state" }, summaryLineEl, elapsedEl, mode,
            h("div", { class: "row" }, h("button", { type: "button", class: "secondary", onclick: () => flow.cancelSummary() }, t.cancelSummary)),
          ),
        );
        break;
      }
      case "review":
      case "sending": {
        elapsedEl = null;
        summaryLineEl = null;
        const sending = state.kind === "sending";
        const { note, reviewLink, original } = reviewFields(sending);
        const feedback = h("span", { class: "muted", role: "status" });
        const review = state.kind === "review" ? state : null;
        const source = review?.source ?? report?.summary ?? "original";
        result.replaceChildren(
          h("div", { class: "state" },
            h("h2", {}, t.reviewTitle),
            h("p", { class: "muted" }, t.reviewHelp),
            mode,
            source === "original" && review ? h("p", {}, t.noteIsOriginal[review.reason ?? "model-error"]) : false,
            h("label", { for: "note" }, t.noteLabel),
            note,
            h("label", { for: "review-link" }, t.linkLabel),
            reviewLink,
            h("details", { open: true }, h("summary", {}, t.originalLabel), original),
            review?.sendError ? h("p", { class: "problem", role: "alert" }, t.sendError[review.sendError]) : false,
            h("div", { class: "row" },
              h("button", { type: "button", id: "send", disabled: sending, onclick: () => {
                reviewLink.value = reviewLink.value.trim(); // what is sent is what is shown, so the field shows it too
                void flow.send(note.value, reviewLink.value);
              } }, sending ? t.sending : t.send),
              h("button", { type: "button", class: "secondary", disabled: sending, onclick: () => {
                copy(note.value).then(() => { feedback.textContent = t.copied; }, () => { feedback.textContent = t.copyFailed; });
              } }, t.copyNote),
              h("button", { type: "button", class: "secondary", disabled: sending, onclick: startOver }, t.startOver),
              feedback,
            ),
          ),
        );
        break;
      }
      case "sent":
        elapsedEl = null;
        summaryLineEl = null;
        text.value = "";
        link.value = "";
        result.replaceChildren(
          h("div", { class: "state", role: "status" },
            h("p", {}, h("strong", {}, state.outcome === "saved" ? t.sentTitle(state.title) : t.sentDiscarded)),
            h("div", { class: "row" }, h("button", { type: "button", class: "secondary", onclick: startOver }, t.startOver)),
          ),
        );
        break;
      case "filtering":
        result.replaceChildren(h("p", { class: "state", role: "status" }, t.checking));
        break;
      case "personal":
        link.value = ""; // the link of a text judged personal goes with it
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
                  class: "secondary",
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
    if (elapsedEl) elapsedEl.textContent = t.summaryElapsed(flow.summaryElapsed);
    if (summaryLineEl) summaryLineEl.textContent = summaryLine();
    settings?.refresh();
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
