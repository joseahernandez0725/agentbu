// @vitest-environment jsdom
// Feature: hybrid-capture, Property H7: Cloud off means cloud off
// The real ports (device, summarizer, Remote Config, lazy Firebase, models.ts) run over a faked SDK, so what is counted is what the
// code would ask the SDK to do. With the switch off (or never answered), nothing that can reach the cloud is built or started.
import fc from "fast-check";
import { beforeEach, describe, expect, it, vi } from "vitest";
const sdk = {
  models: [] as { mode: string; hasCloud: boolean }[],
  apps: [] as (string | undefined)[],
  appCheckLoads: 0, appCheckInits: 0, rcLoads: 0, rcFetches: 0, cloudCalls: 0,
  script: [] as ("ok" | "throw")[],
  calls: 0,
};
const reply = (text: string, source = "on_device") => ({ response: { inferenceSource: source, text: () => text } });
vi.mock("firebase/ai", () => ({
  InferenceMode: { ONLY_ON_DEVICE: "only_on_device", PREFER_ON_DEVICE: "prefer_on_device", PREFER_IN_CLOUD: "prefer_in_cloud", ONLY_IN_CLOUD: "only_in_cloud" },
  getAI: () => ({ fake: "ai" }),
  GoogleAIBackend: class {},
  getGenerativeModel: (_ai: unknown, params: { mode: string; inCloudParams?: unknown }) => {
    sdk.models.push({ mode: params.mode, hasCloud: params.inCloudParams !== undefined });
    return {
      generateContent: async (turn: string) => {
        if (params.mode !== "only_on_device") sdk.cloudCalls += 1; // anything that could reach the cloud
        if (turn.startsWith("Classify")) return reply("business");
        sdk.calls += 1;
        const step = sdk.script[Math.min(sdk.calls - 1, sdk.script.length - 1)];
        if (step === "throw") throw new Error("model failed");
        return reply("A note for the quote.");
      },
    };
  },
}));
vi.mock("firebase/app", () => ({ initializeApp: (_c: unknown, name?: string) => { sdk.apps.push(name); return { fake: "app" }; } }));
vi.mock("firebase/app-check", () => { sdk.appCheckLoads += 1; return { initializeAppCheck: () => { sdk.appCheckInits += 1; }, CustomProvider: class {}, ReCaptchaEnterpriseProvider: class {}, getToken: async () => ({ token: "t" }) }; });
vi.mock("firebase/remote-config", () => {
  sdk.rcLoads += 1;
  return {
    getRemoteConfig: () => ({ settings: {}, defaultConfig: {} }),
    fetchAndActivate: async () => { sdk.rcFetches += 1; return true; },
    getValue: (_rc: unknown, key: string) => ({ asString: () => (key === "cloud_summary_allowed" ? "true" : key === "model_name" ? "gemini-3.5-flash-lite" : "") }),
  };
});
import { parseConfig } from "../src/config";
import { createFirebaseDevice } from "../src/firebase/device";
import { resetFirebaseForTests } from "../src/firebase/lazy";
import { createFirebaseRemote } from "../src/firebase/remoteConfig";
import { createFirebaseSummarizer } from "../src/firebase/summarizer";
import { CaptureFlow } from "../src/flow";
import type { DeviceState } from "../src/types";
import { FakeUi, MemoryStorage, SpyNetwork } from "./fakes";

const parsed = parseConfig({ firebase: { apiKey: "k", authDomain: "a", projectId: "p", storageBucket: "b", messagingSenderId: "m", appId: "i" }, appCheck: { provider: "debug" } });
if (!parsed.ok) throw new Error("config");
const config = parsed.config;
const TEXT = "The supplier sent the quote and the invoice for 3 rooms on 12 Mar.";

async function run(state: DeviceState, consent: "on" | "off" | undefined, script: ("ok" | "throw")[], extra = "") {
  resetFirebaseForTests();
  sdk.models.length = 0; sdk.apps.length = 0; sdk.script = script; sdk.calls = 0; sdk.cloudCalls = 0;
  const before = { appCheckInits: sdk.appCheckInits, rcFetches: sdk.rcFetches };
  const storage = new MemoryStorage();
  if (consent) storage.set("pc.cloud", consent);
  const real = createFirebaseDevice(config);
  const flow = new CaptureFlow({
    device: { ...real, state: async () => state },
    ui: new FakeUi(),
    summary: { model: createFirebaseSummarizer(config), remote: createFirebaseRemote(config, 50), storage },
  });
  await flow.check(TEXT + extra);
  await flow.settled();
  return { flow, storage, before };
}

