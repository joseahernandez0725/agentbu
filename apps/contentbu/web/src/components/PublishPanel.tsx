import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useApi } from "../api/ApiContext";
import type { ContentPost } from "../api/types";
import { useLocale, useT } from "../i18n";
import { canShareFiles, captionOf, formatPostedDate, isAllowedPostedLink, openTarget, shareDataFor } from "../publish";
import { safeHttpUrl } from "../safeUrl";
import { ErrorState } from "./States";

/** "x.com or twitter.com", in the language of the app. */
function domainsText(domains: readonly string[], locale: string): string {
  return new Intl.ListFormat(locale, { style: "long", type: "disjunction" }).format(domains);
}

/** Writes to the clipboard; false when the browser does not allow it (no clipboard, not a secure page, refused). */
async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** The Caption in a read-only box with its text selected, for a browser that does not let the app copy. */
function CaptionBox({ caption }: { caption: string }) {
  const t = useT();
  const ref = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    ref.current?.focus();
    ref.current?.select();
  }, []);
  return (
    <div role="status">
      <p className="notice">{t.publish.copyFailed}</p>
      <label htmlFor="caption-box">{t.publish.captionBoxLabel}</label>
      <textarea id="caption-box" ref={ref} readOnly rows={8} value={caption} />
    </div>
  );
}

/** "Posted on {date}" and, when the owner pasted one, the link to the published post (https only). */
export function PostedInfo({ post }: { post: Pick<ContentPost, "posted_at" | "posted_url" | "updated_at"> }) {
  const t = useT();
  const { locale } = useLocale();
  const link = safeHttpUrl(post.posted_url);
  const date = formatPostedDate(post.posted_at ?? post.updated_at, locale);
  return (
    <p className="posted-info">
      <span className="ok">{t.publish.postedOn(date)}</span>
      {link && link.protocol === "https:" && (
        <>
          {" · "}
          <a href={link.href} target="_blank" rel="noopener noreferrer">
            {t.publish.postedLink}
          </a>
        </>
      )}
    </p>
  );
}

type CopyState = "idle" | "copied" | "pasted" | "failed";

/**
 * What the owner does with an approved post: copy the Caption, share it with the photo, open the network, then mark it posted.
 * Only drawn for an approved post that passed its checks (`publishOffer`); the Share button only where the browser shares files.
 */
export function PublishPanel({ post, onPosted }: { post: ContentPost; onPosted: (saved: ContentPost) => void }) {
  const api = useApi();
  const t = useT();
  const { locale } = useLocale();
  const caption = captionOf(post);
  const networks = useQuery({ queryKey: ["networks"], queryFn: () => api.listNetworks() });
  const network = networks.data?.find((n) => n.slug === post.network);
  const target = network ? openTarget(network, caption) : null;
  const [copy, setCopy] = useState<CopyState>("idle");
  const [shareFailed, setShareFailed] = useState(false);
  const [marking, setMarking] = useState(false);
  const [link, setLink] = useState("");
  const [linkInvalid, setLinkInvalid] = useState(false);

  // The photo is fetched as soon as the panel appears, so that the tap on Share can call `navigator.share` at once: the browser
  // only allows it inside the tap, and waiting for a download first can use that permission up.
  const canShare = canShareFiles();
  const photo = useQuery({
    queryKey: ["photo-file", post.photo_url],
    queryFn: () => api.getPhotoFile(post.photo_url ?? ""),
    enabled: canShare && Boolean(post.photo_url),
    staleTime: Infinity,
    gcTime: 0,
  });

  async function onCopy(kind: "copied" | "pasted") {
    setCopy((await copyText(caption)) ? kind : "failed");
  }

  function onShare() {
    const data = shareDataFor(caption, photo.data ?? null);
    setShareFailed(false);
    try {
      // Called straight from the tap: no `await` before it.
      void navigator.share(data).catch((error: unknown) => {
        if (!(error instanceof DOMException && error.name === "AbortError")) setShareFailed(true);
      });
    } catch {
      setShareFailed(true);
    }
  }

  const markPosted = useMutation({
    mutationFn: (url: string) => api.markPosted(post.id, url || undefined),
    onSuccess: onPosted,
  });

  function onConfirm(e: FormEvent) {
    e.preventDefault();
    const url = link.trim();
    if (url !== "" && network && !isAllowedPostedLink(url, network.post_domains)) {
      setLinkInvalid(true);
      return;
    }
    setLinkInvalid(false);
    markPosted.mutate(url);
  }

  const domains = network ? domainsText(network.post_domains, locale) : "";
  const photoWaiting = canShare && Boolean(post.photo_url) && photo.isPending;
  return (
    <section className="publish" aria-labelledby="publish-title">
      <h3 id="publish-title">{t.publish.title}</h3>
      <p className="muted">{t.publish.intro}</p>
      <div className="row">
        {/* Copy is the main action of an approved post; while the "posted" form is open, its Confirm is. */}
        <button type="button" className={marking ? undefined : "primary"} onClick={() => void onCopy("copied")}>
          {t.publish.copy}
        </button>
        {canShare && !photo.isError && (
          <button type="button" disabled={photoWaiting} onClick={onShare}>
            {photoWaiting ? t.publish.sharePreparing : t.publish.share}
          </button>
        )}
        {target && network && (
          <a
            className="button"
            href={target.href}
            target="_blank"
            rel="noopener noreferrer"
            onClick={target.prefilled ? undefined : () => void onCopy("pasted")}
          >
            {t.publish.open(network.display_name)}
          </a>
        )}
      </div>
      {copy === "copied" && (
        <p className="ok" role="status">
          {t.publish.copied}
        </p>
      )}
      {copy === "pasted" && (
        <p className="ok" role="status">
          {t.publish.openPaste}
        </p>
      )}
      {copy === "failed" && <CaptionBox caption={caption} />}
      {target?.prefilled && <p className="muted">{t.publish.openPrefilled}</p>}
      {canShare && <p className="muted">{t.publish.shareNote}</p>}
      {networks.isError && <ErrorState error={networks.error} onRetry={() => void networks.refetch()} />}
      {canShare && photo.isError && <ErrorState error={photo.error} onRetry={() => void photo.refetch()} />}
      {shareFailed && (
        <p className="fail" role="alert">
          {t.publish.shareFailed}
        </p>
      )}

      {!marking ? (
        <div className="row">
          <button type="button" className="secondary" onClick={() => setMarking(true)}>
            {t.post.markPosted}
          </button>
        </div>
      ) : (
        <form onSubmit={onConfirm} noValidate>
          <label htmlFor="posted-link">{t.publish.linkLabel}</label>
          <input
            id="posted-link"
            type="url"
            inputMode="url"
            autoComplete="off"
            placeholder="https://…"
            value={link}
            aria-describedby="posted-link-help"
            aria-invalid={linkInvalid}
            onChange={(e) => {
              setLink(e.target.value);
              setLinkInvalid(false);
            }}
          />
          <p id="posted-link-help" className={linkInvalid ? "fail" : "muted"} role={linkInvalid ? "alert" : undefined}>
            {domains === "" ? "" : linkInvalid ? t.publish.linkInvalid(domains) : t.publish.linkHelp(domains)}
          </p>
          <div className="row">
            <button type="submit" className="primary" disabled={markPosted.isPending}>
              {markPosted.isPending ? t.publish.savingPosted : t.publish.confirmPosted}
            </button>
            <button type="button" className="secondary" onClick={() => setMarking(false)}>
              {t.post.cancel}
            </button>
          </div>
          {markPosted.isError && <ErrorState error={markPosted.error} />}
        </form>
      )}
    </section>
  );
}
