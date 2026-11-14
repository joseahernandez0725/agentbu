import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useLocation, useParams } from "react-router";
import { useApi } from "../api/ApiContext";
import type { Capture, Claim, ContentPost, DroppedClaim } from "../api/types";
import { Empty, ErrorState, Loading } from "../components/States";
import { describeFailedChecks } from "../failedChecks";
import { formatDate, snippet } from "../format";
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
  const src = claim.source;
  const first = safeHttpUrl(src?.source_url);
  const also = (src?.sources ?? [])
    .map((l) => ({ url: safeHttpUrl(l.url), title: l.title }))
    .filter((l): l is { url: URL; title: string } => l.url !== null && l.url.href !== first?.href);
  return (
    <>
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

function PostBody({ post, dropped }: { post: ContentPost; dropped: DroppedClaim[] }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const captures = useQuery({ queryKey: ["captures"], queryFn: () => api.listCaptures() });
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(post.post_text);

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
    mutationFn: () => api.editPost(post.id, draft),
    onSuccess: (saved) => {
      update(saved);
      setEditing(false);
    },
  });
  const approve = useMutation({ mutationFn: () => api.approvePost(post.id), onSuccess: update });
  const markPosted = useMutation({ mutationFn: () => api.markPosted(post.id), onSuccess: update });

  return (
    <>
      <p>
        <span className={`badge status-${post.status}`}>{post.status}</span>{" "}
        <span className="muted">{post.network}</span>
      </p>

      {editing ? (
        <div>
          <label htmlFor="post-text">Post text</label>
          <textarea
            id="post-text"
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
              {save.isPending ? "Saving…" : "Save edit"}
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setEditing(false);
                setDraft(post.post_text);
              }}
            >
              Cancel
            </button>
          </div>
          {save.isError && <ErrorState error={save.error} onRetry={() => save.mutate()} />}
        </div>
      ) : (
        <blockquote className="post-text">{post.post_text}</blockquote>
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
            {describeFailedChecks(post.failed_checks ?? []).map((message) => (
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
        {!editing && post.status !== "posted" && (
          <button type="button" className="secondary" onClick={() => setEditing(true)}>
            Edit
          </button>
        )}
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
