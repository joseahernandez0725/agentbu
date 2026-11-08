/** "Tuesday, Nov 3" style date for human-readable origins. */
export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", {
    weekday: "long",
    month: "short",
    day: "numeric",
  });
}

export function snippet(text: string, max = 80): string {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length > max ? `${flat.slice(0, max - 1)}…` : flat;
}

/** The "N item(s) discarded as personal" message. */
export function discardedMessage(count: number): string {
  return `${count} item(s) discarded as personal`;
}
