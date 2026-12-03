import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import logoUrl from "@agentbu/kit/logo.svg";
import {
  ApiFailure, type DraftBody, REPLY_MAX, REVIEW_MAX, type Reply,
  approveReply, deleteReply, draftReply, listReplies,
} from "./api";
import { type Key, type Lang, ruleText, t } from "./strings";

// One screen for the owner: paste a review, read the draft, change it, approve it, copy it. Nothing is posted for the owner.
// The owner's `pwa` token lives only in this tab's sessionStorage (key `reviewbu.token`) and goes only in the Authorization header.
// The review and the replies are held in memory only: never in a storage, never in the address.
export const TOKEN_KEY = "reviewbu.token";
export const LANG_KEY = "reviewbu.lang";

type Phase = "signed_out" | "rejected" | "ready";
interface Current { id: string; text: string; language: Lang }
interface Problem { key: Key; values?: Record<string, string | number> }
/** The Rule_Names grouped by their prefix, so two offer rules show one sentence and both names. */
function groupRules(rules: string[]): [string, string[]][] {
  const groups = new Map<string, string[]>();
  for (const rule of rules) groups.set(rule.split(":", 1)[0], [...(groups.get(rule.split(":", 1)[0]) ?? []), rule]);
  return [...groups.entries()];
}
type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export interface AppProps {
  businessId: string | null;
  initialLang: Lang;
  tokenStorage: Store;
  langStorage: Store;
}

