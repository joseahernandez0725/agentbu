import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { productionAppCheckConfig } from "./build-config/publicConfig";

// The skeleton theme comes from the base's web kit, one source for every app: `@agentbu/kit/tokens.css` and `@agentbu/kit/logo.svg`.
const kit = fileURLToPath(new URL("../../../agentbu/web-kit", import.meta.url));

export default defineConfig({
  // A production build reads the git-ignored production App Check values (public fields only; stops without the file or with a
  // provider other than recaptcha-enterprise). The dev server and the tests do not (see build-config/publicConfig.ts).
  plugins: [react(), productionAppCheckConfig(fileURLToPath(new URL("./firebase-config.production.json", import.meta.url)))],
  resolve: { alias: { "@agentbu/kit": kit } },
  // Two pages: the customer's (index.html) and the owner's (owner/index.html). The owner's loads no third-party script.
  build: {
    rollupOptions: {
      input: {
        customer: fileURLToPath(new URL("./index.html", import.meta.url)),
        owner: fileURLToPath(new URL("./owner/index.html", import.meta.url)),
      },
      // Firebase in a chunk of its own, loaded only by the customer page's App Check module, never shared with the owner page.
      output: {
        manualChunks(id: string) {
          return /[\\/]node_modules[\\/](firebase|@firebase)[\\/]/.test(id) ? "firebase" : undefined;
        },
      },
    },
  },
  server: {
    port: 5192,
    strictPort: true,
    // This folder and the web kit, nothing else. `/api` goes to the local check backend on 8101 (same origin, like production).
    fs: { allow: [".", kit] },
    proxy: { "/api": "http://127.0.0.1:8101" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    css: { include: [/tokens\.css/, /styles\.css/] },
    include: ["src/**/*.test.{ts,tsx}"],
    globals: false,
  },
});
