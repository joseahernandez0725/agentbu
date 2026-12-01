import "@agentbu/kit/tokens.css";
import "../styles.css";
import logoUrl from "@agentbu/kit/logo.svg";
import { createRoot } from "react-dom/client";
import { businessFromLocation, demoBusinessFromEnv } from "../api";
import { initialLang } from "../strings";
import { OwnerApp } from "./App";

const icon = document.createElement("link");
icon.rel = "icon";
icon.type = "image/svg+xml";
icon.href = logoUrl;
document.head.appendChild(icon);

createRoot(document.getElementById("root")!).render(
  <OwnerApp
    businessId={businessFromLocation(location.search)}
    initialLang={initialLang(navigator.language)}
    storage={sessionStorage}
    demoBusinessId={demoBusinessFromEnv(import.meta.env.VITE_DEMO_BUSINESS_ID)}
  />,
);
