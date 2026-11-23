// Real check for the hybrid-capture spec (task 1). A developer tool, not part of the product.
// It uses a fictional test text only, and its results never contain that text, a token or a key.
import { initializeApp } from "firebase/app";
import { initializeAppCheck, ReCaptchaV3Provider } from "firebase/app-check";
import { getAI, getGenerativeModel, GoogleAIBackend, InferenceMode } from "firebase/ai";
import { deviceOnlyModel } from "../src/firebase/models";
import {
  carriesTestText, compareConditions, constraintFor, instructionFor, isTuned, runVariant, summarizeNet, TUNED_CASES, tunedReport, TX_CASES, type Variant,
} from "./transactions";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Json = Record<string, any>;

const MARKER = "ZEBRAQUOTE7731";
const TEXT_EN = `${MARKER} A quote for a 3-room repaint, 12 Mar, covers prep and two coats.`;
const TEXT_ES = `${MARKER} Presupuesto para pintar 3 cuartos, 12 de marzo, incluye preparación y dos manos.`;
const TEXT_PERSONAL = `${MARKER} My doctor changed my medication and I feel tired before my family dinner.`;
const TEXT_PT = `${MARKER} Preciso de um orçamento para pintar três quartos antes de março.`;
const TEXT_DE = `${MARKER} Ein Angebot für den Anstrich von drei Zimmern, inklusive Vorarbeiten.`;
const PROMPT_BUSINESS = (t: string) =>
  `Answer with exactly one word, "business" or "personal": is this text about running a business?\n<text>\n${t}\n</text>`;
const PROMPT_SUMMARY = (t: string) => `Summarize in one short sentence:\n<text>\n${t}\n</text>`;

const results: Json = { page: "private-capture check", sdk: "firebase 13.3.0" };
const $ = (id: string) => document.getElementById(id) as HTMLElement;
const show = (id: string, value: unknown) => {
  $(id).textContent = typeof value === "string" ? value : JSON.stringify(value, null, 2);
};

// ---- network watch: installed at load, records every request this page makes ----
interface NetEntry { kind: string; method: string; where: string; markerInUrl: boolean; markerInBody: boolean }
const net: NetEntry[] = [];
// "The test text" is the marker of sections A to F or any of the 20 invented descriptions of section H.
const hasTestText = (s: string) => s.includes(MARKER) || carriesTestText(s);
function bodyHasMarker(body: unknown): boolean {
  try {
    if (typeof body === "string") return hasTestText(body);
    if (body instanceof URLSearchParams) return hasTestText(body.toString());
    if (body && typeof body === "object" && !(body instanceof Blob) && !(body instanceof ArrayBuffer)) {
      return hasTestText(JSON.stringify(body));
    }
  } catch { /* ignore */ }
  return false; // Blob and binary bodies cannot be searched synchronously; the Network panel covers them
}
const place = (u: string) => {
  try { const x = new URL(u, location.href); return x.origin + x.pathname; } catch { return "(unparsable)"; }
};
const origFetch = window.fetch.bind(window);
window.fetch = ((input: RequestInfo | URL, init?: RequestInit) => {
  const url = typeof input === "string" ? input : input instanceof URL ? input.href : (input as Request).url;
  net.push({
    kind: "fetch",
    method: init?.method ?? (input instanceof Request ? input.method : "GET"),
    where: place(url),
    markerInUrl: hasTestText(url),
    markerInBody: bodyHasMarker(init?.body),
  });
  return origFetch(input as any, init);
}) as typeof fetch;
const origOpen = XMLHttpRequest.prototype.open;
const origSend = XMLHttpRequest.prototype.send;
XMLHttpRequest.prototype.open = function (this: any, method: string, url: string | URL, ...rest: any[]) {
  this.__pc = { method, url: String(url) };
  return (origOpen as any).call(this, method, url, ...rest);
};
XMLHttpRequest.prototype.send = function (this: any, body?: any) {
  const m = this.__pc ?? { method: "?", url: "?" };
  net.push({ kind: "xhr", method: m.method, where: place(m.url), markerInUrl: hasTestText(m.url), markerInBody: bodyHasMarker(body) });
  return origSend.call(this, body);
};
const origBeacon = navigator.sendBeacon?.bind(navigator);
if (origBeacon) {
  navigator.sendBeacon = (url: string | URL, data?: any) => {
    net.push({ kind: "beacon", method: "POST", where: place(String(url)), markerInUrl: hasTestText(String(url)), markerInBody: bodyHasMarker(data) });
    return origBeacon(url, data);
  };
}
const resources = () => performance.getEntriesByType("resource").map((e) => place(e.name));

