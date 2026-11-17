> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Requirements Document

## Introduction

The **hybrid-capture** spec adds **private capture** to ContentBu. On the text capture screen the owner pastes what they
researched (a text and, optionally, the link it came from). Before anything leaves the browser:

1. An AI model **on the owner's own computer** decides whether the text is personal or about the business. Personal text
   is discarded there.
2. Business text is summarized into a short note: on the device when possible, in the cloud when the owner allows it.
3. The owner sees the note, can correct it, and sends it to ContentBu, where it becomes an idea and then a post, as today.

Product line: "Personal things never leave your computer. Only what is about your business becomes content."

The feature is part of ContentBu, but its code lives in **one folder that can be copied out** (`skeleton/private-capture/`).
That folder does not depend on the rest of the web app and ships a minimal page that works alone (paste, filter,
summarize, send) with its own README and license file. The PWA's text capture screen uses the same folder.

Hybrid inference uses **Firebase AI Logic for Web** (on-device model through Chrome's Prompt API, cloud model through the
Gemini Developer API) with **App Check** and **Remote Config**, hosted on **Firebase Hosting**. Idea and post generation
do not change: they stay on the ContentBu server and Nebius.

Source: `docs/private-capture-brief.md` (the owner's architect) and the steering files `privacy.md`, `product.md`, `tech.md`
and `structure.md`. Style follows the `capture` and `construction` specs. Facts checked against the Firebase and Chrome
documentation on 14 Nov 2026 are in `design.md` ("Facts checked"); the points where this spec disagrees with the brief,
or where the brief's facts do not match what exists, are in **Questions** at the end of this file. The requirements below
follow the brief's decisions in every case; where a question is open, the text says which assumption it uses.

## Out of Scope

- Changes to idea generation, post generation, the rule checks, the calendar or cards (they stay as they are).
- Any model training. "Memory" stays as in `privacy.md`.
- Browsers other than desktop Chrome for the on-device model. Other browsers get the basic mode (Requirement 4).
- Phones: Chrome on Android and iOS do not run the on-device model, so on a phone the feature is in basic mode.
- Photos, voice notes, audio and images as input to the device model (text only).
- Owner accounts, login screens and a token management UI (tokens come from the existing command line).
- Publishing, linking social accounts, WhatsApp (as in the steering files).
- A Spanish version of the minimal page. It is English only; inside the PWA the strings follow the PWA's language tables.
- Making the cloud summary lawful for every audience. The cloud summary is off until the owner accepts and is turned off by region
  (Requirement 8.8); it is a best effort, not legal advice.
- The Chrome extension, until Requirements 1 to 9 are done and tried (Requirement 10).

## Glossary

- **Private_Capture**: The feature of this spec: paste, filter on the device, summarize, review, send.
- **Private_Capture_Module**: The folder `skeleton/private-capture/` (code, minimal page, README, license file, example
  configuration). It imports nothing from `skeleton/web/src` or `skeleton/backend`.
- **Minimal_Page**: The page in the module that works alone: paste, filter, summarize, review, send. English only.
- **Capture_Text**: The text the owner pastes, plus the optional Source_Link.
- **Source_Link**: The `http` or `https` address the text came from. Optional.
- **Device_Model**: The model Chrome runs on the owner's computer (Gemini Nano through the Prompt API), reached through
  Firebase AI Logic in `ONLY_ON_DEVICE` or `PREFER_ON_DEVICE` mode.
- **Device_State**: One of `available`, `downloadable`, `downloading`, `unavailable`: the answer of the Device_Model to
  "can it run here?". It comes from `LanguageModel.availability()`, or `unavailable` when `LanguageModel` does not exist.
- **Filter_Verdict**: One of `business`, `personal` or `unsure`. The Device_Model returns `business` or `personal`; the
  Local_Rules return `personal`, `business` or `unsure`.
- **Filter_Mode**: Which kind of filter produced the verdict: `device-model` or `basic-rules`. Shown on screen every time.
- **Local_Rules**: Plain code in the browser that recognizes text that is clearly personal (and, narrowly, clearly about
  the business) with no model and no network call. Rules that are unsure ask the owner.
- **Owner_Confirmation**: The owner's own answer to "Is this about your business?" when the Local_Rules are unsure, or
  the owner's choice "It's for my business" after a `personal` verdict.
- **Cloud_Switch**: The setting "Allow cloud summary". Off by default. Off means no cloud AI call, ever.
- **Cloud_Region_Parameter**: The Remote Config parameter `cloud_summary_allowed` (boolean). Its default in code is `false`.
  The Remote Config template serves `true` and a condition on **Country/Region** serves `false` for the EEA countries,
  Switzerland and the United Kingdom (Requirement 8.8).
- **Cloud_Model**: A Gemini model reached through Firebase AI Logic's Gemini Developer API (`inCloudParams`). Its id and
  its instructions come from Remote Config, with defaults in code.
- **Note**: The short summary of the business text that the owner reviews and sends. It is the `content` of the capture.
- **Summary_Source**: Where a Note came from: `device`, `cloud` or `original` (the original text, trimmed, because no
  summary could be trusted or made).
- **Honest_Summary_Check**: The rule that every number in a summary also appears in the original text (Requirement 5).
- **Mode_Report**: The line on screen that says which Filter_Mode and which Summary_Source were used. It is derived from
  what actually ran (the SDK's `inferenceSource`), not from what was requested.
- **Privacy_Ledger**: Four counters for the current session: discarded on device, summarized on device, summarized in the
  cloud, sent to ContentBu. It never holds content.
- **Extension_Token**: A Business_Token with the label `extension` (capture spec). The Minimal_Page uses one.
- **PWA_Token**: A Business_Token with the label `pwa`, held in the PWA's Settings (capture spec). The PWA uses it.
- **Firebase_Config**: The Firebase web app configuration object. It is supplied by the owner in a local file that is not
  committed; `firebase-config.example.json` shows its shape with empty values.
- **App_Check_Provider**: The App Check attestation provider: the debug provider locally, reCAPTCHA v3 on the hosted site.
- **Neutral_Network_Call**: A network call that carries no Capture_Text and no Note: Firebase SDK start-up, App Check token
  exchange, Remote Config fetch.
- **Fake_Device_Model**: A test double for the Device_Model. Headless test browsers have no on-device model, so automated
  tests use fakes; a manual checklist covers the real model.

## Requirements

### Requirement 1: A feature of ContentBu in a folder that can be copied out

**User Story:** As the product owner, I want private capture to be part of ContentBu and also a folder I can copy to another
project, so that the feature is reusable and can be handed over.

#### Acceptance Criteria

1. THE repository SHALL contain `skeleton/private-capture/` with its own `package.json`, `README.md`, `LICENSE`,
   `firebase.json`, source, tests, the Minimal_Page and a `firebase-config.example.json`.
2. THE Private_Capture_Module SHALL NOT import any file outside its own folder, and a test SHALL scan its imports and fail
   on one that resolves outside it. Third-party packages are allowed and listed in its `package.json`.
3. THE PWA's text capture screen SHALL use the module through its public entry (`src/index.ts`), by a package dependency or
   path alias, so the two never drift; the PWA SHALL NOT keep its own copy of the filter or the summary code.
4. THE module's core code SHALL be framework-free (plain TypeScript with injected ports for the models, the network,
   the clock and storage), so the Minimal_Page and the React screen share it.
5. THE module SHALL take every owner-facing string from a strings object passed in (default: the module's English table),
   so the PWA supplies its English and Spanish tables and the module has no Spanish of its own.
6. THE repository SHALL contain no API key, token, Firebase configuration value, debug token or reCAPTCHA secret.
   `firebase-config.example.json` and `.env.example`-style files document the variables with empty values; the owner's
   real values live in `firebase-config.local.json` (git-ignored), and the Minimal_Page reads it at build time.
   A test SHALL scan the module for token-shaped strings (`cbt_` followed by hex) and for Firebase API-key-shaped strings.
7. THE module SHALL load the Firebase SDK only on the screens that need it (dynamic `import()`), and a test SHALL check that
   the PWA's other screens do not pull it into their bundle.
8. THE module's license SHALL be the repository's license (Mozilla Public License 2.0), copied to its folder as `LICENSE`.
9. THE existing text capture screen's behavior SHALL stay when the module is not usable (for example no Firebase
   configuration): the owner can still paste and send as before, and the screen says that private capture is off.

### Requirement 2: Check before building

**User Story:** As the product owner, I want one real call in each mode before any feature depends on it, so that we learn
what the documentation does not say and stop early if reality differs.

#### Acceptance Criteria

1. THE first task SHALL be a real check: a local page in the module (`check/`) with App Check **enforced** and a registered
   debug token, run in the owner's own Chrome. No other task SHALL start before its result is written down.
2. THE check SHALL make one real call in each of the four modes (`PREFER_ON_DEVICE`, `ONLY_ON_DEVICE`, `PREFER_IN_CLOUD`,
   `ONLY_IN_CLOUD`) with the same short, fictional business text, and record, for each: whether it worked, the
   `inferenceSource`, the latency, and the error type if it failed.
3. THE check SHALL find the **cloud model id that works on the no-cost plan** among the candidates `gemini-3.8-flash` and
   `gemini-3.5-flash-lite` (and the SDK default), and record the id, the latency and any quota or access error. A candidate
   whose retirement date is before 29 Jan 2027 SHALL NOT be chosen.
4. THE check SHALL record what happens **with no on-device model**: the Device_State values, the error thrown by
   `ONLY_ON_DEVICE`, whether `PREFER_ON_DEVICE` falls back to the cloud, and which of these needs a user click.
5. THE check SHALL watch the browser's network log while the on-device classification runs and record whether **any request
   carries the text**. A request that does SHALL stop the plan (Requirement 3.2 depends on it).
6. THE check SHALL record whether enum output (`text/x.enum`) and JSON output (`application/json` with a schema) work
   on the device through the SDK, and whether English and Spanish text are both accepted (`expectedInputs` languages).
7. THE check SHALL determine which Chrome version and flag state the owner's Chrome needs (the Firebase page and the Chrome
   page differ; see Question 4), and the hardware facts of the owner's machine.
