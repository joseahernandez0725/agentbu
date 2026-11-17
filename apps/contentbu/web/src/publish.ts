/**
 * Pure helpers for publishing an approved post (publishing spec, Part A). Nothing here names a network: where to open, whether
 * text can be prefilled and which domains a post link may use all come from the pack's data (`Network`).
 */
import type { ContentPost, Network } from "./api/types";

/**
 * Whether copy, share and open are offered: only for an approved post that passed every deterministic check (property P1).
 * A draft, a posted post, or an approved post whose checks fail gets none of them.
 */
export function publishOffer(post: Pick<ContentPost, "status" | "deterministic_compliant">): boolean {
  return post.status === "approved" && post.deterministic_compliant === true;
}

/** The text a post publishes: the API's `caption`, which is what the length and number checks validated (property P2). */
export function captionOf(post: Pick<ContentPost, "caption">): string {
  return post.caption;
}

export interface OpenTarget {
  href: string;
  /** True when the Caption is inside the link; false when the owner has to paste it. */
  prefilled: boolean;
}

/** The link that opens the place to post. With a `text_param` the Caption is in the link; without one it is not. */
export function openTarget(network: Pick<Network, "open_url" | "text_param">, caption: string): OpenTarget | null {
  if (network.open_url === "") return null;
  if (network.text_param === "") return { href: network.open_url, prefilled: false };
  const join = network.open_url.includes("?") ? "&" : "?";
  return { href: `${network.open_url}${join}${network.text_param}=${encodeURIComponent(caption)}`, prefilled: true };
}

/** A small image used only to ask the browser whether it can share files. */
function probeFile(): File | null {
  try {
    return new File([""], "probe.jpg", { type: "image/jpeg" });
  } catch {
    return null;
  }
}

/**
 * Whether this browser shares files (Web Share API level 2). `navigator.canShare` is the test, not the browser's name.
 * Where it is false the Share button is not drawn at all.
 */
export function canShareFiles(nav: Partial<Pick<Navigator, "canShare" | "share">> | undefined = globalThis.navigator): boolean {
  if (!nav || typeof nav.canShare !== "function" || typeof nav.share !== "function") return false;
  const file = probeFile();
  if (file === null) return false;
  try {
    return nav.canShare({ files: [file] }) === true;
  } catch {
    return false;
  }
}

/** What to hand to `navigator.share`: the photo and the Caption, or the Caption alone for a post without a photo. */
export function shareDataFor(caption: string, photo: File | null): ShareData {
  return photo ? { files: [photo], text: caption } : { text: caption };
}

const MAX_LINK = 2048;
// A plain host name of well-formed labels: no percent sign (a browser would decode it) and no empty label.
const HOST = /^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$/;

/**
 * The twin of the server's `is_allowed_posted_link` (property P4): an `https` link, no credentials, no port but 443, a plain ASCII
 * host, and a host that is a declared domain or a subdomain of one. The same character rule comes first, because a browser reads
 * a backslash as a slash and the server's parser does not.
 */
export function isAllowedPostedLink(value: string, domains: readonly string[]): boolean {
  if (domains.length === 0 || value === "" || value.length > MAX_LINK) return false;
  for (let i = 0; i < value.length; i++) {
    const code = value.charCodeAt(i);
    if (code < 0x21 || code > 0x7e || code === 0x5c) return false;
  }
  // Written with its two slashes and a host straight after them: a browser reads "https:host" and "https:///host" as links, and no
  // server parser does.
  if (!/^https:\/\/[^/?#\\]/i.test(value)) return false;
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return false;
  }
  if (url.protocol !== "https:" || url.username !== "" || url.password !== "" || value.slice(8).split(/[/?#]/, 1)[0].includes("@")) {
    return false;
  }
  if (url.port !== "" && url.port !== "443") return false;
  // The raw text of the host, not the decoded one: "%2e" must not turn into a dot.
  if (value.slice(8).split(/[/?#]/, 1)[0].includes("%")) return false;
  const host = url.hostname;
  if (host === "" || host.endsWith(".") || !HOST.test(host)) return false;
  return domains.some((d) => host === d || host.endsWith(`.${d}`));
}

/** The date a post was marked posted, long form, in the language of the app. */
export function formatPostedDate(iso: string, locale: string): string {
  return new Date(iso).toLocaleDateString(locale === "en" ? "en-US" : locale, { year: "numeric", month: "long", day: "numeric" });
}
