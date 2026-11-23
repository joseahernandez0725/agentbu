/**
 * Reads the device model's answer: exactly one of `personal`, `business`, `mixed` or `unsure`, in lower case, either the bare word
 * or that word as a JSON string (Chrome's constrained output may come quoted). Anything else (a JSON object, extra words, another
 * case, a number, nothing) is a model failure. A failure carries no label and is never read as `business`.
 */
import { ModelFailure } from "../filter/classify";
import { VERDICTS } from "./prompt";
import type { Label } from "./types";

export { ModelFailure };

export function parseTxVerdict(answer: unknown): Label {
  if (typeof answer !== "string") throw new ModelFailure("The model returned no text.");
  let word = answer.trim();
  if (word.startsWith('"')) {
    try {
      const parsed: unknown = JSON.parse(word);
      if (typeof parsed === "string") word = parsed;
    } catch {
      /* falls through to the strict check */
    }
  }
  if ((VERDICTS as readonly string[]).includes(word)) return word as Label;
  throw new ModelFailure("The model's answer was not one of the four expected words.");
}
