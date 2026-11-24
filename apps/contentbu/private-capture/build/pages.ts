/**
 * The HTML pages of a production build of this module, by name. The capture page is `dist/index.html` (served at /private-capture/);
 * the transactions page is `dist/transactions.html` (served at /private-capture/transactions.html). Both are built by the same Vite
 * run, so both go through the same configuration filter (`build/publicConfig.ts`): public fields only, the production App Check
 * provider required, and no test-only code (`import.meta.env.MODE` is "production", so the `?fakes=` branches are dead and dropped).
 */
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const PAGE_DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "page");

export const PAGE_ENTRIES: Record<string, string> = {
  index: join(PAGE_DIR, "index.html"),
  transactions: join(PAGE_DIR, "transactions.html"),
};
