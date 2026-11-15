import type { DeviceState } from "../types";

/** What we ask Chrome for: text only, English and Spanish (the SDK's own default also asks for an image). */
export const DEVICE_OPTIONS = {
  expectedInputs: [{ type: "text", languages: ["en", "es"] }],
  expectedOutputs: [{ type: "text", languages: ["en"] }],
} as const;

interface LanguageModelLike {
  availability(options?: unknown): Promise<string>;
}

const STATES: readonly DeviceState[] = ["available", "downloadable", "downloading", "unavailable"];

/**
 * The Device_State. `unavailable` when `LanguageModel` does not exist, when it throws, or when it says something
 * unexpected. Detection calls no network and sends no text. It does not use any language error to decide anything
 * (the real check saw a language reported unavailable that the model still answered).
 */
export async function detectDeviceState(
  languageModel: LanguageModelLike | undefined = (globalThis as { LanguageModel?: LanguageModelLike }).LanguageModel,
): Promise<DeviceState> {
  if (!languageModel || typeof languageModel.availability !== "function") return "unavailable";
  try {
    const answer = await languageModel.availability(DEVICE_OPTIONS);
    return (STATES as readonly string[]).includes(answer) ? (answer as DeviceState) : "unavailable";
  } catch {
    return "unavailable";
  }
}
