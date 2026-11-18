# Implementation Plan: business-data

## Overview

This plan builds the hybrid contest's core first, then the parts that need the base. Order:

1. **The contest core, in the private-capture module** (tasks 1 to 7): CSV intake, the code layer, on-device classification, the two columns with
   corrections, **checkpoint with the real model in the owner's Chrome** (task 5), mixed transactions with the owner's percentage, the 200-case evaluation.
2. **The base** (tasks 8 to 10): sending business rows and the route that stores them, the facts, the cloud explanation.
3. **Hand-over** (tasks 11 and 12): example business, README, manual check, log, final checks.
4. **Optional** (task 13): retract what was sent.

All property tests B1 to B10 are **required**. Other tests are written inside the task they belong to. Firebase and the models are always faked in automated tests; no
test makes a live Firebase or Gemini call. The live calls are the owner's checkpoint, the owner's evaluation run and the manual checks.

**The plan stops at task 5.** Do not start task 6 until the owner confirms the checkpoint. The plan also stops before task 1 for the owner's review of this spec and the answers to the Questions
in `requirements.md`.

Working rules for every task:

- **Never read `.env`.** The Firebase web configuration is the owner's `apps/contentbu/private-capture/firebase-config.local.json` (git-ignored). If it is missing, say so and stop that task.
- **Ports.** 8001, 5174, 5175 and 5191 belong to the owner. This work uses **8101** for its backend and **5192** for its Vite server (`vite --port 5192 --strictPort`), starts them with
  `control_bash_process`, keeps the returned id, and **stops only a process this work started**. If a port is in use, pick another and say which.
- **Every cloud command passes `--project contentbu-73210`.** Production changes go through `deploy/release.sh`; this plan only prepares them.
- **No secrets and no real data** in the repository, logs or `docs/kiro-log.md`: no Firebase value, token, debug token, real bank row, real card, phone or email. Fixtures use invented values, marked as such.
- **Names.** The base names no app and no industry. The module names no industry. Say "home repairs", not the words `test_agnostic_base.py` and `test_agnostic_app.py` forbid.
- **Python** runs from `agentbu/backend/.venv` and `apps/contentbu/backend/.venv`; the two suites share one test database, so run them one after the other. Web tests use `npm test` (`vitest --run`).
- **Code, comments and docs in English.** UI strings in English and Spanish.
- Files are created and edited with the file tools; scripts longer than a line go under `.local/` and run as one short command.

## Estimates and schedule

Estimates are **working hours of this agent plus the owner's review time**, written as `~Nh` per task. They assume the module's existing fakes and patterns are reused, no rework after the checkpoint,
and about 5 to 6 productive hours a day with the owner answering within the day. They are estimates, not promises: the real model (tasks 3 and 5) and the evaluation (task 7) are where they are likely to be wrong.

| Task | Estimate | Owner time | Planned day |
|---|---|---|---|
| 0. Spec review and answers to the Questions | none | about 30 min | Tue 17 (today) |
| 1. CSV intake | ~3h | none | Wed 18 |
| 2. Code layer, third parties, merchant key | ~3h | none | Wed 18 |
| 3. On-device classification | ~6h | 15 min (run the check section) | Thu 19 |
| 4. Two columns, corrections, rules | ~7h | none | Fri 20 |
| **5. CHECKPOINT: real model, two columns** | ~1h | 30 to 45 min | **Fri 20 evening or Sat 21** |
| 6. Mixed and the percentage | ~2h | none | Sat 21 or Sun 22 |
| 7. The 200-case evaluation | ~5h | 45 min (review labels) + 15 min (real run) | Sun 22 to Mon 23 |
| 8. Send and the base route | ~7h | none | Tue 24 |
| 9. Facts and visibility | ~4h | none | Wed 25 |
| 10. Cloud explanation | ~4h | 15 min (consent text, one real run) | Thu 26 |
| 11. Example business, hand-over | ~4h | 30 min (manual check) | Fri 27 |
| 12. Final checks | ~1.5h | 15 min | Fri 27 |
| 13. (optional) Retract what was sent | ~3h | none | only if there is time |
| **Total (1 to 12)** | **~47.5h** | about 3h | |

