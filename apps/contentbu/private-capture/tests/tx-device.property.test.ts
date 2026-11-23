// @vitest-environment jsdom
// business-data tasks 3.3 and 3.5: the device port over the (faked) Firebase SDK, and Properties B7 and B8a.
// Feature: business-data, Property B7 (only the device classifies)
// Feature: business-data, Property B8 (no request during classification, and no App Check or Remote Config loaded)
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
  throw new Error("Remote Config must not be loaded for a transactions classification.");
});
const initializeApp = vi.fn((_c: unknown, name?: string) => ({ fake: "app", name }));
vi.mock("firebase/app", () => ({ initializeApp: (c: unknown, n?: string) => initializeApp(c, n) }));
const getGenerativeModel = vi.fn();
const getAI = vi.fn(() => ({ fake: "ai" }));
vi.mock("firebase/ai", () => ({
  getGenerativeModel: (ai: unknown, params: unknown) => getGenerativeModel(ai, params),
  InferenceMode: { ONLY_ON_DEVICE: "only_on_device", PREFER_ON_DEVICE: "prefer_on_device" },
  getAI: () => getAI(),
  GoogleAIBackend: class {},
}));

import { parseConfig } from "../src/config";
import { createFirebaseTransactionDevice } from "../src/firebase/transactionDevice";
import { resetFirebaseForTests } from "../src/firebase/lazy";
import { classifyRows } from "../src/transactions/router";
import { applyDecisions, columnOf } from "../src/transactions/columns";
import { instruction, TX_CONSTRAINT } from "../src/transactions/prompt";
import { prepareRows } from "../src/transactions/rows";
import type { Raw } from "../src/transactions/types";
import { ManualClock, SpyNetwork } from "./fakes";

const FULL = {
  firebase: { apiKey: "k", authDomain: "a", projectId: "p", storageBucket: "b", messagingSenderId: "m", appId: "i" },
  appCheck: { provider: "debug", siteKey: "" },
  backendUrl: "",
};
const cfg = () => {
  const c = parseConfig(FULL);
  if (!c.ok) throw new Error("config");
  return c.config;
};
const net = new SpyNetwork();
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

describe("the transaction device port", () => {
  it("creating it, and the page opening, make no Firebase request and load nothing", async () => {
    createFirebaseTransactionDevice(cfg());
    await new Promise((r) => setTimeout(r, 0));
    expect(getAI).not.toHaveBeenCalled();
    expect(initializeApp).not.toHaveBeenCalled();
    expect(getGenerativeModel).not.toHaveBeenCalled();
    expect(net.calls).toEqual([]);
  });
  it("builds the device-only model once, with the instruction and the four-word constraint, and reuses it", async () => {
    getGenerativeModel.mockImplementation(() => ({ generateContent: async () => ({ response: { inferenceSource: "on_device", text: () => "personal" } }) }));
    const port = createFirebaseTransactionDevice(cfg());
    expect(await port.classify("turn one")).toBe("personal");
    expect(await port.classify("turn two")).toBe("personal");
    expect(getGenerativeModel).toHaveBeenCalledTimes(1);
    const params = getGenerativeModel.mock.calls[0][1] as { mode: string; onDeviceParams: { createOptions: { initialPrompts: { content: { value: string }[] }[] }; promptOptions: { responseConstraint: unknown } }; inCloudParams?: unknown };
    expect(params.mode).toBe("only_on_device");
    expect(params.inCloudParams).toBeUndefined();
    expect(params.onDeviceParams.createOptions.initialPrompts[0].content[0].value).toBe(instruction());
    expect(params.onDeviceParams.promptOptions.responseConstraint).toEqual(TX_CONSTRAINT);
  });
  it("the store rule is only in the prompt when it is asked for", async () => {
    getGenerativeModel.mockImplementation(() => ({ generateContent: async () => ({ response: { inferenceSource: "on_device", text: () => "mixed" } }) }));
    await createFirebaseTransactionDevice(cfg(), { storeRule: true }).classify("t");
    const params = getGenerativeModel.mock.calls[0][1] as { onDeviceParams: { createOptions: { initialPrompts: { content: { value: string }[] }[] } } };
    expect(params.onDeviceParams.createOptions.initialPrompts[0].content[0].value).toBe(instruction({ storeRule: true }));
  });
  it("refuses an answer that did not come from the device", async () => {
    getGenerativeModel.mockImplementation(() => ({ generateContent: async () => ({ response: { inferenceSource: "in_cloud", text: () => "business" } }) }));
    await expect(createFirebaseTransactionDevice(cfg()).classify("t")).rejects.toThrow(/device/);
  });
  it("a failed start can be retried by the next click", async () => {
    getGenerativeModel.mockImplementationOnce(() => { throw new Error("boom"); });
    const port = createFirebaseTransactionDevice(cfg());
    await expect(port.classify("t")).rejects.toThrow();
    getGenerativeModel.mockImplementation(() => ({ generateContent: async () => ({ response: { inferenceSource: "on_device", text: () => "unsure" } }) }));
    expect(await port.classify("t")).toBe("unsure");
  });
  it("downloading needs no App Check and no request of ours", async () => {
    getGenerativeModel.mockImplementation(() => ({ initializeDeviceModel: async (cb: (n: number) => void) => cb(1) }));
    await createFirebaseTransactionDevice(cfg()).download(() => {});
    expect(net.calls).toEqual([]);
    expect(loaded).toEqual({ appCheckModule: 0, appCheckSdk: 0 });
  });
});

