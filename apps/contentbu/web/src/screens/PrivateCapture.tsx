import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useReducer, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";
import { modeLine, readConsent, writeConsent, type CaptureFlow, type FlowState } from "private-capture";
import { useApi } from "../api/ApiContext";
import { CaptureSwitch } from "../components/CaptureSwitch";
import { useT } from "../i18n";
import { createPrivateFlow, type FlowParts } from "../privateCapture/flow";
import { browserStorage } from "private-capture";
const percent = (fraction: number) => Math.round(fraction * 100);
type Overrides = FlowParts["overrides"];
/**
 * The text capture screen with private capture: the module's flow (filter on the device, summary, review) drawn with the PWA's
 * strings, sending through the PWA's own client. The pasted text lives in this component's state and in the flow, never in a cache.
 */
export function PrivateCapture({ config, overrides }: { config: FlowParts["config"]; overrides?: Overrides }) {
  const api = useApi();
  const t = useT();
  const p = t.privateCapture;
  const queryClient = useQueryClient();
  const [, rerender] = useReducer((n: number) => n + 1, 0);
  const [text, setText] = useState("");
  const [link, setLink] = useState("");
  const clearRef = useRef(() => {});
  clearRef.current = () => setText("");
  // The business's own words help the simple rules. The profile holds no capture text, so caching it is fine.
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => api.getProfile() });
  const termsRef = useRef<readonly string[]>([]);
  const topics = (profile.data as { topics?: unknown } | undefined)?.topics;
  termsRef.current = Array.isArray(topics) ? topics.filter((x): x is string => typeof x === "string") : [];
  const [flow] = useState<CaptureFlow>(() =>
    createPrivateFlow({ api, config, clearText: () => clearRef.current(), extraTerms: () => termsRef.current, overrides }),
  );
  const storage = useRef(overrides?.storage ?? browserStorage()).current;
  useEffect(() => {
    const off = flow.subscribe(rerender);
    void flow.refreshDeviceState();
    return () => {
      off();
      flow.reset(); // leaving the screen drops everything held
    };
  }, [flow]);
  const state: FlowState = flow.state;
  useEffect(() => {
    if (state.kind === "sent") {
      setText("");
      setLink("");
      if (state.outcome === "saved") void queryClient.invalidateQueries({ queryKey: ["ideas"] });
    }
    if (state.kind === "personal") setLink("");
  }, [state, queryClient]);
  const report = flow.modeReport();
  const mode = report ? <p className="mode">{modeLine(p, report)}</p> : null;
  const editable = state.kind === "idle";
  function startOver() {
    flow.reset();
    setText("");
    setLink("");
  }
  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void flow.check(text, link);
  }
  function statusLine(): string {
    if (flow.downloadProgress !== null) return p.downloadProgress(percent(flow.downloadProgress));
    switch (flow.deviceState) {
      case "available":
        return p.deviceAvailable;
      case "downloadable":
        return p.deviceDownloadable;
      case "downloading":
        return p.deviceDownloading;
      default:
        return p.deviceUnavailable;
    }
  }
  function retryButton() {
    if (!report?.fellBack || !text.trim()) return null;
    return (
      <button type="button" onClick={() => { const original = text; flow.reset(); setText(original); void flow.check(original, link); }}>
        {p.tryModelAgain}
      </button>
    );
  }
  function result() {
    switch (state.kind) {
      case "filtering":
        return <p className="state" role="status">{p.checking}</p>;
      case "personal":
        return (
          <div className="state">
            <p><strong>{p.personalTitle}</strong></p>
            {mode}
            <p className="muted">{p.personalHelp}</p>
            <div className="row">
              <button type="button" onClick={() => flow.overrideBusiness()}>{p.forMyBusiness}</button>
              <button type="button" onClick={startOver}>{p.startOver}</button>
            </div>
          </div>
        );
      case "needs-owner":
        return (
          <div className="state">
            <h3>{p.askTitle}</h3>
            <p className="muted">{p.askHelp}</p>
            {mode}
            <div className="row">
              <button type="button" onClick={() => flow.ownerSays("business")}>{p.askYes}</button>
              <button type="button" onClick={() => flow.ownerSays("personal")}>{p.askNo}</button>
            </div>
            {retryButton()}
          </div>
        );
      case "ready":
        return <p className="state" role="status">{p.summarizingWaiting}</p>;
      case "summarizing":
        if (state.asking) {
          return (
            <div className="state" role="group" aria-labelledby="pc-consent-title">
              <h3 id="pc-consent-title">{p.consentTitle}</h3>
              <p>{p.consentWhat}</p>
              <p>{p.consentTo}</p>
              <p className="muted">{p.consentTerms}</p>
              <p className="muted">{p.consentRegion}</p>
              <p className="muted">{p.consentChange}</p>
              <div className="row">
                <button type="button" onClick={() => flow.answerConsent(true)}>{p.consentAllow}</button>
                <button type="button" onClick={() => flow.answerConsent(false)}>{p.consentDecline}</button>
              </div>
            </div>
          );
        }
        return (
          <div className="state">
            <p role="status">
              {flow.summaryMode === "device" ? p.summarizingDevice : flow.summaryMode === "cloud" ? p.summarizingCloud : p.summarizingWaiting}
            </p>
            <span className="muted">{p.summaryElapsed(flow.summaryElapsed)}</span>
            {mode}
            <div className="row">
              <button type="button" onClick={() => flow.cancelSummary()}>{p.cancelSummary}</button>
            </div>
          </div>
        );
      case "review":
      case "sending":
        return <ReviewPanel flow={flow} state={state} mode={mode} onStartOver={startOver} />;
      case "sent":
        return (
          <div className="state" role="status">
            <p><strong>{state.outcome === "saved" ? p.sentTitle(state.title) : p.sentDiscarded}</strong></p>
            {state.outcome === "discarded" && state.error && <p className="problem" role="alert">{p.sendError[state.error]}</p>}
            <div className="row">
              {state.outcome === "saved" && <Link to="/ideas">{p.seeIdeas}</Link>}
              {state.outcome === "discarded" && state.overrideAvailable && (
                <button type="button" disabled={state.working} onClick={() => void flow.sendOverride()}>
                  {state.working ? p.sending : p.forMyBusiness}
                </button>
              )}
              <button type="button" onClick={startOver}>{p.startOver}</button>
            </div>
          </div>
        );
      default:
        return null;
    }
  }
  const ledger = flow.ledger.snapshot();
  const rows: [string, number][] = [
    [p.ledgerDiscarded, ledger.discardedOnDevice],
    [p.ledgerSummarizedDevice, ledger.summarizedOnDevice],
    [p.ledgerSummarizedCloud, ledger.summarizedInCloud],
    [p.ledgerSent, ledger.sent],
  ];
  return (
    <section aria-labelledby="capture-title">
      <h2 id="capture-title">{t.textCapture.title}</h2>
      <CaptureSwitch current="text" />
      <p className="muted">{p.tagline}</p>
      <div role="region" aria-label={p.statusLabel}>
        <p id="pc-status" role="status">{statusLine()}</p>
        {flow.deviceState === "downloadable" && flow.downloadProgress === null && (
          <button type="button" onClick={() => void flow.downloadModel()}>{p.downloadButton}</button>
        )}
        {flow.downloadProgress !== null && <progress max={100} value={percent(flow.downloadProgress)} aria-label={p.downloadButton} />}
      </div>
      <form onSubmit={onSubmit}>
        <label htmlFor="capture-content">{p.pasteLabel}</label>
        <textarea
          id="capture-content"
          rows={8}
          autoComplete="off"
          spellCheck={false}
          value={text}
          readOnly={!editable}
          onChange={(e) => setText(e.target.value)}
          placeholder={p.pastePlaceholder}
        />
        <label htmlFor="capture-link">{p.linkLabel}</label>
        <input id="capture-link" type="url" autoComplete="off" inputMode="url" value={link} readOnly={!editable} onChange={(e) => setLink(e.target.value)} />
        {/* The main action only while the text can be checked; later states have their own (or none). */}
        <button type="submit" className={editable ? "primary" : undefined} disabled={!editable || !text.trim()}>{p.check}</button>
      </form>
      {result()}
      <section aria-labelledby="pc-ledger-title">
        <h3 id="pc-ledger-title">{p.ledgerTitle}</h3>
        {flow.ledger.isEmpty() ? (
          <p className="muted">{p.ledgerEmpty}</p>
        ) : (
          <ul className="ledger" aria-labelledby="pc-ledger-title">
            {rows.map(([label, n]) => (
              <li key={label}><span>{label}</span> <strong>{n}</strong></li>
            ))}
          </ul>
        )}
      </section>
      <CloudSwitch flow={flow} storage={storage} />
    </section>
  );
}
function CloudSwitch({ flow, storage }: { flow: CaptureFlow; storage: ReturnType<typeof browserStorage> }) {
  const p = useT().privateCapture;
  const [on, setOn] = useState(() => readConsent(storage) === "on");
  return (
    <details>
      <summary>{p.settingsTitle}</summary>
      <label>
        <input
          type="checkbox"
          checked={on}
          disabled={flow.regionBlocked}
          onChange={(e) => { writeConsent(storage, e.target.checked); setOn(e.target.checked); }}
        />{" "}
        {p.cloudSwitch}
      </label>
      <p className="muted">{p.cloudSwitchHelp}</p>
      {flow.regionBlocked && <p className="muted">{p.cloudUnavailable}</p>}
    </details>
  );
}

