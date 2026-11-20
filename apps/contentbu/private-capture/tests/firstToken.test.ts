import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ConfigError, FIRST_TOKEN_TIMEOUT_MS, NO_TOKEN_MESSAGE, requireFirstToken } from "../src/firebase/appCheckGuard";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("requireFirstToken (a cloud call waits for the first App Check token)", () => {
  it("passes with a token", async () => {
    await expect(requireFirstToken(async () => ({ token: "t" }))).resolves.toBeUndefined();
  });
  it("the SDK reports a failure as an error result with a placeholder token: that is a failure", async () => {
    await expect(requireFirstToken(async () => ({ token: "placeholder", error: new Error("x") }))).rejects.toThrow(NO_TOKEN_MESSAGE);
  });
  it("an empty token, no result and a throw are failures with the same plain message", async () => {
    await expect(requireFirstToken(async () => ({ token: "" }))).rejects.toThrow(ConfigError);
    await expect(requireFirstToken(async () => undefined as never)).rejects.toThrow(NO_TOKEN_MESSAGE);
    await expect(requireFirstToken(async () => { throw new Error("network detail that must not reach the owner"); })).rejects.toThrow(NO_TOKEN_MESSAGE);
  });
  it("a token that never arrives times out", async () => {
    const pending = requireFirstToken(() => new Promise(() => {}));
    const assertion = expect(pending).rejects.toThrow(NO_TOKEN_MESSAGE);
    await vi.advanceTimersByTimeAsync(FIRST_TOKEN_TIMEOUT_MS);
    await assertion;
  });
  it("the message has no internal word", () => {
    expect(NO_TOKEN_MESSAGE).not.toMatch(/app ?check|recaptcha|token|firebase/i);
  });
});
