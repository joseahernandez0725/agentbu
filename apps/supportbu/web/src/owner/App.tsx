import { type FormEvent, useCallback, useEffect, useState } from "react";
import logoUrl from "@agentbu/kit/logo.svg";
import { ApiFailure, type OwnerRequest, listDemoRequests, listRequests, markRequest } from "../api";
import { type Key, type Lang, t } from "../strings";

// The owner's view of the quote requests. No Firebase and no third-party script here. The owner's `pwa` token is kept only in this
// tab's sessionStorage (key `supportbu.token`) and sent as `Authorization: Bearer`. Customer text is rendered as text.
// Demo mode ("See it as the owner (demo)"): no token, read-only, four invented requests from the server's constants. It never reads or
// writes the token, never shows a seen/done button and never calls the owner's routes.

export const TOKEN_KEY = "supportbu.token";
type Filter = "all" | "open" | "seen" | "done";
type Status = "signed_out" | "loading" | "ready" | "unauthorized" | "error";

export interface OwnerAppProps {
  businessId: string | null;
  initialLang: Lang;
  storage: Pick<Storage, "getItem" | "setItem" | "removeItem">;
  /** The public demo business of this build (see `demoBusinessFromEnv`); with none, the entry shows its line without the button. */
  demoBusinessId?: string | null;
}

const STATUS_KEY: Record<OwnerRequest["status"], Key> = { open: "statusOpen", seen: "statusSeen", done: "statusDone" };
const FILTER_KEY: Record<Filter, Key> = { all: "ownerFilterAll", open: "ownerFilterOpen", seen: "ownerFilterSeen", done: "ownerFilterDone" };

