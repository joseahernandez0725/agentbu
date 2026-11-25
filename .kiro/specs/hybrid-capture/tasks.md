> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.
>
> **Note (20 Nov 2026, tasks 8 and 10):** this spec was resumed for tasks 8 and 10 with the **current paths**: the module is
> `apps/contentbu/private-capture/` (was `skeleton/private-capture/`), the PWA is `apps/contentbu/web/` (was `skeleton/web/`), and the
> backend is `apps/contentbu/backend/` (was `skeleton/backend/`). The task text below keeps the old paths as written; the work and the
> notes under each task use the new ones. The App Check provider is **reCAPTCHA Enterprise** (`recaptcha-enterprise`), not v3: the
> deployment spec changed it (its Question 11). Ports used: 5192 only if a server is needed (none was); 8101 not needed.

# Implementation Plan: hybrid-capture

## Overview

This plan builds private capture in the order that protects the owner: check reality first, then the filter, then everything
that depends on it.

1. **Real check** (task 1): one real call in each Firebase AI Logic mode from a local page with App Check enforced and a debug
   token, run in the owner's own Chrome. **The plan stops after task 1** so the owner can run it and report, and stops again if
   the documentation and reality differ. Nothing else depends on the check before it is written down.
2. **Folder, guards and pure core** (task 2), **filter logic with fakes** (task 3), **Firebase wiring and the Minimal_Page's filter
   screen** (task 4).
3. **CHECKPOINT after the on-device filter works end to end** (task 5): the owner tries it in their own Chrome. **The plan stops
   there.**
4. **Summary** (task 6), **review and send, with the backend route** (task 7), **Firebase hardening and hosting** (task 8).
5. **PWA screen with Spanish** (task 9), **handover** (task 10), **final checks** (task 11).
6. **Chrome extension** (task 12), optional, last, first to cut.

All property tests H1 to H7 are **required**. Other tests are written inside the task they belong to. Tasks marked `*` are
optional. Firebase and the models are always faked in automated tests; no test makes a live Firebase or Gemini call. The only live
calls are the owner's check in task 1 and the manual checks.

Working rules for every task:

- **Never read `.env`.** The Firebase web configuration is supplied by the owner in `skeleton/private-capture/firebase-config.local.json`
  (git-ignored). If it is missing, say so and stop that task; do not look for it elsewhere.
- **Ports.** Ports 8001, 5174 and 5175 belong to the owner. This work uses **8101** for its backend and **5191** for its Vite server.
  Start servers with `control_bash_process` and keep the returned id. **Stop only a process this work started**, by that id; never
  stop, kill or restart anything else, and never reuse a port that is already in use (pick another and say which).
- **No secrets** in the repository, in logs or in `docs/kiro-log.md`: no Firebase config values, debug token, reCAPTCHA key or
  `cbt_` token.
- Python runs from `skeleton/backend/.venv`; web tests use `npm test` (vitest `--run`) in the folder being tested.
- The new web code is TypeScript with the repository's exact-version style; check `package.json` pinning when adding packages.

Do not start task 2 until the owner reports the result of task 1. Do not start task 6 until the owner confirms the task 5 checkpoint.

## Notes from execution (tasks 2 to 5)

- **Port:** 5191 was in use by the owner's own Vite (the task 1 check page), so this work used **5192** for its Playwright run and stopped only that process. 8001, 5174, 5175 and 5191 were not touched.
- **Local rules are generic.** The backend's K9 test ("the skeleton names no industry") caught trade words (`contractor`, `CSLB`, remodel, plumbing, HVAC) in the rules. They were removed; `localVerdict(text, extraTerms)` takes the business's own vocabulary (for example its profile topics) as `extraTerms`. Wiring the profile topics into the PWA screen is part of task 9.
- The `recaptcha-v3` branch of App Check is still task 8.1; the page runs with the debug provider only.

## Tasks

