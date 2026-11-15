import { en, type Strings } from "./en";

export type { Strings };
export { en };

/**
 * The table for the active language. English only until the Spanish table exists, so every caller already goes
 * through one place.
 */
export function useT(): Strings {
  return en;
}

/** The display name of a language code ("en" becomes "English"); an unknown code is shown as it is. */
export function languageName(t: Strings, code: string): string {
  return t.languageNames[code] ?? code;
}

/** "English", or "English and Spanish" for a post in several languages, in the post's order. */
export function languagesLabel(t: Strings, codes: readonly string[]): string {
  const names = codes.map((code) => languageName(t, code));
  if (names.length === 0) return "";
  return names.slice(1).reduce((all, name) => t.languageChoice.both(all, name), t.languageChoice.only(names[0]));
}