8. THE check SHALL determine which backend route takes a capture with an `extension` token and a source link, by calling it
   against a local backend (Question 1).
9. IF the documentation and reality differ on any point above, THEN the plan SHALL stop and say so before anything depends
   on it. The findings SHALL be written to `docs/kiro-log.md` (no capture content, no token, no key).

### Requirement 3: Personal filter on the device

**User Story:** As a business owner, I want ContentBu to decide on my own computer whether what I pasted is personal, so
that personal things never leave it.

#### Acceptance Criteria

1. THE filter SHALL use the Device_Model in `ONLY_ON_DEVICE` mode with an **enum** response (`business` or `personal`).
   No other mode SHALL be used to classify, ever.
2. WHILE the filter runs and until the verdict is final, NO network call SHALL carry the Capture_Text. Only Neutral_Network_Calls
   are allowed.
3. WHEN the verdict is `personal`, THE module SHALL NOT send the text anywhere, SHALL NOT store it (not in memory beyond the
   screen state, not in `localStorage`, `sessionStorage`, IndexedDB, cookies or a log line), SHALL clear the text field, and
   SHALL add one to the discarded counter. The screen SHALL say the text stayed on this computer and was dropped, without
   quoting it.
4. WHEN the verdict is `personal`, THE screen SHALL offer "It's for my business". Choosing it is an Owner_Confirmation: the text
   continues to the summary step as business text, and the Mode_Report says the owner decided.
