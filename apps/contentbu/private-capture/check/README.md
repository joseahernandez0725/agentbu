# Real check (hybrid-capture, task 1)

One real call in each Firebase AI Logic mode, with App Check enforced and a debug token, in **your own desktop Chrome**.
The page uses a fictional text only. Its results contain no text, no token and no key.

## What reading the installed SDK (firebase 13.3.0) told us

These differ from, or add to, the documentation and `design.md`. The check confirms them for real.

1. **On-device structured output is not `responseSchema`.** The SDK's on-device path ignores the cloud-style
   `generationConfig.responseSchema`. For the device, the JSON Schema goes in
   `onDeviceParams.promptOptions.responseConstraint` (for example `{ "enum": ["business", "personal"] }`). Section E tries both.
2. **The SDK asks for text and image by default.** With no `expectedInputs`, it asks Chrome for a text and an image model, and
   only English. That is probably why the Firebase page names the *multimodal input* flag. We set text only, `en` and `es`. Section A
   compares the two requests.
3. **`inferenceSource` is the lower-case string** `"on_device"` or `"in_cloud"` (the constants are `InferenceSource.ON_DEVICE` and
   `.IN_CLOUD`).
4. **`ONLY_ON_DEVICE` with a model that is downloadable or downloading waits for the download and returns**, and `create()` may start
   a download from a call that has no user click. Our code must call the device model only when the state is `available`, and start
   a download only from a click (`initializeDeviceModel`).
5. **Each call creates a new Chrome session** (single turn). `initialPrompts` in `createOptions` is the place for the system
   instruction.
6. **Default cloud model of this SDK:** `gemini-3.5-flash-lite`.
7. **New in Chrome:** a setting "On-device AI" at `chrome://settings/ai` (the console says so when it is off). A headless Chrome 158
   exposes `LanguageModel` but answers `unavailable`, which is how the automated tests see "no model".

## Steps

1. In `apps/contentbu/private-capture`, copy `firebase-config.example.json` to `firebase-config.local.json` and fill the web app's
   values (Firebase console, project `contentbu-73210`, Project settings, your web app). Leave `appCheck.provider` as `"debug"`. The
   file is git-ignored. Do not paste it anywhere.
2. In the Firebase console: **Security > App Check > Apps**, make sure the web app is listed (any provider; the debug token is what
   we use). Under **AI Logic**, confirm App Check enforcement is on. Do not set up reCAPTCHA yet.
3. Run `npm install` (once) and `npm run check`. Vite starts on **port 5191**. Open <http://localhost:5191/check/> in desktop Chrome.
4. Click **Start**. Open the developer console (F12). Copy the line `AppCheck debug token: "…"` and register it in the Firebase console
   (**App Check > Apps > your app > Manage debug tokens**). Reload the page and click **Start** again.
5. Run **A** (Detect). If the state is `downloadable`, click the download button and watch the progress. If it says `unavailable`,
   check `chrome://settings/ai` ("On-device AI") and the flag below, restart Chrome, and run A again.
   - Run the whole check **twice**: once with `chrome://flags/#prompt-api-for-gemini-nano-multimodal-input` on Default and once on
     Enabled (restart Chrome each time). Note which one worked, and your Chrome version (`chrome://version`).
6. Run **B** (four modes), **C** (cloud model ids), **E** (structured output and languages).
7. Run **F** with the Network panel open (filter **Fetch/XHR**, also look at **WS** and **Other**) and say whether any request carried
   the text `ZEBRAQUOTE7731`.
8. For **D** (no model): run it on a Chrome where the model is not downloaded or `chrome://settings/ai` is off (or a second Chrome
   profile). D2 waits 10 seconds so the click is no longer fresh.
9. Click **Copy results** (G) and paste the block in the chat, with: your Chrome version, operating system, free disk space on the
   Chrome profile's drive, whether the machine has a dedicated GPU, and the answers to steps 5 and 7.

Stop the dev server (Ctrl+C) when you are done.