// ---- helpers ----
const describeError = (e: any): Json => ({
  name: e?.name ?? "Error",
  code: e?.code ?? null,
  message: String(e?.message ?? e).split(MARKER).join("[test text]").slice(0, 300),
});
async function timed<T>(fn: () => Promise<T>): Promise<{ ok: true; ms: number; value: T } | { ok: false; ms: number; error: Json }> {
  const t0 = performance.now();
  try {
    const value = await fn();
    return { ok: true, ms: Math.round(performance.now() - t0), value };
  } catch (e) {
    return { ok: false, ms: Math.round(performance.now() - t0), error: describeError(e) };
  }
}
const LM = () => (globalThis as any).LanguageModel;
const TEXT_OPTS = {
  expectedInputs: [{ type: "text", languages: ["en", "es"] }],
  expectedOutputs: [{ type: "text", languages: ["en"] }],
};

// ---- configuration ----
const found = import.meta.glob("../firebase-config.local.json", { eager: true, import: "default" }) as Record<string, Json>;
const config: Json | undefined = Object.values(found)[0];
const configOk = !!config?.firebase?.apiKey && !!config?.firebase?.projectId;
$("config-status").textContent = configOk
  ? `Configuration found (project ${config!.firebase.projectId}), App Check provider "${config!.appCheck?.provider ?? "debug"}".`
  : "No firebase-config.local.json found. Create it from firebase-config.example.json, then reload.";

let ai: ReturnType<typeof getAI> | null = null;
function start() {
  if (!configOk) throw new Error("No configuration.");
  const local = ["localhost", "127.0.0.1"].includes(location.hostname);
  if (!local) throw new Error("The check page runs on localhost only.");
  (self as any).FIREBASE_APPCHECK_DEBUG_TOKEN = true; // the SDK prints the token in the console
  const app = initializeApp(config!.firebase);
  initializeAppCheck(app, {
    provider: new ReCaptchaV3Provider(config!.appCheck?.siteKey || "debug-placeholder"),
    isTokenAutoRefreshEnabled: true,
  });
  ai = getAI(app, { backend: new GoogleAIBackend() });
}
const needAi = () => { if (!ai) throw new Error("Click Start first."); return ai; };

function model(mode: string, extra: Json = {}, cloudModel?: string) {
  const params: Json = { mode, onDeviceParams: { createOptions: TEXT_OPTS, ...(extra.promptOptions ? { promptOptions: extra.promptOptions } : {}) } };
  if (cloudModel || extra.generationConfig) params.inCloudParams = { model: cloudModel ?? "gemini-3.5-flash-lite", ...(extra.generationConfig ? { generationConfig: extra.generationConfig } : {}) };
  return getGenerativeModel(needAi(), params as any);
}
async function call(m: ReturnType<typeof model>, prompt: string) {
  const r = await timed(async () => {
    const res = await m.generateContent(prompt);
    return { source: (res.response as any).inferenceSource ?? null, length: res.response.text().length, text: res.response.text() };
  });
  return r;
}
const clean = (r: any) => {
  if (!r.ok) return { ok: false, ms: r.ms, error: r.error };
  const { text, ...rest } = r.value;
  return { ok: true, ms: r.ms, ...rest, answerPreview: text.split(MARKER).join("[test text]").slice(0, 120) };
};

