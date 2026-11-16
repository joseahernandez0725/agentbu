/** The trimmed original: what the Note is when no summary can be trusted or made. Pure. */
export const NOTE_LIMIT = 1500;
const SENTENCE_END = /[.!?](?=\s|$)|\n/g;
/**
 * The first `limit` characters, cut at the last sentence end (`. ! ?` or a line break) inside the limit, else at the last space,
 * else at the limit. Never empty for a text that has something besides whitespace. A text within the limit is returned trimmed.
 */
export function trimOriginal(text: string, limit: number = NOTE_LIMIT): string {
  const whole = text.trim();
  if (whole.length <= limit) return whole;
  const window = whole.slice(0, limit);
  // One character of look-ahead, so a period followed by a digit ("2.5") is not taken for a sentence end.
  let cut = 0;
  for (const m of whole.slice(0, limit + 1).matchAll(SENTENCE_END)) {
    const end = m.index + (m[0] === "\n" ? 0 : 1);
    if (end <= limit) cut = end;
  }
  if (cut === 0) cut = window.search(/\s\S*$/);
  let out = (cut > 0 ? window.slice(0, cut) : window).trim();
  if (!out) out = window.trim();
  // Never end on half of a surrogate pair.
  if (/[\uD800-\uDBFF]$/.test(out)) out = out.slice(0, -1);
  return out || whole.slice(0, 1);
}
