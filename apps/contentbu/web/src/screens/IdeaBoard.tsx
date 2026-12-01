import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useApi } from "../api/ApiContext";
import { photoSrc } from "../api/client";
import type { ContentPost, Idea, Network } from "../api/types";
import { useAppSetup } from "../AppSetup";
import { useBusinesses } from "../BusinessProvider";
import { AddResearch } from "../components/AddResearch";
import { initialLanguages, LanguageChoice } from "../components/LanguageChoice";
import { PostedInfo } from "../components/PublishPanel";
import { Empty, ErrorState, Loading } from "../components/States";
import { useLocale, useT } from "../i18n";
import { snippet } from "../format";
import { provenanceLine } from "../provenance";
import { ideaPhoto, ideaResearch } from "../research";

const VIEW_ONLY_NOTE_ID = "view-only-actions";

function IdeaCard({ idea, networks }: { idea: Idea; networks: Network[] | undefined }) {
  const api = useApi();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const t = useT();
  const { locale } = useLocale();
  const { languages, default_languages: defaults } = useAppSetup();
  // No token for this business: the server would refuse these actions, so they are shown disabled (the board says why).
  const { viewOnly } = useBusinesses();
  const [chosen, setChosen] = useState<string | undefined>();
  // Only an industry with several languages asks; the choice starts at the business's default.
  const [postLanguages, setPostLanguages] = useState<string[]>(() => initialLanguages(languages, defaults));
  const photo = ideaPhoto(idea);
  // What the owner added next to the photo (research); an idea with no photo shows its provenance line as before.
  const research = photo ? ideaResearch(idea, photo) : [];
  // The first network of the style pack until the owner picks another.
  const network = chosen ?? networks?.[0]?.slug;

  // "Bury" asks first, inside the card; Keep is the safe default (it takes the focus, and Escape keeps too).
  const bury = useMutation({
    mutationFn: () => api.rejectIdea(idea.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["ideas"] }),
  });
  const [asking, setAsking] = useState(false);
  const keepRef = useRef<HTMLButtonElement>(null);
  const buryRef = useRef<HTMLButtonElement>(null);
  const backToBury = useRef(false);
  useEffect(() => {
    if (asking) keepRef.current?.focus();
    else if (backToBury.current) {
      backToBury.current = false;
      buryRef.current?.focus();
    }
  }, [asking]);
  const keep = () => {
    backToBury.current = true;
    setAsking(false);
  };

  const generate = useMutation({
    // An industry with one language sends exactly the request it always did.
    mutationFn: () =>
      languages.length > 1
        ? api.generatePost(idea.id, network ?? "", postLanguages)
        : api.generatePost(idea.id, network ?? ""),
    onSuccess: (post) => {
      void queryClient.invalidateQueries({ queryKey: ["ideas"] });
      navigate(`/posts/${post.id}`, { state: { droppedClaims: post.dropped_claims } });
    },
  });

  const busy = bury.isPending || generate.isPending;

  return (
    <li className="card">
      <h3 className="idea-title">{idea.title}</h3>
      {idea.summary && <p className="idea-summary">{idea.summary}</p>}
      {photo?.photo_url && (
        <img
          className="photo-thumb"
          src={photoSrc(photo.photo_url)}
          alt={t.ideas.thumbnailFor(snippet(idea.title, 40))}
          loading="lazy"
        />
      )}
      {photo && research.length > 0 ? (
        <>
          <p className="origin">{provenanceLine([photo], new Date(), locale)}</p>
          <p className="origin">{t.ideas.researchAdded}</p>
          <ul className="research-added">
            {research.map((c) => (
              <li key={c.id} className="origin">
                {provenanceLine([c], new Date(), locale)}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="origin">{provenanceLine(idea.captures, new Date(), locale)}</p>
      )}
      {photo && <AddResearch idea={idea} disabled={busy || viewOnly} />}
      {asking ? (
        <div
          className="bury-ask"
          role="group"
          aria-labelledby={`bury-question-${idea.id}`}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              e.preventDefault();
              keep();
            }
          }}
        >
          <p id={`bury-question-${idea.id}`}>{t.ideas.buryQuestion}</p>
          <button type="button" ref={keepRef} disabled={bury.isPending} onClick={keep}>
            {t.ideas.keep}
          </button>
          <button type="button" disabled={bury.isPending} onClick={() => bury.mutate()}>
            {t.ideas.bury}
          </button>
        </div>
      ) : (
        <div className="row">
          <label>
            <span className="visually-hidden">{t.ideas.networkFor(snippet(idea.title, 30))}</span>
            <select
              value={network ?? ""}
              onChange={(e) => setChosen(e.target.value)}
              disabled={busy || !networks}
            >
              {(networks ?? []).map((n) => (
                <option key={n.slug} value={n.slug}>
                  {n.display_name}
                </option>
              ))}
            </select>
          </label>
          {languages.length > 1 && (
            <LanguageChoice
              languages={languages}
              value={postLanguages}
              onChange={setPostLanguages}
              disabled={busy}
              label={t.ideas.postLanguages}
            />
          )}
          <button
            type="button"
            className="primary"
            disabled={busy || !network || viewOnly}
            aria-describedby={viewOnly ? VIEW_ONLY_NOTE_ID : undefined}
            onClick={() => generate.mutate()}
          >
            {generate.isPending ? t.ideas.generating : t.ideas.generate}
          </button>
          <button
            type="button"
            className="secondary"
            ref={buryRef}
            disabled={busy || viewOnly}
            aria-describedby={viewOnly ? VIEW_ONLY_NOTE_ID : undefined}
            onClick={() => setAsking(true)}
          >
            {t.ideas.bury}
          </button>
        </div>
      )}
      {generate.isError && (
        <ErrorState error={generate.error} onRetry={() => generate.mutate()} />
      )}
      {bury.isError && <ErrorState error={bury.error} onRetry={() => bury.mutate()} />}
    </li>
  );
}

