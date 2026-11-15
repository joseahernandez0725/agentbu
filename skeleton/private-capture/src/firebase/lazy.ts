/**
 * Firebase is loaded only when the owner takes an action that needs it (Check, Download, Summarize). Opening the page makes no
 * Firebase request. Order is fixed: app, then App Check, then AI.
 */
import type { AI } from "firebase/ai";
import type { PrivateCaptureConfig } from "../config";

export interface FirebaseHandle {
  ai: AI;
}

let handle: Promise<FirebaseHandle> | null = null;

export function getFirebase(config: PrivateCaptureConfig): Promise<FirebaseHandle> {
  handle ??= init(config).catch((error) => {
    handle = null; // a failed start can be retried by the next click
    throw error;
  });
  return handle;
}

/** For tests. */
export function resetFirebaseForTests(): void {
  handle = null;
}

async function init(config: PrivateCaptureConfig): Promise<FirebaseHandle> {
  const [{ initializeApp }, { getAI, GoogleAIBackend }, { activateAppCheck }] = await Promise.all([
    import("firebase/app"),
    import("firebase/ai"),
    import("./appCheck"),
  ]);
  const app = initializeApp(config.firebase);
  await activateAppCheck(app, config.appCheck);
  return { ai: getAI(app, { backend: new GoogleAIBackend() }) };
}
