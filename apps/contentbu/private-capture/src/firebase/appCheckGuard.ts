/** Which App Check provider may run where. Pure, so it is tested without the SDK. */

export class ConfigError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ConfigError";
  }
}

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1"]);

/** The debug provider only on a local host; reCAPTCHA needs its site key. Anything else is an error before any request. */
export function assertAppCheckAllowed(provider: string, hostname: string, siteKey = ""): void {
  if (provider === "debug") {
    if (!LOCAL_HOSTS.has(hostname)) {
      throw new ConfigError("The debug App Check provider only runs on localhost.");
    }
    return;
  }
  if (provider === "recaptcha-enterprise") {
    if (!siteKey.trim()) throw new ConfigError("The reCAPTCHA site key is missing in the configuration.");
    return;
  }
  throw new ConfigError("Unknown App Check provider.");
}

/** What the SDK's `getToken` returns: on a failure it gives an `error` and a placeholder token instead of throwing. */
export interface TokenResult {
  token?: string;
  error?: unknown;
}

export const FIRST_TOKEN_TIMEOUT_MS = 15_000;
export const NO_TOKEN_MESSAGE = "This page could not confirm it is the real ContentBu page, so nothing was sent to the cloud.";

/**
 * A cloud call waits for the first App Check token. No token (an error result, an empty token, a throw or a timeout) is a plain
 * `ConfigError`, so no request to the AI service is made without attestation. Pure: the SDK call is passed in.
 */
export async function requireFirstToken(getToken: () => Promise<TokenResult>, timeoutMs = FIRST_TOKEN_TIMEOUT_MS): Promise<void> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new ConfigError(NO_TOKEN_MESSAGE)), timeoutMs);
  });
  try {
    const result = await Promise.race([getToken(), timeout]);
    if (!result || result.error || !result.token) throw new ConfigError(NO_TOKEN_MESSAGE);
  } catch (error) {
    throw error instanceof ConfigError ? error : new ConfigError(NO_TOKEN_MESSAGE);
  } finally {
    clearTimeout(timer);
  }
}
