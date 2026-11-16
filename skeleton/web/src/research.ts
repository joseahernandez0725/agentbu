import type { Capture, Idea } from "./api/types";
import { isSearchEngine } from "./searchEngines";

/** How many captures the "Add research" list shows, newest first. */
export const RESEARCH_LIST_MAX = 20;

/** When a capture happened: `captured_at` (what the owner did) before `created_at` (when it was stored). */
export function capturedTime(c: Capture): number {
  return new Date(c.captured_at ?? c.created_at).getTime();
}

/**
 * Research is a capture that is not a photo and not a search query (a topic, never a source). Mirrors the server's rule in
 * `services/research.py`, which has the last word. Every stored capture is business relevant, so that is not checked here.
 */
export function isResearch(c: Capture): boolean {
  if ((c.media_type ?? "") !== "") return false;
  return !(c.source_type === "extension" && isSearchEngine(c.origin_app));
}

/** The photo of an idea: the earliest photo capture, the one a post made from the idea will show. */
export function ideaPhoto(idea: Idea): Capture | undefined {
  const photos = idea.captures.filter((c) => c.media_type === "photo" && c.photo_url);
  return [...photos].sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime() || a.id.localeCompare(b.id))[0];
}

/** The captures of an idea that are not its photo: the research added to it. */
export function ideaResearch(idea: Idea, photo: Capture | undefined): Capture[] {
  return idea.captures.filter((c) => c.id !== photo?.id);
}

/** The captures to offer for an idea: research the idea does not have yet, newest first, at most `max`. */
export function eligibleResearch(captures: Capture[], idea: Idea, max: number = RESEARCH_LIST_MAX): Capture[] {
  const attached = new Set(idea.captures.map((c) => c.id));
  return captures
    .filter((c) => isResearch(c) && !attached.has(c.id))
    .sort((a, b) => capturedTime(b) - capturedTime(a) || b.id.localeCompare(a.id))
    .slice(0, max);
}
