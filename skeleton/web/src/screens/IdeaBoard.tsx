import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useApi } from "../api/ApiContext";
import type { Idea } from "../api/types";
import { Empty, ErrorState, Loading } from "../components/States";
import { NETWORKS } from "../config";
import { formatDate, snippet } from "../format";

/** Source origin line: which capture(s) the idea came from. */
export function ideaOrigin(idea: Idea): string {
  if (idea.captures.length === 0) return "From what you captured";
  const [first] = idea.captures;
  const extra = idea.captures.length - 1;
  const more = extra > 0 ? ` (+${extra} more)` : "";
  return `From what you captured on ${formatDate(first.created_at)} about “${snippet(first.content)}”${more}`;
}

function IdeaCard({ idea }: { idea: Idea }) {
  const api = useApi();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [network, setNetwork] = useState(NETWORKS[0].slug);

  const reject = useMutation({
    mutationFn: () => api.rejectIdea(idea.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["ideas"] }),
  });

  const generate = useMutation({
    mutationFn: () => api.generatePost(idea.id, network),
    onSuccess: (post) => {
      void queryClient.invalidateQueries({ queryKey: ["ideas"] });
      navigate(`/posts/${post.id}`, { state: { droppedClaims: post.dropped_claims } });
    },
  });

  const busy = reject.isPending || generate.isPending;

  return (
    <li className="card">
      <p className="origin">{ideaOrigin(idea)}</p>
      <p>{idea.concept}</p>
      <div className="row">
        <label>
          <span className="visually-hidden">Network for “{snippet(idea.concept, 30)}”</span>
          <select value={network} onChange={(e) => setNetwork(e.target.value)} disabled={busy}>
            {NETWORKS.map((n) => (
              <option key={n.slug} value={n.slug}>
                {n.label}
              </option>
            ))}
          </select>
        </label>
        <button type="button" disabled={busy} onClick={() => generate.mutate()}>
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

  return (
    <section aria-labelledby="board-title">
      <h2 id="board-title">Idea board</h2>
      {ideas.isPending && <Loading label="Loading ideas…" />}
      {ideas.isError && <ErrorState error={ideas.error} onRetry={() => void ideas.refetch()} />}
      {ideas.isSuccess && ideas.data.length === 0 && (
        <Empty>
          No ideas yet. <Link to="/">Submit a capture</Link> to get started.
        </Empty>
      )}
      {ideas.isSuccess && ideas.data.length > 0 && (
        <ul className="list">
          {ideas.data.map((idea) => (
            <IdeaCard key={idea.id} idea={idea} />
          ))}
        </ul>
      )}
    </section>
  );
}