// ---- Start ----
$("btn-start").onclick = async () => {
  const r = await timed(async () => { start(); return "initialized"; });
  results.start = r.ok ? { ok: true } : r;
  show("out-start", r.ok
    ? "Initialized. If this is the first run, copy the 'AppCheck debug token' from the console, register it in the Firebase console, then reload and click Start again."
    : r);
};

// ---- A ----
async function sectionA(): Promise<Json> {
  const out: Json = {};
  out.userAgent = navigator.userAgent;
  out.brands = (navigator as any).userAgentData?.brands ?? null;
  out.platform = (navigator as any).userAgentData?.platform ?? navigator.platform;
  out.deviceMemoryGB = (navigator as any).deviceMemory ?? null;
  out.cpuCores = navigator.hardwareConcurrency;
  try {
    const c = document.createElement("canvas");
    const gl: any = c.getContext("webgl");
    const ext = gl?.getExtension("WEBGL_debug_renderer_info");
    out.gpuRenderer = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : null;
  } catch { out.gpuRenderer = null; }
  try {
    const est = await navigator.storage.estimate();
    out.storageQuotaGB = est.quota ? Math.round(est.quota / 1e9) : null;
  } catch { out.storageQuotaGB = null; }
  out.languageModelExists = typeof LM() !== "undefined";
  if (out.languageModelExists) {
    const textOnly = await timed(() => LM().availability(TEXT_OPTS));
    out.availabilityTextEnEs = textOnly.ok ? textOnly.value : textOnly.error;
    // What the SDK asks for when the owner sets nothing: text plus image (the multimodal flag case).
    const withImage = await timed(() => LM().availability({
      expectedInputs: [{ type: "text", languages: ["en"] }, { type: "image" }],
      expectedOutputs: [{ type: "text", languages: ["en"] }],
    }));
    out.availabilityTextAndImage = withImage.ok ? withImage.value : withImage.error;
    const pt = await timed(() => LM().availability({
      expectedInputs: [{ type: "text", languages: ["en", "es", "pt"] }],
      expectedOutputs: [{ type: "text", languages: ["en"] }],
    }));
    out.availabilityWithPortuguese = pt.ok ? pt.value : pt.error;
  }
  results.A = out;
  return out;
}
$("btn-a").onclick = async () => show("out-a", await sectionA());
$("btn-a-download").onclick = async () => {
  const progress: number[] = [];
  const r = await timed(async () => {
    const m = model(InferenceMode.ONLY_ON_DEVICE);
    await m.initializeDeviceModel((p: number) => { progress.push(Math.round(p * 100)); show("out-a", `Downloading: ${Math.round(p * 100)}%`); });
    return "ready";
  });
  results.A_download = r.ok ? { ok: true, ms: r.ms, progressSamples: progress.length, lastProgress: progress.at(-1) ?? null } : r;
  show("out-a", results.A_download);
};

// ---- B ----
$("btn-b").onclick = async () => {
  const out: Json = {};
  for (const [label, mode] of [
    ["PREFER_ON_DEVICE", InferenceMode.PREFER_ON_DEVICE],
    ["ONLY_ON_DEVICE", InferenceMode.ONLY_ON_DEVICE],
    ["PREFER_IN_CLOUD", InferenceMode.PREFER_IN_CLOUD],
    ["ONLY_IN_CLOUD", InferenceMode.ONLY_IN_CLOUD],
  ] as const) {
    out[label] = clean(await call(model(mode, {}, "gemini-3.5-flash-lite"), PROMPT_SUMMARY(TEXT_EN)));
    show("out-b", out);
  }
  results.B = out;
  show("out-b", out);
};

// ---- C ----
$("btn-c").onclick = async () => {
  const out: Json = {};
  for (const id of ["gemini-3.8-flash", "gemini-3.5-flash-lite", "(SDK default)"]) {
    const m = getGenerativeModel(needAi(), id === "(SDK default)"
      ? ({ mode: InferenceMode.ONLY_IN_CLOUD } as any)
      : ({ mode: InferenceMode.ONLY_IN_CLOUD, inCloudParams: { model: id } } as any));
    out[id] = clean(await call(m, PROMPT_SUMMARY(TEXT_EN)));
    show("out-c", out);
  }
  results.C = out;
  show("out-c", out);
};

