import react from "@vitejs/plugin-react";
import { loadEnv, type Plugin } from "vite";
import { defineConfig } from "vitest/config";

// A production build reads the production Firebase web configuration (git-ignored, public values only) where the source says
// `firebase-config.local.json`, which stays on the debug App Check provider for localhost. Dev server and tests are not touched.
const productionFirebaseConfig = (): Plugin => ({
  name: "production-firebase-config",
  apply: "build",
  enforce: "pre",
  transform(code) {
    return code.includes("firebase-config.local.json") ? code.replaceAll("firebase-config.local.json", "firebase-config.production.json") : null;
  },
});

export default defineConfig(({ mode }) => {
  // Where `/api` is proxied. Ports 8001/5174 so ContentBu runs beside ContaBu (8000/5173); `VITE_PROXY_TARGET` points a
  // second dev server at another backend (for example the publishing check on 8201) without touching the default.
  const proxyTarget = loadEnv(mode, ".", "VITE_").VITE_PROXY_TARGET || "http://localhost:8001";
  return {
    plugins: [react(), productionFirebaseConfig()],
    // The dev server (and vitest, which uses it) may read this folder, the linked private-capture module (and its configuration
    // file), the industries' theme files (the accent), the shared industries' brand folders (the demo brands), the brand script's pure
    // module (read by src/brandScript.test.ts) and the public static sites (read by src/sites.test.ts), and nothing else.
    server: {
      port: 5174,
      strictPort: true,
      fs: {
        allow: [".", "../private-capture", "../industries", "../../../deploy/sites", "../../../agentbu/industries", "../../../.kiro/scripts"],
      },
      proxy: { "/api": proxyTarget },
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test-setup.ts"],
      // The theme tests read the stylesheet's tokens (`styles.css?raw`); vitest empties CSS it does not include.
      css: { include: [/styles\.css/] },
      include: ["src/**/*.test.{ts,tsx}"],
      globals: false,
    },
  };
});
