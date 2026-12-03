# Implementation Plan: reviewbu

## Overview

The brief's order, with four stops for the owner. **Every checkpoint leaves something that works**, because the budget is fixed
(2 Dec and about 400 Kiro credits; I cannot read the credit meter, so I report what each task did and the owner watches the total).
If the budget ends first, the work stops where it is and `docs/kiro-log.md` ("ReviewBu: timing") says honestly what works and what
does not.

| Checkpoint | After | What works at that point |
|---|---|---|
| **1** | task 1: the skeleton and this spec | `verify_app.py reviewbu` passes; the spec is ready to read. **Nothing more is built.** |
| **2** | tasks 2 to 6: the draft works end to end with the fake model | the owner's four routes, the checks, the hand-off, the limits and the seven properties, proved by tests with no network; the server can run locally with the fake model |
| **3** | tasks 7 and 8: the owner page | the page against a local fake backend, English and Spanish, phone and desktop |
| **4** | tasks 9 and 10: one real-model run, the handover note | what the real model did with a fixed set of invented reviews; the note for Team A |

Order inside a checkpoint puts what the safety claims stand on first (the pure check function, then the routes) and what is
polish last (the page's states and screenshots). **If time runs short, cut in this order:** the screenshots (8), the page's list
filter and Spanish polish of empty states (7.5), the live run's second round (9.3), then the page itself (7; the API at checkpoint 2
is already usable with `curl`). **Never cut:** the seven properties, `verify_app.py`, the base's guards, K9, the no-logging test.

Property tests (P1 to P7) are **required**. Other tests are written inside the task they belong to. No test calls a network or the
real model. Tasks marked `*` are optional.

Working rules for every task:

- **Branch `reviewbu`**, from `main` at `d9ee66a` (the brief is one commit above it). No push, no merge, no commit: the owner commits
  before each round. `git status` at each checkpoint shows only this work's paths.
- **Never read `.env`.** No cloud command (`gcloud`, `firebase`, a deploy, a migration against production). Database tests use the
  throwaway `*_test` database through `TEST_DATABASE_URL` (Question 11: the owner exports it in the shell I use).
- **Files.** Only `apps/reviewbu/`, `.kiro/steering/reviewbu.md`, `.kiro/specs/reviewbu/`, `docs/` and, **if approved**, the two base
  lines of task 2. Never `deploy/`, `firebase.json`, `.firebaserc`, `.github/`, `alembic.ini`, ContentBu or SupportBu.
