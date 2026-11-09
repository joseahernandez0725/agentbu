import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useApi } from "../api/ApiContext";
import type { Idea, Network } from "../api/types";
import { Empty, ErrorState, Loading } from "../components/States";
import { formatDate, snippet } from "../format";

/** Source origin line: which capture(s) the idea came from. */
export function ideaOrigin(idea: Idea): string {
  if (idea.captures.length === 0) return "From what you captured";
  const [first] = idea.captures;
  const extra = idea.captures.length - 1;
  const more = extra > 0 ? ` (+${extra} more)` : "";
  return `From what you captured on ${formatDate(first.created_at)} about “${snippet(first.content)}”${more}`;
}

function IdeaCard({ idea, networks }: { idea: Idea; networks: Network[] | undefined }) {
  const api = useApi();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [chosen, setChosen] = useState<string | undefined>();
  // The first network of the style pack until the owner picks another.
  const network = chosen ?? networks?.[0]?.slug;

  const reject = useMutation({
    mutationFn: () => api.rejectIdea(idea.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["ideas"] }),
  });

  const generate = useMutation({
    mutationFn: () => api.generatePost(idea.id, network ?? ""),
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
      <p className="origin">{ideaOrigin(idea)}</p>
      <div className="row">
        <label>
          <span className="visually-hidden">Network for “{snippet(idea.title, 30)}”</span>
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
        <button type="button" disabled={busy || !network} onClick={() => generate.mutate()}>
          {generate.isPending ? "Generating…" : "Generate post"}
        </button>
        <button type="button" className="secondary" disabled={busy} onClick={() => reject.mutate()}>
          Reject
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
  const ideas = useQuery({ queryKey: ["ideas", "new"], queryFn: () => api.listIdeas("new") });
  // Networks come from the business's style pack; one request shared by every card.
  const networks = useQuery({ queryKey: ["networks"], queryFn: () => api.listNetworks() });

  return (
    <section aria-labelledby="board-title">
      <h2 id="board-title">Idea board</h2>
      {ideas.isPending && <Loading label="Loading ideas…" />}
      {ideas.isError && <ErrorState error={ideas.error} onRetry={() => void ideas.refetch()} />}
      {networks.isPending && <Loading label="Loading networks…" />}
      {networks.isError && (
        <ErrorState error={networks.error} onRetry={() => void networks.refetch()} />
      )}
      {ideas.isSuccess && ideas.data.length === 0 && (
        <Empty>
          No ideas yet. <Link to="/">Submit a capture</Link> to get started.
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
