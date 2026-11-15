import { useQuery } from "@tanstack/react-query";
import { createContext, useContext, type ReactNode } from "react";
import { useApi } from "./api/ApiContext";
import type { AppSetup } from "./api/types";
import { ErrorState, Loading } from "./components/States";
import { useT } from "./i18n";

/**
 * What an industry that offers only text capture looks like. It is the value when no provider is mounted, so
 * screens render the same in tests and for a text-only industry.
 */
export const TEXT_ONLY_SETUP: AppSetup = {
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
  const t = useT();
  const setup = useQuery({ queryKey: APP_SETUP_KEY, queryFn: () => api.getAppSetup() });
  if (setup.isPending) return <Loading label={t.app.loadingSetup} />;
  if (setup.isError) return <ErrorState error={setup.error} onRetry={() => void setup.refetch()} />;
  return <AppSetupContext.Provider value={setup.data}>{children}</AppSetupContext.Provider>;
}

export function useAppSetup(): AppSetup {
  return useContext(AppSetupContext);
}

/** Provides a fixed setup (tests, previews). */
export function StaticAppSetup({ value, children }: { value: AppSetup; children: ReactNode }) {
  return <AppSetupContext.Provider value={value}>{children}</AppSetupContext.Provider>;
}
