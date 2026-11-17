> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Implementation Plan: construction

## Overview

The deadline is close and the demo needs the whole path early, so the order is:

1. **Vision model check** (task 1): a real call with a real photo, before anything depends on the model.
2. **Pack, rule data, TODO markers, license line, bilingual texts** (task 2): backend only, with the generic skeleton
   capabilities and the numbers-as-written fix. Task 2.10 adds three owner decisions (business facts, the optional license
   line, post languages) before the photo path.
3. **Photo path** (task 3): upload, sanitize, describe, capture, idea, post, shown in the PWA. **The plan stops at the checkpoint
   in task 3.11** so the owner can try the whole path.
4. **Add research** (task 4): combine a photo idea with a research capture.
5. **Spanish UI** (task 5): every owner-facing string of the PWA in English and Spanish.
6. **Docs, hook and final checks** (task 6).

All property tests K1 to K9 are **required**. Other tests are written inside the task they belong to. Nebius is always faked in
tests; the only live calls are in task 1 and in the manual checks. Python runs from `skeleton/backend/.venv`; web tests use
`npm test` (vitest `--run`). The only business data in the repository is what the brief states; tests build a fictional business
(`Test Contractor`, license `0000000`) at run time in a temporary apps directory.

Deviation from the order above, on purpose: the first PWA task (3.8) introduces `i18n/` with the **English** table so new
screens never hard-code text; the Spanish table, the language choice in Settings and the migration of the older screens are task 5, as agreed.

Migrations: `0004` (task 2.2), `0005` (task 2.10: business facts and default languages), `0006` (task 3.1: media).

## Tasks

- [x] 1. Vision model check (real call, real photo)
  - [x] 1.1 Dependencies and the check script
    - Add `Pillow` and `python-multipart` to `skeleton/backend/pyproject.toml` with exact versions and install them in `.venv`.
    - Create `skeleton/backend/scripts/vision_check.py` (a developer tool, not a test, not imported by the app). It lists the
      models Nebius offers (`models.list`) and finds the id that matches `Nemotron-3.5-Super-VL` (the exact spelling may differ,
      the text models use `Nemotron-3_5-...`), then runs the checks in 1.2. The API key comes from the environment.
    - _Requirements: 4.9_

  - [x] 1.2 Run it and record the result
    - Ask the owner to put one real job photo at `skeleton/backend/.local/vision-check/photo.jpg` (the folder is gitignored; add it
      to `.gitignore`). If none is there, use one freely licensed construction photo downloaded for the check only, say so, and
      do not commit it.
    - With the photo: (1) one call with the image as a data URL and `response_format: json_schema`; if the API refuses the
      combination, try `json_object`, then plain text; (2) reasoning on and off (`chat_template_kwargs.enable_thinking`);
      (3) the same photo with no note and with a note that names a city and a brand, to see whether the model invents a location,
      client or brand when none is given; (4) latency, input and output tokens, and the cost with the published rates.
    - Decide: the exact `NEBIUS_VISION_MODEL` default, the response mode that works, whether reasoning is off, and the
      `NEBIUS_MODEL_RATES` entry. If the candidate is unusable, pick another vision model Nebius offers and say why.
    - Add the "Construction: vision model check" entry to `docs/kiro-log.md` with the findings (no photo content in the log).
    - _Requirements: 4.1, 4.9_

