// @vitest-environment node
// The summary port over the SDK: which model is built, whether App Check starts, and how `inferenceSource` becomes the source shown.
import { beforeEach, describe, expect, it, vi } from "vitest";
const order: string[] = [];
const getGenerativeModel = vi.fn();
vi.mock("firebase/ai", () => ({
  getGenerativeModel: (ai: unknown, params: unknown) => getGenerativeModel(ai, params),
  InferenceMode: { ONLY_ON_DEVICE: "only_on_device", PREFER_ON_DEVICE: "prefer_on_device" },
  getAI: vi.fn(() => { order.push("getAI"); return { fake: "ai" }; }),
  GoogleAIBackend: class {},
}));
vi.mock("firebase/app", () => ({ initializeApp: (_c: unknown, name?: string) => { order.push(`initializeApp:${name ?? "default"}`); return { fake: "app" }; } }));
vi.mock("../src/firebase/appCheck", () => ({ activateAppCheck: vi.fn(async () => { order.push("appCheck"); return async () => { order.push("token"); }; }) }));
import { parseConfig } from "../src/config";
import { createFirebaseSummarizer } from "../src/firebase/summarizer";
import { resetFirebaseForTests } from "../src/firebase/lazy";
const cfg = parseConfig({ firebase: { apiKey: "k", authDomain: "a", projectId: "p", storageBucket: "b", messagingSenderId: "m", appId: "i" }, appCheck: { provider: "debug" } });
if (!cfg.ok) throw new Error("config");
const answer = (source: string, text = "A note.") => ({ generateContent: async () => ({ response: { inferenceSource: source, text: () => text } }) });
beforeEach(() => { order.length = 0; vi.clearAllMocks(); resetFirebaseForTests(); });

describe("the Firebase summary port", () => {
  it("a device request builds the device-only model, starts no App Check and reports the device", async () => {
    getGenerativeModel.mockReturnValue(answer("on_device"));
    const out = await createFirebaseSummarizer(cfg.config).summarize({ mode: "device" }, "turn", "instruction");
    expect(out).toEqual({ text: "A note.", ranOn: "device" });
    const params = getGenerativeModel.mock.calls[0][1] as any;
    expect(params.mode).toBe("only_on_device");
    expect(params.inCloudParams).toBeUndefined();
    expect(order).toEqual(["initializeApp:default", "getAI"]); // no App Check, no cloud app
  });
  it("a device request answered from the cloud is refused", async () => {
    getGenerativeModel.mockReturnValue(answer("in_cloud"));
    await expect(createFirebaseSummarizer(cfg.config).summarize({ mode: "device" }, "t", "i")).rejects.toThrow();
  });
  it("a cloud request starts App Check first, then the hybrid model with the given cloud model id", async () => {
    getGenerativeModel.mockReturnValue(answer("in_cloud"));
    const out = await createFirebaseSummarizer(cfg.config).summarize({ mode: "cloud", modelId: "gemini-3.5-flash-lite" }, "t", "i");
    expect(out.ranOn).toBe("cloud");
    expect(order).toEqual(["initializeApp:cloud", "appCheck", "token", "getAI"]);
    const params = getGenerativeModel.mock.calls[0][1] as any;
    expect(params.mode).toBe("prefer_on_device");
    expect(params.inCloudParams.model).toBe("gemini-3.5-flash-lite");
  });
  it("the source shown is the SDK's inferenceSource, whatever was asked", async () => {
    const port = createFirebaseSummarizer(cfg.config);
    getGenerativeModel.mockReturnValue(answer("on_device"));
    expect((await port.summarize({ mode: "cloud", modelId: "gemini-x" }, "t", "i")).ranOn).toBe("device");
    getGenerativeModel.mockReturnValue(answer("something-else"));
    await expect(port.summarize({ mode: "cloud", modelId: "gemini-x" }, "t", "i")).rejects.toThrow();
  });
});
