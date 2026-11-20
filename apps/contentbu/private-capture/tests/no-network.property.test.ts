// @vitest-environment jsdom
// Feature: hybrid-capture, Property H8: an on-device classification makes no network request of any kind.
// Found at the task 5 checkpoint: the first Check loaded App Check and a reCAPTCHA script from google.com. Nothing carried the text,
// but the screen says "It does not go online", so the on-device path must not touch the network at all.
import fc from "fast-check";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
const loaded = { appCheckModule: 0, appCheckSdk: 0 };
const initializeAppCheck = vi.fn();
vi.mock("firebase/app-check", () => {
  loaded.appCheckSdk += 1;
  return { initializeAppCheck: (...a: unknown[]) => initializeAppCheck(...a), CustomProvider: class {}, ReCaptchaEnterpriseProvider: class {}, getToken: async () => ({ token: "t" }) };
});
vi.mock("../src/firebase/appCheck", async (importOriginal) => {
  loaded.appCheckModule += 1;
  return importOriginal();
});
vi.mock("firebase/remote-config", () => {
  throw new Error("Remote Config must not be loaded for an on-device classification.");
});
const initializeApp = vi.fn((_c: unknown, name?: string) => ({ fake: "app", name }));
vi.mock("firebase/app", () => ({ initializeApp: (c: unknown, n?: string) => initializeApp(c, n) }));
const getGenerativeModel = vi.fn();
vi.mock("firebase/ai", () => ({
  getGenerativeModel: (ai: unknown, params: unknown) => getGenerativeModel(ai, params),
  InferenceMode: { ONLY_ON_DEVICE: "only_on_device", PREFER_ON_DEVICE: "prefer_on_device" },
  getAI: vi.fn(() => ({ fake: "ai" })),
  GoogleAIBackend: class {},
}));
import { parseConfig } from "../src/config";
import { createFirebaseDevice } from "../src/firebase/device";
import { resetFirebaseForTests } from "../src/firebase/lazy";
import { CaptureFlow } from "../src/flow";
import { FakeUi, SpyNetwork } from "./fakes";
const net = new SpyNetwork();
const FULL = {
  firebase: { apiKey: "k", authDomain: "a", projectId: "p", storageBucket: "b", messagingSenderId: "m", appId: "i" },
  appCheck: { provider: "debug", siteKey: "" },
  backendUrl: "",
};
const added: string[] = [];
let observer: MutationObserver;
beforeEach(() => {
  net.install();
  added.length = 0;
  observer = new MutationObserver((records) => {
    for (const r of records) for (const n of r.addedNodes) if (n instanceof Element) added.push(n.tagName.toLowerCase());
  });
  observer.observe(document, { childList: true, subtree: true });
  resetFirebaseForTests();
  vi.clearAllMocks();
  loaded.appCheckModule = 0;
  loaded.appCheckSdk = 0;
});
afterEach(() => {
  observer.disconnect();
  net.uninstall();
});
const available = () => ({ state: async () => "available" as const });
describe("H8: an on-device classification makes no network request of any kind", () => {
  it("whatever the text and the verdict, nothing is requested, loaded or injected, and App Check is never started", async () => {
    const cfg = parseConfig(FULL);
    if (!cfg.ok) throw new Error("config");
    await fc.assert(
      fc.asyncProperty(
        fc.string({ minLength: 1, maxLength: 300 }).filter((t) => t.trim().length > 0),
        fc.constantFrom('"business"', '"personal"', "business", "personal"),
        async (text, answer) => {
          net.calls.length = 0;
          added.length = 0;
          resetFirebaseForTests();
          getGenerativeModel.mockImplementation(() => ({
            generateContent: async () => ({ response: { inferenceSource: "on_device", text: () => answer } }),
          }));
          const real = createFirebaseDevice(cfg.config);
          // Detection is the browser's own LanguageModel; the SDK path is what the property is about.
          const device = { ...real, state: available().state };
          const flow = new CaptureFlow({ device, ui: new FakeUi() });
          await flow.check(text);
          await new Promise((r) => setTimeout(r, 0));
          expect(flow.modeReport()?.filter).toBe("device-model");
          expect(net.calls).toEqual([]);
          expect(added.filter((t) => ["script", "iframe", "link", "img", "style"].includes(t))).toEqual([]);
          expect(initializeAppCheck).not.toHaveBeenCalled();
          expect(loaded).toEqual({ appCheckModule: 0, appCheckSdk: 0 });
          // The only app created is the default one; the "cloud" app (which carries App Check) is never created.
          for (const call of initializeApp.mock.calls) expect(call[1]).toBeUndefined();
        },
      ),
      { numRuns: 100 },
    );
  });
  it("downloading the device model also needs no App Check", async () => {
    const cfg = parseConfig(FULL);
    if (!cfg.ok) throw new Error("config");
    getGenerativeModel.mockImplementation(() => ({ initializeDeviceModel: async (cb: (n: number) => void) => cb(1) }));
    await createFirebaseDevice(cfg.config).download(() => {});
    expect(net.calls).toEqual([]);
    expect(loaded).toEqual({ appCheckModule: 0, appCheckSdk: 0 });
  });
});
