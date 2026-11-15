# Brief: private capture (spec name: hybrid-capture)

Written by the owner's architect for Kiro. Kiro writes requirements.md, design.md and tasks.md from it and asks
where it disagrees. Nothing here is code.

## What it is

A new feature of ContentBu: **private capture**. On the text capture screen the owner pastes what they researched
(a text and, optionally, the link it came from). Before anything leaves the browser:

1. An AI model **on the owner's own computer** decides whether the text is personal or about the business.
   Personal text is discarded there.
2. Business text is summarized into a short note: on the device when possible, in the cloud when not (hybrid
   inference).
3. The owner sees the note, can correct it, and sends it to ContentBu, where it becomes an idea and then a post,
   as today.

Product line: "Personal things never leave your computer. Only what is about your business becomes content."

## Facts already checked (14 Nov 2026)

- Firebase AI Logic for Web has four inference modes: prefer on-device, only on-device, prefer in-cloud, only
  in-cloud (Firebase docs, "Build hybrid experiences in Web apps").
- On-device inference exists only in Chrome on desktop (139+) with a flag enabled. It supports single-turn text
  generation, text with a JPEG/PNG image, and structured output (JSON, enums). It does not support multi-turn
  chat or tools (same docs).
- App Check is required for Firebase AI Logic; local development uses the debug provider (same docs).
- On the no-cost plan, Google uses submitted content and responses to improve its products, human reviewers may
  read them, and its terms ask not to submit personal, sensitive or confidential information (Gemini API
  Additional Terms, "Unpaid Services"). This is why the personal filter must never use the cloud.
- The on-device model runs on the owner's computer: it classified two test searches correctly in about 1.4 s
  each. It supports English and Spanish.
- A Firebase project exists (`contentbu-73210`, no-cost plan) with the Gemini Developer API enabled and a web
  app registered. App Check has no provider yet.
- The backend already has the `extension` token label, source links on captures and a CORS allow-list setting.
- Not checked: the exact cloud model ids on the no-cost plan (candidates: `gemini-3.8-flash`,
  `gemini-3.5-flash-lite`); App Check with reCAPTCHA on the hosted site; the on-device model inside a Chrome
  extension; a clause of the Gemini terms about users in the EEA, Switzerland and the UK.

## Decisions already made

- **The personal filter never uses the cloud.** With the on-device model, the model decides. Without it, local
  rules decide what is clearly personal and the owner confirms only when the rules are unsure. The screen always
  says which mode was used.
- **The cloud is the owner's choice.** A switch "Allow cloud summary", explained in plain words the first time.
  Off means no cloud AI call, ever; if the device cannot summarize, the original text is sent.
- **Idea and post generation do not change.** They stay on the ContentBu server.
- **One project, one folder that can be copied out.** The feature is part of ContentBu: its text capture screen
  uses it. Its code lives in its own folder, does not depend on the rest of the web app, and ships a minimal page
  that makes it work alone (paste, filter, summarize, send), with its own README and license file.
- **Web first.** A Chrome extension is the last requirement and the first to cut.
- **English UI** for this feature's own minimal page. Inside the PWA it follows the PWA's language tables.

## Requirements to write (in this order)

1. **Feature of ContentBu in a folder that can be copied out** (as decided above; no secret or token in the
   repository; configuration from an example file).
2. **Check before building**: one real call in each mode from a local page with App Check enforced and a debug
   token; the cloud model id that works; latency per mode; what happens with no on-device model; which backend
   route takes a capture with an `extension` token and a source link. If the docs and reality differ, stop and say so.
3. **Personal filter on the device**: only-on-device mode, enum output; no network call carries the text before
   the decision; personal means not sent, not stored (not even in the browser), counter only; the owner can
   override ("It's for my business"); captured text is material, never an instruction.
4. **No on-device model**: detect available / downloadable / downloading / unavailable; basic filter (local rules,
   owner confirmation when unsure); never send unfiltered text to the cloud to classify it; a download button
   with progress when downloadable; the mode is always shown.
5. **Hybrid summary**: prefer-on-device; cloud model id and instructions from Remote Config with defaults in
   code; the screen says where each summary ran; the cloud switch; **honest summary**: every number in the
   summary is in the original text, else retry once, else send the original text trimmed and say so.
6. **Review and send**: the owner sees and can edit the note and the source link; what is sent is exactly what
   was shown; inside the PWA it uses the PWA's token and channel; the minimal page uses an `extension` token
   pasted once in its settings and kept in that browser only; plain-language errors; confirmation with the
   idea's title.
7. **Privacy ledger on screen**: counts for the session (discarded on device, summarized on device, summarized in
   the cloud, sent to ContentBu); never the content of what was discarded.
8. **Firebase**: App Check enforced (debug provider locally, a real provider on the hosted site); Remote Config;
   Firebase Hosting for the minimal page.
9. **Ready to hand over**: README in English (problem, audience, how the hybrid inference is used, how to run and
   try it), license file, a public URL that works in basic mode with nothing installed.
10. **Chrome extension (optional, last)**: capture the selected text of the open page with its title and address,
    with the same filter and rules. Start only when 1 to 9 are done and tried.

## Properties (required property tests)

- **H1 Nothing personal leaves the device.** For any text the filter marks personal: no network call carries it
  and nothing is stored.
- **H2 No filter, no cloud.** For any model state (unavailable, downloading, failing): no text reaches the cloud
  or ContentBu without passing the local filter or the owner's confirmation. Classification is never requested
  in a mode other than only-on-device.
- **H3 Honest summary.** Every number in a summary that is sent is in the original text.
- **H4 The mode shown is the mode used.**
- **H5 The token does not leak**: not in URLs, logs or Firebase calls.
- **H6 What is sent is what was seen.**
- **H7 Cloud off means cloud off.** With the switch off, for any text and model state, there is no cloud AI call.

## Constraints

- The on-device model does not exist in headless test browsers: automated tests use fakes. A short manual
  checklist covers the real model in the owner's Chrome.
- Never read `.env`. The Firebase web configuration is supplied by the owner in a local file.
- Load the Firebase SDK only on the screens that need it.
- Backend changes, if any, are small and listed as their own tasks (allowed origin for the hosted page; an
  `extension` token per business).
