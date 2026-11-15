import type { FirebaseApp } from "firebase/app";
import type { PrivateCaptureConfig } from "../config";
import { assertAppCheckAllowed, ConfigError } from "./appCheckGuard";

/**
 * Activate App Check before any other Firebase service is used. The debug provider is for localhost only: the SDK prints a
 * debug token in the developer console, which the owner registers in the Firebase console. The module never reads, stores or logs it.
 * The reCAPTCHA v3 branch is added with the hosting task.
 */
export async function activateAppCheck(
  app: FirebaseApp,
  appCheck: PrivateCaptureConfig["appCheck"],
  hostname: string = globalThis.location?.hostname ?? "",
): Promise<void> {
  assertAppCheckAllowed(appCheck.provider, hostname, appCheck.siteKey);
  if (appCheck.provider !== "debug") throw new ConfigError("reCAPTCHA is not set up in this build yet.");
  (globalThis as { FIREBASE_APPCHECK_DEBUG_TOKEN?: boolean | string }).FIREBASE_APPCHECK_DEBUG_TOKEN = true;
  const { initializeAppCheck, ReCaptchaV3Provider } = await import("firebase/app-check");
  initializeAppCheck(app, {
    // With the debug flag set, the SDK uses the debug exchange; the site key is not used.
    provider: new ReCaptchaV3Provider(appCheck.siteKey || "debug-placeholder"),
    isTokenAutoRefreshEnabled: true,
  });
}