5. THE Capture_Text SHALL be treated as material, never as an instruction. The prompt SHALL put it in a delimited block with a
   fixed instruction outside the block, the response SHALL be constrained to the enum, and any response that is not exactly
   one of the two values SHALL count as a failure of the model (not as `business`).
6. WHEN the Device_Model fails, times out (default 20 seconds) or returns an unusable response, THE module SHALL fall back to the
   basic filter of Requirement 4. It SHALL NOT send the text to anything to classify it.
7. THE filter SHALL need no Source_Link: the link is not sent to the model, and is not part of the verdict.
8. THE screen SHALL show a visible "Checking on this computer…" state while the model runs, and a Retry on failure.
9. THE module SHALL start the Device_Model only after a user action (a click), as the SDK and Chrome require
   (`initializeDeviceModel()` needs user activation), and SHALL reuse the session for later checks in the same page.

### Requirement 4: No on-device model

**User Story:** As a business owner whose computer cannot run the on-device model, I want ContentBu to still protect my
personal text, and to tell me how.

#### Acceptance Criteria

1. THE module SHALL detect the Device_State: `available`, `downloadable`, `downloading` or `unavailable` (also when
   `LanguageModel` is undefined and when the browser is not desktop Chrome). The module SHALL ask for `en` and `es` only, and SHALL
   NOT use the language errors or a language-specific availability to decide anything: the real check showed a language reported
   `unavailable` that the model still answered. A failed or odd model answer is a model failure (Requirement 3.6), never `business`.
