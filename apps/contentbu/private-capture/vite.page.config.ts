import { defineConfig } from "vite";
import { PAGE_ENTRIES } from "./build/pages";
import { publicFirebaseConfig } from "./build/publicConfig";
// Production build of the stand-alone pages: the capture page (`page/index.html`, served by Firebase Hosting at /private-capture/) and
// the transactions page (`page/transactions.html`, at /private-capture/transactions.html). The pages are the root of this build, so the
// output is dist/index.html, dist/transactions.html and dist/assets/*, ready to copy to <hosting folder>/private-capture/. The
// development server and the tests keep using vite.config.ts.
//
// The build reads the production Firebase web configuration (`firebase-config.production.json`, git-ignored, public values only)
// where the source says `firebase-config.local.json` (which stays on the debug App Check provider for localhost). Only the public
// fields are bundled, and a provider other than "recaptcha-enterprise" stops the build (see build/publicConfig.ts). Both pages
// import the same file, so both get the same filter.
// `npm run build:standalone` builds the same pages for a site of its own (`--base /`, served by this folder's firebase.json).
export default defineConfig({
  plugins: [publicFirebaseConfig("firebase-config.production.json")],
  root: "page",
  base: "/private-capture/",
  build: { outDir: "../dist", emptyOutDir: true, sourcemap: false, rollupOptions: { input: PAGE_ENTRIES } },
});
