import "@agentbu/kit/tokens.css";
import "./styles.css";
import logoUrl from "@agentbu/kit/logo.svg";
import { createRoot } from "react-dom/client";
import { App, LANG_KEY } from "./App";
import { businessFromLocation } from "./api";
import { initialLang } from "./strings";

const icon = document.createElement("link");
icon.rel = "icon";
icon.type = "image/svg+xml";
icon.href = logoUrl;
document.head.appendChild(icon);

const lang = initialLang(navigator.language, localStorage.getItem(LANG_KEY));
document.documentElement.lang = lang;
createRoot(document.getElementById("root")!).render(
  <App businessId={businessFromLocation(location.search)} initialLang={lang} tokenStorage={sessionStorage} langStorage={localStorage} />,
);
