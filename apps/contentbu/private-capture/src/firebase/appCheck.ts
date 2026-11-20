import type { FirebaseApp } from "firebase/app";
import type { PrivateCaptureConfig } from "../config";
import { assertAppCheckAllowed, ConfigError, requireFirstToken } from "./appCheckGuard";
/**
 * Activate App Check on an app. Called only by `getCloudFirebase`, right before the first cloud call (a cloud summary), never for
 * an on-device operation: initializing App Check makes network requests (the debug token exchange, and with the reCAPTCHA provider
 * a script from google.com).
 *
 * The debug provider is for localhost only. In debug mode the SDK never asks the provider for a token (it exchanges the debug token
 * instead), so the provider is a `CustomProvider` that does nothing: `ReCaptchaEnterpriseProvider` would load the reCAPTCHA script at
 * initialization even in debug mode (seen in the owner's Network panel), and the debug path has no use for it.
 * The SDK prints the debug token in the developer console for the owner to register. The module never reads, stores or logs it.
 *
 * The reCAPTCHA Enterprise provider (Firebase console: Fraud Defense, score-based key) is the production one (deployment spec, requirement 2.7;
 * Google marks reCAPTCHA Classic v3 as deprecated). It is built only on its own branch, after the
 * guard has checked the site key, and it never sets the debug token variable.
 */
export async function activateAppCheck(
  app: FirebaseApp,
  appCheck: PrivateCaptureConfig["appCheck"],
  hostname: string = globalThis.location?.hostname ?? "",
): Promise<() => Promise<void>> {
  assertAppCheckAllowed(appCheck.provider, hostname, appCheck.siteKey);
  // The returned function waits for the first token (`requireFirstToken`). The caller runs it before the first cloud call.
  if (appCheck.provider === "recaptcha-enterprise") {
    const { initializeAppCheck, ReCaptchaEnterpriseProvider, getToken } = await import("firebase/app-check");
    const instance = initializeAppCheck(app, { provider: new ReCaptchaEnterpriseProvider(appCheck.siteKey.trim()), isTokenAutoRefreshEnabled: true });
    return () => requireFirstToken(() => getToken(instance));
  }
  (globalThis as { FIREBASE_APPCHECK_DEBUG_TOKEN?: boolean | string }).FIREBASE_APPCHECK_DEBUG_TOKEN = true;
  const { initializeAppCheck, CustomProvider, getToken } = await import("firebase/app-check");
  const instance = initializeAppCheck(app, {
    provider: new CustomProvider({
      getToken: async () => {
        throw new ConfigError("The debug provider does not issue tokens itself.");
      },
    }),
    isTokenAutoRefreshEnabled: true,
  });
  return () => requireFirstToken(() => getToken(instance));
}
