/** Returns a URL only for http: and https:, so a source link can never be a script or file link. */
export function safeHttpUrl(raw: string | null | undefined): URL | null {
  if (!raw) return null;
  try {
    const url = new URL(raw);
    return url.protocol === "http:" || url.protocol === "https:" ? url : null;
  } catch {
    return null;
  }
}

/** Link text: the source title, else the host name. */
export function linkText(url: URL, title: string | undefined): string {
  return title?.trim() || url.hostname;
}
