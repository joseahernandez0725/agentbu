/**
 * The screen of the real-model evaluation (task 7.3): a developer tool, English only. It runs the SAME runner as `npm run eval`
 * (`eval/run.ts`) with the real on-device model, shows progress, can be cancelled, and copies a report with no description and no token.
 * It refuses to start unless the model is `available`, and it never starts a download.
 *
 * `mountEval` takes everything from the outside (the model port, the clock, the set, the clipboard, the request watch), so it is tested with
 * fakes in jsdom. `eval.ts` wires it to Firebase and the real device model.
 */
import type { ClockPort, TransactionModelPort } from "../src/ports";
import { renderConsole } from "../eval/report";
import { runEval, type EvalReport, type EvalSet } from "../eval/run";
import { makeCancel, type CancelToken } from "../src/transactions/router";
import { buildCopy, latencyLines, MEASUREMENT_NOTE, modelName, startGate, summarizeWatch, type WatchedRequest } from "./evalPage";
import { latencyStats } from "./transactions";

export interface EvalPageDeps {
  set: EvalSet;
  /** The product's device port, or null when there is no configuration. */
  port: TransactionModelPort | null;
  clock: ClockPort;
  userAgent: string;
  today: () => string;
  copyText: (text: string) => Promise<void>;
  /** The requests this page has made so far (the page keeps the list; the mount reads the part made during a run). */
  requests: () => readonly WatchedRequest[];
}

export interface EvalPageHandle { destroy(): void }

export function mountEval(root: HTMLElement, deps: EvalPageDeps): EvalPageHandle {
  root.innerHTML = `
    <h1>Real on-device model: evaluation of the strict variant</h1>
    <p class="note" id="ev-note"></p>
    <p id="ev-config"></p>
    <p><span id="ev-device"></span></p>
    <p>
      <button id="ev-start" type="button">Run the evaluation</button>
      <button id="ev-cancel" type="button" disabled>Cancel</button>
      <button id="ev-copy" type="button" disabled>Copy report</button>
    </p>
    <p><progress id="ev-bar" value="0" max="1" hidden></progress> <span id="ev-progress" role="status" aria-live="polite"></span></p>
    <pre id="ev-out"></pre>`;
  const $ = <T extends HTMLElement>(id: string) => root.querySelector<T>(`#${id}`)!;
  const start = $<HTMLButtonElement>("ev-start");
  const cancelBtn = $<HTMLButtonElement>("ev-cancel");
  const copyBtn = $<HTMLButtonElement>("ev-copy");
  const out = $("ev-out");
  const progress = $("ev-progress");
  const bar = $<HTMLProgressElement>("ev-bar");

  $("ev-note").textContent =
    `${MEASUREMENT_NOTE} The set is invented; nothing you own is read. The run asks the model about one merchant at a time (about 5 seconds each) and sends nothing anywhere: open the Network panel and watch.`;
  $("ev-config").textContent = deps.port
    ? "Configuration found. Firebase starts only when you click Run, and only its on-device model is used (no App Check, no cloud)."
    : "No firebase-config.local.json found. Create it from firebase-config.example.json, then reload.";

  let running = false;
  let cancel: CancelToken = makeCancel();
  let last: { report: EvalReport; calls: number[]; requests: WatchedRequest[] } | null = null;
  let destroyed = false;
  const say = (text: string) => { progress.textContent = text; };

  start.disabled = deps.port === null;
  if (deps.port) {
    void deps.port.state().then((s) => { if (!destroyed) $("ev-device").textContent = `On-device model state: ${s}.`; }, () => { $("ev-device").textContent = "On-device model state: unavailable."; });
  } else $("ev-device").textContent = "On-device model state: unknown (no configuration).";

  start.onclick = async () => {
    if (running || !deps.port) return;
    running = true;
    start.disabled = true;
    copyBtn.disabled = true;
    out.textContent = "";
    last = null;
    cancel = makeCancel();
    try {
      // The gate: the model must be `available` now. No download from here, no run otherwise.
      const state = await deps.port.state();
      const gate = startGate(state);
      if (!gate.ok) { say(gate.message); return; }
      cancelBtn.disabled = false;
      bar.hidden = false;
      const calls: number[] = [];
      const real = deps.port;
      // Times each call of the model (the router makes one per merchant). A description is never kept, only how long the call took.
      const timed: TransactionModelPort = {
        state: () => real.state(),
        download: (p) => real.download(p),
        async classify(turn) {
          const t0 = deps.clock.now();
          try { return await real.classify(turn); } finally { calls.push(deps.clock.now() - t0); }
        },
      };
      const before = deps.requests().length;
      const report = await runEval(deps.set, {
        model: { name: modelName(deps.userAgent), fake: false, port: timed },
        clock: deps.clock,
        includeText: false,
        cancel,
        onProgress: (p) => {
          bar.max = p.total;
          bar.value = p.done;
          say(`Merchant ${p.done} of ${p.total}, ${(p.elapsedMs / 1000).toFixed(0)} s. Cancel stops the model; the rest is decided without it.`);
        },
      });
      const requests = deps.requests().slice(before) as WatchedRequest[];
      last = { report, calls, requests };
      const watch = summarizeWatch(requests);
      const notes: string[] = [];
      if (report.router.cancelled) notes.push("CANCELLED: the merchants not reached were decided without the model, so this is not a measurement of the model.");
      if (report.router.modelCalls > 0 && report.router.modelFailures === report.router.modelCalls) notes.push("Every model call failed: this is not a measurement of the model.");
      else if (report.router.modelFailures > 0) notes.push(`${report.router.modelFailures} of ${report.router.modelCalls} model calls failed (time-out, error or an answer that was not one of the four words); those merchants went to the other rules.`);
      if (!report.invariantsOk) notes.push(`INVARIANT BROKEN: ${report.failures.join("; ")}. Tell me before anything else.`);
      out.textContent = [
        ...notes, ...(notes.length ? [""] : []),
        renderConsole(report), "",
        ...latencyLines(latencyStats(calls)), "",
        `Requests made during the run: ${watch.requests}. Any carried a description or planted value: ${watch.anyCarriedText ? "YES, stop and tell me" : "no"}.`,
      ].join("\n");
      say(report.router.cancelled ? "Cancelled." : "Done. Click Copy report and paste it in the chat.");
      copyBtn.disabled = false;
    } catch (e) {
      // The message can hold a line number or a plain reason, never a description (the runner never puts one in an error).
      say(`The run stopped: ${String((e as Error)?.message ?? e).slice(0, 200)}`);
    } finally {
      running = false;
      start.disabled = deps.port === null;
      cancelBtn.disabled = true;
      bar.hidden = true;
    }
  };
  cancelBtn.onclick = () => { cancel.cancelled = true; say("Cancelling: the model stops after the call in progress."); };
  copyBtn.onclick = async () => {
    if (!last) return;
    const text = buildCopy(last.report, { userAgent: deps.userAgent, date: deps.today(), calls: last.calls, watch: summarizeWatch(last.requests) });
    out.textContent = text;
    try { await deps.copyText(text); say("Copied. Paste it in the chat."); } catch { say("Could not use the clipboard: select the text below and copy it by hand."); }
  };
  return { destroy: () => { destroyed = true; } };
}
