import { defineConfig } from "vitest/config";

export default defineConfig({
  // Port 5191 is this module's own. 5174 and 5175 belong to the owner and are never used.
  server: { port: 5191, strictPort: true, open: false },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.ts", "src/**/*.test.ts"],
    globals: false,
    // Many jsdom files run in parallel and some properties are slow (H6 takes about 3 s alone and more than 5 s when the machine is busy or a copy
    // of the folder runs cold): a slow test is not a failing one. A real hang still fails after 30 s.
    testTimeout: 30_000,
  },
});