Core for the contest (tasks 1 to 7): **~27h, done by about Mon 23 Nov**. Base part (8 to 10): **~15h, done by about Thu 26**. Hand-over (11, 12): **~5.5h, Fri 27**. This leaves **no slack before the
feature freeze on 27 Nov** and three days (28 to 30) for the contest submission, which is not a feature. Triggers to cut, in order:

1. If the checkpoint (task 5) is not passed by **Sat 21**: drop task 10 (the cloud explanation) and ship the Facts as a table. Task 9 stays.
2. If the evaluation (task 7) is not done by **Mon 23**: run it with the 100 first cases, and say so in the report.
3. If task 8 is not done by **Tue 24**: drop the privacy receipt's screen (keep the stored receipt) and the batches (one request of at most 500 rows).
4. Never cut: the code layer (2), the router properties (B1 to B8), the evaluation's real-model run, the route's privacy validator.

If Question 1 is answered with a new token label, add about 1.5h to task 8. If Question 2 is answered with the PWA screen, add about 6h (and cut task 10).

## Tasks

- [ ] 0. Review (no code)
  - [ ] 0.1 Owner reviews `requirements.md`, `design.md` and `tasks.md`, answers the Questions (at least 1, 2, 3, 5, 6, 7, 9 and 16), and says to start task 1. The answers are written into the end of
    `requirements.md` ("Answers from the owner"), and the requirements are updated where an answer changes them.

- [ ] 1. CSV intake (~3h)
  - [ ] 1.1 Types and money
    - `src/transactions/types.ts` (`Cents`, `Label`, `Direction`, `TxnRow`, `MerchantRule`, `OutboundRow`, `Category` and its list), `src/transactions/money.ts` (`parseAmountToCents`, `formatCents`,
      `shareCents`; integers only, no floating point).
    - Tests: 40 amount formats (`$1,234.56`, `1.234,56`, `(12.00)`, `-12`, `12-`, `1,234`, `0.5`, empty, letters), round trip `formatCents(parse(x))`, `shareCents` examples including `.5` rounding and negative
      amounts. A scan fails on `parseFloat`, `Number(` and `toFixed` in `money.ts`.
    - _Requirements: 3.5, 10.4_
  - [ ] 1.2 CSV parser and dates
    - `csv/parse.ts` (state machine, quotes, BOM, CRLF, three delimiters, limits 2 MB and 10,000 rows checked early), `csv/dates.ts` (three formats, calendar validation).
    - Tests: 15 bank-style samples (invented), a quoted field with a comma and a newline, doubled quotes, empty trailing line, a file over each limit, impossible dates (`02/30`, leap years). Property:
      `parse(serialize(rows)) = rows` for generated rows with any of the three delimiters.
    - _Requirements: 3.1, 3.2, 3.6_
  - [ ] 1.3 Mapping and the intake state
    - `csv/mapping.ts` (header guess EN/ES, signature hash of the header cells, split in/out columns, flip sign, date format, save and load under `pc.tx.mapping.<signature>`), and the intake state machine (pure): choose
      file or example, mapping confirmation with the first five rows, row errors (first 20, row numbers only), continue.
    - Tests: guesses for 10 invented headers in English and Spanish; the saved mapping holds no row content (scan of the stored value); a changed header gives a new signature; raw text and rows are not in
      `localStorage`, `sessionStorage`, cookies, the console or the URL (spies).
    - _Requirements: 3.3, 3.4, 3.8_
  - [ ] 1.4 Intake screen (first version)
    - `page/transactions.ts` (intake only): choose a file, "Use the example business" (the invented example file comes in task 11.2; here a three-row placeholder that task 11 replaces), mapping confirmation, errors, empty and
      loading states; strings through a typed table (English now; Spanish arrives in 4.6). Playwright (MCP) on 5192 for the states, screenshots at 390 x 844.
    - _Requirements: 3.3, 3.7, 3.9_

