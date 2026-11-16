import { useMemo } from "react";
import { BrowserRouter } from "react-router";
import { ApiProvider } from "./api/ApiContext";
import { createApi, type Api } from "./api/client";
import { App } from "./App";
import { AppSetupProvider } from "./AppSetup";
import { useBusinesses } from "./BusinessProvider";
import { LocaleProvider } from "./i18n";
import { NoBusiness } from "./screens/NoBusiness";

/** Everything that depends on one business. It is keyed by the business, so a switch starts it again from nothing. */
function BusinessTree({ id, makeApi }: { id: string; makeApi: (businessId: string) => Api }) {
  const api = useMemo(() => makeApi(id), [id, makeApi]);
  return (
    <ApiProvider api={api}>
      <AppSetupProvider>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </AppSetupProvider>
    </ApiProvider>
  );
}

/** The business being shown, with its own API client, or the screen to add one when there is none. */
export function Root({ makeApi = createApi }: { makeApi?: (businessId: string) => Api }) {
  const { currentId } = useBusinesses();
  if (currentId === null) {
    return (
      <LocaleProvider>
        <NoBusiness />
      </LocaleProvider>
    );
  }
  return <BusinessTree key={currentId} id={currentId} makeApi={makeApi} />;
}
