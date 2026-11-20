/**
 * Firebase is loaded only when the owner takes an action that needs it, and each part only when its own action needs it.
 *
 * - `getFirebase` (Check, Download, a device-only summary): the app and the AI service, **with no App Check**. The on-device
 *   model needs no attestation, so nothing here reaches the network, and the screen can say "It does not go online".
 * - `getCloudFirebase` (a cloud summary): a second app named `cloud` with App Check activated first, then its AI service. The AI
 *   service reads App Check when it is created, so it has to be created after activation; a separate app keeps the device-only
 *   service free of it. This is the only place App Check is initialized.
 * - `getRemoteConfig` lives in `remoteConfig.ts` and runs only when a cloud decision is needed.
 */
import type { FirebaseApp } from "firebase/app";
import type { AI } from "firebase/ai";
import type { PrivateCaptureConfig } from "../config";
export interface FirebaseHandle {
  ai: AI;
}
let device: Promise<FirebaseHandle> | null = null;
let cloud: Promise<FirebaseHandle> | null = null;
let defaultApp: Promise<FirebaseApp> | null = null;
export const CLOUD_APP_NAME = "cloud";
/** The default app, for the device-only model and Remote Config. Creating it makes no request. */
export function getDefaultApp(config: PrivateCaptureConfig): Promise<FirebaseApp> {
  defaultApp ??= import("firebase/app").then(({ initializeApp }) => initializeApp(config.firebase)).catch((error) => {
    defaultApp = null;
    throw error;
  });
  return defaultApp;
}
/** The device-only AI service. No App Check, no network. */
export function getFirebase(config: PrivateCaptureConfig): Promise<FirebaseHandle> {
  device ??= (async () => {
    const [app, { getAI, GoogleAIBackend }] = await Promise.all([getDefaultApp(config), import("firebase/ai")]);
    return { ai: getAI(app, { backend: new GoogleAIBackend() }) };
  })().catch((error) => {
    device = null; // a failed start can be retried by the next click
    throw error;
  });
  return device;
}
/** The cloud-capable AI service: App Check first, then the service. Call it right before the first cloud call. */
export function getCloudFirebase(config: PrivateCaptureConfig): Promise<FirebaseHandle> {
  cloud ??= (async () => {
    const [{ initializeApp }, { getAI, GoogleAIBackend }, { activateAppCheck }] = await Promise.all([
      import("firebase/app"),
      import("firebase/ai"),
      import("./appCheck"),
    ]);
    const app = initializeApp(config.firebase, CLOUD_APP_NAME);
    const firstToken = await activateAppCheck(app, config.appCheck);
    await firstToken(); // no cloud AI service without an App Check token
    return { ai: getAI(app, { backend: new GoogleAIBackend() }) };
  })().catch((error) => {
    cloud = null;
    throw error;
  });
  return cloud;
}
/** For tests. */
export function resetFirebaseForTests(): void {
  device = null;
  cloud = null;
  defaultApp = null;
}
