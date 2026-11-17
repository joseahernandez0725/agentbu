# Private capture

Paste what you researched. An AI model **on your own computer** decides whether it is personal or about your business.
Personal text is dropped there and never sent. This folder is being built in steps (see
`.kiro/specs/hybrid-capture/`); this README grows with it and is finished in task 10.

Product line: *Personal things never leave your computer. Only what is about your business becomes content.*

## Try the filter

You need desktop Chrome for the on-device model. Any other browser still works in basic mode (simple rules and your own answer).

1. In this folder: `npm install` (once), then `npm run dev`. Vite starts on **http://localhost:5191/** (change the port with
   `npx vite --port <n> --strictPort` if 5191 is in use). Open **http://localhost:5191/page/**.
2. For the real model, `firebase-config.local.json` must exist (copy `firebase-config.example.json`, fill the web app values,
   `appCheck.provider = "debug"`). Without it the page works in basic mode and says so. The file is git-ignored.
3. If the strip says the model can be downloaded, click **Download the on-device model** and watch the progress. The first check
   after that may take a few seconds.
4. Paste a business text ("The supplier sent the quote and the invoice for the order") and click **Check**. Then a personal one
   ("My doctor changed my medication"): it is dropped, the field empties, the counter moves, and "It's for my business" brings it back.
5. Open the browser's **Network** panel before you click Check. No request should carry your text.

`npm test` runs the automated tests (the on-device model is replaced by fakes there). `npm run typecheck` checks the types.
The real-check page of task 1 is `npm run check` (`/check/`).

## Standalone

This folder is copied into a separate repository later, so nothing in it points outside it: no import, path or setting
reaches `../backend` or `../web`. The PWA depends on it (`"private-capture": "file:../private-capture"` in
`../web/package.json`), never the other way round. A test (`../backend/tests/test_private_capture_standalone.py`) copies the
folder to a temporary directory, type-checks it and runs its tests there.
