import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useLocation, useParams } from "react-router";
import { useApi } from "../api/ApiContext";
import { photoSrc } from "../api/client";
import type { Capture, Claim, ContentPost, DroppedClaim } from "../api/types";
import { Empty, ErrorState, Loading } from "../components/States";
import { describeFailedChecks } from "../failedChecks";
import { formatDate, snippet } from "../format";
import { languageName, useT } from "../i18n";
import { composeCaption, numbersDiffer } from "../numbers";
import { linkText, safeHttpUrl } from "../safeUrl";

function sourceLabel(id: string, captures: Capture[] | undefined): string {
  const capture = captures?.find((c) => c.id === id);
  return capture
    ? `Capture of ${formatDate(capture.created_at)}: “${snippet(capture.content, 60)}”`
    : `Capture ${id}`;
}

export const UNVERIFIED_NOTE =
  "From a capture with no source: its figures can't be published until you add one.";

/** The source of one claim: links (http/https only) when the capture has them, else the capture reference. */
export function ClaimSources({
  claim,
  captures,
}: {
  claim: Claim;
  captures: Capture[] | undefined;
}) {
  const t = useT();
  const src = claim.source;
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
      <p className="muted">
        Source:{" "}
        {first ? (
          <a href={first.href} target="_blank" rel="noopener noreferrer">
            {linkText(first, src?.source_title)}
          </a>
        ) : (
          sourceLabel(claim.source_capture_id, captures)
        )}
      </p>
      {also.length > 0 && (
        <p className="muted">
          Also from:{" "}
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

function AddSource({ captureId, onAdded }: { captureId: string; onAdded: () => void }) {
  const api = useApi();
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
      <label htmlFor={`add-source-${captureId}`}>Add a source link</label>
      <input
        id={`add-source-${captureId}`}
        type="url"
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        placeholder="https://…"
      />
      <button type="button" disabled={add.isPending || !url.trim()} onClick={() => add.mutate()}>
        {add.isPending ? "Adding…" : "Add a source"}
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
        .map(([language, text]) => t.post.captionShare(languageName(t, language), text.length))
        .join(", ")}
    </p>
  );
}

function PostBody({ post, dropped }: { post: ContentPost; dropped: DroppedClaim[] }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const captures = useQuery({ queryKey: ["captures"], queryFn: () => api.listCaptures() });
  const t = useT();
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
  const markPosted = useMutation({ mutationFn: () => api.markPosted(post.id), onSuccess: update });

  return (
    <>
      <p>
        <span className={`badge status-${post.status}`}>{post.status}</span>{" "}
        <span className="muted">{post.network}</span>
      </p>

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
            {multi && <h3 className="language-title">{name}</h3>}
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
                    disabled={save.isPending || !draft.trim()}
                    onClick={() => save.mutate()}
                  >
                    {save.isPending ? "Saving…" : multi ? t.post.saveLanguage(name) : "Save edit"}
                  </button>
                  <button type="button" className="secondary" onClick={() => setEditing(null)}>
                    Cancel
                  </button>
                </div>
                {save.isError && <ErrorState error={save.error} onRetry={() => save.mutate()} />}
              </div>
            ) : (
              <>
                <blockquote className="post-text">{texts[language]}</blockquote>
                {post.status !== "posted" && editing === null && (
                  <button type="button" className="secondary" onClick={() => startEdit(language)}>
                    {multi ? t.post.editLanguage(name) : "Edit"}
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
      <h3>Claims and sources</h3>
      {post.claims.length === 0 ? (
        <Empty>No claims in this post.</Empty>
      ) : (
        <ul className="list">
          {post.claims.map((claim) => (
            <li key={claim.id}>
              <p>{claim.text}</p>
              <ClaimSources claim={claim} captures={captures.data} />
              {claim.source?.verified === false && (
                <div className="notice" role="note">
                  <p>{UNVERIFIED_NOTE}</p>
                  <AddSource captureId={claim.source_capture_id} onAdded={refresh} />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {dropped.length > 0 && (
        <div className="notice" role="note">
          <h3>Dropped claims</h3>
          <ul className="list">
            {dropped.map((d, i) => (
              <li key={i}>
                <p>{d.text}</p>
                <p className="muted">{d.reason}</p>
              </li>
            ))}
          </ul>
        </div>
      )}

      <h3>Rule checks</h3>
      <div className="checks">
        {post.deterministic_compliant ? (
          <p className="ok">Passed all deterministic checks.</p>
        ) : (
          <div className="fail" role="alert" id="non-compliance">
            {describeFailedChecks(post.failed_checks ?? [], t).map((message) => (
              <p key={message}>{message}</p>
            ))}
          </div>
        )}
        <h4>Advisory flags</h4>
        {post.advisory_flags.length === 0 ? (
          <p className="muted">No advisory flags.</p>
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
            disabled={approve.isPending || !post.deterministic_compliant}
            aria-describedby={post.deterministic_compliant ? undefined : "non-compliance"}
            onClick={() => approve.mutate()}
          >
            Approve
          </button>
        )}
        {post.status === "approved" && (
          <button type="button" disabled={markPosted.isPending} onClick={() => markPosted.mutate()}>
            Mark as posted
          </button>
        )}
      </div>
      {approve.isError && <ErrorState error={approve.error} />}
      {markPosted.isError && (
        <ErrorState error={markPosted.error} onRetry={() => markPosted.mutate()} />
      )}
    </>
  );
}

export function PostView() {
  const api = useApi();
  const { postId = "" } = useParams();
  const location = useLocation();
  const dropped = (location.state as { droppedClaims?: DroppedClaim[] } | null)?.droppedClaims ?? [];
  const post = useQuery({ queryKey: ["post", postId], queryFn: () => api.getPost(postId) });

  return (
    <section aria-labelledby="post-title">
      <h2 id="post-title">Post</h2>
      {post.isPending && <Loading label="Loading post…" />}
      {post.isError && <ErrorState error={post.error} onRetry={() => void post.refetch()} />}
      {post.isSuccess && <PostBody key={post.data.updated_at} post={post.data} dropped={dropped} />}
    </section>
  );
}