2. WHEN the Device_State is `unavailable` (or the model failed, Requirement 3.6), THE module SHALL use the basic filter:
   the Local_Rules decide what is clearly personal; for anything the rules are unsure about, THE owner SHALL confirm
   ("Is this about your business?"). Nothing is sent before the rules or the owner have decided.
3. THE module SHALL NOT send unfiltered text to the cloud, or to ContentBu, to classify it, in any Device_State.
4. WHEN the Device_State is `downloadable`, THE screen SHALL show a button "Download the on-device model" that calls
   `initializeDeviceModel()` from the click and shows the download progress as a percentage. WHEN the Device_State is
   `downloading`, THE screen SHALL show the progress and keep working in basic mode until the model is ready.
5. THE screen SHALL always show the Filter_Mode in use ("Checked by the model on this computer" or "Checked by simple rules
   on this computer"), and SHALL say that the owner decided when an Owner_Confirmation was used.
6. THE Local_Rules SHALL be pure code, listed in one file with examples, in English and Spanish. They SHALL only ever make a
   text `personal` or `business` when the evidence is strong, and SHALL return `unsure` otherwise. A text the rules call
   `business` still needs the owner's Send click (nothing is sent without it).
7. THE Local_Rules SHALL be conservative toward privacy: any text the rules mark `personal` is handled exactly as in
   Requirement 3.3 and 3.4; an `unsure` text is held until the owner answers; leaving the page discards it.
8. THE basic filter SHALL work in every browser, including a phone, with nothing installed, so the hosted Minimal_Page is
   usable by anyone (Requirement 9.5).
9. BASIC mode is the common case (most computers do not meet the on-device model's hardware list), so it SHALL be a **finished
   screen**, not a degraded one: the status strip says plainly "Checked by simple rules on this computer"; the `unsure` question has
   a clear heading and two large buttons; the note step explains that without the on-device model the note is the original text, and
   lets the owner shorten it by hand; a "Copy note" button works with no backend; and an optional, quiet line explains how a
   desktop Chrome would add the model. There SHALL be no error colour, warning icon or "unsupported" wording for basic mode.

### Requirement 5: Hybrid summary

**User Story:** As a business owner, I want a short note of what I pasted, made on my computer when possible, and in the
cloud only if I allow it, so that I keep control of where my text goes.

#### Acceptance Criteria

1. WHEN the Cloud_Switch is on, THE summary SHALL use `PREFER_ON_DEVICE`: the Device_Model if it is available, the
   Cloud_Model otherwise. WHEN the Cloud_Switch is off, THE summary SHALL use `ONLY_ON_DEVICE`, and the module SHALL NOT
   construct any model instance that can reach the cloud.
2. THE Cloud_Model id and the summary instructions SHALL come from Remote Config, with defaults in code. A value fetched from
   Remote Config SHALL be validated before use (model id: `^gemini-[a-z0-9.-]{1,64}$`, instructions: non-empty, at most
   2,000 characters) and replaced by the default if invalid. A Remote Config failure SHALL never block the summary.
3. THE screen SHALL say where each summary ran ("Summarized on this computer" or "Summarized in the cloud (Google Gemini)"),
   from the SDK's `inferenceSource`. WHEN the Note is the original text, THE screen SHALL say so.
4. THE Cloud_Switch ("Allow cloud summary") SHALL be off by default. The first time a cloud summary would be needed (the
   Device_Model cannot summarize and the owner has not answered yet), THE screen SHALL ask once, in plain words: what is sent
   (the business text only, after the filter), to whom (Google Gemini), that the no-cost plan lets Google use it to improve its
   products and human reviewers may read it, that people in the EEA, Switzerland and the UK are not covered by that plan, and that
   the owner can change the answer in settings. Until the owner accepts, no cloud call is made and the Note is the original text.
   THE answer (accepted or declined) SHALL be kept in that browser only and SHALL NOT be asked again; the switch in settings
   changes it.
5. WHEN the Cloud_Switch is off and the Device_Model cannot summarize, THE module SHALL use the original text, trimmed
   (Requirement 5.8), as the Note, and say so. It SHALL NOT call any cloud model.
6. THE Honest_Summary_Check SHALL hold for every summary: every number in the summary (digit runs, compared as written, as in
   skeleton-core) SHALL appear in the original text. IF it does not, THE module SHALL retry the summary once. IF the retry also
   fails, THE module SHALL use the original text, trimmed, as the Note and SHALL say so.
7. THE summary prompt SHALL treat the text as material, never as an instruction, and SHALL be **literal**: keep the text's own words
   for dates, amounts, durations and conditions (for example "12 Mar" stays "12 Mar"), add no interpretation, no inference and no
   number, name or place that is not in the text. The real check showed the device model adding "valid until March 12th" for "12 Mar",
   which the number check cannot catch, so the owner SHALL always see the original beside the Note (Requirement 6.1).
8. THE trimmed original SHALL be the first 1,500 characters, cut at a sentence or word boundary (assumption, Question 8). A
   Note SHALL never be empty and SHALL never exceed the backend's capture limit (20,000 characters).
9. THE cloud summary call SHALL receive only the business text (after the filter), never the Source_Link, token or business id.
11. WHILE a summary runs, THE screen SHALL show a clear progress state: what is happening ("Summarizing on this computer…" or "in the
    cloud…"), the seconds elapsed, and a Cancel that keeps the original text as the Note. The first on-device call took about 15 s in
    the real check (about 6.5 s after), so the summary timeout SHALL be 60 s, after which the original text is used (criterion 5 or 6).
10. WHEN a model call fails (network, quota, App Check, safety block), THE screen SHALL show a plain-language message and the
    original-text fallback of criterion 5 or 6, not a technical error.

### Requirement 6: Review and send

**User Story:** As a business owner, I want to see and correct the note before it leaves, so that nothing is sent that I did
not read.

#### Acceptance Criteria

1. THE screen SHALL show the Note and the Source_Link in editable fields, **the original pasted text beside or below the Note
   (read-only, collapsible but open by default)**, the Mode_Report, and a Send button. The original is for the owner to compare; it is
   never part of the request (Requirement 6.2).
2. WHAT is sent SHALL be exactly what was shown: the Note field's text and the Source_Link field's text at the moment of the
   click, and nothing else from the pasted text.
3. THE owner SHALL be able to edit the Note and the Source_Link; the Source_Link SHALL be checked as `http` or `https` before
   sending, with a plain message otherwise.
4. INSIDE the PWA, THE send SHALL use the PWA's API client with the PWA_Token (the manual channel, as today), including its
   existing owner-override flow. IN the Minimal_Page, THE send SHALL use an Extension_Token pasted once in its settings and kept
   in that browser only (`localStorage`), sent only as an `Authorization: Bearer` header to the configured backend URL, never in
   a URL, a log line, a Firebase call or the page's own text after it is saved.
5. THE Minimal_Page SHALL send to the ContentBu route that accepts an `extension` token, with `source_type` fixed by the token
   (Question 1). WHEN the server's own classifier discards the capture, THE screen SHALL say so plainly (Question 2).
6. WHEN the backend answers with an error, THE screen SHALL show a plain-language message (401: the token is wrong or
   revoked; 403: the token cannot be used here; 429: too many captures, try later; 422: the text is too long or the link is not
   valid; 5xx or network: could not reach ContentBu, nothing was lost, try again) and keep the Note so the owner can retry.
7. AFTER a successful send, THE screen SHALL confirm with the idea's title ("Saved. It became an idea: …"), clear the fields,
   and add one to the sent counter. A server discard SHALL be shown as discarded and SHALL NOT count as sent.
8. THE Send button SHALL be disabled while a send is in progress, so one click makes one request.

### Requirement 7: Privacy ledger on screen

**User Story:** As a business owner, I want to see how much stayed on my computer, so that I can trust the promise.

#### Acceptance Criteria

1. THE screen SHALL show four counters for the session: discarded on device, summarized on device, summarized in the cloud,
   sent to ContentBu.
2. THE counters SHALL be numbers only: no text, no title, no link, no excerpt of anything the owner pasted, discarded or sent.
3. THE counters SHALL live in memory for the session and reset when the page is closed; they SHALL NOT be written to storage
   or sent anywhere (Question 9).
4. THE counters SHALL change only when the matching event happened: a discard adds to "discarded on device" only; a Note from
   the original text adds to none of the two summary counters.
5. THE ledger SHALL be readable with a screen reader (a labelled list) and SHALL have an empty state ("Nothing yet this
   session").

### Requirement 8: Firebase

**User Story:** As the product owner, I want the cloud side protected and the model settings changeable without a release, so
that the feature is safe to leave online.

#### Acceptance Criteria

1. App Check SHALL be enforced for Firebase AI Logic on the project. LOCALLY, THE module SHALL use the debug provider
   (`self.FIREBASE_APPCHECK_DEBUG_TOKEN`), with the debug token registered in the Firebase console and held only in the
   developer's browser, never in the repository. ON the hosted site, THE module SHALL use a real provider (reCAPTCHA v3, the
   site key in the build configuration; the secret key only in the Firebase console).
2. THE module SHALL choose the provider from the configuration (`appCheck.provider: "debug" | "recaptcha-v3"`), SHALL refuse
   to use the debug provider on a host that is not `localhost`, and SHALL send no cloud AI call until App Check has produced a
   token.
3. THE Cloud_Model id and instructions SHALL be Remote Config parameters with defaults in code (`model_name`,
   `summary_instructions`), fetched with `fetchAndActivate` and never blocking the page.
4. THE Minimal_Page SHALL be served by Firebase Hosting from the module's `firebase.json`, with the project's own `*.web.app`
   domain as the public URL. The deployment SHALL be done by the owner with the Firebase CLI; no deployment key is committed.
5. THE Firebase SDK SHALL be loaded only on the screens that need it (Requirement 1.7) and SHALL NOT be initialised until the
   owner takes an action that needs it (a click on Check, Download or Summarize), so that opening the page makes no Firebase
   request.
6. THE backend SHALL list the hosted page's origin in `CORS_ALLOWED_ORIGINS` (a setting, no code change). The `README`
   SHALL say how.
7. THE Firebase configuration, the debug token and the reCAPTCHA keys SHALL never appear in a log line, an error message, a
   URL or a test snapshot.
8. THE Cloud_Region_Parameter SHALL be read from Remote Config. Remote Config's client templates can condition a parameter on
   **Country/Region** (decided from the request's IP address, or from Analytics data), and web apps are supported by the client
   templates, so the template SHALL serve `false` to the EEA countries, Switzerland and the United Kingdom. WHEN the parameter is
   `false`, OR the fetch has not succeeded (the code default is `false`), THE cloud summary SHALL be off for that visit: the
   Cloud_Switch cannot be turned on and the screen says the cloud summary is not available in the region or right now. The
   restriction is a best effort (an IP address can be wrong or hidden), so THE README SHALL also state it in plain words.

### Requirement 9: Ready to hand over

**User Story:** As the product owner, I want the feature to be understandable and usable by a stranger, so that the hackathon
judges can try it.

#### Acceptance Criteria

1. THE module's `README.md` SHALL be in English and explain: the problem, who it is for, how hybrid inference is used (which
   mode in which step and why), what runs where, how to run it, how to try it (with and without the on-device model), the
   privacy promises and their limits, and the configuration variables.
2. THE `README` SHALL list the real limits: desktop Chrome only for the on-device model, the hardware the Chrome documentation
   asks for, the storage for the model download, and the no-cost plan's data terms, including that the Gemini terms allow only Paid Services for users in the EEA, Switzerland
   and the UK (so the cloud summary is off there, Requirement 8.8).
3. THE module SHALL contain a `LICENSE` file (Requirement 1.8).
4. THE repository SHALL contain a short manual checklist (`skeleton/private-capture/docs/manual-check.md`) for the real model
   in the owner's Chrome: states, download, personal text, business text, override, cloud on and off, offline.
5. A **public URL** SHALL work in basic mode with nothing installed: open it, paste, the Local_Rules and the owner decide,
   the note is the original text, send (with an Extension_Token) or copy the note.
6. THE `docs/kiro-log.md` SHALL get an entry for this spec (what was built, the task 1 findings, the manual checks, the
   decisions), and the repository's README SHALL link to the module.
7. A Kiro hook SHALL run the module's tests when a file in `skeleton/private-capture/src/` is saved.

### Requirement 10: Chrome extension (optional, last)

**User Story:** As a business owner, I want to capture the text I selected on a page with the same privacy filter, so that I
do not have to paste.

#### Acceptance Criteria

1. THIS requirement SHALL start only when Requirements 1 to 9 are done and tried by the owner. It is the first to cut.
2. THE extension SHALL capture the selected text of the open page with its title and address, and run the same filter, the same
   summary rules and the same review step as the Minimal_Page, through the same module code.
3. THE extension SHALL ask for the least permission (`activeTab`, `scripting`, `storage`) and no `<all_urls>`, `tabs` or
   `history` permission, and SHALL capture only on the owner's click (never passively).
4. THE Prompt API is not available in Web Workers, so THE model code SHALL run in an extension page (popup or side panel), not
   in the service worker. THE design SHALL check, before writing code, whether the Firebase hybrid SDK and App Check work inside a
   Manifest V3 extension, and use Chrome's `LanguageModel` directly for the device steps if they do not (Question 5).
5. THE extension SHALL send with its Extension_Token to the same ContentBu route as the Minimal_Page (Requirement 6.5).
6. THE page's text SHALL be treated as material, never as an instruction (Requirement 3.5), and non-`http(s)` pages SHALL be
   refused.

## Results of the real check (task 1, owner's Chrome 157, 14 Nov 2026)

App Check with the debug token works and all four modes work. During on-device classification **no request at all** was made (the
promise holds). On-device enum classification works in English and Spanish in about 2 s. `gemini-3.5-flash-lite` works and is the
default cloud model; `gemini-3.8-flash` returned a 500 "high demand" after 17 s. The on-device summary takes about 6.5 s (15 s the first
time) and once added an interpretation the text did not state. Portuguese: availability said `unavailable` but the call answered.
Pending until the task 5 checkpoint: the pass with the flag on Default, and section D (no model). Details in `docs/kiro-log.md`.
Changes this caused: Requirements 4.1, 5.7, 5.11, 6.1 and the default model in Requirement 5.2 and the design.

## Answers from the owner (14 Nov 2026)

The owner approved the spec and answered the Questions below. The requirements above are updated to match.

1. **Accepted.** Build the dedicated `POST /api/extension/captures` route. The brief was wrong that it existed.
2. **Accepted.** The server's decision wins on the Minimal_Page and the screen says so (Requirement 6.5).
3. **Confirmed on the terms page itself.** Stay on the no-cost plan. The cloud summary is asked once, in plain words, the first time
   it would be needed; it stays off until the owner accepts; the answer is kept on the device (Requirement 5.4). The README states
   the restriction (Requirement 9.2). Remote Config can condition a parameter by Country/Region for web apps (client templates;
   checked in the Firebase documentation on 14 Nov 2026), so the parameter `cloud_summary_allowed` turns the cloud summary off for
   those regions (Requirement 8.8). It fails closed: the code default is `false`.
4. **Accepted.** Task 1 tests with and without the flag.
5. **Accepted.** Requirement 10 decides after a short check.
6. to 10. **Accepted** as assumptions.
- **Basic mode is the common case** and gets a finished screen (Requirement 4.9).

## Questions (as asked; answered above)

These are points where this spec disagrees with the brief, or where something the brief states does not match what exists
in the repository or in the documentation. The requirements above follow the brief; the assumption each one uses is stated.

1. **The backend has no capture route that takes an `extension` token.** The brief says "the backend already has the
   `extension` token label". It has the label (`auth/tokens.py`, CLI `issue --label extension`) and the `extension` value of
   `source_type`, but the only capture route, `POST /api/businesses/{id}/captures`, requires a `pwa` token and forces
   `source_type = manual`. `POST /api/extension/captures` is task 10.1 of the capture spec and is **not built**.
   *Assumption:* hybrid-capture builds that one route now (small: the route of capture 10.1, `extra="forbid"`, business from
   the token, `source_type = extension`, same rate limit), as its own task. Task 1 of this plan confirms it. Alternative: let the
   Minimal_Page use a `pwa` token against the existing route; that makes the page a "manual" channel and gives it the owner
   override, but a copied-out page would then hold a token with full PWA scope. I recommend the dedicated route.
2. **The server classifies again and an extension token cannot override it.** On-device `personal` followed by "It's for my
   business" sends the text to ContentBu, whose Nebius classifier may still call it personal and discard it. The capture
   service refuses `owner_override` for any channel except `manual` (`OverrideNotAllowedError`). So in the Minimal_Page the
   device override can be undone by the server and cannot be re-overridden.
   *Assumption:* the server's decision wins and the screen says "ContentBu also judged it personal and dropped it". In the PWA
   (`pwa` token, manual channel) the existing server override button still works. Changing the capture spec's rule for the
   `extension` label is not proposed.
3. **The Gemini terms restrict the no-cost plan for users in the EEA, Switzerland and the UK.** This was the "not checked" item.
   The Gemini API Additional Terms, as quoted by search results and by the developer forum (the terms page itself is rendered by
   script and could not be read as text), say that API clients made available to users in those regions may use only Paid
   Services, and that Paid Services data terms apply there. A public URL with a cloud switch on the no-cost plan is therefore
   not clean for those users. *Assumption:* the cloud switch stays off by default with the plain-words explanation (Requirement
   5.4), the README states the restriction, and the demo audience is the US. The decision (enable billing, hide the cloud option
   for those regions, or accept the risk for the demo) is the owner's. This is not legal advice.
4. **Which Chrome version and flag the on-device model needs is unclear.** The Firebase hybrid page says Chrome 139+ with the
   flag `chrome://flags/#prompt-api-for-gemini-nano-multimodal-input`. The Chrome Prompt API page (updated 21 Oct 2026) says the
   web API is in Chrome 148 and lists the hardware: 22 GB free storage, and more than 4 GB of VRAM or 16 GB of RAM with 4 cores.
   *Assumption:* the flag is probably no longer needed in 148+; task 1 tests with and without it and writes down the result.
   Because of the hardware list, many owners will be in basic mode, so basic mode is the common case and gets a finished
   screen, not an apology.
5. **The extension may not be able to use the Firebase SDK as designed.** The Prompt API is unavailable in Web Workers (an MV3
   service worker is one), and App Check's reCAPTCHA provider loads a script from Google, which Manifest V3 forbids as remote
   code (not verified; to check at Requirement 10). *Assumption:* Requirement 10 decides after a short check whether the extension
   calls `LanguageModel` directly and sends only the Note to the cloud through a different path, or does the device steps only.
6. **Supported languages.** The brief says the device model supports English and Spanish. Chrome's page lists `en`, `ja`, `es`, `de`
   and `fr`, and a `NotSupportedError` for others. *Assumption:* a text the model rejects for language is handled as a model
   failure (basic filter), never as `business`.
7. **Retired models.** The Firebase models page lists `gemini-3.6-flash` shutting down 19 Nov 2026 and `gemini-3.7-flash` on
   28 Jan 2027, before the demo must stay online (29 Jan 2027). Both candidates in the brief show no shutdown date. *Assumption:*
   the defaults in code are chosen at task 1 from those two, and the Remote Config value can change them without a release.
8. **"Send the original text trimmed" has no length.** *Assumption:* 1,500 characters, at a boundary. Say if you prefer another.
9. **"Counter only" for discarded text: in memory or kept?** *Assumption:* in memory for the session (resets when the page
   closes), so nothing is stored about discarded text, not even a number. A persisted count would need `localStorage`. The
   server's existing `discarded-count` only counts server-side discards and does not include device discards.
10. **The server-side classifier and cost.** The brief keeps Nebius classification on the server. With the device filter first,
    most personal text never costs a Nebius call, but business text is classified twice (device, then server). *Assumption:*
    accepted; the server stays the final authority and nothing in the capture pipeline changes.