describe("Property B7 and B8a: a transactions classification uses only the device, and makes no request", () => {
  const description = fc.oneof(
    fc.constantFrom("THE HOME DEPOT #0623 SAN JOSE CA", "NETFLIX.COM", "Zelle from Pat Lee", "GENERAL LIABILITY INSURANCE", "MYSTERY MERCHANT", "COLOR WORKS PAINT STORE"),
    fc.string({ minLength: 1, maxLength: 60 }).filter((t) => t.trim().length > 0),
  );
  it("whatever the descriptions, the answers and the line, nothing is requested, loaded or injected; only ONLY_ON_DEVICE is asked for; App Check never starts", async () => {
    await fc.assert(
      fc.asyncProperty(
        fc.array(description, { minLength: 1, maxLength: 6 }),
        fc.constantFrom('"business"', '"personal"', "mixed", "unsure", "nonsense"),
        fc.option(fc.string({ maxLength: 80 }), { nil: null }),
        async (descriptions, answer, line) => {
          net.calls.length = 0;
          added.length = 0;
          resetFirebaseForTests();
          getGenerativeModel.mockReset();
          getGenerativeModel.mockImplementation(() => ({ generateContent: async () => ({ response: { inferenceSource: "on_device", text: () => answer } }) }));
          const port = createFirebaseTransactionDevice(cfg());
          const device = { ...port, state: async () => "available" as const };
          const rows = prepareRows(descriptions.map((d, i) => ({ rowNumber: i + 2, date: "2026-01-05", cents: -1000 - i, raw: d as Raw })));
          const result = await classifyRows(rows, { model: device, clock: new ManualClock(), rules: {}, businessLine: line, useModel: true });
          await new Promise((r) => setTimeout(r, 0));
          expect(net.calls).toEqual([]);
          expect(added.filter((t) => ["script", "iframe", "link", "img", "style"].includes(t))).toEqual([]);
          expect(initializeAppCheck).not.toHaveBeenCalled();
          expect(loaded).toEqual({ appCheckModule: 0, appCheckSdk: 0 });
          for (const call of initializeApp.mock.calls) expect(call[1]).toBeUndefined();
          for (const call of getGenerativeModel.mock.calls) {
            const p = call[1] as { mode: string; inCloudParams?: unknown };
            expect(p.mode).toBe("only_on_device");
            expect(p.inCloudParams).toBeUndefined();
          }
          // Whatever the model said, only business rows (and none that failed) are in the Cloud_Column.
          for (const row of applyDecisions(rows, result.decisions)) if (columnOf(row) === "cloud") expect(row.label).toBe("business");
        },
      ),
      { numRuns: 100 },
    );
  });
  it("with the model unavailable, nothing is sent to any model and nothing is requested", async () => {
    const rows = prepareRows([{ rowNumber: 2, date: "2026-01-05", cents: -100, raw: "NETFLIX.COM" as Raw }]);
    const port = createFirebaseTransactionDevice(cfg());
    const result = await classifyRows(rows, { model: { ...port, state: async () => "unavailable" as const }, clock: new ManualClock(), rules: {}, businessLine: null, useModel: true });
    expect(getGenerativeModel).not.toHaveBeenCalled();
    expect(net.calls).toEqual([]);
    expect(result.decisions.get(rows[0].merchantKey)?.source).toBe("basic-rules");
  });
});