- [x] 2. Pack, rule data, TODO markers, license line and bilingual texts (backend)
  - [x] 2.1 Numbers as written (skeleton fix)
    - `checks/number_coverage.py`: report each uncovered number as written (`_WRITTEN_RE`), in order, deduplicated; a written number
      is covered only if all its digit runs are covered; `unverified_numbers` in the same form. Plain integers behave as before.
    - Update the existing tests that assert the old split form; add examples (`$1,000`, `2.5`, `15%`, `1,200` vs `1.200`, `05` vs
      `5`, a number at the end of a sentence).
    - `skeleton/web/src/failedChecks.ts`: accept the written form when listing numbers (same pattern); update its tests.
    - _Requirements: 12.1, 12.2, 12.3, 12.4_

  - [x] 2.2 Profile rule data, owner language and migration `0004`
    - `models.py`, `schemas.py` (`ProfileFields.rule_data`, `owner_language`), `repository.py`, seed file shape and `PUT profile` carry
      both fields. Add `content_posts.texts` (array) and `owner_edits.language`, with the backfill from the design.
    - `alembic/versions/0004_*.py`; test: migrate from `0003` with existing profiles, posts and edits and assert they stay valid
      (`rule_data = {}`, `owner_language = en`, `texts = [{en, post_text}]`, edit language `en`); the downgrade fails loudly with
      multi-language data.
    - ContaBu's `profile.json` stays valid with no change.
    - _Requirements: 2.1, 9.7_

  - [x] 2.3 Style-pack capabilities
    - `style/types.py`: `RuleDataField`, `RuleDataError`, `CheckContext`. `style/capabilities.py`: the five readers with defaults.
    - Test: the professional-services pack, untouched, returns the defaults and still loads (`test_professional_services_pack.py`
      passes unchanged).
    - _Requirements: 9.1_

  - [x] 2.4 TODO markers, rule data validation, seed and `PUT profile`
    - `profile_rules.py`: `find_todo_markers`, `validate_rule_data` (missing, invalid, unknown keys). `seed.py` runs both before any
      database work, importing the loader lazily; `PUT profile` runs both and answers `422` without echoing values.
    - Tests: a marker in any field fails with the path and no value; a clean profile loads; unknown `rule_data` keys fail;
      ContaBu still seeds.
    - _Requirements: 2.2, 2.4, 2.5, 2.6_

  - [x] 2.5 Required lines, caption and the check pipeline
    - `captions.py`; `checks/rule_checker.py` (`context`, `accepts_context`); `checks/length_limit.py` (`parts`);
      `checks/number_coverage.py` (Required_Line exemption); `checks/required_lines.py` (registered as `required_lines`);
      `services/postcheck.py::run_post_checks`.
    - Replace the three `RuleChecker(...).check(...)` call sites in `generation.py`, `edit.py` and `sources.py` with
      `run_post_checks` (single-language behavior must be identical; the existing suite passes).
    - Tests for each check with and without a context; a pack with no Required_Lines passes `required_lines`.
    - _Requirements: 6.4, 6.5, 6.6, 8.1, 8.2, 8.3, 8.7, 8.8_

  - [x] 2.6 Post texts through generation, edit and the API
    - `RawPost.texts`, `normalize_raw_post`, `GeneratorOutputError`; `generate_content` stores `texts` and `post_text = texts[0]`;
      `edit_post` takes per-language edits, records one `OwnerEdit` per changed language; `ContentPostOut.texts` and `caption`;
      `EditPostIn` (`post_text` or `texts`); `list_owner_edits` returns the language; the generator and reviewer receive the languages,
      `required_lines`, `owner_language` and the edits per language.
    - `DroppedClaimOut.code`; add a stable `code` to the error bodies of `api/app.py` (`unauthorized`, `forbidden`, `not_found`,
      `conflict`, `rate_limited`, `override_not_allowed`, `ai_unavailable`, `validation`).
    - `NebiusGenerator`: schema dict with one required text per language for multi-language packs; the single-language path is
      unchanged. Update `FakeGenerator` and the fakes' reviewer.
    - Tests (fakes, real test Postgres): a two-language post is stored in order; editing Spanish keeps English and records a Spanish
      edit; the next generation receives it; a one-language pack behaves exactly as before.
    - _Requirements: 6.1, 6.2, 6.3, 6.8, 6.9, 6.10, 6.11, 10.3_

  - [x] 2.7 App setup endpoint
    - `GET /api/businesses/{id}/app` as in the design; open; no profile content. Add it to the C2 route registry as an open read.
    - _Requirements: 9.2_

  - [x] 2.8 The construction app
    - `apps/construction/style/pack.py`, `style/prompts/{classification,idea,generation,review}.j2`, `style/README.md`,
      `apps/construction/README.md` and `businesses/master-of-the-fixes/profile.json` as in the design (brief facts only, TODO
      markers everywhere else, `owner_language: es`).
    - The prompts follow the existing header-comment format and render with `StrictUndefined` in a test with fake inputs.
    - The README says which values the owner must fill and how to seed, and states plainly that stored photos are served by an open
      read because every stored photo is one the owner uploaded to publish.
    - Test: the pack loads through the loader by path; the profile file fails the seed loader with the TODO paths listed; a
      fictional fixture built at run time loads and passes the pack's rule data validation.
    - _Requirements: 1.1 to 1.8, 2.3, 2.8, 3.10_

  - [x] 2.9 Required property tests K2, K3, K4, K7 and the agnostic scan K9
    - **K2 License line**, **K3 Caption length**, **K4 Numbers in both languages** (including `$1,000` and `1,200` vs `1.200`),
      **K7 TODO markers**, as written in the design. **K9**: the scan of `skeleton/` for the forbidden words, and the professional-services
      regression (one text, photo route refused once task 3.5 exists; until then the regression part covers one text and the pack
      defaults).
    - Tags: `# Feature: construction, Property K<n>`.
    - _Requirements: 6.4, 6.5, 6.6, 8.2 to 8.5, 9.5, 9.6, 11.2, 11.3, 11.4, 11.7, 11.9_

  - [x] 2.10 Owner decisions: business facts, the license line is optional, post languages (backend)
    - **Principle:** ContentBu checks facts; the owner decides the policy of the business.
    - **Business facts (generic).** `profile.business_facts` (`phone`, `website`, `email`, all optional, no address; unknown keys
      refused; stripped, one line). Carried by the seed, `PUT profile`, the schemas and the repository; a TODO marker is refused as
      elsewhere; ContaBu's profile stays valid without them. The generation prompt receives the facts that are set as the only
      contact details a post may use, written exactly as stored. `number_coverage` ignores an exact occurrence of a stored fact
      (not when a digit touches it), the same way it ignores a required line; any other number needs a verified claim.
      `run_post_checks` takes the facts; generation, edit and the source re-check pass them.
    - **License line is the owner's choice.** `rule_data.license_line` (`on` or `off`, optional, default `on`). The pack keeps the
      line as the default. `RuleDataField.required_when` makes `license_number` and `license_state` required only while the line is
      on. With it off: no required line, the prompt does not ask for it, and `hard_rules_for` drops the license rule so no hard
      rule mentions it. The license rule moved out of the shipped profile's `hard_rules` (the pack supplies it).
    - **Post languages are the owner's choice.** The pack's `languages` are the supported ones; `profile.default_languages` (empty:
      all of the pack's); `GeneratePostIn.languages` and `generate_content(..., languages=None)` name the languages of one post (request,
      else default, else pack; invalid: `422` before any model call). `generate(..., languages=...)` on the generator protocol and fakes.
      A post keeps the languages it was generated with: `run_post_checks` takes them from the texts, `edit_post` and `add_sources`
      from the stored texts. `GET /app` returns `languages` and `default_languages`. The PWA selector is part of task 3.8.
    - Migration `0005` (new; `0004` is not touched): `business_profiles.business_facts` and `default_languages`, reversible, failing
      loudly when data would be lost.
    - Tests: schema, seed and `PUT profile` validation; number coverage with facts (examples and a property); K2 for `default`, `on` and `off`
      (pure and with the database); languages resolved and refused; a post keeps its languages after the default changes; prompts
      (facts exact, no license text when off, languages named); migration `0005` from `0004`. Skeleton and ContaBu's files and
      tests are unchanged, K9 passes.
    - _Requirements: 2.1 to 2.3, 6.1 to 6.4, 8.1 to 8.9, 9.1, 9.2, 11.2, 11.4, 13.1 to 13.6_

