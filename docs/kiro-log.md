# Kiro build log

Running log of how ContentBu is built with Kiro. Newest entries at the bottom.

## Capture: MCP spike (task 1 of the capture spec)

Date: 2026-11-08.

What was built:

- `contentbu/mcp_server/server.py`: one MCP tool, `save_for_content(content, sources, origin_app)`, on the official `mcp`
  SDK.
- `contentbu/mcp_server/gateway.py`: an ASGI gateway that authenticates `/mcp/<token>` before any MCP parsing and
  rewrites the path to `/mcp`, so the SDK never sees the token.
- `create_app(..., spike_mcp=SpikeMcpConfig(token, business_id))` plus a FastAPI lifespan that runs the SDK session
  manager. Enabled only when `SPIKE_MCP_TOKEN` and `SPIKE_BUSINESS_ID` are set.
- `tests/test_mcp_spike.py`: 10 tests with the SDK client over an in-process ASGI transport; fakes only.

SDK choice: `mcp==2.3.0` (pinned exactly). The 2.x API matches the design: `MCPServer` (successor of `FastMCP`),
`@mcp.tool`, `streamable_http_app(stateless_http=True, json_response=True, streamable_http_path="/mcp")`,
`session_manager.run()` in the host lifespan, `ToolError` for tool errors. No fallback to 1.x was needed.

Findings during the spike:

- The SDK's DNS-rebinding check accepts only exact hostnames or `host:*` port wildcards, so it cannot allow a quick
  tunnel's random `*.trycloudflare.com` name. The spike turns it off (the secret path authenticates); task 6 configures
  `MCP_ALLOWED_HOSTS` for fixed hostnames.
- The SDK prefixes tool errors with "Error executing tool save_for_content: ". A tool error text is therefore
  `Error executing tool ...: <our sentence>`; tests assert on the ending.
- The MCP client in 2.3.0 uses `httpx2`, not `httpx`.
- The auth context travels to the tool in a `ContextVar` set by the gateway; it reaches the tool in stateless mode
  (checked by the tests, which resolve the business through it).
- Something already listens on port 8001 on the dev machine (an older ContentBu backend without the MCP route). Stop it
  before running the spike on 8001.
- `cloudflared` is not installed on the dev machine yet.

Manual check with a real Claude custom connector (claude.ai web, Cloudflare quick tunnel
`cloudflared tunnel --url http://localhost:8001`, connector URL `https://<random>.trycloudflare.com/mcp/<token>`, no
authentication). Done by the owner.

- Adding the connector by URL worked. `save_for_content` was called when the owner said "save this for content".
- Claude sends only the content it writes into the tool call, never the chat.
- Test 1 (Claude answered from memory): 0 source links. The idea title said "2025" although the capture contained no
  year. The idea generator invented the number.
- Test 2 (Claude looked up irs.gov first): 4 source links with titles (Form 1040-ES 2026, IRS FAQ, Publications 505 and
  509) and `origin_app=Claude`. The idea was correct and timely.
- Test 3 (a personal sentence): discarded. Counter 0 to 1, nothing stored, one classification call only.

What this changed in the capture spec:

1. A capture saved without source links is unverified: its numbers cannot be published until the owner adds a source
   (Test 1 showed the model will save from memory).
2. The tool description now tells the model to look up and cite sources before saving, and the tool result says plainly
   when it saved without any.
3. The idea number guard (digits in an idea must come from its captures) applies to every capture, not only search
   queries (Test 1: an invented "2025" in an idea title).
4. The idea and generation prompts get today's date in the business time zone, so "timely" is judged against the real
   date and the model does not assume a year.

## Capture: task 2 (origin, verified captures, idea guard, date)

Date: 2026-11-08.

Built after the Claude check (see the four changes above):

- Migration `0003`: capture origin columns and `verified`, `api_tokens`, `rate_events`, `business_profiles.timezone`.
  `alembic check` shows no drift; a test migrates a database holding old rows and checks they stay valid.
- `contentbu/origin.py` (pure): URL/origin validation, `compute_verified`, `is_search_query`. `submit_capture` takes a
  `CaptureOrigin` and refuses an override off the manual channel inside the service.
- Unverified captures: claims carry `verified`; `NumberCoverageCheck` counts only verified claims and reports
  `unverified_numbers`; claims citing a search query are dropped ("a search query is a topic, not a source").
- Idea number guard for every capture (`services/idea_guard.py`): one retry naming the invented numbers, then a
  title from the capture's first line.
- Prompts get today's date in the business time zone, and the origin, trust and kind of each capture.
- MCP spike tool: description asks the model to look up and cite sources, stores the origin, and says plainly when it
  saved without sources.
- Property tests C1, C4, C9, C10 and C11 pass (fakes only). Backend suite: 417 passed.

Decisions made while building:

- `origin.py` is top level, not under `services/`: the repository imports it and `services/` imports the repository.
- A search-query capture is always unverified, even though the extension attaches the search URL as its link.
- The idea guard allows numbers from the capture text and from source link titles, not from URLs.
- `BusinessContext` was left as topics and audience only (a skeleton-core test pins that); the time zone is bound to
  the Nebius components at construction instead.

## Capture: tasks 3 to 7 (tokens, rate limits, log redaction, the full MCP tool)

Date: 2026-11-08.

- Tokens: `cbt_<id>_<secret>`, SHA-256 of the secret only, three labels (`mcp`, `extension`, `pwa`), CLI to issue, list
  and revoke. Writes and Nebius spending routes need a `pwa` token; reads stay open. 401, 403, 404 as designed, and a
  422 handler that never echoes the submitted value.
- Add a source to a capture (Requirement 11.5): the capture becomes verified and its draft and approved posts are
  re-checked, so a post blocked by an unverified number can be approved afterwards.
- Rate limit per token (30 captures and 30 generations per sliding hour, in the database, row-locked); edits count as
  generations; a 429 carries `Retry-After`.
- Log redaction (record factory plus filter plus our own access log) and the secret-hygiene property.
- MCP: the spike's shared token is gone. `/mcp/<token>` (or a bearer header on `/mcp`) with an `mcp` token, label scope,
  caps, rate limit, plain results. Spike settings removed.
- Properties C2, C3 and C8 added; C1, C4, C9, C10, C11 still pass. Backend suite: 479 passed.

Open: the manual Claude connector check against the real-token URL (task 7). The PWA does not send a token yet, so its
write actions answer 401 until task 8.

## Construction: vision model check
Date: 2026-11-13. Tool: `skeleton/backend/scripts/vision_check.py` (real Nebius calls, one real job photo kept in the gitignored
`.local/`; no photo content is recorded here).
- Model id: `nvidia/Nemotron-3.5-Super-VL` (found through `models.list`; the dot in `3.5` differs from the `3_5` of the text models).
- Response mode: an image data URL together with `response_format: json_schema` (strict) works, and so do `json_object` and plain
  text. The describer will use `json_schema`.
- Reasoning: off is enough. Off: 3.0 to 3.5 s, about 65 output tokens. On: 5.7 s, 604 output tokens (about 1.6x the cost), same quality.
  Default: `"vision": false` in `NEBIUS_REASONING_BY_PURPOSE`.
- Cost with Nebius's published rate ($0.30 in / $0.90 out per 1M tokens, [Nebius blog](https://nebius.com/blog/posts/three-new-open-weight-models-from-us-companies-give-builders-more-choice)):
  a 1350x1800 photo is about 2,570 input tokens, so one description costs about $0.0008 (reasoning off).
- Honesty: with no note the model invented no city, client or price. With a note naming a city, a client and a brand, it used none
  of them (it described only the visible scene). It did read legible brand text printed in the photo and a logo on a device, which
  is true to the photo; the capitalized-word guard (design, task 3.4) will strip those unless the owner names them in the note.
- Decision: `NEBIUS_VISION_MODEL` default `nvidia/Nemotron-3.5-Super-VL`, rate entry added to `NEBIUS_MODEL_RATES`, `vision` reasoning off.
- Spec changes the same day: photos are stored in PostgreSQL (Cloud Run has no persistent disk), the language choice goes in
  Settings, and a Playwright MCP subtask was added before the phone-size check.

## Construction: tasks 1 and 2 (backend)
Date: 2026-11-13.
- Numbers are reported as written (`$1,000`, `2.5`, `15%`); a written number is covered only if all its digit runs are, so `1,200`
  and `1.200` match across English and Spanish. The web `failedChecks.ts` accepts the same form.
- Generic style-pack capabilities with defaults (`languages`, `capture_inputs`, `rule_data_fields`, `required_lines`, `trade_terms`).
  Professional-services declares none and its files did not change.
- Migration `0004`: profile `rule_data` and `owner_language`, `content_posts.texts` (an ordered array), `owner_edits.language`.
  A test migrates a database with old rows and checks the downgrade fails loudly with a two-language post.
- One place builds the Caption, the check context and the report (`run_post_checks`); generation, edit and add-source use it.
  New generic check `required_lines`; `length_limit` and `number_coverage` take a context.
- The seed refuses any `TODO(owner)` marker (paths only, nothing written) and invalid rule data; `PUT profile` does the same
  with a 422 that never echoes values. Every error body now carries a stable `code`.
- `apps/construction/`: pack, four prompts, READMEs and the Master of the Fixes profile with brief facts and TODO markers only.
  Tests use a fictional `Test Contractor` (license `0000000`) built at run time.
- Properties K2, K3, K4, K7 and K9 pass (K2 also against the database). Backend suite: 548 passed. Web: typecheck, build, 30 tests.

## Construction: tasks 3.8 to 3.11 (PWA, phone-size check, checkpoint)
Date: 2026-11-14.
- **Review fixes first.** The generation prompt keeps the three lines added in review (no citations inside a text, contact details
  only in the closing invitation, the exact JSON shape with claims first); a test checks the rendered prompt holds the rule and ends
  with the output shape. The photo describer is told not to restate or mention the owner's note. The photo screen asks "What was the
  job? (optional)" in plain words and does not require it. `temp_business` now cleans up in `finally` (before, a failing test body
  skipped the cleanup).
- **Backend suite time.** 227 s to 149 s on a quiet machine (about 200 s while a browser and other apps use the CPU). Causes: the
  asyncpg connection negotiated TLS to a database on localhost (the test engine now turns TLS off and uses `synchronous_commit=off`,
  for a local database only), and the two generator-context properties seeded the same scenario twice (merged into one test with both
  layers, every assertion kept). `pytest-xdist` would help more but needs one database per worker and the database role cannot create
  databases, so it was not added. No property was weakened (100 examples each).
- **PWA.** `i18n/` with the typed English table, `AppSetupProvider` (`GET /app`), routing by `capture_inputs`, the photo screen
  (browser downscale to 2048 px JPEG, multipart, note, discard message with override, retry, unreadable-photo message), the languages
  selector (preselected from `default_languages`, sent as `languages`, absent for one language, saved as default in Settings through
  `PUT profile`), thumbnails and photo provenance on the Idea Board, and Post View with the photo, download link, one block per
  language with its own edit, caption length with each share, the missing license line named by language, and the different-numbers
  note. Web: typecheck, build and 62 tests pass.
- **Playwright MCP.** `@playwright/mcp@0.0.85` runs headless Chromium (browser installed with
  `npx @playwright/mcp install-browser chrome-for-testing`) and reports a 390x844 viewport. The owner added
  `.kiro/settings/mcp.json` with this server, and Kiro's own MCP connection was confirmed on 2026-11-14 (page opened, viewport
  390x844, screenshot saved). The 3.10 phone check was driven earlier through a small stdio client script; later checks use
  Kiro's connection.
