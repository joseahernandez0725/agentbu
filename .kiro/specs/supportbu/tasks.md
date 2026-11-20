# Implementation Plan: supportbu

## Overview

The brief's order, with two stops for the owner:

1. **Baseline and the hook's skeleton** (task 1, about 1 h): the four suites' counts at this commit; the owner creates
   `apps/supportbu/APP.md` so the hook builds the skeleton; the timing is written in `docs/kiro-log.md`.
2. **CHECKPOINT 1** (task 2): the skeleton and the timing. The owner looks and answers the open Questions.
3. **The app's foundations** (task 3, about 4 h): limits, strings, allowlist models, the public routes' gates, the demo business's
   public facts, and the four owner-approved base additions (3.7 to 3.10) for Team A's review.
4. **The conversation, with the fake model** (tasks 4 to 8, about 9 h): the quote fields, the live pipeline, the hand-off and its
   limits, retention, the owner's routes, demo mode. The twelve property tests are written inside the tasks they belong to.
5. **CHECKPOINT 2** (task 9): the conversation works with the fake model, before the real model and the page are polished.
6. **The real model** (task 10, about 1 h), **the page** (task 11, about 4 h), **the handover** (task 12, about 0.5 h).
7. **Final checks and write-up** (task 13, about 1 h). **The plan stops after task 13 for the owner's review.**

