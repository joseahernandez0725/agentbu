import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { en, type Strings } from "./en";
import { es } from "./es";
export type { Strings };
export { en, es };
export type Locale = "en" | "es";
export const LOCALES: readonly Locale[] = ["en", "es"];
/** What each language is called in its own language (shown in the language choice; never translated). */
export const LOCALE_NAMES: Record<Locale, string> = { en: "English", es: "Español" };
const TABLES: Record<Locale, Strings> = { en, es };
/** Where the owner's choice is kept: this device only. */
export const LOCALE_KEY = "contentbu.language";
export function isLocale(value: unknown): value is Locale {
  return value === "en" || value === "es";
}
export function tableFor(locale: Locale): Strings {
  return TABLES[locale];
}
function storage(): Storage | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}
/** The stored choice, or `undefined` when there is none or it is not a language we have. */
export function readStoredLocale(): Locale | undefined {
  const value = storage()?.getItem(LOCALE_KEY);
  return isLocale(value) ? value : undefined;
}
/** The stored choice wins; otherwise the business's `owner_language`; otherwise English. */
export function resolveLocale(ownerLanguage: string | undefined): Locale {
  return readStoredLocale() ?? (isLocale(ownerLanguage) ? ownerLanguage : "en");
}
interface LocaleState {
  locale: Locale;
  setLocale: (locale: Locale) => void;
}
// Without a provider (tests, previews) the app is in English.
const LocaleContext = createContext<LocaleState>({ locale: "en", setLocale: () => {} });
/** Keeps the active language. `defaultLanguage` is the business's `owner_language`. */
export function LocaleProvider({ defaultLanguage, children }: { defaultLanguage?: string; children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(() => resolveLocale(defaultLanguage));
  const setLocale = useCallback((next: Locale) => {
    try {
      storage()?.setItem(LOCALE_KEY, next);
    } catch {
      /* private mode: the choice lasts until the page closes */
    }
    setLocaleState(next);
  }, []);
  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);
  const value = useMemo(() => ({ locale, setLocale }), [locale, setLocale]);
  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
}
export function useLocale(): LocaleState {
  return useContext(LocaleContext);
}
/** The table for the active language. */
export function useT(): Strings {
  return TABLES[useContext(LocaleContext).locale];
}
/** The display name of a language code ("en" becomes "English"); an unknown code is shown as it is. */
export function languageName(t: Strings, code: string): string {
  return t.languageNames[code] ?? code;
}
/** Upper-cases the first letter, for a name used as a title or an option ("inglés" becomes "Inglés"). */
export function capitalize(text: string): string {
  return text.charAt(0).toLocaleUpperCase() + text.slice(1);
}
/** "English", or "English and Spanish" for a post in several languages, in the post's order. */
export function languagesLabel(t: Strings, codes: readonly string[]): string {
  const names = codes.map((code) => languageName(t, code));
  if (names.length === 0) return "";
  return capitalize(
    names.slice(1).reduce((all, name) => t.languageChoice.both(all, name), t.languageChoice.only(names[0])),
  );
}