beforeEach(() => vi.clearAllMocks());

describe("H7: cloud off means cloud off", () => {
  it("with the switch off, nothing that can reach the cloud is built, started or called, in any state and after any failure", async () => {
    const stateArb = fc.constantFrom<DeviceState>("available", "downloadable", "downloading", "unavailable");
    const scriptArb = fc.array(fc.constantFrom<"ok" | "throw">("ok", "throw"), { minLength: 1, maxLength: 2 });
    const historyArb = fc.array(fc.constantFrom<"on" | "off" | undefined>("on", "off", undefined), { maxLength: 4 });
    await fc.assert(
      fc.asyncProperty(historyArb, fc.array(fc.tuple(stateArb, scriptArb), { minLength: 1, maxLength: 3 }), fc.string({ maxLength: 40 }), async (history, runs, extra) => {
        let consent: "on" | "off" | undefined;
        for (const toggle of history) consent = toggle; // the switch history; only the last answer counts
        for (const [state, script] of runs) {
          // A run with the switch on happens in between: it must not change what the runs with it off do.
          if (consent === "on") { await run(state, "on", script); consent = "off"; }
          const { flow, storage, before } = await run(state, "off", script, extra);
          expect(storage.get("pc.cloud")).toBe("off");
          expect(sdk.models.every((m) => m.mode === "only_on_device" && !m.hasCloud)).toBe(true); // hybridModel never constructed
          expect(sdk.cloudCalls).toBe(0);
          expect(sdk.apps.every((a) => a === undefined)).toBe(true); // the "cloud" app (App Check) never created
          expect(sdk.appCheckInits).toBe(before.appCheckInits);
          expect(sdk.rcFetches).toBe(before.rcFetches); // no Remote Config request either
          expect(flow.state.kind).toBe("review");
          const report = flow.modeReport()!;
          expect(["device", "original"]).toContain(report.summary);
          if (report.summary === "original") expect(flow.draft().note).toBe((TEXT + extra).trim());
        }
      }),
      { numRuns: 60 },
    );
  });
  it("never answered: the question comes first, and declining it still builds nothing that can reach the cloud", async () => {
    for (const state of ["unavailable", "downloadable", "downloading"] as const) {
      const base = sdk.appCheckInits;
      const baseFetches = sdk.rcFetches;
      const baseLoads = sdk.rcLoads;
      const net = new SpyNetwork();
      net.install();
      const added: string[] = [];
      const observer = new MutationObserver((rs) => rs.forEach((r) => r.addedNodes.forEach((n) => n instanceof Element && added.push(n.tagName))));
      observer.observe(document, { childList: true, subtree: true });
      const { flow } = await run(state, undefined, ["ok"]);
      observer.disconnect();
      net.uninstall();
      expect(flow.state).toEqual({ kind: "summarizing", asking: true });
      // Before the owner answers: no Remote Config, no Firebase app, no request to any host, nothing injected.
      expect(sdk.rcFetches).toBe(baseFetches);
      expect(sdk.rcLoads).toBe(baseLoads);
      expect(sdk.apps).toEqual([]);
      expect(net.calls).toEqual([]);
      expect(added.filter((t) => ["SCRIPT", "IFRAME", "LINK", "IMG"].includes(t))).toEqual([]);
      expect(sdk.calls).toBe(0);
      expect(sdk.cloudCalls).toBe(0);
      expect(sdk.models.filter((m) => m.hasCloud)).toEqual([]);
      flow.answerConsent(false);
      await flow.settled();
      expect(flow.state).toMatchObject({ kind: "review" });
      expect(sdk.models.filter((m) => m.hasCloud)).toEqual([]);
      expect(sdk.cloudCalls).toBe(0);
      expect(sdk.appCheckInits).toBe(base);
    }
  });
  it("sanity: with the switch on and the device not ready, the hybrid model and App Check do start (so the counters above can see them)", async () => {
    const { flow } = await run("unavailable", "on", ["ok"]);
    expect(sdk.models.some((m) => m.hasCloud && m.mode === "prefer_on_device")).toBe(true);
    expect(sdk.apps).toContain("cloud");
    expect(sdk.appCheckInits).toBeGreaterThan(0);
    expect(flow.state.kind).toBe("review");
  });
});
