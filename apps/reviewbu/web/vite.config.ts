import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The skeleton theme comes from the base's web kit, one source for every app: `@agentbu/kit/tokens.css` and `@agentbu/kit/logo.svg`.
const kit = fileURLToPath(new URL("../../../agentbu/web-kit", import.meta.url));

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@agentbu/kit": kit } },
  server: {
    port: 5193,
    strictPort: true,
    // This folder and the web kit, nothing else. `/api` goes to the local backend on 8101 (same origin, like production).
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
