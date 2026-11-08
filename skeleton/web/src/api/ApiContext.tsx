import { createContext, useContext, type ReactNode } from "react";
import { createApi, type Api } from "./client";

const ApiContext = createContext<Api | null>(null);

/** Provides the API client; tests pass a mocked one. */
export function ApiProvider({ api, children }: { api?: Api; children: ReactNode }) {
  return <ApiContext.Provider value={api ?? defaultApi}>{children}</ApiContext.Provider>;
}

const defaultApi = createApi();

export function useApi(): Api {
  const api = useContext(ApiContext);
  if (!api) throw new Error("useApi must be used inside <ApiProvider>");
  return api;
}
