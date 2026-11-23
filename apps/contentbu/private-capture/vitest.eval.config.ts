import { defineConfig } from "vitest/config";

// `npm run eval`: the evaluation command (eval/cli.eval.ts). Node environment, no DOM; the normal suite (vite.config.ts) does not include it.
export default defineConfig({
  test: {
    environment: "node",
    include: ["eval/**/*.eval.ts"],
    globals: false,
    testTimeout: 120_000,
  },
});