- [x] 1. Real check (done; the flag-on-Default pass and section D move to the task 5 checkpoint)
  - [x] 1.1 Scaffold the check and pin the Firebase SDK
    - Create `skeleton/private-capture/` with `package.json` (own scripts: `dev`, `check`, `build`, `test`, `typecheck`), `tsconfig.json`,
      `vite.config.ts` (port **5191**, `strictPort`), `.gitignore` (`firebase-config.local.json`, `.firebase/`, `dist/`, `.local/`), and
      `firebase-config.example.json` (empty strings: `apiKey`, `authDomain`, `projectId`, `storageBucket`, `messagingSenderId`,
      `appId`, plus `appCheck.provider`, `appCheck.siteKey`, `backendUrl`).
    - Add the `firebase` package with an **exact** version (the SDK must be 12.5.0 or later; 13.0.0 or later if it exists, because the
      default cloud model changed there) and vitest, fast-check, typescript and vite at the versions `skeleton/web` pins.
    - Read the installed package and confirm: `getAI`, `GoogleAIBackend`, `getGenerativeModel`, `InferenceMode`, `initializeDeviceModel`,
      `inferenceSource`, `inCloudParams`, `onDeviceParams.createOptions`, the enum and JSON response schema helpers, and how an
      `ONLY_ON_DEVICE` failure is reported. Note any difference from `design.md` at the top of `check/README.md` and in the log.
    - _Requirements: 2.1, 2.7_

  - [x] 1.2 The check page (`check/`)
    - A page the owner opens at `http://localhost:5191/check/` in desktop Chrome. It reads `firebase-config.local.json` at build time,
      sets `self.FIREBASE_APPCHECK_DEBUG_TOKEN = true` **only on localhost**, initializes Firebase on a button click, and shows the
      debug token message exactly as the SDK prints it in the developer console (the page tells the owner to look there; it does not
      read or display the token itself).
    - **Section A, device state:** `LanguageModel.availability()` with `en`/`es` inputs; Chrome version from `navigator.userAgentData`;
      whether `LanguageModel` exists; and a button "Download the on-device model" calling `initializeDeviceModel()` with progress.
    - **Section B, the four modes:** one `generateContent` call in each of `PREFER_ON_DEVICE`, `ONLY_ON_DEVICE`, `PREFER_IN_CLOUD` and
      `ONLY_IN_CLOUD`, with the same short fictional business text ("A quote for a 3-room repaint, 12 Mar, covers prep and two coats."),
      recording: worked or not, `inferenceSource`, latency in ms, the error name and message (no text).
    - **Section C, cloud model ids:** with `ONLY_IN_CLOUD`, one call each for `gemini-3.8-flash`, `gemini-3.5-flash-lite` and the SDK
      default; record the working id, latency, and any quota or access error. Do not try an id whose shutdown date is before 29 Jan 2027.
    - **Section D, no on-device model:** with the model not downloaded (or `LanguageModel` unavailable), record what `ONLY_ON_DEVICE`
      throws, whether `PREFER_ON_DEVICE` falls back to the cloud, and whether `initializeDeviceModel()` needs a click.
    - **Section E, structured output on the device:** an enum response (`text/x.enum`, `business` or `personal`) and a JSON response
      through the SDK in `ONLY_ON_DEVICE`, with an English and a Spanish fictional text, and one text in another language (for
      example German is supported, Portuguese may not be) to see the language error.
    - **Section F, network watch:** a button that runs the on-device enum classification while the page records every request it
      makes (`PerformanceObserver` for resources plus a `fetch`/`XMLHttpRequest` wrapper) and shows the list of URLs and methods and
      whether any request body contained the test text. The owner also watches the browser Network panel and reports.
    - **Section G, results:** a "Copy results" button that produces a JSON block with no text, no token and no key, for the owner
      to paste into the chat.
    - _Requirements: 2.2, 2.3, 2.4, 2.5, 2.6, 2.7_

  - [x] 1.3 Backend route check
    - With a throwaway script in `skeleton/backend/scripts/` (not imported by the app, not a test), using the in-process ASGI app and
      the test database (`TEST_DATABASE_URL`), a fictional business and tokens issued in that database: try a capture with an
      `extension` token and a source link against `POST /api/businesses/{id}/captures` and against `POST /api/extension/captures`.
      Record the status codes and the stored `source_type`. Expected from the code review: 403 on the first (needs `pwa`), 404 on the
      second (route not built). If the result differs, say so.
    - Confirm that a CORS preflight from `https://contentbu-73210.web.app` is refused today and allowed with `CORS_ALLOWED_ORIGINS` set.
    - No server on 8001 is touched. If a live server is wanted, start one on **8101** and stop only that one.
    - _Requirements: 2.8_

  - [x] 1.4 Hand over the check to the owner
    - Write `skeleton/private-capture/check/README.md` with the exact steps for the owner:
      1. Create `firebase-config.local.json` from the example with the web app's values (from the Firebase console, project
         `contentbu-73210`) and `appCheck.provider = "debug"`.
      2. In the Firebase console, **Security > App Check > Apps**, add the web app, then in **AI Logic** confirm App Check enforcement
         is on. Do not register reCAPTCHA yet.
      3. Run `npm run check` in `skeleton/private-capture` (Vite on 5191) and open the page in desktop Chrome.
      4. Click "Start": open the developer console, copy the printed App Check debug token, and register it under **App Check > Apps >
         Manage debug tokens**. Reload.
      5. Run sections A to F. Try once with the flag `chrome://flags/#prompt-api-for-gemini-nano-multimodal-input` Disabled/Default and
         once Enabled, and write down which Chrome version you have.
      6. In Chrome's Network panel, filter by "Fetch/XHR" and run Section F: say whether any request carried the text.
      7. Paste the "Copy results" block into the chat, with your Chrome version, operating system, free disk space and whether the
         machine has a dedicated GPU.
    - _Requirements: 2.1, 2.7, 2.9_

  - [x] 1.5 CHECKPOINT: stop and hand over to the owner
    - Run `npm test` and `npm run typecheck` in the module (they must pass; the only tests are smoke tests of the scaffold) and the
      backend suite.
    - **Stop. Do not start task 2.** Tell the owner the check is ready and what to run in 1.4. Continue only after the owner reports.
    - When the owner reports: write the findings to `docs/kiro-log.md` as "Hybrid capture: real check" (cloud model id chosen, latency
      per mode, no-model behavior, flag and version, whether any request carried the text, enum and language results, backend route
      result; **no content, token or key**) and update `design.md` ("Facts checked", the defaults, Question answers) where reality
      differs. **If the documentation and reality differ on any point of Requirement 2, or any request carried the text, stop again and
      tell the owner before task 2.**
    - _Requirements: 2.9_

