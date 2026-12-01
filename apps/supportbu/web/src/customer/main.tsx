import "@agentbu/kit/tokens.css";
import "../styles.css";
import logoUrl from "@agentbu/kit/logo.svg";
import { createRoot } from "react-dom/client";
import { businessFromLocation, demoBusinessFromEnv } from "../api";
import { initialLang } from "../strings";
import { CustomerApp } from "./App";
import { configFromEnv, startAppCheck } from "./appCheck";

const icon = document.createElement("link");
icon.rel = "icon";
icon.type = "image/svg+xml";
icon.href = logoUrl;
document.head.appendChild(icon);

const config = configFromEnv(import.meta.env as Record<string, string | undefined>);
let source: Promise<() => Promise<string | null>> | null = null;
const tokenSource = async () => {
  source ??= startAppCheck(config, location.hostname, import.meta.env.PROD);
  return (await source)();
};

createRoot(document.getElementById("root")!).render(
  <CustomerApp
    businessId={businessFromLocation(location.search)}
    initialLang={initialLang(navigator.language)}
    tokenSource={tokenSource}
    demoBusinessId={demoBusinessFromEnv(import.meta.env.VITE_DEMO_BUSINESS_ID)}
  />,
);
