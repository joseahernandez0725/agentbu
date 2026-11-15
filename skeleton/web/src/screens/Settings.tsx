import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useApi } from "../api/ApiContext";
import { APP_SETUP_KEY, useAppSetup } from "../AppSetup";
import { getToken, maskToken, setToken } from "../auth";
import { initialLanguages, LanguageChoice } from "../components/LanguageChoice";
import { ErrorState } from "../components/States";
import { useT } from "../i18n";

/**
 * The languages new posts are written in, saved as the business default through the profile.
 * Only shown for an industry that supports more than one language.
 */
function DefaultLanguages() {
  const api = useApi();
  const t = useT();
  const queryClient = useQueryClient();
  const { languages, default_languages: defaults } = useAppSetup();
  const [value, setValue] = useState<string[]>(() => initialLanguages(languages, defaults));
  const save = useMutation({
    // The profile is replaced as a whole, so read it first and change only the default languages.
    mutationFn: async () => {
      const profile = await api.getProfile();
      return api.updateProfile({ ...profile, default_languages: value });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: APP_SETUP_KEY }),
  });
  return (
    <section aria-labelledby="languages-title">
      <h3 id="languages-title">{t.settings.languagesTitle}</h3>
      <p className="muted">{t.settings.languagesHelp}</p>
      <div className="row">
        <LanguageChoice
          languages={languages}
          value={value}
          onChange={(codes) => {
            setValue(codes);
            save.reset();
          }}
          disabled={save.isPending}
          label={t.settings.languagesSelect}
        />
        <button type="button" disabled={save.isPending} onClick={() => save.mutate()}>
          {save.isPending ? t.settings.savingLanguages : t.settings.saveLanguages}
        </button>
      </div>
      {save.isSuccess && (
        <p className="muted" role="status">
          {t.settings.languagesSaved}
        </p>
      )}
      {save.isError && <ErrorState error={save.error} onRetry={() => save.mutate()} />}
    </section>
  );
}

/** The access token of this business (stored in this browser only) and, for several languages, the default. */
export function Settings() {
  const { languages } = useAppSetup();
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
      {languages.length > 1 && <DefaultLanguages />}
    </section>
  );
}
