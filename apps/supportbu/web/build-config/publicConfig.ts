/**
 * What a production build of the customer page may carry from the owner's App Check configuration file.
 *
 * The file `firebase-config.production.json` is git-ignored and holds the production Firebase web values. Only the four public
 * values the page needs reach the bundle (as the Vite variables the page already reads), whatever else the file holds, and the
 * build stops when the file is missing or its provider is not "recaptcha-enterprise". The same pattern as the private-capture
 * page (`apps/contentbu/private-capture/build/publicConfig.ts`). Dev server and tests never use this file.
 */
import { existsSync, readFileSync } from "node:fs";
import type { Plugin } from "vite";

export const PRODUCTION_PROVIDER = "recaptcha-enterprise";
/** The Vite variables the customer page reads (`src/customer/appCheck.ts`), by what they hold. */
export const ENV_NAMES = {
  apiKey: "VITE_FIREBASE_API_KEY",
  appId: "VITE_FIREBASE_APP_ID",
  projectId: "VITE_FIREBASE_PROJECT_ID",
  siteKey: "VITE_RECAPTCHA_SITE_KEY",
} as const;
/** Every variable of the page's App Check module: the build sets or empties each, so a local `.env` cannot reach the bundle. */
export const DEBUG_ENV = "VITE_APPCHECK_DEBUG";

export interface PublicConfig { apiKey: string; appId: string; projectId: string; siteKey: string }

const str = (v: unknown): string => (typeof v === "string" ? v.trim() : "");

/** Keeps only the public fields. Throws (naming the field, never a value) if one is missing or the provider is not the production one. */
export function pickPublicConfig(raw: unknown): PublicConfig {
  const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, any>;
  const f = (r.firebase && typeof r.firebase === "object" ? r.firebase : {}) as Record<string, unknown>;
  if (str(r.appCheck?.provider) !== PRODUCTION_PROVIDER) {
    throw new Error(`appCheck.provider must be "${PRODUCTION_PROVIDER}" in a production build (the debug provider only runs on localhost).`);
  }
  const config: PublicConfig = { apiKey: str(f.apiKey), appId: str(f.appId), projectId: str(f.projectId), siteKey: str(r.appCheck?.siteKey) };
  const missing = [
    config.apiKey ? "" : "firebase.apiKey", config.appId ? "" : "firebase.appId",
    config.projectId ? "" : "firebase.projectId", config.siteKey ? "" : "appCheck.siteKey",
  ].filter(Boolean);
  if (missing.length) throw new Error(`the production configuration has no value for: ${missing.join(", ")}`);
  return config;
}

/** The variables a production build sets: the four public values, and the debug switch emptied. */
export function productionEnv(config: PublicConfig): Record<string, string> {
  return {
    [ENV_NAMES.apiKey]: config.apiKey, [ENV_NAMES.appId]: config.appId,
    [ENV_NAMES.projectId]: config.projectId, [ENV_NAMES.siteKey]: config.siteKey,
    [DEBUG_ENV]: "",
  };
}

/**
 * Build only: loads `file`, stops the build if it is missing or not the production configuration, and sets the page's variables
 * from it (in the environment of the build, which Vite reads after the configuration, so they win over any `.env` file).
 * The development server and the tests (`vitest`) do not use this plugin's hook.
 */
export function productionAppCheckConfig(file: string): Plugin {
  return {
    name: "supportbu-production-app-check-config",
    apply: "build",
    config() {
      if (!existsSync(file)) {
        throw new Error(`the production App Check configuration is missing: ${file} (copy firebase-config.production.example.json and fill it in)`);
      }
      Object.assign(process.env, productionEnv(pickPublicConfig(JSON.parse(readFileSync(file, "utf-8")))));
    },
  };
}