/** The review: the Note and the link are editable, the original is beside them read only. It stays mounted while sending, so edits survive an error. */
function ReviewPanel({
  flow,
  state,
  mode,
  onStartOver,
}: {
  flow: CaptureFlow;
  state: Extract<FlowState, { kind: "review" | "sending" }>;
  mode: ReactNode;
  onStartOver: () => void;
}) {
  const p = useT().privateCapture;
  const [note, setNote] = useState(() => flow.draft().note);
  const [link, setLink] = useState(() => flow.draft().link);
  const [copyMessage, setCopyMessage] = useState("");
  const sending = state.kind === "sending";
  const review = state.kind === "review" ? state : null;
  return (
    <div className="state">
      <h3>{p.reviewTitle}</h3>
      <p className="muted">{p.reviewHelp}</p>
      {mode}
      {review && review.source === "original" && <p>{p.noteIsOriginal[review.reason ?? "model-error"]}</p>}
      <label htmlFor="pc-note">{p.noteLabel}</label>
      <textarea id="pc-note" rows={6} autoComplete="off" value={note} disabled={sending} onChange={(e) => setNote(e.target.value)} />
      <label htmlFor="pc-review-link">{p.linkLabel}</label>
      <input id="pc-review-link" type="url" autoComplete="off" inputMode="url" value={link} disabled={sending} onChange={(e) => setLink(e.target.value)} />
      <details open>
        <summary>{p.originalLabel}</summary>
        <textarea id="pc-original" rows={5} readOnly aria-label={p.originalLabel} value={flow.originalText()} />
      </details>
      {review?.sendError && <p className="problem" role="alert">{p.sendError[review.sendError]}</p>}
      <div className="row">
        <button
          type="button"
          id="pc-send"
          className="primary"
          disabled={sending}
          onClick={() => {
            const trimmed = link.trim(); // what is sent is what is shown, so the field shows it too
            setLink(trimmed);
            void flow.send(note, trimmed);
          }}
        >
          {sending ? p.sending : p.send}
        </button>
        <button
          type="button"
          disabled={sending}
          onClick={() => {
            navigator.clipboard.writeText(note).then(() => setCopyMessage(p.copied), () => setCopyMessage(p.copyFailed));
          }}
        >
          {p.copyNote}
        </button>
        <button type="button" disabled={sending} onClick={onStartOver}>{p.startOver}</button>
        <span className="muted" role="status">{copyMessage}</span>
      </div>
    </div>
  );
}
