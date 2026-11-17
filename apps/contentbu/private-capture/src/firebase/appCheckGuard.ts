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
