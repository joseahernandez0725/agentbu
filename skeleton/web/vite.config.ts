import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  // Where `/api` is proxied. Ports 8001/5174 so ContentBu runs beside ContaBu (8000/5173); `VITE_PROXY_TARGET` points a
  // second dev server at another backend (for example the publishing check on 8201) without touching the default.
  const proxyTarget = loadEnv(mode, ".", "VITE_").VITE_PROXY_TARGET || "http://localhost:8001";
  return {
    plugins: [react()],
    // The dev server may serve this folder and the linked private-capture module (and its configuration file), and nothing else.
    server: { port: 5174, strictPort: true, fs: { allow: [".", "../private-capture"] }, proxy: { "/api": proxyTarget } },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test-setup.ts"],
      include: ["src/**/*.test.{ts,tsx}"],
      globals: false,
    },
  };
});
