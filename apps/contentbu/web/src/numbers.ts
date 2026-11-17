/** Pure helpers for the numbers and the length of a post written in several languages. */

/** Every digit run of a text (`1,200` has `1` and `200`), the unit the server's number check compares. */
export function digitRuns(text: string): string[] {
  return text.match(/\d+/g) ?? [];
}

/** True when the texts do not all contain the same set of digit runs. Advice for the owner, never a gate. */
export function numbersDiffer(texts: Record<string, string>): boolean {
  const sets = Object.values(texts).map((text) => [...new Set(digitRuns(text))].sort().join("|"));
  return sets.some((s) => s !== sets[0]);
}

/** The Caption the server checks: the texts in order with a blank line between (one text: unchanged). */
export function composeCaption(texts: Record<string, string>): string {
  return Object.values(texts).join("\n\n");
}
