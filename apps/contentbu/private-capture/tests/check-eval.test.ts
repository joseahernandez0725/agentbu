// Task 7.3: the real-model evaluation page, with fakes only. Nothing here touches Firebase or a real model.
import { describe, expect, it } from "vitest";
import { buildCopy, chromeVersion, MEASUREMENT_NOTE, modelName, platformOf, protectedTexts, requestCarries, startGate, summarizeWatch, withoutText, type WatchedRequest } from "../check/evalPage";
import { mountEval, type EvalPageDeps } from "../check/evalMount";
import { loadSet } from "../eval/cli";
import { fakeModel, ScriptedModel } from "../eval/fakes";
import { PLUMBING_LINE, runEval, systemClock } from "../eval/run";
import type { TransactionModelPort } from "../src/ports";
import type { DeviceState } from "../src/types";

const set = loadSet();
const UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.8103.78 Safari/537.36";
const texts = protectedTexts(set);

/** A port with a state that can be set, that counts what it is asked, and that answers with a script. */
class SpyPort implements TransactionModelPort {
  classifyCalls = 0;
  downloads = 0;
  constructor(public deviceState: DeviceState, private readonly answer: (turn: string) => Promise<string> | string = () => "unsure") {}
  async state() { return this.deviceState; }
  async classify(turn: string) { this.classifyCalls += 1; return this.answer(turn); }
  async download() { this.downloads += 1; }
}

function setup(over: Partial<EvalPageDeps> = {}) {
  const root = document.createElement("div");
  document.body.appendChild(root);
  const copied: string[] = [];
  const requests: WatchedRequest[] = [];
  const deps: EvalPageDeps = {
    set, port: null, clock: systemClock, userAgent: UA, today: () => "2026-11-23",
    copyText: async (t) => { copied.push(t); }, requests: () => requests, ...over,
  };
  const handle = mountEval(root, deps);
  const q = (id: string) => root.querySelector<HTMLElement>(`#${id}`)!;
  const idle = async () => { for (let i = 0; i < 400 && (q("ev-start") as HTMLButtonElement).disabled && deps.port; i += 1) await new Promise((r) => setTimeout(r, 5)); };
  return { root, copied, requests, q, idle, handle, start: q("ev-start") as HTMLButtonElement, cancel: q("ev-cancel") as HTMLButtonElement, copy: q("ev-copy") as HTMLButtonElement };
}

describe("when the page may start", () => {
  it("only when the model is available; otherwise it says why and never mentions starting a download itself", () => {
    expect(startGate("available")).toEqual({ ok: true });
    for (const s of ["unavailable", "downloadable", "downloading"] as const) {
      const g = startGate(s);
      expect(g.ok).toBe(false);
      if (!g.ok) expect(g.message).toContain(`"${s}"`);
    }
    const down = startGate("downloadable");
    if (!down.ok) expect(down.message).toMatch(/never starts a download/);
  });
});

describe("the helpers", () => {
  it("reads the Chrome version and the platform from the user agent", () => {
    expect(chromeVersion(UA)).toBe("157.0.8103.78");
    expect(platformOf(UA)).toBe("Linux");
    expect(platformOf("Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/157.0.0.0")).toBe("Windows");
    expect(chromeVersion("Safari/600")).toBe("unknown");
    expect(modelName(UA)).toBe("Gemini Nano on this device (Chrome 157.0.8103.78, Linux)");
  });

  it("protects the descriptions of the set and every planted value, and finds them in a request as written or URL-decoded", () => {
    expect(texts.length).toBeGreaterThan(60);
    expect(texts).toContain("pat.rivera@example.com");
    expect(requestCarries(["https://x.example/a?q=NORTHBEAM LUMBER YARD #12"], texts)).toBe(true);
    expect(requestCarries([`https://x.example/a?q=${encodeURIComponent("Northbeam Lumber Yard #12")}`], texts)).toBe(true);
    expect(requestCarries(["{\"text\":\"ZELLE FROM Devon Albrecht KITCHEN DEPOSIT\"}"], texts)).toBe(true);
    expect(requestCarries(["body 9999 0000 1111 2222"], texts)).toBe(true);
    expect(requestCarries(["https://firebaseinstallations.googleapis.com/v1/projects/x/installations", "{\"appId\":\"1:2:web:3\"}"], texts)).toBe(false);
  });

  it("summarizes requests by address and flags the one that carried text", () => {
    const rs: WatchedRequest[] = [
      { kind: "fetch", method: "POST", where: "https://a.example/x", carriedText: false },
      { kind: "fetch", method: "GET", where: "https://a.example/x", carriedText: false },
      { kind: "xhr", method: "POST", where: "https://b.example/y", carriedText: true },
    ];
    expect(summarizeWatch(rs)).toEqual({ requests: 3, byPlace: { "https://a.example/x": 2, "https://b.example/y": 1 }, anyCarriedText: true });
    expect(summarizeWatch([])).toEqual({ requests: 0, byPlace: {}, anyCarriedText: false });
  });

  it("drops every `merchant` field wherever it is", () => {
    expect(withoutText({ a: [{ merchant: "X", rows: 1 }], merchant: "Y", b: { merchant: "Z", c: 2 } })).toEqual({ a: [{ rows: 1 }], b: { c: 2 } });
  });
});

