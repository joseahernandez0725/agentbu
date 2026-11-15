import type { Capture } from "./api/types";
import { photoAbout, snippet } from "./format";
import { tableFor, type Locale } from "./i18n";
import { isSearchEngine } from "./searchEngines";
export type { Locale };
function startOfDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}
/** "today", "on Tuesday" (1 to 6 days ago) or "on Nov 3" (older, or a future clock), by calendar day. */
export function dayPhrase(at: Date, now: Date, locale: Locale = "en"): string {
  const t = tableFor(locale).provenance;
  const days = Math.round((startOfDay(now) - startOfDay(at)) / 86_400_000);
  if (days === 0) return t.today;
  if (days >= 1 && days <= 6) return t.on(new Intl.DateTimeFormat(locale, { weekday: "long" }).format(at));
  return t.on(t.date(new Intl.DateTimeFormat(locale, { month: "short" }).format(at).replace(/\.$/, ""), at.getDate()));
}
function lineFor(c: Capture, now: Date, locale: Locale): string {
  const t = tableFor(locale).provenance;
  const when = dayPhrase(new Date(c.captured_at ?? c.created_at), now, locale);
  const app = (c.origin_app ?? "").trim();
  // A photo reads from stored fields only: the owner's note, else the first words of the description.
  if (c.media_type === "photo") {
    const about = photoAbout(c);
    return about ? t.photo(when, about) : t.fallback;
  }
  const about = snippet(c.source_title?.trim() || c.content);
  if (c.source_type === "mcp" && app) return t.asked(app, when, about);
  if (c.source_type === "extension" && isSearchEngine(app)) return t.searched(app, when, about);
  if (c.source_type === "extension") return t.page(when, about);
  return t.captured(when, about);
}
/** The Idea Board origin line. Built from stored fields only; an app name appears only if stored. */
export function provenanceLine(
  captures: Capture[],
  now: Date = new Date(),
  locale: Locale = "en",
): string {
  const t = tableFor(locale).provenance;
  if (captures.length === 0) return t.fallback;
  const extra = captures.length - 1;
  const more = extra > 0 ? ` ${t.more(extra)}` : "";
  return `${lineFor(captures[0], now, locale)}${more}`;
}