export function OwnerApp({ businessId, initialLang, storage, demoBusinessId = null }: OwnerAppProps) {
  const [lang, setLang] = useState<Lang>(initialLang);
  const [token, setToken] = useState<string | null>(() => storage.getItem(TOKEN_KEY));
  const [draft, setDraft] = useState("");
  const [status, setStatus] = useState<Status>(token ? "loading" : "signed_out");
  const [filter, setFilter] = useState<Filter>("all");
  const [items, setItems] = useState<OwnerRequest[]>([]);
  const [open, setOpen] = useState<OwnerRequest | null>(null);
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState(false);

  const load = useCallback(async () => {
    if (!businessId || (!demo && !token)) return;
    setStatus("loading");
    try {
      setItems(demo ? await listDemoRequests(businessId) : await listRequests(businessId, token as string, filter === "all" ? null : filter));
      setStatus("ready");
    } catch (error) {
      const kind = error instanceof ApiFailure ? error.error.kind : "unavailable";
      setStatus(kind === "unauthorized" || kind === "not_found" ? "unauthorized" : "error");
    }
  }, [businessId, token, filter, demo]);

  const enterDemo = () => { setOpen(null); setItems([]); setDemo(true); setStatus("loading"); };
  const exitDemo = () => { setDemo(false); setOpen(null); setItems([]); setStatus(token ? "loading" : "signed_out"); };

  useEffect(() => { void load(); }, [load]);

  const signIn = (e: FormEvent) => {
    e.preventDefault();
    const value = draft.trim();
    if (!value) return;
    storage.setItem(TOKEN_KEY, value);
    setDraft("");
    setToken(value);
  };

  const signOut = () => {
    storage.removeItem(TOKEN_KEY);
    setToken(null); setItems([]); setOpen(null); setStatus("signed_out");
  };

  const move = async (item: OwnerRequest, next: "seen" | "done") => {
    if (!businessId || !token || demo) return;
    setBusy(true);
    try {
      const updated = await markRequest(businessId, token, item.id, next);
      setOpen(updated);
      setItems((all) => all.map((x) => (x.id === updated.id ? updated : x)));
    } catch {
      await load();
    } finally {
      setBusy(false);
    }
  };

  const when = (iso: string) => new Date(iso).toLocaleString(lang === "es" ? "es-US" : "en-US", { dateStyle: "medium", timeStyle: "short" });

  return (
    <div className="page" lang={lang}>
      <header className="top">
        <span className="brand"><img src={logoUrl} alt="" width={24} height={30} />{t(lang, "appName")}</span>
        <span className="spacer" />
        <button type="button" onClick={() => setLang(lang === "en" ? "es" : "en")}>{t(lang, "langSwitch")}</button>
        {demo && <button type="button" onClick={exitDemo}>{t(lang, "ownerDemoExit")}</button>}
        {!demo && token && <button type="button" onClick={signOut}>{t(lang, "ownerSignOut")}</button>}
      </header>
      <main>
        <h1>{t(lang, "ownerTitle")}</h1>
        {demo ? (
          <div className="banner" role="note">
            <strong>{t(lang, "ownerDemoLabel")}</strong>
            <p className="small">{t(lang, "ownerDemoNote")}</p>
          </div>
        ) : (
          <p className="muted small">{t(lang, "ownerRetention")}</p>
        )}

        {!businessId && (
          <section className="card">
            <p>{t(lang, "entryLine")}</p>
            {demoBusinessId && <a className="button primary" href={`/owner/?b=${encodeURIComponent(demoBusinessId)}`}>{t(lang, "entryDemoButton")}</a>}
          </section>
        )}
        {!businessId && <p className="problem" role="alert">{t(lang, "ownerNoBusiness")}</p>}

        {businessId && status === "signed_out" && !demo && (
          <section className="card">
            <button type="button" onClick={enterDemo}>{t(lang, "ownerDemoButton")}</button>
            <p className="small muted">{t(lang, "ownerDemoHint")}</p>
          </section>
        )}

        {businessId && status === "signed_out" && !demo && (
          <form className="card" onSubmit={signIn}>
            <label htmlFor="token">{t(lang, "ownerTokenLabel")}</label>
            <p className="small muted">{t(lang, "ownerTokenHint")}</p>
            <div className="row">
              <div style={{ flex: 1, minWidth: "12rem" }}>
                <input id="token" type="password" autoComplete="off" value={draft} onChange={(e) => setDraft(e.target.value)} />
              </div>
              <button type="submit" className="primary" disabled={!draft.trim()}>{t(lang, "ownerSignIn")}</button>
            </div>
          </form>
        )}

        {status === "loading" && <div className="spine" role="status" aria-label={t(lang, "loading")}><span /><span /><span /></div>}
        {status === "unauthorized" && (
          <div className="problem" role="alert">
            <p>{t(lang, "ownerUnauthorized")}</p>
            {demo
              ? <button type="button" onClick={exitDemo}>{t(lang, "ownerDemoExit")}</button>
              : <button type="button" onClick={signOut}>{t(lang, "ownerSignOut")}</button>}
          </div>
        )}
        {status === "error" && (
          <div className="problem" role="alert">
            <p>{t(lang, "errorTitle")}</p>
            <button type="button" onClick={() => void load()}>{t(lang, "retry")}</button>
          </div>
        )}

        {status === "ready" && !open && (
          <section className="card">
            {!demo && (
              <div className="row" role="group" aria-label={t(lang, "ownerStatus")}>
                {(Object.keys(FILTER_KEY) as Filter[]).map((f) => (
                  <button key={f} type="button" aria-pressed={filter === f} className={filter === f ? "primary" : ""} onClick={() => setFilter(f)}>
                    {t(lang, FILTER_KEY[f])}
                  </button>
                ))}
              </div>
            )}
            {items.length === 0 ? (
              <p className="muted">{t(lang, "ownerEmpty")}</p>
            ) : (
              <ul className="requests">
                {items.map((item) => (
                  <li key={item.id}>
                    <button type="button" onClick={() => setOpen(item)}>
                      <strong>{item.summary}</strong>
                      <span className="small muted"> · {when(item.created_at)} · </span>
                      <span className="tag">{t(lang, STATUS_KEY[item.status])}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {status === "ready" && open && (
          <section className="card">
            <button type="button" onClick={() => setOpen(null)}>{t(lang, "ownerBack")}</button>
            <h2>{open.summary}</h2>
            {open.demo && <p className="banner">{t(lang, "ownerDemo")}</p>}
            {open.incomplete && <p className="banner">{t(lang, "ownerIncomplete")}</p>}
            <dl className="facts">
              <dt>{t(lang, "previewJob")}</dt><dd>{open.job ?? "—"}</dd>
              <dt>{t(lang, "previewArea")}</dt><dd>{open.area ?? "—"}</dd>
              <dt>{t(lang, "previewWhen")}</dt><dd>{open.when ?? "—"}</dd>
              <dt>{t(lang, "previewName")}</dt><dd>{open.name ?? "—"}</dd>
              <dt>{t(lang, "previewContact")}</dt><dd>{[open.phone, open.email].filter(Boolean).join(" · ") || "—"}</dd>
              <dt>{t(lang, "ownerLanguage")}</dt><dd>{open.language === "es" ? "Español" : "English"}</dd>
              <dt>{t(lang, "ownerCreated")}</dt><dd>{when(open.created_at)}</dd>
              <dt>{t(lang, "ownerStatus")}</dt><dd>{t(lang, STATUS_KEY[open.status])}</dd>
            </dl>
            {!demo && (
              <div className="row">
                {open.status === "open" && <button type="button" disabled={busy} onClick={() => void move(open, "seen")}>{t(lang, "ownerMarkSeen")}</button>}
                {open.status !== "done" && <button type="button" className="primary" disabled={busy} onClick={() => void move(open, "done")}>{t(lang, "ownerMarkDone")}</button>}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
