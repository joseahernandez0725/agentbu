import { useState, type FormEvent } from "react";
import { getToken, maskToken, setToken } from "../auth";

/** One field: the access token of this business. Stored in this browser only. */
export function Settings() {
  const [saved, setSaved] = useState(getToken());
  const [value, setValue] = useState("");

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setToken(value);
    setSaved(getToken());
    setValue("");
  }

  return (
    <section aria-labelledby="settings-title">
      <h2 id="settings-title">Settings</h2>
      <form onSubmit={onSubmit}>
        <label htmlFor="token">Access token</label>
        <input
          id="token"
          type="password"
          autoComplete="off"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Paste the token you were given"
        />
        <button type="submit" disabled={!value.trim()}>
          Save token
        </button>
      </form>
      <p className="muted" role="status">
        {saved ? `Token saved on this device: ${maskToken(saved)}` : "No token saved yet."}
      </p>
      {saved && (
        <button
          type="button"
          className="secondary"
          onClick={() => {
            setToken("");
            setSaved("");
          }}
        >
          Remove token
        </button>
      )}
    </section>
  );
}
