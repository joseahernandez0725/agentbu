import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { ApiProvider } from "./api/ApiContext";
import { App } from "./App";
import { AppSetupProvider } from "./AppSetup";
import { BUSINESS_ID } from "./config";
import { en } from "./i18n";
import { registerServiceWorker } from "./registerSW";
import "./styles.css";

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

createRoot(document.getElementById("root")!).render(
  BUSINESS_ID === "" ? (
    <p role="alert" className="state error">
      {en.app.noBusiness}
    </p>
  ) : (
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ApiProvider>
        <AppSetupProvider>
          <BrowserRouter>
            <App />
          </BrowserRouter>
        </AppSetupProvider>
      </ApiProvider>
    </QueryClientProvider>
  </StrictMode>
  ),
);
registerServiceWorker();
