/**
 * Honest_Summary_Check: every number in a summary also appears in the original text. Pure.
 *
 * A number is "as written": digit groups joined by `.` or `,` (a separator must be followed by a digit, so a sentence-ending period
 * is not part of the number), the way skeleton-core's number check reads them. A currency sign or a percent sign is not part of the
 * number. Digits are any Unicode decimal digit (Python's `\d` in the server does the same).
 *
 * Where this module is **stricter** than the server's check, on purpose: the server compares digit runs, so `1,200` and `1.200` both
 * are the runs `1` and `200`. A summary has no business rewriting how the owner wrote a number, so here the written form must match:
 * `1.200` is not covered by `1,200`, `05` is not `5`, and `200` is not covered by `1,200`. The cost of being strict is a fallback to
 * the original text, which is always safe. Words ("three") are not numbers and are not checked.
 *
 * The module cannot import the PWA's `numbers.ts`; `digitRuns` is a copy of its `digitRuns` and a test compares the two.
 */
const WRITTEN = /\p{Nd}+(?:[.,]\p{Nd}+)*/gu;
/** Every digit run of a text (`1,200` has `1` and `200`). Same function as the PWA's `numbers.ts`. */
export function digitRuns(text: string): string[] {
  return text.match(/\d+/g) ?? [];
}
/** The numbers of a text as written, in order of first appearance, without repeats. */
export function writtenNumbers(text: string): string[] {
  return [...new Set(text.match(WRITTEN) ?? [])];
}
/** The numbers of `summary` that do not appear as written in `original`. Empty means the summary is honest. */
export function invented(summary: string, original: string): string[] {
  const known = new Set(writtenNumbers(original));
  return writtenNumbers(summary).filter((n) => !known.has(n));
}
export function isHonest(summary: string, original: string): boolean {
  return invented(summary, original).length === 0;
}