- [ ] 2. The code layer (~3h)
  - [ ] 2.1 Code layer and branded types
    - `codeLayer.ts` (`Raw`, `Cleaned`, `clean`), the four steps of the design (emails, nine-or-more digit groups, phone shapes, account-like tokens), counts by type, marker `[removed]`.
    - Tests: `tests/shared/code-layer-examples.json` (60 invented examples: SSN, 13 to 19 digit cards with spaces and dashes, routing, account, phone in 12 shapes, emails; and 20 safe descriptions that must stay
      unchanged, such as a store number, a check number, a date); idempotence; totality on any string (fast-check); a source-level scan that only `intake` and `codeLayer` mention `Raw`.
    - _Requirements: 4.1 to 4.6, 4.8_
  - [ ] 2.2 Third-party rule and merchant key
    - `thirdParty.ts` (patterns EN and ES, "customer payment" and "payment to a person"), `merchantKey.ts` (the rules of the design).
    - Tests: 30 invented person-to-person descriptions with names and memos in several spellings; 20 non-matching descriptions (a supplier named like a person is expected to stay unchanged); 40 merchant pairs
      that must give the same key and 15 that must differ; the key never holds a digit run of nine or more or the planted name.
    - _Requirements: 5.1 to 5.5_
  - [ ] 2.3 Required property test B2: code-layer items never leave (part 1)
    - **Property B2** (tag `// Feature: business-data, Property B2`), here for the pure part: for any description with planted items, `clean` and `key` outputs contain none of them and no run of nine digits or `@`.
      Completed at task 3.5 and 4.7 with the model and the payload.
    - _Requirements: 4.2 to 4.5_
  - [ ] 2.4 Required property test B4: third parties lose their name
    - **Property B4** (tag `// Feature: business-data, Property B4`) for the pure part (`clean` output). Completed at 4.7 with the payload.
    - _Requirements: 5.1, 5.2_

- [ ] 3. On-device classification (~6h)
  - [ ] 3.1 Real-model check section (the owner runs it; work continues meanwhile)
    - Add a transactions section to `check/` (Requirement 2): three fictional cases (English, Spanish, a person name) through `responseConstraint` with the object schema and with the four-value enum; the four values
      reachable; latency of 20 rows in a row (fresh call each); a network watch during the run; "Copy results" with no text. Add the owner's steps to `check/README.md`.
    - _Requirements: 2.1, 2.2, 6.2_
  - [ ] 3.2 Prompt, schema, strict verdict
    - `prompt.ts` (instruction, `TX_CONSTRAINT`, categories, per-call delimiter, direction), `verdict.ts` (`parseTxVerdict`: exactly `verdict`, `reason`, `category`; reason 1 to 140 characters; unknown category to `other`;
      the enum-only fallback mode selected by a setting).
    - Tests: 13 bad answers (extra key, missing key, `percent` key, uppercase verdict, empty reason, 141-character reason, array, nested object, text around the JSON, `null`, a number, two JSON objects, an
      instruction echo) all fail; a description with "ignore previous instructions" does not change how the prompt is built; the percentage is not asked for anywhere in the prompt.
    - _Requirements: 6.3, 6.4, 6.8, 10.1_
  - [ ] 3.3 Device port and factory wiring
    - `src/firebase/transactionDevice.ts` (`createFirebaseTransactionDevice`: `deviceOnlyModel` with `TX_CONSTRAINT`, rejects any `inferenceSource` other than `on_device`, 20 s timeout, same Device_State detection),
      `TransactionModelPort` in `ports.ts`. Update `tests/guards.test.ts` on purpose where needed (the classification files must not mention `hybridModel` or any cloud factory), with comments.
    - Tests with the fake `firebase/ai`: the factory is called with `ONLY_ON_DEVICE`; a cloud answer is refused; no Firebase request when the page opens.
    - _Requirements: 1.1, 6.1, 6.2_
  - [ ] 3.4 Basic rules and the router
    - `basicRules.ts` (generic EN and ES rules, examples in comments; they never see amount or date), `router.ts` (group by key, rules first, then model, then basic rules, one call at a time, progress, Cancel, 20 s timeout,
      model failure to `unsure`, never to `business`). Fakes in `tests/fakes/`: `FakeTransactionModel` (scripted answers, failures, hangs, delays, a call log), reuse `SpyNetwork` and `MemoryStorage`.
    - Tests: each Device_State; a ruled merchant makes no model call; a failure leaves `unsure`; Cancel keeps what is done; `downloadable` and `downloading` use basic mode; no call for a key already answered.
    - _Requirements: 6.5, 6.6, 6.7, 7.1, 7.2, 7.4, 8.1_
  - [ ] 3.5 Required property tests B7 and B8a
    - **Property B7: Only the device classifies** and **Property B8a: No request during classification** (extend `no-network.property.test.ts` to the transactions path). Tags `Property B7`, `Property B8`.
    - _Requirements: 6.1, 6.2, 7.4_
  - [ ] 3.6 Required property test B3: unsure is never sent (the pure part)
    - **Property B3** on `columnOf` and the router output: `unsure` and `mixed` without a percentage are in the Stays_Column whatever the model returns. Completed at 4.7 with the payload.
    - _Requirements: 8.1, 8.2_

