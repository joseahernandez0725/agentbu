import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useApi } from "../api/ApiContext";
import { APP_SETUP_KEY, useAppSetup } from "../AppSetup";
import { useBusinesses } from "../BusinessProvider";
import { AddBusinessForm } from "../components/AddBusinessForm";
import { initialLanguages, LanguageChoice } from "../components/LanguageChoice";
import { ErrorState } from "../components/States";
import { isLocale, LOCALE_NAMES, LOCALES, useLocale, useT } from "../i18n";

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

/** The language of the app, kept on this device. It does not change the languages of the posts. */
function AppLanguage() {
  const t = useT();
  const { locale, setLocale } = useLocale();
  return (
    <section aria-labelledby="app-language-title">
      <h3 id="app-language-title">{t.settings.appLanguageTitle}</h3>
      <p className="muted">{t.settings.appLanguageHelp}</p>
      <select
        aria-label={t.settings.appLanguageLabel}
        value={locale}
        onChange={(e) => {
          if (isLocale(e.target.value)) setLocale(e.target.value);
        }}
      >
        {LOCALES.map((code) => (
          <option key={code} value={code} lang={code}>
            {LOCALE_NAMES[code]}
          </option>
        ))}
      </select>
    </section>
  );
}
/** The businesses this device holds a token for: add one by its token, remove one from this browser. */
function DeviceBusinesses() {
  const t = useT();
  const { held, remove } = useBusinesses();
  const [removed, setRemoved] = useState<string | null>(null);
  return (
    <section aria-labelledby="businesses-title">
      <h3 id="businesses-title">{t.businesses.title}</h3>
      <p className="muted">{t.businesses.help}</p>
      {held.length === 0 ? (
        <p className="state">{t.businesses.empty}</p>
      ) : (
        <ul className="list">
          {held.map((b) => {
            const name = b.name || t.businesses.unnamed;
            return (
              <li key={b.id} className="card">
                <p>
                  <strong>{name}</strong>
                </p>
                <p className="muted">{t.businesses.tokenSaved}</p>
                <button
                  type="button"
                  className="secondary"
                  aria-label={t.businesses.removeFor(name)}
                  onClick={() => {
                    remove(b.id);
                    setRemoved(name);
                  }}
                >
                  {t.businesses.remove}
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {removed !== null && (
        <p className="muted" role="status">
          {t.businesses.removed(removed)}
        </p>
      )}
      {held.length > 0 && <p className="muted">{t.businesses.removeHelp}</p>}
      <AddBusinessForm />
    </section>
  );
}

/** The businesses of this device (each with its token, kept in this browser only), the app language and, for several languages, the default. */
export function Settings() {
  const t = useT();
  const { languages } = useAppSetup();
  return (
    <section aria-labelledby="settings-title">
      <h2 id="settings-title">{t.settings.title}</h2>
      <DeviceBusinesses />
      <AppLanguage />
      {languages.length > 1 && <DefaultLanguages />}
    </section>
  );
}