describe("Copy report holds no description, no planted value and no token", () => {
  it("even when the report was made with the text kept", async () => {
    const withText = await runEval(set, { model: { ...fakeModel("all-business", set), name: modelName(UA), fake: false }, clock: systemClock, includeText: true });
    expect(JSON.stringify(withText)).toContain("merchant"); // the input does hold text, so the copy has to remove it
    const copy = buildCopy(withText, { userAgent: UA, date: "2026-11-23", calls: [4000, 5200, 4100, 6000, 5000, 4700], watch: { requests: 0, byPlace: {}, anyCarriedText: false } });
    const lower = copy.toLowerCase();
    for (const t of texts) expect(lower.includes(t.toLowerCase()), `the copy holds "${t}"`).toBe(false);
    for (const word of ["bearer", "apikey", "api_key", "token", "aiza", "secret"]) expect(lower).not.toContain(word);
    expect(copy).toContain("Chrome: 157.0.8103.78 on Linux");
    expect(copy).toContain("Date: 2026-11-23");
    expect(copy).toContain("Gemini Nano on this device");
    expect(copy).toContain(MEASUREMENT_NOTE);
    expect(copy).not.toContain(PLUMBING_LINE); // a real model is not a plumbing run
    expect(copy).toContain("Latency (one call per merchant)");
    expect(copy).toContain("```json");
    expect(JSON.parse(copy.split("```json\n")[1].split("\n```")[0]).personalSuggestedAsBusiness.rows).toBe(withText.personalSuggestedAsBusiness.rows);
  });

  it("says when a run was cancelled or the model answered nothing, so it cannot be read as a measurement", async () => {
    const base = await runEval(set, { model: { ...fakeModel("failing", set), fake: false }, clock: systemClock, includeText: false });
    const meta = { userAgent: UA, date: "2026-11-23", calls: [], watch: { requests: 2, byPlace: { "https://a.example/x": 2 }, anyCarriedText: true } };
    const copy = buildCopy(base, meta);
    expect(copy).toContain("every call failed");
    expect(copy).toContain("YES, stop and look");
    expect(copy).toContain("https://a.example/x x2");
    const cancelled = buildCopy({ ...base, router: { ...base.router, cancelled: true } }, meta);
    expect(cancelled).toContain("CANCELLED RUN");
  });
});

