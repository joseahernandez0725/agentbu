/**
 * The pure parts of the real-model evaluation page (task 7.3): when it may start, what "Copy report" copies, and how a request is
 * checked for a description. No DOM and no Firebase here, so all of it is tested with fakes. `evalMount.ts` is the screen and `eval.ts`
 * wires it to the real device model.
 *
 * What the copy holds: the model and Chrome version, the date, the numbers of the report (ids and counts), the latency of the calls and the
 * requests made during the run. **It never holds a description** (the run asks for no text in the report, and the copy drops every
 * `merchant` field again), no planted value and no token. The set is invented, but the habit is the point.
 */
import { parseCsv } from "../src/transactions/csv/parse";
import type { DeviceState } from "../src/types";
import { latencyStats, type LatencyStats } from "./transactions";
import { renderMarkdown } from "../eval/report";
import type { EvalReport, EvalSet } from "../eval/run";

export const MEASUREMENT_NOTE =
  "This measures this model, on this machine, on this day, on an invented set of bank rows. It is not a rate for real bank data, and another machine or another Chrome may differ.";

/** Is the on-device model ready? The page never starts a download: a click on this page is not the download's click. */
export function startGate(state: DeviceState): { ok: true } | { ok: false; message: string } {
  if (state === "available") return { ok: true };
  const why: Record<Exclude<DeviceState, "available">, string> = {
    unavailable: "This browser has no on-device model that can be used here. Use desktop Chrome with the on-device model turned on (chrome://on-device-internals).",
    downloadable: "The on-device model is not downloaded yet. Open /check/, run section A, and download it there. This page never starts a download.",
    downloading: "The on-device model is still downloading. Wait for it to finish, then reload this page.",
  };
  return { ok: false, message: `The model is "${state}", not "available". ${why[state]}` };
}

export const chromeVersion = (userAgent: string): string => /Chrome\/(\d+(?:\.\d+){0,3})/.exec(userAgent)?.[1] ?? "unknown";
export const platformOf = (userAgent: string): string => (/Windows/.test(userAgent) ? "Windows" : /Mac OS X|Macintosh/.test(userAgent) ? "macOS" : /Linux|X11/.test(userAgent) ? "Linux" : "unknown platform");

/** The descriptions of the set and every planted value: the texts that no request may carry. */
export function protectedTexts(set: EvalSet): string[] {
  const table = parseCsv(set.csvText);
  const descriptions = table.ok ? table.rows.slice(1).map((r) => r[1] ?? "") : [];
  return [...new Set([...descriptions, ...set.planted.items.map((i) => i.value)])].filter((t) => t.trim().length >= 6);
}

/** Does a request (its URL and body, as text) carry one of the protected texts, as written or URL-decoded? */
export function requestCarries(parts: readonly string[], texts: readonly string[]): boolean {
  const haystacks = parts.flatMap((p) => {
    const out = [p.toLowerCase()];
    try { out.push(decodeURIComponent(p.replace(/\+/g, " ")).toLowerCase()); } catch { /* not URL-encoded text */ }
    return out;
  });
  return texts.some((t) => haystacks.some((h) => h.includes(t.toLowerCase())));
}

export interface WatchedRequest { kind: string; method: string; where: string; carriedText: boolean }
export interface WatchSummary { requests: number; byPlace: Record<string, number>; anyCarriedText: boolean }
export function summarizeWatch(entries: readonly WatchedRequest[]): WatchSummary {
  const byPlace: Record<string, number> = {};
  for (const e of entries) byPlace[e.where] = (byPlace[e.where] ?? 0) + 1;
  return { requests: entries.length, byPlace, anyCarriedText: entries.some((e) => e.carriedText) };
}

/** A copy of the report with every `merchant` field removed, wherever it is (the run asks for no text; this is the second lock). */
export function withoutText<T>(value: T): T {
  if (Array.isArray(value)) return value.map(withoutText) as unknown as T;
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) if (k !== "merchant") out[k] = withoutText(v);
    return out as T;
  }
  return value;
}

export interface CopyMeta {
  userAgent: string;
  /** Local date as `YYYY-MM-DD`. */
  date: string;
  calls: number[];
  watch: WatchSummary;
}

/** "Model, Chrome version, date" for the file the owner saves, and the line that says what a run is. */
export function modelName(userAgent: string): string {
  return `Gemini Nano on this device (Chrome ${chromeVersion(userAgent)}, ${platformOf(userAgent)})`;
}

export function latencyLines(stats: LatencyStats | null): string[] {
  if (!stats) return ["Latency: no model call was made."];
  const s = (ms: number | null) => (ms === null ? "n/a" : `${(ms / 1000).toFixed(1)} s`);
  return [
    `Latency (one call per merchant): median ${s(stats.medianMs)}, median without the first call ${s(stats.medianExcludingFirstMs)}, p90 ${s(stats.p90Ms)}, max ${s(stats.maxMs)}, total ${s(stats.totalMs)}.`,
    `First call ${s(stats.firstCallMs)} (it may include warm-up). Last five over first five: ${stats.drift === null ? "n/a" : stats.drift}${stats.holds === null ? "" : stats.holds ? " (holds)" : " (the calls slow down)"}.`,
  ];
}

/** What "Copy report" puts on the clipboard: text only, no description, no planted value, no token. */
export function buildCopy(report: EvalReport, meta: CopyMeta): string {
  const clean = withoutText(report);
  const watch = meta.watch;
  const cancelled = clean.router.cancelled;
  const head = [
    "# Real on-device model evaluation (task 7.3)",
    "",
    `- Model: ${clean.model.name}`,
    `- Chrome: ${chromeVersion(meta.userAgent)} on ${platformOf(meta.userAgent)}`,
    `- Date: ${meta.date}`,
    `- Set: invented, ${clean.set.rows} rows (see eval/README.md)`,
    ...(cancelled ? ["- **CANCELLED RUN: the merchants not reached were decided without the model, so this is not a measurement of the model.**"] : []),
    ...(clean.router.modelCalls > 0 && clean.router.modelFailures === clean.router.modelCalls ? ["- **The model answered nothing (every call failed): this is not a measurement of the model.**"] : []),
    "",
    `> ${MEASUREMENT_NOTE}`,
    "",
    ...latencyLines(latencyStats(meta.calls)),
    "",
    `Requests made during the run: ${watch.requests}${watch.requests > 0 ? ` (${Object.entries(watch.byPlace).map(([w, n]) => `${w} x${n}`).join(", ")})` : ""}. Any request carried a description or a planted value: ${watch.anyCarriedText ? "**YES, stop and look**" : "no"} (blob and binary bodies cannot be searched; check the Network panel too).`,
    "",
  ];
  return `${head.join("\n")}\n${renderMarkdown(clean)}\n## JSON\n\n\`\`\`json\n${JSON.stringify(clean, null, 1)}\n\`\`\`\n`;
}
