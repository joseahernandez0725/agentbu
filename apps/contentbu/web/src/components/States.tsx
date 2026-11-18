import type { ReactNode } from "react";
import { Link } from "react-router";
import { ApiError, describeError } from "../api/client";
import { useT } from "../i18n";
import { Spine } from "./Bones";

/** Waiting: a calmly pulsing spine beside the text (still when the device prefers less motion). */
export function Loading({ label }: { label?: string }) {
  const t = useT();
  return (
    <p role="status" className="state loading">
      <Spine pulse />
      <span>{label ?? t.states.loading}</span>
    </p>
  );
}
/** Nothing here yet: the bare spine, with no ribs, beside the text. */
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="state empty">
      <Spine />
      <p>{children}</p>
    </div>
  );
}
/** A failure keeps its words and its retry; no bone motif (a broken bone means "a claim with no source" only). */
export function ErrorState({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  const t = useT();
  return (
    <div role="alert" className="state error">
      <p>{describeError(t, error)}</p>
      {error instanceof ApiError && error.status === 401 && <Link to="/settings">{t.states.openSettings}</Link>}
      {onRetry && (
        <button type="button" onClick={onRetry}>
          {t.states.tryAgain}
        </button>
      )}
    </div>
  );
}
