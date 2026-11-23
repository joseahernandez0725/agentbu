/**
 * The Business_Line: one line the owner writes in answer to "What does your business do and buy?". It is the owner's data, not code.
 * It is stored on this device only, passes through the Code_Layer, is at most 200 characters, and is given to the model as an
 * untrusted block. It is never part of a send, a receipt, a rule, a request, a log line or a Firebase call.
 */
import type { StoragePort } from "../ports";
import { cleanFreeText } from "./codeLayer";

export const BUSINESS_LINE_KEY = "pc.tx.businessLine";
export const BUSINESS_LINE_MAX = 200;

/** What would be stored for this text: cut to 200 characters, then cleaned (so a number in it never reaches the model). */
export function normalizeBusinessLine(text: string): string {
  return cleanFreeText(text.slice(0, BUSINESS_LINE_MAX)).slice(0, BUSINESS_LINE_MAX);
}

export function readBusinessLine(storage: StoragePort): string | null {
  const raw = storage.get(BUSINESS_LINE_KEY);
  if (raw === null) return null;
  const line = normalizeBusinessLine(raw);
  return line === "" ? null : line;
}

/** Saves the normalized line (an empty one deletes it) and returns what was saved. */
export function saveBusinessLine(storage: StoragePort, text: string): string | null {
  const line = normalizeBusinessLine(text);
  if (line === "") {
    storage.remove(BUSINESS_LINE_KEY);
    return null;
  }
  storage.set(BUSINESS_LINE_KEY, line);
  return line;
}

export function clearBusinessLine(storage: StoragePort): void {
  storage.remove(BUSINESS_LINE_KEY);
}