- [ ] 4. Two columns, corrections and rules (~7h)
  - [ ] 4.1 Columns and moves (pure)
    - `columns.ts` (`columnOf`, `move` with scope `merchant` or `row`, counts), `rules.ts` (`MerchantRule` store on `StoragePort` under `pc.tx.rules`, validated on read, list, change, delete, delete all),
      `payload.ts` (`buildOutbound` with the fixed four fields, 120-character truncation at a word boundary, `batches`).
    - Tests: moves apply to every row of a key and to a later upload; "Only this row" saves no rule; a damaged stored rule set is dropped; a moved person-to-person row still has the generic text; the payload
      builder is fed rows with poisoned reason, key, raw text and rule data and none appears in the output.
    - _Requirements: 9.3 to 9.6, 11.2_
  - [ ] 4.2 The two-column screen
    - `page/transactions.ts` grows the Checking screen (progress, Cancel), the Columns screen (counts, two lists labelled for screen readers, tabs at 390 px and side by side from 900 px, a move button on each row with
      an accessible name), the basic-mode helper (unsure merchants, largest first, three buttons per merchant), the rules list, and every empty, loading and error state. Reasons are inserted as text, never HTML.
    - _Requirements: 6.6, 7.1, 7.3, 8.4, 9.1, 9.2, 9.4, 9.7_
  - [ ] 4.3 Wire the real device
    - Start the Device_Model after a click, show the download button and progress when the state is `downloadable`, show the mode line ("Checked by the model on this computer", "Checked by simple rules on this computer",
      "your rule", "you"), and read the Label_Source from what actually ran.
    - _Requirements: 6.7, 7.1_
  - [ ] 4.4 Strings in English and Spanish
    - `page/strings.tx.en.ts` and `page/strings.tx.es.ts` typed by one interface, a language switch in the page (stored in `pc.lang`), plain Spanish written for the owner. Parity test: same keys, no empty value, no value equal
      to English except an allow list; a scan fails on a literal owner-facing string in `page/transactions.ts`.
    - _Requirements: 16.3_
  - [ ] 4.5 Required property test B6: rules stay on the device
    - **Property B6** (tag `// Feature: business-data, Property B6`): rule sets and sessions generated; no request, Firebase call or log holds a rule key, label or percentage; a ruled merchant is never sent to the model.
    - _Requirements: 9.4, 9.5_
  - [ ] 4.6 Playwright checks (fakes) on 5192
    - Basic mode (no `LanguageModel` in headless Chrome): the unsure helper, a move, the saved rule after reload, the states, both languages, 390 x 844 and 1280 x 800, screenshots in
      `.local/screenshots-business-data/` (git-ignored). Report the server's terminal id and stop only that one.
    - _Requirements: 9.2, 9.7_
  - [ ] 4.7 Required property tests B1, B2 (full), B3 (full), B4 (full)
    - **Property B1: Personal never leaves the device**, **B2** with planted items through the model fake, the payload and the keys, **B3** through `buildOutbound`, **B4** through `buildOutbound` and a move. Oracles
      written from the column rule, not from the implementation.
    - _Requirements: 4.1 to 4.5, 5.2, 8.1, 8.2, 9.6, 11.2_