/**
 * The latest posts of one status (at most 10, newest first): network, the start of the Caption and the link. "posted" (the default)
 * also shows its date and link; "draft" is how a generated post is reached once its idea has left the board.
 */
function PostedList({ networks, status = "posted" }: { networks: Network[] | undefined; status?: "posted" | "draft" }) {
  const api = useApi();
  const t = useT();
  const isDraft = status === "draft";
  const posted = useQuery({ queryKey: ["posts", status], queryFn: () => api.listPosts(status) });
  if (posted.isPending) return <Loading label={isDraft ? t.publish.loadingDrafts : t.publish.loadingPosted} />;
  if (posted.isError) return <ErrorState error={posted.error} onRetry={() => void posted.refetch()} />;
  const latest = [...posted.data]
    .sort((a: ContentPost, b: ContentPost) => (b.posted_at ?? b.updated_at).localeCompare(a.posted_at ?? a.updated_at))
    .slice(0, 10);
  if (latest.length === 0) return null;
  return (
    <section aria-labelledby={`${status}-title`}>
      <h3 id={`${status}-title`}>{isDraft ? t.publish.draftsTitle : t.publish.boardTitle}</h3>
      <ul className="list">
        {latest.map((post) => (
          <li key={post.id} className="card">
            <p>
              <span className="badge status-posted">{networks?.find((n) => n.slug === post.network)?.display_name ?? post.network}</span>
            </p>
            <p className="idea-summary">{snippet(post.caption, 100)}</p>
            {!isDraft && <PostedInfo post={post} />}
            <Link to={`/posts/${post.id}`}>{t.publish.openPost}</Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function IdeaBoard() {
  const api = useApi();
  const t = useT();
  const { viewOnly } = useBusinesses();
  const ideas = useQuery({ queryKey: ["ideas", "new"], queryFn: () => api.listIdeas("new") });
  // Networks come from the business's style pack; one request shared by every card.
  const networks = useQuery({ queryKey: ["networks"], queryFn: () => api.listNetworks() });

  return (
    <section aria-labelledby="board-title">
      <h2 id="board-title">{t.ideas.title}</h2>
      {ideas.isPending && <Loading label={t.ideas.loadingIdeas} />}
      {ideas.isError && <ErrorState error={ideas.error} onRetry={() => void ideas.refetch()} />}
      {networks.isPending && <Loading label={t.ideas.loadingNetworks} />}
      {networks.isError && (
        <ErrorState error={networks.error} onRetry={() => void networks.refetch()} />
      )}
      {ideas.isSuccess && ideas.data.length === 0 && (
        <Empty>
          {viewOnly ? (
            t.ideas.emptyViewOnly
          ) : (
            <>
              {t.ideas.emptyBefore}
              <Link to="/">{t.ideas.emptyLink}</Link>
              {t.ideas.emptyAfter}
            </>
          )}
        </Empty>
      )}
      {ideas.isSuccess && ideas.data.length > 0 && viewOnly && (
        <p id={VIEW_ONLY_NOTE_ID} className="origin">
          {t.ideas.viewOnlyActions}
        </p>
      )}
      {ideas.isSuccess && ideas.data.length > 0 && (
        <ul className="list">
          {ideas.data.map((idea) => (
            <IdeaCard key={idea.id} idea={idea} networks={networks.data} />
          ))}
        </ul>
      )}
      <PostedList networks={networks.data} status="draft" />
      <PostedList networks={networks.data} />
    </section>
  );
}
