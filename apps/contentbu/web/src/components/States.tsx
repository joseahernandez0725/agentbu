import type { ReactNode } from "react";
import { Link } from "react-router";
import { ApiError, describeError } from "../api/client";
import { useT } from "../i18n";
export function Loading({ label }: { label?: string }) {
  const t = useT();
  return (
    <p role="status" className="state">
      {label ?? t.states.loading}
    </p>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <p className="state">{children}</p>;
}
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
