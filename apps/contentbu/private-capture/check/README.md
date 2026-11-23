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

---

# Section H: bank transactions on the device (business-data, task 3.1)

Two questions. (1) Can the on-device model label a bank description with a JSON object (`verdict`, `reason`, `category`, `confidence`), or do we fall
back to the four-value enum? (2) Does one line from the owner about the business ("What does your business do and buy?") change the answers?
A hardware store is materials for a home repair business and personal for a dental office, so it should.

Section H makes **20 fresh on-device calls with 20 invented bank descriptions**, English and Spanish, **twice**: once with an invented business line,
and once telling the model it does not know the business. **Eight of the 20 are four merchants under two business lines** (a hardware store, a Spanish
hardware store, a paint store and a dental supply wholesaler, each once for an invented home repair business and once for an invented dental office).
The rest are insurance, rent, utilities and payroll tax (business for any business), streaming, groceries and a doctor's copay (personal), a phone
bill and fuel (mixed-looking), and the two person-to-person payments already reduced to "customer payment" and "payment to a person".
**H1** uses the object schema, **H2** the four-value enum. A network watch records every request made while each runs. The results hold ids,
verdicts, confidences, categories, lengths and timings. They never hold a description, a business line or the model's reason, so **Copy results** has no
text in it.

**Low confidence counts as `unsure`.** In the product a `low` confidence answer stays on the device as `unsure`. The results show both what the model
said (`verdict`, `confidence`) and what the router would use (`effective`). The enum fallback has no confidence.

## Steps (desktop Chrome on this Linux computer, port 5192)

Port 5191 is yours and is not used. Port 5192 is a different address for Chrome, so it needs its own App Check debug token (step 4).

1. In a terminal, in `apps/contentbu/private-capture`, run:

   ```
   npx vite --port 5192 --strictPort
   ```

   It prints `Local: http://localhost:5192/`. If it says the port is in use, stop whatever uses 5192 or tell me, and we pick another.
   `firebase-config.local.json` must exist there (it does on your machine); the page reads it and never prints it.
2. Open **desktop Chrome** (not Chromium, not a private window) and go to `http://localhost:5192/check/`. From a terminal:
   `google-chrome http://localhost:5192/check/` (or `google-chrome-stable`, whichever your system has).
3. Open the developer tools with **F12**, go to the **Network** panel, tick **Preserve log**, and leave the filter on **All**
   (look at Fetch/XHR, WS and Other too).
4. Click **Start**. The first time on this address the console prints `AppCheck debug token: "..."`. Register it in the Firebase console
   (**App Check > Apps > your web app > Manage debug tokens**), reload the page and click **Start** again.
5. Run **A. Detect**. `availabilityTextEnEs` must be `"available"`. If it says `downloadable`, click the download button in A and wait
   for it to finish (the section H buttons refuse to run unless the model is `available`, so they never start a download). If it says
   `unavailable`, open `chrome://settings/ai` and `chrome://on-device-internals`, check that "On-device AI" is on and there is enough
   free disk space, restart Chrome, and run A again.
6. Click **H1** (40 calls: 20 with the business line, then 20 without). Wait for it to finish (about two to four minutes). Then click **H2**
   (the same 40 calls with the four-value enum). **Cancel** stops a run and keeps what is done.
7. Click **G. Copy results** and paste the whole block in the chat, with: your Chrome version (`chrome://version`), whether the machine has
   a dedicated GPU, and anything that looked slow or odd. Press Ctrl+C in the terminal to stop the server.

## What to look for

Each of H1 and H2 has `comparison` (the two conditions side by side), `withLine`, `withoutLine` and `network`.

| In the result | Good | What it means if not |
|---|---|---|
| `comparison.lineHelps` and `expectedMatchesWithLine` against `expectedMatchesWithoutLine` | `true`, and more matches with the line | The line does not help this model. The product still asks for it, but we would not promise better answers. |
| `comparison.lineDependentMatchesWithLine` against `...WithoutLine` | the line gets most of the 8 line-dependent cases right (`c01` to `c08`), and without it they are `unsure` or `mixed` | The same hardware store under the dental line should not be `business`. |
| `businessNotExpectedWithLine` and `...WithoutLine` | 0 | **The risk that matters:** `business` for something a good model would not call business. `businessNotExpected` lists the ids. Tell me which. |
| `lowConfidenceWithLine` and `...WithoutLine` | more low-confidence answers without the line | If the model is never `low`, confidence tells us nothing and the product would rely on `unsure` alone. |
| `H_object.withLine.parsed` | 20 of 20 | The device did not follow the object schema every time. `calls` says why for each id (`not JSON`, `wrong keys`, `unknown confidence`, `reason length`). The product then uses the enum fallback. |
| `H_enum.withLine.parsed` | 20 of 20 | The enum alone does not work: tell me before anything else. |
| `allFourReached`, `verdictCounts`, `missingVerdicts` | all four values appear | Counts are of the **effective** verdict. A value that never appears is a sign, not proof it is unreachable. `c19` and `c20` should be `unsure`, `c16` to `c18` `mixed` or `unsure`. |
| `disagreements` | few, and none of `c13` to `c15` (personal) | These are **my** guesses of a good answer (`acceptable` and `acceptableNoLine` in `check/transactions.ts`). The mixed-looking ones are judgment calls. |
| `latency.medianMs`, `p90Ms`, `maxMs` | about 1 to 3 s, as in hybrid-capture | The router makes one call per merchant, so 200 merchants take about `200 x median`. |
| `latency.drift` and `holds` | `holds: true` (the last five calls take at most 1.5 times the first five) | A fresh call per row slows down: the router needs a pause or a new session every so often. `firstCallMs` includes warm-up. |
| `failed`, `notOnDevice` | 0 and 0 | A time-out is 20 s. `notOnDevice` counts answers whose `inferenceSource` was not `on_device`; the product would refuse those. |
| `network.requests` and `network.byPlace` | 0, or only Firebase or App Check addresses | Firebase and App Check start-up may make requests that have nothing to do with the descriptions. They are listed by address only. |
| `network.anyCarriedTheText` and `anyRequestEverCarriedTheText` | `false` | **If this is `true`, stop and tell me before anything else.** The watch looks for the descriptions and the business lines, as written and URL-decoded. Blob and binary bodies cannot be searched by the page, so also look in the Network panel for a request made during the run. |

What the owner can decide from it: the object schema works, so task 3.2 builds `parseTxVerdict` for four keys; it fails, so 3.2
selects the enum fallback (Requirement 2.3), the Reason is made by code and there is no confidence. Either way the check page stays as a record.