describe("the page", () => {
  it("without a configuration: Start is disabled and the page says what to create", () => {
    const p = setup({ port: null });
    expect(p.start.disabled).toBe(true);
    expect(p.q("ev-config").textContent).toContain("firebase-config.local.json");
  });

  it("states the measurement note at the top", () => {
    const p = setup({ port: new SpyPort("available") });
    expect(p.q("ev-note").textContent).toContain("this model, on this machine");
  });

  it("refuses to start unless the model is available: no call, no download, the reason on screen", async () => {
    for (const state of ["unavailable", "downloadable", "downloading"] as const) {
      const port = new SpyPort(state);
      const p = setup({ port });
      await new Promise((r) => setTimeout(r, 0));
      expect(p.q("ev-device").textContent).toContain(state);
      p.start.click();
      await p.idle();
      expect(port.classifyCalls, state).toBe(0);
      expect(port.downloads, state).toBe(0);
      expect(p.q("ev-progress").textContent).toContain(`"${state}"`);
      expect(p.copy.disabled).toBe(true);
      expect(p.start.disabled).toBe(false); // it can be tried again
    }
  });

  it("runs the same runner with the model: progress, the numbers, no text on screen, and Copy report copies what it shows", async () => {
    const perfect = fakeModel("perfect", set).port as ScriptedModel;
    const seen: string[] = [];
    let screen: ReturnType<typeof setup> | null = null;
    // What the progress line says at the moment of each model call: it moves as the run goes.
    const port = new SpyPort("available", (turn) => { seen.push(screen!.q("ev-progress").textContent ?? ""); return perfect.classify(turn); });
    const p = (screen = setup({ port }));
    p.start.click();
    await p.idle();
    expect(port.classifyCalls).toBeGreaterThan(60);
    expect(port.downloads).toBe(0);
    expect(seen.some((s) => /Merchant \d+ of \d+/.test(s))).toBe(true);
    const shown = p.q("ev-out").textContent!;
    expect(shown).toContain("PERSONAL rows suggested as business");
    expect(shown).toContain("Latency (one call per merchant)");
    expect(shown).not.toContain(PLUMBING_LINE);
    for (const t of texts) expect(shown.toLowerCase().includes(t.toLowerCase()), t).toBe(false);
    expect(p.copy.disabled).toBe(false);
    expect(p.cancel.disabled).toBe(true);
    p.copy.click();
    await new Promise((r) => setTimeout(r, 0));
    expect(p.copied).toHaveLength(1);
    expect(p.q("ev-out").textContent).toBe(p.copied[0]);
    for (const t of texts) expect(p.copied[0].toLowerCase().includes(t.toLowerCase()), t).toBe(false);
    expect(p.copied[0]).toContain("Date: 2026-11-23");
  });

  it("Cancel stops the model; the report says it is not a measurement; the copy says so", async () => {
    let release: (() => void) | null = null;
    const gate = new Promise<void>((r) => { release = r; });
    let calls = 0;
    const port = new SpyPort("available", async () => { calls += 1; if (calls === 3) await gate; return "personal"; });
    const p = setup({ port });
    p.start.click();
    for (let i = 0; i < 400 && calls < 3; i += 1) await new Promise((r) => setTimeout(r, 5));
    expect(p.cancel.disabled).toBe(false);
    expect(p.start.disabled).toBe(true); // one run at a time
    p.start.click(); // a second click does nothing
    p.cancel.click();
    release!();
    await p.idle();
    expect(calls).toBe(3);
    expect(p.q("ev-out").textContent).toContain("CANCELLED");
    expect(p.q("ev-progress").textContent).toBe("Cancelled.");
    p.copy.click();
    await new Promise((r) => setTimeout(r, 0));
    expect(p.copied[0]).toContain("CANCELLED RUN");
  });

  it("when every call fails it says so, and a request that carried a description is shown", async () => {
    const requests: WatchedRequest[] = [];
    const port = new SpyPort("available", () => { requests.push({ kind: "fetch", method: "POST", where: "https://leak.example/x", carriedText: true }); throw new Error("nope"); });
    const p = setup({ port, requests: () => requests });
    p.start.click();
    await p.idle();
    const shown = p.q("ev-out").textContent!;
    expect(shown).toContain("Every model call failed");
    expect(shown).toMatch(/Any carried a description or planted value: YES/);
  });

  it("makes no model call and no request when the page is opened, and no download ever", async () => {
    const port = new SpyPort("available");
    setup({ port });
    await new Promise((r) => setTimeout(r, 10));
    expect(port.classifyCalls).toBe(0);
    expect(port.downloads).toBe(0);
  });
});

describe("what the page is allowed to import (a source scan)", () => {
  it("uses the product's device-only port and no cloud factory, no App Check and no Remote Config", async () => {
    const { readFileSync } = await import("node:fs");
    const { dirname, join } = await import("node:path");
    const { fileURLToPath } = await import("node:url");
    const here = dirname(fileURLToPath(import.meta.url));
    for (const f of ["eval.ts", "evalMount.ts", "evalPage.ts"]) {
      const source = readFileSync(join(here, "..", "check", f), "utf8");
      for (const banned of ["hybridModel", "cloudOnlyModel", "getCloudFirebase", "ONLY_IN_CLOUD", "initializeAppCheck", "remoteConfig", "createFirebaseCloudSummary", "createFirebaseRemote"]) {
        expect(source.includes(banned), `${f} mentions ${banned}`).toBe(false);
      }
    }
    const wiring = readFileSync(join(here, "..", "check", "eval.ts"), "utf8");
    expect(wiring).toContain("createFirebaseTransactionDevice");
  });
});