export function App({ businessId, initialLang, tokenStorage, langStorage }: AppProps) {
  const [lang, setLang] = useState<Lang>(initialLang);
  const [token, setToken] = useState<string | null>(() => tokenStorage.getItem(TOKEN_KEY));
  const [phase, setPhase] = useState<Phase>(token ? "ready" : "signed_out");
  const [tokenDraft, setTokenDraft] = useState("");
  const [review, setReview] = useState("");
  const [rating, setRating] = useState("");
  const [name, setName] = useState("");
  const [language, setLanguage] = useState("");
  const [ownOn, setOwnOn] = useState(false);
  const [own, setOwn] = useState("");
  const [busy, setBusy] = useState<"draft" | "approve" | null>(null);
  const [current, setCurrent] = useState<Current | null>(null);
  const [refused, setRefused] = useState<string[] | null>(null);
  const [approved, setApproved] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [items, setItems] = useState<Reply[] | null>(null);
  const lastBody = useRef<DraftBody | null>(null); // in memory only, for "Try again"

  const text = (key: Key, values?: Record<string, string | number>) => t(lang, key, values);
  const changeLang = (next: Lang) => { setLang(next); langStorage.setItem(LANG_KEY, next); document.documentElement.lang = next; };

  const fail = useCallback((error: unknown) => {
    const kind = error instanceof ApiFailure ? error.kind : "unavailable";
    if (kind === "unauthorized") { setPhase("rejected"); return; }
    if (kind === "limit") {
      const minutes = Math.max(1, Math.ceil((error as ApiFailure).retryAfterSeconds / 60));
      setProblem({ key: "errLimit", values: { minutes } });
    } else {
      setProblem({ key: ({ too_many_open: "errTooManyOpen", conflict: "errConflict", invalid: "errInvalid", unavailable: "errUnavailable" } as const)[kind] });
    }
  }, []);

  const reload = useCallback(async () => {
    if (!businessId || !token) return;
    try { setItems(await listReplies(businessId, token)); } catch (error) { fail(error); }
  }, [businessId, token, fail]);
  useEffect(() => { if (phase === "ready") void reload(); }, [phase, reload]);

  const signIn = (e: FormEvent) => {
    e.preventDefault();
    const value = tokenDraft.trim();
    if (!value) return;
    tokenStorage.setItem(TOKEN_KEY, value);
    setTokenDraft("");
    setToken(value);
    setPhase("ready");
  };
  const signOut = () => {
    tokenStorage.removeItem(TOKEN_KEY);
    setToken(null); setPhase("signed_out"); setItems(null); setCurrent(null); setRefused(null); setApproved(null); lastBody.current = null;
  };

  const bodyFromForm = (): DraftBody => ({
    review: review.trim(),
    ...(rating ? { rating: Number(rating) } : {}),
    ...(name.trim() ? { reviewer_name: name.trim() } : {}),
    ...(language ? { language: language as Lang } : {}),
    ...(ownOn && own.trim() ? { own_text: own.trim() } : {}),
  });

  const runDraft = async (body: DraftBody, replacing: string | null) => {
    if (!businessId || !token) return;
    setBusy("draft"); setProblem(null); setApproved(null); setCopied(false);
    try {
      const result = await draftReply(businessId, token, body);
      if (result.outcome === "drafted") {
        lastBody.current = { ...body, own_text: undefined };
        if (replacing) { try { await deleteReply(businessId, token, replacing); } catch { /* the old draft stays in the list */ } }
        setCurrent({ id: result.reply.id, text: result.reply.draft ?? "", language: result.language });
        setRefused(null);
        setReview(""); setRating(""); setName(""); setOwn(""); setOwnOn(false); // the form is cleared once a draft is stored
        await reload();
      } else {
        lastBody.current = { ...body, own_text: undefined };
        setRefused(result.rules);
      }
    } catch (error) { fail(error); } finally { setBusy(null); }
  };

  const submit = (e: FormEvent) => { e.preventDefault(); if (review.trim()) void runDraft(bodyFromForm(), current?.id ?? null); };
  const tryAgain = () => { if (lastBody.current) void runDraft(lastBody.current, current?.id ?? null); };

  const approve = async () => {
    if (!businessId || !token || !current) return;
    setBusy("approve"); setProblem(null);
    try {
      const result = await approveReply(businessId, token, current.id, current.text);
      if (result.outcome === "approved") {
        setApproved(result.text); setCurrent(null); setRefused(null); lastBody.current = null; setCopied(false);
        await reload();
      } else {
        setRefused(result.rules);
      }
    } catch (error) { fail(error); } finally { setBusy(null); }
  };

  const remove = async (id: string) => {
    if (!businessId || !token) return;
    try {
      await deleteReply(businessId, token, id);
      if (current?.id === id) { setCurrent(null); setRefused(null); lastBody.current = null; }
      await reload();
    } catch (error) { fail(error); }
  };

  const openItem = (item: Reply) => {
    setCurrent({ id: item.id, text: item.draft ?? "", language: item.language });
    lastBody.current = { review: item.review, ...(item.rating ? { rating: item.rating } : {}), language: item.language };
    setRefused(null); setApproved(null); setProblem(null);
  };

  const copy = async () => {
    if (approved === null) return;
    try { await navigator.clipboard.writeText(approved); setCopied(true); } catch { setCopied(false); }
  };

  const waiting = (items ?? []).filter((i) => i.status === "open");
  const done = (items ?? []).filter((i) => i.status === "done");

  return (
    <div className="page">
      <header className="top">
        <span className="brand"><img src={logoUrl} alt="" />{text("appName")}</span>
        <span className="spacer" />
        <button type="button" onClick={() => changeLang(lang === "en" ? "es" : "en")} lang={lang === "en" ? "es" : "en"}>{text("switchTo")}</button>
        {phase === "ready" && <button type="button" onClick={signOut}>{text("signOut")}</button>}
      </header>
      <main>
        <p className="muted">{text("lead")}</p>
        {!businessId && <p className="problem" role="alert">{text("noBusiness")}</p>}
        {businessId && phase !== "ready" && (
          <form className="card" onSubmit={signIn}>
            <label htmlFor="token">{text("tokenLabel")}</label>
            <input id="token" type="password" autoComplete="off" value={tokenDraft} onChange={(e) => setTokenDraft(e.target.value)} />
            <p className="muted small">{text("tokenHelp")}</p>
            {phase === "rejected" && <p className="problem" role="alert">{text("tokenRejected")}</p>}
            <button className="primary" type="submit" disabled={!tokenDraft.trim()}>{text("signIn")}</button>
          </form>
        )}
        {businessId && phase === "ready" && (
          <>
            <form className="card" onSubmit={submit}>
              <label htmlFor="review">{text("reviewLabel")}</label>
              <textarea id="review" rows={5} maxLength={REVIEW_MAX} value={review} onChange={(e) => setReview(e.target.value)} aria-describedby="review-help" />
              <p id="review-help" className="muted small">{text("reviewHelp")} {text("count", { n: review.length, max: REVIEW_MAX })}</p>
              <div className="row">
                <div className="field">
                  <label htmlFor="rating">{text("ratingLabel")}</label>
                  <select id="rating" value={rating} onChange={(e) => setRating(e.target.value)}>
                    <option value="">{text("ratingNone")}</option>
                    {[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n === 1 ? text("star") : text("stars", { n })}</option>)}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="language">{text("languageLabel")}</label>
                  <select id="language" value={language} onChange={(e) => setLanguage(e.target.value)}>
                    <option value="">{text("langAuto")}</option>
                    <option value="en">{text("langEn")}</option>
                    <option value="es">{text("langEs")}</option>
                  </select>
                </div>
              </div>
              <label htmlFor="name">{text("nameLabel")}</label>
              <input id="name" type="text" maxLength={80} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} aria-describedby="name-help" />
              <p id="name-help" className="muted small">{text("nameHelp")}</p>
              <label className="check"><input type="checkbox" checked={ownOn} onChange={(e) => setOwnOn(e.target.checked)} /> {text("ownToggle")}</label>
              {ownOn && (
                <>
                  <label htmlFor="own">{text("ownLabel")}</label>
                  <textarea id="own" rows={4} maxLength={REPLY_MAX} value={own} onChange={(e) => setOwn(e.target.value)} />
                </>
              )}
              <button className="primary" type="submit" disabled={busy !== null || !review.trim() || (ownOn && !own.trim())}>
                {busy === "draft" ? text("drafting") : ownOn ? text("ownBtn") : text("draftBtn")}
              </button>
            </form>

            <div aria-live="polite">
              {problem && <p className="problem" role="alert">{text(problem.key, problem.values)}</p>}
            </div>

            {refused && (
              <section className="card refused" aria-labelledby="refused-title">
                <h2 id="refused-title">{text("refusedTitle")}</h2>
                <p className="muted small">{text("refusedHelp")}</p>
                <ul>
                  {groupRules(refused).map(([prefix, names]) => (
                    <li key={prefix}>{ruleText(lang, prefix)} {names.map((rule) => <code key={rule} className="tag">{rule}</code>)}</li>
                  ))}
                </ul>
                {lastBody.current && <button type="button" onClick={tryAgain} disabled={busy !== null}>{text("tryAgain")}</button>}
              </section>
            )}

            {current && (
              <section className="card">
                <h2 id="draft-title">{text("draftTitle")}</h2>
                <p className="muted small">{text("draftHelp")}</p>
                <textarea id="draft" aria-labelledby="draft-title" lang={current.language} rows={6} maxLength={REPLY_MAX} value={current.text}
                  onChange={(e) => setCurrent({ ...current, text: e.target.value })} />
                <div className="options">
                  <button className="primary" type="button" onClick={() => void approve()} disabled={busy !== null || !current.text.trim()}>
                    {busy === "approve" ? text("approving") : text("approve")}
                  </button>
                  {lastBody.current && <button type="button" onClick={tryAgain} disabled={busy !== null}>{text("tryAgain")}</button>}
                  <button type="button" onClick={() => void remove(current.id)} disabled={busy !== null}>{text("discard")}</button>
                </div>
              </section>
            )}

            {approved !== null && (
              <section className="card" aria-labelledby="approved-title">
                <h2 id="approved-title">{text("approvedTitle")}</h2>
                <p className="reply" lang={lang}>{approved}</p>
                <div className="options">
                  <button className="primary" type="button" onClick={() => void copy()}>{copied ? text("copied") : text("copy")}</button>
                </div>
                <p className="muted small">{text("notPosted")}</p>
              </section>
            )}

            <section aria-labelledby="waiting-title">
              <h2 id="waiting-title">{text("waitingTitle")}</h2>
              {items === null ? <p className="muted">{text("loading")}</p> : waiting.length === 0 ? <p className="muted">{text("emptyList")}</p> : (
                <ul className="requests">
                  {waiting.map((item) => (
                    <li key={item.id}>
                      <span className="summary">{item.summary}</span>
                      <span className="row">
                        <button type="button" onClick={() => openItem(item)}>{text("open")}</button>
                        <button type="button" onClick={() => void remove(item.id)}>{text("delete")}</button>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section aria-labelledby="done-title">
              <h2 id="done-title">{text("doneTitle")}</h2>
              {items === null ? <p className="muted">{text("loading")}</p> : done.length === 0 ? <p className="muted">{text("emptyList")}</p> : (
                <ul className="requests">
                  {done.map((item) => (
                    <li key={item.id}>
                      <span className="summary">{item.summary}</span>
                      <span className="row"><button type="button" onClick={() => void remove(item.id)}>{text("delete")}</button></span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
