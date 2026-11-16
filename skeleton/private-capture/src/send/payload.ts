/** What is sent: the two editable fields at the moment of the click, and nothing else. Pure. */
import type { SendPayload } from "../ports";
/** The backend's capture limit (`CAPTURE_MAX_CONTENT_CHARS`). A longer Note is refused here with a plain message. */
export const CAPTURE_MAX_CHARS = 20_000;
export const LINK_MAX_CHARS = 2048;
/** The body of the request. `source_title` is empty on purpose: the page has no title field, and nothing hidden is added. */
export function buildPayload(note: string, link: string): SendPayload {
  return { content: note, source_url: link, source_title: "" };
}
/** An empty link is fine. Otherwise: `http` or `https`, a host, no spaces or control characters, no user name or password. */
export function isValidLink(link: string): boolean {
  if (link === "") return true;
  if (link.length > LINK_MAX_CHARS || /[\s\u0000-\u001f\u007f]/.test(link)) return false;
  try {
    const url = new URL(link);
    return (url.protocol === "http:" || url.protocol === "https:") && url.hostname !== "" && url.username === "" && url.password === "";
  } catch {
    return false;
  }
}
export type DraftProblem = "empty-note" | "note-too-long" | "bad-link";
/** What is wrong with the two fields, if anything. Checked before any request is made. */
export function draftProblem(note: string, link: string): DraftProblem | null {
  if (note.trim() === "") return "empty-note";
  if (note.length > CAPTURE_MAX_CHARS) return "note-too-long";
  if (!isValidLink(link)) return "bad-link";
  return null;
}
