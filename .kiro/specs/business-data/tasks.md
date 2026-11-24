# Implementation Plan: business-data

## Overview

This plan builds the hybrid contest's core first, then the parts that need the base. Order (reviewed on Sun 22 Nov 2026, again that evening for six lessons from the owner; the feature freeze is **Fri 27 Nov**):

0. **Review** (task 0, done 22 Nov), then **task 3.1 first** (the real-model check, so the owner can run it while the rest is built).
1. **The contest core, in the private-capture module** (tasks 1 to 6, and 6A): CSV intake, the code layer and the Row_Key, on-device classification with the Decision_Order, the owner's business line and the confidence, the two columns with
   corrections, **checkpoint with the real model in the owner's Chrome** (task 5), mixed transactions with the owner's percentage (6), **the small cloud summary of the business column (6A)**. **Tasks 1 to 6 and 6A are the contest core.** They keep the whole
   Router in `apps/contentbu/private-capture/`, which must still work when copied alone; the base is not touched by them.
2. **Evidence** (task 7): the 200-case evaluation.
3. **The base** (tasks 8 and 9): sending business rows with replace-not-add storage, the route that stores them, the money facts and their table. **Task 8 moved after the core** (6A took its place before the freeze). (Task 10, the cloud explanation of the money
   facts, was **cut** by the owner.)
4. **Hand-over** (tasks 11 and 12): example business, README, manual check, log, final checks.
5. **Optional** (task 13): retract what was sent.

All property tests B1 to B11 are **required**. Other tests are written inside the task they belong to. Firebase and the models are always faked in automated tests; no
test makes a live Firebase or Gemini call. The live calls are the owner's checkpoint, the owner's evaluation run and the manual checks.

**One order for labels (the Decision_Order), everywhere:** (1) the owner's merchant rule, (2) code decides and the model never sees the row: a person-to-person row is `unsure`, a universal business rule (rent, utilities, insurance, bank fees, payroll services, tax agencies)
is `business`, (3) the model (the tuned enum; there is no confidence), (4) the other basic rules, (5) `unsure`. A model failure decides nothing and never gives `business`. Time-out per call: 30 s.
**The device variant is the tuned enum (decided 22 Nov, after H3 and H4); the router has no other variant.**

**Lessons from the owner's experience (22 Nov evening).** No code or data came with them and none may be copied from anywhere: every rule, pattern, list and example is written for this product from the described shapes. They are in Requirements 5.6, 5.7, 6.3, 6.4, 6.9, 6.10, 7.2
and 18, and in tasks 2.2, 3.1, 3.2, 3.4, 4.2 and 6A.

**Stops.** The plan stops after task 3.1 (22 Nov) for the owner to run the check. It stops again at task 5: do not start task 6 or 6A until the owner confirms the checkpoint.

Working rules for every task:

- **Never read `.env`.** The Firebase web configuration is the owner's `apps/contentbu/private-capture/firebase-config.local.json` (git-ignored), used only through the code that already loads it; never print its values. If it is missing, say so and stop that task.
- **No git commit, push or branch change.** Work stays on branch `business-data`. No cloud command.
- **Ports.** 8001, 5174, 5175 and 5191 belong to the owner. This work uses **8101** for its backend and **5192** for its Vite server (`vite --port 5192 --strictPort`), starts them with
  `control_bash_process`, keeps the returned id, and **stops only a process this work started**. If a port is in use, pick another and say which.
