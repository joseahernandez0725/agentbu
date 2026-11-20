/**
 * What a production build of the Minimal_Page may carry from the owner's configuration file.
 *
 * `page/main.ts` imports the whole configuration JSON, and a JSON default import is bundled whole. So any extra field someone
 * adds to the file (a note, a reCAPTCHA secret, a debug token) would be served to every visitor. This plugin loads the file
 * through `pickPublicConfig`, which keeps only the public Firebase web config, the App Check provider and site key, and the
 * backend address, and it stops the build if the provider is not the production one.
 */
import { readFileSync } from "node:fs";
import type { Plugin } from "vite";

const FIREBASE_KEYS = ["apiKey", "authDomain", "projectId", "storageBucket", "messagingSenderId", "appId"] as const;
export const PRODUCTION_PROVIDER = "recaptcha-enterprise";

export interface PublicConfig {
  firebase: Partial<Record<(typeof FIREBASE_KEYS)[number], string>>;
  appCheck: { provider: string; siteKey: string };
  backendUrl: string;
}

const str = (v: unknown): string => (typeof v === "string" ? v : "");

/** Keeps only the public fields. Throws (with the field name, never a value) if the provider is not the production one. */
export function pickPublicConfig(raw: unknown): PublicConfig {
  const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, any>;
  const f = (r.firebase && typeof r.firebase === "object" ? r.firebase : {}) as Record<string, unknown>;
  const firebase: PublicConfig["firebase"] = {};
  for (const key of FIREBASE_KEYS) if (str(f[key])) firebase[key] = str(f[key]);
  const provider = str(r.appCheck?.provider);
  if (provider !== PRODUCTION_PROVIDER) {
    throw new Error(`appCheck.provider must be "${PRODUCTION_PROVIDER}" in a production build (the debug provider only runs on localhost).`);
  }
  return { firebase, appCheck: { provider, siteKey: str(r.appCheck?.siteKey) }, backendUrl: str(r.backendUrl) };
}

/**
 * Points the page's `firebase-config.local.json` import at `fileName` (in the module folder) and loads that file filtered.
 * Build only: the dev server and the tests keep the local file and the debug provider.
 */
export function publicFirebaseConfig(fileName: string): Plugin {
  const isTarget = (id: string) => id.replace(/\\/g, "/").split("?")[0].endsWith(`/${fileName}`);
  return {
    name: "public-firebase-config",
    apply: "build",
    enforce: "pre",
    transform(code, id) {
      if (isTarget(id) || !code.includes("firebase-config.local.json")) return null;
      return code.replaceAll("firebase-config.local.json", fileName);
    },
    load(id) {
      if (!isTarget(id)) return null;
      const raw = JSON.parse(readFileSync(id.split("?")[0], "utf-8"));
      // Returned as JSON text, so Vite's own JSON plugin still turns it into the module.
      return JSON.stringify(pickPublicConfig(raw));
    },
  };
}
