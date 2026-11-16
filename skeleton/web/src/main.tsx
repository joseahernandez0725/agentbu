import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BusinessProvider } from "./BusinessProvider";
import { registerServiceWorker } from "./registerSW";
import { Root } from "./Root";
import "./styles.css";

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BusinessProvider>
        <Root />
      </BusinessProvider>
    </QueryClientProvider>
  </StrictMode>,
);
registerServiceWorker();