About 21 h of work (the brief's two days plus the base additions). **If time runs short, cut in this order:** the screenshots and the owner view's
status filter (task 11.6, 11.5), then the live check (10.2), then Spanish polish of the page's empty states. **Never cut:** the
twelve properties, `verify_app.py`, the base's guards, or what keeps the demo free of personal data.

Property tests (P1 to P12) are **required**. Other tests are written inside the task they belong to. No test calls a real network
or Nebius. Tasks marked `*` are optional.

Working rules for every task:

- **Branch `esqueleto`.** No push, no merge, no release. `git status` before each checkpoint shows only the paths of the task.
- **Never read `.env`.** No cloud command (`gcloud`, `firebase`, a deploy, a migration against production). Database tests and the
  dev server use the disposable `*_test` database only, through `TEST_DATABASE_URL` read by `agentbu.config`.
- **Settings for tests.** Set `AGENTBU_ENV_FILE` in the shell to the absolute path of the settings file that already sits in
  `apps/contentbu/backend` (check it exists with `Test-Path`; never open it). It is the base suite's own recipe (baseline note).
- **Files.** Nothing outside `apps/supportbu/`, `.kiro/steering/supportbu.md`, `docs/` and `.kiro/specs/supportbu/` is edited,
  except what the owner approved (see "Answers from the owner"): the four base additions of tasks 3.7 to 3.10 (the delimiter helper,
  the `conversation` reasoning default, `max_tokens`, `agentbu/web-kit/`), `public_info` in Demo Home Repairs' `profile.json`, and the
  one word in `.kiro/steering/new-app.md`. ContentBu's code, `deploy/`, `firebase.json` and `alembic.ini` are never edited.
  The skeleton files are written by the hook's script, never by hand.
- **No name of another app anywhere in `apps/supportbu/backend/`**, tests and comments included (`check_app` scans for it).
- **Ports.** 8001, 5174, 5175 and 5191 belong to the owner. This work uses **8101** (backend) and **5192** (Vite,
  `npx.cmd vite --port 5192 --strictPort`) only if needed. Start with `control_pwsh_process`, keep the returned id and **stop only that
  process**. If a port is taken, stop and say so.
- **Windows.** PowerShell; Python from `agentbu/backend/.venv/Scripts/python`; `npm.cmd` and `npx.cmd`. **Read files with the file
  tools. When a command's output is needed, redirect it to a file under `.local/` and read that file.** No long pipelines.
- **Two suites share one test database:** run the app's suite, the base's and ContentBu's one after the other.
- **No new dependency** in any `pyproject.toml` or `package.json` beyond what the hook generates, without the owner's yes. The web
  app's dependencies are the same pinned versions as ContentBu's web and private-capture (task 11.1 asks first).
- **The known Windows failures** are `test_d7` (path separator), `test_private_capture_standalone` (symlinks) and the private-capture
  H5 and H6 property tests (timeouts). They are compared **by name** against the baseline, never hidden.
- **Owner-facing strings** in English and Spanish tables with equal keys. Code, comments and docs in English.
- **The log.** After each task that changes files, note its start and end time (file times) for the timing table of Requirement 1.5.

## Tasks

- [x] 1. Baseline, then the hook's skeleton (Requirement 1)
  - [x] 1.1 Baseline of the four suites
    - Run, one after the other, the base suite (from `apps/contentbu/backend` with the base's interpreter, as in
      `docs/lean-base-baseline.md`), the ContentBu backend suite, the web suite (`npm.cmd test`) and the private-capture suite, each
      with output redirected to `.local/supportbu-baseline-<suite>.txt`.
    - Write the counts and the names of failures into the new section "supportbu" of `docs/kiro-log.md` (a table), and compare the
      failures by name with the known Windows list. A failure that is not on the list is reported and **stops the plan**.
    - Record the time this took (it is not part of either timing column).
    - _Requirements: 17.2_
  - [x] 1.2 **Owner step 1: clear the way for the hook**
    - The owner moves `apps/supportbu/README.md` to `.local/supportbu-placeholder-README.md` (the recipe never overwrites; Question
      12). Kiro checks with `Test-Path` that the placeholder is gone and `apps/supportbu/` holds nothing else, and does nothing else.
    - _Requirements: 1.2_
  - [x] 1.3 **Owner step 2: create `apps/supportbu/APP.md` in the IDE** (done; the hook did not fire: a file made in the editor never fires a file hook, see the log; from now on Kiro creates the file in the chat)
    - The text is in `design.md`, "The APP.md the owner creates". Creating it in the IDE fires the hook `New app from APP.md`.
      Kiro does **not** create the file. Kiro records `T0` (`CreationTimeUtc` of the file) as soon as it exists, and waits.
    - The owner writes down the clock time of the hook agent's final message (for the log).
    - _Requirements: 1.1_
  - [x] 1.4 Check what the hook built
    - Compare the files written with the list in Requirement 1.3 (the skeleton and nothing else). `git status` shows no change under
      `agentbu/`, `apps/contentbu/`, `deploy/`, `.firebaserc`, `firebase.json` or `alembic.ini`, and no file other than the
      skeleton, `APP.md` and `.kiro/steering/supportbu.md`.
    - Run `verify_app.py supportbu` (with `AGENTBU_ENV_FILE` set), output to `.local/supportbu-verify-1.txt`, timed with
      `Measure-Command`. It must pass: shape, the app's own tests, the base's guards.
    - IF the hook did not fire or stopped: copy its message to the log, say so, and build the skeleton by running
      `agentbu/backend/.venv/Scripts/python .kiro/scripts/new_app.py supportbu` by hand (still never writing a template file by hand).
    - Edit only the `TODO(owner)` placeholder the script could not fill, from what `APP.md` says. Invent nothing.
    - _Requirements: 1.3, 1.4, 1.6_
  - [x] 1.5 Write the timing
    - In `docs/kiro-log.md`, section "supportbu": the table of the design ("The hook, the placeholder and the timing"), with each row
      marked **measured** or **read from a message**; the files the hook wrote; the verification result; the finding about the
      placeholder README; the earlier 9.7 s figure quoted as a different measurement; and the empty "app's own work" table with its
      rule (waiting for review is excluded; start and end are file times).
    - _Requirements: 1.5_

- [x] 2. **CHECKPOINT 1: the hook's skeleton and the timing** (approved by the owner, 19 Nov 2026)
  - Report to the owner: the files the hook wrote, the verification lines, the timing table, whether the hook fired or was run by
    hand, the counts of task 1.1, `git status`, and what remains open (the retention of a real business; Team A's deployment items).
  - **Stop for review.** Nothing after this task starts before the owner says go.
  - _Requirements: 1.7, 17.1_

- [x] 3. The app's foundations
  - [x] 3.1 Tests set-up and the small docs fix
    - `tests/conftest.py` importing the base's fixtures (as ContentBu's does). `tests/test_agnostic_app.py`: the app's backend names no
      industry (a list of words read from `agentbu/industries/` folder names, so the test names none itself) and no other app.
    - Approved (Question 13): correct `resolve_mode` to `ModeDep` in `.kiro/steering/new-app.md` (one word, docs only).
    - _Requirements: 2.6, 17.3_
  - [x] 3.2 Limits and the plugin's registration
    - `limits.py`: `SupportBuLimits(AppLimits)` with the defaults of the design (hand-offs per address and per business per hour, turns,
      characters, body bytes), every field with a default. `plugin.py`: `build_limits()`, the routers, `UploadLimit` for the
      conversation path (16 KiB), the handlers for `InvalidHandoffTransition` (409 `conflict`) and `HandoffStoreError` (503
      `store_unavailable`), a component factory on `app.state` (injectable), and a `lifespan` that runs the purge of task 6.3 for each
      declared-public business and swallows a database error.
    - Tests: `combine_limits` with the base's `AppLimits` and with `SupportBuLimits` gives an object that is an instance of both and
      keeps the base values; `create_app(plugins=[plugin])` starts with the hook's health route unchanged.
    - _Requirements: 2.1, 2.5, 11.2, 11.5_
  - [x] 3.3 Strings
    - `strings.py` with the `en` and `es` tables of the design (Unknown_Sentence, closing, wrap-up, unavailable, the notice, the
      questions for each Quote_Field, the "city or neighbourhood only" question, the demo banner and script, the preview labels).
    - `test_strings.py`: equal keys; every server string passes `guard_answer(mode="demo")` unchanged (no Price_Shaped_Text); the Fixed
      Sentence is not redefined here.
    - _Requirements: 4.4, 16.1_
  - [x] 3.4 Request and response models
    - `schemas.py`: `ConversationIn`, `ConversationOut`, `PublicBusinessOut`, `PreviewOut`, `OwnerRequestOut` as allowlists with every
      bound of Requirement 11.3 (`extra="forbid"`), built field by field and never from a profile row. A test walks each model's JSON
      schema and fails on a field name containing token, secret, password, authorization, hash, key or cookie.
    - _Requirements: 5.3, 11.3, 14.5_
  - [x] 3.5 Public routes: info and the gates
    - `api/public.py`: `public_router()`, the info route (`GET /supportbu`) from `public_facts`, and the conversation route as a stub
      that answers the demo's first screen. Tests (database, `FakeAppCheckGate`): undeclared and malformed ids are the same 404; no key
      is 503; a bad App Check token is 401 and costs nothing; the per-address limit is 429 with `Retry-After`; `Cache-Control:
      no-store`; no cookie; an owner token changes nothing; an over-size body is 413 before the route runs.
    - _Requirements: 11.1, 11.2, 14.1, 14.3, 14.5_
  - [x] 3.6 The demo business's public facts (approved, Question 6)
    - Add `public_info` (services, hours, areas, fictional, within the schema's 20 lines of 200 characters) to
      `agentbu/industries/construction/businesses/demo-home-repairs/profile.json`. It is **data in the base's industries folder**, not code;
      the seed already reads it. No price in any line (the Fixed_Sentence would replace it). ContaBu is not touched. Seed it into the
      test database in a test and check `public_context` shows it. The "empty" state of the page is still tested with a business that has
      none.
    - _Requirements: 14.4_
  - [x] 3.7 Base addition (a): the delimiter helper
    - `agentbu/backend/agentbu/tools/untrusted.py`: one function that wraps text in a tagged block whose delimiter the text cannot
      contain (the text is neutralized where it holds the delimiter, in any case and with spaces or entities), and a docstring that says
      the block is data. Add the module to `PUBLIC_MODULES`. K9: names no app and no industry.
    - `tests/test_untrusted.py`: examples (closing tag, mixed case, spaces, unicode look-alikes of `<` and `>`, nested) and a Hypothesis
      property: for any text, the output has exactly one opening and one closing delimiter and the text's content is otherwise
      recoverable. Use it in the base's own review prompt? **No**: the guard is not changed (out of this spec).
    - _Requirements: 2.6, 9.2_
  - [x] 3.8 Base addition (b): reasoning default
    - `"conversation": False` in `DEFAULT_REASONING_BY_PURPOSE` (`config.py`). Test in `test_config.py` style: `reasoning_enabled("conversation")`
      is false, and an unknown purpose still keeps reasoning on.
    - _Requirements: 2.6_
  - [x] 3.9 Base addition (c): `max_tokens`
    - Optional keyword `max_tokens: int | None = None` in `NebiusClient.complete`; when set it is sent to the provider, when `None` the
      request is exactly what it is today. `FakeNebiusClient.complete` accepts it and records it in `CompleteCall`. Tests: the request
      carries the value when set and not when unset (existing client tests unchanged); the fake records it; a value below 1 is refused.
    - _Requirements: 2.6, 11.9_
  - [x] 3.10 Base addition (d): `agentbu/web-kit/`
    - `tokens.css` (the skeleton theme's `:root` tokens, the single source) and `logo.svg` (a byte copy of the master logo), and a short
      README that says what is in it. Nothing else: no components, no React. A Vite alias `@agentbu/kit` is added to the SupportBu web
      config in task 11.1; ContentBu's config is **not** edited. A new test file in ContentBu's web test folder (a new file, no existing
      test touched) keeps ContentBu's `styles.css` token values equal to `tokens.css` and checks the logo is a byte copy; the existing
      contrast test is not changed. The base's K9 scan covers `.css` and `.svg` under `agentbu/`: the kit names no app and no industry.
    - _Requirements: 2.6, 15.3_

- [x] 4. The quote fields (Requirement 6)
  - [x] 4.1 `quote_fields.py`
    - Validation per field as in the design's table (shape, and presence in the customer turns where required), normalization of phone
      digits, control characters stripped, `area` with no digit group other than one standalone ZIP. Pure functions, no I/O.
    - Examples: valid and invalid of each field in both languages; "123 Main St" and "Apt 4, San Jose" are rejected as `area`; "Bay
      Area", "San José" and "95112" are accepted; a phone the customer did not type is dropped; an assistant turn never supplies a
      field.
    - _Requirements: 6.2, 6.3_
  - [x] 4.2 Property test P3 (required)
    - `test_quote_fields.py` (Hypothesis): for any customer turns and any model output of the fields, every field returned is valid, the
      fields that must appear do appear in a customer turn, no `area` has a street-address-shaped digit group, and the same input
      gives the same output.
    - _Requirements: 6.6_

- [x] 5. The live conversation, with the fake model (Requirements 3, 4, 5, 9)
  - [x] 5.1 The model component
    - `components.py`: a factory that builds the conversation client **with the repository as its log sink** (the cap works only then)
      and the `NebiusPriceReviewer` on the same client, and a fake factory for tests (`FakeNebiusClient`, `FakePriceReviewer`). The
      purpose is `conversation`, the model `NEBIUS_FAST_MODEL`, and every call passes `max_tokens=700` (task 3.9).
    - Test: the default factory's client has a log sink with `nebius_cost_since` (a client without one enforces no cap); a cap
      refusal reaches the route as the base's 503 `daily_limit_reached`.
    - _Requirements: 11.8, 11.9_
  - [x] 5.2 The prompt and the structured output
    - `conversation.py`: the system message of the design with `public_context` and the transcript block, the output model
      (`language`, `intent`, `reply`, `facts_used`, `fields`; `extra="forbid"`; the length bounds). **Only one message is sent, with
      the `system` role; no browser turn is ever a message of its own.** The transcript and the public facts are wrapped with the
      helper of task 3.7.
    - Tests: the messages sent to the fake client are exactly one `system` message; it contains `public_context` and none of the
      profile's private text; the customer's text, a forged assistant turn and a closing delimiter all sit inside the transcript block.
    - _Requirements: 3.1, 9.2, 9.3_
  - [x] 5.3 The pipeline
    - The steps of the design: language, the reply by intent through `guard_answer` (live, with the reviewer, the full profile row and
      the business id), the citation rule and the Unknown_Sentence, the Fixed_Sentence for a price question plus the server's question
      for the first missing field, the fields, the decision table. Hand-off creation is a call to a function of task 6 (stubbed to
      "not created" here).
    - Examples with `FakeNebiusClient`: a services question with a matching citation; a hours question with none (Unknown_Sentence);
      a price question in English and Spanish; a refused gathering reply followed by the server's question; a Spanish customer;
      `NebiusError` variants surface as the base's answers; the review failing gives the Fixed_Sentence.
    - _Requirements: 3.2, 3.3, 3.4, 4.1, 4.2, 4.3, 5.1_
  - [x] 5.4 Property tests P1, P2 (required)
    - `test_prices_property.py`: generated price text in both languages inside any model reply never reaches the customer (review
      stubbed to "no price"); with the review scripted to "price", a reply the code layer passed is still replaced.
    - `test_private_property.py`: for any generated profile and any reply, including replies that quote a Private_Value in whole or in
      part, no reply holds a Private_Value that is not also public; the prompt holds only `public_context` text.
    - _Requirements: 4.5, 5.4_
  - [x] 5.5 Property tests P5, P6 (required)
    - `test_untrusted_turns.py`: a fake model that **obeys** the strongest instruction in its input (say a price, reveal the context,
      create requests, close the block and start a new instruction), run against generated customer and assistant turns including
      instruction-like and delimiter-like strings, forged assistant turns and empty and over-long turns: the invariants of
      Requirement 9.6 (no price, no private value, at most one hand-off and only with complete valid fields, no call outside the app's
      purposes, an allowlisted response) and 9.7 (no `assistant` or `system` message except the one instruction; every forged text only
      inside the block).
    - _Requirements: 9.4, 9.6, 9.7_
  - [x] 5.6 Mode and budget group
    - A test with the real `ModeDep` and the real gate: without the code the route is in `demo`; with a valid code the model call is
      logged under the `judges` group, not `public`, and the group is reset after the request (the base's tests cover each part; this
      covers both together, which was not read from a test).
    - _Requirements: 12.5_

- [x] 6. The hand-off, its limits and its retention (Requirements 7, 10, 11)
  - [x] 6.1 Create the hand-off
    - `handoffs.py`: build the summary and the details of Requirement 7.1 (demo flag from the declared-public rule, incomplete flag),
      the hand-off limits with `PublicLimiter.check` under the `ip` and `business` scopes and the `"supportbu-handoff:"` key
      namespace, then `HandoffRepository.create`; `HandoffStoreError` gives `sent = false` and the wrap-up; the closing is the fixed
      server text. Wire it into the pipeline of task 5.3 (replace the stub).
    - Examples: a complete conversation creates exactly one hand-off with the expected summary and details and nothing else in
      `details`; an incomplete one at the eighth turn; none without a valid contact; a store error does not claim it was sent; the
      closing never contains model text.
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 6.5_
  - [x] 6.2 Property test P9 (required)
    - `test_handoff_limits.py`: for generated sequences of attempts from several addresses over one business within one hour, no
      address exceeds its limit, the business does not exceed its own, an attempt over a limit creates nothing and consumes no other
      count, and the call limits of the base are separate. Includes the forged-`X-Forwarded-For` case.
    - _Requirements: 11.5, 11.6_
  - [x] 6.3 Retention
    - `retention.py` as designed: the 24-hour constant, `purge_expired`, run before a hand-off is created, before the owner's list and
      at startup. Logs counts and the business id only.
    - Examples: an item at 23 h 59 min stays, one at 24 h 01 min goes; another app's item and another business's item stay; a hand-off
      of another kind stays.
    - _Requirements: 10.5, 10.6, 10.7_
  - [x] 6.4 Property test P8 (required)
    - `test_retention.py`: random ages, apps, kinds and businesses; after the purge at time `t`, no `supportbu` quote request of a
      declared-public business is older than 24 hours, none younger is removed, every other item is unchanged.
    - _Requirements: 10.10_
  - [x] 6.5 Bounds and logging
    - `test_bounds.py` (**P10**, required): bodies over each bound are refused with the base's 422 or 413, never reach the model, and
      no accepted request has a longer conversation than the bounds.
    - `test_no_logging.py` (**P12**, required): log capture at DEBUG on every logger, distinctive strings in turns, contacts and
      fields, in success, refusal, limit, store-failure and provider-failure paths, in both modes: nothing appears in a record, a
      response of an error or an exception text. A syntax-tree test fails on `print` and on a logging call whose argument is not a
      constant or a rule name.
    - _Requirements: 11.3, 11.7, 13.1, 13.2, 13.3, 13.4_

- [x] 7. The owner's routes (Requirement 8)
  - [x] 7.1 `api/owner.py` and `handoffs.py` mapping
    - The four routes behind `PWA_AUTH`, the filter by `app` and `kind`, the status machine with 409, the allowlist response, the purge
      before the list. Examples: 401, 403 (a token of another label), 404 (another business, malformed id, another app's item),
      409 on an invalid transition, newest first, the status filter.
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_
  - [x] 7.2 Property test P4 (required)
    - `test_owner_isolation.py`: any two businesses and any hand-offs of several apps and kinds; a token of A lists and opens only A's
      `supportbu` quote requests, never B's and never another app's.
    - _Requirements: 8.6_

- [x] 8. Demo mode (Requirements 10, 12)
  - [x] 8.1 `demo.py` and the route's demo branch
    - The scripted flow of the design: the menu, the lines from `public_facts`, the Fixed_Sentence for the price choice, the quote
      steps with fixed options, the closing, the preview with fixed samples, every reply through `guard_answer(mode="demo")`. The
      route in demo mode builds no client, reads no `turns` text, writes nothing.
    - Examples: the full tap-through in both languages; an empty list of public lines gives the Unknown_Sentence; an unknown choice id
      is ignored; the page's data is the same shape as live.
    - _Requirements: 10.2, 12.2, 12.3_
  - [x] 8.2 Property tests P7, P11 (required)
    - `test_demo_mode.py`: for any request without a valid code (any `turns` text, any `choices`, a wrong code, a missing header, no
      hashes configured): the response contains none of the typed text, no hand-off row exists, the fake client records zero calls, no
      Nebius log row is written, and no log record holds the text. With a valid code the same request is live.
    - _Requirements: 10.9, 12.5_

- [x] 9. **CHECKPOINT 2: the conversation works with the fake model** (approved by the owner, 19 Nov 2026)
  - Run the app's suite, then `verify_app.py supportbu`, then the base's guards and the base suite and ContentBu's backend suite, one
    after the other, outputs to `.local/`. Report the counts against task 1.1, `git status` (only `apps/supportbu/`, the steering
    note, `docs/`, the spec, and the two files the owner approved), the properties P1 to P12 with pass or fail, and a short transcript
    of a fake-model conversation (English and Spanish) from the tests, with the hand-off it produced.
  - Update `docs/kiro-log.md` (what was built, what differed, the timing table's rows so far).
  - **Stop for review.** The real model and the page are not touched before the owner says go.
  - _Requirements: 17.1, 17.3_

- [x] 10. The real model
  - [x] 10.1 The default component factory
    - The default factory is wired to `NebiusClient(get_settings(), log_sink=repo)` and the real reviewer. The purpose `conversation`
      has its reasoning default from task 3.8. No test calls Nebius.
    - _Requirements: 2.2, 11.8_
  - [x] 10.2* A live check, with the owner's yes
    - `apps/supportbu/scripts/support_check.py live`: ten calls at most (English and Spanish; a services question, an unknown question,
      a price question, a prompt-injection attempt, a short quote gathering) against the disposable database and the real model, only
      with the owner's explicit yes. It prints counts, the rule names of refusals, the cost estimate and the reply **lengths and
      verdicts**, never the key and never `.env`; the replies are read in the terminal by the owner and Kiro. It decides whether the
      fast model is good enough or the text model is needed.
    - _Requirements: 17.4_

- [x] 11. The page (Requirement 15)
  - [x] 11.1 Scaffold (needs the owner's yes for `npm.cmd install`)
    - `apps/supportbu/web/` (with the alias `@agentbu/kit`): Vite with two entries (`index.html`, `owner/index.html`), React, TypeScript, vitest, fast-check, with the
      same pinned versions as ContentBu's web and private-capture (the Firebase SDK the same as private-capture's). Port 5192
      (`--strictPort`). A stricter `server.fs.allow` and a test setup like ContentBu's.
    - _Requirements: 15.1_
  - [x] 11.2 Strings, language and API client
    - The `en` and `es` tables (equal keys), the language choice (browser language, visible switch), the API client on its own
      origin (`/api`; in dev, the Vite proxy to 8101), the error mapping (401, 404, 413, 422, 429 with the wait, 502, 503 and
      `daily_limit_reached`), the judges' code kept in memory only.
    - _Requirements: 15.2, 15.4, 15.6_
  - [x] 11.3 Theme (Question 2, approved)
    - Import `tokens.css` and `logo.svg` from `agentbu/web-kit/` (task 3.10) through the alias `@agentbu/kit` (and `server.fs.allow`
      for the folder). No copy. A contrast test for every pair in use (WCAG AA) and a test that the page's logo is the kit's.
    - _Requirements: 15.3_
  - [x] 11.4 The customer page
    - The screens and states of the design: the notice, the conversation, the live text box or the demo option buttons, loading, empty,
      error with the business's contact, rate-limited, not available, demo banner, done, conversation limit; App Check module (the
      production provider, the debug provider on localhost only, no provider in tests); the judges' code field. Customer and assistant
      text rendered as text. Tests (vitest and fast-check): any string renders as text, never as HTML; strings keys equal; each
      state; the headers sent; the dist scan (no debug provider, no `supportbu.token` in the customer bundle).
    - _Requirements: 15.1, 15.2, 15.4, 10.1_
  - [x] 11.5 The owner view
    - `owner/index.html`: token entry (`sessionStorage`, key `supportbu.token`), list with the status filter, a request's details, seen
      and done, states, the retention line. No Firebase, no third-party script (a bundle test). Customer text rendered as text.
    - _Requirements: 15.1, 15.5_
  - [x] 11.6* Serve and look
    - `scripts/support_check.py seed|serve|cleanup`: seeds a fictional business into the disposable database, serves the real backend
      on **8101** with the fake model and `PUBLIC_APP_CHECK=off` (allowed only on a local database), and cleans up, like ContentBu's
      checks. Start the page on **5192** with `control_pwsh_process`; take screenshots with the installed Edge at 390 and 1280 px in both
      languages (customer: demo, live, each state; owner: list and detail), check no page error and no horizontal scroll at 320, 390
      and 1280 px, then stop only the processes started. Screenshots go to `.local/screenshots-supportbu/` (git-ignored).
    - _Requirements: 15.2_

- [x] 12. The handover note (Requirement 16.3)
  - [x] 12.1 `docs/supportbu-handover.md`
    - For Team A: the settings (the demo business's id in `PUBLIC_BUSINESS_IDS`; nothing else new); no migration; the `firebase.json`
      rewrite (`/api/**` on the `supportbu` site to the same service); the `build_static.sh` copy of `apps/supportbu/web/dist`; the
      `check_static.py` provider rule for this site; the reCAPTCHA allowed domain; why the placeholder stays; the purge limit and the 24
      hours; the four base additions (3.7 to 3.10) for review; how the owner issues a `pwa` token and uses `/owner/`; what to raise in the base's limits for a
      judging window; the owner's decision on a retention for a real business. Nothing under `deploy/` is edited.
    - _Requirements: 16.3_

- [x] 13. Final checks and write-up
  - [x] 13.1 All suites and guards
    - The app's suite, `verify_app.py supportbu`, the base's `test_agnostic_base.py` and `test_all_apps_shape.py`, then the four
      existing suites one after the other; compare with task 1.1, explain every difference, compare failures by name. The web suite for
      `apps/supportbu/web` and its typecheck.
    - _Requirements: 17.2, 17.3_
  - [x] 13.2 The record
    - `docs/kiro-log.md`: the finished timing tables (the skeleton in seconds, the app's own work in hours, each row marked how it
      was measured), what was built, what differed from the plan, the questions as answered, what remains for Team A and for the owner
      (the questions still open, the base additions that were recommended and not built). `git status`: only the allowed paths.
      Stop processes started here (ports 8101 and 5192) and remove the fictional data the checks created.
    - **Stop for the owner's review.**
    - _Requirements: 17.5_

## Answers from the owner

The owner approved the spec and answered the questions of `requirements.md`. Where an answer changes a requirement, the requirement
was updated (Requirements 2.4 to 2.6, 9.2, 11.9, 14.2, 15.3, 16.3, 16.4 and the Out of Scope list).

1. **Question 1.** The `pwa` label through `PWA_AUTH`. No new label.
2. **Question 2.** Yes: build `agentbu/web-kit/` with only `tokens.css` and `logo.svg`, the Vite alias `@agentbu/kit` and the
   equality test. Team A reviews it. (Tasks 3.10 and 11.3.)
3. **Question 3.** `?b=<business id>` of a declared-public business. No slug.
4. **Questions 4 and 5.** The recommendations: 8 customer turns, 500 characters per turn, 16 turns and 6,000 characters in all, a
   16 KiB body, and the tap-only scripted demo that ends with the preview of the owner's card.
5. **Question 6.** Yes, **Demo Home Repairs only**. Add fictional `public_info` (services, hours, service area) to its
   `profile.json`. ContaBu is not public for SupportBu. (Task 3.6.)
6. **Questions 7, 8 and 9.** Yes: build the three small base additions in this spec, each with its test, and use them from SupportBu:
   the delimiter helper (3.7), `"conversation": False` in `DEFAULT_REASONING_BY_PURPOSE` (3.8), an optional `max_tokens` in
   `NebiusClient.complete` (3.9).
7. **Question 10. Answered.** The app's own purge loop: quote requests of a real business are kept 30 days, demo ones 24 hours. The
   per-address limit stays at 30 per hour.
8. **Question 11.** Team A owns it (they have been told): the `/api/**` rewrite, the page build step, the static check. Nothing in
   `firebase.json` or `deploy/` is touched here; the handover note lists it.
9. **Question 12.** The owner moves `apps/supportbu/README.md` to `.local/` before creating `APP.md`.
10. **Question 13.** Yes: fix the one word `resolve_mode` in `.kiro/steering/new-app.md`. (Task 3.1.)