- [x] 3. Photo path: upload, capture, idea, post, shown in the PWA
  - [x] 3.1 Media columns, `0006` and schemas
    - `models.py`, `schemas.py` (`media_type`, `owner_note`, `photo_description`, computed `photo_url`, `ContentPostOut.photo_capture_id`
      and `photo_url`), `repository.py` (`CaptureInput` media fields, `PostInput.photo_capture_id`), `alembic/versions/0006_*.py`
      (media columns on `captures`, the `capture_photos` table with a BYTEA column, `content_posts.photo_capture_id`).
    - Test: migrate from `0005` with existing captures; the CHECK rejects an unknown `media_type`; deleting a capture removes its
      `capture_photos` row; the downgrade fails loudly with a photo capture.
    - _Requirements: 3.11_

  - [x] 3.2 Image sanitizing and the photo store
    - `media/images.py::sanitize_photo` and `media/store.py` (`PhotoStore`, `DbPhotoStore`, `build_photo_store`); settings
      `PHOTO_STORE` (`db`), `PHOTO_MAX_BYTES`, `PHOTO_MAX_PIXELS`, `PHOTO_NOTE_MAX_CHARS` in `Settings` and `.env.example`.
    - `GET /api/businesses/{id}/captures/{cid}/photo` (open, business-scoped, headers as designed, `?download=1`).
    - Tests: put/get round trip in the same transaction as a capture; a rollback leaves no photo row; a missing photo raises `KeyError`; another business's capture is `404`; non-photo capture is `404`.
    - _Requirements: 3.5, 3.7, 3.8, 3.10_

  - [x] 3.3 Required property test K6: image hygiene
    - **Property K6** as in the design, over generated JPEG, PNG and WebP images with EXIF and GPS, truncated and random bytes, and
      oversized dimensions.
    - Tag: `# Feature: construction, Property K6`
    - _Requirements: 3.5, 3.7, 11.6_

  - [x] 3.4 Vision component, description guard and K5
    - `components/vision.py` (`PhotoDescriber`, `NebiusPhotoDescriber` using the response mode found in task 1, the prompt),
      `FakePhotoDescriber`; `services/photo_guard.py`; the `vision` purpose in the reasoning map and the model rates.
    - Tests: the Nebius describer sends one `image_url` data URL and logs only the call row (purpose `vision`); a fake client
      error raises the existing Nebius error types.
    - **Property K5**: description honesty (digits strict, capitalized words with trade terms, at most two describer calls).
      Tag: `# Feature: construction, Property K5`
    - _Requirements: 4.1 to 4.8, 11.5_

  - [x] 3.5 Photo capture service and route
    - `services/capture.py`: optional `MediaAttachment`, the photo row written by `add_capture` in the capture's transaction after the keep decision (a failed
      commit leaves nothing); `IdeaGenerator` `kind="photo"`. `services/photo_capture.py`: pack check, note cap, sanitize,
      describe, guard, retry once, strip, needs-note, then `submit_capture`.
    - `api/uploads.py::UploadLimit`; `POST /api/businesses/{id}/captures/photo` (`pwa` token, capture rate limit, multipart,
      `owner_override`); error codes of the design; add the route to the C2 route registry; the app state builds the photo store.
    - Tests (fakes, real test Postgres): a kept photo stores the photo row, the capture and an idea; a personal photo stores nothing and counts; a non-photo pack answers `422 photo_not_accepted`; oversize answers `413` before authentication work; a vision error
      stores nothing and spends a rate slot; the override resubmission skips classification and re-describes.
    - _Requirements: 3.3, 3.4, 3.6, 3.9, 3.12, 4.5, 4.6, 5.1, 5.2, 5.3, 5.6_

  - [x] 3.6 Required property test K1: privacy boundary for photos
    - **Property K1** as in the design, with the database `PhotoStore` (`capture_photos`). Complete the K9 professional-services regression now that
      the photo route exists (refused for its businesses).
    - Tag: `# Feature: construction, Property K1`
    - _Requirements: 5.2, 11.1, 9.6_

  - [x] 3.7 Photo posts: generation uses the photo
    - `generate_content` picks the idea's first photo capture (by `created_at`) and stores `photo_capture_id`; the generator receives
      `media_type`, `owner_note`, `photo_description` per capture; the construction prompts use them.
    - Tests: a post from a photo idea carries the photo id and URL; a claim citing the photo capture is kept; the existing text-only
      flow is unchanged.
    - _Requirements: 7.1, 7.4, 7.5, 7.7_

  - [x] 3.8 PWA: setup, routing, photo screen, bilingual Post View
    - Create `src/i18n/` with the typed English table and `useT()` (Spanish comes in task 5; until then `useT()` returns English).
      New strings in this task go in the table.
    - `AppSetupProvider` and the `/app` call; routing by `capture_inputs`; `screens/PhotoCapture.tsx` with `image.ts`
      (`fitWithin`, `downscaleToJpeg`), note field, preview, discard message with the override button, retry on error;
      `client.ts` sends `FormData` without forcing JSON and throws `ApiError` with `code`.
    - **Post languages selector** (owner decision, task 2.10): where the owner generates a post, a choice of English, Spanish or
      both (in order), preselected from `default_languages` in the app setup and sent as `languages` in the generate request. Post View
      shows only the languages the post was generated with. Settings may save the choice as the business default through
      `PUT profile`. Professional-services lists one language, so it sees no selector. Strings go in the English table.
    - Idea Board: photo thumbnail and the photo provenance line. Post View: the photo and "Download photo", one block per language
      with its own edit, Caption length against the network limit with each language's share, the `required_lines` message with the
      exact line and language, the "different numbers" note, thumbnail for claims that cite a photo.
    - Tests (vitest): `fitWithin` property (never above the max, keeps aspect ratio, never upscales); the home route per
      `capture_inputs`; the photo form posts multipart and shows the discard message; the Post View shows both texts and blocks
      Approve when the license line is missing; the selector is preselected from `default_languages`, sends `languages`, and is absent
      when the pack supports one language; a one-language post shows one block.
    - _Requirements: 3.1, 3.2, 5.4, 5.5, 6.7, 6.8, 7.2, 7.6, 8.4, 9.3_

  - [x] 3.9 Configure the Playwright MCP (workspace level)
    - Create `.kiro/settings/mcp.json` (committed, no secrets) with a `playwright` server (`npx @playwright/mcp@<exact version>`
      with a headless Chromium) and install the browser. Prove it runs: open a page and take a screenshot at an iPhone viewport
      (390x844).
    - **If it cannot run, stop and tell the owner. The phone-size checks (3.10, 5.6) are not skipped or replaced by another check.**
    - _Requirements: 3.1_

  - [x] 3.10 End-to-end check at phone size
    - With a temporary apps directory holding the fictional fixture business (outside the repository), real Nebius, the dev server and
      the Playwright MCP (task 3.9) at an iPhone viewport: upload a photo with a note, see the idea, generate a post for Instagram, see both
      texts with the license line, edit one, approve. Save screenshots for `docs/kiro-log.md` (no client photos; use the check photo
      from task 1 or a licensed one).
    - Record cost and latency of the vision call and of the generation in `docs/kiro-log.md`.
    - _Requirements: 3.1, 3.3, 6.7, 7.2_

  - [x] 3.11 CHECKPOINT: stop and hand over to the owner
    - Run the full backend suite, the web typecheck, build and tests. All must pass.
    - **Stop. Do not start task 4.** Tell the owner the photo path works end to end and what to check on the real iPhone:
      fill the profile TODO values, seed `construction`, upload a real photo, read both texts, try removing the license line.
      Continue only after the owner replies.

