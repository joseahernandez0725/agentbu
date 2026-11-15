import type { DeviceModelPort } from "../ports";
import { buildUserTurn } from "./prompt";

/** The model failed, hung or answered something that is not one of the two words. It is never read as `business`. */
export class ModelFailure extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ModelFailure";
  }
}

export const CLASSIFY_TIMEOUT_MS = 20_000;

/**
 * Exactly `business` or `personal`: either the bare word, or that word as a JSON string (Chrome's constrained output may
 * come quoted). Anything else (extra words, another case, an object, an empty string) is a model failure.
 */
export function parseVerdict(answer: unknown): "business" | "personal" {
  if (typeof answer !== "string") throw new ModelFailure("The model returned no text.");
  let word = answer.trim();
  if (word.startsWith('"')) {
    try {
      const parsed: unknown = JSON.parse(word);
      if (typeof parsed === "string") word = parsed;
    } catch {
      /* falls through to the strict check */
    }
  }
  if (word === "business" || word === "personal") return word;
  throw new ModelFailure("The model's answer was not one of the two expected words.");
}

/** Ask the device model. Only `ONLY_ON_DEVICE` is ever behind the port. Times out (default 20 s). */
export async function classifyOnDevice(
  device: DeviceModelPort,
  text: string,
  options: { timeoutMs?: number; marker?: string } = {},
): Promise<"business" | "personal"> {
  const timeoutMs = options.timeoutMs ?? CLASSIFY_TIMEOUT_MS;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new ModelFailure("The model took too long.")), timeoutMs);
  });
  try {
    const answer = await Promise.race([device.classify(buildUserTurn(text, options.marker)), timeout]);
    return parseVerdict(answer);
  } catch (error) {
    if (error instanceof ModelFailure) throw error;
    throw new ModelFailure("The model could not check the text.");
  } finally {
    clearTimeout(timer);
  }
}