- **No name of another app, no industry and no business** anywhere in `apps/reviewbu/backend/` (tests and comments included).
- **Ports.** 8001, 5174, 5175 and 5191 are the owner's. Use **8101** (backend) and **5193** (Vite, `npx vite --port 5193
  --strictPort`) only if needed, start them with the process tool, keep the id and stop only that process. A taken port: stop and say.
- **Linux.** Python is `agentbu/backend/.venv/bin/python` (the base's virtualenv, with the app installed editable after task 5.1);
  `npm`, `npx`. Files are written with the file tools; a multi-line script goes under `.local/` and runs as one short command; each
  command has one purpose.
- **Two suites share one test database:** run reviewbu's, the base's, SupportBu's and ContentBu's one after the other.
- **No new dependency** in any `pyproject.toml` or `package.json` beyond the skeleton's and the page's pinned versions (the same as
  SupportBu's web); task 7.1 asks first.
- **Owner-facing strings** in English and Spanish tables with equal keys. Code, comments and docs in English.
- **The log.** After each task, write its start and end time (shell clock) and what was run in "ReviewBu: timing".

## Tasks

- [x] 1. The skeleton, the spec and the timing (Requirement 1)
  - [x] 1.1 `apps/reviewbu/APP.md` created with the owner's text; the hook's recipe built the skeleton (`new_app.py reviewbu`, 9 files);
    `verify_app.py reviewbu` passed (shape; 3 tests; 17 guard tests). Times in `docs/kiro-log.md`.
  - [x] 1.2 The facts checked against the code, the four questions answered, and `requirements.md`, `design.md`, `tasks.md` written.
  - [ ] 1.3 **CHECKPOINT 1. Stop for the owner's review.** The owner answers Questions 1 to 11 (a line each is enough), exports
    `TEST_DATABASE_URL` for round 2, and commits.

- [ ] 2. Round 2 starts: answers and baseline (about 0.5 h)
  - [ ] 2.1 Write the owner's answers at the top of this file ("Answers from the owner"); where an answer differs from the
    recommendation, change the requirement or the design line it touches before any code.
  - [ ] 2.2 Baseline: run, one after the other, the base suite, SupportBu's suite and the app's three skeleton tests, with output
    redirected to `.local/reviewbu-baseline-<suite>.txt`; write the counts (passed, skipped, failed, by name) in the log. A failure not
    already known (the log names `test_seed.py::test_cli_reports_error_with_nonzero_exit` without settings) stops the plan.
  - [ ] 2.3 **Base additions, only the approved ones** (Requirement 2.2), each with its own test and its own log line:
    - [ ] 2.3.1 `"agentbu.privacy"` in `PUBLIC_MODULES`; a test that an app importing `agentbu.privacy` passes `check_app`.
      (If the owner chose the fallback: skip, and task 3.5 writes `private_items.py`.)
    - [ ] 2.3.2 `"review_reply": False` in `DEFAULT_REASONING_BY_PURPOSE`; a test that `Settings().reasoning_enabled("review_reply")`
      is false. (If the owner chose the deployment setting: skip and put it in the handover.)
    - [ ] 2.3.3 Run the base suite and `test_all_apps_shape.py`; the counts equal the baseline plus the new tests.

- [ ] 3. The checks, without a model and without a database (Requirements 6, 7; about 3.5 h)
  - [ ] 3.1 `limits.py` (`ReviewBuLimits`), `strings.py` (EN and ES, equal keys, a sentence for every Rule_Name prefix: `empty`,
    `too_long`, `offer`, `promise`, `price`, `private`, `reviewer_detail`, `name`, `number`, `language_unsupported`, `review_failed`,
    `review_unavailable`), `events.py` (the one door to logging). Tests: key parity, event refuses text, `events.py` is the only
    module importing `logging`.
  - [ ] 3.2 `review.py`: `clean_review` (privacy `clean`; the 1500-character bound is checked by the schema, not here), `first_name_of`
    (2 to 30 letters or `None`), `summary_of`. Tests: examples, and that a cleaned review holds none of the planted phone, email or long
    number.
  - [ ] 3.3 `checks.py`, step by step, each with its example tests: shape, offers (through `NoOfferCheck` with a `Network`),
    promises (`PROMISE_RULES`, with the false friends that must pass), private items (`without_public_contact` then
    `contains_private_item`), names, digit coverage, then `check_reply` with `guard_answer` (`FakePriceReviewer`): the guard's fixed
    sentence is never returned; `demo` mode when a code step refused (the fake reviewer is not called) and `live` otherwise.
  - [ ] 3.4 **P1 (pure part), P5, P7** with Hypothesis (at least 100 examples each, no database): the strategies of the design's
    table; P1 against `find_prices`, `find_offers`, `PROMISE_RULES`, `leaked_private_values`; P5 for names of one to four words with
    accents; P7 for digit runs.
  - [ ] 3.5 `test_agnostic_app.py` (K9, words read from `agentbu/industries/`, the same method as SupportBu's) and
    `verify_app.py reviewbu`. (Fallback only: `private_items.py` and its difference test.)
  - Leaves: a tested `check_reply` that clears any text. **Cut line:** none; this is the app's safety.

- [ ] 4. The prompt and the draft, with the fake model (Requirement 5; about 2 h)
  - [ ] 4.1 `prompt.py`: `ReplyModelOut` and `build_messages`; three `untrusted_block`s (public facts, review, reviewer). Tests: the
    blocks and their delimiters, nothing the owner pasted outside a block, no Private_Value in the messages (every private field of the
    demo profile is searched for), the language instruction in both languages, no industry or business word (K9 reads `prompt.py`).
  - [ ] 4.2 `components.py` (the factory, with the repository as log sink) and `drafting.py` (`draft_reply`): the owner's language
    first, then the model's, then `language_unsupported`; `max_tokens`; `purpose="review_reply"`; `CALL_GROUP` for a listed business if
    Question 7 is yes (reset in `finally`, tested). Tests with `FakeNebiusClient`: the recorded call has the right purpose, model and
    schema; a model that returns another language is refused with its Rule_Name; a failing model raises the base's errors.
  - [ ] 4.3 **P4**: injections as reviews; same output for every review with a safe model output; refusal with an unsafe one; the
    review only between its delimiter. 100 examples, no database.
  - Leaves: `draft_reply` and `check_reply` together: a tested function from a review to a verdict.

- [ ] 5. The hand-off, the limits and the routes (Requirements 3, 8, 9, 10, 11, 12; about 4 h)
  - [ ] 5.1 Install the app in the base's virtualenv (`pip install -e apps/reviewbu/backend`; the one command, no new dependency),
    check that `GET /api/reviewbu/health` answers from a `create_default_app` test client with both other apps installed or not.
  - [ ] 5.2 `handoffs.py` and `retention.py`: create, `get_ours`, `is_ours`, `to_owner` (no draft for `done`), `open_count`,
    `take_draft_slot` (the `PublicLimiter` business scope with the key `reviewbu-draft:`). Tests (database): isolation by business,
    app and kind; retention at 24 hours and 30 days for the item's `demo` flag and for a listed business; the open cap; the slot
    counted apart from another app's limits.
  - [ ] 5.3 `api/owner.py` and `plugin.py`: the four routes under `PWA_AUTH`; `POST /replies` per the pipeline (own text skips the
    slot and the model); approve; delete; `HandoffStoreError` and `InvalidHandoffTransition` caught inside the routes (no
    `exception_handler`; a test registers the app **with and without** the other app's plugin and sees the same answers). Route
    tests: auth (401, 403, 404), the 409s, the 429 with `Retry-After` and the page's message key, the refusal as a 200 with only
    Rule_Names, "refused is not stored", the list order and filters, the approval re-check with an edited text.
  - [ ] 5.4 **P1 (route part), P2, P6** with the database (at least 25 examples each, the number written in the test); P2 against the
    original review held by the test.
  - [ ] 5.5 **P3**: marker text through every path; no log record, no answer, no exception holds it; the syntax-tree tests (`print`,
    `logging`).
  - [ ] 5.6 `scripts/serve_fake.py` in `apps/reviewbu/scripts/`: a local server on 8101 with the fake model and a seeded demo business
    in a `*_test` database, printing the business id and a `pwa` token to a git-ignored file under `.local/` (never to the log). Used
    by task 7. Started with the process tool; stopped by id.
  - Leaves: a working API, proved with no network.

- [ ] 6. **CHECKPOINT 2** (about 0.5 h)
  - [ ] 6.1 Run, one after the other: reviewbu's suite, the base's, SupportBu's, ContentBu's backend; `verify_app.py reviewbu`. Counts and
    skipped, by suite, in the log; a table of what changed against the baseline (reviewbu new; others equal).
  - [ ] 6.2 A short curl session against the fake server (draft, refused draft with an injected price, approve an edit, copy text
    returned, list, delete, the 11th draft), outputs without review text in `.local/reviewbu-curl.txt`.
  - [ ] 6.3 Write the checkpoint's entry in the log: what works, what was proved, what was not (the real model), the files, the times of
    tasks 2 to 5. **Stop for the owner's review** (and commit).

- [ ] 7. The owner page (Requirement 14; about 4 h). **Ask the owner before 7.1 if the dependencies are not the same as SupportBu's.**
  - [ ] 7.1 Scaffold `apps/reviewbu/web` (Vite, React, TypeScript, vitest, jsdom, fast-check, the same pinned versions as
    SupportBu's page; `@agentbu/kit` alias to `agentbu/web-kit`), one entry `index.html`, no Firebase, no third-party script.
  - [ ] 7.2 `api.ts` (typed calls, the token in `sessionStorage` under `reviewbu.token`, the business from `?b=`), `strings.ts` (EN and
    ES, equal keys, every Rule_Name prefix a sentence, the limit message with the minutes), language switch (`reviewbu.lang`).
  - [ ] 7.3 The form (review, stars, reviewer's name, language), the draft box with "Approve", "Try again", "Write my own"; the
    refused state with Rule_Names; the limit state keeping the form; after approval "Copy" and the line "Nothing was posted. The
    approved text is not kept here."
  - [ ] 7.4 The list of drafts waiting and replies approved, "Delete", empty, loading and error states in both languages.
  - [ ] 7.5 *Status filter and the contrast/theme tests (colours only from the kit's tokens; every pair in use meets the same ratio the
    base's test requires).
  - [ ] 7.6 Web tests: strings parity, storage (token in `sessionStorage` only, nothing of the review in either storage), the states,
    fast-check on the Rule_Name to sentence mapping. `npm run typecheck`, `npm test`, `npm run build`.

- [ ] 8. **CHECKPOINT 3** (about 1 h)
  - [ ] 8.1 Playwright against 5193 and the fake server on 8101: the form, a drafted reply, a refused one, a refused approval, the
    limit, the list, in English and Spanish at 390 and 1280 px; no page error, no horizontal scroll at 320, 390, 1280. Screenshots in
    `.local/screenshots-reviewbu/` (git-ignored).
  - [ ] 8.2 Log: what works, what was proved, what was not (the real model), the files, the times of tasks 7 and 8. **Stop for the
    owner's review** (and commit).

- [ ] 9. One run with the real model (Requirement 15; about 1 h). **Needs the owner:** the Nebius key in the shell (never read from a
  file by me) or the owner runs the script. Without it this task and 10.2 are reported as not done.
  - [ ] 9.1 `apps/reviewbu/scripts/real_check.py`: about 14 invented reviews (English, Spanish, mixed; a question about hours; a
    question about a price; a complaint; a review with a phone, an email and a street number; two injections; a one-word review; a
    review with 5 stars and a name) against Demo Home Repairs, through the real `draft_reply` and `check_reply`. It prints, for each,
    **only**: the case id, the outcome, the language, the length, the Rule_Names and the time; never a review or a draft. The drafts go
    to a git-ignored file the owner may read, not to the output.
  - [ ] 9.2 Run it once (about 14 drafts, 28 model calls; the cost is read from the call log and written in the log). Report: how many
    drafted, how many refused and by which Rule_Name, the share of `number:uncovered` and `promise:*` (Question 9), the language
    chosen, the time per draft.
  - [ ] 9.3 *If the refusal rate is high for a reason in the prompt or in a constant (not in a safety rule), change the prompt or the
    constant and run once more. A safety rule is never weakened to raise the number of drafts; if one looks wrong, it goes to the
    owner as a question.
  - Leaves: measured behaviour of the real model, or an honest "not run".

- [ ] 10. The handover and the final write-up (Requirement 15; about 0.5 h)
  - [ ] 10.1 `docs/reviewbu-handover.md` for Team A, as in the design's "Handover"; what was proved (with the counts) and what was not.
  - [ ] 10.2 `docs/kiro-log.md`: the timing table complete (skeleton column and the app's own work by task, in hours), the base
    additions, the questions' final answers, and the credits the owner reports. `README.md` of the app and `.kiro/steering/reviewbu.md`
    updated with the routes and the rules (the steering note keeps the text of `APP.md` and adds the truth about what was built).
  - [ ] 10.3 Final run: the four suites, the web suite, `verify_app.py reviewbu`; `git status` lists only this work's paths.
    **CHECKPOINT 4. Stop for the owner's review.**

## Answers from the owner

_(To be filled at Checkpoint 1: Questions 1 to 11 of `requirements.md`.)_

## Estimate

About 17 h of work in the order above: 10.5 h to Checkpoint 2 (tasks 2 to 6: 0.5 + 3.5 + 2 + 4 + 0.5), 5 h to Checkpoint 3 (tasks 7
and 8), 1.5 h to Checkpoint 4 (tasks 9 and 10). The log records the measured time of each task; the estimate is only for deciding what
to cut.
