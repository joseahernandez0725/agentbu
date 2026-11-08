import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // Ports 8001/5174 so ContentBu runs beside ContaBu (8000/5173).
  server: { port: 5174, strictPort: true, proxy: { "/api": "http://localhost:8001" } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    globals: false,
  },
});
