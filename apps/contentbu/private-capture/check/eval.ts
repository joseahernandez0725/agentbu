// The real-model evaluation page (task 7.3). A developer tool, not part of the product. Wiring only: the screen is `evalMount.ts`, the
// runner is `eval/run.ts`, the model is the product's own device port. The page watches its own requests (as the check page does) and
// flags any that carries a description of the set or a planted value.
import { parseConfig } from "../src/config";
import { createFirebaseTransactionDevice } from "../src/firebase/transactionDevice";
import type { EvalSet, LabelsFile, PlantedFile } from "../eval/run";
import csvText from "../eval/set.csv?raw";
import labels from "../eval/set.labels.json";
import planted from "../eval/set.planted.json";
import { mountEval } from "./evalMount";
import { protectedTexts, requestCarries, type WatchedRequest } from "./evalPage";

const set: EvalSet = { csvText, labels: labels as unknown as LabelsFile, planted: planted as unknown as PlantedFile };
const texts = protectedTexts(set);

// ---- request watch, installed at load ----
const requests: WatchedRequest[] = [];
const place = (u: string) => {
  try { const x = new URL(u, location.href); return x.origin + x.pathname; } catch { return "(unparsable)"; }
};
const bodyText = (body: unknown): string => {
  try {
    if (typeof body === "string") return body;
    if (body instanceof URLSearchParams) return body.toString();
    if (body && typeof body === "object" && !(body instanceof Blob) && !(body instanceof ArrayBuffer)) return JSON.stringify(body);
  } catch { /* ignore */ }
  return ""; // a blob or binary body cannot be searched here; the Network panel covers it
};
const origFetch = window.fetch.bind(window);
window.fetch = ((input: RequestInfo | URL, init?: RequestInit) => {
  const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
  requests.push({ kind: "fetch", method: init?.method ?? (input instanceof Request ? input.method : "GET"), where: place(url), carriedText: requestCarries([url, bodyText(init?.body)], texts) });
  return origFetch(input, init);
}) as typeof fetch;
const origOpen = XMLHttpRequest.prototype.open;
const origSend = XMLHttpRequest.prototype.send;
type Tagged = XMLHttpRequest & { __pc?: { method: string; url: string } };
XMLHttpRequest.prototype.open = function (this: Tagged, method: string, url: string | URL, ...rest: unknown[]) {
  this.__pc = { method, url: String(url) };
  return (origOpen as (...a: unknown[]) => void).call(this, method, url, ...rest);
} as typeof XMLHttpRequest.prototype.open;
XMLHttpRequest.prototype.send = function (this: Tagged, body?: Document | XMLHttpRequestBodyInit | null) {
  const m = this.__pc ?? { method: "?", url: "?" };
  requests.push({ kind: "xhr", method: m.method, where: place(m.url), carriedText: requestCarries([m.url, bodyText(body)], texts) });
  return origSend.call(this, body);
};
const origBeacon = navigator.sendBeacon?.bind(navigator);
if (origBeacon) {
  navigator.sendBeacon = (url: string | URL, data?: BodyInit | null) => {
    requests.push({ kind: "beacon", method: "POST", where: place(String(url)), carriedText: requestCarries([String(url), bodyText(data)], texts) });
    return origBeacon(url, data);
  };
}

// ---- the owner's real Firebase configuration (git-ignored); missing is fine, the page then says so ----
const files = import.meta.glob("../firebase-config.local.json", { eager: true, import: "default" }) as Record<string, unknown>;
const parsed = parseConfig(Object.values(files)[0]);
const local = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);

mountEval(document.getElementById("app")!, {
  set,
  // Only the product's device-only port: no App Check, no cloud factory. Created here, but Firebase loads on the first state() or classify() call.
  port: parsed.ok && local ? createFirebaseTransactionDevice(parsed.config) : null,
  clock: {
    setTimeout: (fn, ms) => window.setTimeout(fn, ms),
    clearTimeout: (h) => window.clearTimeout(h as number),
    setInterval: (fn, ms) => window.setInterval(fn, ms),
    clearInterval: (h) => window.clearInterval(h as number),
    now: () => performance.now(),
  },
  userAgent: navigator.userAgent,
  today: () => new Date().toLocaleDateString("en-CA"),
  copyText: (text) => navigator.clipboard.writeText(text),
  requests: () => requests,
});