// ---- D ----
$("btn-d").onclick = async () => {
  const out: Json = { languageModelExists: typeof LM() !== "undefined" };
  if (out.languageModelExists) out.availability = await LM().availability(TEXT_OPTS);
  out.onlyOnDevice = clean(await call(model(InferenceMode.ONLY_ON_DEVICE), PROMPT_SUMMARY(TEXT_EN)));
  out.preferOnDevice = clean(await call(model(InferenceMode.PREFER_ON_DEVICE, {}, "gemini-3.5-flash-lite"), PROMPT_SUMMARY(TEXT_EN)));
  results.D1 = out;
  show("out-d", out);
};
$("btn-d2").onclick = async () => {
  show("out-d", "Waiting 10 seconds…");
  await new Promise((r) => setTimeout(r, 10000));
  const activation = (navigator as any).userActivation ?? null;
  const r = await timed(async () => {
    await model(InferenceMode.ONLY_ON_DEVICE).initializeDeviceModel();
    return "ready";
  });
  results.D2 = {
    transientActivationAtCall: activation?.isActive ?? null,
    stickyActivation: activation?.hasBeenActive ?? null,
    ...(r.ok ? { ok: true, ms: r.ms } : r),
  };
  show("out-d", results.D2);
};

// ---- E ----
$("btn-e").onclick = async () => {
  const out: Json = {};
  const enumC = { enum: ["business", "personal"] };
  const jsonC = { type: "object", properties: { verdict: { type: "string", enum: ["business", "personal"] } }, required: ["verdict"] };
  const e = (promptOptions: Json) => model(InferenceMode.ONLY_ON_DEVICE, { promptOptions });
  const samples: [string, string][] = [["enum_en_business", TEXT_EN], ["enum_es_business", TEXT_ES], ["enum_en_personal", TEXT_PERSONAL], ["enum_pt", TEXT_PT], ["enum_de", TEXT_DE]];
  for (const [label, text] of samples) {
    out[label] = clean(await call(e({ responseConstraint: enumC }), PROMPT_BUSINESS(text)));
    show("out-e", out);
  }
  out.json_en = clean(await call(e({ responseConstraint: jsonC }), PROMPT_BUSINESS(TEXT_EN)));
  // The SDK's cloud-style schema on the device, to see whether it is honoured or ignored.
  out.sdk_responseSchema_on_device = clean(await call(
    model(InferenceMode.ONLY_ON_DEVICE, { generationConfig: { responseMimeType: "text/x.enum", responseSchema: { type: "string", enum: ["business", "personal"] } } }),
    PROMPT_BUSINESS(TEXT_EN)));
  results.E = out;
  show("out-e", out);
};

// ---- F ----
$("btn-f").onclick = async () => {
  const before = net.length;
  const resBefore = new Set(resources());
  const r = await call(model(InferenceMode.ONLY_ON_DEVICE, { promptOptions: { responseConstraint: { enum: ["business", "personal"] } } }), PROMPT_BUSINESS(TEXT_EN));
  const calls = net.slice(before);
  const newResources = resources().filter((u) => !resBefore.has(u));
  results.F = {
    classification: clean(r),
    requestsDuringCall: calls,
    newResourceEntries: newResources,
    anyRequestCarriedTheText: calls.some((c) => c.markerInUrl || c.markerInBody),
    note: "Blob and binary bodies cannot be searched here; confirm in the browser Network panel.",
  };
  show("out-f", results.F);
};