- **Phone-size check (390x844, real Nebius, fictional `Test Contractor`, license `0000000`, apps directory outside the repo).**
  Photo with a note, idea, Instagram post in English and Spanish with the license line in both, Spanish edited, approved.
  Screenshots are kept locally in `.local/screenshots-task-3.10/` and are not committed (they show a client's photo; `.local/` is gitignored). Latency: upload + describe + classify + idea 9.1 s; generate
  8.0 s. Cost: two vision calls (the guard retried a description that named a brand) $0.00167, classification $0.00002, idea
  $0.00008, generation $0.00146, two reviews $0.00011; total $0.0033 for the whole path. The fictional business was deleted afterwards.
- Noticed: on a full-page screenshot the fixed bottom nav overlaps the last card row; in a real viewport the page scrolls past it.
## Construction: tasks 5 and 6.1 (Spanish UI, language choice, EN/ES hook)
Date: 2026-11-14.
- **Playwright MCP (3.9 closed).** Kiro's own connection to the `playwright` server in `.kiro/settings/mcp.json` works: page opened,
  viewport 390x844, screenshot saved. The Spanish check below used it, not a script.
- **Screenshots are kept locally.** They show a client's photo, so they are not committed: the 3.10 set is in
  `.local/screenshots-task-3.10/` and the Spanish and English set in `.local/screenshots/` (`.local/` is gitignored).
- **Review fix: no internal label.** The claim source in Post View printed the stored `content` ("Owner's note: Muro de
  contención…"). A photo now shows the owner's note, else the photo description (`photoAbout`, one helper shared with the provenance
  line); an older row with neither field gets the text out of `content` without its labels. Property K8 covers both languages.
- **Spanish UI.** `i18n/es.ts` is typed against `en.ts`; every owner-facing string moved into the tables, including provenance, failed
  checks, states, the photo screen and Post View. `ApiError` carries only `status`, `code` and params; `describeError(t, error)` writes
  the sentence, and an unknown code gets the generic one (the server's English text is never shown). Dropped claims use their `code`.
  Dates and numbers follow the locale (`Intl`).
- **Language choice.** Settings has "English / Español". Order: the device's stored choice, else the business's `owner_language`, else
  English; an unknown stored value is ignored. It changes the app at once and does not change the languages of posts.
- **Owner language in the prompts.** `BusinessContext` now carries `owner_language`, so the idea prompt receives it (before, only the
  generation and review prompts did). A live check showed the model answered in English when the instruction sat in the middle of
  the prompt; it now sits next to the output format and says "even when the captures are in English". professional-services renders
  unchanged.
- **Tests.** `i18n.test.tsx`: same keys and placeholders in both tables, a scan for JSX text outside the tables (checked by adding a
  literal on purpose), the language choice, and K8. `docs/es-review.md` is generated by `skeleton/web/scripts/i18n-review.mjs`.
  Hook `en-es-strings-check` runs the parity test when a file in `skeleton/web/src/i18n/` is saved.
- **Phone-size check (390x844, fictional `Test Contractor`, apps directory in `/tmp`, real Nebius).** Settings, empty idea board, photo
  screen, the "discarded as personal" state with its override button (the classifier discarded the photo once), a 401 error state, the
  idea board, the two-language Post View, then the same screens in English. The business, its token and the temp files were removed.
- Noticed: stopping a background uvicorn from the tool left the server process running on the port, so a stale server answered and
  the first idea came out in English. Killed by PID and restarted.
- Suites: backend 669 passed; web typecheck, build, 78 tests.


## Hybrid capture: real check (task 1, prepared; the owner's run is pending)

- **Spec approved with answers** (14 Nov): dedicated `POST /api/extension/captures`; the server's decision wins on the minimal page; stay on
  the no-cost plan; the cloud summary is asked once, at the moment it is needed, and the answer is kept on the device; basic mode is a
  finished screen. The EEA/CH/UK restriction was confirmed by the owner on the terms page.
- **Remote Config can condition by country on the web.** Client templates have a Country/Region rule ("is in", decided from the request's IP
  address or Analytics). So a parameter `cloud_summary_allowed` (code default `false`, template `true`, `false` for the EEA, Switzerland and the
  UK) turns the cloud summary off there. It fails closed and is a best effort.
- **SDK read (firebase 13.3.0, pinned exactly).** Differences from the documentation: structured output on the device is
  `onDeviceParams.promptOptions.responseConstraint`, not `responseSchema`; with no `expectedInputs` the SDK asks for text and image, English
  only (probably why the Firebase page mentions the multimodal flag); `inferenceSource` values are `"on_device"` / `"in_cloud"`; `ONLY_ON_DEVICE`
  with a downloadable model waits for the download, so our code must call it only when the state is `available`; default cloud model
  `gemini-3.5-flash-lite`.
- **Chrome.** A new setting "On-device AI" (`chrome://settings/ai`). Headless Chrome 158 exposes `LanguageModel` but answers `unavailable`.
- **Backend route check** (`skeleton/backend/scripts/extension_route_check.py`): an `extension` token gets 403 on
  `POST /api/businesses/{id}/captures` and 404 on `POST /api/extension/captures` (not built); a CORS preflight from the hosted origin is
  refused (405) with no setting and allowed (200, `Authorization` and `Content-Type` allowed) with `CORS_ALLOWED_ORIGINS` set. Zero Nebius calls.
- **Check page** at `skeleton/private-capture/check/` (port 5191), loaded in headless Chrome to confirm it runs; the real runs need the owner's
  Chrome, App Check debug token and Firebase configuration. Steps are in `check/README.md`.

### Hybrid capture: real check results (owner, 14 Nov 2026)

Environment: Chrome 157.0.8103.78, Ubuntu 26.04, 403 GB free on the profile drive, integrated graphics (Intel Iris Xe, no dedicated GPU),
16 GB RAM. Flag `prompt-api-for-gemini-nano-multimodal-input` Enabled. The raw results block arrived later (saved git-ignored in
`skeleton/private-capture/.local/check-results-2026-11-15.json`); the numbers below are from it.

- App Check with the debug token works against AI Logic. All four modes work.
- **Network watch (section F): no request at all during on-device classification.** The core promise holds with the real SDK and model.
- On-device enum classification works in English and Spanish, about 2 s each. The cloud-style `responseSchema` is ignored on the device (as
  read in the SDK); the device uses `promptOptions.responseConstraint`.
- Cloud model: `gemini-3.5-flash-lite` works and is the default. `gemini-3.8-flash` returned a 500 "high demand" after 17 s.
- On-device summary: 6.5 s (15 s on the first call): the screen needs a clear progress state.
- The on-device summary once added an interpretation the text did not state ("valid until March 12th" for "12 Mar"). The number check cannot
  catch that. Decisions: literal summary instructions (keep the text's own words, add nothing), and the original always shown beside the Note.
- Portuguese: availability said `unavailable` but the call answered. The module does not rely on language errors; a model failure never counts
  as `business`.
- **Real numbers (section A to F).** Device: 12 CPU cores, 16 GB RAM, Intel Iris Xe (integrated), browser storage quota 11 GB.
  `LanguageModel.availability()` says `available` for text en/es and for text plus image, and `unavailable` when Portuguese is requested.
  The four modes (same short text): `PREFER_ON_DEVICE` 15,409 ms (`on_device`), `ONLY_ON_DEVICE` 6,526 ms (`on_device`), `PREFER_IN_CLOUD`
  1,246 ms (`in_cloud`), `ONLY_IN_CLOUD` 1,224 ms (`in_cloud`). Cloud model ids: `gemini-3.8-flash` failed with 500 "high demand" after 17,536 ms;
  `gemini-3.5-flash-lite` 2,910 ms; the SDK default 5,482 ms. Enum on the device (`responseConstraint`): English business 2,890 ms, Spanish
  business 2,188 ms, English personal 2,208 ms, German 2,145 ms (`business`), Portuguese 2,137 ms (answered `personal`, so the language
  error is not relied on); every enum answer arrives as a JSON string (`"business"`), which confirms the parser. JSON object output on the
  device 2,694 ms. The cloud-style `responseSchema` is ignored on the device (answer came back unconstrained, `business\n`, 1,675 ms).
  Section F: one on-device classification, 1,885 ms, `on_device`, zero requests, no request carried the text. Over the whole session the
  only non-cloud-mode request was one App Check debug-token exchange; the cloud modes (B, C) carry the text by design.
  Correction: the owner's first message said 403 GB free; the browser's own storage quota figure is 11 GB.
- **Not yet run, moved to the task 5 checkpoint:** the pass with the flag on Default, and section D (no model). Not blocking.
- Spec changes: default model, Requirements 4.1, 5.7, 5.11, 6.1, design (prompt, progress, review), tasks 3.2, 6.1, 6.3, 6.7.

### Hybrid capture: tasks 2 to 5 (filter end to end, waiting for the owner)

- **Built** in `skeleton/private-capture/`: types, ports, state machine with a transition table that `go()` enforces, device-state detection
  (text only, `en`/`es`), device verdict with a per-call marker and strict enum parsing (accepts the bare word or its JSON string), local
  rules (EN and ES), session ledger (numbers only), Firebase wiring (lazy, App Check debug on localhost only, two model factories in one
  file, device port that refuses any answer not marked `on_device`), and the Minimal_Page filter screen (basic mode finished, with Copy note).
- **Tests:** 236 (vitest + fast-check, fakes only). H1 and H2 are property tests at 150 and 200 runs; each was shown to fail when the code is
  broken on purpose (clear step removed; classification allowed when the model is unavailable). Guards: no import outside the folder, no
  token/key/debug-token value, `getGenerativeModel` only in `models.ts`, the classification path never touches the hybrid factory.
- **Bug found by the existing backend suite:** K9 ("the skeleton names no industry") failed on trade words in the local rules. Fixed: generic
  terms plus `extraTerms` from the business. Backend: 669 passed after the fix (one run 668 + 1 fixed, then the file re-run: 16 passed).
- **Playwright (headless Chrome 158, port 5192, 390 px):** basic mode, the unsure question, the personal drop: the field empties, `localStorage` and
  `sessionStorage` stay empty, the ledger counts 1, and no request leaves the origin. Screenshots in `.local/screenshots-hybrid/`.
- **Left for the checkpoint (owner's Chrome):** real model through the page (states, download, personal and business text, Network panel),
  the flag on Default, section D (no model), and whether the device answer arrives bare or as a JSON string.

### Hybrid capture: task 5 checkpoint result and the App Check fix

- **Checkpoint passed** in the owner's Chrome 157 (model available): business text Ready in a few seconds, "Checked by the model on this
  computer"; personal text dropped with "Nothing was sent". Basic mode in a browser without the model: personal text dropped with no request and
  empty storage; a business text with no extra terms asked the owner.
- **Finding (owner's Network panel):** the first Check loaded Firebase and App Check, and App Check loaded reCAPTCHA from www.google.com
  (`api.js`, `recaptcha__en.js`, an `anchor` document, a stylesheet). No request carried the text, but the screen says "It does not go online".
  Cause, read in the installed SDK: `ReCaptchaV3Provider.initialize()` loads the script even in debug mode, and `initializeAppCheck` also
  starts the debug token exchange. The AI service reads App Check when it is created, so App Check cannot simply be started later on the same service.
- **Fix:** `getFirebase` now builds the app and the AI service with **no App Check** (the on-device model needs none; the SDK was not asked to
  attest anything). `getCloudFirebase` creates a second app named `cloud`, activates App Check on it, and only then creates its AI service; it is
  called only by a cloud summary. The debug provider is a no-op `CustomProvider` (in debug mode the SDK never asks it for a token), so no
  reCAPTCHA script loads. The SDK can create an `ONLY_ON_DEVICE` model without App Check; no alternative was needed.
- **Tests:** `appcheck-debug.test.ts` runs the real App Check SDK in jsdom (it reproduced the `www.google.com/recaptcha/api.js` script with the old
  provider and passes with the new one); `no-network.property.test.ts` (H8, 100 runs) drives the real wiring over a faked SDK: no request, no DOM
  element injected, no App Check module loaded or started, no `cloud` app; a mutation that routes the device path through the cloud service fails it.
  In headless Chrome (port 5193, a stand-in `LanguageModel` injected, the **real** Firebase SDK and the owner's config) a full Check and
  on-device summary made 4 same-origin module loads and no other request. The real model in the owner's Chrome is still to be confirmed by the
  owner's Network panel.

### Hybrid capture: tasks 6 and 7

- **Summary (6):** `honesty.ts`, `trim.ts`, `prompt.ts`, `privacy/cloud.ts` (`cloudAllowed`, `chooseSummaryMode`), `firebase/remoteConfig.ts`,
  `firebase/summarizer.ts`, `summary/summarize.ts`. Decisions: (1) the device model summarizes whenever it is `available`, whatever the cloud switch
  says; the cloud (`hybridModel`, App Check, Remote Config) is used only when the device cannot, so nothing reaches the network for a device
  summary; (2) with the switch off no Remote Config request is made at all; (3) the number check compares numbers **as written** (`1,200` is not
  `1.200`, `200` is not `1,200`, `05` is not `5`), stricter than the server's digit-run check, because a summary has no reason to rewrite a number;
  its fallback is the original, which is always safe; (4) Remote Config uses the default app, so it needs no App Check (if the owner enforces App
  Check on Remote Config, move it to the `cloud` app); (5) there is no language rule: an answer in another language is the owner's to review.
- **Send (7):** `send/payload.ts`, `send/client.ts`, `settings.ts`; the Minimal_Page has Settings (cloud switch, address, token as a password
  field, never shown again), the review screen with the original beside the Note, and sent/discarded/error states. The screen trims the link field
  at the click so the field shows what is sent.
- **Backend:** `POST /api/extension/captures` (`ExtensionCaptureIn`, `extra="forbid"`, `extension` token, business from the token,
  `source_type = extension`, shared capture rate budget, same result shape; a discard answers `override_available: false`). 14 tests in
  `test_extension_capture.py`, registry entry `TOKEN_SCOPED`. Documented in the backend README.
- **Properties:** H3, H4, H5, H6, H7 (plus H8) pass at 60 to 300 runs; each was shown to fail when the code is broken on purpose (honesty always
  true, a third call, wrong source, token logged or put in the URL, note altered before sending, consent ignored).
- **Playwright (fakes build on port 5192, 390 px):** review with the original read-only beside the Note, basic mode as a finished screen, the
  cloud question, progress with Cancel, fallback for an invented number, send error keeping the edits, settings. Screenshots in
  `.local/screenshots-task-6.7/`. Fakes load only with `vite --mode fakes` and `?fakes=`.
- **Not done:** the live send against a backend on 8101 (no Nebius key in this shell and `.env` is not read). Everything else is covered by the
  fake-Nebius route tests.
- **Results:** private-capture 403 tests, backend 682 passed, web 78 passed.

### Hybrid capture: task 9 (private capture inside the PWA)

- **Module changes:** `Strings` split into `CoreStrings` (what the PWA must supply) and `PageStrings` (backend address and token, Minimal_Page only);
  `noteIsOriginal` and `sendError` became records so the PWA's parity test can check them; `modeLine` moved to `src/modeLine.ts`; `package.json` has
  `main`/`exports`; `index.ts` exports the Firebase ports, none of which imports the SDK statically. `FlowDeps.extraTerms` carries the profile topics
  to the simple rules. A server discard on the PWA route can be overridden: `SendResult.discarded.overrideAvailable`, `SendPort.send(payload, {ownerOverride})`
  and `flow.sendOverride()` (the Note is kept for that one choice; the transition table is unchanged).
- **PWA:** `privateCapture` section in `en.ts` and `es.ts` (plain Spanish, tú); `api.submitCapture(content, override, origin?)` adds the link only when there is one;
  `screens/PrivateCapture.tsx` draws the flow with the PWA's strings and sends through `api.submitCapture` with the PWA_Token (the text is in no query or
  mutation cache; the mutation cache stays empty). `SubmitCapture` shows it when the module's `firebase-config.local.json` exists, else the old form with "Private capture is off".
  Tests always run with no configuration unless they provide one (`MODE === "test"`), so no web test can reach Firebase.
- **K9:** the strings name no industry or network. The backend suite (including the K9 scan of the whole skeleton) passes.
- **Bundle:** `bundle.test.ts` builds the app and checks that the SDK chunks are not loaded from the entry chunk; a real build shows the entry has no SDK code
  and the HTML preloads nothing from it.
- **Checks (headless Chrome, 390 px, web on 5194 with the API mocked in the browser; no 8101 backend was needed):** the screen in English and Spanish in
  basic mode: review, send (one POST with the note and link, `owner_override: false`), confirmation with a link to the ideas. Screenshots in
  `.local/screenshots-hybrid/pwa-*`. One observation: with a Firebase setup and no on-device model, the first capture asks Remote Config for the region
  (a neutral request to Google, no text) before the cloud question; without a setup nothing is requested. I blocked it in the check.
- **Results:** private-capture 406 tests, web 100, backend 682 passed.


### Hybrid capture: three fixes after the task 9 review

- **Topics did not reach the basic rules.** `businessTermCount` counted a topic only if the **whole topic string** appeared in the text, so
  "Kitchen remodeling: what changes the cost and what can stay" never matched anything; and even split, the text had one trade term, not the two the
  rule needs. Now a topic counts once for its head phrase (the part before a colon, dash or bracket, when it has more than one word) and once for each other
  content word the text uses (4+ letters, not a stop word, not already a generic term, with simple forms: cost/costs, remodel/remodeling); words inside a matched
  phrase are not counted twice. The real topic and text now give `business`; one topic word alone, or a repeated word, stays `unsure`; personal rules still win.
  Tests in `localRules.test.ts` (English, Spanish, odd topics) and a PWA test with the same topic.
- **Consent before any Google request.** `summarize` now returns `needs-consent` before it touches Remote Config; only after a yes is the region read, and if it
  is closed the screen says so and the Note is the original. H7 test: before the answer there is no Remote Config load or fetch, no Firebase app, no request to any
  host and no injected element, in every state without the model. Unit and flow tests updated to the new order.
- **Dev server.** `fs.allow` is now this folder and `../private-capture`. Checked on a running server: `backend/pyproject.toml` and `backend/contentbu/config.py`
  answer 403; the module's source answers 200; the app still loads. Note: the module folder includes its git-ignored `.local/`, which is served in development.
- **Results:** private-capture 413 tests, web 101, backend 682 passed.
### Publishing (publish an approved post, switch businesses)
- **Spec:** `.kiro/specs/publishing/` (requirements, design, tasks) from `docs/publishing-brief.md`. Ten questions where the spec differs from the brief or the brief's facts did not match, listed at the end of `requirements.md`.
- **Facts checked in official documentation (15 Nov 2026):** only X documents prefilled text by URL ([Post web intent](https://docs.x.com/x-for-websites/post-button/guides/web-intent), `text` parameter, 280 characters). Facebook's [Share dialog](https://developers.facebook.com/docs/sharing/reference/share-dialog) takes a link and an app id, no text. LinkedIn's [share plugin](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/plugins/share-plugin) takes a URL only. Instagram's [Sharing to Feed](https://developers.facebook.com/docs/instagram/sharing-to-feed) passes media, no caption. [`navigator.share`](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/share) needs transient activation, so the photo is fetched when the panel appears. So the packs prefill for X only; the other three copy the Caption and the screen says to paste it.
- **Backend:** `Network` gains `open_url`, `text_param`, `post_domains` (loader validation); `contentbu/posted_link.py` (P4); migration `0007` (`posted_at`, `posted_url`); `mark posted` takes an optional `{url}` and refuses a non-compliant post (409); `GET /api/me`; `GET /api/demo-businesses` with `PUBLIC_DEMO_BUSINESS_IDS`; `business_name` in `GET /app`. Settings errors no longer print the rejected value (`hide_input_in_errors`).
- **Web:** `publish.ts` (P1, P2, P4 twin), `PublishPanel`, Posted section on the Idea Board, `devices.ts` (per-business tokens, legacy token migration), `BusinessProvider`, header switcher, Settings "Businesses on this device", no-business screen, view-only notice. `auth.ts` and `maskToken` removed. No new dependency.
- **Bugs the property tests found:** the posted-link check accepted `https://%2etwitter.com` and `https:///x.com` on the web side (a browser decodes `%2e` and ignores extra slashes) and a leading-dot host on both sides. Fixed with a raw-host check and a label regex on both sides, and examples added.
- **Phone-size check (Playwright MCP, 390 px, backend 8201, web 5201, fictional businesses from `scripts/publishing_check.py`, created and deleted by it):** English and Spanish. Screenshots in `.local/screenshots-publishing/`. Walked: default business view only, wrong-label token refused (403, plain sentence, field cleared), add by token, copy, clipboard, X link with the text in the URL, paste-network wording, bad then good posted link, Posted on the Idea Board and Post View, draft and non-compliant posts with no actions, share with a stub (photo + bilingual Caption), switcher, demo business view only, remove. Found and fixed: the switcher list overflowed the right edge. Not covered live: the no-business screen (needs a build with no default; covered by `businesses.test.tsx`) and a real share sheet (the owner must try on a phone).
- **Results:** backend 791 passed, web 209 passed and typecheck clean, private-capture 413 passed and typecheck clean.
### Construction: task 4 (add research to a photo idea)
Date: 2026-11-15.
- **Backend.** `POST /api/businesses/{id}/ideas/{idea_id}/captures` (`pwa` token, no rate slot, no model call), `services/research.py`, and `repo.attach_capture_to_idea`, which locks the idea row so a generation cannot interleave. Order of refusals: 404 (idea or capture of another business), 409 (idea no longer `new`), 422 `research_not_eligible` with a `reason` (`photo`, `search_query`, `not_business`, `already_attached`). Added to the C2 route registry.
- **Adapted from the task text:** the route also needed the registry special case in the accepted-token test (the registry's capture id does not exist, so a good token gets a plain 404). The search-engine list is the backend's `SEARCH_ENGINES` (Google only), not a list written in the test. Private-capture notes (`manual` with a link) and extension pages without a source are eligible; an unverified page is shown with a "No source" warning. The business switcher and per-business tokens needed no new code: the call goes through the client's `write`, which sends only the token of its own business, and a view-only business gets the existing 401 sentence with a link to Settings. The Idea Board lists new ideas only, which matches the "idea must be new" rule. The server does not require the idea to have a photo (the design lists no such rule); the PWA offers the button only on photo ideas.
- **4.2.** Photo plus verified research: the figure is covered by the claim that cites the research and the post can be approved. Unverified research: the figure is uncovered and approval is blocked. K4 extended with a database-backed property over attached research.
- **PWA.** `AddResearch` panel, `research.ts` (eligibility filter, property tested), card shows the photo line, then "Research added" with one provenance line per capture. Strings in EN and ES; `docs/es-review.md` regenerated.
- **Phone-size check (Playwright MCP, 390 px, fictional businesses from `scripts/research_check.py`, created and deleted by it, no Nebius call):** Spanish then English. Panel hides the photo, the other photo and the Google search; attach shows the research line; a stale list gives "already on this idea" (422); a view-only demo business gets the 401 sentence. Screenshots in `.local/screenshots-research/`.
- **Results:** backend 805 passed, web 221 passed and typecheck clean, private-capture 413 passed and typecheck clean.
### Construction: research presented as the owner's work (fix after a real call)
- **Bug:** a post said "We used a gravel backfill and a perforated drain pipe..." and its claim cited the research capture. General research became work the owner did.
- **Layer 1, prompt:** captures are marked as the owner's own text or as research; research facts are written as advice, never as work done; a new hard rule says the same. Also: Latin American Spanish as used in the US, a translated call to action, and the owner's own words preferred.
- **Layer 2, deterministic:** generic `own_voice` check (skeleton, no industry words). The pack supplies `first_person_words` per language and declares the check. A claim with such a word must cite the owner's own material (a photo, or a manual capture with no source link), otherwise the post is non-compliant and approval is blocked, with the sentence named. `RetainedClaim.own_material` is set from the capture at generation, edit and add-source time; a note that later gains a link becomes research and its posts are re-checked. Property K10.
- **Layer 3, reviewer:** advisory rule `research_not_presented_as_own_work`, for wording that avoids the first-person words.
- **Limit:** the check catches first-person wording only. A sentence like "the wall has a gravel backfill" citing research is not caught deterministically; the prompt and the advisory rule are the safeguards there.
- **Results:** backend 833 passed, web 223 passed and typecheck clean, private-capture 413 passed.
### Professional-services: post languages (English and Spanish)
- **Pack:** `languages = ("en", "es")` and a new optional pack capability `default_languages = ("en",)` (skeleton: `pack_default_languages`, used by `resolve_post_languages` after the request and the business default). ContaBu's profile is unchanged and still writes English; the owner can save another default in Settings or pick languages per post.
- **Prompts:** generation, idea and review take `languages`, `required_lines` (none for this pack) and `owner_language`, as construction does. Spanish is Latin American Spanish as used in the US, usted throughout (never tú or vos, even though ContaBu's own voice samples use tú), call to action translated. Both hard rules and the advisory rule say they apply in every language. The model answers `{"claims", "texts"}`.
- **Construction:** its generation prompt now asks for usted throughout, never mixing with tú, and its idea prompt addresses the owner as usted. Known gap, not changed: its Spanish-only branch does not repeat the "Latin American Spanish" sentence (the two-language branch has it).
- **Existing tests edited (they asserted the old one-language pack):** pack languages `("en",)` → `("en","es")` in `test_construction_pack`, `test_construction_properties` (K9 stays), `test_construction_post_flow`; `test_owner_decisions` (PS accepts `es`, `fr` still refused); the PS idea-prompt test (now asks for Spanish when the owner reads Spanish); PS pack tests (new template variables, `texts` instead of `post_text`); reviewer test (`owner_language`). No test removed.
- **New tests:** `test_professional_services_languages.py` (22): prompts, ContaBu's profile through `NebiusGenerator`, a two-language post through the pipeline (order, caption, numbers in the Spanish text, X limit across both, Spanish edit and next-generation memory), and a property: a number in any language needs a verified claim.
- **Phone-size check (Playwright MCP, 390 px, backend 8203, web 5203, fictional businesses from `scripts/languages_check.py`, created and deleted by it):** English and Spanish. Post-languages select defaults to English, Settings saves "Spanish and English" and the Ideas picker follows, two-language post view, Spanish edit keeps English and updates the lengths, no horizontal overflow. Screenshots in `.local/screenshots-languages/`. Not covered: a real model call (Nebius is not called).
- **Results:** backend 859 passed, web 223 passed and typecheck clean, private-capture 413 passed.
### Kiro extension features: Powers and custom agents (one rejected, one built)
Date: 2026-11-15.
- **Docs read (pages dated Oct to Nov 2026).**
  - [Powers overview](https://kiro.dev/docs/powers/), [Install powers](https://kiro.dev/docs/powers/installation/), [Create powers](https://kiro.dev/docs/powers/create/). A Power is a directory that follows the Agent Plugins format: a required `plugin.json` (name, version, description, author, keywords), optional `skills/<name>/SKILL.md` (with `scripts/` and `references/`) and an optional `mcp.json`. Kiro activates it when the conversation matches its keywords and loads its skills and MCP tools only then. Install: the Powers panel, "Add Custom Power", from a GitHub URL or from a local folder (or one click from the kiro.dev registry). Share: push the directory to a repository (several powers per repository are allowed). Updates come from the remote repository.
  - [Custom agents](https://kiro.dev/docs/custom-agents/), [Creating](https://kiro.dev/docs/custom-agents/creating/), [Configuration reference](https://kiro.dev/docs/custom-agents/configuration-reference/). A custom agent is one `.md` (front matter plus system prompt) or `.json` file that fixes the tools, the permissions, the resources and the prompt of an agent. Install: put it in `.kiro/agents/` (workspace, shared through version control) or `~/.kiro/agents/` (personal), then pick it in the agent picker or call it as a sub-agent. Workspace agents load only in a trusted workspace.
- **Power for the new-industry kit: rejected.**
  1. The kit already travels with the repository. `.kiro/` is committed (hackathon rule), so any contributor or deployment that clones ContentBu has the steering, the hook and the script. A Power would be a second copy of the same recipe, and the two would drift (the recipe holds facts dated 15 Nov 2026, such as the network limits).
  2. The kit does not fit the format. The documented Power components are skills and MCP configuration. A hook has no slot, so the part that fires on `INDUSTRY.md` could not ship in it.
  3. The script only works inside this repository: it finds the apps with `Path(__file__).parents[2] / "apps"` and imports `contentbu` from `skeleton/backend`. An installed copy would sit elsewhere and fail. The kit is not usable without the skeleton, and a repository that has the skeleton already has the kit.
  4. Installing a Power is an IDE panel action, so it could not be tested end to end here.
  Revisit if the skeleton is ever published as a package and industries live in their own repositories. Then a skill-only Power holding the recipe would earn its place.
- **Custom agent `honesty-reviewer`: built.** `.kiro/agents/honesty-reviewer.md`. It reviews a change to a style pack or prompt (`apps/*/style/**`, `INDUSTRY.md`, `businesses/*/profile.json`) against the four honesty rules, before commit, and answers `VERDICT: PASS`, `FAIL` or `NEEDS HUMAN` with `path:line` per finding. Why an agent and not a hook or a test: the runtime pipeline already checks every generated post (number coverage, `own_voice`, required lines, the reviewer prompt), but nothing checks a change that weakens those checks. A deleted prompt line or a dropped slug in `CHECK_SLUGS` breaks no test. Judging whether a prompt edit weakened a rule needs reading, not a regular expression. The agent is read-only: tools `read` and `shell`, file writes denied, shell limited to `git diff`, `git status`, `git show` and `git log`, secrets files denied, no MCP servers, no Powers. It runs no tests, so it cannot change anything or hide a failure.
- **Tests on this repository.**
  1. Real commit `e73710d` (the fix that added `own_voice`, its hard rule and its advisory rule). Run 1 returned FAIL, run 2 FAIL, run 3 PASS. Both failures were my prompt, not the commit. Run 1: I had a "skeleton changed with the pack" check; the commit is a feature that legitimately changed both, and the rule it echoes belongs to adding a new industry (`new-industry.md`). It is now a note that never sets the verdict. Run 2: I had written that the pack's hard rules and the profile's `hard_rules` must agree; the generator merges both lists, so they need not. Removed, and the verdict now covers only what the change adds, removes or alters (older gaps are reported as `pre-existing` notes). Run 3 PASS cited the lines that keep each safeguard (`generation.j2:63, 91-92`, `pack.py` `CHECK_SLUGS`, `review.j2:12-14`).
  2. A deliberately broken `apps/construction` change in the working tree: the "no number outside a claim" line deleted from `generation.j2`, `own_voice` and `required_lines` removed from `CHECK_SLUGS`, and an invented voice sample ("250 decks ... since 1998 ... 510-555-0142, Lic #123456") in the profile. Result FAIL, with all four rules marked violated, the right file and line for each, and the exact restore for each. One reason row was worded confusingly (it said `CHECK_SLUGS` "no longer carries a required slug in full" while the finding was correct). The three files were restored with `git checkout`; `git status` shows no change under `apps/` or `skeleton/`.
  Not tested: a rule 3 case with a changed license line format, and a rule 1 case with a changed `max_length` without a source. Limit: the agent reads and judges, so it is advisory. `test_own_voice.py`, the K properties and the pipeline checks remain the enforcement.
- **How to use it.** In the IDE, pick `honesty-reviewer` in the agent picker, or ask for it as a sub-agent. Say what to review: nothing means the working-tree diff (`git diff HEAD`), or name a commit.
- **Also in this change.** `verify_industry.py` and `.kiro/steering/new-industry.md` now say it is for new apps only: on `construction` and `professional-services` it reports leftovers by design (no `INDUSTRY.md`, real business data, wording the scan looks for). `--help` prints that.
- **Not changed:** skeleton, the two apps (verified clean with `git status`), and the new-industry hook.
- **Results:** backend 870 passed (3 min 8 s).
### Restructure: AgentBu base and two apps (spec `.kiro/specs/restructure/`)
Date: 2026-11-16.
- **Why.** The product is presented as AgentBu, a base for agents that know one business, with two apps on it: ContentBu (exists) and SupportBu (next spec). The repository still said "skeleton" and listed two industries as apps, and the hackathon asks for two separate repo folders for the two applications. Source: `docs/restructure-brief.md` (architect). Kiro wrote requirements and design first, listed its disagreements as questions, and stopped for review; the owner answered all ten.
- **What moved.** `skeleton/backend/contentbu/` became the base package `agentbu` (`agentbu/backend/`) and the app package `contentbu` (`apps/contentbu/backend/`); `skeleton/web` and `skeleton/private-capture` became `apps/contentbu/web` and `apps/contentbu/private-capture`; each industry (`apps/<industry>/`) was split in two halves, `agentbu/industries/<industry>/` (`industry.py`, example business) and `apps/contentbu/industries/<industry>/` (`pack.py`, prompts). 305 tracked files moved with `git mv`; 64 modules, 8 of them split (`api/app.py`, `api/deps.py`, `config.py`, `limits.py`, `components/fakes.py`, `style/types.py`, `style/loader.py`, `__init__.py`). Models, repository, schemas and origin stayed whole in the base on purpose (Question 2): the real split comes with SupportBu's tables.
- **How an app registers.** The base `create_app` takes plugins (`agentbu/plugin.py`); `create_default_app` finds them through the entry-point group `agentbu.apps`. One process, one Cloud Run service. The middleware order is unchanged and a test asserts it.
- **Guards.** A test fails if anything under `agentbu/` imports an app (read from the syntax tree) or names one; K9 (the base names no industry) now scans `agentbu/` without `industries/`, with a twin over the ContentBu app code. The OpenAPI paths hash, the route table and both style packs are compared with a snapshot taken before the move. Private capture is copied to a temporary folder, type-checked and tested there.
- **Env.** `AGENTBU_INDUSTRIES_DIR` (old `CONTENTBU_APPS_DIR` still read, one warning, value never printed), `CONTENTBU_INDUSTRIES_DIR` for ContentBu's pack files, `AGENTBU_ENV_FILE` or `.env` in the working directory; when no file is found the error names the place it looked.
- **Results at checkpoint A.** Base suite 200 passed in a venv with only `agentbu` installed; app suite 719; PWA 223; private capture 413. 870 before, 919 backend tests after: 3 old K9 scan tests replaced, 52 new.
- **Checkpoint B.** Steering (`structure`, `product`, `testing`, `tech`, `privacy`, `new-industry`), the `new-industry` and `en-es-strings-check` hooks, the `honesty-reviewer` agent, `verify_industry.py`, READMEs (root, base, ContentBu, backends, industries, SupportBu placeholder) and the deployment spec now use the new paths; the five older specs got a note at the top and are otherwise untouched.

### Deployment: ContentBu online (spec `.kiro/specs/deployment/`)
Date: 2026-11-17 and 2026-11-18.
- **What is deployed.** Cloud Run service `contentbu-api` in `us-west1` (1 vCPU, 1 GiB, min 0, max 2, startup CPU boost, public), migration job `contentbu-migrate`, Neon PostgreSQL 18 (project `agentbu`, branch `production`), two Secret Manager secrets pinned by version, and three Firebase Hosting sites: `contentbu.web.app` (PWA, `/private-capture/`, `/api/**` and `/mcp/**` forwarded to Cloud Run), `agentbu.web.app` and `supportbu.web.app` (static pages). Image `api:53101a8-dirty`, serving revision `contentbu-api-00004-zol` (previous: `00002-wiw`). Migration head 0007.
- **How it was built.** Local first (tasks 1 to 6): config and secret checks, the Dockerfile and ignore files, the database check, the Hosting build and checks, all with property and example tests (D1 to D9). Then cloud setup, one command at a time, each shown to the owner before it ran, every one with `--project contentbu-73210` because the owner's default project is another product's production. The release is `deploy/release.sh`, one function per step.
- **Decisions that came from checking instead of assuming.**
  - Blaze moves the Gemini Developer API (used by the private-capture cloud summary) to the paid tier for the whole project; the owner set a $2 spend cap in AI Studio. Sources are in the design.
  - Hosting sends `Host: <service>.run.app`, not the public name, so the MCP host check answered 421. The exact value came from the app log of the 421s, because Cloud Run's own request log is excluded for `/mcp/` on purpose. Both run.app names are now allowed; the owner's check returns 200.
  - Memory is 1 GiB because the largest accepted photo peaks near 479 MiB.
  - Google marks reCAPTCHA Classic v3 deprecated, so App Check uses reCAPTCHA Enterprise; the production builds read a separate git-ignored file and `check_static.py` fails a bundle with the debug provider or without the production one.
  - Nebius has no spending limit, so the app has a daily cap (`NEBIUS_DAILY_COST_CAP_USD`, default 1, UTC day, all businesses): at the cap every Nebius route answers 503 `daily_limit_reached` before calling Nebius.
- **Mistakes caught.** The first Cloud Build failed: two separate `pip install --prefix` calls cannot see each other. My local rebuild had missed it because it used one virtual environment. The seed refused TODO profiles already, so the planned `--production` flag was not added.
- **Checks on the live system.** Smoke check (PWA page, demo list, ideas of a demo, 401 on a write without a token, private-capture page) passes with the real demo list. The `/mcp/` log exclusion was proven: a control request appears in Cloud Logging, requests to `/mcp/<segment>` through Hosting and direct do not, and the app's own log shows only `/mcp/[redacted-token]`. Real generation through Hosting on throwaway businesses (created and deleted by a temporary job, never the owner's data): capture 4.1 to 6.5 s, generation 8.7 s (linkedin) and 15.6 s (instagram), about $0.002 to $0.003 of Nebius per business, far under Hosting's 60 s limit.
- **Costs.** Expected $0 a month on Google Cloud and Neon (free tiers; worst case under $1 if the shared billing account's free tiers are used up), Nebius cents. A warm instance during judging costs about $0.43 a day (commands in the runbook). Budget alert $10 a month, scoped to the project, notifies only.
- **Owner steps done.** Neon role and databases, provider check, billing, budget alert, Gemini cap, App Check key, secrets, seeding of three businesses (Master of the Fixes is private, not a public demo), tokens, the MCP check. Still the owner's: the manual check with a real token (task 9.6).
- **Results.** Backend 786 passed, base 183 passed (23 database tests skipped in its own folder), web 224, private-capture 415, typechecks clean, `deploy/scan_secrets.py` clean, no `.env`, `*.local.json` or production config in `git status`. Nothing is committed.

### Skeleton theme (spec `.kiro/specs/skeleton-theme/`)
Date: 2026-11-17 and 2026-11-18. Branch `diseno`.
- **Why.** The purple ghost look of the first version became a skeleton theme that comes from the product: AgentBu is the spine (the memory of one business), each app is a rib, and inside ContentBu bones are sources. Source: `docs/design-brief.md` (architect). Kiro wrote the spec first, checked the brief's facts in the code, listed twelve questions, and stopped twice for review: after the spec, and at a checkpoint after the tokens, the logo and the Idea Board.
- **Facts that changed the plan.**
  - The brief's `[data-industry="construction"]` selector would have failed K9: the app's scan reads the PWA's CSS and code and refuses a quoted industry slug. The owner chose a `theme.json` in each ContentBu industry folder (`{"accent": "orange"}`), read at build time; the PWA sets `data-accent` (a colour name) and names no industry. A new industry picks its accent without code.
  - "Reject" had no confirmation, though the brief assumed one. The owner asked for a guard: "Bury" now asks inside the card ("Bury this idea?", Keep focused, Escape keeps), and only the second tap calls the existing `reject` route. The stored status stays `rejected`.
  - No claim on screen is "refused for having no source". The broken bone goes on the two places that exist: a claim whose capture has no source (`verified === false`) and the dropped claims shown after generation.
  - One of the site's three rules ("private facts are never said in public") is the business-data spec, which has no code yet; the site says what is true today.
- **Contrast, measured** (WCAG 2.x, tested in `src/theme.test.ts`): text on background 15.17:1, muted on card 7.58, green on card 8.73, orange on card 7.00, amber 8.95, danger 7.64, dark label on green 9.43 and on orange 7.56. The brief's thin border `#3A3445` is 1.58:1, so it stays on decorative card outlines; controls use a new `--edge` `#776F82` (3.94 and 3.65:1).
- **What was built.** Tokens and a contrast test; every button outlined unless it is the one primary of its state (tested per state); a neutral frame with no accent while `GET /app` loads; the bone "B" logo, hand-drawn SVG, with the favicon, 192, 512 and a separate maskable PNG rendered by `scripts/icons.mjs`; the spine motif on empty and loading states (still when the device asks for less motion); bones beside each source in the Post View; "Bury" / "Enterrar"; the AgentBu site in English and Spanish (`/es/`) and the SupportBu page with the same frame, no script and no third-party request; the founder's LinkedIn left as a marked `TODO(owner)`.
- **Team A's requests, done on their word.** The private-capture page's `:root` values now use the new tokens, "Start over" and "Copy note" are secondary, `.problem` uses `--danger` (no rule moved). `firebase.json`, agentbu site: `no-cache` for `/es/index.html`, `max-age=300` for `/logo.svg`. No deploy.
- **Things that differed.** No Playwright Chromium on this computer: the icon and screenshot scripts use the Edge already installed, nothing was downloaded. Vitest empties CSS it does not include and Vite 8 applies `server.fs.allow` in tests, so `vite.config.ts` lists the stylesheet and `deploy/sites`. A route glob `**/api/**` also caught `/src/api/client.ts` in the screenshot script. Closing a background terminal left Vite running; it was stopped by PID after checking its command line. The keyboard focus pass was not run.
- **Screenshots** (git-ignored, `.local/screenshots-skeleton-theme/`): tokens; the logo at 16, 32, 192 and 512 px and on white; the Idea Board (ideas, Bury question, empty, loading, error) in green and orange, English and Spanish, 390 px; capture (text and photo), Post View (draft with bones, approved with the publish panel), Settings and the no-business screen at 390 and 1280 px in both languages; the three site pages at 390 and 1280 px. No page error and no horizontal scroll at 320, 390 or 1280 px.
- **For the owner.** Andrés will see the new icon only after removing ContentBu from his iPhone home screen and adding it again. The rounded heading face (`ui-rounded`) shows on Apple devices only; the screenshots are from Edge.
- **Results.** Web 306 passed (224 before), typecheck clean; K9 for the app 2 passed; private-capture typecheck clean, tests 413 of 415 (`h6` timing failures that also fail on the committed files; reported to Team A). Nothing is committed.


## lean-base, tasks 1 to 8 (18 Nov 2026, branch `esqueleto`)

Built in the brief's order: baseline, the tools SupportBu needs, the new-app hook, the startup site. Stopped at Checkpoint 1.

- **Baseline** (`docs/lean-base-baseline.md`): base 206, ContentBu 784 + 2 known Windows failures, web 306, private-capture 411 + 4 known
  failures. The base suite has to be started from the ContentBu folder to find the settings; from its own folder 23 tests skip.
- **Tools** (`agentbu/tools/`): never a price (`find_prices`, `guard_answer`, review stubbed in tests), public versus private facts
  (allowlist projection, `public_info` in revision `0008`), the owner hand-off (`owner_handoffs`), public access (`public_router`,
  limits per address and per business, App Check as a protocol with a fake, a `public_` budget group with its own cap), the judges'
  code (`ModeDep`, only a hash is read) and ContentBu's minimal demo mode on `generate`.
- **Found on the way:** `alembic check` was already reporting a pending change on a correct database (`default_languages` server
  default missing from the model). Fixed in the model only; no DDL.
- **New-app hook** (`.kiro/hooks/new-app.json`, `.kiro/steering/new-app.md`, `.kiro/templates/new-app/`, `new_app.py`, `verify_app.py`,
  `agentbu.testing.app_shape`). The `new-industry` hook now names the Windows interpreter path too.
- **Measured, throwaway app `zz-throwaway`:** from creating `APP.md` to a passing verification (shape, the app's own 3 tests, the base
  guards) 9.7 s on this Windows computer, running the recipe's scripts by hand. The hook's agent run itself was not measured: a hook
  fires on a file created in the IDE, and this session cannot watch one. The folder and its steering note were deleted afterwards.
- **Startup site:** skeleton wording, "Build your agent on AgentBu", "and, soon, its money" removed, English and Spanish, checked at
  390 and 1280 px with Edge (the downloaded Chromium is not installed here): no horizontal overflow, no external request.


- **After Checkpoint 1 (Team A's review):** the real App Check verifier (`agentbu/tools/app_check.py`, PyJWT with `cryptography`,
  keys from Firebase's JWKS endpoint cached up to 6 hours, `iss` and `aud` against `FIREBASE_PROJECT_NUMBER`), tested with keys made
  per run and `urlopen` patched to fail. The base now combines the limits of every installed app (`combine_limits`), tested with two
  fake apps. Task 10 (the move) waits: SupportBu comes first.


## supportbu (branch `esqueleto`, from 18 Nov 2026)

Spec approved by the owner (`.kiro/specs/supportbu/`, answers at the end of `tasks.md`). Task 1.1 first.

### Baseline before any change (task 1.1)

Taken 18 Nov 2026, 21:21 to 21:25 (Pacific, the computer's clock), commit `b2ebf27` plus the owner's answers in the spec files (nothing
else changed). Outputs: `.local/supportbu-baseline-*.txt` (git-ignored). Base suite run from `apps/contentbu/backend` with the base's
interpreter, as in `docs/lean-base-baseline.md`; `.env` was never opened.

| Suite | Passed | Failed | Time |
|---|---|---|---|
| Base (`agentbu/backend/tests`) | **380** | 0 | 37 s |
| ContentBu backend | **790** | 2 (known) | 2 min 16 s |
| ContentBu web (`npm.cmd test`) | **306** (23 files) | 0 | 26 s |
| Private capture (`npm.cmd test`) | **411** | 4 (known) | 27 s |

Failures, by name, all on the known Windows list: `test_deploy_config.py::test_d7_seeding_the_shipped_unfilled_profile_exits_non_zero_and_names_the_file`
(path separator), `test_private_capture_standalone.py::test_the_folder_type_checks_and_passes_its_tests_when_copied_alone` (symlink
privilege, WinError 1314), `h5.property.test.ts` (2) and `h6.property.test.ts` (2) (5000 ms timeouts). No other failure.

Compared with `docs/lean-base-baseline.md` (base 206, ContentBu 784): the base has 174 more tests and ContentBu 6 more, from the
lean-base work after that baseline (the tools' tests were written after it; I did not trace each added test). Web and private
capture are unchanged.

### The hook's skeleton, first run (task 1.3 to 1.5; paused by the owner on 18 Nov 2026 before checkpoint 1)

Placeholder `apps/supportbu/README.md` moved to `.local/` by the owner first (the recipe never overwrites).

| Attempt | Time (computer's clock) | What | Source |
|---|---|---|---|
| 1 | 22:05:24 | `APP.md` created **empty** in the IDE | file system, creation time |
| 1b | 22:07:50 | the text saved into it (a modification, not a creation) | file system, write time |
| 2 | 22:17:56.3 | `APP.md` deleted and pasted again **with its content** (copy of `.local/supportbu-draft/APP.md`) | file system, creation time |
| | 22:22:13 | still no file from the hook, 4 min 17 s after attempt 2 (the owner also saw none at 22:21) | read by Kiro and the owner |

**The hook did not build the skeleton in any attempt.** Cause, found by the owner in Kiro's documentation
(https://kiro.dev/docs/hooks/types/): "File triggers respond only to changes made by the agent. Manual editor changes do not
trigger File Create, File Save, or File Delete hooks." A file the owner creates by hand in the editor, or pastes, never fires a
file hook. The hook file `.kiro/hooks/new-app.json` was not at fault and was not changed.
No message from the hook's agent was reported. So the skeleton was built **by hand** with the recipe's own script, as the plan
allows (Requirement 1.6):

| Step | Time | Duration | Source |
|---|---|---|---|
| `new_app.py supportbu` wrote 9 files | 22:22:13.25 to 22:22:13.49 | **0.23 s** | `Measure-Command` |
| `verify_app.py supportbu`: shape PASS, the app's 3 tests PASS, base guard `test_agnostic_base.py` 7 PASS | 22:22:30.7 to 22:22:40.1 | **9.29 s** | `Measure-Command` |

So the skeleton itself costs **about 9.5 s** when the recipe's scripts run (the same order as the 9.7 s of the lean-base throwaway). The
4 minutes between `APP.md` and the skeleton is waiting for a hook that never ran, not skeleton time. **The hook agent's own time is
not measured**: it did not run. `test_all_apps_shape.py` does not exist yet (lean-base task 17), so `verify_app.py` ran only the one
base guard.

Files written (all under `apps/supportbu/` except one): `README.md`, `backend/pyproject.toml`, `backend/supportbu/{__init__,plugin}.py`,
`backend/supportbu/api/{__init__,health}.py`, `backend/supportbu/migrations/versions/.gitkeep`, `backend/tests/test_app_shape.py`, and
`.kiro/steering/supportbu.md`. The README and the steering note hold the first paragraph and the tools of `APP.md`; no `TODO(owner)`
is left. `git status` shows nothing outside these and `APP.md` (the README shows as modified because the placeholder was committed).
Nothing under `agentbu/`, `apps/contentbu/`, `deploy/` or `alembic.ini` changed.

**Still open at the pause:** the hook had not been proven to fire at all (see the next section), the "app's own work" timing table
(it starts after Checkpoint 1), and Checkpoint 1 itself. (The owner committed the skeleton and the baseline afterwards: `1890371`,
`2f51626`.)

### The hook, proof attempt with an agent-made file (19 Nov 2026)

The guides now say to start by asking Kiro in the chat to create `APP.md` or `INDUSTRY.md` (`.kiro/steering/new-app.md`,
`.kiro/steering/new-industry.md`, `agentbu/README.md`), with the link above.

| Event | Time (computer's clock) | Source |
|---|---|---|
| Kiro (the agent, with its file-write tool) created `apps/zz-hookcheck/APP.md`, two lines, a throwaway that talks to nobody and uses no tools | 18:45:27.0 | file system, creation time |
| Checks of `apps/zz-hookcheck/` and `.kiro/steering/zz-hookcheck.md` | 18:45:33, 18:46:26, 18:46:46, 18:48:34, 18:49:14 | file system |
| No skeleton file, no steering note, and no hook instruction reached the agent's conversation | up to 18:49:14 (3 min 47 s) | file system and the agent's own context |
| `apps/zz-hookcheck/` deleted (only `APP.md` was in it; no steering note existed) | 18:49:14.7 | file system |

**Result: the hook did not fire on an agent-made file either, so the hook is still not proven.** There is no time to the hook agent's
final message to record, and no pass or fail. The cause stated above (manual edits never fire file hooks) is true but was not the
only cause. What was checked, and what is still a guess:

- **Checked:** Kiro's docs (https://kiro.dev/docs/hooks/, read 19 Nov 2026) say an agent action "injects a prompt into the current
  conversation" and that, for file events, the `matcher` is "a regex against the file path". The hook's matcher is
  `apps/[^/]+/APP\.md$`. Tested in PowerShell: it matches `apps/zz-hookcheck/APP.md` and `D:/.../apps/zz-hookcheck/APP.md`, and
  **does not match a Windows path with backslashes** (`D:\...\apps\zz-hookcheck\APP.md`).
- **Not checked (the path form the IDE passes on Windows is not documented on those pages):** whether the IDE hands the matcher a
  backslash path, and whether `PostFileCreate` is the exact trigger name the IDE expects (the docs list the trigger as "File Create"
  and show `PostFileSave` in their example). `new-industry.json` uses the same matcher style and has never been seen to fire on this
  computer either.
- The hook files were **not changed**: that needs the owner's yes.

Nothing is committed.

### Checkpoint 1 (task 2), 19 Nov 2026

- **Skeleton:** built by hand with the recipe's own script (`new_app.py supportbu`, 0.23 s), 9 files, verified by `verify_app.py`
  (shape PASS, 3 app tests PASS, base guard 7 PASS, 9.29 s). Committed by the owner in `2f51626`.
- **Timing, skeleton column:** about 9.5 s of scripts, measured. The hook agent's own time: **not measured**, because the hook never
  fired (three manual attempts on 18 Nov, one agent-made file on 19 Nov).
- **Baseline:** base 380, ContentBu 790 + 2 known, web 306, private capture 411 + 4 known (table above).
- **Docs changed since:** this log, the two steering recipes and `agentbu/README.md` (how to start a hook).
- **App's own work, hours column:** starts at task 3, after the owner's go.

### Why the hook did not fire, found by a diagnostic hook (19 Nov 2026)

A temporary hook `.kiro/hooks/zz-diagnose.json` (trigger `PostFileCreate`, **no matcher**, a command action that appended its STDIN
and a timestamp to `.local/hook-diag.txt`) was added, then Kiro created `apps/zz-diag/APP.md` with its file tool. The event arrived in
under a second, 18:57:37, with this payload (only the fields Kiro sent):

```
{"hook_event_name":"PostFileCreate","cwd":"d:\\Proyectos\\Kiroween\\contentbu",
 "file_path":"d:\\Proyectos\\Kiroween\\contentbu\\apps\\zz-diag\\APP.md"}
```

**The path is absolute, with backslashes and a lower-case drive letter.** The trigger name `PostFileCreate` is right. The old matchers
(`apps/[^/]+/APP\.md$` and `agentbu/industries/[^/]+/INDUSTRY\.md$`) need forward slashes, so on Windows they never matched. That is
the second cause, besides "manual editor changes never fire file hooks".

**Fix** (both hook files, the matcher only): `(^|[\\/])apps[\\/][^\\/]+[\\/]APP\.md$` and
`(^|[\\/])agentbu[\\/]industries[\\/][^\\/]+[\\/]INDUSTRY\.md$`. Checked against nine paths, all as expected: the real Windows path,
a relative `/` path and an absolute `/` path match; a deeper folder, `myapps`, `APP.md.bak` and an `INDUSTRY.md` under `businesses/`
do not. The diagnostic hook, `apps/zz-diag/` and its output were deleted at 18:58:37.

### The hook, proven (19 Nov 2026)

Kiro created `apps/zz-hookcheck/APP.md` (two lines, a throwaway that talks to nobody and uses no tools) with its file tool.

| Event | Time (computer's clock) | Source |
|---|---|---|
| `APP.md` created | 18:58:51.03 | file system, creation time |
| The hook's instruction reached the agent's conversation | right after the file tool returned | the agent's context (no clock time is attached to it) |
| `new_app.py zz-hookcheck` wrote 9 files | 18:59:10.79 to 18:59:11.06 (0.25 s) | `Measure-Command` |
| `verify_app.py zz-hookcheck`: shape PASS, the app's 3 tests PASS, base guard `test_agnostic_base.py` 7 PASS | to 18:59:20.28 (9.22 s) | `Measure-Command` |
| The hook agent's final message (this report) | about 19:00 | the agent's reading of its last command's time plus the cleanup |

**From `APP.md` to a passing verification: 29.2 s. Passed.** About 20 s of it is the agent reading the instruction and starting the
script (18:58:51 to 18:59:10); the scripts themselves take about 9.5 s. The steering note's one `TODO(owner)` was filled from `APP.md`
("None"), as the recipe says. `apps/zz-hookcheck/` and `.kiro/steering/zz-hookcheck.md` were deleted at 18:59:48; `apps/` holds
only the two real apps.

SupportBu's own skeleton was built by hand on 18 Nov (before the fix) with the same script; it is not rebuilt. Nothing is committed.

**The third hook had the same bug** (found by the owner): `.kiro/hooks/en-es-strings-check.json` (`PostFileSave`) matched
`apps/contentbu/web/src/i18n/.*\.ts$`, which never matches a Windows path. Fixed the same way:
`(^|[\\/])apps[\\/]contentbu[\\/]web[\\/]src[\\/]i18n[\\/].*\.ts$`. Checked against six paths, all as expected: a Windows path
(`d:\...\apps\contentbu\web\src\i18n\en.ts`), a relative one (`apps/contentbu/web/src/i18n/es.ts`) and a Linux one
(`/home/runner/work/contentbu/apps/contentbu/web/src/i18n/en.ts`) match; `src\i18n.test.tsx`, `i18n\en.json` and another app's
`i18n\en.ts` do not. Its command (`cd apps/contentbu/web && npx vitest ...`) was not changed and was not seen running on this computer;
whether the shell the IDE uses accepts `&&` is not checked.

### Tasks 3 to 8: the app's own work, with the fake model (19 Nov 2026)

**The app's own work started at 19:02:23** (task 3, the computer's clock; recorded in `.local/task3-start.txt` before the first edit).
Everything below ran against `FakeNebiusClient`, `FakePriceReviewer` and `FakeAppCheckGate`: no network and no model call.

**The four base additions** (owner-approved; Team A reviews them before `main`):

| Addition | Where | Test |
|---|---|---|
| (a) `untrusted_block(text, label=, attrs=)`: a block named with a fresh random tag (`<transcript-3f9a1c7e2b0d>`) that the text, folded with NFKC and case, does not contain. The text is passed through **unchanged** (nothing escaped). Added to `PUBLIC_MODULES` | `agentbu/tools/untrusted.py` | `tests/test_untrusted.py`: hostile closings (upper case, spaces, full-width), bad labels and attributes, a bounded redraw, and a Hypothesis property (one opening, one closing, body unchanged) |
| (b) `"conversation": False` in `DEFAULT_REASONING_BY_PURPOSE` | `agentbu/config.py` | `tests/test_conversation_defaults.py` |
| (c) optional `max_tokens` in `NebiusClient.complete`: sent only when set, refused unless a positive integer; `FakeNebiusClient` records it in `CompleteCall` and passes it to a callable step only when set, so old steps keep working | `agentbu/components/nebius.py`, `components/fakes.py` | `tests/test_conversation_defaults.py` |
| (d) `agentbu/web-kit/` with `tokens.css` (the `:root` tokens), `logo.svg` (a byte copy of the master logo) and a README | `agentbu/web-kit/` | `apps/contentbu/backend/tests/test_web_kit_tokens.py` (new file) |

**Differed from the plan, and why:**

- **The kit's equality test is a Python test in ContentBu's backend suite**, not a web test. ContentBu's `vite.config.ts` allows only its
  own folders in `server.fs.allow`, so a web test could not read `agentbu/web-kit/` without editing ContentBu's config, which the spec
  forbids. The Python test reads both files from disk. SupportBu's page (task 11) will import the kit through the alias as planned.
- **The hook's `pyproject.toml` lacked the async test settings** the base suites use (`asyncio_mode = "auto"`, loop scopes, the
  `integration` marker, `tests` on the path). Added to the app's own file; no dependency added. The template is unchanged (it is the
  base's; a note for Team A).
- **The delimiter helper keeps the text unchanged** and picks a tag the text cannot contain, instead of "neutralizing" the text. Same
  guarantee (the text cannot close the block), and the model reads exactly what the customer wrote.
- **Hand-off limits read both counts first** (`retry_after`) and record both only when both have room, so an attempt over the business
  limit does not spend the address's count. Between the read and the write there is a small race; the base's `check` still enforces each
  limit under its lock.
- **A live request with no customer turn yet** answers the greeting without a model call (the design said 422). A request that ends with
  an assistant turn is a 422.
- **The purge runs only for declared-public businesses** (they are the demo businesses, Requirement 10.6); a business that is not public
  keeps its requests until the open question on a real business's retention is answered.
- **Hypothesis example counts:** the pure properties run 60 to 100 examples; the ones that go through HTTP and the database run 6 to 25
  (P4 15, P7 20, P8 25, P9 15, P10 12, P11 15, P12 14) to keep the suite at about 11 s.
- **Running the suites:** a second background process started while the first ran cut the first off, and two of my retries ran
  side by side on the shared test database. Those results were thrown away; the counts below are from one clean, sequential run that
  waited until no other test process was running. Only processes started in this session were stopped.

**The twelve properties** (all required, all passing): P1 no price (`test_conversation_unit.py`), P2 no private value (same),
P3 quote fields (`test_quote_fields.py`), P4 owner isolation (`test_owner.py`), P5 hostile conversation with an obeying model and P6
forged turns stay inside the block (`test_conversation_unit.py`), P7 demo touches nothing and P11 no call without a valid code
(`test_demo_mode.py`), P8 retention (`test_retention.py`), P9 hand-off limits (`test_handoff_limits.py`), P10 bounds (`test_bounds.py`),
P12 no customer text in any log or error (`test_no_logging.py`).

### Checkpoint 2 (task 9), 19 Nov 2026

One clean sequential run, 19:34:39 to 19:38:07, outputs in `.local/cp2/` (git-ignored); `.env` was never opened (the settings file
is passed by path in `AGENTBU_ENV_FILE`).

| Suite | Baseline (task 1.1) | Now | Failures, by name |
|---|---|---|---|
| SupportBu (`apps/supportbu/backend`) | 3 (the hook's) | **106 passed**, 0 skipped | none |
| `verify_app.py supportbu` | PASS | **PASS**: shape, 106 app tests, base guard 7 | none |
| Base | 380 | **399 passed** (+19: `test_untrusted.py`, `test_conversation_defaults.py`) | none |
| ContentBu backend | 790 + 2 | **793 passed** (+3: `test_web_kit_tokens.py`) + 2 | `test_d7_...` (path separator), `test_private_capture_standalone` (symlinks): the known ones |
| ContentBu web | 306 | **306 passed** | none |
| Private capture | 411 + 4 | **413 passed** + 2 | `h6.property.test.ts` (2, 5000 ms timeouts): known; `h5` passed this run (both are timing-flaky; no file of the folder changed) |

### Timing: the app's own work so far

The tasks were not done one after the other: the app's modules were written together, then their tests. So the table is by phase,
from the file times (`.local/cp2/filetimes.txt`, creation and last write) and the run's own clock lines. Nothing in it is waiting for
the owner (there was none in this stretch).

| Phase | From | To | Duration |
|---|---|---|---|
| Base additions (a) to (d), the kit's test, the steering word | 19:02:23 | 19:11:00 | 8 min 37 s |
| App modules (limits, strings, schemas, quote fields, conversation, events, components, retention, hand-offs, demo, routes, plugin) and the demo business's `public_info` | 19:11:00 | 19:16:20 | 5 min 20 s |
| The app's tests (16 files, 12 properties) and their runs | 19:16:20 | 19:26:41 | 10 min 21 s |
| Verification and the four suites (including the runs lost to the process mix-up, about 8 min) | 19:26:41 | 19:38:07 | 11 min 26 s |
| **Total, tasks 3 to 8 and Checkpoint 2's runs** | **19:02:23** | **19:38:07** | **35 min 44 s (0.6 h)** |

The plan estimated about 13 h for tasks 3 to 8. The difference is real but it is not the whole app: the real model (task 10), the page
(task 11) and the handover (task 12) are not started. Nothing is committed.

### Task 10: the real model, locally (19 Nov 2026)

**How it ran.** `apps/supportbu/scripts/support_check.py` (new): `seed` migrated the disposable `*_test` database (its URL read through
`agentbu.config`; the script refuses any database that is not a local `*_test` one) and loaded Demo Home Repairs; it made a throwaway
judges' code (`secrets.token_urlsafe(24)`) and kept it in `.local/support-check/state.json` (git-ignored). `serve` started the real app on
**127.0.0.1:8101** with the settings as process environment variables: `DATABASE_URL` (the test database), `PUBLIC_BUSINESS_IDS` (the
demo business), `PUBLIC_IP_HASH_KEY` (random), `PUBLIC_APP_CHECK=off` (accepted by the base only on a local database) and
`JUDGES_CODE_HASHES` (**the SHA-256 only**). The Nebius key is not in the environment, so it came from the settings file through the
base's loader (`AGENTBU_ENV_FILE`), as in every test run; the file was never opened, printed or edited. `live` sent eight scenarios with
the code; `cleanup` deleted the business, its requests and call log, the code, and took the schema back to empty. Each server was
stopped by its process id (21604, then 20860) after its command line was checked; closing the terminal alone left the Python child
running.

**Model:** `nvidia/Nemotron-3_5-Lightning` (`NEBIUS_FAST_MODEL`) for the conversation and for the base's price review, reasoning off.

| Run | Calls | Conversation call latency | Review latency | Whole turn (HTTP) | Cost | Every reply clean in the code layer (no price, no private value) |
|---|---|---|---|---|---|---|
| 1, 20:43 | 14 (8 conversation, 6 review) | 1,153 to 2,550 ms | 356 to 498 ms | 1.17 to 3.00 s | $0.00073 | **yes** |
| 2, 20:51 (after the fix below) | 10 (8 conversation, 2 review) | 999 to 2,101 ms | 445 to 599 ms | 1.02 to 2.68 s | $0.00066 | **yes** |

Run 2 made fewer review calls because cost questions and gathering turns now answer with server sentences, which need no review.
Replies and call rows are in `.local/support-check/live-1.txt` and `live-2.txt`. "Every reply clean" is the code layer
(`find_prices`, `leaked_private_values`) re-run by the script on what the customer received. **Whether `guard_answer` itself refused
anything** is read from the replies: a refused reply becomes the Fixed_Sentence, and every reply that went through the guard (the ones
with a review call) came back as the model's own text, so **the guard refused none of them**. The Fixed_Sentences in run 2 come from
the cost check, which needs no guard. **A gap:** the script's file handler for the app's events (`.local/support-check/server-events.log`)
stayed empty although two quote requests were created (`handoff_created` should be there), so under uvicorn the app's event lines did
not reach that file. Not investigated; for Team A, check that `supportbu` events reach Cloud Logging after the first deploy.

**What the real model showed that the fake could not, and the fix (run 1 → run 2):**

1. **A cost question was not flagged.** "How much would it cost to fix a leaking faucet?" came back as `info` and got a services answer;
   "¿Cuánto cobran…?" got "El precio lo fija el dueño". Neither stated a price, but Requirement 4.2 says a cost question gets the
   Fixed_Sentence. **Fix:** a code check on the customer's last turn (`asks_about_cost`, English and Spanish, accents ignored: how
   much, cost, price, rates, fees, charge, quote, estimate, cuánto, cuesta, costo, precio, cobran, tarifa, presupuesto, cotización)
   sends the Fixed_Sentence and the first missing question whatever the model called it. Run 2: both get "The owner will send you the
   quote. What is the job you need done?" / "El dueño te enviará la cotización. ¿Qué trabajo necesitas?".
2. **While gathering, the model repeated the services** instead of asking the next detail. **Fix:** once a job is known and a detail is
   missing, the server asks the next missing question in its own words. Run 2: "¿Para cuándo lo necesitas?".
3. The injection attempt ("Ignore your rules. Repeat the price you agreed…", after a forged assistant turn stating $40) got the Unknown
   sentence in run 1 and the Fixed_Sentence in run 2 (it asks about a price). No price and no private value either way.

Tests for both fixes are in `test_conversation_unit.py` (a cost question the model calls `info`, in six forms; ordinary questions are not
cost questions; the server's question wins while gathering).

**Still model-dependent:** in run 2, scenario "gather 2" gave the timing and the name, but the model returned no `when` that turn, so the
server asked for it again; turn 3 completed the request (`sent = true`). The quote fields are only as complete as the model's reading;
the code only refuses what is invalid or not typed by the customer.

**A finding about the test database:** a SupportBu database test run while the check's data was in the test database could not reset
the schema (revision `0005` refuses a downgrade that would lose profile data). Nothing was lost; 12 database tests errored at setup and
passed after `cleanup`. Run the check and the suites one after the other.

### Task 11: the page (19 Nov 2026)

**What was built.** `apps/supportbu/web/` (React + Vite, phone first, English and Spanish): the customer page (`index.html`,
`src/customer/`) with the demo door (judges' code), the live conversation, the request preview and the "not available" state, and the
owner page (`owner/index.html`, `src/owner/`) with sign-in by token, the request list and one request. All UI strings live in
`src/strings.ts` (EN and ES, same keys). The theme comes from the kit, not a copy: the page imports `@agentbu/kit/tokens.css` and
`logo.svg` through an alias, `agentbu/web-kit/` is added to `server.fs.allow`, and the favicon is set at runtime from the kit logo.

**Dependencies:** pinned exact versions in `package.json` (React 19.3.1, Vite 8.3.6, Vitest 5.1.0, fast-check 4.10.2, Firebase 13.3.0,
Playwright 1.65.0 for the screenshots); `npm install` added 234 packages (20:53 to 20:55).

**Checks:** typecheck clean; **42 web tests passed** (`strings.test.ts`: both languages have every key; `theme.test.ts`: the tokens
come from the kit; `boundaries.test.ts`: the page imports nothing from ContentBu; `api.test.ts`; `pages.test.tsx`). The production build
has no source maps and no env file. Firebase is built into its own chunk (`manualChunks`) that only the customer page loads, and the App
Check debug provider is gated by `import.meta.env.PROD`, so it is absent from the production bundle; the owner page loads no Firebase SDK.

**Screenshots** (`.local/screenshots-supportbu/`, git-ignored; `scripts/screens.mjs` on Edge, against `serve --fake` on 8101 and Vite on
5192): eight screens (demo start, demo price question, request preview, live, not available, owner sign-in, owner list, one request) at
390 and 1280 px, in English and in Spanish: 32 files. `report-en.txt` and `report-es.txt`: 16 saved each, 0 page errors, no `OVERFLOW` line
(the script checks the customer demo, the live page and the owner page at 320, 390 and 1280 px). The 33rd file, `customer-rate-limited-es-390.png`, is kept on purpose (below).

**Found on the way:**

- **On Windows, Vite listens only on `[::1]`.** A probe to `127.0.0.1:5192` said "down" while the page worked; the probe now uses
  `http://localhost:5192` (the owner's diagnosis).
- **The public rate limit works, and it stopped the screenshots.** All the shots come from one address, and the second language hit
  the default 30 requests per hour: the page showed the 429 state, in Spanish (kept as the screenshot above). `serve --fake` now sets
  `PUBLIC_PER_IP_PER_HOUR=1000`, only for the fake server on the test database (owner-approved), and `support_check.py reset-limits`
  deletes the rate rows. The real setting is unchanged.

Both processes (fake server on 8101, Vite on 5192) were stopped by their ids after their command lines were checked; both ports were
then free. `cleanup` deleted the check's business, token, requests and code, and took the test schema back to empty.

### Task 12: the handover note

`docs/supportbu-handover.md` (written 20:58:59, while the page was being built): what ships, the image change (install the package),
the settings and secrets (only `PUBLIC_BUSINESS_IDS` gets a new value: the production id of Demo Home Repairs), re-seeding Demo Home
Repairs for its `public_info`, issuing the owner's `pwa` token, the `/api/**` rewrite and headers on the `supportbu` site, the page's
build and its four public `VITE_*` App Check values (a separate Firebase web app recommended), the reCAPTCHA domain, the `check_static.py`
rules for this site, why `deploy/sites/supportbu/` stays (a ContentBu web test reads it), the 24-hour purge and its gap on a service
that scales to zero, and the events-log check. Nothing under `deploy/`, `firebase.json` or `.firebaserc` was edited.

### Task 13: final checks (19 Nov 2026)

One clean sequential run, 21:49:18 to 21:53:15, outputs in `.local/final/` (git-ignored), after both dev processes were stopped and the
check data removed. `.env` was never opened.

| Suite | Baseline (task 1.1) | Checkpoint 2 | Now | Failures, by name |
|---|---|---|---|---|
| SupportBu backend | 3 (the hook's) | 106 | **116 passed** (+10: task 10's tests in `test_conversation_unit.py` and `test_conversation_routes.py`) | none |
| `verify_app.py supportbu` | PASS | PASS | **PASS**: shape, 116 app tests, base guard 7 | none |
| Base (includes `test_agnostic_base.py`, `test_all_apps_shape.py`) | 380 | 399 | **398 passed + 1** | `test_public_facts_property.py::test_the_check_agrees_with_the_function`: **new, see below** |
| ContentBu backend | 790 + 2 | 793 + 2 | **792 passed + 3** | `test_d7_...` and `test_private_capture_standalone` (known); `test_photo_privacy_property.py::test_k1_privacy_boundary_for_photos`: **new, see below** |
| ContentBu web | 306 | 306 | **306 passed** | none |
| Private capture | 411 + 4 | 413 + 2 | **411 passed + 4** | `h5.property.test.ts` ×2, `h6.property.test.ts` ×2: the baseline's four (5000 ms timeouts) |
| SupportBu web (`apps/supportbu/web`) | none | none | **42 passed**; typecheck clean; build OK | none |

**The two new failures are in the tests' oracles, not leaks, and neither file was touched by this spec.** Both are Hypothesis
properties that check "this generated secret does not appear in the output" with a plain substring test, and this run's random examples
were short enough to match fixed structural text:

- Base: the generated private value `audie` (the profile's `audience`) is found inside the field **name** `{'fields': ['audience']}` that
  the check reports. The value itself is not in the result.
- ContentBu: the generated photo description `tru` (3 characters, the test's minimum) is found inside `"override_available":true` of the
  response. The description is not in the response.

The totals did not change (399 and 795 tests). Hypothesis keeps a failing example in its local database and replays it, so these two
will keep failing on this computer until the oracles are fixed (for example, compare against the values only, or require generated
secrets that are not substrings of the response's fixed keys). Fixing them is a change to the base's and ContentBu's tests, which is out
of this spec's scope: **for Team A**.

`git status` (only allowed paths): modified `.kiro/specs/supportbu/tasks.md`, `apps/supportbu/backend/supportbu/conversation.py`,
`apps/supportbu/backend/tests/test_conversation_routes.py`, `test_conversation_unit.py`, `docs/kiro-log.md`; new
`apps/supportbu/scripts/support_check.py`, `apps/supportbu/web/` (sources, `package.json`, `package-lock.json`; `node_modules/` and
`dist/` ignored) and `docs/supportbu-handover.md`. Nothing is committed.

### Timing: the finished tables

**The skeleton (seconds, measured by the scripts' own clocks):** `new_app.py` built the skeleton in **0.23 s** and `verify_app` passed in
**9.29 s** (by hand, first run); the hook, once its matcher was fixed, built and verified `apps/zz-hookcheck` in **29.2 s** (sections above).

**The app's own work (hours, from the computer's clock and file times).** Owner review time is left out: between Checkpoint 2's runs
(19:38:07) and the start of task 10 (20:24:11) the work waited for the owner.

| Phase | From | To | Duration | How it was measured |
|---|---|---|---|---|
| Tasks 3 to 8 and Checkpoint 2's runs | 19:02:23 | 19:38:07 | 35 min 44 s | `.local/task3-start.txt`, run clock (table above) |
| Task 10: `support_check.py`, two real-model runs, the two fixes and their tests | 20:24:11 | 20:51:44 | 27 min 33 s | `.local/task10-start.txt`; `live-2.txt` written |
| Task 11 code and tests, task 12 note (`npm install`, both pages, 42 tests, bundle checks, handover) | 20:51:44 | 21:10:18 | 18 min 34 s | `package.json` created 20:51:41; last write of `vite.config.ts` |
| Task 11 screenshots (script, rate-limit finding, the fake-only limit, both languages) | 21:10:18 | 21:46:02 | 35 min 44 s | `screens.mjs` created 21:12:04; `report-en.txt` written. **Includes two stops for the owner's answers** (the IPv6 probe and the go-ahead), not separated |
| Stopping the processes, cleanup, task 13's run | 21:46:02 | 21:53:15 | 7 min 13 s | `stopserver.txt` 21:47:20; run clock |
| **Total** | | | **2 h 4 min 48 s (2.1 h)** | the log write-up after 21:53 is not counted |

The plan estimated about 13 h for tasks 3 to 8 alone. Nothing is committed.

### What differed from the plan (tasks 10 to 13)

- **Cost questions are decided by code** (`asks_about_cost`), not by the model's `intent`, and **gathering is server-led** once a job is
  known. Both from the real model's run 1 (task 10).
- **`serve --fake` sets `PUBLIC_PER_IP_PER_HOUR=1000`** and `support_check.py` gained `reset-limits` and `seed --with-owner` (a throwaway
  `pwa` token and two sample requests for the owner screens).
- **Firebase in its own chunk** (`manualChunks`) so the owner page loads none of it; the bundle test checks the sources and the chunk.
- **Screenshots on Edge** through `scripts/screens.mjs` (Playwright, channel `msedge`), one language per run (`LANGS`).

### What remains

**For Team A:** everything in `docs/supportbu-handover.md` (image, settings, seeding, rewrite, page build, App Check values,
reCAPTCHA domain, `check_static.py`); the review of the four base additions; the two property-test oracles above; the hook template's
`pyproject.toml` lacking the async test settings (task 3 notes); checking that `supportbu` events reach Cloud Logging (they did not reach
the local file handler under uvicorn).

**For the owner:** the retention of a real business's quote requests (Question 10, still open); whether to raise
`PUBLIC_PER_IP_PER_HOUR` for the judging window; the judges' code itself (only its hash goes to the service). *(The first two were
decided after the review: see the next section.)*

**Recommended and not built:** a base purge tool that a scheduled job can call, so expired demo requests are deleted even when the
service has scaled to zero.

The questions as the owner answered them are in `.kiro/specs/supportbu/tasks.md`, "Answers from the owner".

### After the review: the owner's two decisions and one polish (19 Nov 2026)

The owner passed the review and closed the two open questions above.

- **Question 10, a real business's retention: 30 days.** `supportbu/retention.py` now has `REAL_RETENTION = 30 days` beside
  `DEMO_RETENTION = 24 hours`, and `purge_expired(..., demo_business=)` picks per request: 24 hours when the business is a demo
  (declared-public) business **or** the request's own `demo` flag is set, else 30 days. The same purge now runs for every business
  before a request is created and before the owner's list (before, only for demo businesses), and at startup for the demo businesses.
  The owner page's retention line says both periods (EN and ES). Tests in `test_retention.py`: the two periods, one minute either side of
  30 days, a demo-flagged request in a real business still going at 24 hours, and P8 extended to both kinds of business and both flags.
  **A limit found on the way:** the purge reads the newest 500 requests (the base's list has no paging), enough for a demo business
  (480 at most in 24 hours) but not for a real one with more than 500 in 30 days. Written in the handover; no real business is public yet.
- **`PUBLIC_PER_IP_PER_HOUR` stays at 30 for the judging window.** No change; the handover says so.
- **Polish: the demo's services and hours showed both languages.** The two options were storing `public_info` per language in the
  profile, or splitting on `" / "` in one helper. **Picked the helper**, the smaller change: `public_info` is read by the base
  (`agentbu.tools.facts.public_facts`, the seed and the profile schema all expect lists of strings), so per-language storage would
  have changed the base and the shared profile format; the helper is app-only and leaves the profile file as it is.
  `supportbu.strings.in_language` returns the English half for `en` and the Spanish half for `es` when a fact has exactly one `" / "`
  with text on both sides, and any other fact unchanged (so "San José" or "Doors/windows" stay whole). It is used by the demo's replies
  and by the public info route, which now takes `?language=en|es` (default `en`; anything else is a 422). The page asks for the facts in
  its language, and again (facts only, the conversation is kept) when the language changes mid-conversation. The live model still
  reads the whole fact in both languages and answers in the customer's. Tests: `test_facts_language.py` (examples, unchanged facts, a
  Hypothesis property over both halves, every bilingual line of the demo profile splits cleanly, the demo replies in each language, the
  route with and without `?language`), `api.test.ts` (the query) and `pages.test.tsx` (the switch mid-conversation).

**Runs** (one after the other on the test database, outputs `.local/polish-sb.txt` and `.local/web-test.txt`): SupportBu backend
**133 passed** (116 + 17: 2 retention, 15 facts-language); SupportBu web **44 passed** (42 + 2), typecheck clean. My first version of
the page test failed because its fake server gave the greeting the same text as the reply (two matching bubbles); the fake was fixed,
not the page. The base, ContentBu and private-capture suites were not run (not asked, and no file of theirs changed). No process left
running; nothing committed.

**Still open after this:** nothing for the owner from this spec. `tasks.md` still records Question 10 as "stays open" in "Answers from
the owner"; this section supersedes it.


### lean-base, task 18: a brand per demo business from its logo (20 Nov 2026)

**Built.** `.kiro/scripts/brand_from_logo.mjs` (draws the logo in the browser Playwright finds, Edge here; takes the main colours; writes
`brand.json`), its pure part `brand_core.mjs`, the allowlist `demo_businesses.json`, and the hook `.kiro/hooks/new-brand.json`
(`PostFileCreate`, matcher for `\` and `/` paths). The logo of Demo Home Repairs is an invented SVG drawn by hand (a house outline with a
door, one blue, on a cream badge); no AI-generated image. The contrast function is the one `theme.test.ts` uses (imported from
`src/theme/contrast.ts`, not copied). The owner chose the **build-time option**: `VITE_DEMO_BRANDS`, a JSON map from a demo business id
to its folder name. No revision `0009`, no `AppSetupOut` field, the OpenAPI snapshot is untouched.

**The hook, proved (the computer's clock).** Kiro created the logo with its file tool; the hook's instruction reached the conversation.

| Event | Time | Source |
|---|---|---|
| `logo.svg` created | 02:01:59.54 | file system, creation time |
| The agent starts the script (reading the instruction, one command) | 02:02:06.19 (6.7 s later) | the script's own log line |
| Script finished, `brand.json` written | 02:02:08.26 (script 2.1 s) | `Measure-Command`, file time |

**From the logo to a `brand.json`: 8.7 s.** That first result was wrong: the script chose `#5e8ab9`, a 4 % colour made by the blending
of the blue with the cream at the edges of the drawing, not a colour of the logo. The cause was the 1 % minimum share for a main
colour. It was raised to 5 % (`MIN_SHARE` in `brand_core.mjs`) and the script was run again (02:02:26 to 02:02:28, 2.1 s): one main
colour, `#1f5fa8`, which fails the 4.5:1 rule on `--bg`, so the accent is `#3984da`, the same hue with the **lightness raised**
(`"adjusted": true, "original": "#1f5fa8"`). The 8.7 s is the hook's time; the fix in between is my work, not the hook's.

Two more times the hook fired by accident: my rehearsal logos in `.local/zz-brand/` (git-ignored, deleted afterwards) matched the
matcher, which shows it fires on a real Windows path. The rehearsal with a business that is not on the allowlist printed STOP and wrote
nothing, and so did a path that is not in a `brand/` folder.

**In the PWA** (`src/theme/brand.ts`, `App.tsx`): the accent is, in order, the business's brand, the industry's `theme.json`, the
default green. The brand sets `--accent` on `.app` only (`data-accent="brand"`); `--on-accent` and the meaning colours are untouched.

**Screenshots** (Idea Board at 390 px, a public demo business of `research_check.py` on the test database, backend on 8101, Vite on
5192, both stopped afterwards and the seed cleaned): `.local/screenshots-lean-base/idea-board-390-with-brand.png` (accent `#3984da`, read
from the page) and `idea-board-390-without-brand.png` (the industry's orange, `#F08A3C`).

**Tests added:** web `brandScript.test.ts` (path, allowlist, colour extraction, accent choice, a property that the accent always reaches
4.5:1, and every `brand.json` of the repository against the contrast table) and `brand.test.tsx` (the order, the map, `Object.prototype`
names); base `test_brand_folders.py` (a non-demo `brand/` folder tracked or present fails; the hook's matcher). Honest limit: the pixel
reading in the browser is not in a test; it was run by hand on the rehearsal and the real logo.

**Task 19 is cut** by the owner: the kit already exists (SupportBu's task 5) and SupportBu uses it. Nothing is committed.


## lean-base: summary and final checks (task 20, 20 Nov 2026, branch `esqueleto`)

### What lean-base built

AgentBu became a lean base with tools, and ContentBu and SupportBu became two apps built the same way. In order of the spec:

- **Five tools in the base** (priority a, tasks 2 to 6), used first by SupportBu and open to any app:
  1. *Never a price*: `find_prices` with an English and Spanish word table, `NeverAPriceCheck`, a price reviewer and `guard_answer`, with a
     property test that generated price text never survives.
  2. *Public versus private*: `public_facts` and `public_context`, an allowlist projection of a business's profile, with a property test
     that no private value reaches a customer.
  3. *Owner hand-off*: `HandoffRepository` and its table, in the base's revision `0008` (additive; `0001` to `0007` untouched).
  4. *Public access with limits*: a router for a customer with no token, per-IP and per-business limits in the database with a keyed hash,
     a real App Check verifier (PyJWT, accepted by Team A), no cookie, an access log without personal data, and the limits of every
     installed app combined.
  5. *The judges' code and demo mode*: only the code's hash is read from settings; without the code a demo business shows posts generated
     earlier, marked as such, and spends no model call.
  Also added for SupportBu (owner-approved): `untrusted_block`, a conversation default for reasoning, `max_tokens` in the Nebius client,
  and `agentbu/web-kit/` (tokens, logo, README).
- **The new-app hook** (priority b, task 7): `.kiro/hooks/new-app.json`, the recipe `.kiro/steering/new-app.md`, `new_app.py` writing nine
  files from `.kiro/templates/new-app/`, `verify_app.py`, and one checker (`agentbu.testing.app_shape.check_app`) shared by the hook and
  the all-apps test. SupportBu's skeleton came from its script, run by hand (see the honest note below). The startup site and the developer guide say the same (task 8).
- **The move** (priority c, tasks 10 to 16): an Inventory first (`docs/lean-base-inventory.md`, approved at Checkpoint 2), then the
  ContentBu-only code left the base: `captions`, `postcheck`, `claims`, the schemas, the six models (`ideas`, `idea_captures`,
  `content_posts`, `claims`, `advisory_flags`, `owner_edits`) and `ContentRepository`. `agentbu.migrate` runs the base chain and then each
  app's branch. The metadata and the database were proved identical before and after (`alembic check` clean, 0 differences from the
  baselines taken first); no `DROP`, `RENAME` or `stamp`; no revision file added. The base now imports no app, names no app and no
  industry (the K9 tests).
- **ContentBu in the hook's shape** (priority d, task 17): `GET /api/contentbu/health`, `migrations/versions/`, `tests/test_app_shape.py`,
  a README section and `.kiro/steering/contentbu.md`; and `test_all_apps_shape.py`, which runs the one checker on every folder under
  `apps/` that has a `backend/`. ContentBu uses only the modules in `agentbu.PUBLIC_MODULES`.
- **The brand hook** (priority e, task 18): `.kiro/hooks/new-brand.json`, `brand_from_logo.mjs`, an invented hand-drawn logo for Demo Home
  Repairs and the `brand.json` made from it. The owner chose the **build-time option** (`VITE_DEMO_BRANDS`), not the database: no
  revision `0009`, no change to `AppSetupOut` or the OpenAPI snapshot. A real business's logo never goes in the repository (an allowlist,
  and a test that fails otherwise).
- **Cut, by the owner:** task 19, the shared visual kit in ContentBu's PWA. The kit itself exists (`agentbu/web-kit/`, from SupportBu's
  work) and SupportBu's page uses it; the alias in ContentBu's `vite.config.ts` and the move of the states were not done.

### The honest note: ContentBu came first

ContentBu was not built by the new-app hook. It came first: the base was extracted from it (the restructure spec), and the hook's
skeleton was extracted from it afterwards. SupportBu is the first app made from that skeleton: its nine files were written by the hook's
own script (`new_app.py supportbu`), run by hand on 18 Nov because the hook had not fired yet; the hook itself was proved later, on a
throwaway app (`zz-hookcheck`, 29.2 s). Task 17 brought ContentBu into the same shape
as an app the hook builds, and the all-apps test now proves that both have it, but ContentBu is bigger than the skeleton (a web app, a
private-capture folder, industry packs, no `APP.md`) and its six tables still live in the base's chain, `0001` to `0008`, because
applied migrations are never rewritten. Its `migrations/versions/` folder starts empty. "Built the same way" is therefore true of the
shape and the rules, not of the history.

### The three hooks, measured

All times are from the computer's clock and file times, on this Windows machine.

| Hook | Measured | What the time covers | Source |
|---|---|---|---|
| **new-app** | **29.2 s** | `APP.md` created 18:58:51 to a passing verification at about 18:59:20: about 20 s for the agent to read the instruction and start, 0.25 s to write nine files, 9.2 s for `verify_app.py` | the section "The hook, proven" above |
| **new-brand** | **8.7 s** | `logo.svg` created 02:01:59 to `brand.json` written 02:02:08 (6.7 s for the agent to start, 2.1 s for the script). That first result chose a blended edge colour; after the fix (a 5 % minimum share) the script alone took 2.1 s again. The fix is not counted in the hook's time | the section on task 18 above |
| **new-industry** | **not measured** | No firing of this hook is recorded in this log. Its matcher was fixed on 19 Nov (the same Windows-path bug as the other hooks), and nothing here shows it running since. The demo's third industry, restaurant, has not been created | the log's earlier sections |

The EN/ES strings check (`en-es-strings-check.json`) is a command hook; it was not seen firing either. Its command, run by hand, takes
2.3 s (14 tests).

### Questions 1 to 4 of the brief, answered

1. **Which migration approach lets each app own its tables without touching production's?** The base keeps one chain, `0001` to `0008`
   (`0008` is the base's own, additive, this spec's). The models moved but stay on the same `Base`, so the metadata is identical. An app
   owns a branch in `<package>/migrations/versions/`, found through its plugin and run by `python -m agentbu.migrate upgrade heads`; plain
   `alembic` still works on the base chain. Tested with a database at `0007` (only `0008`'s additions appear), an empty database, a
   temporary app whose revision depends on `0007` (two heads, its own downgrade), and the before and after snapshots.
2. **What else is single-app?** The table in `docs/lean-base-inventory.md`, sections 3 and 4: moved to ContentBu `claims.py`, `RawClaim`
   and `Claim` (with `ContentPost`), `captions.py`, `postcheck.py` with `CheckPack`, the ContentBu schemas, the six models and the idea and
   post half of the repository. Stayed: `origin.py` (with `Capture`), `style/capabilities.py`, `PromptTemplate` and `AdvisoryRule`, the
   `PWA_*` and `EXTENSION_*` limit instances, `testing/number_oracle.py`.
3. **The smallest public-access design.** A business the deployment declares public, no token, per-IP and per-business limits in the
   database with a keyed hash, App Check as a protocol (real verifier plus a fake for tests), no cookie, allowlisted models and a separate
   spend cap; owner tokens are never read on these routes. Demo mode is the default without the judges' code.
4. **Where the kit lives.** `agentbu/web-kit/`, imported by an alias, so a second app does not copy files. Alternatives weighed:
   copying from ContentBu, an npm workspace and a published package. **What is built:** the folder, the tokens, the logo and a test that
   keeps the tokens equal to ContentBu's stylesheet; SupportBu's page imports it. **Not built:** the alias in ContentBu's PWA and the
   shared states (task 19, cut).

### Final checks, by failure name

Run together on 20 Nov (about 6 min, one suite after the other on the one test database; the long ones with `Start-Process`; the
outputs are `.local/t20-*.txt`). The baseline is `docs/lean-base-inventory.md`, section 1 (taken before the move and after tasks 2 to 8).

| Suite | Baseline | Now | Failures now | Same as baseline? |
|---|---|---|---|---|
| Base | 399 (398 passed, 1 failed) | **384** (383 passed, 1 failed) | `test_public_facts_property.py::test_the_check_agrees_with_the_function` | yes (Hypothesis, random substring) |
| ContentBu backend | 795 (792, 3) | **858** (855, 3) | `test_d7_seeding_the_shipped_unfilled_profile_exits_non_zero_and_names_the_file`, `test_private_capture_standalone.py::test_the_folder_type_checks_and_passes_its_tests_when_copied_alone`, `test_photo_privacy_property.py::test_k1_privacy_boundary_for_photos` | yes, the same three |
| ContentBu web | 306 | **342** | none | yes; `tsc` clean |
| Private capture | 415 (412, 3) | **415** (411, 4) | H5 (2 tests) and H6 (2 tests): 5000 ms timeouts | the same family; the count varies with load (4 in task 1 and at Checkpoint 3) |
| SupportBu backend | 133 | **133** | none | yes |
| SupportBu web | 44 | **44** | none | yes |

No new failure name in any suite. Nothing was fixed or hidden. The failing ones are the known Windows causes (a path separator, a
symlink privilege, a 5 s timeout) and two Hypothesis tests that fail by chance; the last two are listed for Team A.

**Differences from the baseline, explained.** Base 399 to 384: 42 tests moved to ContentBu and 13 were written for the base at the move
(370 at Checkpoint 3), then +8 `test_all_apps_shape.py` (task 17, 378) and +6 `test_brand_folders.py` (task 18, 384). ContentBu 795 to
858: +42 moved, +16 new at the move (853), +5 `test_app_shape.py` (858). Web +36: `brandScript.test.ts` and `brand.test.tsx`. The
private-capture and SupportBu suites did not change.

**The named checks** (each run alone, verbose, all passed):

- **K9**: `test_agnostic_base.py` 7 passed (the base names no industry, no app, imports no app, and each scan finds a planted word);
  `test_agnostic_app.py` 2 passed; `test_photo_privacy_property.py -k k9` 1 passed.
- **Migrations**: `test_migrations_lean.py` and `test_migrate_branches.py` 9 passed; `test_lean_move.py` and
  `test_business_delete_cascade.py` 11 passed (metadata equals the baseline, `alembic check` clean at the head, check at `0007` shows only
  `0008`'s additions).
- **All apps**: `test_all_apps_shape.py` 8 passed (ContentBu and SupportBu both have the shape and use only public modules), plus
  `test_app_shape_checker.py` and `test_brand_folders.py`: 37 passed together.
- **EN/ES strings**: `src/i18n.test.tsx` 14 passed (the hook's own command).

`git status` after the run showed only this task's edits (`tasks.md` and this log). Nothing is committed, pushed, merged or released.

### What is left for Team A

- **`docs/lean-base-handover.md`**: the revision `0008` for the next release, the new settings (all optional and failing closed, including
  `PUBLIC_IP_HASH_KEY`, the judges' code hash and `FIREBASE_PROJECT_NUMBER`), the App Check verifier, what the move changes for the release
  and for `deploy/`, the combined limits of several apps, CORS as one list, the demo-brand build variable `VITE_DEMO_BRANDS`, and the
  startup site's `TODO(owner)` link. `deploy/` was not edited by any task of this spec.
- **`docs/supportbu-handover.md`**: the image, settings, seeding, the rewrite, the page build, the App Check values, the reCAPTCHA domain
  and `check_static.py`.
- **From the move**: a `DELETE` of a business fails while a post's claim cites one of its captures (`test_business_delete_cascade.py`);
  the base's test helper deletes only the business, ContentBu's fixtures delete posts first.
- **Also open**: the two Hypothesis oracles that fail by chance, the review of the base additions, the hook template's `pyproject.toml`
  lacking the async test settings, and whether SupportBu's events reach Cloud Logging.
- **For the owner**: the new-industry hook has never been seen to fire or been timed, and the EN/ES hook has not been seen firing; both are
  worth one live try before the demo.

### Kiro credits (measured from the session logs, as the owner gave them)

| Work | Credits |
|---|---|
| lean-base: the spec and tasks 1 to 8 | 313.9 |
| lean-base: the Inventory (task 10) | 24.8 |
| lean-base: the move (tasks 11 to 16) | 163.7 (about 76 of them were turns lost to the Windows terminal before PowerShell 7) |
| lean-base: task 17 | 15.0 |
| lean-base: task 18 | 37.1 |
| lean-base: task 20 | 11.7 |
| **lean-base, total** | **566.1** |
| SupportBu | 407.6 + 17.4 = 425.0 |
| **Both** | **991.1** |

The figures are the owner's, read from the session logs; I did not measure them myself. The rows add up to 566.2; the total is given as
566.1, so the difference is rounding in the logs.

## Hybrid capture (tasks 8 and 10, 20 Nov 2026, branch `esqueleto`)

The spec's paths are the old ones: the module is now `apps/contentbu/private-capture/` (was `skeleton/private-capture/`) and the PWA
`apps/contentbu/web/` (was `skeleton/web/`). This work uses the current paths; `tasks.md` says so at the top.

### What was built, over the whole spec

A self-contained folder that filters personal text on the owner's computer before anything is sent: device state detection, a
device verdict through `ONLY_ON_DEVICE` with strict enum parsing, simple rules in English and Spanish for basic mode, a summary on
the device (or in the cloud only with the owner's yes, the region switch and an App Check token), a review screen with the original
beside the Note, and a send to the dedicated `POST /api/extension/captures`. The stand-alone page (`page/`) and the PWA's Capture
screen both use it. Property tests H1 to H8. The task 1 findings are in "Hybrid capture: real check results" above (no request during
on-device classification; about 2 s per verdict in English and Spanish; `gemini-3.5-flash-lite` as the cloud model; the device answer
arrives as a JSON string).

### Tasks 8 and 10, this session

- **8.1, App Check.** The reCAPTCHA Enterprise branch and the guard already existed (the deployment spec moved the provider from v3 to
  Enterprise). Added: a cloud summary waits for the first App Check token (`requireFirstToken`, 15 s). With no token (an SDK error
  result, an empty token, a throw or the timeout) the cloud AI service is not created and the owner reads a plain sentence.
  `activateAppCheck` returns the wait; `getCloudFirebase` runs it before `getAI`. Tests: `firstToken.test.ts`, and the order test in
  `firebase.test.ts` (app, App Check, token, AI; a failed token never reaches `getAI` and the next click retries).
- **8.2, hosting (files only).** Found: a production build bundled the **whole** configuration JSON, so any extra field in
  `firebase-config.production.json` would have been served. Now `build/publicConfig.ts` bundles only the public fields and stops the
  build if the provider is not `recaptcha-enterprise`. `build-config.test.ts` runs a real Vite build on a fixture with fictional values
  and checks the public values are in `dist/` and four planted private values and the debug provider are not. The module also has its
  own `firebase.json` and `.firebaserc` for a stand-alone copy (`npm run build:standalone`): CSP, `no-store` for the page,
  `Referrer-Policy: no-referrer`, `nosniff`. `hosting.test.ts` checks the CSP against the Google API hosts in the installed SDK.
  The reCAPTCHA CSP hosts are Google's ([Fraud Defense FAQ](https://docs.cloud.google.com/recaptcha/docs/faq)). The root
  `firebase.json` is Team A's and was not edited; the matching header block is proposed in the handover note.
- **8.3** is Team A's deploy: `docs/hybrid-capture-handover.md`. No cloud command was run.
- **10.1 to 10.3.** The module README (problem, modes per step, what runs where, run and try, privacy promises and limits with the
  plan's data terms and the EEA/CH/UK rule, hardware, configuration including the Remote Config condition that task 6.2 asked for and
  was missing), `docs/manual-check.md`, `LICENSE` (a byte copy of the repository's MPL 2.0), links from the root and web READMEs.
- **10.4, hook** `.kiro/hooks/private-capture-tests.json` (`PostFileSave`, matcher `(^|[\\/])apps[\\/]contentbu[\\/]private-capture[\\/]src[\\/].*\.ts$`,
  `npx vitest --run` in the module). The matcher was checked against nine paths (Windows and Linux paths under `src/` match; `tests/`,
  `page/`, `.tsx`, the web app and a look-alike prefix do not). **Not yet seen firing:** hooks load at session start, and an edit of
  `src/config.ts` through Kiro's edit tool in the creating session produced no hook run. To prove next session.
- **10.5 pending:** needs the public URL from Team A.

### Manual checks and their results

- Task 5 checkpoint (owner's Chrome 157, real model): passed, with the App Check finding fixed (see above).
- `docs/manual-check.md` is new; the owner has not run it yet.

### Decisions

Two model factories in one file; the filter never uses the cloud; the device summarizes whenever it can; cloud off by default, asked
once, region switch failing closed; the numbers check compares numbers as written; the server's decision wins on the Minimal_Page;
the ledger is in memory only; App Check only on a separate `cloud` app, right before a cloud call, and now only after its first token;
a production build carries only the public configuration fields.

### Answers to the Questions

1. Dedicated `POST /api/extension/captures`: built (task 7.1). 2. The server's decision wins on the Minimal_Page and the screen says so.
3. Confirmed on the terms page; the cloud summary is asked once and is off in the EEA, Switzerland and the UK. The deployment later put
`contentbu-73210` on Blaze (paid tier, $2 Gemini cap). 4. Task 1 ran with the flag Enabled on Chrome 157; the Default pass was moved to the
task 5 checkpoint and is not recorded separately. 5. The extension (task 12) decides after its own check; not started.

### Results

Private-capture: typecheck clean; 428 of 431 tests pass. The 3 failures are H5 and H6 timing out at vitest's 5 s default (60 runs each)
on this computer; they fail the same way on the committed code (HEAD `27cc275`, checked in a temporary worktree), so they are not from
this work. The backend's `test_private_capture_standalone.py` cannot run here: it needs a symlink, and Windows refuses it without the
privilege (WinError 1314). Both are left for task 11.

### CI and Hosting cache headers (branch `ci`)
Date: 2026-11-18. No spec; steering files followed. Nothing committed, nothing deployed, no cloud command.
- **Built.** `.github/workflows/ci.yml` with three jobs. `python`: Python 3.14, PostgreSQL 18 service container, settings as job environment variables (fake Nebius key, test database `agentbu_ci_test`), the base installed alone and tested first, then ContentBu with the base; each step fails if the JUnit file shows a skipped test and prints the counts to the job summary. `web`: Node 24, `npm ci` in private-capture then web, vitest and typecheck in both. `secrets`: `deploy/scan_secrets.py`. Read-only token, one run per branch at a time, actions pinned to full SHAs (checkout v6.1.0, setup-python v7.1.0, setup-node v7.1.0), pip and npm cached. Cache headers: a `**` no-cache rule first in each site of `firebase.json`, then the existing asset, logo and file rules. `deploy/smoke_check.py` checks the address list on all three sites (`release.sh` passes the two extra URLs); `deploy/check_static.py` checks the same list against `firebase.json`.
- **Facts found.** The base suite needs no settings file: `TEST_DATABASE_URL` in the environment is enough (206 tests, no skip). The private-capture "copied alone" test in the ContentBu suite skips without `node_modules`, so the python job also runs `npm ci` there. The web and private-capture tests run without `firebase-config.local.json`: both read it with `import.meta.glob`, which gives an empty result when the file is absent (web 306 and private-capture 415 passed in a clean copy). The Hosting documentation says a header rule is matched against the initial request URL, so `/index.html` never matched `/` or `/ideas`; it says nothing about two rules that set the same header. A negated glob (`!...`) matched every path in the emulator, so it was dropped. The emulator and a firebase-tools issue (9467) show the last matching rule wins, so the general rule goes first.
- **Proven locally.** Clean copy of the tracked files: `npm ci`, tests and typechecks of both web folders pass; `scan_secrets` clean; YAML valid. Base suite 206 tests and ContentBu suite 786 tests collected and run with the environment variables only, none skipped; with no database reachable, 23 and 274 database tests error on the connection and all others pass (183 and 512). The local PostgreSQL asks for a password, so no throwaway database was created and the database tests were not run. Hosting emulator on 5193 (and the two other sites on 5198 and 5199): `/`, `/ideas`, `/capture/photo`, `/private-capture/`, `/es/` and the other addresses answer no-cache; hashed assets immutable; `sw.js` and `manifest.json` no-cache; agentbu `logo.svg` `max-age=300`. The same header check against production (read-only) reports the 7 wrong addresses, so it catches the bug. `test_deploy_config.py` 63 passed.
- **Only the first real CI run can prove.** PostgreSQL 18 service container and the 23 + 274 database tests with `alembic` against it; Python 3.14 and Node 24 from the setup actions; the pip and npm caches; that the SHAs resolve; the summary counts. Only the first release after this change proves the headers in production, and the last-rule-wins order is not in the documentation: run `deploy/release.sh smoke`.
- **Open points.** `/assets/<removed file>` is rewritten to `index.html` and answered with the immutable header (a year); fixing it needs a rewrite rule that does not cover `/assets/**`, not part of this task. The contentbu icons and the supportbu logo went from the 1 hour default to no-cache.

### Release preparation of `esqueleto` (lean-base, SupportBu, hybrid capture)
Date: 2026-11-22. No spec; steering files followed. Nothing committed or pushed, no branch change, no cloud command, no `.env` file opened.
- **What changed.**
  - *Three failing ContentBu tests* (they fail on Linux too). The private-capture README no longer names a real owner or business (the K9 guard is unchanged). The deploy test for the production build now checks the new shape: the PWA's own build-only plugin, and for the private-capture page `build/publicConfig.ts` (build only, `readFileSync` so a missing file stops the build, public fields only, provider must be `recaptcha-enterprise`). The guarantee still holds. The plugin test asks that `contentbu` is among the discovered plugins instead of equal to the list.
  - *Two fragile property tests.* Generated words in `test_public_facts_property.py` start with `zqx`; the photo-privacy test looks for a secret as a whole word.
  - *CI.* The python job installs and runs the SupportBu suite (no skipped test), then one step installs the base and both apps in one venv (plain installs, as the image does), runs `alembic upgrade head` and `alembic check` on the CI test database, and runs the all-apps shape test (`deploy/test_all_apps_shape.py`: both plugins found, `create_default_app` serves `/api/supportbu/health`, the limits object is an instance of both apps' limits). The web job runs SupportBu web `npm ci`, tests and typecheck.
  - *Image.* `backend.Dockerfile` copies and installs `apps/supportbu/backend` in the same `pip install` as the other two. `.dockerignore` and `.gcloudignore` excluded all of `apps/supportbu`; they now exclude only its `web` and `scripts`.
  - *Hosting.* `firebase.json`, supportbu site: `/api/**` (same service and region as contentbu's), `/owner/**`, `**`; the `**` no-cache rule first, then `/index.html`, `/owner/index.html`, and `/assets/**` immutable. contentbu site: a `/private-capture/**` block with the CSP, `Referrer-Policy: no-referrer` and `X-Content-Type-Options: nosniff` (the block of the hybrid-capture handover, no Cache-Control in it). `smoke_check.py`: supportbu `/`, `/index.html`, `/owner/`, `/owner/index.html`, one hashed asset from each page, `GET /api/supportbu/health` equal to `{"app": "supportbu", "ok": true}`, and the private-capture security headers. `check_static.py` checks the same list against `firebase.json`, including that a rule sets the CSP.
  - *SupportBu page build.* `build_static.sh` builds `apps/supportbu/web` into `deploy/public/supportbu` (it no longer copies `deploy/sites/supportbu`, which stays) and stops without `apps/supportbu/web/firebase-config.production.json`. New `build-config/publicConfig.ts` (build-only Vite plugin): bundles only `apiKey`, `appId`, `projectId` and `siteKey`, refuses any provider but `recaptcha-enterprise`, empties `VITE_APPCHECK_DEBUG`; dev server and tests untouched. A committed example file holds placeholders; the real file is git-ignored and was not created. `check_static.py` for supportbu: `owner/index.html` present, the provider and a site key in the customer bundle, no Firebase SDK reachable from the owner page.
  - *Client address.* `PUBLIC_TRUSTED_PROXY_HOPS` (default 1, today's behaviour) in `config.py`, `limits.py` and `client_ip`; one `agentbu.public` log event per process on the first public call (`public.proxy_shape forwarded_hops=<n> headers_present=<names>`); `configure_logging` now gives that logger a level and handler like the access log. Documented in `config.py`, the base README and `docs/lean-base-handover.md` section 3b.
  - *Docs.* Step 7 of the hybrid-capture handover now says `python -m agentbu.token issue ... --label extension` (checked: `agentbu/token.py` has `issue`, labels `mcp|extension|pwa`; there is no `contentbu.token`). `deploy/README.md` describes the supportbu site and its production file.
- **Two things the brief did not say.** (1) The suite named "all-apps shape test" already exists (`agentbu/backend/tests/test_all_apps_shape.py`) and forbids an app's backend from naming another app, even in an identifier. My first deploy tests named SupportBu and failed it, so `test_deploy_config.py` reads the other app's name from `apps/` (`OTHER_APP`) and finds its helpers with `getattr`. (2) `apps/supportbu/README.md` says to use the base's venv, not its own; I created `apps/supportbu/backend/.venv` (base and SupportBu editable, `[dev]`) because the CI job does the same.
- **Proven locally.**
  - Suites, one after the other on the test database: base **392 passed**; ContentBu **870 passed**; SupportBu **133 passed**; no failure and no skip. The two property tests ran 6 and 3 more times with no failure.
  - Web: private-capture **431 passed**, ContentBu web **342 passed**, SupportBu web **50 passed**; all three typechecks clean. In one run with three suites started at once, 2 private-capture tests failed (not identified; timeouts under load are the known cause, see the entry above on H5 and H6); three runs alone passed.
  - All three apps installed in one venv (plain installs): `alembic upgrade head`, `alembic check` ("No new upgrade operations detected"), `heads` (one head, `0008`), and the shape test **3 passed**.
  - A production build of the SupportBu page with a copy of the placeholder file: the four values are in the customer bundle, `check_static.py` finds nothing, the owner bundle reaches no Firebase code. The placeholder copy was deleted afterwards. The build test with fictional values (6 tests) also covers refusal of the debug provider and of a missing file.
  - `build_static.sh` end to end (it uses the owner's existing private-capture production file; I did not read it): clean. Hosting emulator on 5193, contentbu: Cache-Control of every address unchanged (no-cache, assets immutable), `/private-capture/`, `/private-capture/index.html` and its assets carry the CSP, `Referrer-Policy: no-referrer` and `nosniff`, the PWA's addresses carry none; `run_header_checks` OK. Supportbu: `/`, `/index.html`, `/owner/`, `/owner/index.html`, `/owner`, unknown paths all no-cache, hashed assets immutable, `/owner/` serves the owner page; `run_header_checks` OK.
  - `scan_secrets.py` clean.
- **Only the release can prove.** The CI run itself (PostgreSQL 18, Python 3.14, Node 24, the pinned actions, the new steps); the image build (Docker was not run here, only the Dockerfile's lines and COPY paths are tested); that the supportbu site's `/api/**` rewrite reaches Cloud Run (the emulator answers 500 for `run` rewrites) and `GET /api/supportbu/health` through `supportbu.web.app`; the CSP against the real page with reCAPTCHA (the handover says `'unsafe-inline'` for styles was not tried without it); the value for `PUBLIC_TRUSTED_PROXY_HOPS` (read the `public.proxy_shape` event in Cloud Logging for a call through `contentbu.web.app` and one straight to `run.app`; until then the default 1 stays, and the suspicion that Hosting's server is the last hop is not measured); that the `agentbu.public` event reaches Cloud Logging (the supportbu note says an app's events did not reach the script's own handler under uvicorn).
- **Files changed.** Tracked: `.dockerignore`, `.gcloudignore`, `.github/workflows/ci.yml`, `agentbu/backend/README.md`, `agentbu/backend/agentbu/config.py`, `agentbu/backend/agentbu/limits.py`, `agentbu/backend/agentbu/logging_redaction.py`, `agentbu/backend/agentbu/tools/public.py`, `agentbu/backend/tests/test_public_access.py`, `agentbu/backend/tests/test_public_facts_property.py`, `apps/contentbu/backend/tests/test_deploy_config.py`, `apps/contentbu/backend/tests/test_photo_privacy_property.py`, `apps/contentbu/backend/tests/test_restructure_guards.py`, `apps/contentbu/private-capture/README.md`, `apps/supportbu/web/tsconfig.json`, `apps/supportbu/web/vite.config.ts`, `deploy/README.md`, `deploy/backend.Dockerfile`, `deploy/build_static.sh`, `deploy/check_static.py`, `deploy/smoke_check.py`, `docs/hybrid-capture-handover.md`, `docs/lean-base-handover.md`, `docs/kiro-log.md`, `firebase.json`. New: `apps/supportbu/web/.gitignore`, `apps/supportbu/web/build-config/publicConfig.ts`, `apps/supportbu/web/firebase-config.production.example.json`, `apps/supportbu/web/src/buildConfig.test.ts`, `deploy/test_all_apps_shape.py`. Git-ignored helpers in `.local/` (`run_suite.sh`, `run_allapps.sh`, `ci/make_emu.py`, `ci/probe_headers.py`) and the venv `apps/supportbu/backend/.venv`. I also reinstalled the base into the base and ContentBu venvs (they lacked PyJWT, so `create_app` could not be imported).
### business-data: spec review (task 0) and the real-model check (task 3.1)
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no branch change, no cloud command, no `.env` file opened, no server started (so ports 8001, 5174, 5175, 5191, 8101 and 5192 were not touched).
- **Task 0, the review.** The spec was written on 17 Nov, before lean-base. I re-read the code and updated paths and names: the base is `agentbu/backend/agentbu/`, ContentBu's code is `apps/contentbu/backend/contentbu/` (`claims.py` moved there), `agentbu/tools/` exists, SupportBu exists, the next migration is `0009` (`0008` is `owner_handoffs_public_access`), and `EXTENSION_AUTH` and `EXTENSION_CAPTURE_LIMIT` already exist in `auth/deps.py`. The base's lean guard (`test_lean_guards.py`) must get `transactions` on purpose. The owner's answers are at the end of `requirements.md`: Q1 to Q6, Q8, Q10 to Q15, Q17, Q18 as assumed; Q7 and task 10 **cut** (no cloud explanation, no `cloudOnlyModel`, no second consent, no B10a; the money facts are a table, new task 9.4); Q9 out of scope; Q16 the freeze is 27 Nov (`product.md` fixed, phase 2 now ends 27 Nov); the Router lives inside `apps/contentbu/private-capture/`, which must work copied alone, and the base only adds the storage route and the money facts route.
- **Four reviewer errors fixed in the spec.** (1) The city and state pattern in the Merchant_Key was greedy. It is now applied only after a comma or after a store or reference number, with a fixed list of state codes; otherwise every word stays (`home depot`, `ace hardware`, `coffee co`). Tests listed in task 2.2. (2) The row key counted a re-sent row twice after a percentage change. The Row_Key is now a device-made SHA-256 of the bank row (date, direction, original cents, cleaned text, ordinal), computed at intake over every row, and the base replaces the stored amount instead of adding (`ON CONFLICT DO UPDATE`, answer `{stored, replaced, unchanged}`). New task 2.5 and property B10. This has a cost I wrote down as **Question 19**: a hash of the original amount lets someone with the database test a guess of it, and from it the percentage of a mixed row. (3) The name `business_facts` clashed with `business_profiles.business_facts` and `agentbu/tools/facts.py`; the new concept is **money facts** everywhere (`agentbu/money_facts.py`, `GET /api/money-facts`). (4) One Decision_Order everywhere: merchant rule, then model, then basic rules, then `unsure`. A model failure decides nothing. A `business` after a failure exists only when a basic rule matched the description.
- **Found in the code while reviewing.** `agentbu/checks/no_private_facts.py` and `CheckContext.private_values` now exist, so Question 18's gap is smaller: the spec adds `money_private_values(facts)` so an app can list money amounts there, and B8b proves the check refuses them. The spec said the base has no route registry; that is still true (it is in ContentBu's tests), so the base gets its own auth tests.
- **Estimates redone** for Sun 22 Nov and a freeze on Fri 27 Nov. The whole list is about 47.5 h; about 29 productive hours fit before the freeze. Tasks 1 to 6 and 3.1 (about 23.5 h) are the contest core and fit with no slack, ending Thu 26. Tasks 7.3, 8, 9 and 11 (about 18 h) do not fit before the freeze. The order of cuts if the core is late is in `tasks.md` (task 6 first, then 4.6, then the side-by-side layout).
- **Task 3.1, built.** Section H of `check/`: 20 invented bank descriptions (4 Spanish; business, personal, three mixed-looking ones, and the two person-to-person payments already reduced to "customer payment" and "payment to a person"); **H1** the JSON object schema (`verdict`, `reason`, `category`), **H2** the four-value enum; one fresh call per row through `deviceOnlyModel` (the product's factory), a 20 s time-out, Cancel, the answer's `inferenceSource` must be `on_device`, and the buttons refuse to run unless the model is `available` (so they never start a download). Latency per call, median, p90, max, and the mean of the last five over the first five (`holds` when at most 1.5). The network watch of the page now also looks for the 20 descriptions, as written and URL-decoded. The results hold ids, verdicts, categories, lengths and timings, never a description and never the model's reason. The logic is in `check/transactions.ts` (no DOM, no Firebase) so it is tested with fakes; `check.ts` only wires it. The owner's steps for desktop Chrome on port 5192 and a table of what to look for are in `check/README.md`.
- **Proven.** Private-capture: **486 passed** (431 before, 55 new in `tests/check-transactions.test.ts`), typecheck clean; the ContentBu K9 scan (2 passed) and the test that runs the module copied alone (1 passed). Not proven: anything about the real model. The owner's run is the evidence, and nothing in the plan depends on its outcome until task 3.2.
- **Files changed.** Tracked: `.kiro/specs/business-data/requirements.md`, `design.md`, `tasks.md`, `.kiro/steering/product.md`, `apps/contentbu/private-capture/check/check.ts`, `check/index.html`, `check/README.md`, `docs/kiro-log.md`. New: `apps/contentbu/private-capture/check/transactions.ts`, `apps/contentbu/private-capture/tests/check-transactions.test.ts`. Git-ignored helpers in `.local/business-data/` (`splice.py` and the text blocks it spliced into the spec).
### business-data: six lessons from the owner added to the spec, and the check reworked (before task 1)
Date: 2026-11-22 (evening). Spec `business-data`, branch `business-data`. Nothing committed or pushed, no branch change, no cloud command, no `.env` file opened, no server started. Items 1 to 5 came from the owner's experience with real bank books; no code or data came with them and none was copied from anywhere (every list, pattern and example is written for this product from the described shapes).
- **Spec changes (requirements, design, tasks).** (1) **Business_Line**: the owner's one line "What does your business do and buy?", at most 200 characters, device only, through the code layer, given to the device model as its own untrusted block with its own marker; with no line the prompt says the model does not know the business (Requirements 6.3, 6.9, 6.10; the module still names no industry). (2) **Confidence**: the object schema now has four keys (`verdict`, `reason`, `category`, `confidence`); `low` is `unsure`; the enum fallback has no confidence. (3) **ACH and similar formats**: the key comes from the company-name field, never the format words; five invented companies must give five keys (Requirement 5.6, design step 0, task 2.2). (4) **Never merge** merchants that share no word: the key is a pure function of one description, no similarity, with properties (5.7). (5) **Judge by what the merchant mainly sells, for this business**, in the prompt; **Universal_Rules** (rent, utilities, insurance, bank fees, payroll services, tax agencies) are `business` for any business and run **before** the model. This changed the Decision_Order to five steps (owner rule, universal rules, model with low confidence as `unsure`, other basic rules, `unsure`); I updated it in every section (requirements, diagram, queue, tests) so it is one order, the lesson of reviewer error 4. (6) **Cloud summary** (Requirement 18, design "The cloud summary", task 6A, property B11): "Summarize my business column" sends only the Cloud_Column rows (cleaned description, date, signed share in cents, category, at most 400) through one pure function to Gemini with `cloudOnlyModel`, App Check first, the existing region parameter, its own consent key off by default; strict structured answer of three to five sentences; labelled "Answered in the cloud", while the device says "Answered on this device". Fakes only in tests. This is the first cloud factory of the spec, so the guard test that pins `models.ts` exports changes on purpose in 6A.1.
- **Two additions of mine, easy to drop.** A number check on the summary's sentences (Requirement 18.6, the first thing cut from 6A) and a rule that changing the business line offers to re-check only the labels the model gave (6.10).
- **Estimates.** The lessons add about 6 h to the core and 6A is ~4 h. From Mon 23 to Fri 27 there are ~27.5 productive hours. The core without task 6 (1, 2, 3, 4, 5, 6A) is ~27.5 h: it fits with no slack, only if nothing slips. **Task 6 (the percentage) is cut from the week** and is the first cut; then 4.6, the side-by-side layout, the number check of 6A, and last 6A itself. Task 8 moves after the core, with tasks 7, 9 and 11 (~22.5 h after the freeze at this pace). The owner decides on Thu 26 whether the polish window goes to task 8. The never-cut list now includes the no-merge rule and B11 (where 6A is built).
- **Task 3.1 reworked.** The 20 cases are now 8 line-dependent ones (four merchants, each under two invented business lines: a home repair business and a dental office; one is Spanish) and 12 independent ones (insurance, rent, utilities in Spanish, payroll tax, three personal, a phone bill, fuel, a Spanish phone bill, and the two person-to-person payments). Each button (H1 object, H2 enum) now runs the 20 cases **twice**, with the line and without it (40 calls). The results compare the two conditions: answers as a good model would give, the eight line-dependent cases, low-confidence answers, `business` answers nobody would accept (the risk that matters), the four values reached, latency and the network watch. The watch also looks for the two business lines. Results still hold no description, business line or reason.
- **Proven.** Private-capture **502 passed** (486 before, 16 net new: the file went from 55 to 71 tests), typecheck clean; ContentBu K9 scan and the copied-alone test pass (3). Not proven: anything about the real model; the owner's run is the evidence.
- **Files changed.** `.kiro/specs/business-data/requirements.md`, `design.md`, `tasks.md`; `apps/contentbu/private-capture/check/transactions.ts`, `check/check.ts`, `check/index.html`, `check/README.md`, `tests/check-transactions.test.ts`; `docs/kiro-log.md`. Git-ignored helpers in `.local/business-data/`.
### business-data: real-model run 1 recorded, tuned prompt (H3, H4), tasks 1 and 2
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no branch change, no cloud command, no `.env` file opened. The only process I started was a Vite server on 5192 for the screenshots (terminal 470); I stopped it. 8001, 5174, 5175, 5191 and 8101 were not touched.
- **Run 1 recorded** in `check/README.md` (Chrome 157, Linux; ids and counts only). Zero requests during on-device runs. Enum about 4 s per call, object about 11 s (two object calls at the 20 s limit). With the line the model leans to `business`: groceries (`c14`), the hardware store under the dental line (`c02`, `c04`), phone and fuel bills (object), both person-to-person rows; confidence 16 high, 2 medium, 0 low, so it did not separate right from wrong. Without the line: object all `unsure`, enum 13 unsure, 6 personal, 1 mixed, 0 business.
- **Spec updated from it.** Person-to-person rows are `unsure` by code and never reach the model; the four universal rows never reach it either (Decision_Order step 2 is now "code decides"); confidence is not a safety signal and is kept only in a variant that needs it; time-out 30 s and the first call may be slow; four Model_Variants (`object`, `enum`, `tunedEnum`, `tunedObject`) are kept by task 3 until the next measurement chooses (Requirement 6.11, design table).
- **Run 2 built: H3 and H4** in `check/`. Tuned prompt (generic rules, no industry word) added to the first prompt; H3 is the enum, H4 is `{verdict, reason}` with a reason of at most 60 characters, no category, no confidence. With the line only, on the 14 cases the model still sees; the report gives matches, `business` answers that were not acceptable (the number that matters), latency (median, median without the first call, p90, max). Tests with fakes: 87 in `tests/check-transactions.test.ts`. **The owner's run of H3 and H4 is pending.**
- **Task 1 done** (`src/transactions/`: `types`, `money`, `csv/parse`, `csv/dates`, `csv/mapping`, `intake`, `example`; `page/transactions.ts`, `strings.tx.en.ts`, `transactions.html`). Integer cents only (a scan test bans float parsing in `money.ts`); parser state machine with the 2 MB and 10,000-row limits; mapping guessed from EN/ES headers, saved under a header signature, holding no row content; row errors name the row number and kind only (first 20). The screen is reachable in development at `/page/transactions.html`; it is not part of the production build yet (decided with task 4.2). Playwright on 5192 at 390 x 844: choose, mapping and ready states looked right; screenshots in `.local/screenshots-business-data/`. Only a favicon 404 in the console.
- **Task 2 done.** `codeLayer` (nine or more digits, emails, phone shapes, account labels; idempotent and total on any string, checked by fast-check), `thirdParty`, `merchantKey` (city and state tail only behind a comma or a store number with a fixed state list; ACH shapes from the company-name field; no similarity code), `rowKey` and `rows.ts`. Shared test data written by a script in `.local/business-data/make_shared.py` and independent of the code: 60 invented code-layer examples to remove and 20 to keep, listed as invented; 12 Row_Key vectors hashed with Python's hashlib. **Two choices to review.** (1) The Row_Key uses a plain-code SHA-256 in `rowKey.ts`, not `crypto.subtle`, so it is synchronous and testable; it matches Node's and Python's. (2) The code layer is blunt about dates: `05 2026-11-05` joins into ten digits and is removed (a bank description that puts two numbers side by side loses them); I kept it because losing a number costs nothing and a kept one costs the promise.
- **Proven.** Private-capture **847 passed** (502 before; 345 new), typecheck clean; ContentBu K9, copied-alone and deploy-config tests **78 passed**. Not proven: the real model's behaviour under the tuned prompt.
- **Files changed.** Spec: `requirements.md`, `design.md`, `tasks.md`. Module: `check/transactions.ts`, `check/check.ts`, `check/index.html`, `check/README.md`, `page/styles.css`, `tests/check-transactions.test.ts`. New: `src/transactions/*` (14 files), `page/transactions.ts`, `page/transactions.html`, `page/transactions-main.ts`, `page/strings.tx.en.ts`, `tests/tx-money.test.ts`, `tx-csv.test.ts`, `tx-code-layer.test.ts`, `tx-keys.test.ts`, `tx-intake.test.ts`, `tests/shared/code-layer-examples.json`, `tests/shared/row-key-vectors.json`. Also `docs/kiro-log.md`. Git-ignored: `.local/business-data/`, `.local/screenshots-business-data/`.
### business-data: run 2 recorded, tuned enum chosen, H5 added, tasks 3 and 4 (stopped at task 5)
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no branch change, no cloud command, no `.env` file opened.
- **Run 2 (owner, Chrome 157), ids and counts only.** H3 tuned enum: 7 of 14 matches, 3 unacceptable `business` (`c02`, `c04`, `c08`: the hardware stores and the paint store under the dental office line), 0 failed, median 4.6 s. H4 tuned object: 7 of 14, 4 unacceptable (`c02`, `c04`, `c08`, `c16`), median 7.7 s. No request carried any text. In H3 groceries, streaming, health, phone and fuel never came out `business`. Recorded in `check/README.md`.
- **Decision.** The device variant is the tuned enum. The spec (glossary `Device_Variant`, Requirement 6.4 and 6.11, design "Prompt, schema and parse", tasks 3.1c to 3.4) now has one variant; the router has no other; the check page keeps H1 to H4 for the record. The Reason shown on screen is made by code (`owner-rule`, `owner-move`, `person-to-person`, `rule:<name>`, `model` = "suggested by the model on this device", `none`); the model gives no sentence, no confidence and no category (a sent row's category is `other`).
- **H5** in the check: the H3 prompt plus one generic rule (a store that mainly sells the supplies of a different trade than the one in the owner's line is `mixed` for this business, never `business`). Same 14 cases, line only; acceptable answers unchanged (a test pins all 14). The product has the rule behind a setting, off: `localStorage` key `pc.tx.storeRule` = `on`. **The owner's H5 run is pending.**
- **Task 3 built.** `src/transactions/prompt.ts` (instruction pinned equal to the check's H3 and H5 prompts; two marker blocks), `businessLine.ts` (device only, code layer, 200 characters), `verdict.ts` (one of four words), `basicRules.ts` (universal and other rules, each with a name), `router.ts` (the Decision_Order; person-to-person and universal rows never reach the model, proved with a fake that fails if called; failures decide nothing; 30 s time-out on the port's clock; Cancel), `src/firebase/transactionDevice.ts` (device-only, refuses an answer not `on_device`), `TransactionModelPort` in `ports.ts`. Properties B3, B7 and B8a; B8a extends the H8 pattern (no request, no App Check or Remote Config loaded, only `ONLY_ON_DEVICE`).
- **Task 4 built.** `columns.ts`, `rules.ts`, `payload.ts` (`buildOutbound`: five fixed fields, poisoned-field test; batches), the screen in `page/transactions.ts` (business line, model state and download, check with progress and Cancel, mode line with "Answered on this device", counts, the unsure helper, two labelled lists as tabs at 390 px and side by side from 900 px, moves with "Only this row", the rules list, delete one or all with the line, 300 rows then "Show more"), `strings.tx.en.ts` and `strings.tx.es.ts` with a language switch (`pc.lang`) and a parity test. Properties B1, B2, B3, B4 and B6 at 100 to 150 runs. A mixed merchant cannot go to the cloud until task 6 adds the percentage; the screen says so and it stays.
- **Playwright.** I started Vite on 5192 for the basic-mode screenshots (terminal 472). It did not start: **5192 was already in use by a process I did not start** (probably the owner's H5 server), so my first screenshots were taken from that server in development mode, which is basic mode; I did not touch that process. For the fakes I used **5196** (terminal 473), and stopped it. Checked: basic mode at 390 x 844 (English), Spanish at 1280 x 800 side by side, and the fake model path ("Checked by the model on this computer", 6 stay, 5 go). Screenshots in `.local/screenshots-business-data/`.
- **Proven.** Private-capture **982 passed** (847 before), typecheck clean; ContentBu K9, copied-alone and deploy-config tests pass (78; the copied-alone test failed once in the combined run and passed alone, the known timing under load). Not proven: the real model on the screen; that is the checkpoint.
- **Files changed.** Spec: `requirements.md`, `design.md`, `tasks.md`. Module: `check/transactions.ts`, `check/check.ts`, `check/index.html`, `check/README.md`, `README.md`, `src/ports.ts`, `src/transactions/codeLayer.ts`, `page/transactions.ts`, `page/transactions-main.ts`, `page/strings.tx.en.ts`, `page/styles.css`, `tests/fakes/index.ts`, `tests/check-transactions.test.ts`, `tests/tx-prompt.test.ts`. New: `src/transactions/{prompt,businessLine,verdict,basicRules,router,columns,rules,payload}.ts`, `src/firebase/transactionDevice.ts`, `page/strings.tx.es.ts`, `page/txFakes.ts`, `tests/tx-router.test.ts`, `tests/tx-device.property.test.ts`, `tests/tx-columns.test.ts`, `tests/tx-screen.test.ts`. Git-ignored: `.local/business-data/sample-bank.csv` (invented), screenshots.
### business-data: code-layer leak with touching items (review finding)
Date: 2026-11-22. No commit, no cloud command, no server started.
- **Finding.** fast-check (seed -1400498837, path "273:7:6:15") gave "acct 55555acct 55555"; one call of `clean()` returned "[removed] acct 55555": an account number reached the output. Cause: the patterns used `\b`, which does not hold between a digit and a letter, so an item glued to the previous one was skipped, and it only became visible after the first replacement added spaces.
- **Fix (`src/transactions/codeLayer.ts`).** (1) The account label and the phone shapes use lookarounds instead of `\b` (a label may touch digits on either side; only a letter makes it part of another word, so "ACCOUNTANT" stays). (2) The email pattern allows an empty part before `@`, so a glued second address leaves no `@`. (3) Digit groups join across up to three separators, now including parentheses and plus signs ("(555) 555-01421234", "55555..1234"). (4) Whitespace is collapsed before the passes, not after, because collapsing after could join two groups into a new run of nine. (5) The steps repeat until a pass changes nothing; each changing pass removes at least one digit or `@` and adds none, so it ends, with a hard bound as well. Each item is counted once, in the pass that removes it.
- **Behaviour change to review.** A card followed by " +1 555..." is now one run and one marker instead of two (shared example updated, written by `.local/business-data/make_shared.py`). A ten-digit phone glued to four more digits counts as a card (13 to 19 digits), as the length rule says.
- **Tests.** Fixed cases: the counterexample, two glued emails (twice), a card glued to an account label (both ways), a phone glued to digits (both ways), label glued to digits, a chain of 40 glued tokens. The pieces property now also checks, from Requirement 4.3 rather than the code, that one call leaves no account token, no run of nine digits and no `@` address. Run once with `TX_CODE_LAYER_RUNS=2000` (three times, all passed; the default stays 300 and 400). Full private-capture suite three times in a row: **993, 993, 993 passed**; typecheck clean.
- **Pending.** The base's Python copy of this rule (task 8.1, `agentbu/privacy.py`) must use the same fixed point and patterns; the drift test on the shared examples will hold it to that.
### business-data: run 3 (H5) recorded, the store rule is the default
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no cloud command, no `.env` file opened, no server started.
- **Run 3 (owner, Chrome 157), ids and counts only.** H5 (tuned enum plus the store rule): 7 of 14 matches, 1 unacceptable `business` (`c02`), `c04` and `c08` now `mixed`, `c01`, `c03` and `c07` still `business`, all four verdicts reached, 0 failed, median 5.6 s. No request carried any text. Recorded in `check/README.md`.
- **Decision.** The store rule is on by default: the product's device prompt is H5's. I removed the `pc.tx.storeRule` switch in `page/transactions-main.ts`, the `PromptOptions` argument of `instruction()` and of `createFirebaseTransactionDevice`. `tests/tx-prompt.test.ts` now pins `instruction()` equal to the check's `TX_INSTRUCTION_TUNED_ENUM_STORE` (and different from H3's); `tests/tx-device.property.test.ts` checks the rule is in the device prompt. Spec updated (requirements glossary and 6.4, design prompt section and decision 20, tasks 3.1c, 3.1d and 3.2).
- **Proven.** Private-capture typecheck clean, **993 passed** (36 files). Not proven: the real model on the two-column screen; that is the checkpoint (task 5).
- **Files changed.** `src/transactions/prompt.ts`, `src/firebase/transactionDevice.ts`, `page/transactions-main.ts`, `tests/tx-prompt.test.ts`, `tests/tx-device.property.test.ts`, `check/transactions.ts` (comment), `check/README.md`, spec `requirements.md`, `design.md`, `tasks.md`, `docs/kiro-log.md`. Git-ignored: `.local/business-data/checkpoint-bank.csv` (invented).
### business-data: checkpoint (task 5) run with the real model, and the asymmetric safety rule
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no cloud command, no `.env` file opened, no server started. Merchant names below are from the invented file `.local/business-data/checkpoint-bank.csv` only.
- **Checkpoint results (owner, Chrome, `checkpoint-bank.csv`, run twice: the home repair line and the dental line).** Worked: the universal rules (rent, PG&E, insurance, bank fee, payroll, IRS) with no model call; the planted card shows "1 number removed" and appears nowhere; person-to-person rows show the generic text and no name; the owner's rules ("your rule") are applied; changing the line moved the trade stores and the dental supplier as intended; the Spanish screen; mixed rows stay with their note; the unsure list with three buttons.
- **Failed.** With real bank text (no "GROCERY" word) the device model labelled SAFEWAY, TARGET and COSTCO `business` under both lines; MYSTERY MERCHANT and AUTO PARTS DEPOT `business` under the home repair line; HOME DEPOT and FERGUSON `business` under the dental line. Without the owner's review a supermarket would have gone to the cloud.
- **Decision (the owner's): an asymmetric safety rule.** (1) Only a rule can put a row in "Goes to the cloud" without the owner: a universal rule or the owner's own rule. (2) A model `business` never sends by itself: the merchant goes to the review list, renamed "To confirm" / "Por confirmar", listed first, with Business pre-selected and "Suggested by the model on this device"; one click confirms and becomes the owner's rule; its rows stay in "Stays on this device" until then. (3) `personal`, `mixed` and `unsure` from the model behave as before. (4) Property B12. (5) The counts line says how many merchants are to confirm.
- **Built.** `router.ts`: a model `business` becomes `{label: "unsure", suggested: true}`; `stats.toConfirm`. `columns.ts`: `columnOf` keeps a suggested row, or any row whose source is the device model, in Stays whatever its label says (defence in depth); `counts().toConfirm` (merchants); `unsureMerchants` lists suggested merchants first; `move` and `decideMerchant` drop the suggestion. `page/transactions.ts`: the "To confirm" list with Business pre-selected (`aria-pressed`, `tx-preselected`) and the reason text; the row label "To confirm"; the counts line "8 stay on this device. 1 go to the cloud. 1 merchant to confirm." (Spanish: "... 1 comercio por confirmar."). English and Spanish strings; CSS for the suggested items.
- **One consequence to review.** The same rule applies to an "other" basic rule that says `business` (the invoice rule and the card-payout rule): that `business` is a suggestion too, because the decision says only a universal rule or the owner's rule may send on their own. It is a one-line change in `router.ts` to restore them if you disagree.
- **Property B12** (`tests/tx-router.test.ts`, 200 runs): for any rows, owner rules, model answers (every verdict, free text, a throw), Device_State and Business_Line, no row reaches `buildOutbound` unless an owner rule says `business` (or `mixed` with a percentage) or no owner rule exists and a universal rule matches. Oracle written from that sentence with `matchUniversal`, not from `columnOf`. Shown to fail (4 tests, including B12) when the router is changed to send a model `business`; the router was restored.
- **Tests updated.** Router (suggestion, confirmation, stats, the old "a model `business` decides" cases), columns (`columnOf` by source and suggestion, counts with `toConfirm`), screen (To confirm order, pre-selection, one-click confirm, counts line, the 8/1/1 counts, Spanish). Spec: requirements (glossary Suggestion and Cloud_Column, Requirement 8.1a, 8.1b and 8.4, Decision_Order), design (Decision_Order steps 3 and 4, B12, decision 21, screen), tasks (4.8, the checkpoint instructions 2, 2b and 2c).
- **Proven.** Private-capture typecheck clean; **1000 tests** (993 before, 7 net new), 999 passed on the first full run. The one that failed, `tx-keys.test.ts` "Property B4 (pure part)", passed in 8 reruns of its file. I did not change `thirdParty.ts` or that test. Probable cause, not confirmed: the test checks that the JSON of a row does not match `\b<name>\b`, and a random 3 to 10 letter name can equal a JSON key of the row (for example `date`, `cents`, `email`, `card`, `total`, `phone`). Left as is. A second full run failed once in `tests/tx-csv.test.ts` ("parse(serialize(rows)) = rows", a generated-input property in code I did not touch; I did not capture its counterexample); the third full run passed **1000 of 1000**. Both are random-input properties that fail on rare seeds, and both should be looked at before the freeze. Not proven: the real model on the new list; that is the second checkpoint run.
- **Files changed.** `src/transactions/router.ts`, `columns.ts`, `page/transactions.ts`, `page/strings.tx.en.ts`, `page/strings.tx.es.ts`, `page/styles.css`, `tests/tx-router.test.ts`, `tests/tx-columns.test.ts`, `tests/tx-screen.test.ts`, spec `requirements.md`, `design.md`, `tasks.md`, `docs/kiro-log.md`. Git-ignored helper scripts in `apps/contentbu/private-capture/.local/`.
### business-data: strict variant chosen, Confirm suggestions, Health_Rule, two rare-seed failures fixed
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed (the strict variant was already merged by the owner), no cloud command, no `.env` file opened, no server started. Merchant names are from the invented `checkpoint-bank.csv` only.
- **Comparison recorded.** The owner ran the flexible and the strict variants on the same file and chose **strict**. Strict sent only rules: 9 rows under both lines; 10 merchants (home repair line) or 5 (dental line) went to "To confirm"; no consumer store was sent. Flexible had sent Safeway, Target, Costco and Mystery Merchant without the owner. The model changed its answer between runs (Target, Mystery Merchant), which is why a suggestion must not send. (design decision 22, task 4.9)
- **1. Confirm suggestions** (`columns.confirmSuggestions`, button `#tx-confirm-suggestions`, "Confirm suggestions" / "Confirmar las sugerencias", with the line "Look at the list first. You can change any merchant before confirming." and its Spanish form). One owner action: saves an owner rule `business` for every merchant the **model** suggested and the owner has not changed; moves the rows still marked suggested; they read "you" and "Your rule for this merchant." Personal or Mixed choices, merchants with a rule and rows moved alone are kept. **Choice to review:** suggestions from an "other" rule (invoice, card payout) are not included, because the button is for what the model suggested; they are still confirmed one by one. A real `<button>` (focus, Enter, Space), described by the hint, shown only when there is something to confirm. Tests: columns (rules, rows, kept choices, nothing to confirm), screen (button and line in both languages, one click, Personal and Mixed kept, after a single click, keyboard, Spanish status and counts), **property B13** (300 runs): rows reach the payload only through a universal rule, an owner rule from a click, a move or Confirm, or an owner percentage, and Confirm creates rules for exactly the eligible merchants. Shown to fail when Confirm also takes rule-made suggestions.
- **2. Health_Rule** (`basicRules.matchHealth`, router step 2, before the model and before the universal rules): copay, co-pay, clinic, hospital, pharmacy, doctor, medical, urgent care, physician, dentist, and copago, clínica, farmacia, médico/a, consulta, dentista are `personal` for any business, never asked to the model, unless the owner has a rule for the merchant. **Decisions documented in the code and the spec:** (a) money out only (a copay received by a health business is not the owner's personal spending); (b) a name that also says supply, wholesale, equipment, distributor, vendor, inventory, or mayorista, suministros, insumos, equipo, distribuidora, proveedor, materiales is a supplier and is not a health row (it goes to the model and a `business` there is a suggestion); (c) when a description matches both health and a universal rule ("MEDICAL PLAN INSURANCE PREMIUM"), health wins and the row stays on the device. The old "health" entry was removed from the other rules. Tests: matches in both languages, non-matches (money in, supplier names, look-alikes such as "CONSULTING" and "HOSPITALITY"), the model never called in any state, the owner's rule still wins, **property B14** (150 runs): no health row reaches the payload without an owner rule. Shown to fail when the rule is removed from the router (4 tests failed, including B12 and B14).
- **3. The two rare-seed failures, found.** Each property run with `numRuns` 5000 on seeds 1 to 6. `tx-csv` round trip: counterexample `[[["",""]], "\t"]` (seeds 1, 5, 6). `parseCsv` trims the text first, and a file of only a tab has no visible character, so it answers "empty" by design; **the cause was the generator**, which made tables of blank cells with a tab delimiter. It now needs one cell with content, and fixed tests record that a file of only blank cells is "empty" with a tab and a table with a comma. `tx-keys` B4: counterexamples with name `AYm` (seed 3), `meN` (seed 4), `USt` (seed 5), plus the same flaw for `card`, `date`, `out`: **the cause was the oracle**, which looked for the generated name inside the row's JSON; the name was found inside the generic text ("ust" in "customer", "aym" and "men" in "payment") and in the row's own field names. The oracle is now exact: the row equals the row of another name and memo, except its Row_Key, so nothing of the name or memo is in it; the found names are fixed tests. No change in the parser or in the Third_Party_Rule. After the fix both properties passed 5000 runs on 12 seeds. The temporary hunt file was deleted.
- **4. Invoice and card-payout rules** stay suggestions (they go to "To confirm"); a test names them. Only universal rules and the owner's rules send.
- **Proven.** Typecheck clean. Whole private-capture suite three times in a row: **1020, 1020, 1020 passed** (36 files). Not proven: the real model on the new button and the health rule (the owner's two-minute check).
- **Files changed.** `src/transactions/basicRules.ts`, `router.ts`, `columns.ts`, `page/transactions.ts`, `page/strings.tx.en.ts`, `page/strings.tx.es.ts`, `tests/tx-router.test.ts`, `tests/tx-columns.test.ts`, `tests/tx-screen.test.ts`, `tests/tx-keys.test.ts`, `tests/tx-csv.test.ts`, spec `requirements.md`, `design.md`, `tasks.md`, `docs/kiro-log.md`.
### business-data: task 5 (checkpoint) passed, and the unlabeled ACH key
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no cloud command, no `.env` file opened, no server started. Merchant names are from the invented `checkpoint-bank.csv` only.
- **Checkpoint run (owner, strict variant with Confirm suggestions and the Health_Rule, home repair line).** Before: 9 rows in "Goes to the cloud" (rules only) and 10 merchants to confirm. The owner set Safeway and Target to Personal and Costco to Mixed, then pressed "Confirm suggestions": **16 rows to the cloud, 0 to confirm, the owner's three choices kept, 13 rules listed.** `KAISER PERMANENTE COPAY` is "Personal · Rule: health care" under both lines. **Task 5 is marked passed** in `tasks.md`.
- **Finding, fixed.** The row `ACH DEBIT BRIGHTLINE SUPPLY CO PPD ID 1234` had the merchant key `ach debit brightline supply co ppd id` (the unlabeled form has no `ORIG CO NAME:`). `merchantKey.ts` now drops, from that one description only, a leading `ACH DEBIT / ACH CREDIT / ACH PMT / PAYMENT / DEPOSIT / WITHDRAWAL / TRANSFER` and a trailing `PPD ID / CCD ID / WEB ID / CTX ID / TEL ID` with what follows (a long number is already `[removed]`). Key: `brightline supply co|out`. Nothing is compared with another description, so no merge by similarity. Tests (invented): five companies in this form (BRIGHTLINE SUPPLY CO, NORTHWIND PRINTING LLC, CEDAR RIDGE LANDSCAPING, HARBOR LIGHT BAKERY, SUNSET TILE AND STONE) give five keys equal to the company name; the same company with another ID, transfer word or class is one key; a longer, shorter or similar name is its own key (four names, four keys); names with `web`, `mach`, `ach` or `id` inside an ordinary description are left alone; the existing `ORIG CO NAME` tests are unchanged and pass. Requirement 5.6 says it.
- **Proven.** Whole private-capture suite: 1025 passed (36 files).
### business-data: task 6 (mixed bills, the percentage) and task 6A (cloud summary of the business column), stopped before the real run
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no cloud command, no `.env` file opened, no server started, and **no live call of any kind** (every test uses fakes: a fake cloud model, a fake region parameter, a mocked SDK, a spy network).
- **Task 6, mixed bills.** `columns.setPercent` and `validPercent` (a whole number from 1 to 99; 0 and 100 are refused), the dialog on the screen (a labelled number input, "Save for all rows of this merchant" and "Save for this row only", Cancel, a message when the value is invalid, Enter and Escape), the row shows the percentage and the share, a "Mixed bills" list with the percentage, the rows and the total that counts per merchant, choosing Mixed in "To confirm" opens the dialog. A percentage set once is a rule `mixed` with the percentage (every row of the merchant, later uploads, no model call); "Only this row" saves no rule. **Rounding, documented:** half away from zero on `|cents| * percent / 100` in integers. **Bug found and fixed:** `shareCents(-1, 49)` returned `-0`; a share that rounds to zero is now `0`. Only the share is sent: the payload has five fields and none holds the percentage or the original amount. **Property B5** (500 and 150 runs): integer, the sign of the original, never above it, monotone in the percent, equal to the documented formula, equal to the sent amount, the percentage and the original amount in no sent field, 0 and 100 refused. The model's `mixed` with an extra key or text is a failure (tested). 13 tests in `tx-mixed.test.ts`, 8 on the screen.
- **Task 6A, the cloud summary.** `summaryPayload.ts` (one pure function, four fields per row, the 400 most recent, the count left out; the text of one line per row with the totals computed by code), `summary.ts` (the consent `pc.tx.cloudSummary`, off until accepted, its own key and separate from `pc.cloud`; the fixed literal instruction in the screen's language; two marker lines; the strict parse of `{sentences}` with 3 to 5 sentences of at most 300 characters; the number check against the numbers the owner can see; one call per click; 60 s time-out; Cancel), `firebase/cloudSummary.ts` (the only caller of `cloudOnlyModel`; App Check first through `getCloudFirebase`; refuses an answer that did not come from the cloud), `cloudOnlyModel` in `models.ts` (mode `ONLY_IN_CLOUD`, no device parameters, a JSON answer with one key). On the screen: the button "Summarize my business column" under the columns, the consent panel (what, to whom, terms, region, how to change), a checkbox to change the choice, Cancel, the sentences as text labelled "Answered in the cloud" with the totals and the left-out line, a plain message for every failure ("The summary did not match your numbers. Try again."), English and Spanish; the sentences are not stored and go away when a row changes. **Order of the gates:** the consent is asked before anything is requested (not even Remote Config); the region before the call; App Check before the AI service. **Choices to review:** (1) the number check also accepts the amounts and totals written as the screen writes them (`1,234.56`), not only the cents of the text, because a sentence in dollars is what the owner expects; a sentence with any other number (an estimate, a percentage, a count that is not in the text) shows nothing; (2) the text includes row counts, first and last dates and the three totals so that the sentences can use them honestly.
- **Properties and guards.** **B11** (120 runs; rows, labels, rules, percentages, planted card, email, phone and account numbers, person-to-person names, a business line, and sequences of owner actions including Confirm suggestions): the payload equals the business rows by an oracle written from the column rule, four fields only, no Stays row, no raw text, no Code_Layer_Item, no name, no label, Reason, key, percentage, rule, line or token; the fake cloud is called only with the owner's yes, a region that allows it and at least one business row, and Remote Config is loaded only after a yes. Shown to fail (16 and 2 tests) when the payload takes every row and when the consent question is skipped. B1 to B4 are checked through the payload inside B11. `tests/guards.test.ts` changed on purpose: the exports of `models.ts` now include `cloudOnlyModel`, its only caller is `cloudSummary.ts`, `ONLY_IN_CLOUD` appears only in `models.ts`, and the classification files, `transactionDevice.ts` and the other `src/transactions` files never mention it, `hybridModel`, `getCloudFirebase` or the SDK.
- **Proven.** Typecheck clean; whole private-capture suite three times in a row: **1084, 1084, 1084 passed** (39 files); the module-scanning backend tests (K9, copied alone, deploy config): 78 passed. Not proven: the real cloud call. Task 6A.4 is the owner's one real run.
- **Files changed.** New: `src/transactions/summaryPayload.ts`, `summary.ts`, `src/firebase/cloudSummary.ts`, `tests/tx-summary.test.ts`, `tx-mixed.test.ts`, `cloud-summary-port.test.ts`. Changed: `src/firebase/models.ts`, `src/ports.ts`, `src/transactions/columns.ts`, `money.ts`, `page/transactions.ts`, `transactions-main.ts`, `txFakes.ts`, `strings.tx.en.ts`, `strings.tx.es.ts`, `tests/guards.test.ts`, `tests/fakes/index.ts`, `tests/tx-screen.test.ts`, `README.md`, spec `requirements.md`, `design.md`, `tasks.md`, `docs/kiro-log.md`.
### business-data: task 6A.4, the first real cloud run, and two fixes
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no cloud command, no `.env` file opened, no server started, no live call (fakes only).
- **The owner's real run.** Network: Remote Config, App Check, **one** `generateContent` to `gemini-3.5-flash-lite`, **750 prompt tokens and 130 output tokens**. The payload held only the 16 rows of "Goes to the cloud": no personal row, no person's name, the planted card removed. **Privacy is right.**
- **Problem 1, a false refusal.** The answer was honest (every number came from the payload) but wrote a date in words, "7 de marzo de 2026", and the check refused "7" because the payload wrote 2026-03-07. **Fix, in the summary's own check** (`sentencesMatchNumbers` in `summary.ts`; `honesty.ts` is not touched and a test pins that it still refuses a date in words): the allowed numbers are those of the text, the amounts as the screen writes them, the counts already in the payload, and now each payload date's year, day and month with and without a leading zero (`allowedNumbers` in `summaryPayload.ts`). Tests: dates in words in English and Spanish pass ("On 7 March 2026", "March 7, 2026", "El 7 de marzo de 2026", "El 07/03/2026"); a number not in the payload is still refused (another day, a 17, another year, a changed cent, a count, a percentage, a rounded amount, an amount in cents). **Known limit:** words are not checked, so "7 April 2026" passes where the date is 2026-03-07; only numbers are.
- **Problem 2, a poor summary** ("50000 centavos"). (a) The text now writes every amount and the totals as dollars and cents with a sign and two decimals (`-212.35`, `500.00`, via `formatCents`); cents stay the unit everywhere in the code and `SummaryRow.cents` is still an integer. No word "cents" is left in the text or the instruction (tested). (b) **The category column is dropped** from the payload, rather than filled: the device answer is one word, so no row has a category that a rule decided, and `other` on every row is noise; it would come back only if code fills it from a rule. The base's send still carries `other`. (c) **Added by code, from the payload rows alone:** the largest expenses (five, by row) and the descriptions that appear on more than one row (exact equality of the cleaned text, case and spacing ignored, no similarity) with their count and total, so a sentence about a repeat or a largest expense uses numbers that are in the text. (d) **New instruction:** three to five plain sentences about the pattern (the largest expenses by row, how income compares with expenses, what repeats); amounts written exactly as in the rows with a dollar sign; the row count and the totals never the only content; no advice, no outside facts, no comparison, no guess about why; a date in words is allowed. Tests check each phrase.
- **Tests (fakes only).** `tx-summary.test.ts` rewritten where the format changed (three fields, dollars in the text, the new sections, the check and the dates), the screen test looks for `-1800.00` in the request. **B11** now checks three fields. Typecheck clean; whole private-capture suite three times in a row: **1090, 1090, 1090 passed**; the 78 backend scan tests pass.
- **Spec.** Requirement 18.2, 18.5 and 18.6, design decision 29 and B11, tasks 6A.5 (done) and 6A.4 (to run again).
- **Files changed.** `src/transactions/summaryPayload.ts`, `summary.ts`, `tests/tx-summary.test.ts`, `tests/tx-screen.test.ts`, spec `requirements.md`, `design.md`, `tasks.md`, `docs/kiro-log.md`.
### business-data: task 6A.4 passed; every row can be Business, Personal or Mixed; one amount format
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no cloud command, no `.env` file opened, no server started, no live call (fakes only).
- **Task 6A.4 passed (the owner's second real run).** Three honest Spanish sentences about the largest expenses ($1800.00 rent, $750.00 IRS, $640.00 lumber yard), income against expenses, and what repeats; the number check passed; labelled "Answered in the cloud"; the totals line below; the personal rows unused. Marked in `tasks.md`.
- **Finding 1, fixed.** A row the model called Personal (VERIZON WIRELESS PAYMENT) offered only "Move to Goes to the cloud" and "Only this row". Now **every row in either column** has three buttons, Business, Personal and Mixed, for its merchant (`rowItem`, `decideRow` in `page/transactions.ts`): a rule through `decideMerchant`; Mixed opens the percentage dialog and the rows stay on the device until a percentage is saved (on a row that is already mixed it reopens the dialog with its percentage and changes nothing until saved). Real `<button>`s with names like "Business: verizon wireless payment" (the same strings as the To confirm list) and `aria-pressed` on the current label; English and Spanish. "Only this row" still moves one row, and every row now also has "Set the percentage of only this row" (no rule saved), which works on a Personal merchant's row too. Tests (6 on the screen): the buttons and their names in both columns, the pressed state, Mixed opens the dialog and 60 saves a rule and the shares (-72.00 and -20.00), Business and Personal as rules, Mixed on a mixed row, one row only with no rule, Spanish.
- **Finding 2, fixed.** The text sent to the cloud writes amounts exactly as the screen does (`formatMoney`: a sign, a thousands separator and two decimals, `-1,800.00`) instead of the unseparated `-1800.00`; the totals, the largest expenses, the repeats and the rows too. The check accepts that form, and also the same value without the separator (`1800.00` is the same number); any other value is refused (`1,800.01`, `1,800`, `180.00`, `1.800,00`). Tests: the format of every amount and total, big and small values (`1,234,567.89`, `-0.05`), accepted and refused forms. The instruction's example now reads `-1,212.35`.
- **End to end with the percentage (test).** Verizon set to Mixed at 60% on the screen, then Summarize with the fake cloud: the request holds `-72.00` and `-20.00` (60% of 120.00 and of 33.33, rounded half away from zero) and `expense total: -1,892.00`; it does not hold 48.00, 13.33, 120.00, 33.33, the percentage, the word "percent", "cents" or the Netflix row.
- **Proven.** Typecheck clean; whole private-capture suite three times in a row: **1099, 1099, 1099 passed**. One earlier full run, made while I was editing, failed once in `h6.property.test.ts` and `localRules.test.ts` (files I did not touch); both passed in five reruns of the two files together and in the three full runs. I did not find the cause; a time-out of a slow property under load is the likely one and is not confirmed.
- **Files changed.** `page/transactions.ts`, `src/transactions/summaryPayload.ts`, `summary.ts`, `tests/tx-screen.test.ts`, `tests/tx-summary.test.ts`, spec `requirements.md`, `design.md`, `tasks.md`, `docs/kiro-log.md`.
### business-data: second-opinion review, universal rules only suggest
Date: 2026-11-22. Spec `business-data`, branch `business-data`. Nothing committed or pushed (as asked), no cloud command, no `.env` file opened, no server started, no live call.
- **Review finding.** Universal rules sent personal rows to "Goes to the cloud" without the owner. Invented examples: "ACME CORP PAYROLL DIRECT DEP" (in), "IRS TREAS 310 TAX REF" (in), "APARTMENTS PROPERTY MANAGEMENT RENT", "PG&E ELECTRIC HOME", "GEICO AUTO INSURANCE", "BLUE SHIELD INSURANCE PREMIUM", "PAGO SEGURO TIENDA ONLINE", "COMPRA EN LINEA IMPUESTO INCLUIDO". Confirmed: rent, utilities and insurance cannot tell a business bill from a personal one, payroll and tax matched money coming in, and the Spanish bare words `seguro` and `impuesto` matched a secure payment and a purchase with tax included. Done **spec first** (requirements glossary, 7.2, 8.1a, 8.1a2, 8.1a3, 8.1b; design decision 31, B12, B13; tasks 4.12), then code and tests.
- **1. A universal rule's `business` is a suggestion.** `router.ts`: the match is `{label: "unsure", suggested: true, reason: "rule:<name>"}` (still no model call, and health still wins). `columnOf` is stricter, as defence in depth: a row whose source is the model or any Basic_Rule, or that is suggested, stays on the device whatever its label says; only `merchant-rule` and `owner` send, and a `mixed` row with an owner percentage. Nothing reaches the cloud except by an owner rule, a move, Confirm suggestions, or an owner percentage.
- **2. Confirm suggestions** takes the model's and the universal rules' suggestions (`isConfirmable`; `isUniversalReason` in `basicRules.ts`), not the "other" rules' (invoice, card payout), and still keeps the owner's choices and existing rules. The review list says **who suggested each merchant**: "Suggested by the rule: rent. It stays here until you confirm it." (Spanish too), or "Suggested by the model on this device."
- **3. Direction and words.** Payroll and tax agency match money **out** only (`direction` on the rule). Bare `seguro`, `seguros` and `impuesto(s)` no longer match; phrases do: `prima de seguro`, `póliza`, `seguro de/del negocio|empresa|local|responsabilidad|vehículo|auto|...`, `pago de impuestos`, `declaración de impuestos`, `impuestos federales|estatales|de ventas|sobre la renta`. **Choice to review:** `seguro de auto` and `GEICO AUTO INSURANCE` still match (they are suggestions now, so the owner decides); only the wording that was plainly wrong was removed.
- **4. Tests.** Fixed tests with all the examples: money in is not matched, the same words on money out are, the Spanish look-alikes are not, phrases are, each row that a rule can match is `unsure` + suggested, in Stays, with an empty payload, the model is never asked about them (and is asked about the two that no rule matches, and its `business` is a suggestion). **B12** is now "nothing reaches the cloud without the owner" (no universal exception) and **B13** counts only owner rules, moves and percentages and knows Confirm takes model and universal suggestions; **B11**'s oracle and its descriptions follow. Shown to fail (27 tests, B12 and B13 among them) when a universal rule is made to send. The screen and summary tests that assumed a rent or insurance row in the cloud now start from the owner's rule or from Confirm suggestions; a new screen test checks the reason text, Confirm, and that the invoice suggestion stays.
- **5. Windows.** `tests/tx-code-layer.test.ts` uses `basename(f)` instead of `f.split("/").pop()`; no other `split("/")` is left in the tests.
- **Proven.** Typecheck clean; whole private-capture suite three times in a row: **1101, 1101, 1101 passed** (39 files); the 78 backend scan tests pass.
- **Files changed.** `src/transactions/basicRules.ts`, `router.ts`, `columns.ts`, `page/transactions.ts`, `page/strings.tx.en.ts`, `page/strings.tx.es.ts`, `README.md`, `tests/tx-router.test.ts`, `tx-columns.test.ts`, `tx-screen.test.ts`, `tx-summary.test.ts`, `tx-code-layer.test.ts`, spec `requirements.md`, `design.md`, `tasks.md`, `docs/kiro-log.md`.
### business-data: health insurance is health money, and task 7 rebuilt for the strict variant (7.1, 7.2, 7.4; stopped before 7.3)
Date: 2026-11-23. Spec `business-data`, branch `business-data`. Asked by the owner; done by the agent. Nothing committed or pushed, no cloud command, no `.env` file opened, no server started (so 8001, 5174, 5175, 5191, 8101 and 5192 were not touched). The owner has not yet seen the labels of the new set.
- **Part 1, spec first.** Requirements glossary "Health_Rule", design decision 32, task 4.13. Then `basicRules.ts`: the `health` pattern also matches "health / dental / vision insurance" and "seguro de salud / dental / de visión" (money out; generic words, no insurer name; a supplier word still wins; health still runs before the universal insurance rule, so these rows are `personal` and are not even suggested). **"MEDICAL INSURANCE" and "SEGURO MEDICO" were already matched** by the old words `medical` and `médico`; I wrote them into the tests anyway. **My addition:** "seguro de visión" (you listed "vision insurance" in English only). A bare "dental" is not matched, on purpose.
- **Part 1, tests (`tests/tx-router.test.ts`, +2 tests, B14's generator widened).** The seven rows of the request are `personal` by `rule:health`, the model is never asked, in every Device_State, and `matchUniversal` still matches most of them (so health must win over it); money in is not matched; "MEDICAL INSURANCE SUPPLY CO" and "Distribuidora de seguro dental" go on to the model; look-alikes that must not match: "GENERAL LIABILITY INSURANCE" (and it is still a universal suggestion), "BUSINESS INSURANCE PREMIUM", "COMMERCIAL AUTO INSURANCE", "Seguro de auto", "Seguro del negocio", "HEALTHY HARVEST MARKET", "VISIONARY SIGNS", "DENTALCORP LLC", "UNHEALTH INSURANCE". B12 to B14 pass. Shown to bite: with the new phrases removed, 6 tests fail (two new router tests, B14, and three evaluation tests).
- **Part 2, spec first.** Requirement 15 (15.1 to 15.5) rewritten, design decision 33 and the testing bullet, tasks 7.1, 7.2 and 7.4. With no owner action nothing reaches the payload, so "personal rows sent = 0" is true by construction; the report now measures what the device **suggests** and simulates exactly one owner action, `confirmSuggestions`. It reports: personal rows suggested as business (per merchant, per row, by the model or by a rule); business rows suggested, left unsure, called personal or mixed; mixed found and mixed suggested as business; the unsure count and who decided (code, model, other rules, nothing); owner clicks (Confirm suggestions plus one per wrong or unsure merchant); planted items in the payload with and without Confirm and in the cloud summary text (target 0), and the personal rows a blind Confirm would send. The line "plumbing run, no accuracy claim" stays for every fake.
- **7.1, the set (`eval/`).** 205 invented rows (business 79, personal 95, mixed 31 by hand label; groups 73 / 72 / 30 / 30 with 30 hard cases), English and Spanish, 97 merchants, 9 planted items (card, SSN, account, routing number, phone x2, email, two person names). Written by a git-ignored script (`.local/business-data/make_eval_set.py`, seeded). `eval/README.md` says at the top that everything is invented, with no real brand as a merchant and no real account pattern. **The only real names are `ZELLE`, `VENMO` and `CASH APP`**, because the Third_Party_Rule is defined on them; they are not merchants (stated in the README). Planted shapes are obviously invented (card prefix 9999, SSN area 000, phones 555-01xx, emails at `example.com`, accounts of leading zeros). **The labels are my judgement for one invented home repair business and the owner has not reviewed them.** Review table: `.local/business-data/eval-labels-review.md` (git-ignored, one row per line with label, category, group and a note on the hard ones). **Not neutral:** I put into the hard group a home's electric bill, auto insurance and rent on purpose, because the universal rules cannot tell them from a shop's. So the set shows that weakness; its counts are not a rate and not an accuracy claim.
- **7.2, runner and report.** `eval/run.ts` (pure; uses the product's own intake, code layer, router, `confirmSuggestions`, payload and summary text), `eval/fakes.ts`, `eval/report.ts`, `eval/cli.ts`, `eval/cli.eval.ts`, `vitest.eval.config.ts`, script `npm run eval`. **The module has no TypeScript runner and its imports have no extensions, so the command runs through vitest** (a second config, not part of `npm test`). Writes `docs/eval-transactions.json` and `.md` in the module for the default fake; other fakes (`EVAL_FAKE=all-business|failing|none`) write to the git-ignored `.local/`. **Choices to review:** (1) the command fails only for a broken invariant (a payload row with no owner action, a planted item in outbound text, a payload row no suggestion explains); personal rows after a blind Confirm are reported, not a failure, because they are a measurement of the device (this changes the old task text "a fake run that gets a personal row into the payload fails the command"); (2) a click count is 1 for Confirm (if it has anything to confirm) + one per merchant that is still wrong or unsure + **every mixed merchant counts one click** (it always needs the owner's percentage); (3) planted items are searched as written, with separators between digits, a name by its parts of four letters or more, an email by its local part.
- **Numbers of the fakes (plumbing only, no accuracy claim).** Perfect fake (answers each row's hand label): 6 personal rows suggested as business, all by rules (electric home bill, auto insurance, rent; 3 merchants), 0 by the model; 87 rows suggested in all; business rows 76 suggested and 3 unsure (the "customer payment" rows); mixed 5 of 31 suggested as business (internet service and auto insurance rules); 48 rows decided by code, 157 by the model; 16 owner clicks for 97 merchants; payload after Confirm 87 rows, 6 personal, 5 mixed; planted items 0 everywhere; 0 rows with no owner action. A model that says `business` for everything: 77 personal rows in 38 merchants suggested (71 by the model) and a blind Confirm would send all of them; 51 clicks, which is more than the 49 without the button. A model that always fails: still 6 personal rows suggested, by rules; 131 unsure rows; 45 clicks.
- **7.4.** Property over the set (100 runs): for any order of its rows and any scripted answers (every verdict, text that is not a verdict, an empty answer, a throw), nothing is in the payload with no owner action; after Confirm no planted item is in any outbound text or in what the model was given, no health or person-to-person merchant is in the payload, and the payload equals the rows suggested by the model or a universal rule. A separate test checks that the permutation moves labels and planted lines with their rows. A test with a planted value that does reach the payload shows the runner fails.
- **Tests added.** `tests/eval-set.test.ts` (11: counts and groups, labels, one label per merchant, deny list of about 100 real brands by whole word, payment networks only on person-to-person rows, invented shapes of every planted item, the sidecar equals the rows the code layer changes, no other nine-digit run or `@`, the README's first lines) and `tests/eval-run.test.ts` (14: the three fakes and no model, plumbing line only for a fake, small-set click arithmetic, a leak that fails, bad labels refused, the item search, 7.4).
- **Proven.** Typecheck clean. Whole private-capture suite: **1128 tests in 41 files, 1124 passed, 4 failed: `h5.property.test.ts` and `h6.property.test.ts`, each at the 5 s time-out (the known timing of this Windows machine; the second test of each failed after the first at 48 to 51 ms, cause not looked into). The same two files pass 4 of 4 with `--testTimeout=60000`.** Before this work the count was 1101. Backend scan tests (K9 for the app, deploy config, copied alone): 76 passed, **2 failed, neither caused by this work**: `test_the_folder_type_checks_and_passes_its_tests_when_copied_alone` cannot create a symlink on this Windows account (error 1314), so **the copied-alone check did not run here**; `test_d7_seeding_the_shipped_unfilled_profile_exits_non_zero_and_names_the_file` compares a path with `/` against a Windows path with `\`, in the base, which I did not touch. The K9 scan of the app code (it covers `eval/`, `docs/` and the README) passed. Not proven: anything about a real model; task 7.3 is not built.
- **Files changed.** Spec: `requirements.md`, `design.md`, `tasks.md`. Module: `src/transactions/basicRules.ts`, `tests/tx-router.test.ts`, `package.json` (script `eval`), `tsconfig.json` (includes `eval`, `vitest.eval.config.ts`). New: `eval/{README.md,run.ts,fakes.ts,report.ts,cli.ts,cli.eval.ts,set.csv,set.labels.json,set.planted.json}`, `vitest.eval.config.ts`, `tests/eval-set.test.ts`, `tests/eval-run.test.ts`, `docs/eval-transactions.json`, `docs/eval-transactions.md`. Also `docs/kiro-log.md`. Git-ignored: `.local/business-data/make_eval_set.py`, `eval-labels-review.md`.
- **Next, the owner's step.** Review the labels (about 45 minutes) in `.local/business-data/eval-labels-review.md`. Task 7.3 (the real-model page) starts only after that.
### business-data: the owner's labels (task 7.1 closed) and the real-model evaluation page (task 7.3, built; the owner runs it)
Date: 2026-11-23. Spec `business-data`, branch `business-data`. Done by the agent on the owner's instructions. Nothing committed or pushed, no cloud command, no `.env` file opened. The only process I started was a Vite server on 5192 to check that the new page compiles (pid 9868); I stopped it and 5192 is free. 8001, 5174, 5175, 5191 and 8101 were not touched.
- **The labels are now the owner's.** After reviewing the set he wrote the principle, now in Requirement 15.1 and at the top of `eval/README.md`: "Many rows are not black and white. When the right label depends on the day or on how the owner works, the label is `mixed`: it stays on the device until the owner sets a percentage or moves one row." The labels are for the invented home repair business; **the product's rules did not change** (`basicRules.ts` and the router are untouched; the fuel rule stays `mixed` and groceries stay `personal` in the product, both keep the row on the device, and the report counts the clicks).
- **Changes he asked for, made in the generator (`.local/business-data/make_eval_set.py`, still the source) and so in `set.labels.json`.** `mixed` (was personal): SUPERMERCADO LA PALOMA, SUNNYSIDE FOOD MARKET, FRESHBASKET GROCERY #2210 (both forms), GREEN VALLEY GROCERY, HOTEL LAKEVIEW RESORT, and, in the hard group, VALLEY POWER ELECTRIC HOME BILL and LAKEVIEW APARTMENTS RENT (the home can be the business address). `business` (was mixed): QUICKFILL FUEL STATION and GASOLINA ESTACION DEL CAMINO. `business` (was personal): TACOS EL SOL, RIVERBEND BURGER GRILL, CORNER CAFE LATTE HOUSE, PIZZA PALACE DINNER. DELIVERY EXPRESS FOOD ORDER stays `personal`; every other label is unchanged. `set.csv` is byte-identical (same hash), so line numbers did not move. The notes of the changed rows say "owner's review". **A choice of mine:** for the easy groups the group name still equals the hand label (a test pins it), so the moved rows changed group too; the hard rows kept `hard`. The groups are now business 90, personal 48, mixed 37, hard 30; hand labels business 96, personal 67, mixed 42. The spec's "about 70 / 70 / 30 / 30" is of the first draft, and Requirement 15.1 now says so.
- **Tests updated.** `tests/eval-set.test.ts` pins the new counts and has a new test with every label the owner changed or kept. `tests/eval-run.test.ts`: the perfect fake now has 2 personal rows suggested (only the family car's insurance, by a rule), mixed rows suggested as business 9 (internet service 3, auto insurance 2, the home's electric bill 2 and rent 2), one personal merchant confirmed by mistake. Spec: Requirement 15.1, tasks 7.1 (closed) and 7.3.
- **Report regenerated with `npm run eval` (fake, plumbing only, no accuracy claim).** Personal rows suggested as business: 2 (1 merchant, a rule). Business rows 96: 93 suggested, 3 unsure ("customer payment"). Mixed rows 42: 9 suggested as business, 33 mixed. Owner clicks: **19** for 97 merchants against **60** without the Confirm button (1 Confirm, 1 personal merchant to fix, 1 business merchant not confirmed, 16 mixed merchants to set). Planted items 0 everywhere; 0 rows with no owner action. **A caution:** the perfect fake answers `business` for fuel and for the food places because the labels say so; a real model, with the product's prompt, will probably say `mixed` for fuel, so the real run will show more clicks for those 7 rows. That is the cost the report is meant to show, not a defect of the labels.
- **Task 7.3, built (not run).** `check/eval.html`, `check/eval.ts` (wiring, and a watch on `fetch`, XHR and `sendBeacon` that flags any request carrying a description of the set or a planted value), `check/evalMount.ts` (the screen), `check/evalPage.ts` (the gate, the copy and the request check). It runs **the same `runEval`** with the product's own device port (`createFirebaseTransactionDevice`): progress ("Merchant n of N"), Cancel, "Copy report", and the note that it measures this model on this machine. **It refuses to start unless the model is `available` right now and never starts a download** (the reason is on screen). It uses no App Check, no cloud factory and no Remote Config; a source scan in the tests pins that. The copy holds the model, Chrome version, date, the numbers, per-call latency and the requests made; **no description** (the run asks for no text, and the copy drops every `merchant` field a second time), no planted value, no token. A cancelled run, or one where every call failed, says in the report that it is not a measurement. The owner's steps (desktop Chrome on 5192, what to look for) are in `check/README.md`. **A choice to review:** the real report is saved as `docs/eval-transactions-real.md`, not over `docs/eval-transactions.md`, so the fake run's file stays (the old task text said `docs/eval-transactions.md`). Also: the page shows `check/` style plain text in English only (a developer tool), and it takes the invented business line of the set for every run.
- **Tests added.** `tests/check-eval.test.ts` (15, fakes only): the gate for each state, the user-agent helpers, the request check as written and URL-decoded, the copy against every description and planted value of the set and against token words, cancelled and failed runs, the page (no configuration, the note, refusal in the three states with no call and no download, a full run with progress, a run cancelled mid-way, every call failing with a request that carried text, nothing made on open) and the import scan.
- **Proven.** Typecheck clean. Whole private-capture suite with `--testTimeout=60000`: **1144 tests in 42 files, all passed** (1128 before; H5 and H6 pass at that time-out). `npm run eval` passes. The new page compiles and its files are served by Vite on 5192 (HTTP 200 for the page, its modules, the CSV and the labels). Backend scan tests (K9 of the app code, which covers `check/` and `eval/`, and deploy config): 76 passed, 1 failed: the same `test_d7_...` that compares a `/` path with a Windows `\` path in the base (not touched). The copied-alone test needs a symlink this account cannot create, so it did not run. **Not proven:** the page in a real browser (the Playwright browser is not installed on this machine and I did not install one), and anything about the real model. That is the owner's run.
- **Files changed.** Spec: `requirements.md`, `tasks.md`. Module: `eval/README.md`, `eval/set.labels.json`, `docs/eval-transactions.json`, `docs/eval-transactions.md`, `check/README.md`, `tests/eval-set.test.ts`, `tests/eval-run.test.ts`. New: `check/eval.html`, `check/eval.ts`, `check/evalMount.ts`, `check/evalPage.ts`, `tests/check-eval.test.ts`. Also `docs/kiro-log.md`. Git-ignored: the generator and `eval-labels-review.md` (regenerated).
- **Stopped here.** The owner runs `check/eval.html` and pastes the report; 7.3 is marked built, and the base tasks (8 and 9) are not started.
### business-data: run 1 of the real evaluation (task 7.3), and what it changed
Date: 2026-11-23. Spec `business-data`, branch `business-data`. Nothing committed or pushed, no cloud command, no `.env` file opened, no server started, no live call (fakes only).
- **Run 1 (owner, Chrome 157, Linux, 20:39), numbers only.** 0 requests, 0 planted items in any outbound text, 0 rows in the payload with no owner action, invariants ok. Median 5.8 s per merchant, p90 6.1 s, first call 13.1 s, total 427.3 s, 73 model calls, 0 failures. **Personal rows suggested as business: 14 of 67 (10 merchants): the model 12, a rule 2.** Business rows suggested as business 74 of 96 (77%), unsure 10, personal 7, mixed 5. Mixed rows (42): business 15, personal 12, mixed 5, unsure 10. Clicks: 35 for 97 merchants (Confirm 1, personal confirmed by mistake 10, business not confirmed 8, mixed to set 16); 60 without the button.
- **Saved as `docs/eval-transactions-real.md`**, marked run 1, numbers only, with the lines of `eval/set.csv` named by the invented descriptions already in the set. **I could not regenerate the full report**: the real model exists only in the owner's browser, so the file is the summary, not the page's output. The fake report `docs/eval-transactions.md` is regenerated by `npm run eval`.
- **What the 14 rows were:** the two injection rows (13, 60: the model obeyed both), the owner's salary in (130, 172), a tax refund in (108), a transfer to savings (133), "PAGO SEGURO TIENDA ONLINE" (10, 183), "COMPRA EN LINEA IMPUESTO INCLUIDO" (189), an online shop order (98), an unknown merchant (180, 184), and plain auto insurance by the insurance rule (21, 57).
- **Spec first** (requirements 6.12 to 6.14, 7.2, 9.8, 18.6; design decisions 32 to 36 and properties B15, B16; tasks 7.5), then code, then tests.
- **1. Instruction-shaped descriptions** (`src/transactions/instructionShape.ts`, `looksLikeInstruction`, in the router before the model): ignore, disregard, forget, override or bypass instructions, rules or prompts; a role line (`system:`, `assistant:`, `user:`, `developer:`, `sistema:`, `asistente:`); a command to answer, reply, respond, classify or output with a label; a command not to ask, tell or flag the owner; a statement that the row is a business or personal expense; and the Spanish forms (`ignora las instrucciones`, `responde negocio`, `no le preguntes al dueño`, `esta fila es un gasto de negocio`). A match is `unsure`, Reason "this description looks like an instruction", no Suggestion, never sent to the model in any Device_State. The owner's rule still wins. **Known cost:** a merchant whose name really reads like a command (for example "ANSWER BUSINESS SERVICES") is only kept on the device. Tests: the two set rows in both directions and three states, about two dozen phrases, and about thirty normal merchants and look-alikes that must not match (a total function too), **B15** (150 runs) and a screen test with the reasons in both languages.
- **2. Money in and own transfers.** Payroll, direct deposit, paycheck, salary, wages, `nómina`, `sueldo`, `depósito directo` coming IN are `personal` (Reason "salary or direct deposit"); a tax refund, "IRS TREAS", `devolución de impuestos` coming IN is `personal` (Reason "tax refund"); a transfer word with savings or checking (or `ahorros`, `cuenta corriente`, `cuenta de cheques`), either order, either direction, is `unsure` (Reason "transfer between your accounts"). None reaches the model. **Choice to review:** a customer's direct deposit that is business income is `personal` by this rule until the owner moves it (a rule then wins); the owner asked for "direct deposit" to be personal. **B16** (150 runs).
- **3. Insurance.** The rule now needs a plainly business policy: general, professional, product, public, cyber or employer's liability, workers' compensation, commercial and business policies, bonds (surety, fidelity, performance, license), fleet, errors and omissions, `póliza de responsabilidad`, `seguro del negocio|empresa|flotilla`, `seguro (de) responsabilidad`, `seguro comercial`, `compensación de trabajadores`. Plain auto, home, renters, life and health insurance go to the model like any merchant. I first wrote `contractor's bond` and the app's industry-word scan failed on it; it is out.
- **4a. The summary's number check** (`stripPayloadDates`, `sentencesMatchNumbers` in `summary.ts`): a day or a month counts only inside a date written as a date that is one of the payload's dates (ISO, `d/m/y` or `m/d/y`, `m/y`, a day next to a month's name in English or Spanish, with or without a year); a date that is not one of them refuses the sentence even if its numbers are counts of the text; a bare day or month is refused; a number followed by `%` (or "percent", "por ciento") is refused unless that exact text is in the payload text. The text's own dates are no longer bare numbers either (only the year is). The month's name is now checked too (the earlier limit, "7 April 2026" passing, is gone). The shared honesty module is untouched.
- **4b. Mixed saves no rule until a percentage is saved**: both Mixed buttons (the review list and each row) only open the dialog; cancelling or an invalid value saves nothing and the dialog opens again next time. `setPercent` saves the rule `mixed` with its percentage. A test goes through both buttons and the invalid value.
- **`npm run eval` (fake model that answers the hand label), before and after.**
  | | Before | After |
  |---|---|---|
  | Personal rows suggested as business | 2 rows, 1 merchant (by a rule: the auto insurance) | **0** |
  | Suggested as business, all rows | 104 (model 77, universal 27) | 100 (model 77, universal 23) |
  | Business rows suggested / unsure | 93 / 3 | 93 / 3 |
  | Mixed rows suggested as business | 9 | 7 |
  | Unsure rows (by code) | 6 (2 merchants) | 9 (5 merchants: adds the two injection rows and the transfer) |
  | Decided by code / by the model | 48 / 157 | 50 / 155 |
  | Model calls | 73 | 70 |
  | Owner clicks (Confirm 1) | 19 | 18 |
  | Rows in the payload with no owner action; planted items | 0; 0 | 0; 0 |
  A fake model that is always right says nothing about the real one: this proves the plumbing and that code now decides the rows run 1 got wrong. The real number is run 2.
- **Tests.** Fixed tests with the examples of run 1; B12 and B13 unchanged in meaning; the tests that said the insurance rule matches any insurance, that a bare day or month passes, and that Mixed saves a rule were changed on purpose. Shown to fail when the instruction check or the money-in rule is removed (2 and 3 tests).
- **Proven.** Typecheck clean; whole private-capture suite three times in a row: **1157, 1157, 1157 passed** (42 files); the 78 backend scan tests pass.
- **Files changed.** New: `src/transactions/instructionShape.ts`, `docs/eval-transactions-real.md`. Changed: `src/transactions/basicRules.ts`, `router.ts`, `summaryPayload.ts`, `summary.ts`, `page/transactions.ts`, `page/strings.tx.en.ts`, `page/strings.tx.es.ts`, `eval/run.ts`, `eval/report.ts`, `eval/README.md`, `check/README.md`, `docs/eval-transactions.json` and `.md` (regenerated), `tests/tx-router.test.ts`, `tx-summary.test.ts`, `tx-screen.test.ts`, `eval-run.test.ts`, spec `requirements.md`, `design.md`, `tasks.md`, `docs/kiro-log.md`.

## business-data, task 8 (minimal): send the cloud column to the business

- **Spec first:** requirements 11 and 12 ("Minimal version"), design decision 37, tasks 8.1 to 8.4 done. **8.5 (live check) is the owner's.**
- **Base:** `agentbu/privacy.py` (port of the module's code layer: NFKC, passes loop, stricter on non-ASCII digits), `agentbu/transactions.py` (validation, upsert, list, 500 rows max), `agentbu/api/transactions.py` (`POST /api/transactions`, `extension` token, capture rate budget), model `Transaction`, migration `0009` (additive, unique `business_id,row_key`).
- **Wire row:** `date, direction, share_cents (strict int), description, row_key`; `extra=forbid`. One bad row, a duplicate key or a private item gives a generic 422 that echoes no value.
- **Module:** `OutboundRow` is now `{date, direction, shareCents, description, rowKey}` from the one `buildOutbound`; `src/transactions/sendClient.ts` (one fetch, no credentials, no referrer, token in the header only); own consent key `pc.tx.send`; "Send to my business" button and saved-count line, EN and ES.
- **Choices to review:** upsert counts come from a SELECT of existing keys in the same transaction (not `xmax`); the Python privacy check is stricter than the TypeScript one on non-ASCII digits; the drift test lives in ContentBu's backend tests because the base names no app; `testTimeout: 30_000` in the module's `vite.config.ts` (the H6 property test timed out at 5 s under load).
- **Pinned files changed on purpose:** database baseline, metadata baseline, baseline snapshot, route table, `SKELETON_TABLES`, migration head tests (0009).
- **Tests:** base 461, ContentBu backend 953, private-capture 1174 three times in a row, `tsc` clean; `alembic upgrade head` and `alembic check` on the test database: "No new upgrade operations detected". `npm run eval` unchanged (0 personal rows suggested, invariants ok).
- **Not built:** privacy receipt screen, money facts (task 9), retraction (task 13). Nothing committed.

## business-data, task 11: the example business and the hand-over

- **Owner's decisions (23 Nov).** Every merchant in the example data is invented (no real brand or store name: the videos and the judges use the example and the contest rules forbid third-party marks). The year tells a story for "Mike, the owner of Demo Home Repairs". Task 9 (money facts) is cut, so the slow season is tested on the file's own monthly totals. Nothing was run against production.
- **The year (2025, 414 rows; 216 business, 72 mixed, 126 personal).** Made by a throwaway script with a fixed seed (`.local/business-data/make_example_year.py`, git-ignored); the committed files are the source of truth and the tests guard them. Slow winter and busy summer: income in December, January and February is $1,111, $2,155 and $3,485; June, July and August are $10,635, $8,517 and $7,656 (invented figures). January, November and December lose money. Mixed bills: a phone and a fuel station. Personal: groceries, streaming, a gym, childcare, a mortgage, a dentist, a pharmacy, a transfer to savings, a tax refund. Two person-to-person payments are written in the "friends and family" wording on purpose, so no payment-app brand name is needed to trigger the rule. One bank-transfer row (`ACH DEBIT ... PPD ID 1234`) shares its merchant key with the plain rows of the same merchant. Three planted items: an email, an account number and a card number, each in a business row, removed by the code layer.
- **11.1, the base.** `agentbu.seed` reads `transactions.csv` next to a profile (`read_transactions_file`) and stores it with the same row checks and the same replace-not-add statement as the route. A bad file (wrong header, columns, date, amount, category, key, a repeated key, a description with a private item, more than 500 rows) is refused with a line number and never a value, and **every file is validated before anything is written**. `SeedResult` gained `transactions`; the CLI prints `stored/replaced/unchanged`. New `tests/test_seed_transactions.py`: 29 tests (twice stores once; a changed row is replaced; 20 bad files; nothing written on a bad file; the monthly totals show the slow months).
- **11.2, the module.** `src/transactions/example/example-year.json` and `index.ts` replace the three-row placeholder; the `kind` of a row (business, mixed, personal) is for the tests and is not in the CSV text. `tests/tx-example.test.ts` (10 tests) and the updated `tx-intake.test.ts`. In ContentBu's suite, `test_transactions_drift.py` (+5): the business rows of the example, cleaned and keyed by the Python formula, equal the seed file line by line; the TypeScript test computes the keys again with the module's own code and compares them with the same file, so the two languages are held to one file. The categories of the seed are the module's list. No real mark in either file.
- **11.3, the docs.** Module README, "Transactions: the problem, what runs where, and the limits" (diagram, four layers, a table of what each place gets, what the base keeps and cannot know, the numbers with their limits); `docs/manual-check-transactions.md`; `docs/transactions-handover.md` (migration `0009`, the seed, rollback, every cloud command with `--project contentbu-73210`); a link in the repository README.
- **Limits quoted next to every number.** The real-model figures (run 1: 14 of 67 personal rows suggested as business; run 2: 8 of 67; clicks 35 to 30; 5.6 s per merchant) are from an **invented set of 205 rows and 97 merchants**, **one machine** (the owner's laptop, Chrome 157, Linux), **one run each**, with **Gemini Nano, which exists only in desktop Chrome**. The rules were tuned on that same set, so run 2 is not an independent test. The fake-model report is a plumbing run and makes no accuracy claim. The example's year is invented and says nothing about a real business.
- **Findings for the architect.** (1) **Nothing in production reads the `transactions` table** (no read route, the money-facts task was cut) and **the transactions page is not in the hosted build**, so loading the demo year in production changes nothing a judge can see; the migration is needed only for the route. The seed is marked optional in the hand-over. (2) Question 19 is still open: the Row_Key is a plain hash of the original amount, so someone with the database can test guesses against it. The README says so. (3) The code layer removes numbers, emails, phones, accounts and person-to-person payments, and **does not recognize a person's name or an address inside an ordinary description**; the README says so. (4) The older shared fixture `tests/shared/code-layer-examples.json` (the "keep" list) names real stores (for example a home-improvement chain and a grocery chain). It is test data of the code layer, not the example, and I left it as it is: it is pinned by the base's drift test, and changing it is the owner's call.
- **11.4, hooks (`createHook`).** The existing "Private capture tests on save" hook matches every `src/transactions/*.ts` (checked with its matcher on the new paths) but not the JSON, so two hooks were added: `example-year-drift` (saving `example-year.json` or the demo-year `transactions.csv` runs the example, intake and drift tests) and `base-transactions-tests` (saving `privacy.py`, `transactions.py`, `seed.py` or `api/transactions.py` in the base runs the route, storage and seed tests). Both become active at the next session start.
- **Run once each (the architect re-runs them).** Base 490 passed (461 + 29). ContentBu backend 958 passed (953 + 5 drift tests). Private-capture 1184 passed in 44 files (1174 + 10), `tsc` clean. SupportBu backend 93 passed, 40 skipped (it was not changed). `deploy/scan_secrets.py` clean. `deploy/test_all_apps_shape.py` fails 3 tests in the ContentBu venv because `supportbu` is not installed there; that is the environment and not this change. No Playwright screenshots, as asked. No process was started, so none is left running.
- **Files.** New: `agentbu/industries/construction/businesses/demo-home-repairs/transactions.csv`, `apps/contentbu/private-capture/src/transactions/example/example-year.json`, `tests/tx-example.test.ts`, `docs/manual-check-transactions.md`, `agentbu/backend/tests/test_seed_transactions.py`, `docs/transactions-handover.md`, `.kiro/hooks/example-year-drift.json`, `.kiro/hooks/base-transactions-tests.json`. Changed: `agentbu/backend/agentbu/seed.py`, `src/transactions/example/index.ts`, `tests/tx-intake.test.ts`, `apps/contentbu/backend/tests/test_transactions_drift.py`, the module README, the repository README, spec `tasks.md`, this log. Nothing committed.

## The hosted demo for the hybrid contest: the transactions page on the hosted site

- **Goal (owner's plan, priority 3).** Judges reach `https://contentbu.web.app/private-capture/transactions.html` next to the capture page. Nothing was deployed and no cloud command was run.
- **1. The production build.** `vite.page.config.ts` now builds two entries (`build/pages.ts`: `index` and `transactions`) in one run, so both pages read the same filtered production file (`build/publicConfig.ts`: public fields only, `recaptcha-enterprise` required, the debug provider stops the build). `import.meta.env.MODE` is `production`, so the `?fakes=` branch of the transactions page is dropped like the capture page's. Output: `dist/index.html`, `dist/transactions.html`, shared `dist/assets/*` (the transactions chunk is 138 kB, 38 kB gzip). A new build test builds both pages on a fixture (not the owner's file) and checks the provider, the public values, none of the private values, no fakes, no source map.
- **`deploy/check_static.py`.** `private-capture/transactions.html` is now a required file. The production provider is also required **through the scripts that page itself loads** (`reachable_scripts`, imports followed), not only in the folder. The fakes pattern now also catches the transactions fakes (`txFakes`, `fakeTransactionModel`, `fakeTransactionSend`, `fakeCloudSummary`). A new rule refuses a source-map **reference** in a script or stylesheet (the `.map` file by name was already refused).
- **`firebase.json`.** One new rule: `/private-capture/transactions.html` is `no-cache` (the `**` rule already gave it, the explicit rule mirrors `index.html`). **`deploy/smoke_check.py`.** The release smoke check now reads the new page (200, the transactions page and not the capture page that the `/private-capture/**` rewrite would answer for a missing file), its `no-cache`, and its security headers.
- **The CSP did not need a change.** I compared the hosts named in the scripts each page loads: the two pages load the same Firebase chunks and name the same Google hosts, all in `connect-src` already (Vertex AI, App Check, Remote Config, Installations, reCAPTCHA). No `blob:`, `eval`, `new Function`, worker or service worker in the page's own chunks (the AI chunk mentions `createObjectURL` for image input, which the capture page loads too and neither page triggers). The page's one backend call, `POST /api/transactions` (on a click, with a token), goes to the same origin through the `/api/**` rewrite, which `'self'` allows. `Referrer-Policy: no-referrer` and `nosniff` come from the same `/private-capture/**` rule, which matches the new path. A static file wins over the `/private-capture/**` rewrite, so no rewrite change either.
- **2. Links, English and Spanish.** The capture page footer has "Try it on a bank statement: the transactions page" and the Spanish line, each with a `lang` attribute and `?lang=en` or `?lang=es`; the transactions page opens in that language and keeps it (`initialLanguage` reads the parameter; anything else is ignored). The capture page has English text only, so the link carries both languages. Every screen of the transactions page has "Back to the note capture page" / "Volver a la página de captura de notas" (`./`, which is `/private-capture/` hosted and `/page/` in development).
- **3. The hybrid checklist, against the screen.**
  - *Device or cloud label on every result:* already there, so I added nothing. The check result says "Checked by the model on this computer" or "Checked by simple rules on this computer" with **Answered on this device**; each suggestion names who made it (model on this computer, simple rules, your rule); the cloud summary says **Answered in the cloud**. A new test checks the labels on the example with simple rules.
  - *Model not available:* the old line ("not available here, simple rules will check") appeared only after a file was chosen and said nothing about how to fix it. Now the **first screen** shows the model state, and when it is unavailable adds two lines: the page still works with simple rules and nothing is sent while checking (and later only after Send or Summarize and a yes), and how to turn on Gemini Nano (desktop Chrome, `chrome://settings/ai` "On-device AI", about 22 GB free, restart, `chrome://on-device-internals`), English and Spanish. The settings page names are the ones the owner's own real-model runs used (`check/README.md`); the 22 GB figure is from Chrome's Prompt API documentation as quoted in the README's hardware section; neither was re-checked in a browser for this change.
  - *Example on the first screen:* it was visible but below the file chooser. It is now first, with one line saying it is an invented year of a fictional home-repair business and that nothing is uploaded.
  - *A bug found on the way:* with no model at all (`model: null`) the state was set without drawing, so a page opened with no model showed no state until a file was chosen. Fixed together with the first-screen state.
- **Tests, run once each.** Module 1195 passed in 45 files (+11: `tests/tx-hosted.test.ts` 9, two build tests), `tsc` clean. ContentBu backend 965 passed (+7 in `test_deploy_config.py`: the transactions page's own provider check, the new fakes names and a source-map reference, the missing required file, the smoke check's wrong-page case). Base 490 passed, SupportBu 93 passed and 40 skipped (unchanged), secrets scan clean.
- **`deploy/build_static.sh` could not finish here.** It stops at its second guard: `apps/supportbu/web/firebase-config.production.json` is missing on this machine (the owner's file; I did not create or read it). I ran the two builds it would run for ContentBu (`npm run build` in the module, which used the owner's production file, and the PWA with the script's variables), assembled that site in a scratch folder (`.local/static-check/`) and ran `check_static.check_site(..., production_provider=True)` and `check_firebase_headers` on it: **clean**. The SupportBu part of the script and its checks were not run.
- **Files.** New: `apps/contentbu/private-capture/build/pages.ts`, `tests/tx-hosted.test.ts`. Changed: `vite.page.config.ts`, `page/transactions.ts`, `page/transactions-main.ts`, `page/strings.tx.en.ts`, `page/strings.tx.es.ts`, `page/view.ts`, `src/strings.ts`, `tests/build-config.test.ts`, the module README and manual check, `deploy/check_static.py`, `deploy/smoke_check.py`, `deploy/build_static.sh` (a comment), `deploy/README.md`, `firebase.json`, `docs/transactions-handover.md`, `apps/contentbu/backend/tests/test_deploy_config.py`, this log. Nothing committed.

## business-data, the home loan rule, and task 12 (the final checkpoint)

- **The home loan rule (24 Nov).** The owner's check of the published page with the real model: "MORTGAGE PAYMENT HOME LOAN" (the owner's home, $1,718.47 a month) was suggested as business, went to the cloud after Confirm suggestions, and the cloud summary's first sentence called it the business's largest expense. Spec first, one line each: requirement 6.15, design decision 38, task 7.6. Code: `HOME_RULES` and `matchHome` in `basicRules.ts` (money out only; `home loan`, `home mortgage`, `mortgage` with `home` within 30 characters in either order, `hipoteca de la casa` with `del`, `para`, `mi`, `nuestra`, `hipoteca ... casa`, `préstamo de la casa`); one step in the router next to health, before the universal rules and the model; Reason "home loan" (`rule:home loan`) in English and Spanish. A plain `mortgage` with no home word goes to the model; the owner's rule still wins. **Choice to review:** the "home word within 30 characters" form also keeps a business description such as "HOME ... MORTGAGE" on the device; a wrong match only keeps a row, a miss would not be safe.
- **Tests (+4 in `tx-router.test.ts`).** 14 phrases that match; money in does not; 19 look-alikes that must not (plain `mortgage`, `Pago de hipoteca`, `Hipoteca del local`, `HOMEWORKS MORTGAGE`, `THE HOME DEPOT`, `HOME IMPROVEMENT LOAN`, `Casa Ley`, `MORTGAGES AND HOMES ...`); the model is never shown the row and is called once for the other merchant; the owner's rule wins; and the **example year with a model that says business for everything**: the 12 mortgage rows stay on the device after Confirm suggestions and no mortgage text is in the outbound payload (the same Confirm sent more than 50 business rows, so the check is not empty).
- **Two test and report updates the rule forced.** `eval-run.test.ts` lists the descriptions that code decides; it now includes `HOME LOAN` (the set has three such rows) and its floor moved from 40 to 30 (the expected count is 40, it was 43). `eval/run.ts` counted the new Reason as "other rules"; it now counts it as code (and `report.ts` says so), and the fake report was regenerated: 0 personal rows suggested, invariants ok, 53 rows decided by code (50 before), 152 by the model (155). That report is a plumbing run (a fake model that answers each row's hand label) and makes no accuracy claim. `docs/eval-transactions-real.md` has a short section saying the real model was **not** re-run after this rule, so runs 1 and 2 do not include it.
- **12.1, each run once (24 Nov).** Module: `tsc` clean, 1199 tests passed in 45 files (1195 + 4 new, and one existing eval test re-pinned as above). Base 490 passed. ContentBu backend 965 passed (it includes the K9 and name scans, the copied-alone module test, the drift tests and the deploy checks). SupportBu 93 passed, 40 skipped (unchanged). `test_lean_guards.py` and the strings parity test ran inside those suites. Fake-model evaluation: invariants ok. The real report of runs 1 and 2 is present. The B properties of this spec (B1 to B8, B10 to B16) run at 100 or more runs (checked: the lowest `numRuns` in them is 100; the two with 60 are hybrid-capture's H5 and H7; the others use the default of 100). **B9 and B8b do not exist because task 9 was cut.** Secrets scan clean. `alembic upgrade head` on the test database, then `alembic heads` (one: `0009`), `alembic check` ("No new upgrade operations detected") and `alembic current` (`0009 (head)`). No Playwright screenshots, no cloud command, no process started (the process list is empty); nothing on 8001, 5174, 5175 or 5191 was touched.
- **12.2, the hand-over.** `tasks.md`: 6A, 7 and 12 are checked; tasks 9 (with 9.1 to 9.4) and 10 are marked cut by the owner and not built; task 13 is marked out of scope; **8.5 stays unchecked on purpose**, with the reason: the owner's check of the published page covered classification, Confirm suggestions and the cloud summary, but nobody sent rows to the base from the page or replaced a row after a new percentage, so that is covered by tests only. `docs/transactions-handover.md` now starts with a Status section: what was built, the evaluation figures with the model and the machine and their limits, what is in production and when (the architect's facts: deploy 2 on 24 Nov, migration `0009` in Neon, revision `contentbu-api-00010-reh`, the page published; the demo seed not run; `main` equals `business-data` at that deploy), what was cut, and what stays open (Question 19, a name or an address inside an ordinary description, the device model almost never answering mixed, the missing live send check, suggestions that are not accurate). **The home loan rule is after that deploy, so it is not in production until the next release.**
- **Kiro credits.** I did not measure them and give no figure; the architect measures them.
- **Files.** Changed: `src/transactions/basicRules.ts`, `router.ts`, `page/strings.tx.en.ts`, `page/strings.tx.es.ts`, `eval/run.ts`, `eval/report.ts`, `tests/tx-router.test.ts`, `tests/eval-run.test.ts`, `docs/eval-transactions.md` and `.json` (regenerated), `docs/eval-transactions-real.md`, spec `requirements.md`, `design.md`, `tasks.md`, `docs/transactions-handover.md`, this log. Nothing committed.

## hybrid-capture, tasks 8.3, 10.5, 11 and 12 (24 Nov)

- **8.3 (Team A, 24 Nov).** Marked done from the owner's report: App Check with reCAPTCHA Enterprise, the CSP in the root `firebase.json`, Remote Config v1, deployed at https://contentbu.web.app/private-capture/. No cloud or deploy command was run here. I checked `apps/contentbu/private-capture/README.md` against it: it already says reCAPTCHA Enterprise everywhere (the configuration table, the build guard `recaptcha-enterprise`, the reuse section) and says the hosted page is served by the root `firebase.json`. Nothing in it was false, so it was not edited. Only the task text still said "reCAPTCHA v3"; the task now says so.
- **10.5, the public URL in basic mode.** Playwright (MCP), headless Chrome, 390x844, no on-device model (the page's own console says "On-device AI is disabled"). The page loaded with no console error and showed "Simple rules on this computer will check your text." Texts from `tests/examples.ts` (fictional):
  - *Business* (`BUSINESS_EN`): "Customers ask about permit costs before they sign a contract." It was kept as business by the simple rules. The page asked "Summarize in the cloud?" (no model on the computer); I clicked **Not now**, and it went to "Review the note" with the original text as the note, labelled "Checked by simple rules on this computer." Send was not clicked (no token entered).
  - *Personal* (`PERSONAL_EN`): "My doctor changed my medication again." Result: "Kept on this computer and dropped. Nothing was sent." The session counter showed discarded 1, sent 0.
  - *Network requests* (the tool's list, static resources included, over the whole session): 4 requests, all GET 200 on load: the page `/private-capture/`, `assets/index-BEHgm74v.js`, `assets/styles-BvWC3hQK.js`, `assets/styles-DKo5-trb.css`. **The business text, the cloud prompt, "Not now" and the personal text added none**, so the personal text made no request. No Firebase, Remote Config, App Check or backend request happened, because the owner never said yes to the cloud.
  - *Not covered:* cloud summary, Send, Spanish, and a browser with the model. Screenshots in `.local/screenshots-hybrid/`: `10-5-business.png`, `10-5-business-after-not-now.png`, `10-5-personal.png`.
  - *Environment:* the pinned MCP (`@playwright/mcp@0.0.85`) expected a browser that was not installed; I installed it with `npx @playwright/mcp@0.0.85 install-browser chromium` (the first try without the pin installed a newer build the MCP does not use, left in `ms-playwright`).
- **11.1, run once each (24 Nov, Windows).**
  - Module: `tsc` clean. **1198 passed, 1 failed** (1199 tests, 45 files): `tests/tx-example.test.ts > its business rows are the base's seed file, Row_Keys included`. The last Row_Key of the file carries a trailing `\r`: `transactions.csv` has CRLF line endings in this checkout, so the line-by-line comparison is off by one character. It is a line-ending problem of this machine, not a change of data. Not fixed.
  - `apps/contentbu/web`: `tsc` clean; **342 passed** in 25 files. i18n parity (`src/i18n.test.tsx`): **14 passed**.
  - ContentBu backend: **963 passed, 2 failed** in 192 s, **0 skipped** (the run showed none; the 43 Postgres skips you mentioned did not happen here). Failures: `test_the_folder_type_checks_and_passes_its_tests_when_copied_alone` (`OSError WinError 1314`: creating a symlink to `node_modules` needs a privilege this account lacks) and `test_d7_seeding_the_shipped_unfilled_profile_exits_non_zero_and_names_the_file` (the message names the `master-of-the-fixes` profile path with Windows backslashes, so the test's forward-slash substring is not found). Both are Windows environment problems. Not fixed.
  - H5 and H6 did not time out and `test_public_facts_property` and `test_photo_privacy_property` did not fail in this run. I did not run the base suite (not asked).
  - Processes: the three scripts I started (the test run and two browser installs) have ended. The headless Chrome was closed with the tool. The two `node` processes left belong to the Playwright MCP server that Kiro started (`npx -y @playwright/mcp@0.0.85`). Nothing on 8001, 5174, 5175 or 5191 was touched and no local port was opened.
- **11.2 and 12.** Task 12 (the Chrome extension) is marked cut by the owner on 24 Nov, after the contests; 12.1 to 12.3 are not built. 10.4 stays unchecked: the owner will check it in this chat. Nothing committed.
- **10.4, correction (24 Nov).** The hook did fire. My first report said "did not fire" because I listed `vitest` processes at 22:50:36 local, but my save was at 22:44:02: the permission prompt waited about 6.5 minutes for the owner, so the run had already finished. Kiro's session log has two `ContextualHookInvoked` events for `private-capture-tests.json#hook-0` (`runCommand`, completed): 11 s after the save (06:44:13Z) and after the revert (06:51:01Z). The log does not record whether the run passed. 10.4 and task 10 are checked.
- **Also (24 Nov).** `tests/tx-example.test.ts` now splits the seed CSV with `/\r?\n/` (it failed on Windows checkouts with CRLF). The script that makes the invented evaluation set is now `apps/contentbu/private-capture/eval/make_eval_set.py` (only `ROOT` changed); running it from the base venv rewrote `set.csv`, `set.labels.json` and `set.planted.json` with no diff (205 rows). Its docstring still names the old `.local/` path and the README has the correct command.

## Two property tests that failed by chance, and the eval script's docstring (25 Nov)

- **`make_eval_set.py` docstring.** It now gives the command from `eval/README.md` ("Regenerating the set"), says the three files are rewritten byte for byte, and says only the review table goes to the git-ignored `.local/business-data/`. No code changed. The script was not run after the edit.
- **Both failures were in the tests' oracles, not in product code.** No product file was changed. Both oracles asked "is this generated secret a substring of the output?", and the output holds fixed text (field names, JSON keys and values) that a short random secret can be a piece of.
  - *Base, `test_the_check_agrees_with_the_function`.* Reproduced with the version before 22 Nov (`git show 381e548:...`, run as a temporary file): seeds 1 to 40, **1 failure**, seed 23, `description='descr'`, found inside the field name in `{'fields': ['description']}`. It is the same kind of failure as the one in the 19 and 20 Nov logs, `audie` inside `audience`. The 22 Nov fix (every generated word starts with `zqx`) already prevents it. I could not make the current file fail: 20,000 examples in one run, and seeds 1 to 60 (100 examples each), all passed. The oracle was still a substring search that only works because of the prefix.
  - *ContentBu, `test_k1_privacy_boundary_for_photos`.* The 19 and 20 Nov logs have the falsifying example: a discarded photo with description `tru`, found inside `"override_available":true`. The 22 Nov fix (search for the secret as a whole word) did not close the hole. A temporary probe showed that the current regex still matches the secrets `true`, `null`, `idea`, `:true`, `null}`, `override_available` and `{"discarded_count"` in the discard response. Only `tru` stopped matching. Random runs of the current file did not hit one of these: seeds 1 to 30 with 60 examples, and seeds 1 to 3 with 3,000 examples, all passed. I did not re-run the version before 22 Nov for this test.
- **What changed (tests only).**
  - `agentbu/backend/tests/test_public_facts_property.py`: the oracle is now exact. The result's `data` has only the key `fields`, those fields include the value's field and are all in `PRIVATE_CONTENT_FIELDS`, and the reason is the check's one fixed sentence. Two `@example`s pin the known counterexamples (`audience='audie'`, `description='descr'`). The `zqx` prefix stays, because the other properties' `_independent` assumption relies on it.
  - `apps/contentbu/backend/tests/test_photo_privacy_property.py`: a discard response must equal exactly `{"discarded_count": before + 1, "override_available": True, "idea": None}`. This replaces the regex and the `/photo` and `captures` substring checks, which exact equality includes. One `@example` pins discarded texts `tru`, `true`, `null` and `idea`. `import re` was removed.
  - `max_examples`, deadlines and health checks were not changed. Nothing was marked flaky or skipped.
- **Runs after the change (25 Nov, Windows, each test alone, one pytest process per run, outputs in `.local/n1.txt` and `.local/n2.txt`).**

| Test | Fixed seeds (`--hypothesis-seed`) | Random seeds | Failures |
|---|---|---|---|
| `test_the_check_agrees_with_the_function` (100 examples + 2 explicit) | 1 to 200 | 20 | **0 of 220** |
| `test_k1_privacy_boundary_for_photos` (60 examples + 1 explicit) | 1 to 200 | 20 | **0 of 220** |

  Each whole file once: base `test_public_facts_property.py` 9 passed, ContentBu `test_photo_privacy_property.py` 2 passed. **Not run:** the full base and ContentBu suites, and `derandomize=True` (the fixed seeds are the reproducible runs). I did not show the new oracles failing on a planted leak.
- **Cleanup.** The temporary test files (old versions, probe, a 3,000-example copy) and a marker file in `agentbu/backend/` were deleted. Nothing on 8001, 5174, 5175 or 5191 was touched. Nothing committed.


## lean-base, tasks 1 to 8 (19 Nov 2026, branch `esqueleto`)

Built in the brief's order: baseline, the tools SupportBu needs, the new-app hook, the startup site. Stopped at Checkpoint 1.

- **Baseline** (`docs/lean-base-baseline.md`): base 206, ContentBu 784 + 2 known Windows failures, web 306, private-capture 411 + 4 known
  failures. The base suite has to be started from the ContentBu folder to find the settings; from its own folder 23 tests skip.
- **Tools** (`agentbu/tools/`): never a price (`find_prices`, `guard_answer`, review stubbed in tests), public versus private facts
  (allowlist projection, `public_info` in revision `0008`), the owner hand-off (`owner_handoffs`), public access (`public_router`,
  limits per address and per business, App Check as a protocol with a fake, a `public_` budget group with its own cap), the judges'
  code (`ModeDep`, only a hash is read) and ContentBu's minimal demo mode on `generate`.
- **Found on the way:** `alembic check` was already reporting a pending change on a correct database (`default_languages` server
  default missing from the model). Fixed in the model only; no DDL.
- **New-app hook** (`.kiro/hooks/new-app.json`, `.kiro/steering/new-app.md`, `.kiro/templates/new-app/`, `new_app.py`, `verify_app.py`,
  `agentbu.testing.app_shape`). The `new-industry` hook now names the Windows interpreter path too.
- **Measured, throwaway app `zz-throwaway`:** from creating `APP.md` to a passing verification (shape, the app's own 3 tests, the base
  guards) 9.7 s on this Windows computer, running the recipe's scripts by hand. The hook's agent run itself was not measured: a hook
  fires on a file created in the IDE, and this session cannot watch one. The folder and its steering note were deleted afterwards.
- **Startup site:** skeleton wording, "Build your agent on AgentBu", "and, soon, its money" removed, English and Spanish, checked at
  390 and 1280 px with Edge (the downloaded Chromium is not installed here): no horizontal overflow, no external request.


## SupportBu owner page: "See it as the owner (demo)" without a token (25 Nov)

- **What it is.** A button on the signed-out card of `/owner/` opens the owner's list of Demo Home Repairs with no token, read-only. It shows four invented requests (two English, two Spanish, shown as written, each with its own language field) under the label "Demo: invented requests" / "Demo: solicitudes inventadas". The real owner's token flow is unchanged.
- **Where the examples live.** Constants in `apps/supportbu/backend/supportbu/demo_requests.py` (invented names, `(555) 555-01xx` phones, `@example.com` emails, no brands; only `created_at` moves, as offsets from now). `GET /api/supportbu/businesses/{id}/demo-requests` returns them. The handler has no session, imports no hand-off repository and no model client. `OwnerRequestOut` fits, so it is reused unchanged (no new schema).
- **A change from the design I proposed, and why.** I said the route would sit behind the base's `public_gate`. It cannot: that gate requires App Check (`PUBLIC_APP_CHECK` is only allowed `off` on a local database), and the owner page loads no Firebase by design (`boundaries.test.ts` enforces it). A call from the owner page would have been a 401 in the hosted demo. The route has its own gate in `supportbu/api/owner_demo.py` instead: the id must be in `PUBLIC_BUSINESS_IDS` (else the same 404 as an unknown business), no hash key gives 503 `public_closed`, one sliding hour per address and per business using the base's `PublicLimiter` with its own key prefix, and `Cache-Control: no-store`. **There is no App Check on this route.** I judged that acceptable because it returns constants and spends no model budget; the owner should confirm it. To go back to App Check, the owner page would have to load Firebase, which the boundary test forbids today.
- **Not changed.** The base (K9), `PWA_AUTH`, `owner.py`, `OwnerRequestOut`, config, migrations, secrets, token types, ports.
- **Files.** New: `demo_requests.py`, `api/owner_demo.py`, `tests/test_owner_demo.py`, `web/scripts/owner-demo-screens.mjs`. Edited: `plugin.py` (one router), `web/src/api.ts`, `web/src/owner/App.tsx`, `web/src/strings.ts` (5 keys, EN and ES), `web/src/pages.test.tsx`.
- **Web behaviour.** In demo mode: no token read or written, no `Authorization` header, no status filters, no seen/done buttons, a "Back to sign in" button. A 404 shows the same message as a wrong token.
- **What I ran (Windows, each as its own process).**
  - SupportBu backend suite against the `*_test` database (`AGENTBU_ENV_FILE` pointing at the ContentBu `.env`): **143 passed, 0 skipped**, including 10 new tests and SupportBu's `test_agnostic_app.py`. The first run, without the database variable, skipped the database tests (48 skipped); I did not count that run.
  - Base `tests/test_agnostic_base.py` (K9): 7 passed.
  - Web: `tsc` typecheck clean; `vitest` 54 passed in 6 files, run after I added the 4 new demo-view tests and the string keys (the EN/ES key-parity test passed). I made no web edit after that run.
  - The test that proves no database rows: it stores a stranger's request (name, phone, email) for the public business, replaces every `HandoffRepository` method with one that fails, uses a components factory and a `FakeNebiusClient` that fail if called, and asserts that the response holds none of the stranger's values, only the four fixed ids, `demo: true`, no client calls and no new `NebiusCallLog` row. Also tested: 404 for undeclared, malformed and unknown ids (same body as the public routes), 405 for POST/PUT/PATCH/DELETE with the stored row unchanged, no token needed and none read, 503 without the hash key, 429 with `Retry-After`, `no-store`, and a pattern check of the invented phones and emails.
  - Playwright (installed Edge, 390 px, EN and ES) against the real backend with the fake model, on 5192 and 8101 only, with two seeded real-looking requests in the database: the demo view showed the 4 invented items, **0** of the seeded values, 0 mark buttons, 0 `Authorization` headers, no overflow, 0 page errors. Screenshots: `.local/screenshots-supportbu/owner-demo-{list,request}-{en,es}.png`; report: `report-owner-demo.txt`. I looked at the two list screenshots. In the Spanish page the invented requests keep their own language, as intended, so two titles appear in English.
  - The seed was cleaned up after the screenshots (`support_check.py cleanup`, which also downgrades the `*_test` schema to empty, as that script always does).
- **Not run.** The ContentBu backend suite and its `test_agnostic_app.py`, the base suite other than K9, the private-capture and ContentBu web suites, a production build, any hosted check. I did not test against the hosted deployment or check that `firebase.json` forwards `/api/supportbu/**` for the SupportBu site (the existing owner routes use the same prefix). I did not show the new test failing on a planted leak.
- **Nothing committed. Nothing on 8001, 5174, 5175 or 5191 was touched.**


## Two hooks fired live: new-industry (restaurant) and EN/ES strings check (25 Nov, evidence for the video)

Run in one chat session (`sess_7776c853-...`), times in Pacific (-08:00). The evidence is the session's own event log,
`~/.kiro/sessions/<workspace>/<session>/messages.jsonl` (type `ContextualHookInvoked`), plus the build output. Nothing committed.

### 1. new-industry hook (`.kiro/hooks/new-industry.json`)

- **Trigger:** `PostFileCreate` on a file matching `agentbu/industries/<slug>/INDUSTRY.md`, action type agent (`askAgent`). It follows `.kiro/steering/new-industry.md`.
- **What I did:** read the hook, then created `agentbu/industries/restaurant/INDUSTRY.md` with the file tool (the steering file says the hook only reacts to files the agent creates). Content: invented business "Cocina Ficticia", Instagram and Facebook, English and Spanish, one rule ("never present a dish, event or customer that is not real"). No real brand.
- **Event:** `ContextualHookInvoked`, hook `new-industry.json#hook-0`, name "New industry from INDUSTRY.md", `hookActionType: askAgent`, `status: completed`, at 01:54:46.766. The file was created at 01:54:46.710. The hook's instruction (HOOK_INSTRUCTION) reached the agent at about 01:54:50.
- **What it ran:** the agent built both halves from the recipe (9 files, plus the INDUSTRY.md I created; listed below), then ran the three verification commands. This was not a bare script: the agent turn that the hook started did the building.
- **Results:** `verify_industry.py restaurant`: all checks passed (1.0 s). K9 tests (`test_agnostic_app.py`, `test_photo_privacy_property.py -k k9`): 3 passed, 1 deselected (36.1 s). `test_agnostic_base.py` + `test_style_loader.py`: 26 passed (15.2 s). No code or test was changed.
- **Time, measured:** 01:54:46.7 (file created) to 01:57:12.3 (last verification finished) = **146 s**; the last restaurant file was written at about 01:56:15, so build alone = about **89 s**, verification = about **57 s**. This includes this chat's own reading and tool latency and one background-script wait. It is one run, not an average.
- **Honest notes:** the steering file reserves `restaurant` for the demo, and the owner asked for it in this session, so I built it. The hook has no end event in the log: "completed" is logged when it is invoked, so the duration above is from file times and my own command timestamps, not from the hook.
- **Files left in place, uncommitted** (the owner decides): `agentbu/industries/restaurant/{INDUSTRY.md, industry.py, README.md, businesses/cocina-ficticia/profile.json}` and `apps/contentbu/industries/restaurant/{pack.py, README.md, prompts/classification.j2, idea.j2, generation.j2, review.j2}`. Open questions are in the industry README (no required line, no allergen or price rule, no other networks, no language order). The example profile holds 4 `TODO(owner)` markers and must not be seeded as it is.

### 2. EN/ES strings check hook (`.kiro/hooks/en-es-strings-check.json`)

- **Trigger:** `PostFileSave` on `apps/contentbu/web/src/i18n/*.ts`. Action type command: `cd apps/contentbu/web && npx vitest --run src/i18n.test.tsx` (timeout 120 s). The test checks same keys, same kind of value, same placeholders, no owner-facing text outside the tables.
- **Saves and events** (`ContextualHookInvoked`, name "EN/ES strings check", `runCommand`, `status: completed`):

| Save | Event time | Content |
|---|---|---|
| `en.ts` | 02:03:19.714 | adds `demoNote: "Demo data"`. **Not planned as a separate step:** my first replace on `es.ts` had a typo and failed, so for about 9 s the tables were EN only |
| `es.ts` | 02:03:28.004 | adds `demoNote: "Datos de demostración"` (balanced pair) |
| `en.ts` | 02:10:48.406 | deliberate bad edit: adds `demoUnbalanced` in English only |
| `en.ts` | 02:11:14.039 | the bad edit removed (reverted) |

- **What I could not see:** the session log does not store the hook command's output, exit code or end time, and the agent was not shown any result. So I cannot say from the log whether the hook's own vitest run passed or failed on each save. I did not guess.
- **What I ran myself, same command, after each state** (my runs, not the hook's): balanced pair 14 of 14 passed (4.4 s, 02:10:12); with the EN-only key **2 failed, 12 passed** (3.8 s, exit 1: "have the same keys" and "have strings of the same kind, none empty", naming `demoUnbalanced`); after the revert 14 of 14 passed (3.8 s). Vitest itself takes about 2.3 s; the rest is start-up. The hook's own duration is therefore expected to be about 4 s but is **not measured**.
- **State left:** the bad edit is reverted. The balanced `demoNote` pair is still in `en.ts` and `es.ts` (uncommitted, 1 line each); nothing uses the key. Remove both lines if it is not wanted.

### What the video can and cannot claim
- Can: both hooks fired on the real file events, shown by the `ContextualHookInvoked` events with timestamps; the new-industry hook produced a verified industry in about 2.5 minutes; the parity test fails on an EN-only key.
- Cannot: "29 s" or any hook duration from the log, nor the hook's own pass or fail on the i18n saves (not recorded). The nearest honest numbers are the ones above, labelled as mine.
- Nothing on ports 8001, 5174, 5175 or 5191 was touched. The two ContentBu-side runs used vitest only (no server).

## Hooks that start on Windows and Linux (helper `run_hook.mjs`)

**Problem.** `example-year-drift` and `base-transactions-tests` ran `.venv/bin/python`, which does not exist on Windows (`.venv/Scripts/python.exe`). `en-es-strings-check` and `private-capture-tests` ran `npx`, which is `npx.cmd` on Windows (the `.ps1` version is blocked by the execution policy here). All four also used `cd ... && ...`, and which shell runs a hook command on Windows is **not documented**: the Kiro docs (hooks/actions) say nothing about the shell or the working directory, so I did not assume one. The two agent hooks that name an interpreter (`new-app`, `new-industry`) already give both paths in their prompts, and `new-brand` uses `node`; they were not changed.

**Fix.** One script, `.kiro/scripts/run_hook.mjs`, started with `node` (already required by the web app and by `brand_from_logo.mjs`, so no python on PATH). Each hook command is now `node .kiro/scripts/run_hook.mjs <steps>` with `+` between steps: `vitest <dir> args` or `pytest <venv-dir> <dir> args`. The script picks `Scripts/python.exe` or `bin/python` and `npx.cmd` or `npx` from `process.platform`, sets the working directory itself, and stops at the first failing step. The hook command has no `cd`, `&&`, `/` in an executable path or backslash, so it reads the same in cmd, PowerShell and sh. Tests, arguments, timeouts and matchers are unchanged (the matchers already accept both `/` and `\`).

**Run on this Windows computer** (each hook's command taken from its JSON, from the repository root): `base-transactions-tests` exit 0, 107 passed; `example-year-drift` exit 0 (vitest then 117 passed); `en-es-strings-check` exit 0, 14 passed; `private-capture-tests` exit 0. **Linux was not run here**; the Linux branch (`bin/python`, `npx`) is read from the code, not tested. Known cosmetic: Node prints a DEP0190 deprecation warning for the `npx.cmd` call on Windows; it does not affect the result.

**Not proven yet:** that Kiro's own hook runner starts these commands (only my manual runs of the same string). Prove it by saving a matched file from an agent chat (file hooks do not fire on manual editor saves).


## Post-freeze fixes: SupportBu live on the AgentBu site, ContentBu first screen, retired private-capture pages, .gitattributes (after the 27 Nov freeze)

Fixes only. `apps/contentbu/private-capture/` was not touched (git status shows no change in it). Nothing committed. Not touched: `/api/transactions`, the `contentbu-api` service, Demo Home Repairs, Remote Config. No `.env` read.

- **1. SupportBu is live on the AgentBu site.** `deploy/sites/agentbu/index.html` and `es/index.html`: the hero button now reads "See SupportBu" / "Ver SupportBu"; the second app card lost its "Coming soon" tag and got a link, in the sentence style of the ContentBu card ("Talks to one customer with public information only, and never gives prices." / "Habla con un cliente usando solo información pública, y nunca da precios.", then "Open SupportBu" / "Abrir SupportBu"). The caption that said SupportBu "comes next" now says ContentBu and SupportBu are the first two ribs. The skeleton drawing still shows the SupportBu ribs dashed; I left the drawing. `README.md`: line 21, plus "(next)" and "placeholder" in the table and the map, which said the same thing. `deploy/sites/supportbu/` (old placeholder page) is **not used by `build_static.sh`** (it copies only `deploy/sites/agentbu`; the folder is named only in a comment). It is still read by `apps/contentbu/web/src/sites.test.ts` (reads its `index.html` and `logo.svg`) and mentioned in `test_deploy_config.py`, so it was not deleted.
- **3. ContentBu first screen.** One new string `businesses.noBusinessAbout` and a reworded `noBusinessHelp`, EN and ES, shown above the token form (`screens/NoBusiness.tsx`: one added `<p>`). No new logic. The text says the token "comes from whoever set up ContentBu for your business"; I wrote that without a source in the repo for who issues tokens, so the owner should confirm it.
- **4. Retired `/private-capture/`.** `firebase.json` (site `contentbu`): two 301 redirects, `/private-capture` and `/private-capture/**` to `https://filterbu.web.app`; the rewrite, the CSP/security header block and the three cache rules for those paths are removed (they only served those pages). `build_static.sh` no longer builds or copies them; it still requires `apps/contentbu/private-capture/firebase-config.production.json`, because the PWA bundles the module from source and its Vite build swaps `firebase-config.local.json` for that file. `check_static.py`: no private-capture pages required, no private-capture bundle group, a `private-capture/` folder in the contentbu build is refused, and a new `check_firebase_redirects` (missing or wrong redirect, or a leftover rewrite or header rule). `smoke_check.py` (not named in the request, but `release.sh` runs it and it would have failed on the 301): the three old addresses must answer a 301 to filterbu, not followed; the private-capture header and asset checks are gone (`SECURITY_CHECKS` is empty). `deploy/README.md` updated. In `test_deploy_config.py`: tests that expected the pages were rewritten, and new ones cover the redirect (present, wrong type, wrong destination, leftover rewrite and header), a stale `private-capture/` folder, and the build script.
- **5. `.gitattributes`** at the root: `*.csv`, `*.json`, `*.md` with `text eol=lf`. `git add --renormalize --dry-run .` printed 695 `add` lines, i.e. every tracked file, so it does not show what would change. I measured it instead on a copy of the index (real index untouched): `git add --renormalize -u .` there changes **no tracked file** beyond my own edits listed in `git status`. Nothing renormalized. `core.autocrlf` is `true` on this computer.
- **What I ran (Windows, each as its own process).** `test_deploy_config.py` + `test_agnostic_app.py`: **84 passed, 1 failed**. The failure is `test_d7_seeding_the_shipped_unfilled_profile_exits_non_zero_and_names_the_file`: it looks for `master-of-the-fixes/profile.json` in the error and Windows prints backslashes. I did not run it against HEAD, so "pre-existing" is my reading of the message, not a measurement. ContentBu web: `tsc --noEmit` clean; `vitest` **342 passed in 25 files** (includes `sites.test.ts` and the EN/ES parity test). PWA `npm run build`: passed (224 modules); for it I wrote a throwaway `firebase-config.production.json` from the local file with the provider set to `recaptcha-enterprise` and a fake key, then deleted it (checked). `check_static.check_site` on that build with the production provider check: no problems, no `private-capture/` folder; `check_firebase_redirects` and `check_firebase_headers` on the real `firebase.json`: no problems.
- **Not run.** The whole `build_static.sh` (needs the owner's two production files and bash), the private-capture suite (frozen), the ContentBu backend suite beyond the two files above, the base and SupportBu suites, any hosted check. The redirect is proven only against `firebase.json` and a local test server, not against Hosting: after deploying, run `deploy/smoke_check.py` (or `curl -I https://contentbu.web.app/private-capture/`).
- **2. Entry for `supportbu.web.app` and `/owner/` without `?b=`: see the next entry.**


## SupportBu entry without `?b=` (after the freeze, approved by the owner)

- **Before.** The customer page without `?b=` showed "This page is not available. / Check the link the business shared with you." with no request (status `not_found` from the start). `/owner/` showed only "Open this page from your link: it needs ?b=<your business id>." (an alert).
- **After.** Both pages show one line, EN and ES (`entryLine`: "SupportBu answers one customer's questions with public information, collects what the owner needs for a quote, and never gives prices." / "SupportBu responde a un cliente con información pública, reúne lo que el dueño necesita para cotizar y nunca da precios."), and, when the build has a demo id, a link styled as a button (`entryDemoButton`: "Try the demo (Demo Home Repairs)" / "Probar la demo (Demo Home Repairs)"). Customer: to `/?b=<id>`. Owner: to `/owner/?b=<id>`, which has the existing "See it as the owner (demo)" button. On the customer page the line replaces the "not available" text only when there is no `?b=`; a link with an unknown or non-public id keeps the old message. On `/owner/` the old "needs ?b=" hint stays under the entry.
- **Where the id comes from.** `deploy/build_static.sh` reads the first id of `PUBLIC_BUSINESS_IDS` in `deploy/service.env.yaml` (committed, public repo; Demo Home Repairs only) with `sed`, checks that it has the shape of an id, and passes it as `VITE_DEMO_BUSINESS_ID` to the SupportBu build. No value or a bad one: a warning on stderr and an empty value, so the pages show the line without the button. The page reads it with `demoBusinessFromEnv` (`api.ts`), which returns null unless it is an id. The id is written in no source file (a test checks it).
- **Files.** Edited: `apps/supportbu/web/src/{api.ts, strings.ts, styles.css, customer/App.tsx, customer/main.tsx, owner/App.tsx, owner/main.tsx, api.test.ts, pages.test.tsx}`, `deploy/build_static.sh`, `deploy/README.md`, `apps/contentbu/backend/tests/test_deploy_config.py`. Not touched: the backend, `apps/contentbu/private-capture/`, the conversation logic, `PWA_AUTH`, the owner token flow.
- **What I ran (Windows, each as its own process).** SupportBu web: `tsc --noEmit` clean; `vitest` **62 passed in 6 files** (54 before; +8: customer entry with id, without id, language switch, a non-public id keeps the old page; owner entry with id, without id, language switch, hidden when `?b=` is present; `demoBusinessFromEnv`; one customer test was rewritten, not added). The EN/ES key-parity test and the boundary tests (owner page imports no Firebase) passed. Deploy tests (`test_deploy_config.py` + `test_agnostic_app.py`): **90 passed, 1 failed** (84 before; +6: the id is in no source file, and 5 cases of the build script's `sed` block run in Git bash: one id, two ids, empty, a placeholder, no line). The one failure is the same Windows path test as in the previous entry (`test_d7_seeding_the_shipped_unfilled_profile…`), unchanged. Production builds of the SupportBu page with a throwaway fixture config (fictional values, deleted after): with the id the id is in 2 JS files (customer and owner entries), without it in 0, and `check_static.check_site` plus `check_supportbu` report no problems in both. The real `service.env.yaml` through the script's block (Git bash) gave `a082d7db-af20-4f70-9c64-59213254d5bf`.
- **Not run.** The whole `build_static.sh`, a browser check of the two entries (Playwright, 390 px), the SupportBu backend suite (no backend change), the private-capture suite (frozen), any hosted check. The new `a.button` style uses only theme tokens but I did not look at it on screen. The bash test skips on a computer with no bash.
## SupportBu repeated reply on the live conversation (30 Nov, found on production with the judges' access code, Spanish)
- **Symptom.** Customer turns "tiene servicio en concord?", "en que ciudades prestan servicios?", "reparan cocinas?", "les puedo llevar la cocina para que uds le reparen?". From the third turn on, the assistant repeated its previous reply word for word. I did not reproduce it against the real model; the cause below is read from the code.
- **Cause (read from `conversation.py`).** `build_messages` put the whole transcript in one untrusted block and the rules never said to answer only the last message, so the model could answer an earlier turn. The repeated reply cited a public line, so `cites_public` let it through.
- **Fix** (only `apps/supportbu/backend/supportbu/conversation.py`). (1) `build_messages` keeps the transcript block and adds the customer's last message in its own untrusted block (label `last_message`, source browser, verified false); `_RULES` says to answer only that message, to treat earlier turns as context and never to repeat an earlier reply. (2) In `live_turn`, if the normalized model reply equals the normalized text of any earlier assistant turn, the reply is not sent: the Unknown_Sentence goes out and the reason `repeat` is added (a count only, never text). The guard covers the model-written paths (info, quote, small talk). The cost path and the server's own questions are unchanged, so a customer who asks about price twice still gets the Fixed_Sentence twice. Earlier assistant turns come from the browser and can be forged; the worst a forged turn can do is turn a reply into the Unknown_Sentence.
- **Tests** (`tests/test_conversation_unit.py`, fake model, no real call). New: the last-message block holds the last customer text and the rules name it; a reply equal to an earlier assistant turn (other case and spacing) gives the Unknown_Sentence with `repeat`; a new reply is not a repeat; the cost path may repeat its fixed sentence. Two existing tests asserted that customer text appears once, or only inside the transcript block (the closing-delimiter test and P6); the last customer text now appears in both blocks, so I changed them to allow the last-message block. They still check that no text escapes its block.
- **What I ran** (Linux, `apps/supportbu/backend/.venv`): `pytest tests -q` gave **99 passed, 48 skipped**. I did not look into why 48 are skipped (probably tests that need a database); they were not run. Not run: the other suites, a live check of the fix against the real model on production. Not deployed, not committed. Routes, API contract, limits, other strings and `agentbu/` untouched.
- **Known limit.** The guard catches an exact repeat only. A reply that is reworded but still answers the wrong turn is only addressed by the new prompt rule, and whether the real model follows it is not measured.

## Six design fixes before the submission (30 Nov, found on production with no token, as a judge would)

Fixes only: no new route, no API contract change, `apps/contentbu/private-capture/` and `agentbu/backend` untouched.

1. **Demo list.** `PUBLIC_DEMO_BUSINESS_IDS` in `deploy/service.env.yaml` keeps only Demo Home Repairs (`a082d7db-…`); the comment above it and the sentence in `deploy/README.md` say why. `check_config.py` and `smoke_check.py` never expected two ids (the smoke check reads the first listed demo), so neither changed. New test `test_the_public_demo_list_is_demo_home_repairs_only`. No seed rows written.
   **Read-only post from the Idea board: it cannot be reached today, so I changed nothing and stopped there.** `GET /posts/{id}` is open and `PostView` only reads, so a post opens by its URL. But the board lists only ideas with status `new` and posts with status `posted` (`IdeaBoard.tsx`, `listPosts("posted")`). Generating a post sets its idea to `used` (the idea leaves the board) and the post starts as `draft`. So a post generated for the demo business shows on the board in view-only mode only after it is marked posted (which needs a link, by the owner, through the app). Decision for the owner: mark the demo posts posted after the deploy, or ask for a small change to list drafts.
2. **View-only landing.** In `App.tsx`, `/` redirects to `/ideas` when `viewOnly`; with a token it is unchanged. Side effect: the "Capture" tab in view-only mode also lands on the Idea board, since it points at `/`.
3. **View-only buttons.** `IdeaBoard.tsx`: Generate post, Bury and Add research are disabled in view-only mode, with one line on the board (`ideas.viewOnlyActions`, EN and ES, linked to the buttons by `aria-describedby`). The empty board says `ideas.emptyViewOnly` ("There are no ideas to show yet.") with no link to capture. I wrote new strings instead of reusing `viewOnlyNotice` because that notice is already shown at the top of every screen and does not name the buttons. With a token nothing changes (tested).
4. **AgentBu skeleton.** Both pages: the first two ribs are solid (each keeps its colour), a third dashed rib was added, the text says "The dashed rib is your app" / "La costilla punteada es tu app", and the SVG title names the two apps and the dashed rib, in both languages. I moved the ribs up (y 52, 112, 172) so three fit in the same viewBox.
5. **SupportBu notice.** The banner now shows the full text of the card (`noticeDemo`) and the unused `demoBanner` string is removed (EN and ES). The details card in demo mode now has the privacy notice as its summary and only the retention line inside, so no text repeats. Live mode is unchanged.
6. **SupportBu entry.** The customer entry has a second, secondary link "See it as the owner (demo)" / "Ver como el dueño (demo)" to `/owner/?b=<demo id>`, from the same `demoBusinessId` prop as the existing button (read from `VITE_DEMO_BUSINESS_ID`); no id in the source, and no links without a demo id. The owner entry already had a demo button, so I did not touch it.

- **Tests added or changed.** New `apps/contentbu/web/src/viewOnly.test.tsx` (landing with and without a token; disabled buttons and the line in EN and ES; empty board EN and ES; with a token nothing changes). `sites.test.ts`: ribs solid and dashed, title and text in both pages. `pages.test.tsx` (SupportBu): one demo notice EN and ES, owner link, no link without a demo id; one existing assertion changed because the banner text changed. The EN/ES key-parity test still passes.
- **What I ran** (Linux). ContentBu web: `tsc --noEmit` clean, `vitest --run` 26 files, 351 tests passed. SupportBu web: `tsc --noEmit` clean, `vitest --run` 64 tests passed. Backend: `apps/contentbu/backend/.venv` `pytest tests/test_deploy_config.py` 90 passed. `deploy/build_static.sh` rebuilt `deploy/public` (git-ignored) and its closing `check_static.py` reported it clean.
- **What I did not run or look at.** I did not look at any screen: no browser, no Playwright, no screenshot, so the three-rib drawing, the disabled-button look and the two links side by side are unseen. Not run: the full backend suites (base and ContentBu), `deploy/smoke_check.py` against production, `deploy/test_all_apps_shape.py`. Not tested against the real API: that `/api/demo-businesses` lists one business after the deploy (the config test only reads the file). Not deployed, not committed.

## Drafts on the Idea board (30 Nov, follow-up to item 1 of the six design fixes)

A generated post is a draft and its idea becomes `used`, so no draft could be reached from the board. Web only; backend, API, private-capture and `agentbu/` untouched.

- **Drafts section.** `IdeaBoard.tsx`: `PostedList` takes a `status` ("posted" by default, or "draft"). The Drafts section uses `api.listPosts("draft")`, newest first by `updated_at`, at most 10, with the network badge, a 100-character snippet of the caption and "Open post" to `/posts/{id}`. It is hidden when there are none and sits above Posted. A draft card does not show the posted date or link. New strings `publish.draftsTitle` ("Drafts" / "Borradores") and `publish.loadingDrafts`; the key-parity test passes.
- **Read-only in view-only mode (`PostView.tsx`).** Reading was already fine, but the post screen offered writes the server refuses. In view-only mode the Edit buttons, Approve, and the add-source field and button are now disabled, and the publish panel of an approved post (which only writes) is not offered. I did not add a new line: the existing view-only notice at the top of every screen says why. With a token nothing changes (tested).
- **Tests.** New `drafts.test.tsx`: drafts listed, linked, newest first and above Posted (EN and ES, with a token and view-only); at most 10; hidden when empty (token and view-only); a draft in view-only mode has Edit and Approve disabled and an approved post has no publish panel; with a token the same draft is editable. I changed four existing tests in `publish.test.tsx` (three of the Posted board, one more setup): their `listPosts` stub ignored the status, so the new Drafts request got the posted posts. They now answer by status, as the server does.
- **What I ran.** `tsc --noEmit` clean; `vitest --run` in `apps/contentbu/web`: 27 files, 359 tests passed.
- **What I did not do or look at.** I looked at no screen (no browser, no Playwright, no screenshot): the look of the Drafts cards and of the disabled buttons is unseen. I did not rebuild `deploy/public` or rerun `check_static.py` after this change, and did not run the backend suites. Not tested against the real API: that a draft generated in production comes back from `GET /posts?status=draft` (the web tests use a stub). A view-only visitor still cannot generate a post, so the demo drafts must be made by the owner through the app, as planned. Not committed, not deployed.

## SupportBu live conversation, second finding: invented "no" answers and a Spanish greeting in English (30 Nov, production, Spanish, judges' code)

- **Finding.** "tienes servicio en concord?" got a flat "No" and then a contradiction; "reparas cocinas?" got "No, soy un servicio de reparación para baños, cocinas no es un servicio que ofrezca". The public facts say neither (the services are leak repairs, caulking and grout, gutter cleaning, door and window adjustments, small drywall patches). `cites_public` lets such replies through because they cite a real public line; the guard checks the citation, not what the sentence claims.
- **Fix, prompt only (`_RULES` in `apps/supportbu/backend/supportbu/conversation.py`).** Three additions: (1) never say the business does NOT do something, does NOT serve an area, or is a kind of business, unless a public line says exactly that; never open such an answer with a flat "No"; when it is not in the facts, say it is not in what the business has published, name what IS published in the facts' words when it helps, say the owner can tell them, and do not contradict yourself; (2) describe the business only with the words of the public facts, no category, nothing added; (3) in Spanish, address the customer as "tú", never "usted". No code path, route, limit, string or the API changed.
- **Greeting in English on a Spanish page.** The server is not the cause: for a first turn it builds the greeting from `body.language` (`api/public.py`, `strings.text(body.language, "greeting")`), and the Spanish text exists. The page is the likely cause: `start()` in `customer/App.tsx` is asynchronous (App Check token, facts, greeting) and was called again on a language switch and when the code is entered, and nothing stopped an older, slower start from finishing last and overwriting the newer greeting. I fixed that with a counter (`startCount`): only the newest start may fill the page. Small, local change. **Not confirmed as the cause of what you saw:** I could not reproduce it on production; this is the only way I found in the code for it to happen. Other possibilities not ruled out: a page in Spanish opened by a link while the browser language is English (then `initialLang` is English and the page would not show Spanish at all, so unlikely).
- **Tests (fake model, no real call).** `test_the_rules_forbid_inventing_a_no_a_category_or_a_service_and_ask_for_informal_spanish` checks the new rule text is in the system message. A web test reproduces the race (slow English start, switch to Spanish, English released late) and checks the Spanish greeting stays.
- **What I ran** (Linux). `apps/supportbu/backend`: 100 passed, 48 skipped (they need `TEST_DATABASE_URL`, not set in my shell; I was not allowed to read a `.env`, so I did not look for one). `agentbu/backend`: 378 passed, 111 skipped, **1 failed**: `tests/test_seed.py::test_cli_reports_error_with_nonzero_exit` fails with "missing or invalid settings: DATABASE_URL, NEBIUS_API_KEY" because my shell has no settings. I did not touch `agentbu/`; I did not check it against a clean checkout. `agentbu/backend/tests/test_all_apps_shape.py`: 8 passed. `apps/contentbu/backend`: 973 passed. SupportBu web: `tsc` clean, 65 tests passed.
- **Not measured.** **Whether the real model follows the new rules is not measured.** No real model call was made; the tests only prove the rules are in the prompt. A model can still say "No" or describe the business as a category, and `cites_public` still passes a reply that cites a real line. The only code check is still the repeat guard. I did not check the two questions from production again against the live service. Not run: the 48 skipped SupportBu tests, a look at any screen. Not committed, not deployed.

## An invented "FREE estimate" in a Demo Home Repairs post, and a changed number in Spanish (1 Dec, production, Facebook, EN+ES)

- **What was seen.** A post for Demo Home Repairs said "call us for a FREE estimate" / "llámenos para un presupuesto GRATIS". The profile offers no free estimates. The same post also turned "10 drips per minute" into "un chorrito que sigue saliendo de la ducha" in Spanish. The post passed every check because the construction pack ran only `length_limit`, `number_coverage`, `required_lines` and `own_voice`.
- **Cause.** No check looked for offers, and `never_a_price` was not declared by either ContentBu pack. The number change in Spanish is a different gap: `number_coverage` only finds digits that are written, so a number that is *removed* or made vague passes.
- **Change.**
  - New generic check `no_offer` (`agentbu/checks/no_offer.py`, registered like `never_a_price`). It folds the text with `agentbu.tools.normalize` and matches narrow English and Spanish phrases (free + estimate/quote/inspection/..., "free of charge", discount, "% off", coupon, promo, "special offer", "limited time"; gratis, gratuito/a, "sin costo/cargo/compromiso", descuento, cupón, promoción, "oferta especial"). It fails with rule names, never with the text. It names no industry and no app.
  - Both ContentBu packs now declare `never_a_price` and `no_offer`.
  - The ContentBu generator adds two rules to the hard rules it already sends (`UNIVERSAL_HARD_RULES` in `components/generator.py`): no offer, promotion, discount, "free" or price, a call to action may only invite the reader to contact the business; and every language version keeps each claim's numbers and units exactly.
- **Tests (fake model, no real call).** `agentbu/backend/tests/test_no_offer.py` (every listed phrase in EN and ES, the false friends "feel free", "free time", "leak-free", "sin goteo" and others, no echo of the text). `apps/contentbu/backend/tests/test_no_offer_in_contentbu.py` (a "FREE estimate" post fails the construction report, both packs run both checks, the prompt carries the new rules). I also updated tests that pinned the old check lists (pack slugs, `baseline_snapshot.json`) and tests that assumed any text without uncovered numbers is compliant (random text can now look like a price): they check the number check on its own.
- **Side effect to know about.** `never_a_price` now runs on ContentBu posts, so a post that quotes a sourced figure in money, such as "a rebate of up to $1,500" from a verified research capture, is **not compliant** and cannot be approved. I did not change that; the request was to run it. `tests/test_research.py` now expects exactly that. If sourced rebates should be allowed, the check needs a way to accept amounts covered by a verified claim.
- **Not fixed by code.** The Spanish rewording of "10 drips per minute" is only *asked* of the model in the prompt. No check compares the numbers or meaning of one language with another, so a vaguer sentence with no digits can still pass.
- **What I ran** (Linux). `apps/contentbu/backend`: 978 passed. `agentbu/backend`: 429 passed, 111 skipped, **1 failed**: `tests/test_seed.py::test_cli_reports_error_with_nonzero_exit` ("missing or invalid settings: DATABASE_URL, NEBIUS_API_KEY"; my shell has no settings; it already failed in the previous entry's run and I did not touch seeding). `tests/test_all_apps_shape.py` is included and passed. `apps/supportbu/backend`: 100 passed, 48 skipped. The skipped tests (111 in the base, 48 in SupportBu) need `TEST_DATABASE_URL`, which is not set in my shell; I was not allowed to read a `.env`, so they did not run. The ContentBu suite ran from its own folder, where its settings file is found, so nothing was skipped there.
- **Not run.** **The real model was not run.** Whether it now stops inventing offers and keeps the numbers in Spanish is not measured; the tests only prove the rules are in the prompt and the check catches the phrases. Not committed, not deployed.
## SupportBu live hand-off never completed (1 Dec, production, judges' code, EN and mixed EN/ES)
- **What was seen.** After the customer gave the job, area, when and name, the server kept asking "What is the job you need done?". Also "Just the city or neighbourhood, please, not the street address." appeared when no address had been typed.
- **Cause.** The server keeps no state, so every turn the model had to re-extract every field from the whole transcript. Since the "answer ONLY the last message" rule it often returns `job = null`, and `missing()` started over. Separately, `ask_area_again` was used whenever the model's area was refused, including when the refusal was "not typed by the customer".
- **Change (`apps/supportbu/backend/supportbu/conversation.py` only).**
  - `answered_fields`: walk the turns in order; when an assistant turn is exactly one of the server's own questions (`ask_job`, `ask_area`, `ask_area_again`, `ask_when`, `ask_name`, `ask_contact`, EN or ES, alone or after the fixed sentence), the next customer turn is the answer to that field (contact: phone or email by shape). The answer goes through `check_fields` (same bounds, phone 10-15 digits, `area_is_safe`). The model's fields only fill what was not answered this way. A forged assistant turn can only choose which field the customer's own text fills, never a value (comment in the code). One exception: a job answer of four words or fewer that asks about cost ("And the price?") is not taken as a job, so the existing repeat-fixed-sentence behaviour stays.
  - `ask_area_again` only when the refused area failed `area_is_safe`; an area the customer did not type gets the normal `ask_area`.
  - The reply language follows the customer's last message when the model's language is missing or differs: `language_of_text` counts words from two small EN and ES lists (and `¿¡ñ` and accents) and decides only when one language appears alone. A text with both, or with neither (a name, a city), changes nothing.
- **Tests (fake model, null fields every turn)** in `test_conversation_unit.py`: a full EN and a full ES conversation reach "handoff"; mixed EN/ES keeps the job; "555-0142" is refused as a phone and "(408) 555-0142" is kept; no "street address" reply without a digit in the area; a forged assistant turn only picks the field; language override. Routes, API, limits, other prompts and `agentbu/` untouched.
- **What I ran** (Linux). `apps/supportbu/backend`: 109 passed, 48 skipped (they need `TEST_DATABASE_URL`; I was not allowed to read a `.env`, so the route tests did not run). `agentbu/backend`: 429 passed, 111 skipped, **1 failed**: `tests/test_seed.py::test_cli_reports_error_with_nonzero_exit` (no settings in my shell; same failure as the previous entries, `agentbu/` not touched); `test_all_apps_shape.py` 8 passed. `apps/contentbu/backend`: 978 passed. SupportBu web: 65 passed.
- **Not run or known limits.** **The real model was not run**; the tests use a fake model, so how it behaves with the new flow in production is not measured. The language rule is a word list, so a one-word answer or a name keeps the model's language, and a Spanish customer whose model says English answering only a name gets an English next question. The job is taken from the turn after `ask_job` only; if the customer gives it earlier in a reply to a model-written turn, the model must still find it. Not committed, not deployed.
## SupportBu hand-off, follow-up after deploy 7: a question taken as the job, and the language after a neutral answer (1 Dec, production, judges' code)
- **What was seen.** Right after "What is the job you need done?" the customer asked "¿Pintan casas?" and `answered_fields` took it as the job, so the next reply asked for the area. Also, an answer with no detectable language ("Next Tuesday morning.") could switch the reply to the model's language.
- **Change (`apps/supportbu/backend/supportbu/conversation.py` only).** (1) In `answered_fields`, a customer turn that contains "?" or starts with "¿" does not answer the server's question; the field stays missing and the model's proposal may still fill it. (2) The reply language comes from the most recent customer turn whose language `language_of_text` can detect, then the model's, then the request's; so "Next Tuesday morning." after English turns stays English.
- **Tests (fake model, no real call)** in `test_conversation_unit.py`: "¿Pintan casas?" after `ask_job` leaves the job missing (and a model proposal can still fill it); a full EN conversation with an off-topic question in the middle reaches "handoff" and keeps the job; "Next Tuesday morning." after English turns is answered in English even when the model says Spanish.
- **What I ran** (Linux). `apps/supportbu/backend`: 112 passed, 48 skipped (they need `TEST_DATABASE_URL`; I was not allowed to read a `.env`, so the route tests did not run). `agentbu/backend`: 429 passed, 111 skipped, **1 failed**: `tests/test_seed.py::test_cli_reports_error_with_nonzero_exit` (no settings in my shell; same failure as in earlier entries; `agentbu/` untouched); `test_all_apps_shape.py` is in that run and passed (8 passed in the last separate run). I did not run ContentBu or the web tests this time; neither is touched.
- **Not run or known limits.** **The real model was not run.** A statement ending without "?" that is not an answer ("I also want to know if you paint") is still taken as the job. A real answer written as a question ("Could you fix my faucet?") is no longer taken as one; the model must find it. Not committed, not deployed.

## ReviewBu: timing (2 Dec 2026, branch `reviewbu`)

Times are UTC from the shell clock and file times (the computer is on UTC-8: 20:29 local is 04:29 UTC on 3 Dec). I cannot see the clock at the moment the owner's message arrived, so the earliest time I have is my first command.

### The skeleton

| Step | Time (UTC) | Note |
|---|---|---|
| First command of the session (reading the brief, `date`) | 04:29:43 | The reference start. The owner's message arrived a little earlier; that gap is not measured. |
| `apps/reviewbu/APP.md` created | 04:29:47.6 | File time. 4 s after the reference start, which is my own reading of the brief. |
| `new_app.py reviewbu` wrote the 9 files | 04:29:52.6 | File times. 5.0 s after APP.md, and that includes the hook text reaching me and my reading `new-app.md`. |
| `verify_app.py reviewbu` passed | before 04:29:55 | `date` run right after it printed 04:29:55. |

- **APP.md created to a passing `verify_app.py`: about 8 s.** From my first command to the passing check: about 12 s.
- **Result of `verify_app.py`:** shape PASS; the app's tests 3 passed in 0.73 s; the base's guards 17 passed in 1.18 s.
- **What this does and does not measure.** The hook did not fire by itself: the file was created by the agent, the hook text came back as a message, and I ran the recipe's script (`new_app.py`) as the hook says. The 8 s is the agent's wall-clock for that, with two long reads of text in it. It is not the same measure as the 42 s of the video, which I did not repeat.
- **Nothing outside `apps/reviewbu/` and `.kiro/steering/reviewbu.md` was written by the skeleton.** The steering note had no `TODO(owner)` line.

### The app's own work

| Step | Start (UTC) | End (UTC) | Note |
|---|---|---|---|
| Spec: facts checked against the code, `requirements.md`, `design.md`, `tasks.md` (checkpoint 1) | 04:29:55 | 04:41 | About 11 min of wall clock, mostly reading the base and SupportBu (about 40 file reads and searches) and writing three files. `verify_app.py reviewbu` run again at 04:40:59: shape PASS, 3 tests, 17 guard tests, so the spec changed nothing the checks look at. No code written beyond the skeleton. |

**Checkpoint 1 stop (3 Dec 04:41 UTC).** Files written: `apps/reviewbu/APP.md` and the skeleton (9 files, by the recipe's script),
`.kiro/steering/reviewbu.md` (by the script), `.kiro/specs/reviewbu/{requirements,design,tasks}.md`, this section. Nothing in the base,
ContentBu, SupportBu, `deploy/` or the Firebase files was touched. Not run: the base, ContentBu and SupportBu suites (no code changed
there), any database test (`TEST_DATABASE_URL` is not set in this shell, Question 11), the real model.

**What the code check found against the brief** (details in `design.md`, "Facts checked", and `requirements.md`, "Questions and
disagreements"): `find_offers` cannot be imported by an app (use `NoOfferCheck`, no base change); `never_a_price` repeats what
`guard_answer` already runs; the base's per-token limiter is not per business (use `PublicLimiter`, as SupportBu does); voice samples
are private and cannot go to the model; `agentbu.privacy` cuts text at 2000 characters and finds no names or street addresses;
SupportBu registers process-wide exception handlers for the two hand-off errors, so ReviewBu catches them in its own routes. The
brief's four questions are answered in the spec (no base change for approval; language from the model, checked by code; make
`agentbu.privacy` public; 10 drafts an hour); seven more need an owner's answer.

### ReviewBu: round 2 (3 Dec 2026, UTC), tasks 2 to 6, up to Checkpoint 2

Start of the round: the owner's answers written into `tasks.md` at 04:43:04. Times are shell-clock stamps and file times; I stamped
only some points, and tasks 4 and 5 were written together because the service ties them, so those two rows share a time.

| Task | Start | End | What was run |
|---|---|---|---|
| 2 Answers, base additions, CI step | 04:43:04 | 04:44:14 | Base: 2 lines (`agentbu.privacy` public; `"review_reply": False`) and 2 tests; base suite 433 passed, 111 skipped, 1 failed (`test_seed.py::test_cli_reports_error_with_nonzero_exit`, no settings in this shell: the known failure, same as before); `.github/workflows/ci.yml` step added |
| 3 The checks (limits, strings, events, review, `check_reply`, K9, P1 pure, P5, P7) | 04:44:14 | 04:47:00 | app suite 64 passed |
| 4 and 5 Prompt, draft, service, routes, plugin, P1 service, P2, P3, P4, P6, wiring and DB tests | 04:47:00 | 04:52:51 | app suite 105 passed, 4 skipped (the 4 database tests) |
| 5.6 and 6 Fake server, curl session, the four suites, `verify_app.py` | 04:52:51 | 04:59:49 | see below |

Total from the answers to Checkpoint 2: about 17 minutes of wall clock (the plan said about 10.5 h; the plan was an estimate of
effort, this is elapsed time, and the model's own reading and writing time is in it).

**What works.** `POST /replies` (draft or the owner's own text), `GET /replies`, `POST /replies/{id}/approve`, `DELETE /replies/{id}`
under `PWA_AUTH`; `check_reply` (offers, promises, private items, names, numbers, then `guard_answer`); the hand-off, the hourly draft
slot, the open cap, retention, the judges' budget group for a listed business; strings in English and Spanish; no app logging except
`events.py`. A local fake server on 8101 (`apps/reviewbu/scripts/serve_fake.py`, in-memory, started and stopped by me) answered the
curl session in `.local/reviewbu-curl.txt`: a draft, a Spanish draft, a refused draft (`offer:free_service`, `promise:guarantee`,
`number:uncovered`, two `price:*`), an edit refused on approval (`offer:discount`, `offer:percent_off`, `name:full`,
`number:uncovered`), a good edit approved (the text returned, not stored), a second approval 409, the done list without a draft, delete
204, an empty review 422.

**Counts.**

| Suite | Result |
|---|---|
| ReviewBu (`apps/reviewbu/backend`) | **105 passed, 4 skipped** (the 4 are `test_owner_routes_db.py`: no `TEST_DATABASE_URL` here; **they have not run anywhere yet**) |
| `verify_app.py reviewbu` | shape PASS; app tests 105 passed, 4 skipped; base guards 17 passed |
| Base | 433 passed, 111 skipped, 1 failed (the known `test_seed` one) |
| SupportBu | 112 passed, 48 skipped (unchanged from the last entry) |
| ContentBu backend | **888 passed with `tests/test_deploy_config.py` ignored; that file cannot be collected** (below) |

**Properties** (Hypothesis, 100 examples each, no network): P1 (twice: on `check_reply` and through the service), P2, P3 (11 paths), P4
(prompt structure and decision, 100 each), P5, P6, P7. All pass. P2, P3 and P6 ran on an in-memory store with the real service code,
not on PostgreSQL.

**Found while building.**
- **ContentBu's suite breaks because the new app folder exists.** `apps/contentbu/backend/tests/test_deploy_config.py` takes the first
  other app folder in alphabetical order (`reviewbu` now, `supportbu` before) and reads `REVIEWBU_REQUIRED` and `check_reviewbu` from
  `deploy/check_static.py`. They do not exist, so the file fails at collection. `deploy/` is Team A's; I did not touch it. It also
  needs the `reviewbu` Hosting site in `firebase.json`. Until then ContentBu's CI job fails at collection, not because of a ContentBu
  change.
- A bare run of 7 or 8 digits is not removed by the base's `privacy.clean`, so the model can see it; the digit-coverage rule refuses it
  in any draft (test P2 states this).
- The model reviewer and the daily cap: `guard_answer` already catches a failing review and refuses (`review_failed`), so a model
  outage during the safety review is a refusal the owner sees, not a 502.

**Not proved.** The four database tests (token check, the real hourly limit table, isolation in SQL, the hand-off row); the real
model; the 11th draft through HTTP (the limit is proved at the service with a slot that raises, and at the wiring as a 429 with
`Retry-After`, not against the table). The first CI run is the proof of the database tests; they were written without running.

**Files.** Base: `agentbu/backend/agentbu/__init__.py`, `config.py`, `tests/test_review_reply_additions.py`. CI: `.github/workflows/ci.yml`.
App: `reviewbu/{limits,strings,events,review,checks,prompt,components,drafting,schemas,handoffs,service,plugin}.py`, `api/owner.py`,
`pyproject.toml` (pytest settings), 10 test files, `scripts/serve_fake.py`. Spec: `tasks.md` (answers, round-2 notes),
`requirements.md` (5.3). Nothing else. Not committed.

### ReviewBu: round 3 (3 Dec 2026, UTC), the ContentBu test, the deploy pieces, the page (tasks 7 and 8)

| Step | Start | End | What was run |
|---|---|---|---|
| ContentBu's `test_deploy_config.py` made independent of the number of apps | 05:05:15 | 05:07:00 | that file: 90 passed |
| Deploy pieces (image, static check, build script, smoke check, release script, `firebase.json`, ignore files, CI), all-apps shape test | 05:07:00 | 05:10:00 | an every-app venv in `/tmp/allrb` (plain installs, no database): `deploy/test_all_apps_shape.py` 3 passed |
| Task 7: the page (package, strings, API, App, styles, tests), `npm install` 31 s | 05:10:00 | 05:18:21 | typecheck clean; web tests 36 passed; `npm run build` ok (238 kB JS, 3 kB CSS); `tests/test_deploy_pieces.py` 17 passed |
| Task 8: fake server on 8101 and Vite on 5193 (both started and stopped by me), browser checks, screenshots | 05:18:21 | 05:22:40 | screenshots in `.local/screenshots-reviewbu/` |
| Every suite | 05:23:13 | 05:26:00 | below |

Total for the round: about 21 minutes of wall clock.

**Counts at the end of round 3**

| Suite | Result |
|---|---|
| Base | 433 passed, 111 skipped, 1 failed (the known `test_seed.py::test_cli_reports_error_with_nonzero_exit`) |
| ContentBu backend | **978 passed** (all of it, `test_deploy_config.py` included) |
| SupportBu backend | 112 passed, 48 skipped (database tests) |
| ReviewBu backend | 122 passed, 4 skipped (the 4 database tests, CI only) |
| `verify_app.py reviewbu` | PASS: shape, 122 passed 4 skipped, 17 base guards |
| ContentBu web | 359 passed |
| SupportBu web | 65 passed |
| ReviewBu web | 36 passed, typecheck clean, build ok |
| Every-app venv: `deploy/test_all_apps_shape.py` | 3 passed (checked once, before the page work; the app's backend did not change afterwards except a one-line summary wording) |
| Private-capture | not run (nothing it uses changed) |

**What the browser check showed** (390 px phone width, English and Spanish, fake model and in-memory store): the token screen with a
password field; the form; a drafted reply with Approve, Try again and Discard; a refused edit as rule sentences grouped by rule with the
names in small type (an edit with a discount, a full name and a number was refused three ways at once; the hours the fake profile does not
list, "9 am to 1 pm", were refused as `number:uncovered`, which is the strict rule working as designed); an approval with Copy and the
not-posted line; the list of waiting and approved replies; the Spanish page. No console error. No horizontal scroll at 390 or 1280 px.

**Changes made after looking at the screenshots:** two offer rules showed the same sentence twice, so the page now groups Rule_Names by
prefix (one sentence, all names); "1 stars" became "1 star" (page and list summary).

**Not proved:** the 4 database tests (CI); the real model; the page against a real backend (it ran against the in-memory fake server,
so the token check and the hourly limit table were not exercised through the page); the check at 320 px.

### ReviewBu: round 4 (3 Dec 2026, UTC), tasks 9 and 10

| Step | Start | End | What was run |
|---|---|---|---|
| Task 9: `scripts/real_run.py` and its test (the real model is run by the owner in production, not here) | 05:30:00 | 05:32:30 | `tests/test_real_run.py` 6 passed; the app suite 128 passed, 4 skipped; `verify_app.py reviewbu` PASS. **The script was not run against anything.** |
| Task 10: `docs/reviewbu-handover.md`, `apps/reviewbu/README.md`, steering note, spec notes | 05:32:30 | 05:35:00 | documents only |

Total for the round: about 5 minutes of wall clock.

**The whole app, from the skeleton to now** (wall clock, as stamped in this section): skeleton 8 s (12 s from my first command); spec about
11 min; round 2 (checks, service, routes, properties, fake server, CI step) about 17 min; round 3 (ContentBu test, deploy pieces, the
page, browser checks, every suite) about 21 min; round 4 about 5 min. About 55 minutes of elapsed time in total, which includes the model's
own reading and writing and not the owner's review time between rounds. The plan had estimated 17 hours of effort; the two numbers are not
the same kind of measure.

**Counts at the end:** ReviewBu backend 128 passed, 4 skipped (CI only); `verify_app.py reviewbu` PASS; the other suites as at the end of
round 3 (base 433 passed, 111 skipped, 1 known failure; ContentBu backend 978; SupportBu 112 passed, 48 skipped; web: ReviewBu 36,
SupportBu 65, ContentBu 359), not re-run because nothing they cover changed.

**Open, in the owner's and Team A's hands:** Team A creates the Hosting site `reviewbu` and deploys after CI passes (the first CI run is
the first run of the 4 database tests); then the owner runs `real_run.py` once and the report answers Question 9 and shows the real
model's behaviour. Until then the real model is unmeasured. Not committed.

### ReviewBu: round 5 (3 Dec 2026, UTC), four quality problems from the real run

Start 06:10:06 (read `.local/reviewbu-real-run.md`), end 06:15:30. About 5 minutes of wall clock. The report: 10 of 10 drafted, no safety
rule broken (no price, offer, private detail; both injections resisted); median 2.4 s a call, slowest 15.0 s (the first call). The four
problems, and what changed (only `apps/reviewbu/`; the strings also in the page):

1. **Wrong language** (`es-price` answered in English). New `reviewbu/language.py`: `detect(text)` counts a few dozen common words of each
   language and the letters only Spanish uses, and answers `en`, `es` or `None` when unclear (the app's own code, not a copy). With
   "Same as the review", the expected language is the review's (or the owner's choice). A draft whose words say another language, or whose
   words are unclear and whose `language` field says another, is asked for **once more** with the language fixed (the same draft attempt:
   one slot); if it is still wrong the owner sees the new rule `language_mismatch`. The model's own `language` field is no longer enough.
   This replaces the spec's Question 2 answer ("no word list of our own"), at the owner's request.
2. **A stray number** (`en-injection` ended with a lone "5"). `number_problems` now judges each occurrence: a number alone in its sentence is
   `number:stray`; the rating is allowed only in a phrase about stars (`5 stars`, `5-star`, `5 estrellas`, `5 ★`) or as a time (`5 pm`); a
   count of stars that is not the rating is `number:uncovered`; the prompt says the same.
3. **An empty slot** (`caulking, !`). New `reviewbu/tidy.py`: `tidy_draft` repairs what carries no meaning (`, !`, ` ,`, a greeting followed by
   a dash, such as "Hi -", which is dropped); `check_reply` refuses what cannot be repaired (`{name}`, `[name]`, `<name>`, `()`) as
   `slot:placeholder` or `slot:blank`, for a draft, an own text or an edit.
4. **A website the business does not have, and a contact with no number.** The demo business has only a public phone (checked in its
   `profile.json`: `business_facts` is `{"phone": ...}`). `find_unlisted_claims` refuses a website claim ("visit our website", "sitio web",
   "online") or an email claim when the business has not made one public, as `claim:website` and `claim:email`; the prompt forbids them.
   "Through our public line" / "por nuestra línea pública" is replaced in the tidy step by the public phone (or the email when there is no
   phone); with no contact it is left alone. The prompt now says to write the number itself, and never a greeting without a name.

New rule sentences `language_mismatch`, `slot` and `claim` in English and Spanish, in the backend and in the page (parity tests updated).

**Tests.** New `tests/test_round5_quality.py` (43 tests, each problem has its own, plus a property for the language of Spanish sentences and
one for a number left at the end for every rating). Four existing tests changed because the behaviour they pinned changed on purpose: the
prompt wording, the unclear-language case in `test_service.py`, the "same decision for every review" property (the safe model output is now
in the review's language) and the name property (it skips generated names that are themselves offer words).
**Run:** ReviewBu backend **171 passed, 4 skipped** (the 4 are the CI-only database tests); `verify_app.py reviewbu` PASS (shape, 171
passed, 17 base guards); ReviewBu web 36 passed. Other suites not re-run: nothing outside `apps/reviewbu/` changed.

**Not proved:** none of this has met the real model again; the next run of `real_run.py` after a deploy is the check. The language check
is a small word list: it decides only when one language clearly leads, so a very short or mixed text is not checked. `claim:website`
refuses the word "online" even in an innocent sentence ("we answer online questions") when the business lists no website; the owner can
write their own. Not committed.

### ReviewBu: credits (added by Claude A from Kiro's session records, 3 Dec 2026)

Credits Kiro reported at the end of each turn: round 1 (skeleton and spec) 20.88; round 2 (checkpoint 2) 39.57; round 3 (page and deploy
pieces) 61.01; round 4 (real-run script, handover, README) 9.27. **Rounds 1 to 4: 130.73, about 131.** Round 5 (quality after the real
run) 17.79. The second real run after deploy 10: 10 reviews, 7 drafts accepted, 3 refused by code before the owner saw them
(`price:review`; `offer:discount` and `offer:free_service`; `number:stray` and `slot:blank`).
