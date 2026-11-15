import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import fc from "fast-check";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { Capture, Claim } from "./api/types";
import { photoAbout, snippet } from "./format";
import { en, es, LOCALE_KEY, LocaleProvider, tableFor, type Locale } from "./i18n";
import { provenanceLine } from "./provenance";
import { ClaimSources } from "./screens/PostView";
import { Settings } from "./screens/Settings";
beforeEach(() => localStorage.clear());
afterEach(cleanup);
// -- parity of the two tables -----------------------------------------------------------------------------------------
type Leaf = string | ((...args: never[]) => string);
function leaves(table: object, prefix = ""): Map<string, Leaf> {
  const out = new Map<string, Leaf>();
  for (const [key, value] of Object.entries(table)) {
    if (typeof value === "object" && value !== null) {
      for (const [k, v] of leaves(value, `${prefix}${key}.`)) out.set(k, v);
    } else out.set(`${prefix}${key}`, value as Leaf);
  }
  return out;
}
/** Names of the values a string takes: call it with markers and see which ones come back. */
function placeholders(value: Leaf, skipFirst: boolean): string[] {
  if (typeof value === "string") return [];
  const markers = Array.from({ length: value.length }, (_, i) => `§${i}§`);
  const text = (value as (...a: string[]) => string)(...markers);
  return markers.filter((m, i) => !(skipFirst && i === 0) && text.includes(m));
}
describe("the English and Spanish tables", () => {
  const english = leaves(en);
  const spanish = leaves(es);
  it("have the same keys", () => {
    expect([...spanish.keys()].sort()).toEqual([...english.keys()].sort());
  });
  it("have strings of the same kind, none empty", () => {
    for (const [key, value] of english) {
      expect(typeof spanish.get(key), key).toBe(typeof value);
      if (typeof value === "string") expect(spanish.get(key)?.length, key).toBeGreaterThan(0);
    }
  });
  it("use the same placeholders in every string with values", () => {
    for (const [key, value] of english) {
      const other = spanish.get(key) as Leaf;
      if (typeof value === "string") continue;
      expect((other as (...a: never[]) => string).length, `${key} arity`).toBe(value.length);
      // `errors.rateLimited` takes the kind of limit as a word, which each language says its own way.
      const skip = key === "errors.rateLimited";
      expect(placeholders(other, skip), key).toEqual(placeholders(value, skip));
      expect(placeholders(value, skip).length, `${key} uses every value`).toBe(value.length - (skip ? 1 : 0));
    }
  });
});
// -- no owner-facing text outside the tables --------------------------------------------------------------------------
// Every screen and component, as text; the tables and the tests are not scanned.
const SOURCES = import.meta.glob(["./**/*.tsx", "!./**/*.test.tsx", "!./i18n/**"], {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;
describe("the screens", () => {
  // The product name is not translated; a URL hint is not a language.
  const ALLOWED = new Set(["ContentBu", "…"]);
  const isCode = (text: string) => /[;=(){}]|&&|\|\||\/\//.test(text) && !/^https?:\/\//.test(text);
  it("hold no text literals in JSX outside the tables", () => {
    expect(Object.keys(SOURCES).length).toBeGreaterThan(5);
    const found: string[] = [];
    for (const [file, source] of Object.entries(SOURCES)) {
      // Text between a tag and the next tag that has a letter in it, and the attributes read aloud or shown.
      const texts = [...source.matchAll(/>([^<>{}]*[A-Za-z][^<>{}]*)</g)].map((m) => m[1].trim());
      const attributes = [...source.matchAll(/\b(?:placeholder|aria-label|alt|title|label)="([^"]*[A-Za-z][^"]*)"/g)].map(
        (m) => m[1].trim(),
      );
      for (const text of [...texts.filter((x) => !isCode(x)), ...attributes]) {
        if (!ALLOWED.has(text) && !/^https?:\/\/…?$/.test(text)) found.push(`${file}: ${text}`);
      }
    }
    expect(found).toEqual([]);
  });
});
// -- the language choice ----------------------------------------------------------------------------------------------
function renderSettings(defaultLanguage?: string) {
  return render(
    <MemoryRouter>
      <LocaleProvider defaultLanguage={defaultLanguage}>
        <Settings />
      </LocaleProvider>
    </MemoryRouter>,
  );
}
const appLanguage = (locale: Locale) => ({ name: tableFor(locale).settings.appLanguageLabel });
describe("the language of the app", () => {
  it("is the business's owner_language when nothing is stored", () => {
    renderSettings("es");
    expect(screen.getByRole("heading", { name: es.settings.title })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("es");
  });
  it("is English when the owner_language is not a language we have", () => {
    renderSettings("fr");
    expect(screen.getByRole("heading", { name: en.settings.title })).toBeInTheDocument();
  });
  it("is the stored choice when there is one, over the owner_language", () => {
    localStorage.setItem(LOCALE_KEY, "en");
    renderSettings("es");
    expect(screen.getByRole("heading", { name: en.settings.title })).toBeInTheDocument();
  });
  it("ignores a stored value that is not a language we have", () => {
    localStorage.setItem(LOCALE_KEY, "klingon");
    renderSettings("es");
    expect(screen.getByRole("heading", { name: es.settings.title })).toBeInTheDocument();
  });
  it("changes the visible text at once, and the choice survives a reload", () => {
    const first = renderSettings("es");
    fireEvent.change(screen.getByRole("combobox", appLanguage("es")), { target: { value: "en" } });
    expect(screen.getByRole("heading", { name: en.settings.title })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: es.settings.title })).not.toBeInTheDocument();
    expect(localStorage.getItem(LOCALE_KEY)).toBe("en");
    first.unmount();
    renderSettings("es"); // a reload: the business default is Spanish again, the stored choice wins
    expect(screen.getByRole("heading", { name: en.settings.title })).toBeInTheDocument();
    fireEvent.change(screen.getByRole("combobox", appLanguage("en")), { target: { value: "es" } });
    expect(screen.getByRole("heading", { name: es.settings.title })).toBeInTheDocument();
  });
  it("offers each language by its own name", () => {
    renderSettings("en");
    const options = screen.getByRole("combobox", appLanguage("en")).querySelectorAll("option");
    expect([...options].map((o) => o.textContent)).toEqual(["English", "Español"]);
  });
});
// -- Property K8: photo provenance in both languages --------------------------------------------------------------------
const NOW = new Date("2026-11-10T15:00:00Z");
const words = fc.stringMatching(/^[A-Za-z0-9][A-Za-z0-9 ]{0,70}$/).filter((s) => s.trim().length > 0);
const LABELS = [/Owner's note/i, /What the photo shows/i];
function photo(over: Partial<Capture>): Capture {
  return {
    id: "c1",
    business_id: "b1",
    source_type: "manual",
    content: "",
    classification: "business_relevant",
    created_at: "2026-11-10T12:00:00Z",
    media_type: "photo",
    ...over,
  };
}
function stored(note: string, description: string): string {
  return [note && `Owner's note: ${note}`, description && `What the photo shows: ${description}`].filter(Boolean).join("\n\n");
}
describe("photo provenance in both languages", () => {
  // Feature: construction, Property K8
  it("shows the owner's note, else the photo description, in the language of the app and with no internal label", () => {
    fc.assert(
      fc.property(fc.constantFrom<Locale>("en", "es"), fc.option(words, { nil: "" }), fc.option(words, { nil: "" }), (locale, note, description) => {
        const n = (note ?? "").trim();
        const d = (description ?? "").trim();
        const line = provenanceLine([photo({ owner_note: n, photo_description: d, content: stored(n, d) })], NOW, locale);
        const t = tableFor(locale).provenance;
        const about = n || d;
        // Today: the same day as NOW.
        expect(line).toBe(about ? t.photo(t.today, snippet(about)) : t.fallback);
        for (const label of LABELS) expect(line).not.toMatch(label);
      }),
    );
  });
  // Feature: construction, Property K8
  it("reads an older row, with only the stored text, without its labels", () => {
    fc.assert(
      fc.property(fc.constantFrom<Locale>("en", "es"), words, words, fc.boolean(), (locale, note, description, withNote) => {
        const n = withNote ? note.trim() : "";
        const d = description.trim();
        const line = provenanceLine([photo({ content: stored(n, d) })], NOW, locale);
        expect(line).toContain(snippet(n || d));
        for (const label of LABELS) expect(line).not.toMatch(label);
      }),
    );
  });
  // Feature: construction, Property K8
  it("shows the same words as the claim source of a photo, in both languages", () => {
    fc.assert(
      fc.property(fc.constantFrom<Locale>("en", "es"), fc.option(words, { nil: "" }), words, (locale, note, description) => {
        const n = (note ?? "").trim();
        const d = description.trim();
        const capture = photo({ owner_note: n, photo_description: d, content: stored(n, d) });
        const claim: Claim = { id: "k", text: "A claim.", source_capture_id: "c1", source: { id: "c1", source_type: "manual" } };
        localStorage.setItem(LOCALE_KEY, locale);
        const { container, unmount } = render(
          <LocaleProvider>
            <ClaimSources claim={claim} captures={[capture]} />
          </LocaleProvider>,
        );
        const text = container.textContent ?? "";
        expect(text).toContain(photoAbout(capture, 60));
        for (const label of LABELS) expect(text).not.toMatch(label);
        unmount();
      }),
    );
  });
  it("shows the Spanish wording with Spanish dates", () => {
    const c = photo({ owner_note: "Muro de contención", created_at: "2026-11-03T12:00:00Z" });
    expect(provenanceLine([c], NOW, "es")).toBe("De una foto que subiste el 3 nov sobre «Muro de contención»");
    expect(provenanceLine([photo({ owner_note: "x", created_at: "2026-11-09T12:00:00Z" })], NOW, "es")).toBe(
      "De una foto que subiste el lunes sobre «x»",
    );
  });
});