// ---- H: bank transactions (business-data, task 3.1) ----
// 20 invented descriptions, one fresh on-device call each, first through the JSON object schema, then through the four-value enum.
// The results hold ids, verdicts, categories, lengths and timings, never a description and never the model's reason.
let hCancel = false;
async function runH(variant: Variant, outId: string) {
  hCancel = false;
  try {
    if (typeof LM() === "undefined") throw new Error("This browser has no LanguageModel. Use desktop Chrome with the on-device model (section A).");
    const availability = await LM().availability(TEXT_OPTS);
    // Never start a download from here (a call with no click may start one): the model must already be available.
    if (availability !== "available") throw new Error(`The on-device model is "${availability}", not "available". Run section A and download it first.`);
    const m = deviceOnlyModel(needAi(), { systemInstruction: instructionFor(variant), responseConstraint: constraintFor(variant) });
    const before = net.length;
    const ask = async (turn: string) => {
      const res = await m.generateContent(turn);
      return { text: res.response.text(), source: (res.response as any).inferenceSource ?? null };
    };
    // Twice, the same 20 cases: first with the invented business lines, then telling the model it does not know the business.
    const runs: Record<string, Awaited<ReturnType<typeof runVariant>>> = {};
    // The tuned prompt (H3, H4) runs with the line only, on the 14 cases the model still sees.
    const conditions = isTuned(variant) ? (["withLine"] as const) : (["withLine", "withoutLine"] as const);
    for (const condition of conditions) {
      if (hCancel) break;
      runs[condition] = await runVariant(variant, {
        ask,
        now: () => performance.now(),
        cancelled: () => hCancel,
        onProgress: (done, total) => show(outId, `Running ${variant}, ${condition === "withLine" ? "with" : "without"} the business line: ${done} of ${total}... (Cancel keeps what is done)`),
      }, condition, isTuned(variant) ? TUNED_CASES : TX_CASES);
    }
    const network = summarizeNet(net.slice(before));
    const comparison = runs.withLine && runs.withoutLine ? compareConditions(runs.withLine.summary, runs.withoutLine.summary) : null;
    results[`H_${variant}`] = {
      chrome: navigator.userAgent,
      comparison,
      report: isTuned(variant) && runs.withLine ? tunedReport(runs.withLine.summary) : null,
      withLine: runs.withLine ? { ...runs.withLine.summary, calls: runs.withLine.calls } : null,
      withoutLine: runs.withoutLine ? { ...runs.withoutLine.summary, calls: runs.withoutLine.calls } : null,
      network,
    };
    const lines = Object.values(runs).flatMap((r) => [
      `-- ${r.condition} --`,
      ...r.calls.map((c) =>
        `${c.id} ${c.language} ${String(c.ms).padStart(5)} ms  ${c.parsed ? `${c.verdict}${c.confidence ? "/" + c.confidence : ""}${c.effective !== c.verdict ? " -> " + c.effective : ""}` : `FAILED ${c.why ?? c.error}`}${c.expected === false ? "  (not what I expected)" : ""}`),
    ]);
    const brief = Object.fromEntries(Object.entries(runs).map(([k, r]) => [k, { ...r.summary, latency: r.summary.latency }]));
    show(outId, `${JSON.stringify({ report: (results[`H_${variant}`] as any).report, comparison, ...brief, network }, null, 2)}\n\n${lines.join("\n")}`);
  } catch (e) {
    results[`H_${variant}`] = { ok: false, error: describeError(e) };
    show(outId, results[`H_${variant}`]);
  }
}
$("btn-h-object").onclick = () => runH("object", "out-h");
$("btn-h-enum").onclick = () => runH("enum", "out-h");
$("btn-h-tuned-enum").onclick = () => runH("tunedEnum", "out-h");
$("btn-h-tuned-store").onclick = () => runH("tunedEnumStore", "out-h");
$("btn-h-tuned-object").onclick = () => runH("tunedObject", "out-h");
$("btn-h-cancel").onclick = () => { hCancel = true; };
$("h-count").textContent = String(TX_CASES.length);

// ---- G ----
$("btn-g").onclick = async () => {
  results.allRequestsThisSession = net.map((n) => ({ ...n }));
  results.anyRequestEverCarriedTheText = net.some((c) => c.markerInUrl || c.markerInBody);
  const text = JSON.stringify(results, null, 2);
  show("out-g", text);
  try { await navigator.clipboard.writeText(text); } catch { /* the owner can copy it by hand */ }
};
