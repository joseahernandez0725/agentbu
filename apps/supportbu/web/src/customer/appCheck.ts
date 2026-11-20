// App Check for the customer page (written for this page; the owner page never loads it).
//
// Production: the Firebase web SDK with the reCAPTCHA Enterprise provider, configured at build time by public values
// (VITE_FIREBASE_API_KEY, VITE_FIREBASE_APP_ID, VITE_FIREBASE_PROJECT_ID, VITE_RECAPTCHA_SITE_KEY; Team A's build sets them).
// Local development: the debug provider, only on localhost and only when VITE_APPCHECK_DEBUG is "1".
// With no configuration (local runs against a backend with PUBLIC_APP_CHECK=off) no token is sent.
// The SDK is imported lazily, so a page without configuration loads no third-party script.

export interface AppCheckConfig {
  apiKey?: string; appId?: string; projectId?: string; siteKey?: string; debug?: string;
}

export function configFromEnv(env: Record<string, string | undefined>): AppCheckConfig {
  return {
    apiKey: env.VITE_FIREBASE_API_KEY, appId: env.VITE_FIREBASE_APP_ID, projectId: env.VITE_FIREBASE_PROJECT_ID,
    siteKey: env.VITE_RECAPTCHA_SITE_KEY, debug: env.VITE_APPCHECK_DEBUG,
  };
}

export type Provider = "none" | "debug" | "recaptcha-enterprise";

export function chooseProvider(config: AppCheckConfig, hostname: string, production: boolean): Provider {
  const configured = Boolean(config.apiKey && config.appId && config.projectId);
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(hostname);
  if (configured && config.siteKey && !(local && config.debug === "1")) return "recaptcha-enterprise";
  if (configured && local && config.debug === "1" && !production) return "debug";
  return "none";
}

type TokenSource = () => Promise<string | null>;
let source: TokenSource | null = null;

export async function startAppCheck(config: AppCheckConfig, hostname: string, production: boolean): Promise<TokenSource> {
  if (source) return source;
  const provider = chooseProvider(config, hostname, production);
  if (provider === "none") {
    source = async () => null;
    return source;
  }
  const { initializeApp } = await import("firebase/app");
  const appCheckModule = await import("firebase/app-check");
  const app = initializeApp({ apiKey: config.apiKey, appId: config.appId, projectId: config.projectId });
  // `import.meta.env.PROD` is a constant in a build, so a production bundle does not contain the debug branch at all.
  const debug = !import.meta.env.PROD && provider === "debug";
  if (debug) (globalThis as { FIREBASE_APPCHECK_DEBUG_TOKEN?: boolean }).FIREBASE_APPCHECK_DEBUG_TOKEN = true;
  const appCheck = appCheckModule.initializeAppCheck(app, {
    provider: debug
      ? new appCheckModule.CustomProvider({ getToken: async () => { throw new Error("debug provider: exchanged by the SDK"); } })
      : new appCheckModule.ReCaptchaEnterpriseProvider(String(config.siteKey)),
    isTokenAutoRefreshEnabled: true,
  });
  source = async () => {
    try { return (await appCheckModule.getToken(appCheck, false)).token; } catch { return null; }
  };
  return source;
}
