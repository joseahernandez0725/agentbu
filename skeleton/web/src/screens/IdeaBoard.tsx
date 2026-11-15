import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useApi } from "../api/ApiContext";
import { photoSrc } from "../api/client";
import type { Idea, Network } from "../api/types";
import { useAppSetup } from "../AppSetup";
import { initialLanguages, LanguageChoice } from "../components/LanguageChoice";
import { Empty, ErrorState, Loading } from "../components/States";
import { useLocale, useT } from "../i18n";
import { snippet } from "../format";
import { provenanceLine } from "../provenance";

function IdeaCard({ idea, networks }: { idea: Idea; networks: Network[] | undefined }) {
  const api = useApi();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const t = useT();
  const { locale } = useLocale();
  const { languages, default_languages: defaults } = useAppSetup();
  const [chosen, setChosen] = useState<string | undefined>();
  // Only an industry with several languages asks; the choice starts at the business's default.
  const [postLanguages, setPostLanguages] = useState<string[]>(() => initialLanguages(languages, defaults));
  const photo = idea.captures.find((c) => c.media_type === "photo" && c.photo_url);
  // The first network of the style pack until the owner picks another.
  const network = chosen ?? networks?.[0]?.slug;

  const reject = useMutation({
    mutationFn: () => api.rejectIdea(idea.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["ideas"] }),
  });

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

  const busy = reject.isPending || generate.isPending;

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
      <p className="origin">{provenanceLine(idea.captures, new Date(), locale)}</p>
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
        <button type="button" disabled={busy || !network} onClick={() => generate.mutate()}>
          {generate.isPending ? t.ideas.generating : t.ideas.generate}
        </button>
        <button type="button" className="secondary" disabled={busy} onClick={() => reject.mutate()}>
          {t.ideas.reject}
        </button>
      </div>
      {generate.isError && (
        <ErrorState error={generate.error} onRetry={() => generate.mutate()} />
      )}
      {reject.isError && <ErrorState error={reject.error} onRetry={() => reject.mutate()} />}
    </li>
  );
}

export function IdeaBoard() {
  const api = useApi();
  const t = useT();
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
          {t.ideas.emptyBefore}
          <Link to="/">{t.ideas.emptyLink}</Link>
          {t.ideas.emptyAfter}
        </Empty>
      )}
      {ideas.isSuccess && ideas.data.length > 0 && (
        <ul className="list">
          {ideas.data.map((idea) => (
            <IdeaCard key={idea.id} idea={idea} networks={networks.data} />
          ))}
        </ul>
      )}
    </section>
  );
}
