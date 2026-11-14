/** Search engines whose captures are queries (topics), not pages. Mirrors `SEARCH_ENGINES` in backend origin.py. */
export const SEARCH_ENGINES: ReadonlySet<string> = new Set(["google"]);

export function isSearchEngine(app: string | undefined): boolean {
  return SEARCH_ENGINES.has((app ?? "").trim().toLowerCase());
}
