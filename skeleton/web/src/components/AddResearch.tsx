import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useApi } from "../api/ApiContext";
import type { Idea } from "../api/types";
import { snippet } from "../format";
import { useLocale, useT } from "../i18n";
import { provenanceLine } from "../provenance";
import { eligibleResearch } from "../research";
import { Empty, ErrorState, Loading } from "./States";

/**
 * "Add research" for an idea that has a photo: a list of the owner's research captures (filtered here, checked again by the
 * server), and one tap attaches one. The idea is refreshed from the server, so the card shows what the server holds.
 */
export function AddResearch({ idea, disabled = false }: { idea: Idea; disabled?: boolean }) {
  const api = useApi();
  const t = useT();
  const { locale } = useLocale();
  const queryClient = useQueryClient();
  const panelId = useId();
  const [open, setOpen] = useState(false);
  const captures = useQuery({ queryKey: ["captures"], queryFn: () => api.listCaptures(), enabled: open });

  const attach = useMutation({
    mutationFn: (captureId: string) => api.attachResearch(idea.id, captureId),
    onSuccess: () => setOpen(false),
    // After a refusal the idea may have changed under us (used, or the capture was added already): show what the server holds.
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["ideas"] }),
  });

  const toggle = () => {
    attach.reset();
    setOpen((o) => !o);
  };
  const now = new Date();
  const choices = captures.data ? eligibleResearch(captures.data, idea) : [];

  return (
    <div className="add-research">
      <button
        type="button"
        className="secondary"
        aria-expanded={open}
        aria-controls={panelId}
        disabled={disabled}
        onClick={toggle}
      >
        {open ? t.ideas.researchClose : t.ideas.addResearch}
      </button>
      {open && (
        <div id={panelId} role="group" aria-label={t.ideas.researchTitle}>
          <h4>{t.ideas.researchTitle}</h4>
          <p className="muted">{t.ideas.researchHelp}</p>
          {captures.isPending && <Loading label={t.ideas.researchLoading} />}
          {captures.isError && <ErrorState error={captures.error} onRetry={() => void captures.refetch()} />}
          {captures.isSuccess && choices.length === 0 && <Empty>{t.ideas.researchEmpty}</Empty>}
          {choices.length > 0 && (
            <ul className="list">
              {choices.map((c) => (
                <li key={c.id} className="card">
                  <p className="origin">{provenanceLine([c], now, locale)}</p>
                  <p className="idea-summary">{snippet(c.content, 160)}</p>
                  {c.verified === false && <p className="muted">{t.ideas.researchNoSource}</p>}
                  <button
                    type="button"
                    aria-label={t.ideas.researchAddFor(snippet(c.source_title?.trim() || c.content, 40))}
                    disabled={attach.isPending}
                    onClick={() => attach.mutate(c.id)}
                  >
                    {attach.isPending && attach.variables === c.id ? t.ideas.researchAdding : t.ideas.researchAdd}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {attach.isError && <ErrorState error={attach.error} />}
        </div>
      )}
    </div>
  );
}
