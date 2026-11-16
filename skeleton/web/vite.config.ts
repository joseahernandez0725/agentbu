import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // Ports 8001/5174 so ContentBu runs beside ContaBu (8000/5173).
  // The dev server may serve this folder and the linked private-capture module (and its configuration file), and nothing else.
  server: { port: 5174, strictPort: true, fs: { allow: [".", "../private-capture"] }, proxy: { "/api": "http://localhost:8001" } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    globals: false,
  },
});
