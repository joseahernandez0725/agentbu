import { useState, type FormEvent } from "react";
import { ApiError, describeError } from "../api/client";
import { useBusinesses } from "../BusinessProvider";
import { useT } from "../i18n";

/**
 * Paste a token, ask the server which business it belongs to, and add that business to this device. The token is sent to
 * `GET /me` and then kept for that business only; it is never shown again, and the field is cleared whatever the answer.
 */
export function AddBusinessForm() {
  const t = useT();
  const { add } = useBusinesses();
  const [value, setValue] = useState("");
  const [pending, setPending] = useState(false);
  const [added, setAdded] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const token = value.trim();
    if (token === "") return;
    setPending(true);
    setAdded(null);
    setError(null);
    setValue(""); // cleared before the answer: the token is never kept on screen
    try {
      setAdded((await add(token)).name);
    } catch (failure) {
      setError(failure);
    } finally {
      setPending(false);
    }
  }

  // A token the server does not accept gets the plain sentence of this form; anything else, the usual error text.
  const refused = error instanceof ApiError && [401, 403, 404].includes(error.status);
  return (
    <form onSubmit={onSubmit}>
      <label htmlFor="token">{t.businesses.tokenLabel}</label>
      <input
        id="token"
        type="password"
        autoComplete="off"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder={t.businesses.tokenPlaceholder}
      />
      <div className="row">
        <button type="submit" className="primary" disabled={pending || !value.trim()}>
          {pending ? t.businesses.adding : t.businesses.add}
        </button>
      </div>
      {added !== null && (
        <p className="ok" role="status">
          {t.businesses.added(added)}
        </p>
      )}
      {error !== null && (
        <p className="fail" role="alert">
          {refused ? t.businesses.tokenRefused : describeError(t, error)}
        </p>
      )}
    </form>
  );
}
