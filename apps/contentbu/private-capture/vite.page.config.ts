import { defineConfig } from "vite";

// Production build of the stand-alone page (`page/index.html`), served by Firebase Hosting at /private-capture/.
// The page is the root of this build, so the output is dist/index.html and dist/assets/*, ready to copy to
// <hosting folder>/private-capture/. The development server and the tests keep using vite.config.ts.
export default defineConfig({
  root: "page",
  base: "/private-capture/",
  // The owner's Firebase configuration is read at build time from ../firebase-config.local.json (git-ignored).
  build: { outDir: "../dist", emptyOutDir: true, sourcemap: false },
});
