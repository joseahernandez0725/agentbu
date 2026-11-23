// @vitest-environment node
// business-data task 6A: the cloud summary port over Firebase AI Logic, with the SDK faked. No live call, no network.
import { beforeEach, describe, expect, it, vi } from "vitest";
const order: string[] = [];
let tokenError: Error | null = null;
let source = "in_cloud";
const generateContent = vi.fn(async (_turn: string) => { order.push("generate"); return { response: { inferenceSource: source, text: () => '{"sentences":["a","b","c"]}' } }; });
const getGenerativeModel = vi.fn((_ai: unknown, params: unknown) => { order.push("model"); return { params, generateContent }; });
vi.mock("firebase/ai", () => ({
  getGenerativeModel: (ai: unknown, params: unknown) => getGenerativeModel(ai, params),
  InferenceMode: { ONLY_ON_DEVICE: "only_on_device", PREFER_ON_DEVICE: "prefer_on_device", ONLY_IN_CLOUD: "only_in_cloud", PREFER_IN_CLOUD: "prefer_in_cloud" },
  getAI: vi.fn(() => { order.push("getAI"); return { fake: "ai" }; }),
  GoogleAIBackend: class {},
}));
vi.mock("firebase/app", () => ({ initializeApp: () => { order.push("initializeApp"); return { fake: "app" }; } }));
vi.mock("../src/firebase/appCheck", () => ({
  activateAppCheck: vi.fn(async () => { order.push("appCheck"); return async () => { order.push("token"); if (tokenError) throw tokenError; }; }),
}));
import { createFirebaseCloudSummary } from "../src/firebase/cloudSummary";
import { resetFirebaseForTests } from "../src/firebase/lazy";

const CFG = {
  firebase: { apiKey: "k", authDomain: "a", projectId: "p", storageBucket: "b", messagingSenderId: "m", appId: "i" },
  appCheck: { provider: "debug" as const, siteKey: "" },
  backendUrl: "",
};
const REQUEST = { modelId: "gemini-test", instruction: "the fixed instruction", turn: "the turn" };
beforeEach(() => { tokenError = null; source = "in_cloud"; order.length = 0; vi.clearAllMocks(); resetFirebaseForTests(); });

describe("the cloud summary port", () => {
  it("creating it loads nothing and makes no request", () => {
    createFirebaseCloudSummary(CFG);
    expect(order).toEqual([]);
    expect(getGenerativeModel).not.toHaveBeenCalled();
  });
  it("App Check starts first and the first token comes before the AI service and the model, then one call", async () => {
    const result = await createFirebaseCloudSummary(CFG).summarize(REQUEST);
    expect(order).toEqual(["initializeApp", "appCheck", "token", "getAI", "model", "generate"]);
    expect(generateContent).toHaveBeenCalledTimes(1);
    expect(generateContent).toHaveBeenCalledWith("the turn");
    expect(result.text).toBe('{"sentences":["a","b","c"]}');
  });
  it("is the cloud-only mode with no device parameters, the given model id and instruction, and a JSON answer with one key", async () => {
    await createFirebaseCloudSummary(CFG).summarize(REQUEST);
    const params = getGenerativeModel.mock.calls[0][1] as any;
    expect(params.mode).toBe("only_in_cloud");
    expect(params.onDeviceParams).toBeUndefined();
    expect(params.inCloudParams.model).toBe("gemini-test");
    expect(params.inCloudParams.systemInstruction).toBe("the fixed instruction");
    const cfg = params.inCloudParams.generationConfig;
    expect(cfg.responseMimeType).toBe("application/json");
    expect(Object.keys(cfg.responseSchema.properties)).toEqual(["sentences"]);
    expect(cfg.responseSchema.properties.sentences).toMatchObject({ type: "array", minItems: 3, maxItems: 5 });
    expect(cfg.responseSchema.required).toEqual(["sentences"]);
  });
  it("with no App Check token there is no AI service, no model and no call", async () => {
    tokenError = new Error("no token");
    await expect(createFirebaseCloudSummary(CFG).summarize(REQUEST)).rejects.toThrow("no token");
    expect(order).toEqual(["initializeApp", "appCheck", "token"]);
    expect(getGenerativeModel).not.toHaveBeenCalled();
    expect(generateContent).not.toHaveBeenCalled();
  });
  it("an answer that did not come from the cloud is refused", async () => {
    source = "on_device";
    await expect(createFirebaseCloudSummary(CFG).summarize(REQUEST)).rejects.toThrow(/cloud/);
  });
  it("makes exactly one request per summarize, with nothing but the turn", async () => {
    const port = createFirebaseCloudSummary(CFG);
    await port.summarize(REQUEST);
    await port.summarize({ ...REQUEST, turn: "another turn" });
    expect(generateContent.mock.calls.map((c) => c[0])).toEqual(["the turn", "another turn"]);
    for (const c of generateContent.mock.calls) expect(c).toHaveLength(1);
  });
});