- [x] 4. Add research to a photo idea
  - [x] 4.1 Backend: attach a research capture
    - `services/research.py::attach_research` and `POST /api/businesses/{id}/ideas/{idea_id}/captures` (`pwa` token, no rate slot),
      with the rules of the design (idea `new`, same business, not a photo, not a search query, business relevant, not already
      attached). Add the route to the C2 route registry.
    - Tests: each refusal; another business's capture is `404`; the idea then lists both captures; generation receives both.
    - _Requirements: 7.3_

  - [x] 4.2 Combined photo and research post
    - Generation test with fakes: a photo capture plus a verified research capture with a rebate figure and a source link: the claim about
      the rebate cites the research capture, the claim about the work cites the photo, the figure is covered; with an unverified
      research capture the figure is uncovered and approval stays blocked. Extend **K4** with attached research.
    - _Requirements: 7.4, 7.5, 11.4_

  - [x] 4.3 PWA: "Add research"
    - Idea cards with a photo show "Add research": a list of eligible captures from `GET /captures` (filtered in the client, validated by
      the server), attach one, refresh the idea; the card then shows the research with its provenance line. Strings in the English
      table.
    - Tests: eligible filter (property over capture lists), attach calls the endpoint, error states.
    - _Requirements: 7.3_

- [x] 5. Spanish UI for the whole PWA
  - [x] 5.1 Locale tables and string migration
    - `i18n/es.ts` typed to match `en.ts`. Move every owner-facing string into the tables: Submit Capture, Idea Board, Post View,
      Settings, States, `App` navigation, the provenance wording, `failedChecks` messages (taking `t`), the photo screen, and the
      rate-limit and token messages. `client.ts` throws `ApiError` with `code` and params only; a `describeError(t, error)` maps codes
      to text. Dropped claims use `code`. Formats (dates, numbers) use the locale.
    - Remove the English fallbacks that were hard-coded in components.
    - _Requirements: 10.1, 10.2, 10.3, 10.6_

  - [x] 5.2 Language choice in Settings
    - Settings gets an "English / Español" choice (strings from the tables). The default is the business's `owner_language`; the
      choice is kept on the device in `localStorage` and overrides the default; `useT()` and the formats follow it at once. Judges
      must be able to read the construction app in English.
    - Tests (vitest): with no stored choice the app uses `owner_language`; a stored choice wins and survives a reload; an unknown
      stored value is ignored; switching changes visible text without a reload.
    - _Requirements: 10.2_

  - [x] 5.3 Owner language in the prompts
    - Pass `owner_language` to the idea, generation and review prompts (`BusinessContext`, the reviewer call); the construction
      prompts write idea titles, summaries and advisory flags in it; professional-services prompts ignore it.
    - Tests: the rendered prompt contains the language; the professional-services prompts render unchanged.
    - _Requirements: 10.3_

  - [x] 5.4 Parity tests, JSX scan and Spanish review file
    - A test that `en` and `es` have the same keys and the same placeholders; a test that scans `skeleton/web/src` for JSX text literals
      outside the tables. `scripts/i18n-review.mjs` writes `docs/es-review.md` (key, English, Spanish); run it and commit the file.
    - _Requirements: 10.4, 10.5, 11.10_

  - [x] 5.5 Required property test K8: photo provenance in both languages
    - **Property K8** (vitest + fast-check) in English and Spanish. Tag: `// Feature: construction, Property K8`
    - _Requirements: 5.4, 11.8_

  - [x] 5.6 Spanish check at phone size
    - With the Playwright MCP at an iPhone viewport and `owner_language = es`: capture, idea board, post view, settings and an error
      state in Spanish, then switch to English in Settings and check the same screens; screenshots for `docs/kiro-log.md`.
    - _Requirements: 10.1_

- [ ] 6. Documentation, hook and final checks
  - [x] 6.1 Hook for the EN/ES strings check
    - Use `createHook` to add a `PostFileSave` hook on `skeleton/web/src/i18n/.*\.ts$` that runs the parity test; the steering rule
      "EN/ES strings check".
    - _Requirements: 10.4_

  - [ ] 6.2 Docs and steering
    - `apps/construction/README.md` complete (what goes in and out, networks and limits, the license rule, how to fill the profile,
      photo privacy: every photo reaches Nebius before classification, a discarded photo is not stored, stored photos are served by
      an open read). Update `skeleton/backend/README.md` (photo settings, vision model, Cloud Run note) and `.env.example`. Add
      `.kiro/steering/construction.md` (industry steering) and update `docs/kiro-log.md`.
    - _Requirements: 1.1, 2.8, 3.13_

  - [ ] 6.3 Final checkpoint
    - Run the backend suite, web typecheck/build/tests. All of K1 to K9 must be present and passing. Confirm that
      `python -m contentbu.seed --industry construction` fails on the shipped `profile.json` and lists the TODO fields, and that the
      professional-services seed and tests are unaffected. Ask the owner if questions arise.