- [ ] 5. CHECKPOINT: the two-column screen works with the real model in the owner's Chrome (~1h; owner 30 to 45 min)
  - [ ] 5.1 Run everything automated
    - `npm test` and `npm run typecheck` in the module (the existing H1 to H8 still pass; B1 to B4, B6 to B8 pass at 100 or more runs); the base suite and the app suite, one after the other.
  - [ ] 5.2 Hand over
    - Write the section "Try the transactions screen" in `apps/contentbu/private-capture/README.md`: `npm run dev` (5191 is the owner's; the owner picks the port they run), open `/page/`, choose "Use the example business", click the
      check, download the model if offered, watch the Network panel.
    - **Stop. Do not start task 6.** Tell the owner what to try in their own Chrome with the real model:
      1. Run the transactions section of `check/` (task 3.1) and paste the results: the object schema works or not, the latency of 20 calls, and whether any request carried the text.
      2. Load the example business: the columns appear; personal rows (groceries, streaming, a person-to-person payment) are in "Stays on this device"; business rows are in "Goes to the cloud"; a row with a planted
         invented card number shows "1 number removed" and the number is nowhere on screen.
      3. Move one merchant to the other column, reload, load the example again: the rule is applied with no model call (the merchant's label source says "your rule").
      4. The Network panel shows no request while it classifies.
      5. With the model unavailable (another browser, or `LanguageModel` removed), the basic helper asks per merchant and the page says "Checked by simple rules on this computer".
      6. Both languages read well (a quick look).
    - When the owner reports: record the findings in `docs/kiro-log.md` (object schema or enum fallback, latency, how many merchants were wrong, any request), fix Requirement 2.3's decision in `design.md`, and **stop again if any
      request carried a description**.
    - _Requirements: 2, 6, 7, 9_

- [ ] 6. Mixed transactions and the owner's percentage (~2h)
  - [ ] 6.1 Percentage in the router and the screen
    - The percentage dialog (a labelled number input 1 to 99, confirm, cancel), the rule with a percentage, the row showing the percentage and the share, the per-merchant totals, a change that updates unsent rows. The router
      treats a `mixed` answer with no percentage as Stays_Column.
    - Tests: 0 and 100 refused; a changed percentage updates unsent rows but not the stored receipt; the model fake answering `mixed` plus any extra key fails.
    - _Requirements: 10.1 to 10.3, 10.5_
  - [ ] 6.2 Required property test B5: mixed arithmetic is code's
    - **Property B5** (tag `// Feature: business-data, Property B5`): sign, bound, integer, monotone in the percent, equal to the payload amount, the original amount and the percentage absent from every request.
    - _Requirements: 10.4_

- [ ] 7. The 200-case evaluation (~5h; owner 45 min to review labels, 15 min for the real run)
  - [ ] 7.1 The Evaluation_Set
    - `eval/set.csv` (about 200 invented rows: roughly 70 business, 70 personal, 30 mixed, 30 hard cases), `eval/set.labels.json` (the hand label of each row and its category), `eval/set.planted.json` (every planted invented
      Code_Layer_Item and the row it is in). Every value is invented and the file says so at the top of the README. A test fails on a planted item that is a real-looking card number outside the invented list and on a
      description that matches a known real business account pattern.
    - **Owner step:** review the labels (about 45 minutes) and say which are wrong.
    - _Requirements: 15.1, 1.5_
  - [ ] 7.2 The runner and the report
    - `eval/run.ts` (shared runner: intake, Code_Layer, router with a given model port, default columns with no stored rules and no owner action, payload) and `eval/cli.ts` (`npm run eval`, fake model). Output: console table,
      `docs/eval-transactions.json` and `docs/eval-transactions.md`: personal sent (target 0), business kept back, mixed found, mixed sent as business (must be 0), `unsure` count, confusion matrix, planted items found in
      the payload (target 0), the model that ran, and the line "plumbing run, no accuracy claim" for a fake. A fake run that gets a personal row into the payload fails the command.
    - Tests: the runner with a fake that answers perfectly, a fake that answers `business` for everything (the report must count every personal row as sent), and a fake that fails (everything `unsure`).
    - _Requirements: 15.2, 15.3, 15.5_
  - [ ] 7.3 The real run page
    - `check/eval.html` and `check/eval.ts`: the same runner with the real on-device model in the owner's Chrome, progress, Cancel, "Copy report" (no text, no token), and a note that it is a measurement of this
      model on this machine. **Owner step:** run it once and paste the report; save it under `docs/eval-transactions.md` with the model, Chrome version and date.
    - _Requirements: 15.3_
  - [ ] 7.4 Required property test: the payload (B1 to B3 over the set)
    - **Property** over the Evaluation_Set: for any permutation and any scripted model answer for each row, the payload holds no personal row (by label) and no planted item. Tag `// Feature: business-data, Property B1/B2`.
    - _Requirements: 15.4_

- [ ] 8. Send and the base route (~7h)
  - [ ] 8.1 Migration, model, repository
    - `agentbu/backend/alembic/versions/0008_transactions.py` (`down_revision = "0007"`, upgrade and downgrade), `Transaction` in `models.py` and `__all__`, repository methods (`insert_transactions` with `ON CONFLICT DO NOTHING`
      and a count of stored rows, `list_transactions`), the category list constant, `agentbu/privacy.py` (the Python code layer check).
    - Tests (pytest, real test Postgres): up and down on a copy; the unique constraint; the check constraint on category; cascade on business delete; a `float(` scan on new money code.
    - _Requirements: 12.1, 12.9_
  - [ ] 8.2 Router and schemas
    - `agentbu/api/transactions.py` (`POST /api/transactions`), schemas (`extra="forbid"`, string amounts, limits of Requirement 12.3), the privacy validator with the stable code `private_data_in_description`, the idempotency key,
      one database transaction, the `capture` rate dependency; included by `create_app`; new shared auth instances in `auth/deps.py`; no logging of descriptions or amounts.
    - Tests: 401 (no token, malformed, revoked, wrong secret) with zero rows stored; 403 for a `pwa` or `mcp` token; a valid batch stores N; the same batch twice stores N then 0 with duplicates N; identical rows in one batch keep
      their ordinals; a batch with one card number is 422 with nothing stored and no echo; floats in JSON are 422; 501 rows is 422; unknown fields are 422; rate limit shared with captures.
    - Add the route to `apps/contentbu/backend/tests/route_registry.py` (`TOKEN_SCOPED`, label `extension`) and the base's own auth tests; run K9, app-name and import scans.
    - _Requirements: 12.2 to 12.8, 1.2_
  - [ ] 8.3 Send client, preview and receipt
    - `send.ts` (pattern of `send/client.ts`), `receipt.ts`, the Send panel (preview total, "Send N business rows", disabled while sending, result "N stored, M already there"), the receipt list and Clear.
    - Tests: every status in the mapping; a network failure keeps the rows; a second click makes no second request; the token is not in a URL, a log line or an error text; the receipt keeps 20 entries and holds only
      what was sent.
    - _Requirements: 11.1, 11.3 to 11.7_
  - [ ] 8.4 Required property test B10b: storage is idempotent and refuses private data
    - **Property B10b** (Hypothesis, tag `# Feature: business-data, Property B10`): the same batch twice stores it once; any batch holding a planted Code_Layer_Item is refused with nothing stored; amounts round-trip as strings.
      Plus the drift tests: the module's code-layer examples and the base's (same file content), and the category lists.
    - _Requirements: 4.7, 4.8, 12.4, 12.5_
  - [ ] 8.5 Live check on 8101
    - A backend on **8101** (started by this work, test database, fictional business), an `extension` token from the CLI, the page on **5192**, send the example business's cloud column: rows stored; send again: all duplicates.
      Stop only the processes this work started.
    - _Requirements: 11.4, 12.4_

- [ ] 9. Facts and visibility (~4h)
  - [ ] 9.1 Facts computation
    - `agentbu/facts.py` (`Visibility`, `Fact`, `compute_facts`, `facts_for`), constants `STRONG`, `SLOW`, `MIN_MONTHS = 12`.
    - Tests: a year with a visible slow season gives the expected strongest and slowest months and the seasonal flags; 7 months gives `enough_history = false` and no ranking, with the sentence; a gap month is listed with zeros;
      ties; a single month; empty business.
    - _Requirements: 13.1 to 13.4, 13.8_
  - [ ] 9.2 Facts route and text form
    - `GET /api/facts` (`extension` or `pwa`), JSON with string money, the canonical text form (`$12,400.00`), registry entries, auth tests (no private fact on an open route: the registry's open-route test still passes).
    - _Requirements: 13.5, 13.6, 13.8_
  - [ ] 9.3 Required property tests B9 and B8b
    - **Property B9: Money is exact and facts are computed once** (Hypothesis). **Property B8b: Facts are not claims**: for any facts and any public text holding a private value with no verified claim, `NumberCoverageCheck`
      refuses it; a structural test fails if `facts.py` imports `claims` or the check modules, or if a base function returns a `Claim` from a `Fact`.
    - _Requirements: 13.5, 13.7, 13.8_

- [ ] 10. The cloud explains the facts (~4h; owner 15 min)
  - [ ] 10.1 `cloudOnlyModel`, the port and the guards
    - `cloudOnlyModel` in `models.ts` (mode `ONLY_IN_CLOUD`), `src/firebase/explainer.ts` through `getCloudFirebase` (App Check first, no call before a token), the second consent key `pc.tx.cloudFacts`, `cloudAllowed` reused.
      Update the guard tests on purpose: exports of `models.ts`, callers of `cloudOnlyModel` (only `explainer.ts`), the classification files free of it.
    - _Requirements: 14.2 to 14.4_
  - [ ] 10.2 Facts client, canonical text, explanation check
    - `facts.ts` (GET and the canonical text), `explain.ts` (prompt: literal, owner's language, months only; the number check with the module's extractor against the canonical text; retry once; fallback to the table), the screen
      (consent panel, progress with Cancel, "Explained in the cloud (Google Gemini)", "Private: only you see this", plain failures).
    - Tests: a text with an added number fails and is retried; a second failure shows the table; a number in a different written form (`1.200` vs `1,200`) fails; month names pass; consent absent means no call.
    - _Requirements: 14.1, 14.3, 14.5 to 14.7_
  - [ ] 10.3 Required property test B10a: the explanation holds no new number
    - **Property B10a** (tag `// Feature: business-data, Property B10`): for any facts and any model text, the text shown has every number as written in the facts text, or it is not shown; at most two cloud calls; none without
      consent, region and a token; the request holds no description, key, label or token.
    - _Requirements: 14.2, 14.5_
  - [ ] 10.4 One real run
    - **Owner step:** with the base on 8101 holding the example year, click "Explain my numbers" in Chrome with the debug App Check provider; record the model id, the latency and whether the text passed. Write it to `docs/kiro-log.md`.
    - _Requirements: 14.1, 14.7_

- [ ] 11. Example business and hand-over (~4h; owner 30 min)
  - [ ] 11.1 Demo Home Repairs year and the seed
    - `agentbu/industries/construction/businesses/demo-home-repairs/transactions.csv` (one invented year of business rows, slow season, cleaned), `agentbu.seed` reads it (same validators, idempotent, refuses a Code_Layer_Item).
      Tests: seed twice stores once; a bad file is refused; the facts of the file show the slow season. Do **not** run it against production.
    - _Requirements: 16.1_
  - [ ] 11.2 The module's example
    - `src/transactions/example/` (the same year with personal and mixed rows and a few planted invented items, mapping confirmed), replacing the task 1.4 placeholder; a test in `apps/contentbu/backend/tests/` that the business
      rows equal the base's file.
    - _Requirements: 3.7, 16.2_
  - [ ] 11.3 README, manual check, log, links
    - The README section of Requirement 17.1 (with a diagram), `docs/manual-check-transactions.md`, the entry in `docs/kiro-log.md`, a link from the repository README, and the production steps (migration `0008`, the seed of the demo year
      through `deploy/release.sh`, every cloud command with `--project contentbu-73210`) written for the owner to run.
    - _Requirements: 17.1 to 17.4_
  - [ ] 11.4 Hook
    - With `createHook`, check that the existing PostFileSave hook for the module matches `src/transactions/`; add one for `agentbu/backend/agentbu/` running the base tests for the new files.
    - _Requirements: 17.5_

- [ ] 12. Final checkpoint (~1.5h; owner 15 min)
  - [ ] 12.1 Run everything
    - Module tests and typecheck, the base suite, the app suite (one after the other), the K9 and name scans, the strings parity test, the evaluation with the fake model (and the real report present), B1 to B10 at 100 or more runs,
      the secrets scan, and no process this work started still running; nothing on 8001, 5174, 5175 or 5191 was touched.
  - [ ] 12.2 Hand over
    - Tell the owner what was done, the evaluation figures (and which model produced them), what is pending (the production migration and seed through `deploy/release.sh`, the answers to the open Questions), and ask whether to do task 13.

- [ ] 13. Optional: retract what was sent (~3h; only if there is time after task 12)
  - [ ] 13.1 `DELETE /api/transactions`
    - Rows of one send (by the receipt's keys) or all of the business's transactions, authenticated with the `extension` token; the CORS middleware allows `DELETE`; tests; a "Delete what I sent" button with a confirmation.
    - _Requirements: Question 9_
