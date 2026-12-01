import { useCallback, useEffect, useRef, useState } from "react";
import logoUrl from "@agentbu/kit/logo.svg";
import {
  ApiFailure, type ApiError, type BusinessInfo, type Option, type Preview, type PublicHeaders, type Turn, converse, getInfo,
} from "../api";
import { type Lang, t } from "../strings";

// The customer page: the business's public facts, then one conversation. Every text from the server or the customer is rendered as
// text (React escapes it), never as HTML. The judges' code lives only in this component's memory.

type Status = "loading" | "ready" | "not_found" | "error";

export interface CustomerAppProps {
  businessId: string | null;
  initialLang: Lang;
  tokenSource: () => Promise<string | null>;
  /** The public demo business of this build (see `demoBusinessFromEnv`); with none, the entry shows its line without the button. */
  demoBusinessId?: string | null;
}

interface Shown { role: "customer" | "assistant"; text: string }

function contactOf(info: BusinessInfo | null): string {
  return info?.phone || info?.email || info?.website || "";
}

export function CustomerApp({ businessId, initialLang, tokenSource, demoBusinessId = null }: CustomerAppProps) {
  const [lang, setLang] = useState<Lang>(initialLang);
  const [status, setStatus] = useState<Status>(businessId ? "loading" : "not_found");
  const [info, setInfo] = useState<BusinessInfo | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [shown, setShown] = useState<Shown[]>([]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [choices, setChoices] = useState<string[]>([]);
  const [options, setOptions] = useState<Option[]>([]);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [done, setDone] = useState(false);
  const [sent, setSent] = useState<boolean | null>(null);
  const [turnsLeft, setTurnsLeft] = useState(0);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [codeDraft, setCodeDraft] = useState("");
  const [code, setCode] = useState<string | null>(null);
  const [codeRejected, setCodeRejected] = useState(false);
  const logEnd = useRef<HTMLLIElement | null>(null);
  const startCount = useRef(0);

  const headers = useCallback(async (): Promise<PublicHeaders> => ({ appCheckToken: await tokenSource(), judgesCode: code }), [tokenSource, code]);

  const fail = (error: unknown) => {
    const e = error instanceof ApiFailure ? error.error : ({ kind: "unavailable", code: "unknown" } as ApiError);
    if (e.kind === "not_found") setStatus("not_found");
    else setProblem(e);
  };

  const start = useCallback(async (language: Lang) => {
    if (!businessId) return;
    // Only the newest start may fill the page: a slower, older one (another language, or before the code was entered) must not
    // put its greeting over the newer one.
    const mine = ++startCount.current;
    setStatus("loading");
    setProblem(null);
    setShown([]); setTurns([]); setChoices([]); setOptions([]); setPreview(null); setDone(false); setSent(null);
    try {
      const h = await headers();
      const facts = await getInfo(businessId, language, h);
      if (mine !== startCount.current) return;
      setInfo(facts);
      setCodeRejected(Boolean(code) && facts.mode === "demo");
      const first = await converse(businessId, { language, turns: [], choices: [] }, h);
      if (mine !== startCount.current) return;
      setShown([{ role: "assistant", text: first.reply }]);
      setTurns(facts.mode === "live" ? [{ role: "assistant", text: first.reply }] : []);
      setOptions(first.options);
      setTurnsLeft(first.turns_left);
      setStatus("ready");
    } catch (error) {
      if (mine !== startCount.current) return;
      setStatus("error");
      fail(error);
    }
  }, [businessId, headers, code]);

  useEffect(() => { void start(lang); }, [start]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { logEnd.current?.scrollIntoView?.({ block: "end" }); }, [shown]);

  const apply = (reply: Awaited<ReturnType<typeof converse>>) => {
    setShown((s) => [...s, { role: "assistant", text: reply.reply }]);
    setOptions(reply.options);
    setPreview(reply.preview);
    setDone(reply.done);
    setSent(reply.sent);
    setTurnsLeft(reply.turns_left);
    if (reply.language !== lang) { setLang(reply.language); void refreshFacts(reply.language); }
  };

  const sendText = async () => {
    const text = draft.trim();
    if (!businessId || !text || busy || done) return;
    const next: Turn[] = [...turns, { role: "customer", text }];
    setBusy(true); setProblem(null);
    setShown((s) => [...s, { role: "customer", text }]);
    setDraft("");
    try {
      const reply = await converse(businessId, { language: lang, turns: next, choices: [] }, await headers());
      setTurns([...next, { role: "assistant", text: reply.reply }]);
      apply(reply);
    } catch (error) {
      setShown((s) => s.slice(0, -1));
      setDraft(text);
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  const tap = async (option: Option) => {
    if (!businessId || busy || done) return;
    const next = [...choices, option.id].slice(-8);
    setBusy(true); setProblem(null);
    setShown((s) => [...s, { role: "customer", text: option.label }]);
    try {
      const reply = await converse(businessId, { language: lang, turns: [], choices: next }, await headers());
      setChoices(next);
      apply(reply);
    } catch (error) {
      setShown((s) => s.slice(0, -1));
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  const switchLang = () => {
    const other: Lang = lang === "en" ? "es" : "en";
    setLang(other);
    if (!turns.some((x) => x.role === "customer") && choices.length === 0) void start(other);
    else void refreshFacts(other);
  };

  // Mid-conversation, only the facts are asked again in the new language; the conversation is kept.
  const refreshFacts = async (language: Lang) => {
    if (!businessId) return;
    try { setInfo(await getInfo(businessId, language, await headers())); } catch (error) { fail(error); }
  };

  const mode = info?.mode ?? "demo";
  const contact = contactOf(info);
  const hasFacts = Boolean(info && (info.services.length || info.hours.length || info.areas.length));

  const problemText = (p: ApiError): string => {
    if (p.kind === "rate_limited") return t(lang, "rateLimited", { minutes: Math.max(1, Math.ceil(p.retryAfterS / 60)) });
    if (p.kind === "too_long") return t(lang, "tooLong");
    return contact ? t(lang, "errorContact", { contact }) : t(lang, "errorNoContact");
  };

  return (
    <div className="page" lang={lang}>
      <header className="top">
        <span className="brand"><img src={logoUrl} alt="" width={24} height={30} />{t(lang, "appName")}</span>
        <span className="spacer" />
        <button type="button" onClick={switchLang} lang={lang === "en" ? "es" : "en"}>{t(lang, "langSwitch")}</button>
      </header>

      {status === "not_found" && !businessId && (
        <main className="card">
          <h1>{t(lang, "appName")}</h1>
          <p>{t(lang, "entryLine")}</p>
          {demoBusinessId && (
            <div className="row">
              <a className="button primary" href={`/?b=${encodeURIComponent(demoBusinessId)}`}>{t(lang, "entryDemoButton")}</a>
              <a className="button" href={`/owner/?b=${encodeURIComponent(demoBusinessId)}`}>{t(lang, "entryOwnerButton")}</a>
            </div>
          )}
        </main>
      )}

      {status === "not_found" && businessId && (
        <main className="card" role="alert">
          <h1>{t(lang, "notAvailable")}</h1>
          <p className="muted">{t(lang, "notAvailableHint")}</p>
        </main>
      )}

      {status === "loading" && (
        <main aria-busy="true">
          <div className="spine" role="status" aria-label={t(lang, "loading")}><span /><span /><span /></div>
        </main>
      )}

      {status === "error" && problem && (
        <main className="card" role="alert">
          <h1>{t(lang, "errorTitle")}</h1>
          <p>{problemText(problem)}</p>
          <button type="button" onClick={() => void start(lang)}>{t(lang, "retry")}</button>
        </main>
      )}

      {status === "ready" && info && (
        <main>
          <h1>{info.name}</h1>
          <p className="muted">{t(lang, "intro")}</p>
          {mode === "demo" && <p className="banner" role="note">{t(lang, "noticeDemo")}</p>}

          <details className="notice card">
            <summary>{t(lang, "notice")}</summary>
            {mode !== "demo" && <p className="small">{t(lang, "notice")}</p>}
            <p className="small">{t(lang, "noticeRetention")}</p>
          </details>

          {hasFacts ? (
            <dl className="facts card">
              {info.services.length > 0 && (<><dt>{t(lang, "services")}</dt><dd>{info.services.join(" · ")}</dd></>)}
              {info.hours.length > 0 && (<><dt>{t(lang, "hours")}</dt><dd>{info.hours.join(" · ")}</dd></>)}
              {info.areas.length > 0 && (<><dt>{t(lang, "areas")}</dt><dd>{info.areas.join(" · ")}</dd></>)}
              {contact && (<><dt>{t(lang, "contact")}</dt><dd>{contact}</dd></>)}
            </dl>
          ) : (
            <p className="card muted">{t(lang, "emptyFacts")}</p>
          )}

          <section className="card" aria-live="polite">
            <ol className="log">
              {shown.map((m, i) => (
                <li key={i} className={`bubble ${m.role}`}>
                  <span className="who">{m.role === "customer" ? t(lang, "you") : t(lang, "assistant")}</span>
                  {m.text}
                </li>
              ))}
              <li ref={logEnd} aria-hidden="true" />
            </ol>

            {preview && (
              <div className="card">
                <h2>{t(lang, "previewTitle")}</h2>
                <dl className="facts">
                  <dt>{t(lang, "previewJob")}</dt><dd>{preview.job}</dd>
                  <dt>{t(lang, "previewArea")}</dt><dd>{preview.area}</dd>
                  <dt>{t(lang, "previewWhen")}</dt><dd>{preview.when}</dd>
                  <dt>{t(lang, "previewName")}</dt><dd>{preview.name}</dd>
                  <dt>{t(lang, "previewContact")}</dt><dd>{preview.contact}</dd>
                </dl>
              </div>
            )}

            {problem && <p className="problem" role="alert">{problemText(problem)}</p>}

            {done ? (
              <div className="row">
                <p>{sent ? t(lang, "doneSent") : turnsLeft === 0 && mode === "live" ? t(lang, "limitReached") : t(lang, "done")}</p>
                <button type="button" className="primary" onClick={() => void start(lang)}>{t(lang, "startAgain")}</button>
              </div>
            ) : mode === "demo" ? (
              <div className="options">
                {options.map((o) => (
                  <button key={o.id} type="button" disabled={busy} onClick={() => void tap(o)}>{o.label}</button>
                ))}
              </div>
            ) : (
              <form className="composer" onSubmit={(e) => { e.preventDefault(); void sendText(); }}>
                <div style={{ flex: 1 }}>
                  <label htmlFor="message" className="sr-only">{t(lang, "messageLabel")}</label>
                  <textarea id="message" value={draft} maxLength={info.max_turn_chars} placeholder={t(lang, "messagePlaceholder")}
                    onChange={(e) => setDraft(e.target.value)} disabled={busy} />
                  <p className="small muted">{t(lang, "turnsLeft", { n: turnsLeft })}</p>
                </div>
                <button type="submit" className="primary" disabled={busy || !draft.trim()}>{busy ? t(lang, "sending") : t(lang, "send")}</button>
              </form>
            )}
          </section>

          <section className="card">
            {code ? (
              <div className="row">
                {codeRejected && <p className="problem" role="alert">{t(lang, "codeRejected")}</p>}
                <button type="button" onClick={() => { setCode(null); setCodeDraft(""); setCodeRejected(false); }}>{t(lang, "codeClear")}</button>
              </div>
            ) : (
              <form onSubmit={(e) => { e.preventDefault(); if (codeDraft.trim()) setCode(codeDraft.trim()); }}>
                <p className="small muted">{t(lang, "codeHint")}</p>
                <label htmlFor="code">{t(lang, "codeLabel")}</label>
                <div className="row">
                  <div style={{ flex: 1, minWidth: "10rem" }}>
                    <input id="code" type="password" autoComplete="off" value={codeDraft} onChange={(e) => setCodeDraft(e.target.value)} />
                  </div>
                  <button type="submit" disabled={!codeDraft.trim()}>{t(lang, "codeUse")}</button>
                </div>
              </form>
            )}
          </section>
        </main>
      )}
    </div>
  );
}
