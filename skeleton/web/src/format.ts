import type { Capture } from "./api/types";
import type { Locale } from "./i18n";
/** "Tuesday, Nov 3" style date for human-readable origins, in the language of the app. */
export function formatDate(iso: string, locale: Locale = "en"): string {
  return new Date(iso).toLocaleDateString(locale === "en" ? "en-US" : locale, {
    weekday: "long",
    month: "short",
    day: "numeric",
  });
}
export function snippet(text: string, max = 80): string {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length > max ? `${flat.slice(0, max - 1)}…` : flat;
}
/**
 * What a photo capture is about, in the owner's own words: the owner's note, else the photo description, never the
 * stored `content` with its internal labels. An older row with neither field gets the text out of `content`.
 */
export function photoAbout(capture: Capture, max = 80): string {
  const own = capture.owner_note?.trim() || capture.photo_description?.trim();
  if (own) return snippet(own, max);
  const note = /(?:^|\n\n)Owner's note: ([\s\S]*?)(?=\n\nWhat the photo shows: |$)/.exec(capture.content);
  const shows = /What the photo shows: ([\s\S]*)$/.exec(capture.content);
  return snippet(note?.[1] || shows?.[1] || "", max);
}
