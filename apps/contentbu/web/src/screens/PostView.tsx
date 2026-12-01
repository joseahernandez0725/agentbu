import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useLocation, useParams } from "react-router";
import { useApi } from "../api/ApiContext";
import { photoSrc } from "../api/client";
import { useBusinesses } from "../BusinessProvider";
import type { Capture, Claim, ContentPost, DroppedClaim } from "../api/types";
import { PostedInfo, PublishPanel } from "../components/PublishPanel";
import { Empty, ErrorState, Loading } from "../components/States";
import { describeFailedChecks } from "../failedChecks";
import { formatDate, photoAbout, snippet } from "../format";
import { capitalize, languageName, useLocale, useT, type Locale, type Strings } from "../i18n";
import { composeCaption, numbersDiffer } from "../numbers";
import { publishOffer } from "../publish";
import { boneOf } from "../bones";
import { Bone, BrokenBone } from "../components/Bones";
import { linkText, safeHttpUrl } from "../safeUrl";

/**
 * The capture a claim comes from, when it has no link: its date and what it is about. A photo shows the owner's note
 * (else the photo description) and never the stored text with its internal labels.
 */
function sourceLabel(id: string, captures: Capture[] | undefined, t: Strings, locale: Locale): string {
  const capture = captures?.find((c) => c.id === id);
  if (!capture) return t.post.captureOfNoText(id);
  const date = formatDate(capture.created_at, locale);
  const about = capture.media_type === "photo" ? photoAbout(capture, 60) : snippet(capture.content, 60);
  return about ? t.post.captureOf(date, about) : t.post.captureOfNoText(date);
}

/** The source of one claim: links (http/https only) when the capture has them, else the capture reference. */
export function ClaimSources({
  claim,
  captures,
}: {
  claim: Claim;
  captures: Capture[] | undefined;
}) {
  const t = useT();
  const { locale } = useLocale();
  const src = claim.source;
  const broken = boneOf(claim) === "broken";
  const photo = captures?.find((c) => c.id === claim.source_capture_id && c.media_type === "photo" && c.photo_url);
  const first = safeHttpUrl(src?.source_url);
  const also = (src?.sources ?? [])
    .map((l) => ({ url: safeHttpUrl(l.url), title: l.title }))
    .filter((l): l is { url: URL; title: string } => l.url !== null && l.url.href !== first?.href);
  return (
    <>
      {photo?.photo_url && (
        <img className="photo-thumb" src={photoSrc(photo.photo_url)} alt={t.post.claimPhotoAlt} loading="lazy" />
      )}
      <p className="muted source-line">
        {/* Bones are sources: a whole bone for a claim that stands on one, a broken bone for a capture with no source. */}
        {broken && <BrokenBone />}
        {t.post.sourcePrefix}{" "}
        {first ? (
          <a href={first.href} target="_blank" rel="noopener noreferrer">
            {!broken && <Bone />}
            {linkText(first, src?.source_title)}
          </a>
        ) : (
          <>
            {!broken && <Bone />}
            {sourceLabel(claim.source_capture_id, captures, t, locale)}
          </>
        )}
      </p>
      {also.length > 0 && (
        <p className="muted">
          {t.post.alsoFrom}{" "}
          {also.map((l, i) => (
            <span key={l.url.href}>
              {i > 0 && ", "}
              <a href={l.url.href} target="_blank" rel="noopener noreferrer">
                {linkText(l.url, l.title)}
              </a>
            </span>
          ))}
        </p>
      )}
    </>
  );
}

/** The sentence for a dropped claim, from its stable `code` (the English `reason` is never shown). */
function droppedReason(t: Strings, claim: DroppedClaim): string {
  if (claim.code === "unresolved_source") return t.post.droppedUnresolved;
  if (claim.code === "search_query") return t.post.droppedSearchQuery;
  return t.post.droppedOther;
}
function AddSource({ captureId, onAdded, disabled = false }: { captureId: string; onAdded: () => void; disabled?: boolean }) {
  const api = useApi();
  const t = useT();
  const [url, setUrl] = useState("");
  const add = useMutation({
    mutationFn: () => api.addSource(captureId, url.trim()),
    onSuccess: () => {
      setUrl("");
      onAdded();
    },
  });
  return (
    <div>
      <label htmlFor={`add-source-${captureId}`}>{t.post.addSourceLabel}</label>
      <input
        id={`add-source-${captureId}`}
        type="url"
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        placeholder="https://…"
        disabled={disabled}
      />
      <button type="button" disabled={disabled || add.isPending || !url.trim()} onClick={() => add.mutate()}>
        {add.isPending ? t.post.addingSource : t.post.addSource}
      </button>
      {add.isError && <ErrorState error={add.error} />}
    </div>
  );
}