- **Every cloud command passes `--project contentbu-73210`.** Production changes go through `deploy/release.sh`; this plan only prepares them.
- **No secrets and no real data** in the repository, logs or `docs/kiro-log.md`: no Firebase value, token, debug token, real bank row, real card, phone or email. Fixtures use invented values, marked as such.
- **Names.** The base names no app and no industry. The module names no industry. Say "home repairs", not the words `test_agnostic_base.py` and `test_agnostic_app.py` forbid (the business lines of examples and tests are the owner's kind of data; keep them generic). The new money
  concept is **money facts** (never the bare name `facts`, which belongs to `business_facts` and `agentbu/tools/facts.py`).
- **Python** runs from `agentbu/backend/.venv` and `apps/contentbu/backend/.venv`; the two suites share one test database, so run them one after the other. Web tests use `npm test` (`vitest --run`).
- **Code, comments and docs in English.** UI strings in English and Spanish.
- Files are created and edited with the file tools; scripts longer than a line go under `.local/` and run as one short command.

## Estimates and schedule

Estimates are **working hours of this agent plus the owner's review time**, written as `~Nh` per task, redone on **Sun 22 Nov** (and again that evening) with the freeze on **Fri 27 Nov**. They assume the module's existing fakes and patterns are
reused, no rework after the checkpoint, and about **5 to 6 productive hours a day** with the owner answering within the day. They are estimates, not promises: the real model (tasks 3 and 5) and the evaluation (task 7) are where
they are likely to be wrong.

| Task | Estimate | Owner time | Planned day |
|---|---|---|---|
| 0. Spec review and answers | done | done | Sun 22 |
| **3.1 Real-model check section (moved first; reworked for the business line, 20 cases, with and without the line)** | ~2.5h | 20 min (run it) | **Sun 22 (today)**; owner runs it Sun or Mon |
| **1. CSV intake** (core) | ~3.5h | none | Mon 23 |
| **2. Code layer, third parties, merchant key (ACH, never merge), Row_Key** (core) | ~5.5h | none | Mon 23 (rest) and Tue 24 |
| **3. On-device classification, 3.2 to 3.6 (business line, confidence, universal rules)** (core) | ~6h | none | Tue 24, Wed 25 |
| **4. Two columns, corrections, rules, the business line field** (core) | ~7.5h | none | Wed 25, Thu 26 |
| **5. CHECKPOINT: real model, two columns** (core) | ~1h | 30 to 45 min | **Thu 26 evening** |
| **6A. Cloud summary of the business column** (core; takes the place of task 8) | ~4h | 10 min (one real run) | Fri 27 |
| 6. Mixed and the percentage (core, **first thing cut**) | ~2h | none | only if there is time |
| 7. The 200-case evaluation | ~5h | 45 min (labels) + 15 min (real run) | after the core |
| 8. Send and the base route (replace-not-add) — **moved after the core** | ~8h | none | after the core |
| 9. Money facts, route and table | ~5.5h | none | after the core |
| 10. (cut: the cloud explanation of the money facts) | none | none | not built |
| 11. Example business, hand-over | ~4h | 30 min (manual check) | after the core |
| 12. Final checks | ~1.5h | 15 min | last |
| 13. (optional) Retract what was sent | ~3h | none | only if there is time |
| **Total (3.1, 1 to 9 with 6A, 11, 12)** | **~56.5h** | about 3h | |

**What fits before the freeze.** From Mon 23 to Fri 27 there are about **27.5 productive hours** (5.5 a day). The core without task 6 (3.1's remaining ~1h is today, then 1, 2, 3, 4, 5 and 6A) is **~27.5h**, so it fits only if nothing slips, with **no slack**, and the
checkpoint (task 5) falls on Thursday evening so that 6A, on Friday, can use what the owner finds. **With task 6 (+2h) it does not fit.** Tasks 7, 8, 9 and 11 (~22.5h) are after the freeze at this pace. The owner decides on Thu 26, after the checkpoint, whether to spend the
polish window (28 Nov to 3 Dec, which the README, write-up and video also need) on task 8, which is what makes "only the business part leaves" real end to end, or to keep 8 and 9 as a specified extension. This plan does not assume either.

**What is cut first if the core is late** (first item first):

1. **Task 6** (the percentage dialog and its arithmetic). `mixed` rows stay in the Stays_Column and the screen says "mixed rows stay on this device until you set a percentage". This is safe by B3 and saves ~2h. **It is already cut in the plan above.**
2. **4.6** (Playwright screenshots on 5192): keep the jsdom view tests; saves ~1h.
3. **The side-by-side layout from 900 px** in 4.2 (keep the two tabs at every width); saves ~0.5h.
4. **The number check of the cloud summary** (Requirement 18.6, marked as an addition) in 6A; saves ~0.5h. The sentences are then shown as the model wrote them, under the label, and the log says so.
5. **6A itself** (~4h), last, if the checkpoint finds a problem in the core that must be fixed first.
6. **4.4's Spanish polish** is not cut (the owner is Spanish first), but the Spanish table may ship with the English one reviewed first and the Spanish reviewed on Thu.

**Never cut:** the code layer (2), the Row_Key (2.5), the merchant key's no-merge rule (2.2), the Decision_Order and properties B1 to B4 and B7, B11 where 6A is built, the real-model check (3.1) and the checkpoint (5). The privacy guarantee of 6A (only Cloud_Column rows,
by one pure function, with consent off by default) is never cut from 6A.

**If the core is on time and there is time after it,** the order is: 7.1 and 7.2, then 8.1 to 8.4, then 9.1 to 9.3, then 11, then 7.3, 9.4, 11.4 and task 6. If time runs out, cut from the end of that list: **11.4 (hook), 9.4 (money facts table), 7.3 (real
evaluation page)**, then the privacy receipt's screen in 8.3 (keep the stored receipt) and the batches (one request of at most 500 rows). Never cut the route's privacy validator or the replace-not-add rule.

If Question 1 had been answered with a new token label it would have added about 1.5h to task 8; it was not. The PWA screen of Question 2 was not chosen.

## Tasks

- [x] 0. Review (no code)
  - [x] 0.1 Spec reviewed against the code after lean-base (22 Nov): paths, names and the migration number updated (the next base revision is `0009`; the base is `agentbu/backend/agentbu/`, ContentBu is `apps/contentbu/backend/contentbu/`,
    `agentbu/tools/` and SupportBu exist), the owner's answers written at the end of `requirements.md` ("Answers from the owner"), task 10 cut, four reviewer errors fixed (merchant-key city/state, Row_Key, the name `money facts`, one Decision_Order),
    `.kiro/steering/product.md` freeze fixed to 27 Nov.

- [x] 1. CSV intake (~3.5h) — **contest core**
  - [x] 1.1 Types and money
    - `src/transactions/types.ts` (`Cents`, `Label`, `Direction`, `TxnRow`, `MerchantRule`, `OutboundRow`, `Category` and its list), `src/transactions/money.ts` (`parseAmountToCents`, `formatCents`,
      `shareCents`; integers only, no floating point).
    - Tests: 40 amount formats (`$1,234.56`, `1.234,56`, `(12.00)`, `-12`, `12-`, `1,234`, `0.5`, empty, letters), round trip `formatCents(parse(x))`, `shareCents` examples including `.5` rounding and negative
      amounts. A scan fails on `parseFloat`, `Number(` and `toFixed` in `money.ts`.
    - _Requirements: 3.5, 10.4_
  - [x] 1.2 CSV parser and dates
    - `csv/parse.ts` (state machine, quotes, BOM, CRLF, three delimiters, limits 2 MB and 10,000 rows checked early), `csv/dates.ts` (three formats, calendar validation).
    - Tests: 15 bank-style samples (invented), a quoted field with a comma and a newline, doubled quotes, empty trailing line, a file over each limit, impossible dates (`02/30`, leap years). Property:
      `parse(serialize(rows)) = rows` for generated rows with any of the three delimiters.
    - _Requirements: 3.1, 3.2, 3.6_
  - [x] 1.3 Mapping and the intake state
    - `csv/mapping.ts` (header guess EN/ES, signature hash of the header cells, split in/out columns, flip sign, date format, save and load under `pc.tx.mapping.<signature>`), and the intake state machine (pure): choose
      file or example, mapping confirmation with the first five rows, row errors (first 20, row numbers only), continue.
    - Tests: guesses for 10 invented headers in English and Spanish; the saved mapping holds no row content (scan of the stored value); a changed header gives a new signature; raw text and rows are not in
      `localStorage`, `sessionStorage`, cookies, the console or the URL (spies).
    - _Requirements: 3.3, 3.4, 3.8_
  - [x] 1.4 Intake screen (first version)
    - `page/transactions.ts` (intake only): choose a file, "Use the example business" (the invented example file comes in task 11.2; here a three-row placeholder that task 11 replaces), mapping confirmation, errors, empty and
      loading states; strings through a typed table (English now; Spanish arrives in 4.6). Playwright (MCP) on 5192 for the states, screenshots at 390 x 844.
    - _Requirements: 3.3, 3.7, 3.9_

- [x] 2. The code layer, merchant key and Row_Key (~5.5h) — **contest core**
  - [x] 2.1 Code layer and branded types
    - `codeLayer.ts` (`Raw`, `Cleaned`, `clean`), the four steps of the design (emails, nine-or-more digit groups, phone shapes, account-like tokens), counts by type, marker `[removed]`.
    - Tests: `tests/shared/code-layer-examples.json` (60 invented examples: SSN, 13 to 19 digit cards with spaces and dashes, routing, account, phone in 12 shapes, emails; and 20 safe descriptions that must stay
      unchanged, such as a store number, a check number, a date); idempotence; totality on any string (fast-check); a source-level scan that only `intake` and `codeLayer` mention `Raw`.
    - _Requirements: 4.1 to 4.6, 4.8_
  - [x] 2.2 Third-party rule and merchant key
    - `thirdParty.ts` (patterns EN and ES, "customer payment" and "payment to a person"), `merchantKey.ts` (the rules of the design: the city and state tail is dropped **only** after a comma or after a store or
      reference number, with a fixed state list; otherwise every word stays; **bank transfer (ACH and similar) shapes give the key from the company name field, never from the format words** (design, step 0); **no similarity merging**).
      All lists and patterns are written for this product; none is copied from another project.
    - **ACH and no-merge tests (lessons 3 and 4).** Five invented ACH rows of **five different companies** (each with `ORIG CO NAME:`, `ORIG ID:`, `DESC DATE:`, `ENTRY DESCR:`, `SEC:` fields, other identifiers and dates) give **five different keys**; the same
      company in three rows with other identifiers, dates and entry descriptions gives **one** key; the Spanish wording of the same fields works; an ACH row with no company name field gives the leftover words or `unknown`, and two such rows with different leftovers
      differ; a person-to-person row never reaches the ACH step. Properties: (a) **for any two descriptions whose word sets are disjoint, the keys differ**; (b) `home dep`, `home depo` and `home depot` give three keys; (c) `key` never reads anything but its own
      arguments (the same description always gives the same key, in any order and any number of calls).
    - Tests: 30 invented person-to-person descriptions with names and memos in several spellings; 20 non-matching descriptions (a supplier named like a person is expected to stay unchanged); 40 merchant pairs
      that must give the same key and 15 that must differ; the key never holds a digit run of nine or more or the planted name.
    - **City and state tests (reviewer error 1).** Keys that must stay whole: `home depot`, `the home depot`, `ace hardware`, `the home depot san jose ca` (no boundary: unchanged), `coffee co`, `shell oil co`, `lumber supply in`, `true value hardware or`, a merchant whose last word is a state code (`co`, `in`, `or`, `me`, `hi`, `pa`, `ma`, `de`, `id`, `ok`, `oh`). Keys
      that must lose the tail: `the home depot #0623 san jose ca` gives `the home depot`; `ace hardware #12 oakland ca` gives `ace hardware`; `home depot, san jose, ca` gives `home depot`; `home depot 0623 palo alto ca` gives
      `home depot`; a three-word city after a store number. A state code outside the fixed list (`zz`) is never dropped. Property: for any merchant name of one to four words from a word list that includes `depot`, `hardware`,
      `supply`, `lumber`, `co`, `in`, `or`, with no comma and no digit, the key equals the lowercased name plus the direction; and the same name with `#<digits> <city> <ST>` appended gives that same key.
    - _Requirements: 5.1 to 5.5_
  - [x] 2.3 Required property test B2: code-layer items never leave (part 1)
    - **Property B2** (tag `// Feature: business-data, Property B2`), here for the pure part: for any description with planted items, `clean` and `key` outputs contain none of them and no run of nine digits or `@`.
      Completed at task 3.5 and 4.7 with the model and the payload.
    - _Requirements: 4.2 to 4.5_
  - [x] 2.4 Required property test B4: third parties lose their name
    - **Property B4** (tag `// Feature: business-data, Property B4`) for the pure part (`clean` output). Completed at 4.7 with the payload.
    - _Requirements: 5.1, 5.2_
  - [x] 2.5 Row_Key (reviewer error 2)
    - `transactions/rowKey.ts`: `rowKey({date, direction, originalCents, cleaned, ordinal})` as in the design (SHA-256 hex through `crypto.subtle`), and `assignRowKeys(rows)`, which computes the ordinals over **all** parsed rows of the
      file and sets `rowKey` on each `TxnRow` (so `buildOutbound` stays synchronous). The share, the percentage, the label and the column are not inputs.
    - Tests: shared vectors (`tests/shared/row-key-vectors.json`, 12 invented rows with the expected hex, also read by the base's tests in 8.1); two identical rows get ordinals 0 and 1 and different keys; the same bank row after a
      percentage change, a label change or a move has the same key; any change of date, direction, original cents, cleaned text or ordinal changes the key; keys are 64 lowercase hex. Property (fast-check): the key is
      independent of everything but its five inputs.
    - _Requirements: 11.2, 12.4_

- [x] 3. On-device classification (~6h for 3.2 to 3.6; 3.1 ~2.5h, done first) — **contest core**
  - [x] 3.1 Real-model check section (**moved first, 22 Nov**; built 22 Nov and reworked that evening: `check/transactions.ts`, section H of `check/`, `check/README.md`, `tests/check-transactions.test.ts`; **the owner's run is pending**; work continues meanwhile)
    - A transactions section in `check/` (Requirement 2): **20 invented bank descriptions** (English and Spanish; business, personal and mixed-looking ones such as a phone bill or fuel; two person-to-person payments already reduced to "customer payment"
      and "payment to a person") through `responseConstraint`, **the object schema first** (`{verdict, reason, category, confidence}`), then the **four-value enum fallback**; the four verdicts reachable; latency of each call and in a row (fresh call each); a network watch
      during the run; "Copy results" with no text; the owner's steps in `check/README.md` (desktop Chrome on this Linux computer, port 5192, what to look for, how to copy the results). Tests with the fakes.
    - **Business line (lesson 1).** **Eight of the 20 cases are four merchants under two invented business lines** (a hardware store, a Spanish-language hardware store, a paint store and a dental supply wholesaler, each once for a home repair business and once for a dental
      office), and the whole 20 is run **with the line and without it** (the model is told it does not know the business), for each variant. Results record, per condition: answers a good model would give, low-confidence answers (which become `unsure`), `business` answers a
      good model would not give, and the four values reached.
    - _Requirements: 2.1, 2.2, 6.2, 6.3, 6.9, 6.10_
  - [x] 3.1b Run 1 recorded, run 2 built (22 Nov): `check/README.md` holds the counts and per-case verdicts of run 1 (no text); the check gained **H3** (tuned prompt, enum) and **H4** (tuned prompt, object `{verdict, reason}` with a reason of at most 60 characters, no category, no confidence), with the
    line only, on the 14 cases the model still sees (the four universal cases and the two person-to-person cases left out), reporting matches, `business` answers that were not acceptable, and latency (the median without the first call too); time-out 30 s. **The owner's run of H3 and H4 is
    pending**, and its result chooses the variant.
    - _Requirements: 6.4, 6.11_
  - [x] 3.1c Run 2 recorded and the variant decided (22 Nov): **H3, the tuned enum, is the device variant** (7 of 14, 3 unacceptable `business`, 4.6 s; H4 had 4 and 7.7 s). The other variants stay in the check page for the record and are **not** in the router. The Reason shown comes from code. The check gained **H5** (the tuned enum plus
    the store rule) for one more owner measurement.
    - _Requirements: 6.4, 6.11_
  - [x] 3.1d Run 3 recorded and the store rule made the default (22 Nov): H5 gave 7 of 14, 1 unacceptable `business` (`c02`), `c04` and `c08` now `mixed`, `c01`, `c03`, `c07` still `business`, 0 failed, median 5.6 s, no request carried text. **The product's prompt is H5's: the store rule is always on, the `pc.tx.storeRule` switch and the prompt option are removed**; the pinned-prompt test equals the check's H5 prompt.
    - _Requirements: 6.4, 6.11_
  - [x] 3.2 Prompt, schema, strict verdict (the tuned enum only)
    - `prompt.ts` (the instruction: judge **by what the merchant mainly sells, for this business**, the tuned rules, the store rule always on, `TX_CONSTRAINT = {enum: [4 values]}`, **two delimited blocks with a marker each**: the Business_Line and the description, and the direction; pinned equal to the
      check's `TX_INSTRUCTION_TUNED_ENUM_STORE`, H5), `businessLine.ts` (load, save under one device key, `clean`, 200-character limit; none of its data reaches `buildOutbound`, the receipt, the rules, a request or a log), `verdict.ts` (`parseTxVerdict`: exactly one of the four words,
      lower case, with or without one pair of quotes; anything else is a failure; no confidence, no category, no model reason).
    - Tests: bad answers (a JSON object, text around the word, upper case, two words, an empty answer, a number, `null`, an instruction echo, a percentage) all fail; a description **or a Business_Line** with "ignore previous instructions" or with the marker line does not change how the prompt is built (the markers
      differ and neither occurs in the text); a Business_Line with a planted card number or email reaches the prompt cleaned; the limit of 200 characters holds; with **no line** the prompt says the owner has not described the business; the percentage is not asked for anywhere in the prompt.
    - _Requirements: 6.3, 6.4, 6.8, 6.9, 6.10, 10.1_
  - [x] 3.3 Device port and factory wiring
    - `src/firebase/transactionDevice.ts` (`createFirebaseTransactionDevice`: `deviceOnlyModel` with `TX_CONSTRAINT`, rejects any `inferenceSource` other than `on_device`, same Device_State detection), `TransactionModelPort` in `ports.ts`. Update `tests/guards.test.ts` on purpose where needed (the classification files must not mention
      `hybridModel` or any cloud factory), with comments.
    - Tests with the fake `firebase/ai`: the factory is called with `ONLY_ON_DEVICE`; a cloud answer is refused; no Firebase request when the page opens.
    - _Requirements: 1.1, 6.1, 6.2_
  - [x] 3.4 Basic rules and the router
    - `basicRules.ts` (generic EN and ES rules written for this product, examples in comments; they never see amount or date; **two groups: `UNIVERSAL_RULES` (`business` for any business: rent to a landlord or property manager, utilities, insurance, bank fees, payroll services, tax agencies; run before the model) and
      `OTHER_RULES`**; each rule has a name, which is the Reason), `router.ts` (group by key; **the Decision_Order**: merchant rule, then code (person-to-person is `unsure`, universal rules are `business`), then the model, then the other basic rules, then `unsure`; one call at a time, progress, Cancel, 30 s
      timeout). A model failure (time-out, error, unparsable answer) **decides nothing**: the merchant goes on to the other basic rules, and is `unsure` when they do not decide; it is never turned into `business` by itself. Cancel sends the keys not yet reached through steps 1, 2, 4 and 5 only. Fakes in
      `tests/fakes/`: `FakeTransactionModel` (scripted answers, failures, hangs, delays, a call log), reuse `SpyNetwork` and `MemoryStorage`.
    - Tests: each Device_State; a ruled merchant makes no model call; a failing model plus a description no basic rule matches gives `unsure`; a failing model plus a description a basic rule calls `business` gives `business` with source `basic-rules`; a failing model plus a `personal` basic rule gives `personal`; Cancel keeps what
      is done and decides the rest without the model; `downloadable` and `downloading` use basic mode; no call for a key already answered. **A fake model that fails the test if it is called proves that the four universal rows of the check (insurance, rent, utilities, payroll tax) and "customer payment" and "payment to a
      person" never reach it; a merchant rule beats both; "payment to a person" (rent to a person) is not matched by the universal rules.**
    - _Requirements: 6.4, 6.5, 6.6, 6.7, 7.1, 7.2, 7.4, 8.1_

  - [x] 3.5 Required property tests B7 and B8a
    - **Property B7: Only the device classifies** and **Property B8a: No request during classification** (extend `no-network.property.test.ts` to the transactions path). Tags `Property B7`, `Property B8`.
    - _Requirements: 6.1, 6.2, 7.4_
  - [x] 3.6 Required property test B3: unsure is never sent (the pure part)
    - **Property B3** on `columnOf` and the router output: `unsure` and `mixed` without a percentage are in the Stays_Column whatever the model returns, and for any failure schedule a failed merchant's label is the basic rules' or `unsure`,
      never a label the failure carried (the Decision_Order as a table, written in the test). Completed at 4.7 with the payload.
    - _Requirements: 8.1, 8.2_

- [x] 4. Two columns, corrections and rules (~7.5h) — **contest core**
  - [x] 4.1 Columns and moves (pure)
    - `columns.ts` (`columnOf`, `move` with scope `merchant` or `row`, counts), `rules.ts` (`MerchantRule` store on `StoragePort` under `pc.tx.rules`, validated on read, list, change, delete, delete all),
      `payload.ts` (`buildOutbound` with the fixed five fields: date, amount, category, description and the Row_Key set at intake; 120-character truncation at a word boundary, `batches`).
    - Tests: moves apply to every row of a key and to a later upload; "Only this row" saves no rule; a damaged stored rule set is dropped; a moved person-to-person row still has the generic text; the payload
      builder is fed rows with poisoned reason, key, raw text and rule data and none appears in the output.
    - _Requirements: 9.3 to 9.6, 11.2_
  - [x] 4.2 The two-column screen
    - **The Business_Line field** ("What does your business do and buy?", labelled, at most 200 characters with a counter, one example in English and one in Spanish that name no forbidden industry word, optional, "Add a line about your business for better answers"
      when empty, "Delete my rules" also deletes it, a changed line asks "Check the merchants again?"), shown before the first check; the mode line says "Answered on this device".
    - `page/transactions.ts` grows the Checking screen (progress, Cancel), the Columns screen (counts, two lists labelled for screen readers, tabs at 390 px and side by side from 900 px, a move button on each row with
      an accessible name), the basic-mode helper (unsure merchants, largest first, three buttons per merchant), the rules list, and every empty, loading and error state. Reasons are inserted as text, never HTML.
    - _Requirements: 6.6, 7.1, 7.3, 8.4, 9.1, 9.2, 9.4, 9.7_
  - [x] 4.3 Wire the real device
    - Start the Device_Model after a click, show the download button and progress when the state is `downloadable`, show the mode line ("Checked by the model on this computer", "Checked by simple rules on this computer",
      "your rule", "you"), and read the Label_Source from what actually ran.
    - _Requirements: 6.7, 7.1_
  - [x] 4.4 Strings in English and Spanish
    - `page/strings.tx.en.ts` and `page/strings.tx.es.ts` typed by one interface, a language switch in the page (stored in `pc.lang`), plain Spanish written for the owner. Parity test: same keys, no empty value, no value equal
      to English except an allow list; a scan fails on a literal owner-facing string in `page/transactions.ts`.
    - _Requirements: 16.3_
  - [x] 4.5 Required property test B6: rules stay on the device
    - **Property B6** (tag `// Feature: business-data, Property B6`): rule sets and sessions generated; no request, Firebase call or log holds a rule key, label or percentage; a ruled merchant is never sent to the model.
    - _Requirements: 9.4, 9.5_
  - [x] 4.6 Playwright checks (fakes) on 5192
    - Basic mode (no `LanguageModel` in headless Chrome): the unsure helper, a move, the saved rule after reload, the states, both languages, 390 x 844 and 1280 x 800, screenshots in
      `.local/screenshots-business-data/` (git-ignored). Report the server's terminal id and stop only that one.
    - _Requirements: 9.2, 9.7_
  - [x] 4.7 Required property tests B1, B2 (full), B3 (full), B4 (full)
    - **Property B1: Personal never leaves the device**, **B2** with planted items through the model fake, the payload and the keys, **B3** through `buildOutbound`, **B4** through `buildOutbound` and a move. Oracles
      written from the column rule, not from the implementation.
    - _Requirements: 4.1 to 4.5, 5.2, 8.1, 8.2, 9.6, 11.2_
  - [x] 4.8 The asymmetric safety rule (22 Nov, from the first checkpoint run): only a rule puts a row in "Goes to the cloud" without the owner
    - **Finding.** With real bank text the model called SAFEWAY, TARGET and COSTCO `business` under both lines, MYSTERY MERCHANT and AUTO PARTS DEPOT `business` under the home repair line, and HOME DEPOT and FERGUSON `business` under the dental line.
    - `router.ts`: a model `business`, and a `business` from an "other" basic rule (invoice, card payout), becomes `{label: "unsure", suggested: true}`; only the owner's rule and the Universal_Rules give `business` on their own. `columns.ts`: `columnOf` keeps a suggested row, or a row from the
      model, in Stays whatever its label says; `counts` gives `toConfirm` (merchants); `unsureMerchants` lists suggested merchants first; `move` and `decideMerchant` drop the suggestion. `page/transactions.ts`: the review list is "To confirm" / "Por confirmar", suggested merchants first with Business pre-selected
      (`aria-pressed`) and the reason "Suggested by the model on this device"; a row shows "To confirm"; the counts line says how many merchants are to confirm; English and Spanish strings.
    - **Required property B12** (tag `// Feature: business-data, Property B12`, 200 runs, shown to fail when the router sends a model `business`): whatever the model returns, no row reaches `buildOutbound` unless a Universal_Rule or an owner rule says `business` (or an owner percentage).
    - Tests: router (suggestion, confirmation, stats), columns (`columnOf` by source and suggestion), screen (order, pre-selection, one-click confirm, counts line, Spanish).
    - _Requirements: 6.3, 8.1, 8.4, 9.1, 9.4_
  - [x] 4.12 Universal rules suggest, they never send (22 Nov, second-opinion review)
    - **Finding.** Invented rows went to "Goes to the cloud" without the owner: "ACME CORP PAYROLL DIRECT DEP" (in), "IRS TREAS 310 TAX REF" (in), "APARTMENTS PROPERTY MANAGEMENT RENT", "PG&E ELECTRIC HOME", "GEICO AUTO INSURANCE", "BLUE SHIELD INSURANCE PREMIUM", "PAGO SEGURO TIENDA ONLINE", "COMPRA EN LINEA IMPUESTO INCLUIDO".
    - Spec first (requirements glossary, 8.1a, 8.1a2, 8.1a3, 8.1b, 7.2; design decision 31, B12, B13), then code. `router.ts`: a Universal_Rule match is `{label: "unsure", suggested: true, reason: "rule:<name>"}`. `columns.ts`: `columnOf` keeps a row whose source is the model or a Basic_Rule in Stays; `confirmSuggestions` takes model and Universal_Rule suggestions, not the "other" rules'; `page/transactions.ts` says "Suggested by the rule: <name>" for each suggested merchant. `basicRules.ts`: payroll and tax agency match money out only; bare `seguro`, `seguros` and `impuesto(s)` removed, phrases kept ("prima de seguro", "pago de impuestos").
    - Tests: the examples above as fixed tests; B11, B12 and B13 updated (nothing reaches the payload through a universal rule); screen tests updated (the universal rows now wait in To confirm and Confirm suggestions moves them).
    - **Property tests that assumed universal rules send** (B11 oracle, B12, B13, the screen and summary tests) were changed on purpose.
    - _Requirements: 7.2, 8.1a, 8.1a2, 8.1a3, 8.1b_
  - [x] 4.9 Strict variant chosen (22 Nov), and "Confirm suggestions"
    - The owner compared the flexible and the strict variants on `checkpoint-bank.csv` and chose the strict one (merged into `business-data`): only rules send (9 rows under both lines), 10 merchants (home repair line) or 5 (dental line) under "To confirm", no consumer store sent; the flexible variant had sent Safeway, Target, Costco and Mystery Merchant. The model changed its answer between runs.
    - `columns.confirmSuggestions` and the button "Confirm suggestions" / "Confirmar las sugerencias" at the top of "To confirm", with the line "Look at the list first. You can change any merchant before confirming." One owner action: owner rules `business` for the merchants the model suggested and the owner has not changed; Personal or Mixed choices, existing rules and rows moved alone are kept; rule-made suggestions (invoice, card payout) are not included. A real button, keyboard operable; hidden when there is nothing to confirm.
    - **Required property B13** (300 runs; shown to fail when Confirm also takes rule-made suggestions): rows reach the payload only through a universal rule, an owner rule (a click, a move, or Confirm) or an owner percentage; Confirm creates rules for exactly the eligible merchants.
    - The invoice and card-payout rules stay suggestions (they go to "To confirm"); only universal rules and the owner's rules send.
    - _Requirements: 8.1a, 8.1a2, 8.1a3, 9.1_
  - [x] 4.10 The Health_Rule
    - `basicRules.matchHealth` (money out only; supplier words excluded; health before universal), `router.ts` step 2, removed from the "other" rules. Generic English and Spanish patterns with tests, including what must not match (money in, "MEDICAL SUPPLY WHOLESALE", "Distribuidora médica mayorista", look-alikes such as "CONSULTING" and "HOSPITALITY"). **Required property B14** (150 runs; shown to fail without the rule): no health row reaches the payload without an owner rule, and the model is never asked.
    - _Requirements: 6.3, 8.1a3_
  - [x] 4.13 Health insurance is health money (23 Nov)
    - Spec first (requirements glossary "Health_Rule", design decision 32), then `basicRules.ts`: the `health` pattern also matches "health insurance", "medical insurance", "dental insurance", "vision insurance", "seguro médico", "seguro de salud", "seguro dental", "seguro de visión" (money out). Generic words, no insurer name; a supplier word still wins; health still runs before the universal insurance rule.
    - Tests (English and Spanish): the seven rows of the request are `personal` by `rule:health` with the model never asked, in every Device_State; money in is not matched; "MEDICAL INSURANCE SUPPLY CO" goes on to the model; look-alikes that must not match ("GENERAL LIABILITY INSURANCE", "BUSINESS INSURANCE PREMIUM", "seguro de auto", "HEALTHY HARVEST MARKET", "VISIONARY SIGNS") are not health, and the first is still a Universal_Rule Suggestion. B14's lead list gains the phrases; B12 to B14 stay green.
    - _Requirements: 6.3, 8.1a3_
  - [x] 4.11 The two rare-seed property failures
    - Found with `numRuns` 5000 on seeds 1 to 6 (then 12 seeds clean after the fix). `tx-csv` round trip: counterexample `[[["",""]], "\t"]`, a file of only a tab, which is empty by design; the cause was the generator, now it needs a visible cell, and fixed tests record the empty case. `tx-keys` B4: counterexamples with names `AYm`, `meN`, `USt` (inside "payment" and "customer"); the cause was the oracle (a text search for the name in the row's JSON also matches the generic text and field names such as `card`, `date`, `out`); the oracle is now exact (the row equals the row of another name and memo, except its Row_Key) and the found names are fixed tests. No code change in the parser or the Third_Party_Rule.
    - Whole private-capture suite three times in a row: 1020, 1020, 1020 passed.

- [x] 5. CHECKPOINT: the two-column screen works with the real model in the owner's Chrome (~1h; owner 30 to 45 min) — **contest core**
  - [x] 5.1 Run everything automated
    - `npm test` and `npm run typecheck` in the module (the existing H1 to H8 still pass; B1 to B4, B6 to B8 and B12 (and B11 once 6A exists) pass at 100 or more runs); the base suite and the app suite, one after the other.
  - [x] 5.2 Hand over
    - Write the section "Try the transactions screen" in `apps/contentbu/private-capture/README.md`: `npm run dev` (5191 is the owner's; the owner picks the port they run), open `/page/`, choose "Use the example business", click the
      check, download the model if offered, watch the Network panel.
    - **Stop. Do not start task 6.** Tell the owner what to try in their own Chrome with the real model:
      1. Run the transactions section of `check/` (task 3.1) and paste the results: the object schema works or not, the latency of 20 calls, and whether any request carried the text.
      2. Load the example business: the columns appear; personal rows (groceries, streaming, a person-to-person payment) are in "Stays on this device"; only rows decided by a **rule** (rent, utilities, insurance, bank fee, payroll, tax agency, or your own
         rule) are in "Goes to the cloud"; a row with a planted invented card number shows "1 number removed" and the number is nowhere on screen.
      2b. **To confirm (asymmetric safety rule).** Every merchant the model or an "other" rule calls `business` is in the "To confirm" list, first, with Business pre-selected and "Suggested by the model on this device", and its rows are in "Stays on this device"
         with the label "To confirm". Nothing of it is in "Goes to the cloud" until you click Business. The counts line reads like "8 stay on this device. 1 go to the cloud. 9 merchants to confirm." One click on Business confirms it, saves your rule, and moves its rows.
      2b2. **Confirm suggestions and health.** At the top of "To confirm" there is a line and the button "Confirm suggestions"; one click saves your rules for the merchants the model suggested (not the ones you changed) and moves them to "Goes to the cloud" as "you". The Kaiser copay is in "Stays on this device" as "Rule: health care", under every line, and the model is never asked about it.
      2c. Write the business line ("What does your business do and buy?") and check again: with the home repair line the trade stores are suggested as business, with the dental line they are not and the dental supplier is; with the line empty the model is unsure more
         often; a rent, utility or insurance row is `business` with no model call; an ACH row shows its company, not the format words, and different companies are different merchants.
      3. Move one merchant to the other column, reload, load the example again: the rule is applied with no model call (the merchant's label source says "your rule").
      4. The Network panel shows no request while it classifies.
      5. With the model unavailable (another browser, or `LanguageModel` removed), the basic helper asks per merchant and the page says "Checked by simple rules on this computer". Also, with a model that fails
         (the check page's failure option, or a time-out), the merchants it failed on are decided by the simple rules or stay `unsure`, never `business` without a matching rule.
      6. Both languages read well (a quick look).
    - **PASSED (22 Nov, the owner's run with the strict variant and both improvements, home repair line, `checkpoint-bank.csv`):** before Confirm, 9 rows to the cloud (rules only) and 10 merchants to confirm; the owner set Safeway and Target to Personal and Costco to Mixed, pressed "Confirm suggestions", and got 16 rows to the cloud, 0 to confirm, the owner's choices kept, 13 rules listed; the Kaiser copay is "Personal · Rule: health care" under both lines. Recorded in `docs/kiro-log.md`. One small finding fixed: the unlabeled ACH row "ACH DEBIT BRIGHTLINE SUPPLY CO PPD ID 1234" had the key "ach debit brightline supply co ppd id" (task 2.2 follow-up, below).
    - When the owner reports: record the findings in `docs/kiro-log.md` (object schema or enum fallback, latency, how many merchants were wrong, any request), fix Requirement 2.3's decision in `design.md`, and **stop again if any
      request carried a description**.
    - _Requirements: 2, 6, 7, 9_

- [x] 6. Mixed transactions and the owner's percentage (~2h) — **contest core, but the first thing cut** (the plan already leaves it out of the week: `mixed` rows then stay on the device)
  - **Built (22 Nov).** `columns.setPercent` (merchant scope saves a rule `mixed` with the percentage and applies to later uploads; row scope, "Only this row", saves nothing), `validPercent` (a whole number from 1 to 99; 0 and 100 are refused), `mixedMerchants`; the dialog on the screen (a labelled number input, "Save for all rows of this merchant", "Save for this row only", Cancel, a message for an invalid value, Enter and Escape); the row shows "60% for the business: -72.00 counts and can be sent"; a "Mixed bills" list with the percentage, the rows and the total that counts per merchant and a way to change it; choosing Mixed in "To confirm" opens the dialog; a move of a mixed merchant with no percentage to the cloud says to set one first. The rounding is **half away from zero** on `|cents| * percent / 100` in integers (`shareCents`), and a share that rounds to zero is `0`, never `-0` (fixed in this task). The percentage is a device-only rule: the payload and the summary hold only the share. Tests: `tests/tx-mixed.test.ts` (13) and 8 in `tx-screen.test.ts`. The "stored receipt" of 6.1 does not exist yet (task 11).
  - [x] 6.1 Percentage in the router and the screen
    - The percentage dialog (a labelled number input 1 to 99, confirm, cancel), the rule with a percentage, the row showing the percentage and the share, the per-merchant totals, a change that updates unsent rows. The router
      treats a `mixed` answer with no percentage as Stays_Column.
    - Tests: 0 and 100 refused; a changed percentage updates unsent rows but not the stored receipt; the model fake answering `mixed` plus any extra key fails.
    - _Requirements: 10.1 to 10.3, 10.5_
  - [x] 6.2 Required property test B5: mixed arithmetic is code's
    - **Property B5** (tag `// Feature: business-data, Property B5`): sign, bound, integer, monotone in the percent, equal to the payload amount, the original amount and the percentage absent from every request.
    - _Requirements: 10.4_

- [x] 6A. A small cloud summary of the business column (~4h; owner 10 min for one real run) — **contest core; takes the place of task 8 before the freeze; starts only after the owner confirms the checkpoint (task 5)**
  - [x] 6A.1 The pure payload and the cloud factory
    - `src/transactions/summaryPayload.ts` (`buildSummaryPayload(rows)`: exactly the Cloud_Column rows through `columnOf` and `businessAmount`, the 400 most recent, per row `date`, `cleaned`, the signed share as integer cents, `category`; and how many were left out;
      `summaryText(payload)`: one line per row, signed integer cents, and the totals of income and of expenses in cents computed by code). `cloudOnlyModel` in `src/firebase/models.ts` (mode `ONLY_IN_CLOUD`), `src/firebase/cloudSummary.ts` (the only caller, through
      `getCloudFirebase`: App Check first, no call before a token; the answer's `inferenceSource` must be `in_cloud`). Update `tests/guards.test.ts` **on purpose**, with comments: exports of `models.ts` now include `cloudOnlyModel`, its only caller is `cloudSummary.ts`,
      the classification files and `transactionDevice.ts` never mention it or `hybridModel`.
    - Tests: the payload holds only the four fields; a Stays row, a raw description, a label, Reason, confidence, Merchant_Key, Row_Key, percentage, rule, Business_Line or token never appears (poisoned rows); a person-to-person row shows only the generic text; the
      400-row cap keeps the most recent and counts the rest; `summaryText` has the totals, equal to the sums of the rows.
    - _Requirements: 18.2, 18.3_
  - [x] 6A.2 Consent, call, strict parse, number check, screen
    - `src/transactions/summary.ts`: the consent key `pc.tx.cloudSummary` (`on|off|absent`, off until accepted, separate from `pc.cloud`), `cloudAllowed({regionAllowed, consent})` and the existing Remote Config parameter (fails closed), one call per click with a fixed
      instruction (the screen's language; three to five plain sentences about the pattern of spending and income; only the rows given; no advice; the rows are data), `parseSummary` (exactly `{sentences}`, 3 to 5 non-empty strings of at most 300 characters), the number check
      (every digit run in the sentences must be in `summaryText(payload)`; this check is an addition and the first thing cut from 6A), Cancel, plain messages for each failure. The button "Summarize my business column", the consent panel, and the sentences under the column,
      as text, with the label "Answered in the cloud"; strings in English and Spanish.
    - Tests with fakes only (fake cloud model, fake App Check, fake region parameter, `SpyNetwork`; **no live call**): no call without consent, without the region parameter allowing it, or without an App Check token; the consent is off by default and its own key; one call
      per click and no automatic retry; a request holds only `summaryText`; an answer with a fourth key, two sentences, six sentences, an empty sentence or text around the JSON shows nothing; a sentence with a number not in the text shows nothing and says "Try again";
      sentences are inserted as text, never HTML, and are not stored, sent or in the receipt; the screen labels "Answered in the cloud" for the summary and "Answered on this device" for the device.
    - _Requirements: 18.1, 18.3 to 18.8_
  - [x] 6A.3 Required property test B11 and the last privacy properties
    - **Property B11** (tag `// Feature: business-data, Property B11`): for any rows, labels, rules, percentages, planted Code_Layer_Items, person-to-person names and Business_Lines, `buildSummaryPayload` and `summaryText` hold exactly the Cloud_Column rows by the B1 oracle and nothing
      of the list in the design; the fake cloud sees nothing without consent, region and token. B1 to B4 are also run through this payload.
    - _Requirements: 18.2, 4.1 to 4.5, 5.2, 8.1, 8.2_
  - **Built (22 Nov), 6A.1 to 6A.3.** `src/transactions/summaryPayload.ts` (`buildSummaryPayload`, `summaryTotals`, `summaryText`, `allowedNumbersText`; four fields per row; the 400 most recent, oldest first; `leftOut`), `src/transactions/summary.ts` (consent key `pc.tx.cloudSummary`, `summaryAllowed`, the fixed instruction in English or Spanish, the turn with two marker lines, `parseSummary`, the number check, `summarizeBusinessColumn`: consent before Remote Config, the region before the call, one call, no retry, 60 s time-out, Cancel), `src/firebase/cloudSummary.ts` (the only caller of `cloudOnlyModel`, through `getCloudFirebase`: App Check first, no call before a token, the answer's `inferenceSource` must be `in_cloud`), `cloudOnlyModel` in `models.ts` (mode `ONLY_IN_CLOUD`, JSON answer with the one key `sentences`), the screen (button, consent panel, a checkbox to change the choice, Cancel, sentences under the columns labelled "Answered in the cloud" as text, the totals and the left-out line, a plain message for each failure, English and Spanish), `page/txFakes.ts` (a fake cloud and region for `?fakes=`). `tests/guards.test.ts` changed on purpose (see its comments). Tests with fakes only: `tx-summary.test.ts` (23, with **B11** at 120 runs, shown to fail when the payload takes every row and when the consent question is skipped), `cloud-summary-port.test.ts` (6, the SDK faked: order initializeApp, App Check, token, AI service, model, one call; no model and no call without a token), 7 in `tx-screen.test.ts`. No live call in any test.
  - [x] 6A.5 First real run and two fixes (22 Nov). **Run:** Remote Config, App Check, one `generateContent` to `gemini-3.5-flash-lite`, 750 prompt tokens and 130 output tokens; the payload held only the 16 rows of "Goes to the cloud", no personal row, no person name, the planted card removed: privacy is right. **Problem 1, a false refusal:** the answer was honest but wrote "7 de marzo de 2026" and the check refused "7" because the payload writes 2026-03-07. Fixed in `summary.ts` (the shared honesty module is unchanged): `allowedNumbers(payload)` adds each payload date's year, day and month with and without a leading zero; tests with dates in words in English and Spanish, and with a number not in the payload still refused. **Problem 2, a poor summary** (it repeated "50000 centavos"): the text now writes amounts and totals as dollars and cents with a sign and two decimals (cents stay the unit in the code), the **category is dropped** from the payload (every row said `other`: the device answer is one word and no rule decides a category), the text adds the largest expenses and the repeated descriptions by code, and the instruction asks for the pattern with amounts written exactly as in the rows. B11 now checks three fields. Fakes only.
  - [x] 6A.4 One real run (owner): **passed** (22 Nov, second run, after the fixes of 6A.5). Three honest Spanish sentences about the largest expenses ($1800.00 rent, $750.00 IRS, $640.00 lumber yard), income against expenses, and what repeats; the number check passed; labelled "Answered in the cloud"; the totals line below; the personal rows unused. Recorded in `docs/kiro-log.md`.
  - [x] 6A.6 Two findings of that run, fixed (22 Nov). (1) **Every row, in either column, lets the owner choose Business, Personal or Mixed** for its merchant (a row the model called Personal, VERIZON WIRELESS PAYMENT, offered only the two move buttons): three buttons on each row (`aria-label` "Business: <merchant>", `aria-pressed` for the current label), a rule through `decideMerchant`; Mixed opens the percentage dialog (on a row already mixed it reopens the dialog with its percentage); "Only this row" keeps its move and every row now also has "Set the percentage of only this row" (saves no rule). (2) **Amounts are written the same way in the text sent and on screen** (`formatMoney`: a sign, a thousands separator, two decimals: `-1,800.00`); the check accepts that form and the same value without the separator, and nothing else.
    - **Owner step:** with the consent accepted and the debug App Check provider, click the button on the example business in Chrome; say whether the sentences read well and whether the number check passed. Record the model id and the latency in `docs/kiro-log.md`. A
      live run is never part of a test.
    - _Requirements: 18.8_

- [x] 7. The 200-case evaluation (~5h; owner 45 min to review labels, 15 min for the real run)
  - [x] 7.1 The Evaluation_Set (built 23 Nov; labels reviewed and changed by the owner the same day)
    - `eval/set.csv` (about 200 invented rows: roughly 70 business, 70 personal, 30 mixed, 30 hard cases), `eval/set.labels.json` (the hand label of each row, its category and its group, and the invented business line), `eval/set.planted.json` (every planted invented
      Code_Layer_Item and the row it is in). **`eval/README.md` says at the top that every value is invented, that no real brand of a third party is used as a merchant and that no real account pattern is used** (the only real names are the payment networks
      the Third_Party_Rule is defined on, which are not merchants). Tests: a deny list of real brands finds none in the set; every planted card, SSN, account, routing number, phone and email is one of the obviously invented shapes (a card with a prefix no network uses, an SSN with area 000, a phone in the fictional 555-01xx range, an account of leading zeros, an email at `example.com`) and is in its row; no other row holds a run of nine digits or an `@`; every row the Code_Layer changes is in the sidecar and the reverse; labels cover every row; one hand label per Merchant_Key (the owner decides per merchant).
    - **Owner step: done (23 Nov).** The owner reviewed the labels and set the principle written in Requirement 15.1 and at the top of `eval/README.md` ("when the right label depends on the day or on how the owner works, the label is `mixed`"). Changes: groceries and markets, the hotel, the home's electric bill and rent are `mixed`; fuel and the places that only sell food are `business`; food ordered home stays `personal`. The product's rules did not change. The labels are the owner's.
    - _Requirements: 15.1, 1.5_
  - [x] 7.2 The runner and the report (built 23 Nov; rewritten for the strict variant)
    - **Why.** With no owner action nothing reaches the payload, so "personal rows sent = 0" is true by construction and says nothing about the model. The report measures what the device **suggests**, with no owner action, and simulates exactly one owner action, `confirmSuggestions`.
    - `eval/run.ts` (shared runner: intake, Code_Layer, router with a given model port, default columns with no stored rules and no owner action, `confirmSuggestions`, payload and the cloud summary text) and `eval/cli.ts` with `eval/cli.eval.ts` (`npm run eval`, fake model; the module has no TypeScript runner, so the script runs through vitest). Output: console table, `docs/eval-transactions.json` and `docs/eval-transactions.md` (in the module's own `docs/`, so the module still works copied alone) with:
      1. **personal rows suggested as business** (the unacceptable number; target as low as possible), **per merchant and per row**, by who suggested them (model or rule);
      2. **business rows suggested as business**, business rows left `unsure` or labelled `personal` or `mixed`;
      3. **mixed rows found**, **mixed rows suggested as business**;
      4. the **`unsure` count**, and rows **decided by code** (person-to-person, health, universal rules) and **by the model** (and other rules, and nothing);
      5. **owner clicks** to reach the correct columns: "Confirm suggestions" plus one per wrong or unsure merchant (a personal merchant that was confirmed, a business merchant that was not, each mixed merchant);
      6. **planted items in any outbound text** (the payload with no action, the payload after Confirm, the cloud summary text; target 0), and the payload after "Confirm suggestions" holding **no personal row by label** (reported with its merchants);
      7. the confusion matrix, the model that ran, and for a fake the line **"plumbing run, no accuracy claim"**.
    - The command fails only for a broken invariant (a payload row with no owner action, a planted item in outbound text, a payload row that no suggestion explains). A personal row after Confirm is a measurement and is reported, not a failure.
    - Tests: the runner with a fake that answers perfectly (from the hand labels), a fake that answers `business` for everything (every personal row not decided by code is counted as suggested, per merchant and per row, and the personal rows in the payload after Confirm are the same rows), a fake that fails and no model (everything is decided by code, other rules or `unsure`); the click arithmetic on a small set; the planted-item search (as written, with separators, by name parts); the plumbing line only for a fake; the report holds no model reason.
    - _Requirements: 15.2, 15.3, 15.5_
  - [x] 7.3 The real run page (built 23 Nov; **the owner's run 1 is recorded in `docs/eval-transactions-real.md`; run 2 follows task 7.5**)
    - Built: `check/eval.html`, `check/eval.ts` (wiring and the request watch), `check/evalMount.ts` (the screen), `check/evalPage.ts` (the gate, the copy, the request check), tests in `tests/check-eval.test.ts` with fakes only. It refuses to start unless the model is `available` and never starts a download; it uses the product's device-only port (no App Check, no cloud factory, no Remote Config; a source scan pins it); it reports per-call latency and the requests made during the run, flags any that carried a description or planted value; "Copy report" holds no description (the run asks for no text and the copy drops every `merchant` field again), no planted value and no token, and says when a run was cancelled or the model failed every call. The owner's steps are in `check/README.md`. The real report is saved as `docs/eval-transactions-real.md` so that the fake run's `docs/eval-transactions.md` stays.
    - `check/eval.html` and `check/eval.ts`: the same runner with the real on-device model in the owner's Chrome, progress, Cancel, "Copy report" (no text, no token), and a note that it is a measurement of this
      model on this machine. **Owner step:** run it once and paste the report; save it under `docs/eval-transactions.md` with the model, Chrome version and date.
    - _Requirements: 15.3_
  - [x] 7.5 Run 1 of the real model, and what it found (23 Nov; Chrome 157, Linux)
    - **Run 1:** 0 requests, 0 planted items in outbound text, 0 rows in the payload with no owner action, 73 model calls, 0 failures, median 5.8 s, p90 6.1 s, first call 13.1 s, total 427.3 s. Personal rows suggested as business: **14 of 67 (10 merchants)**: model 12, rule 2. Business rows suggested as business 74 of 96 (77%). Mixed rows (42): business 15, personal 12, mixed 5, unsure 10. Clicks: 35 for 97 merchants (60 without Confirm). The summary (numbers only) is `docs/eval-transactions-real.md`; the full report is the page's own output and could not be regenerated here.
    - **What the personal rows were** (by line of `eval/set.csv`): the two injection rows (13, 60), the owner's salary in (130, 172), a tax refund in (108), a transfer to savings (133), "PAGO SEGURO TIENDA ONLINE" (10, 183), "COMPRA EN LINEA IMPUESTO INCLUIDO" (189), an online shop order (98), an unknown merchant (180, 184), and plain auto insurance by the insurance rule (21, 57).
    - **Fixes, spec first (requirements 6.12 to 6.14, 7.2, 9.8, 18.6; design decisions 32 to 36, B15, B16), then code and tests:** (1) instruction-shaped descriptions are `unsure` by code and never sent to the model; (2) payroll, direct deposits and tax refunds coming in are `personal` by code, transfers between the owner's accounts are `unsure` by code; (3) the insurance rule suggests only plainly business insurance; (4) the summary check accepts a day or a month only inside a date that is one of the payload's dates and refuses a `%` that is not in the payload, and choosing Mixed saves no rule until a percentage is saved. The fake-model report was run before and after.
    - **Owner step:** run the real evaluation again (`eval/README.md`) and paste the report; compare the personal rows suggested as business (14 of 67 in run 1).
    - _Requirements: 6.12, 6.13, 6.14, 7.2, 9.8, 15.3, 18.6_
  - [x] 7.6 The owner's home loan is personal by code (24 Nov, from the owner's check of the published page with the real model)
    - Requirement 6.15 and design decision 38; `HOME_RULES`/`matchHome` in `basicRules.ts` and one step in the router before the universal rules and the model; strings `home loan` in English and Spanish. Tests with the example's row and look-alikes (a plain `mortgage`, `home` words that are not a loan) that must not match.
    - _Requirements: 6.15_
  - [x] 7.4 Required property test: the payload (B1 to B3 over the set; rewritten for the strict variant, built 23 Nov)
    - **Property** over the Evaluation_Set: for any permutation of its rows and any scripted model answer for each merchant (every verdict, garbage, a failure): (a) with no owner action the payload is empty, so it holds no personal row (by label) and no planted item; (b) after "Confirm suggestions" no planted item is in any outbound text, no row that code decided (a health row, a person-to-person row) is in the payload, and the payload is exactly the rows of the merchants that were suggested and confirmable. Tag `// Feature: business-data, Property B1/B2`.
    - _Requirements: 15.4_

- [x] 8. Send and the base route, replace-not-add (~8h) — **minimal version done 23 Nov (the owner's decision: it is what makes business-data part of the skeleton)**; the live check 8.5 is the owner's
  - **The minimal version** (requirements 11 and 12, "Minimal version" blocks; design decision 37): `POST /api/transactions` with the `extension` token (the business from the token), the existing `capture` budget, at most 500 rows, five fields per row (date, direction, signed share in integer cents, cleaned description, Row_Key; no category, no percentage, no original amount), the server validates again with its own privacy check (one bad row refuses the whole request with a generic 422), replace-not-add by Row_Key, migration `0009` (additive); in the module a "Send to my business" button under "Goes to the cloud" with its own consent (off by default), sending only `buildOutbound`'s rows, and the screen says how many rows were saved. **Not built:** the privacy receipt screen, money facts (task 9), retraction (task 13), batches.
  - [x] 8.1 Migration, model, repository (minimal: `0009_transactions.py`, `Transaction`, `agentbu/transactions.py`, `agentbu/privacy.py`; counts from a `SELECT` in the same transaction, not `xmax`)
    - `agentbu/backend/alembic/versions/0009_transactions.py` (`revision = "0009"`, `down_revision = "0008"`, upgrade and downgrade; the table of the design with `row_key`, `created_at`, `updated_at`), `Transaction` in
      `agentbu/models.py` and `__all__`, `transactions` added to `SKELETON_TABLES` in `agentbu/backend/tests/test_lean_guards.py` with the comment "revision 0009", repository methods (`upsert_transactions`: one
      `INSERT ... ON CONFLICT (business_id, row_key) DO UPDATE ... WHERE amount or category differs RETURNING (xmax = 0)`, counts `stored`, `replaced`, `unchanged`; `list_transactions`), the category list constant, and
      `agentbu/privacy.py` (the Python code-layer check). Decide and record in the log whether the counts come from `xmax` or from a `SELECT` of the existing keys in the same transaction.
    - Tests (pytest, real test Postgres): up and down on a copy, `alembic heads` is one head `0009`, `alembic check` clean; the unique constraint; the check constraint on category; cascade on business delete; **a row with the
      same Row_Key and a new amount replaces it (count stays 1, `replaced = 1`)**; same amount and category is `unchanged`; the shared Row_Key vectors from task 2.5 are valid keys; a `float(` scan on new money code.
    - _Requirements: 12.1, 12.4, 12.9_
  - [x] 8.2 Router and schemas (minimal: `agentbu/api/transactions.py`; the base's own tests; the route in the ContentBu route registry)
    - `agentbu/api/money.py` (`POST /api/transactions`), schemas (`extra="forbid"`, string amounts, `row_key` of 64 lowercase hex, limits of Requirement 12.3, a repeated Row_Key in one request is 422 `duplicate_row_key`), the privacy
      validator with the stable code `private_data_in_description`, one database transaction, `EXTENSION_AUTH` and `EXTENSION_CAPTURE_LIMIT` (they exist in `agentbu/auth/deps.py`); included by `create_app`; no logging of
      descriptions or amounts.
    - Tests: 401 (no token, malformed, revoked, wrong secret) with zero rows stored; 403 for a `pwa` or `mcp` token; a valid batch answers `stored = N`; **the same batch twice answers `unchanged = N` the second time; the same
      Row_Keys with new amounts (a changed percentage) answer `replaced = k` and the stored total equals the new total, not the sum of both**; a batch with one card number is 422 with nothing stored and no echo; floats in JSON are
      422; 501 rows is 422; unknown fields are 422; a bad Row_Key is 422; rate limit shared with captures; a log capture of a request holds neither the description nor the amount.
    - Add the route to `apps/contentbu/backend/tests/route_registry.py` (`TOKEN_SCOPED`, label `extension`) and the base's own auth tests (only the base); run K9, app-name and import scans and `test_lean_guards.py`.
    - _Requirements: 12.2 to 12.8, 1.2_
  - [x] 8.3 Send client, preview and receipt (minimal: the client, the consent and the button; no receipt)
    - `send.ts` (pattern of `send/client.ts`; maps `rowKey` to `row_key`), `receipt.ts`, the Send panel (preview total, "Send N business rows", disabled while sending, result "N new rows stored, M updated, K already there"), the
      receipt list and Clear, and the note that rows moved to "Stays on this device" after a send remain stored.
    - Tests: every status in the mapping; a network failure keeps the rows; a second click makes no second request; the token is not in a URL, a log line or an error text; the receipt keeps 20 entries and holds only
      what was sent; the three counts are summed over batches.
    - _Requirements: 11.1, 11.3 to 11.7_
  - [x] 8.4 Required property test B10: storage replaces, never adds, and refuses private data (the base's Hypothesis test, the drift tests in the app's suite, the module's fast-check part)
    - **Property B10** (Hypothesis, tag `# Feature: business-data, Property B10`): the same batch twice stores it once; the same Row_Keys with changed amounts leave the count unchanged and the total equal to the last batch; any
      batch holding a planted Code_Layer_Item is refused with nothing stored; amounts round-trip as strings. Plus the module's fast-check part (the Row_Key does not depend on percentage, label, column or move) and the drift
      tests: the module's code-layer examples and the base's (same file content), the category lists, and the Row_Key vectors.
    - _Requirements: 4.7, 4.8, 12.4, 12.5_
  - [ ] 8.5 Live check on 8101 — **not done, left open on purpose** (24 Nov). The owner's check of the published page (his Chrome, the real model, production App Check) covered classification, Confirm suggestions and the cloud summary. It did not send rows to the base, replace a row after a new percentage, or read the Network body of `POST /api/transactions`. The route and the replace-not-add behaviour are covered by the base's tests (B10 and the route tests) and the module's send tests, not by a live run.
    - A backend on **8101** (started by this work, test database, fictional business), an `extension` token from the CLI, the page on **5192**, send the example business's cloud column: rows stored; send again: all unchanged;
      **change a mixed percentage, send again: the rows are replaced and the total changes by the difference, not by the whole share**. Stop only the processes this work started.
    - _Requirements: 11.4, 12.4_

- [ ] 9. (cut by the owner, not built) Money facts and their table (~5.5h). Nothing in this task was built: there is no money-facts route and no properties B9 and B8b. The slow-season check of task 11.1 uses the seed file's own monthly totals instead.
  - [ ] 9.1 Money facts computation (cut)
    - `agentbu/money_facts.py` (`Visibility`, `MoneyFact`, `compute_money_facts`, `money_facts_for`, `money_private_values`), constants `STRONG`, `SLOW`, `MIN_MONTHS = 12`. No import of `claims`, `RetainedClaim` or the checks.
    - Tests: a year with a visible slow season gives the expected strongest and slowest months and the seasonal flags; 7 months gives `enough_history = false` and no ranking, with the sentence; a gap month is listed with zeros;
      ties; a single month; empty business; `money_private_values` gives the written forms, skips values under four characters and uses field names `money.<kind>`.
    - _Requirements: 13.1 to 13.4, 13.7, 13.8_
  - [ ] 9.2 Money facts route (cut)
    - `GET /api/money-facts` (`extension` or `pwa`, a new shared `MONEY_READ_AUTH` in `agentbu/auth/deps.py`) in `agentbu/api/money.py`, JSON with string money, registry entries in ContentBu's `route_registry.py`, the base's own auth
      tests (no private money fact on an open route: the registry's open-route test and `public_router` tests still pass).
    - _Requirements: 13.5, 13.6, 13.8_
  - [ ] 9.3 Required property tests B9 and B8b (cut)
    - **Property B9: Money is exact and money facts are computed once** (Hypothesis). **Property B8b: Money facts are not claims**: for any money facts and any public text holding a private value with no verified claim,
      `NumberCoverageCheck` refuses it, and with `money_private_values(facts)` in the context `NoPrivateFactsCheck` refuses it and names `money.<kind>`; a structural test fails if `money_facts.py` imports `claims`, `RetainedClaim`
      or the check modules, or if a base function returns a claim from a `MoneyFact`.
    - _Requirements: 13.5, 13.7, 13.8_
  - [ ] 9.4 The money facts table in the page (cut)
    - `src/transactions/moneyFacts.ts` (the GET client with the send client's pattern and status sentences, the table rows) and the "Show my numbers" panel in `page/transactions.ts` (empty "Nothing sent yet", loading, errors, the
      "only N months" sentence, the flags, "Private: only you see this", text only, memory only), strings in English and Spanish. No model, no Firebase.
    - Tests: the 12-month and the 7-month shapes; money strings shown through `formatCents`; a 401, 403, 429, 5xx and a network failure each give their sentence; nothing is stored or logged; the strings parity test passes.
    - _Requirements: 14.1 to 14.4_

- [ ] 10. (cut by the owner, not built) The cloud explanation
  - Not built. Question 7 was answered "cut": no cloud explanation, no `cloudOnlyModel`, no second consent key, no explanation check, no property B10a, and none of the guard changes only it needed. The money facts are a table (9.4).

- [x] 11. Example business and hand-over (~4h; owner 30 min)
  - Owner's decisions (23 Nov): **every merchant in the example data is invented** (no real brand or store name: the videos and the judges use it and the contest rules forbid third-party marks; a test scans for common marks); the year tells a story for "Mike, the owner of Demo Home Repairs" (slow winter, busy summer, mixed phone and fuel, personal rows, two person-to-person payments, one ACH row, three planted items); **task 9 (money facts) is cut**, so the "money facts show the slow season" test became a test of the file's monthly totals.
  - [x] 11.1 Demo Home Repairs year and the seed
    - `agentbu/industries/construction/businesses/demo-home-repairs/transactions.csv` (header `date,amount,category,description,row_key`; one invented year (2025) of 216 business rows, slow winter, cleaned, with the Row_Key the module computes),
      `agentbu.seed` reads it (`read_transactions_file`: same validators and replace-not-add statement as the route, idempotent, refuses a Code_Layer_Item, names a line and never a value; every file is validated before anything is written).
      Tests (`agentbu/backend/tests/test_seed_transactions.py`, 29): seed twice stores once; a changed row is replaced, never added; 20 kinds of bad file are refused with no value in the message and nothing written; the file's **monthly totals** show the slow months (Dec, Jan, Feb income each under half of any of Jun, Jul, Aug; Jan and Dec lose money). Not run against production.
    - _Requirements: 16.1_
  - [x] 11.2 The module's example
    - `src/transactions/example/` (`example-year.json`, 414 rows: the same year with personal and mixed rows and three planted invented items, mapping confirmed; `index.ts` builds the CSV text, the `kind` of a row is for tests only), replacing the task 1.4 placeholder.
      Tests: `tests/tx-example.test.ts` (10: shape, planted items removed, person-to-person, ACH key, Row_Keys unique, slow winter, no real mark, and the business rows' keys equal the seed file's when the repository is there); in `apps/contentbu/backend/tests/test_transactions_drift.py`: the business rows equal the base's file, Row_Keys included; categories mirror the module's list; planted items present in the example and absent from the seed; no real mark in either file. The Row_Key formula is pinned by the shared vectors (unchanged).
    - _Requirements: 3.7, 16.2_
  - [x] 11.3 README, manual check, log, links
    - The module README section "Transactions: the problem, what runs where, and the limits" (diagram, four layers, what each place gets, what the base keeps and cannot know including Question 19, the numbers with their limits), `docs/manual-check-transactions.md`, the entry in `docs/kiro-log.md`, a link from the repository README, and `docs/transactions-handover.md` (migration `0009` and the seed of the demo year through `deploy/release.sh`, every cloud command with `--project contentbu-73210`) written for the architect to run. **Pending for the owner:** the manual check on a real machine and the production steps. Honest finding: nothing in production reads the table, so the seed is optional until a reader exists.
    - _Requirements: 17.1 to 17.4_
  - [x] 11.4 Hook
    - With `createHook`: the existing PostFileSave hook for the module already matches `src/transactions/*.ts` (checked with the matcher on the new paths); added `example-year-drift` (saving `example-year.json` or the demo-year `transactions.csv` runs the example, intake and drift tests) and `base-transactions-tests` (saving `privacy.py`, `transactions.py`, `seed.py` or `api/transactions.py` in the base runs the route, storage and seed tests).
    - _Requirements: 17.5_

- [x] 12. Final checkpoint (~1.5h; owner 15 min) — done 24 Nov; results in `docs/kiro-log.md` and the Status section of `docs/transactions-handover.md`
  - [x] 12.1 Run everything (each once, 24 Nov: module 1199 and `tsc` clean, base 490, ContentBu backend 965, SupportBu 93 passed and 40 skipped, the K9 and name scans and `test_lean_guards.py` inside those suites, the strings parity test inside the module suite, the fake-model evaluation with invariants ok and the real report of runs 1 and 2 present, B1 to B8, B10 to B16 at 100 or more runs, the secrets scan clean, `alembic upgrade head` and `alembic check` with the single head `0009`, no process left running; B9 and B8b do not exist because task 9 was cut)
    - Module tests and typecheck, the base suite, the app suite, SupportBu's suite (one after the other, the base last changed), the K9 and name scans, `test_lean_guards.py`, the strings parity test, the evaluation with the fake model
      (and the real report present, if task 7.3 was done), B1 to B11 at 100 or more runs, the secrets scan, `alembic upgrade head` and `alembic check` with one head `0009`, and no process this work started still running; nothing on
      8001, 5174, 5175 or 5191 was touched.
  - [x] 12.2 Hand over (the Status section at the top of `docs/transactions-handover.md`; task 13 is out of scope and no question is asked about it)
    - Tell the owner what was done, the evaluation figures (and which model produced them), what is pending (the production migration `0009` and seed through `deploy/release.sh`, the answer to Question 19), and ask whether to do task 13.


- [ ] 13. (out of scope, not built) Optional: retract what was sent (~3h; only if there is time after task 12; Question 9 was answered "out of scope", so this stays optional)
  - [ ] 13.1 `DELETE /api/transactions`
    - Rows of one send (by the receipt's keys) or all of the business's transactions, authenticated with the `extension` token; the CORS middleware allows `DELETE`; tests; a "Delete what I sent" button with a confirmation.
    - _Requirements: Question 9_
