import type { Capture } from "./api/types";
import { isSearchEngine } from "./searchEngines";
import { snippet } from "./format";

/** All provenance wording lives here, keyed by locale, so Spanish is a table addition. */
export const STRINGS = {
  en: {
    asked: (app: string, when: string, about: string) =>
      `From what you asked ${app} ${when} about “${about}”`,
    searched: (app: string, when: string, about: string) =>
      `From what you searched on ${app} ${when} about “${about}”`,
    photo: (when: string, about: string) => `From a photo you uploaded ${when} about “${about}”`,
    page: (when: string, about: string) => `From a page you saved ${when} about “${about}”`,
    captured: (when: string, about: string) =>
      `From what you captured ${when} about “${about}”`,
    fallback: "From what you captured",
    today: "today",
    on: (day: string) => `on ${day}`,
    more: (n: number) => `(+${n} more)`,
  },
} as const;

export type Locale = keyof typeof STRINGS;

const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function startOfDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

/** "today", "on Tuesday" (1 to 6 days ago) or "on Nov 3" (older, or a future clock), by calendar day. */
export function dayPhrase(at: Date, now: Date, locale: Locale = "en"): string {
  const t = STRINGS[locale];
  const days = Math.round((startOfDay(now) - startOfDay(at)) / 86_400_000);
  if (days === 0) return t.today;
  if (days >= 1 && days <= 6) return t.on(WEEKDAYS[at.getDay()]);
  return t.on(`${MONTHS[at.getMonth()]} ${at.getDate()}`);
}

function lineFor(c: Capture, now: Date, locale: Locale): string {
  const t = STRINGS[locale];
  const when = dayPhrase(new Date(c.captured_at ?? c.created_at), now, locale);
  const app = (c.origin_app ?? "").trim();
  // A photo reads from stored fields only: the owner's note, else the first words of the description.
  if (c.media_type === "photo") {
    const photoAbout = snippet(c.owner_note?.trim() || c.photo_description?.trim() || "");
    return photoAbout ? t.photo(when, photoAbout) : t.fallback;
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
  const t = STRINGS[locale];
  if (captures.length === 0) return t.fallback;
  const extra = captures.length - 1;
  const more = extra > 0 ? ` ${t.more(extra)}` : "";
  return `${lineFor(captures[0], now, locale)}${more}`;
}