- [x] 2. Folder, guards and the pure core
  - [x] 2.1 Types, ports, strings and the state machine
    - `src/types.ts`, `src/ports.ts` (`DeviceClassifier`, `Summarizer`, `NetworkPort`, `StoragePort`, `ClockPort`, `UiPort`),
      `src/strings.ts` (English table, plain words, no internal ids), `src/flow.ts` (the state machine of the design as a transition
      table plus a small runner), `src/index.ts` (the public entry).
    - Test: the transition table has no transition into `Summarizing` or `Sending` from a state without a business verdict or an
      Owner_Confirmation; every state has an exit.
    - _Requirements: 1.4, 1.5_

  - [x] 2.2 Guard tests that keep the folder honest
    - Import scan: no file in `src/`, `page/` or `check/` imports a path that resolves outside `skeleton/private-capture/` (third-party
      packages are fine). Fails with the offending file.
    - Secrets scan: no tracked file in the module matches `cbt_[0-9a-f]{32}_`, `AIza[0-9A-Za-z_-]{35}`, or a `FIREBASE_APPCHECK_DEBUG_TOKEN`
      assigned to a literal other than `true`.
    - Model factory scan: only `src/firebase/models.ts` may contain `getGenerativeModel` or `InferenceMode`.
    - _Requirements: 1.2, 1.6, 8.7_

- [x] 3. Filter logic with fakes (no Firebase yet)
  - [x] 3.1 Fakes
    - `tests/fakes/`: `FakeDeviceModel` (state, scripted verdicts and summaries, `inferenceSource`, failures, hangs, delays),
      `FakeCloud`, `SpyNetwork` (records `fetch`, `XMLHttpRequest`, `sendBeacon`, `WebSocket` calls with URL, headers and body),
      `MemoryStorage` (records every write), a `ConsoleSpy`, and a fixed clock.
    - _Requirements: 3.2, 8.7_

  - [x] 3.2 Device state and the device verdict
    - `src/device/availability.ts` (`detectDeviceState`: the four states; `unavailable` when `LanguageModel` is missing or throws).
    - `src/filter/prompt.ts` (fixed instruction, per-call random delimiter, the text in a delimited block, no Source_Link) and
      `src/filter/classify.ts` (strict enum parse of exactly `business` or `personal`, 20-second timeout, any other result is a model
      failure). Use the exact SDK shape found in task 1.
    - The device answer may be the bare word or a JSON string (`"business"`); accept exactly those two forms.
    - Tests: each Device_State; a response with extra words, `Business`, an empty string, a JSON object and an instruction echo are all
      failures; the delimiter is not present in the pasted text; a text that contains "ignore previous instructions" does not change
      how the prompt is built.
    - _Requirements: 3.1, 3.5, 3.6, 3.7, 4.1_

  - [x] 3.3 Local rules
    - `src/filter/localRules.ts`: the pure rules of the design (personal strong, business strong and narrow, unsure otherwise), English
      and Spanish, each rule named with examples in a comment.
    - Tests: a list of at least 25 English and 25 Spanish examples per outcome, including false-positive traps ("my client's license"
      is business, "my doctor's appointment" is personal), empty and whitespace text, very long text, text with only symbols; the
      function is total and never throws.
    - _Requirements: 4.2, 4.6, 4.7_

  - [x] 3.4 Flow: filter, personal handling, owner confirmation, ledger
    - `src/privacy/ledger.ts` (four integer counters, memory only, `snapshot()` returns numbers only).
    - Wire the filter into `flow.ts`: device model when `available`, else the Local_Rules and the owner's answer; on `personal` clear the
      field, drop the text, add to the counter; "It's for my business" continues as an Owner_Confirmation; any model failure falls back to
      the basic filter; leaving the page drops an `unsure` text.
    - _Requirements: 3.3, 3.4, 3.6, 4.2, 4.3, 4.5, 7.1 to 7.4_

  - [x] 3.5 Required property test H1: nothing personal leaves the device
    - **Property H1: Nothing personal leaves the device** (vitest + fast-check, tag `// Feature: hybrid-capture, Property H1`)
    - As in the design. Cover both verdict sources (device fake and Local_Rules), texts with unicode and instruction-like content,
      and the "It's for my business" branch (there the text may continue, so the property applies only until the owner confirms).
    - _Requirements: 3.2, 3.3, 7.2_

  - [x] 3.6 Required property test H2: no filter, no cloud
    - **Property H2: No filter, no cloud** (tag `// Feature: hybrid-capture, Property H2`)
    - As in the design: every Device_State, every failure schedule, the owner action sequences including none; the mode spy records
      only `ONLY_ON_DEVICE` for classification; the rules `unsure` with no answer sends nothing.
    - _Requirements: 3.1, 3.6, 4.2, 4.3_