/** The Caption against the network's limit, with each language's share. Shown for posts in several languages. */
function CaptionLength({ texts, network }: { texts: Record<string, string>; network: string }) {
  const api = useApi();
  const t = useT();
  const networks = useQuery({ queryKey: ["networks"], queryFn: () => api.listNetworks() });
  const limit = networks.data?.find((n) => n.slug === network);
  if (!limit) return null;
  const length = composeCaption(texts).length;
  return (
    <p className={length > limit.max_length ? "fail" : "muted"} id="caption-length">
      {t.post.captionLength(length, limit.max_length, limit.display_name)}{" "}
      {Object.entries(texts)
        .map(([language, text]) => t.post.captionShare(capitalize(languageName(t, language)), text.length))
        .join(", ")}
    </p>
  );
}

function PostBody({ post, dropped }: { post: ContentPost; dropped: DroppedClaim[] }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const captures = useQuery({ queryKey: ["captures"], queryFn: () => api.listCaptures() });
  const t = useT();
  // No token for this business: every write below would be refused by the server, so those actions are disabled (the notice at the
  // top of the app says why) and the publish panel, which only writes, is not offered.
  const { viewOnly } = useBusinesses();
  // The post's own languages, in its order. An older post has only `post_text`.
  const texts = post.texts && Object.keys(post.texts).length > 0 ? post.texts : { en: post.post_text };
  const languages = Object.keys(texts);
  const multi = languages.length > 1;
  // The language being edited (one at a time), with its draft.
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["post", post.id] });
    void queryClient.invalidateQueries({ queryKey: ["captures"] });
    void queryClient.invalidateQueries({ queryKey: ["posts"] });
  };
  const update = (saved: ContentPost) => {
    queryClient.setQueryData(["post", post.id], saved);
    void queryClient.invalidateQueries({ queryKey: ["posts"] });
  };

  const save = useMutation({
    // One language: the same request as always. Several: only the edited language is sent.
    mutationFn: () => api.editPost(post.id, multi && editing ? { [editing]: draft } : draft),
    onSuccess: (saved) => {
      update(saved);
      setEditing(null);
    },
  });
  const startEdit = (language: string) => {
    setDraft(texts[language]);
    setEditing(language);
  };
  const approve = useMutation({ mutationFn: () => api.approvePost(post.id), onSuccess: update });

  return (
    <>
      <p>
        <span className={`badge status-${post.status}`}>{t.post.status[post.status] ?? post.status}</span>{" "}
        <span className="muted">{post.network}</span>
      </p>
      {post.status === "posted" && <PostedInfo post={post} />}

      {post.photo_url && (
        <figure className="post-photo">
          <img src={photoSrc(post.photo_url)} alt={t.post.photoAlt} />
          <figcaption>
            <a href={photoSrc(post.photo_url, true)} download>
              {t.post.downloadPhoto}
            </a>
          </figcaption>
        </figure>
      )}
      {languages.map((language) => {
        const name = languageName(t, language);
        const isEditing = editing === language;
        return (
          <div key={language} className="post-language" lang={language}>
            {multi && <h3 className="language-title">{capitalize(name)}</h3>}
            {isEditing ? (
              <div>
                <label htmlFor={`post-text-${language}`}>
                  {multi ? t.post.languageTextLabel(name) : t.post.textLabel}
                </label>
                <textarea
                  id={`post-text-${language}`}
                  rows={10}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                />
                <div className="row">
                  <button
                    type="button"
                    className="primary"
                    disabled={save.isPending || !draft.trim()}
                    onClick={() => save.mutate()}
                  >
                    {save.isPending ? t.post.saving : multi ? t.post.saveLanguage(name) : t.post.saveEdit}
                  </button>
                  <button type="button" className="secondary" onClick={() => setEditing(null)}>
                    {t.post.cancel}
                  </button>
                </div>
                {save.isError && <ErrorState error={save.error} onRetry={() => save.mutate()} />}
              </div>
            ) : (
              <>
                <blockquote className="post-text">{texts[language]}</blockquote>
                {post.status !== "posted" && editing === null && (
                  <button type="button" className="secondary" disabled={viewOnly} onClick={() => startEdit(language)}>
                    {multi ? t.post.editLanguage(name) : t.post.edit}
                  </button>
                )}
              </>
            )}
          </div>
        );
      })}
      {multi && <CaptionLength texts={texts} network={post.network} />}
      {multi && numbersDiffer(texts) && (
        <p className="notice" role="note">
          {t.post.differentNumbers}
        </p>
      )}
      <h3>{t.post.claimsTitle}</h3>
      {post.claims.length === 0 ? (
        <Empty>{t.post.noClaims}</Empty>
      ) : (
        <ul className="list">
          {post.claims.map((claim) => (
            <li key={claim.id}>
              <p>{claim.text}</p>
              <ClaimSources claim={claim} captures={captures.data} />
              {claim.source?.verified === false && (
                <div className="notice" role="note">
                  <p>{t.post.unverifiedNote}</p>
                  <AddSource captureId={claim.source_capture_id} onAdded={refresh} disabled={viewOnly} />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {dropped.length > 0 && (
        <div className="notice" role="note">
          <h3>{t.post.droppedTitle}</h3>
          <ul className="list">
            {dropped.map((d, i) => (
              <li key={i}>
                <p>{d.text}</p>
                <p className="muted">
                  <BrokenBone />
                  {droppedReason(t, d)}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}

      <h3>{t.post.rulesTitle}</h3>
      <div className="checks">
        {post.deterministic_compliant ? (
          <p className="ok">{t.post.passed}</p>
        ) : (
          <div className="fail" role="alert" id="non-compliance">
            {describeFailedChecks(post.failed_checks ?? [], t).map((message) => (
              <p key={message}>{message}</p>
            ))}
          </div>
        )}
        <h4>{t.post.advisoryTitle}</h4>
        {post.advisory_flags.length === 0 ? (
          <p className="muted">{t.post.noAdvisory}</p>
        ) : (
          <ul className="list">
            {post.advisory_flags.map((f) => (
              <li key={f.id} className="advisory">
                <strong>{f.rule}</strong>: {f.reason}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="row">
        {post.status === "draft" && (
          <button
            type="button"
            className={editing === null ? "primary" : undefined}
            disabled={viewOnly || approve.isPending || !post.deterministic_compliant}
            aria-describedby={post.deterministic_compliant ? undefined : "non-compliance"}
            onClick={() => approve.mutate()}
          >
            {t.post.approve}
          </button>
        )}
      </div>
      {approve.isError && <ErrorState error={approve.error} />}
      {post.status === "approved" &&
        !viewOnly &&
        (publishOffer(post) ? (
          <PublishPanel post={post} onPosted={update} />
        ) : (
          <p className="notice" role="note">
            {t.publish.blocked}
          </p>
        ))}
    </>
  );
}

export function PostView() {
  const api = useApi();
  const t = useT();
  const { postId = "" } = useParams();
  const location = useLocation();
  const dropped = (location.state as { droppedClaims?: DroppedClaim[] } | null)?.droppedClaims ?? [];
  const post = useQuery({ queryKey: ["post", postId], queryFn: () => api.getPost(postId) });

  return (
    <section aria-labelledby="post-title">
      <h2 id="post-title">{t.post.title}</h2>
      {post.isPending && <Loading label={t.post.loading} />}
      {post.isError && <ErrorState error={post.error} onRetry={() => void post.refetch()} />}
      {post.isSuccess && <PostBody key={post.data.updated_at} post={post.data} dropped={dropped} />}
    </section>
  );
}
