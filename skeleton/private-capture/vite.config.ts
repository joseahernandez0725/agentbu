import { defineConfig } from "vitest/config";

export default defineConfig({
  // Port 5191 is this module's own. 5174 and 5175 belong to the owner and are never used.
  server: { port: 5191, strictPort: true, open: false },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.ts", "src/**/*.test.ts"],
    globals: false,
  },
});
