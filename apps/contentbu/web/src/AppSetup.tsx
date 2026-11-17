import { useQuery } from "@tanstack/react-query";
import { createContext, useContext, useEffect, type ReactNode } from "react";
import { useApi } from "./api/ApiContext";
import type { AppSetup } from "./api/types";
import { useBusinesses } from "./BusinessProvider";
import { ErrorState, Loading } from "./components/States";
import { LocaleProvider, readStoredLocale, tableFor } from "./i18n";

/**
 * What an industry that offers only text capture looks like. It is the value when no provider is mounted, so
 * screens render the same in tests and for a text-only industry.
 */
export const TEXT_ONLY_SETUP: AppSetup = {
  business_name: "",
  industry: "",
  capture_inputs: ["text"],
  languages: ["en"],
  default_languages: ["en"],
  owner_language: "en",
  networks: [],
};

const AppSetupContext = createContext<AppSetup>(TEXT_ONLY_SETUP);

export const APP_SETUP_KEY = ["app-setup"] as const;

/** Reads `GET /app` once and shows it to every screen; renders nothing else until it arrives. */
export function AppSetupProvider({ children }: { children: ReactNode }) {
  const api = useApi();
  // Before the setup arrives the business language is unknown: use the device's choice, else English.
  const t = tableFor(readStoredLocale() ?? "en");
  const setup = useQuery({ queryKey: APP_SETUP_KEY, queryFn: () => api.getAppSetup() });
  // The device remembers the name, so the switcher can list this business and a migrated token's entry gets one.
  const { currentId, noteName } = useBusinesses();
  const loadedName = setup.data?.business_name;
  useEffect(() => {
    if (currentId !== null && loadedName) noteName(currentId, loadedName);
  }, [currentId, loadedName, noteName]);
  if (setup.isPending) return <Loading label={t.app.loadingSetup} />;
  if (setup.isError) return <ErrorState error={setup.error} onRetry={() => void setup.refetch()} />;
  return (
    <AppSetupContext.Provider value={setup.data}>
      <LocaleProvider defaultLanguage={setup.data.owner_language}>{children}</LocaleProvider>
    </AppSetupContext.Provider>
  );
}

export function useAppSetup(): AppSetup {
  return useContext(AppSetupContext);
}

/** Provides a fixed setup (tests, previews). */
export function StaticAppSetup({ value, children }: { value: AppSetup; children: ReactNode }) {
  return <AppSetupContext.Provider value={value}>{children}</AppSetupContext.Provider>;
}
