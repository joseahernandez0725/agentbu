/**
 * The accent colour of a business (skeleton-theme spec, Requirement 2). Each ContentBu industry may declare one in its own folder
 * (`apps/contentbu/industries/<industry>/theme.json`, `{"accent": "orange"}`); the PWA reads those files at build time and names no
 * industry itself (K9). An industry with no theme, or a theme with an unknown value, gets the default.
 */
export const ACCENTS = ["green", "orange"] as const;
export type Accent = (typeof ACCENTS)[number];
export const DEFAULT_ACCENT: Accent = "green";

const isAccent = (value: unknown): value is Accent => typeof value === "string" && (ACCENTS as readonly string[]).includes(value);

const THEME_PATH = /^(?:\.\.\/)+industries\/([a-z0-9]+(?:-[a-z0-9]+)*)\/theme\.json$/;

/** `../../../industries/<slug>/theme.json` → slug, with the file's content. A path of another shape is ignored. */
export function themesFromFiles(files: Record<string, unknown>): Record<string, unknown> {
  const themes: Record<string, unknown> = {};
  for (const [path, content] of Object.entries(files)) {
    const slug = THEME_PATH.exec(path)?.[1];
    if (slug) themes[slug] = content;
  }
  return themes;
}

/** The accent of an industry: its theme's `accent` when that is a known accent, else the default. */
export function accentFor(industry: string, themes: Record<string, unknown>): Accent {
  if (!Object.hasOwn(themes, industry)) return DEFAULT_ACCENT;
  const theme = themes[industry];
  const accent = typeof theme === "object" && theme !== null ? (theme as { accent?: unknown }).accent : undefined;
  return isAccent(accent) ? accent : DEFAULT_ACCENT;
}

/** The industries' declared themes, read from their folders when the app is built. */
export const THEMES: Record<string, unknown> = themesFromFiles(
  import.meta.glob("../../../industries/*/theme.json", { eager: true, import: "default" }),
);