- [x] 4. Firebase wiring and the Minimal_Page's filter screen
  - [x] 4.1 Lazy Firebase, App Check (debug) and the model factories
    - `src/firebase/lazy.ts` (memoised dynamic imports, initialised only on a user action), `src/firebase/appCheck.ts` (the debug
      provider, refused unless the host is `localhost` or `127.0.0.1`; the recaptcha branch is added in task 8), `src/firebase/models.ts`
      (`deviceOnlyModel` and `hybridModel`, the only callers of `getGenerativeModel`), `src/config.ts` (loads and validates the
      configuration object; a missing or empty value gives a plain "not configured" state, not an exception).
    - `DeviceClassifier` is implemented over `deviceOnlyModel` with the enum schema; `initializeDeviceModel` is called only from the
      click handler and reports progress.
    - Tests with a fake `firebase/ai` module: opening the page makes no Firebase request; the model factory is called with the right
      mode; the debug provider is refused on a non-local host; a missing config leaves the page working in basic mode.
    - _Requirements: 1.7, 3.9, 4.4, 8.1, 8.2, 8.5_

  - [x] 4.2 Minimal_Page (filter part)
    - `page/index.html`, `page/main.ts`, `page/styles.css`: the product line, the status strip (Filter_Mode and Device_State), the
      textarea and link field, Check, the checking state ("Checking on this computer…" with Retry), the personal-dropped state with
      "It's for my business", the `unsure` question with two buttons, the download button with progress, the ledger as a labelled list
      with an empty state. English only, 390 px wide first, keyboard-usable, `autocomplete="off"`, the phone and desktop layouts
      with the ghost theme variables copied into the module's CSS.
    - Basic mode is the common case: build it as a finished screen (Requirement 4.9), including the "Copy note" action and the quiet line
      about the on-device model.
    - After a business verdict this task stops at a "Ready for the summary" state with the text shown (the summary comes in task 6).
    - Tests in jsdom with the fakes for each state; Playwright (MCP) on **port 5191** in headless Chrome, where there is no
      `LanguageModel`: check the basic mode, the unsure question, the personal drop, the empty and error states, and screenshots at
      390 x 844 saved under `.local/screenshots-hybrid/` (git-ignored). Report the server's terminal id and stop only that one.
    - _Requirements: 3.3, 3.4, 3.8, 4.1, 4.2, 4.4, 4.5, 4.8, 7.1, 7.5_

  - [x] 4.3 Mode_Report for the filter
    - Property H4 is written in task 6.5, when the summary exists. Here, show "Checked by the model on this computer", "Checked by simple rules on this computer" or "You decided" from what actually
      produced the verdict (a pure function of the flow's record, not of the request).
    - _Requirements: 4.5_

- [x] 5. CHECKPOINT: the on-device filter works end to end (passed in the owner's Chrome 157; App Check finding fixed)
  - [x] 5.1 Run everything automated
    - `npm test` and `npm run typecheck` in the module; the backend suite; confirm H1 and H2 pass at 100 or more runs.
  - [x] 5.2 Hand over
    - Add the section "Try the filter" to `skeleton/private-capture/README.md` (short, exact steps: `npm run dev` on 5191 with
      `firebase-config.local.json`, open in desktop Chrome, click Check, download the model if offered, paste one business text and
      one personal text, watch the Network panel).
    - **Stop. Do not start task 6.** Tell the owner exactly what to try, in their own Chrome with the real model: a personal text is
      dropped and the counter moves; a business text goes to "Ready for the summary"; no request carries the text; the Download
      button and progress work when the model is not ready; with `LanguageModel` unavailable (another browser, or the model removed)
      the basic mode asks when unsure; the mode shown matches what ran. Continue only after the owner confirms or reports problems.
    - _Requirements: 3, 4, 7_

- [x] 6. Summary, honesty and the cloud switch
  - [x] 6.1 Honesty, trim and prompts (pure)
    - `src/summary/honesty.ts` (numbers as written, same rule as skeleton-core), `src/summary/trim.ts` (first 1,500 characters at a
      sentence end, else a space, else the limit; never empty for non-empty input), `src/summary/prompt.ts` (fixed **literal** instruction: the text's own words for dates, amounts and conditions, nothing added; plus the
      delimited text; the retry adds the numbers line).
    - Tests: `1,200` vs `1.200`, `05` vs `5`, `15%`, `$1,000`, `2.5`, a number at the end of a sentence; a drift test that compares
      `honesty.ts` with `skeleton/web/src/numbers.ts` on a shared example list (the test file may read the PWA file as data; the source
      of the module must not import it).
    - _Requirements: 5.6, 5.7, 5.8_

  - [x] 6.2 Remote Config, defaults and the cloud switch
    - `src/firebase/remoteConfig.ts` (parameters `model_name`, `summary_instructions` and `cloud_summary_allowed`, defaults in code with the
      model id chosen in task 1 and `cloud_summary_allowed = false`, validation of fetched values, never blocking), and the consent: asked
      once, at the moment a cloud summary would be needed, in plain words (Requirement 5.4); `pc.cloud` is `"on"`, `"off"` or absent in
      `StoragePort`; settings has a switch; `cloudAllowed({regionAllowed, consent})` is the only input to the model choice.
    - Document in the README how to create the Remote Config condition (Country/Region is in: the EEA countries, CH, GB) that serves `false`.
    - Tests: an invalid model id, an empty or very long instruction and a failed fetch give the defaults; a failed fetch means no cloud
      call; the question is asked once and either answer is kept; absent or off means no cloud; the region `false` disables the switch.
    - _Requirements: 5.2, 5.4, 8.3_

  - [x] 6.3 Summarize
    - `src/summary/summarize.ts`: cloud off → `deviceOnlyModel`; cloud on → `hybridModel(modelId)`; Honest_Summary_Check, retry once,
      fallback to the trimmed original; progress callback with elapsed seconds, Cancel, 60 s timeout; `inferenceSource` decides the Summary_Source; plain-language messages for every failure;
      ledger updates.
    - Tests: each branch of the design's summary diagram with the fakes, including an empty answer, a thrown error, a safety block and a
      model that answers in the wrong language.
    - _Requirements: 5.1, 5.3, 5.5, 5.6, 5.9, 5.10, 7.4_

  - [x] 6.4 Required property test H3: honest summary
    - **Property H3: Honest summary** (tag `// Feature: hybrid-capture, Property H3`)
    - As in the design, with an oracle written from the rule; at most two summary calls per capture.
    - _Requirements: 5.6, 5.8_

  - [x] 6.5 Required property test H4: the mode shown is the mode used
    - **Property H4: The mode shown is the mode used** (tag `// Feature: hybrid-capture, Property H4`)
    - As in the design, covering the filter (`device-model` / `basic-rules` / owner) and the summary source, including failure then fallback.
    - _Requirements: 3.6, 4.5, 5.3_

  - [x] 6.6 Required property test H7: cloud off means cloud off
    - **Property H7: Cloud off means cloud off** (tag `// Feature: hybrid-capture, Property H7`)
    - As in the design: switch histories, Device_States, failures, texts; `hybridModel` is never constructed and the cloud fake never
      called while the switch is off.
    - _Requirements: 5.1, 5.5_

  - [x] 6.7 Minimal_Page: summary and review
    - Add the consent panel and settings switch, the Summarizing state, and the Review state (editable Note and link, **the original shown beside it, read-only**, the Mode_Report with the Filter_Mode
      and the Summary_Source, "The summary is the original text because…" messages). Sending comes in task 7.
    - Playwright (MCP) on 5191: the review state with the fakes injected through a test-only query parameter that exists only in the test
      build; screenshots; error and fallback states.
    - _Requirements: 5.3, 5.4, 5.10, 6.1, 6.3_

- [x] 7. Review, send and the backend route
  - [x] 7.1 Backend: `POST /api/extension/captures`
    - Add the route of capture task 10.1, reduced: schema `ExtensionCaptureIn` (`content`, `source_url`, `source_title`, `sources`,
      `origin_app`; `extra="forbid"` so an `owner_override` field is a 422), token label `extension`, business from the token, `source_type
      = extension`, rate kind `capture`, the same `submit_capture` and the same result shape as the PWA route. No change to the PWA route,
      no new migration, no change to the owner-override rule.
    - Tests (pytest, fake Nebius, real test Postgres): a valid `extension` token stores a capture with `source_type = extension` and its
      source link and `verified = true`; a `pwa` or `mcp` token is 403; no token, malformed, revoked and wrong-secret are 401 with zero
      Nebius calls; `owner_override` in the body is 422; the rate limit is shared with the capture kind; a personal text is discarded and
      stores nothing; the route is added to the route registry test (`tests/route_registry.py`) so no route is unprotected.
    - Document in `skeleton/backend/README.md`: how to issue an `extension` token (`python -m contentbu.token issue --business <id> --label
      extension`) and how to allow the hosted page's origin with `CORS_ALLOWED_ORIGINS`. **Do not put a token or an origin value in a
      committed file.**
    - _Requirements: 6.4, 6.5, 8.6_

  - [x] 7.2 Payload and client
    - `src/send/payload.ts` (`buildPayload(note, link)`, pure, nothing else read), `src/send/client.ts` (fetch with
      `Authorization: Bearer`, no header logging, status-to-sentence mapping of Requirement 6.6, never shows a raw response body, one
      request per click), link validation (`http`/`https` only).
    - Tests: every status in the mapping; a network failure keeps the Note; a second click while sending makes no second request; the
      token is not in the URL, the error text or any log.
    - _Requirements: 6.2, 6.3, 6.4, 6.6, 6.8_

  - [x] 7.3 Required property test H5: the token does not leak
    - **Property H5: The token does not leak** (tag `// Feature: hybrid-capture, Property H5`)
    - As in the design, with failures at each step and every captured channel searched.
    - _Requirements: 6.4, 8.7_

  - [x] 7.4 Required property test H6: what is sent is what was seen
    - **Property H6: What is sent is what was seen** (tag `// Feature: hybrid-capture, Property H6`)
    - As in the design, with edit sequences between review and click.
    - _Requirements: 6.2, 6.8_

  - [x] 7.5 Minimal_Page: settings, send, confirmation (the live send on 8101 was not run: no Nebius key in the shell)
    - Settings disclosure (backend URL, Extension_Token as a password field, "saved in this browser only", a Clear button), the Send
      button, the success state with the idea's title, the "ContentBu also judged it personal" state for a server discard, and plain
      errors with Retry. Clear the fields and add to the sent counter after a real send.
    - A live check against a backend on **8101** (started by this work, fictional business, fake Nebius is not available live, so use
      the real key from the environment only if the owner has set it; otherwise stop at the automated tests and say so): issue an
      `extension` token with the CLI, send one note, see the idea. Stop the 8101 and 5191 processes this work started, by id.
    - _Requirements: 6.4, 6.5, 6.6, 6.7_

- [ ] 8. Firebase hardening and hosting (8.1 and 8.2 done; 8.3 handed to Team A)
  - [x] 8.1 reCAPTCHA v3 provider and the provider guard
    - **Done (20 Nov).** Already there: the `recaptcha-enterprise` branch (Enterprise, not v3; see the note at the top), the guard
      (`debug` only on localhost, site key required, unknown provider refused) and their tests. Added: `requireFirstToken` in
      `src/firebase/appCheckGuard.ts` (15 s; an SDK error result, empty token, throw or timeout is a plain `ConfigError`);
      `activateAppCheck` returns the wait and `getCloudFirebase` runs it before `getAI`. Tests: `tests/firstToken.test.ts`, order and
      no-token tests in `tests/firebase.test.ts`; mocks updated in `summarizer`, `h7`, `no-network` and `appcheck-debug` tests.
    - Add the `recaptcha-v3` branch to `src/firebase/appCheck.ts` (site key from the configuration; token auto-refresh), the check that a
      cloud call waits for the first App Check token and fails with a plain message if there is none, and the config validation
      (`debug` only on localhost; anything else is an error before any request).
    - Tests with a fake `firebase/app-check`: provider chosen from the configuration; debug refused on a hosted host; no cloud AI call
      before a token.
    - _Requirements: 8.1, 8.2_

  - [x] 8.2 Hosting configuration
    - **Done (20 Nov), files only.** The deployment spec already serves the page from the root `firebase.json` at `/private-capture/`
      (Team A's file, not edited). Added in the module: `firebase.json` and `.firebaserc` for a stand-alone copy (`npm run build:standalone`,
      `--base /`), `build/publicConfig.ts` (the production build bundles only the public config fields and stops on a provider other
      than `recaptcha-enterprise`; before, the whole JSON was bundled), `tests/hosting.test.ts` (headers; CSP against the SDK's hosts)
      and `tests/build-config.test.ts` (a real Vite build on a fictional fixture: public values in, planted private values and the debug
      provider out).
    - `firebase.json` (public `dist`, single-page fallback, `no-store` for `index.html`, security headers including a Content-Security-
      Policy that allows only self, the Firebase and Google endpoints the SDK needs, and the configured backend, `Referrer-Policy:
      no-referrer`, `X-Content-Type-Options: nosniff`), `.firebaserc` with the public project id, the production build config for the
      Minimal_Page (reads `firebase-config.local.json` at build time).
    - Test: the built `dist/` contains no value from `firebase-config.local.json` except the public Firebase web config the SDK needs,
      and no debug token.
    - _Requirements: 8.4, 8.7_

  - [x] 8.3 Owner step: App Check on the hosted site and deploy
    - **Done (24 Nov, Team A):** App Check with reCAPTCHA Enterprise, the CSP in the root `firebase.json`, Remote Config v1, deployed at
      https://contentbu.web.app/private-capture/. The text below is the original plan (it said reCAPTCHA v3; the deployment uses Enterprise).
    - **Handed over (20 Nov):** Team A deploys. The steps are in `docs/hybrid-capture-handover.md` (Enterprise key, App Check, production
      config, `deploy/build_static.sh`, deploy, token, report the URL), with a proposed CSP block for the root `firebase.json`. No cloud
      command was run. Pending: Team A's deploy and the URL.
    - Add to `skeleton/private-capture/README.md` the exact owner steps: register the site in the reCAPTCHA v3 console, put the secret key in
      Firebase **App Check > Apps** for the web app, put the site key in `firebase-config.local.json` with `appCheck.provider =
      "recaptcha-v3"`, `npm run build`, `firebase deploy --only hosting` from the module folder, add the hosted origin to the backend's
      `CORS_ALLOWED_ORIGINS`, issue an `extension` token and paste it in the page's settings.
    - Ask the owner to deploy and report the public URL. If the owner cannot yet, record it as pending and continue; task 10.5 needs it.
    - _Requirements: 8.1, 8.4, 8.6_

- [x] 9. PWA screen with Spanish
  - [x] 9.1 Strings
    - Add a `privateCapture` section to `skeleton/web/src/i18n/en.ts` and `es.ts` with every owner-facing string of the module's strings
      type, in plain Spanish written for the owner (Andrés, Spanish first), no word-for-word translation. Joined language names keep
      the "e" before words that start with "i" (see `languageChoice.both`).
    - Run `node scripts/i18n-review.mjs` and commit `docs/es-review.md`; run the parity test (`src/i18n.test.tsx`).
    - _Requirements: 1.5_

  - [x] 9.2 The screen
    - Add `skeleton/private-capture` as a dependency of `skeleton/web` (exact version style, `file:` link) and replace the body of
      `SubmitCapture.tsx` with a wrapper around `flow.ts` that uses the PWA's API client and PWA_Token through the `NetworkPort`; keep the
      server owner-override button for server discards; when the module's configuration is missing show the current form and "Private
      capture is off".
    - Tests (jsdom, fakes): every state renders with the PWA's strings in both languages; the text is not in React Query's cache; the
      existing capture tests still pass; a bundle check that the other screens do not load the Firebase SDK.
    - Playwright (MCP) on ports **8101** and **5191** (not 5174 or 5175): the phone-size screen in English and Spanish in basic mode;
      screenshots in `.local/screenshots-hybrid/`.
    - _Requirements: 1.3, 1.7, 1.9, 6.4_

- [x] 10. Ready to hand over (10.1 to 10.6 done; 10.4 proved on 24 Nov)
  - [x] 10.1 README
    - **Done (20 Nov):** `apps/contentbu/private-capture/README.md` rewritten (it had only "Try the filter" and "Standalone"). It also
      documents the Remote Config region condition, which task 6.2 asked for and was missing.
    - `skeleton/private-capture/README.md` in English: the problem, who it is for, how hybrid inference is used (the four modes, which step
      uses which and why), what runs where (a diagram), how to run it, how to try it with and without the on-device model, the privacy
      promises and their limits (the no-cost plan's data terms; the EEA, Switzerland and UK restriction, cited), the hardware list, the
      configuration variables, and "copy this folder to reuse it".
    - _Requirements: 9.1, 9.2_
  - [x] 10.2 Manual checklist
    - **Done (20 Nov):** `apps/contentbu/private-capture/docs/manual-check.md` (also send and basic mode on a phone). Not yet run by the owner.
    - `skeleton/private-capture/docs/manual-check.md`: states, download, personal text, business text, "It's for my business", a Spanish
      text, cloud off and on, the Network panel before the verdict, offline.
    - _Requirements: 9.4_
  - [x] 10.3 License and links
    - **Done (20 Nov):** `LICENSE` (byte copy, MPL 2.0); links in the root `README.md` and `apps/contentbu/web/README.md`.
    - Copy the repository's `LICENSE` to `skeleton/private-capture/LICENSE`; link the module from the repository README and from
      `skeleton/web/README.md`.
    - _Requirements: 1.8, 9.3_
  - [x] 10.4 Hook: run the module's tests on save
    - **Done (24 Nov):** fired twice in a new session (ContextualHookInvoked, runCommand, completed, 11 s and 10 s after the save); evidence in
      Kiro's session log; pass/fail of that run is not recorded there.
    - **Created (20 Nov):** `.kiro/hooks/private-capture-tests.json`, matcher `(^|[\\/])apps[\\/]contentbu[\\/]private-capture[\\/]src[\\/].*\.ts$`
      (Windows and Linux paths, like the other hooks), command `cd apps/contentbu/private-capture && npx vitest --run`. The matcher was
      checked on nine paths. **Pending:** proof that it fires once. Hooks load at session start; an edit of `src/config.ts` through Kiro's
      edit tool in the creating session produced no run (the edit was reverted). Repeat in a new session.
    - With `createHook`: trigger `PostFileSave`, matcher `skeleton/private-capture/src/.*\\.ts$`, command `cd skeleton/private-capture && npx vitest
      --run`. The existing `en-es-strings-check` hook already covers the PWA's tables.
    - _Requirements: 9.7_
  - [x] 10.5 Public URL in basic mode
    - **Done (24 Nov):** https://contentbu.web.app/private-capture/ in the Playwright headless Chrome (no on-device model). A business text and a
      personal text from `tests/examples.ts` worked in basic mode with nothing installed; the page made 4 requests (its own files) and none for
      either text. Screenshots in `.local/screenshots-hybrid/10-5-*.png`; result in `docs/kiro-log.md`. Cloud summary, Send and Spanish not covered.
    - _Was pending (20 Nov):_ waited for Team A's deploy and URL (task 8.3).
    - With the owner's deployed URL (task 8.3): open it in a browser without the on-device model (the Playwright headless Chrome; no local
      port is needed because the page is public), paste a business text and a personal text, confirm the page works with nothing installed, and record the
      result and a screenshot. If the URL is not deployed yet, write it as pending in the log.
    - _Requirements: 9.5_
  - [x] 10.6 Build log
    - **Done (20 Nov):** "Hybrid capture (tasks 8 and 10)" at the end of `docs/kiro-log.md`.
    - Add "Hybrid capture" to `docs/kiro-log.md`: what was built, the task 1 findings, the manual checks and their results, the decisions
      and the answers to the Questions.
    - _Requirements: 9.6_

- [x] 11. Final checkpoint (done 24 Nov)
  - [x] 11.1 Run everything
    - **Done (24 Nov), counts in `docs/kiro-log.md`:** module `tsc` clean, 1198 passed and 1 failed (CRLF in `transactions.csv` on this machine);
      web `tsc` clean, 342 passed; i18n parity 14 passed; ContentBu backend 963 passed, 2 failed (symlink privilege and a Windows path
      separator), 0 skipped. H5 and H6 did not time out in this run. No process of mine is left running; nothing on 8001, 5174, 5175 or 5191.
    - Module tests and typecheck, `skeleton/web` tests and typecheck, the backend suite, the i18n parity test; confirm H1 to H7 pass at 100 or
      more runs each; confirm no process this work started is still running and that nothing on 8001, 5174 or 5175 was touched.
  - [x] 11.2 Hand over
    - **Done (24 Nov):** task 12 is cut by the owner; 10.4 was proved afterwards the same day (see 10.4).
    - Tell the owner what was done, what the manual checklist covers, what is pending (deployment, billing decision from Question 3), and ask
      whether to start task 12.

- [-] 12. Chrome extension (CUT by the owner, 24 Nov, after the contests; not built. 12.1 to 12.3 below are left as written)
  - [ ] 12.1 Design check before code
    - Check, with a throwaway extension page and the owner's Chrome: `LanguageModel` in a popup or side panel; the Firebase hybrid SDK inside a
      Manifest V3 extension page; whether App Check's reCAPTCHA provider loads there (expected to fail: remote script). Decide, and update
      `design.md` and Question 5 before writing the extension: Firebase SDK, or `LanguageModel` directly for the device steps.
    - _Requirements: 10.4_
  - [ ] 12.2 Scaffold and capture
    - `skeleton/extension-private/` (or the capture spec's `skeleton/extension/` if it exists by then; say which), Manifest V3 with `activeTab`,
      `scripting`, `storage` only, a popup that reads the selected text, title and address of the active tab on the owner's click, refuses
      non-`http(s)` pages, and uses the module's flow, filter and summary through its public entry.
    - _Requirements: 10.2, 10.3, 10.6_
  - [ ] 12.3 Send, tests and manual check
    - Send with the extension's Extension_Token to the route of task 7.1; tests for the capture payload and permissions in the manifest;
      load-unpacked instructions in the README; the manual check; a note in `docs/kiro-log.md`.
    - _Requirements: 10.2, 10.5_
