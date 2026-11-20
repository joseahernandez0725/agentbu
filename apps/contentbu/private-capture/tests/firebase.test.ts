// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";

const order: string[] = [];
let tokenError: Error | null = null;
const getGenerativeModel = vi.fn((_ai: unknown, params: unknown) => ({ params }));
vi.mock("firebase/ai", () => ({
  getGenerativeModel: (ai: unknown, params: unknown) => getGenerativeModel(ai, params),
  InferenceMode: { ONLY_ON_DEVICE: "only_on_device", PREFER_ON_DEVICE: "prefer_on_device", ONLY_IN_CLOUD: "only_in_cloud", PREFER_IN_CLOUD: "prefer_in_cloud" },
  getAI: vi.fn(() => { order.push("getAI"); return { fake: "ai" }; }),
  GoogleAIBackend: class {},
}));
const initializeApp = vi.fn(() => { order.push("initializeApp"); return { fake: "app" }; });
vi.mock("firebase/app", () => ({ initializeApp: () => initializeApp() }));
vi.mock("../src/firebase/appCheck", () => ({ activateAppCheck: vi.fn(async () => { order.push("appCheck"); return async () => { order.push("token"); if (tokenError) throw tokenError; }; }) }));

import { parseConfig } from "../src/config";
import { assertAppCheckAllowed, ConfigError } from "../src/firebase/appCheckGuard";
import { createFirebaseDevice } from "../src/firebase/device";
import { getCloudFirebase, getFirebase, resetFirebaseForTests } from "../src/firebase/lazy";
import { deviceOnlyModel, hybridModel } from "../src/firebase/models";
import { CaptureFlow } from "../src/index";
import { FakeDeviceModel, FakeUi } from "./fakes";

const FULL = {
  firebase: { apiKey: "k", authDomain: "a", projectId: "p", storageBucket: "b", messagingSenderId: "m", appId: "i" },
  appCheck: { provider: "debug", siteKey: "" },
  backendUrl: "http://localhost:8101",
};

beforeEach(() => { tokenError = null; order.length = 0; vi.clearAllMocks(); resetFirebaseForTests(); });

describe("configuration", () => {
  it("accepts a full configuration", () => {
    expect(parseConfig(FULL)).toMatchObject({ ok: true });
  });
  it.each([undefined, null, {}, { firebase: {} }, { firebase: { apiKey: "", projectId: "", appId: "" } }, "text", 5])(
    "a missing or empty configuration (%j) is a plain not-configured result, not an exception",
    (raw) => {
      const r = parseConfig(raw);
      expect(r.ok).toBe(false);
    },
  );
  it("rejects an unknown provider and a backend that is not http(s)", () => {
    expect(parseConfig({ ...FULL, appCheck: { provider: "x", siteKey: "" } }).ok).toBe(false);
    expect(parseConfig({ ...FULL, backendUrl: "ftp://x" }).ok).toBe(false);
  });
});

describe("App Check provider guard", () => {
  it("the debug provider runs on localhost only", () => {
    expect(() => assertAppCheckAllowed("debug", "localhost")).not.toThrow();
    expect(() => assertAppCheckAllowed("debug", "127.0.0.1")).not.toThrow();
    expect(() => assertAppCheckAllowed("debug", "contentbu-73210.web.app")).toThrow(ConfigError);
    expect(() => assertAppCheckAllowed("debug", "evil.localhost.example.com")).toThrow(ConfigError);
  });
  it("reCAPTCHA needs a site key; an unknown provider is refused", () => {
    expect(() => assertAppCheckAllowed("recaptcha-enterprise", "x.web.app", "")).toThrow(ConfigError);
    expect(() => assertAppCheckAllowed("recaptcha-enterprise", "x.web.app", "key")).not.toThrow();
    expect(() => assertAppCheckAllowed("custom", "localhost")).toThrow(ConfigError);
  });
});

