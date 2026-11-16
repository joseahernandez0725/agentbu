// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";
const fetchAndActivate = vi.fn();
const values: Record<string, string> = {};
vi.mock("firebase/remote-config", () => ({
  getRemoteConfig: () => ({ settings: {}, defaultConfig: {} }),
  fetchAndActivate: (rc: unknown) => fetchAndActivate(rc),
  getValue: (_rc: unknown, key: string) => ({ asString: () => values[key] ?? "" }),
}));
vi.mock("firebase/app", () => ({ initializeApp: () => ({ fake: "app" }) }));
import { parseConfig } from "../src/config";
import { createFirebaseRemote, DEFAULT_CLOUD_MODEL, DEFAULT_REMOTE, MAX_INSTRUCTION_CHARS, resolveRemote, validInstructions, validModelId } from "../src/firebase/remoteConfig";
import { resetFirebaseForTests } from "../src/firebase/lazy";
import { DEFAULT_SUMMARY_INSTRUCTIONS } from "../src/summary/prompt";

const cfg = parseConfig({ firebase: { apiKey: "k", authDomain: "a", projectId: "p", storageBucket: "b", messagingSenderId: "m", appId: "i" }, appCheck: { provider: "debug" } });
if (!cfg.ok) throw new Error("config");
beforeEach(() => {
  vi.clearAllMocks();
  resetFirebaseForTests();
  for (const k of Object.keys(values)) delete values[k];
});

describe("Remote Config values", () => {
  it("the defaults fail closed and use the model chosen in task 1", () => {
    expect(DEFAULT_REMOTE).toEqual({ modelId: "gemini-3.5-flash-lite", instructions: DEFAULT_SUMMARY_INSTRUCTIONS, regionAllowed: false });
    expect(DEFAULT_CLOUD_MODEL).toBe("gemini-3.5-flash-lite");
  });
  it.each(["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-x"])("accepts the model id %s", (id) => expect(validModelId(id)).toBe(true));
  it.each(["", "GEMINI-3", "gpt-4", "gemini-", "gemini-3 5", `gemini-${"a".repeat(65)}`, "gemini-3/../x", 5, null, undefined])("rejects the model id %j", (id) => expect(validModelId(id)).toBe(false));
  it("instructions: non-empty and at most 2,000 characters", () => {
    expect(validInstructions("ok")).toBe(true);
    expect(validInstructions("a".repeat(MAX_INSTRUCTION_CHARS))).toBe(true);
    for (const bad of ["", "   ", "a".repeat(MAX_INSTRUCTION_CHARS + 1), 5, undefined]) expect(validInstructions(bad)).toBe(false);
  });
  it("invalid values become the defaults and the region needs exactly true", () => {
    expect(resolveRemote({ model_name: "gpt-4", summary_instructions: "", cloud_summary_allowed: "yes" })).toEqual(DEFAULT_REMOTE);
    expect(resolveRemote({ model_name: "gemini-3.8-flash", summary_instructions: "Be short.", cloud_summary_allowed: "true" })).toEqual({
      modelId: "gemini-3.8-flash", instructions: "Be short.", regionAllowed: true,
    });
    expect(resolveRemote({ cloud_summary_allowed: true }).regionAllowed).toBe(true);
    expect(resolveRemote({}).regionAllowed).toBe(false);
  });
});

describe("the Firebase Remote Config port", () => {
  it("reads and validates the fetched values", async () => {
    Object.assign(values, { model_name: "gemini-3.8-flash", summary_instructions: "Be literal.", cloud_summary_allowed: "true" });
    fetchAndActivate.mockResolvedValue(true);
    expect(await createFirebaseRemote(cfg.config).load()).toEqual({ modelId: "gemini-3.8-flash", instructions: "Be literal.", regionAllowed: true });
  });
  it("a failed fetch gives the defaults, never throws, and means no cloud", async () => {
    fetchAndActivate.mockRejectedValue(new Error("offline"));
    const remote = createFirebaseRemote(cfg.config);
    expect(await remote.load()).toEqual(DEFAULT_REMOTE);
    // A failure is not kept: the next load tries again.
    fetchAndActivate.mockResolvedValue(true);
    values.cloud_summary_allowed = "true";
    expect((await remote.load()).regionAllowed).toBe(true);
  });
  it("a slow fetch gives the defaults after the timeout", async () => {
    fetchAndActivate.mockReturnValue(new Promise(() => {}));
    expect(await createFirebaseRemote(cfg.config, 20).load()).toEqual(DEFAULT_REMOTE);
  });
  it("a successful fetch is kept for the page", async () => {
    values.cloud_summary_allowed = "true";
    fetchAndActivate.mockResolvedValue(true);
    const remote = createFirebaseRemote(cfg.config);
    await remote.load();
    await remote.load();
    expect(fetchAndActivate).toHaveBeenCalledTimes(1);
  });
});
