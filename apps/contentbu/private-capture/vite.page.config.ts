import { defineConfig, type Plugin } from "vite";

// A production build reads the production Firebase web configuration (git-ignored, public values only) where the source says
// `firebase-config.local.json`, which stays on the debug App Check provider for localhost. Dev server and tests are not touched.
const productionFirebaseConfig = (): Plugin => ({
  name: "production-firebase-config",
  apply: "build",
  enforce: "pre",
  transform(code) {
    return code.includes("firebase-config.local.json") ? code.replaceAll("firebase-config.local.json", "firebase-config.production.json") : null;
  },
});

// Production build of the stand-alone page (`page/index.html`), served by Firebase Hosting at /private-capture/.
// The page is the root of this build, so the output is dist/index.html and dist/assets/*, ready to copy to
// <hosting folder>/private-capture/. The development server and the tests keep using vite.config.ts.
export default defineConfig({
  plugins: [productionFirebaseConfig()],
  root: "page",
  base: "/private-capture/",
  // The owner's Firebase configuration is read at build time from ../firebase-config.local.json (git-ignored).
  build: { outDir: "../dist", emptyOutDir: true, sourcemap: false },
});