describe("model factories", () => {
  it("deviceOnlyModel is ONLY_ON_DEVICE with no cloud parameters and a device constraint", () => {
    deviceOnlyModel({} as never, { systemInstruction: "sys", responseConstraint: { enum: ["a"] } });
    const params = getGenerativeModel.mock.calls[0][1] as any;
    expect(params.mode).toBe("only_on_device");
    expect(params.inCloudParams).toBeUndefined();
    expect(params.onDeviceParams.promptOptions.responseConstraint).toEqual({ enum: ["a"] });
    expect(JSON.stringify(params.onDeviceParams.createOptions)).not.toContain("image");
    expect(params.onDeviceParams.createOptions.expectedInputs[0].languages).toEqual(["en", "es"]);
  });
  it("hybridModel is PREFER_ON_DEVICE with the given cloud model", () => {
    hybridModel({} as never, { cloudModel: "gemini-3.5-flash-lite", systemInstruction: "sys" });
    const params = getGenerativeModel.mock.calls[0][1] as any;
    expect(params.mode).toBe("prefer_on_device");
    expect(params.inCloudParams.model).toBe("gemini-3.5-flash-lite");
  });
});

describe("lazy Firebase", () => {
  it("opening the page and checking a text without the device model makes no Firebase request", async () => {
    const flow = new CaptureFlow({ device: new FakeDeviceModel("unavailable"), ui: new FakeUi() });
    await flow.check("Interesting article about birds");
    expect(initializeApp).not.toHaveBeenCalled();
    expect(order).toEqual([]);
  });

  it("the device-only service starts with no App Check, and only once", async () => {
    const cfg = parseConfig(FULL);
    if (!cfg.ok) throw new Error("config");
    await Promise.all([getFirebase(cfg.config), getFirebase(cfg.config)]);
    expect(order).toEqual(["initializeApp", "getAI"]);
  });
  it("the cloud service starts in a fixed order: app, App Check, first token, then AI; and only once", async () => {
    const cfg = parseConfig(FULL);
    if (!cfg.ok) throw new Error("config");
    await Promise.all([getCloudFirebase(cfg.config), getCloudFirebase(cfg.config)]);
    expect(order).toEqual(["initializeApp", "appCheck", "token", "getAI"]);
  });
  it("no cloud AI service is created without an App Check token, and the next click may retry", async () => {
    const cfg = parseConfig(FULL);
    if (!cfg.ok) throw new Error("config");
    tokenError = new ConfigError("no token");
    await expect(getCloudFirebase(cfg.config)).rejects.toThrow(ConfigError);
    expect(order).toEqual(["initializeApp", "appCheck", "token"]); // never "getAI"
    tokenError = null;
    order.length = 0;
    await getCloudFirebase(cfg.config);
    expect(order).toEqual(["initializeApp", "appCheck", "token", "getAI"]);
  });
  it("the device port builds the device-only model and refuses an answer that is not from the device", async () => {
    const cfg = parseConfig(FULL);
    if (!cfg.ok) throw new Error("config");
    const device = createFirebaseDevice(cfg.config);
    const answer = (source: string) => ({ response: { inferenceSource: source, text: () => "business" } });
    const generateContent = vi.fn(async () => answer("on_device"));
    getGenerativeModel.mockImplementation(() => ({ generateContent, initializeDeviceModel: vi.fn(async (cb: (n: number) => void) => cb(1)) }) as never);
    expect(await device.classify("turn")).toBe("business");
    expect((getGenerativeModel.mock.calls[0][1] as any).mode).toBe("only_on_device");
    generateContent.mockResolvedValueOnce(answer("in_cloud"));
    await expect(device.classify("turn")).rejects.toThrow();
    const progress: number[] = [];
    await device.download((n) => progress.push(n));
    expect(progress).toEqual([1]);
    expect(getGenerativeModel).toHaveBeenCalledTimes(1); // one memoised model
  });
});
