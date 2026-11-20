# Implementation Plan: lean-base

## Overview

The brief's order, with two stops for the owner and a third for Team A's review:

1. **Baseline** (task 1, about 0.5 h): counts, known failures, hashes. Nothing changes.
2. **(a) The tools SupportBu needs** (tasks 2 to 6, about 6 h): "never a price", public versus private, the revision `0008` and the
   owner hand-off, public access with limits. The judges' code (task 6) is **blocked** until the owner decides.
3. **(b) The "new app" hook** (tasks 7 and 8, about 3 h): the recipe, the checker, the hook, the startup site and the developer guide.
4. **CHECKPOINT 1** (task 9): tools and hook done. The owner looks, answers the open Questions, and Team A may review.
5. **(c) The move** (tasks 10 to 16, about 6 h): the Inventory first, then **CHECKPOINT 2** (the owner looks before anything
   moves), then the guards, then the move in small steps.
6. **(d) ContentBu in the hook's shape and the all-apps test** (task 17, about 1 h).
7. **(e) The brand and the visual kit** (tasks 18 and 19, about 2.5 h): the first thing to cut.
8. **Final checks and write-up** (task 20, about 0.5 h). **The plan stops after task 20 for the owner's review.**

Property tests (prices, private facts, hand-off isolation, public routes) are **required**. Other tests are written inside the task they
belong to. No test calls a real network or Nebius (the fakes do). Tasks marked `*` are optional.

Working rules for every task:

- **Branch `esqueleto`.** The base (`agentbu/backend/`) is Team A's: this spec owns it for its duration and Team A reviews before
  `main`. No push, no merge, no release. `git status` before each checkpoint shows only the paths of the task.
- **Never read `.env`.** No cloud command (`gcloud`, `firebase`, a deploy, a migration against Neon). Migrations run only on the
  **test database** (`-x db=test` or the fixtures).
- **Production's chain is append-only.** Never edit `0001` to `0007`. No `DROP`, `RENAME` or `stamp` in a new revision. Revision numbers
  are confirmed with Team A before a file is created (Question 16).
- **Ports.** 8001, 5174, 5175 and 5191 belong to the owner. This work uses **8101** (backend) and **5192** (Vite,
  `npx.cmd vite --port 5192 --strictPort`) only if needed. Start with `control_pwsh_process`, keep the returned id, and **stop only that
  process**. If a port is taken, stop and say so.
- **Windows.** PowerShell; Python from `agentbu/backend/.venv/Scripts/python` and `apps/contentbu/backend/.venv/Scripts/python`; `npm.cmd`
  and `npx.cmd`. **Read files with the file tools. When a command's output is needed, redirect it to a file under `.local/` and read
  that file.** No long PowerShell pipelines.
- **Two suites share one test database:** run the base suite and the ContentBu suite one after the other.
- **No new dependency** in any `pyproject.toml` or `package.json` without the owner's yes (Questions 8 and 19).
- **The known Windows failures** are `test_d7` (path separator), `test_private_capture_standalone` (symlinks) and the private-capture H5
  and H6 property tests (timeouts). They are compared **by name** against the baseline, never hidden.
- **K9:** the base names no app and no industry (including in tests, `.ini`, `.toml`, `.css`, `.svg`); the ContentBu app code names no
  industry.
- Every owner-facing string in both tables (EN and ES); the EN/ES strings hook must pass on every save of a table.
- After each priority stop, report the counts of the four suites against the baseline of task 1.

## Tasks

- [x] 1. Baseline
  - [x] 1.1 Count and record
    - Collect and run, one after the other, the base suite (`agentbu/backend`), the ContentBu backend suite (786 tests expected by the
      brief), the web suite (`apps/contentbu/web`, `npm.cmd test`) and the private-capture suite, each with output redirected to
      `.local/baseline-<suite>.txt`.
    - Write `docs/lean-base-baseline.md`: each suite's pass, fail and skip counts, the names of the failures (compare with the known
      Windows list), the SHA-256 of `0001` to `0007`, the head of the chain (`0007`), the OpenAPI `paths` hash and route list from
      `tests/data/baseline_snapshot.json`, and `git status` clean.
    - A failure that is not on the known list is reported and **stops the plan**; it is not "fixed" here.
    - _Requirements: 8.2, 15.6_

- [x] 2. Tool 1: "never a price" (priority a)
  - [x] 2.1 `find_prices` and the word table
    - `agentbu/tools/prices.py`: the rule table of the design (currency signs and words, spelled amounts, ranges, "from"/"desde" with
      a currency or unit, price units), normalization (case, accents, digits, thousands separators of both languages), `PriceMatch`.
      The false-positive policy of Question 10 as written in the design; `FIXED_SENTENCES` in both languages.
    - `tests/test_prices_examples.py`: the examples of Requirement 1.2 in both languages, and the not-a-price list (phone, street
      number, year, "from 9 to 5", "de 9 a 5", "3 bedrooms").
    - _Requirements: 1.2, 1.7, 1.8_
  - [x] 2.2 The check, the reviewer and `guard_answer`
    - `checks/never_a_price.py` (slug `never_a_price`, registered like the others; ignores the network). `tools/guard.py`:
      `PriceReviewer` protocol, `NebiusPriceReviewer` (purpose `price_review`, reasoning off, added to
      `DEFAULT_REASONING_BY_PURPOSE`), `GuardResult`, `guard_answer` (code layer, private-facts layer when task 3 lands, review layer,
      fail closed). `FakePriceReviewer` in `components/fakes.py`.
    - Tests: a refusal returns the Fixed_Sentence in the right language; a review error and the daily cap both refuse; the review
      cannot clear a code-layer match; demo mode skips the review but not the code layer.
    - _Requirements: 1.1, 1.3, 1.4, 1.5_
  - [x] 2.3 Property test (required)
    - `tests/test_prices_property.py` (Hypothesis): generated price text in both languages (formats, signs, words, ranges, unit
      phrases, surroundings, case, with and without accents) never survives `guard_answer` with the review stubbed to "no price";
      generated text with no amount and no price word passes the code layer unchanged.
    - _Requirements: 1.6_

- [x] 3. Tool 2: public versus private (priority a)
  - [x] 3.1 The projection and the leak check
    - `tools/facts.py`: `public_facts`, `public_context`, `leaked_private_values` (returns field names, not values). `CheckContext`
      gets the optional `private_values` field (default empty). `checks/no_private_facts.py` (slug `no_private_facts`).
    - `guard_answer` runs it. A test lists the profile's fields and fails when one appears in `PublicFacts` without being in the
      allowlist table.
    - _Requirements: 2.1, 2.2, 2.3, 2.4_
  - [x] 3.2 Property test (required)
    - `tests/test_public_facts_property.py`: for any generated profile, `public_context` holds no Private_Value that is not also a
      Public_Fact, and a text containing a Private_Value never leaves `guard_answer`.
    - _Requirements: 2.5_

- [x] 4. The revision `0008` and Tool 3: the owner hand-off (priority a)
  - [x] 4.1 Confirm the number, then write `0008`
    - The owner decided: this spec uses `0008` (Team A has been asked to confirm; if they change it, only the number changes).
    - `0008`: tables `owner_handoffs` and `public_rate_events` (design: "Tool 3", "Tool 4") and the column
      `business_profiles.public_info` (JSONB, default `{}`), additive, with `downgrade`. Models in
      `agentbu/models.py` with the deterministic names. `alembic/README.md` documents "ContentBu's tables were born before the
      skeleton".
    - `tests/test_migrations_lean.py`: `0001` to `0007` hashes unchanged; an empty upgrade equals the baseline plus the two tables;
      no destructive operation in `0008`.
    - _Requirements: 3.4, 10.1, 10.3, 10.4, 10.5_
  - [x] 4.2 `HandoffRepository`
    - `tools/handoff.py` as designed: business-scoped, status machine, no logging, `repr` with ids only.
    - `tests/test_handoff.py`: isolation by business (property), the transitions, a distinctive string in `details` appears in no log
      record, no exception text and no `repr`, a syntax-tree test that the module uses no `logging` or `print`.
    - _Requirements: 3.1, 3.2, 3.3, 3.5, 3.6_

- [x] 5. Tool 4: public access with limits (priority a)
  - [x] 5.1 Limits and settings
    - `AppLimits` fields `public_business_ids`, `public_per_ip_per_hour`, `public_per_business_per_hour`; settings
      `PUBLIC_BUSINESS_IDS`, `PUBLIC_IP_HASH_KEY`, `PUBLIC_APP_CHECK`, the two hourly limits, `NEBIUS_PUBLIC_DAILY_COST_CAP_USD` (the
      defaults fail closed; `_base_fields` carries them so `ContentBuLimits` inherits them unchanged).
    - `PublicLimiter` in `tools/public.py`: keyed hash of the IP (last `X-Forwarded-For` hop), advisory lock per key, sliding hour,
      pruning; no address is stored in text.
    - The public cap in `NebiusClient`: purposes starting with `public_` are summed separately; the global cap still applies.
    - _Requirements: 4.2, 4.3_
  - [x] 5.2 The router and the gates
    - `public_router`: declared-business gate (404), `AppCheckGate` protocol with `FakeAppCheckGate`, `DisabledGate` only with
      `PUBLIC_APP_CHECK=off` and a local database, the two limits, `Cache-Control: no-store`, no cookies, allowlist response model.
      The real Firebase verifier is **not built here** (task 5.4).
    - `tests/test_public_access.py`: undeclared business 404, per-IP and per-business 429 with `Retry-After`, missing App Check 401,
      no gate configured in production closes the routes, no `Set-Cookie`, an owner token makes no difference, a walk of the OpenAPI
      schema of every public route fails on a token-like field name.
    - _Requirements: 4.1, 4.4, 4.5, 4.6, 4.7, 4.9_
  - [x] 5.3 Access log and customer data
    - Test that a customer's message and a Handoff's `details` never reach the access log or any captured record on a public route.
    - _Requirements: 4.8_
  - [x] 5.4 The real App Check verifier (accepted after Checkpoint 1)
    - `agentbu/tools/app_check.py`: `FirebaseAppCheckGate` behind `AppCheckGate`, keys from the JWKS endpoint in a cache (at most
      6 hours; an unknown `kid` refetches at most once a minute), RS256 and type JWT only, `iss` and `aud` against
      `FIREBASE_PROJECT_NUMBER`, `exp` and `sub` required. `create_default_app` sets it when the setting is present. Dependency
      `PyJWT[crypto]>=2.10`.
    - `tests/test_app_check.py`: keys generated per run, a fake key set, `urlopen` patched to fail; valid, every kind of bad token,
      caching, rotation, fetch failures.
    - _Requirements: 4.4_
  - [x] 5.5 Limits of every installed app (Question 21)
    - `agentbu.plugin.combine_limits`: one object that is an instance of every app's limits class; a shared limit with different
      values stops the start naming the field and the apps, never the value. `tests/test_plugin_limits.py` with two fake plugins.
    - _Requirements: 4.1_

- [x] 6. Tool 5: the judges' code and demo mode (owner said YES to Question 14; built after task 5)
  - [x] 6.1 `resolve_mode`, the hash and the second cap
    - `resolve_mode`, hash comparison with `compare_digest`, `code_guess` counting against the IP limit, the judges' budget as a second
      purpose-prefix cap, the header added to redaction. No code in the repository: only its hash, read from settings
      (`JUDGES_CODE_HASHES`); the handover note names the secret.
    - _Requirements: 5.1, 5.2, 5.3, 5.4_
  - [x] 6.2 ContentBu's minimal demo mode
    - For a business the deployment declares as a demo business (`public_demo_business_ids`): a generation request without the code
      returns a post generated earlier for that business, marked `demo`, with no Nebius call; with the code it runs live. Any other
      business or request is unchanged. Tests prove both modes and that nothing else changed.
    - _Requirements: 5.1, 5.2, 5.5_

- [x] 7. The "new app" hook (priority b)
  - [x] 7.1 The checker
    - `agentbu/testing/app_shape.py`: `check_app(path) -> list[str]` of missing pieces, public-import scan (needs `PUBLIC_MODULES` in
      `agentbu/__init__.py`, Question 18), and the other-app-names scan. `tests/test_app_shape_checker.py`: accepts the template and
      rejects each mutation (no entry point, wrong name, a private import, another app's name in a file).
    - _Requirements: 6.3, 6.5, 6.6, 12.3_
  - [x] 7.2 The recipe, the script and the hook
    - `.kiro/steering/new-app.md` (stop conditions, input, the exact tree, the generated file templates kept as files beside it, "after
      building: verify, then report", and the developer guide), `.kiro/scripts/verify_app.py`, `.kiro/hooks/new-app.json`
      (`PostFileCreate`, matcher `apps/[^/]+/APP\.md$`). Commands given for `.venv/Scripts/python` and `.venv/bin/python`.
    - In the same task, fix the `new-industry` hook's prompt to name the Windows interpreter path too (owner's answer to Question 20).
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.7, 7.1_
  - [x] 7.3 Run it once on a throwaway app and measure
    - Create `apps/zz-throwaway/APP.md` and let the hook build the app. Run `verify_app.py` and the app's tests. Delete **only**
      `apps/zz-throwaway/` (and its steering note). Record the time from file creation to green, as it was, in `docs/kiro-log.md`.
    - `tests/test_migrations_lean.py::test_app_branch` (with a temporary plugin) is written in task 14, where the mechanism is built.
    - _Requirements: 6.6, 6.8_

- [x] 8. The startup site and the developer guide (priority b)
  - [x] 8.1 AgentBu as a skeleton
    - `deploy/sites/agentbu/index.html` and `es/index.html`: the skeleton wording, a short "Build your agent on AgentBu" section
      linking to the guide, "and, soon, its money" removed from the spine caption in both languages. Same tokens, no script, no
      external request, no claim that is not true today. Nothing else in `deploy/`.
    - The base README's developer guide (or a link to `new-app.md`), and the honest line that ContentBu came first and the skeleton was
      extracted from it.
    - Screenshots at 390 and 1280 px (Playwright through the web app's `@playwright/test`) to `.local/screenshots-lean-base/`.
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

- [x] 9. **CHECKPOINT 1: tools and hook**
  - Run the base suite and the ContentBu suite (one after the other), the K9 tests, and `git status` (only the paths above). Report the
    counts against the baseline, the answers needed (Questions 5, 7, 8, 9, 10, 13, 14, 16, 17, 18), and the measured hook time.
  - **Stop. The owner looks, answers, and Team A may review before the move starts.**
  - _Requirements: 15.6, 15.7_

- [x] 10. The Inventory (priority c) and **CHECKPOINT 2**
  - [x] 10.1 Write the Inventory
    - `docs/lean-base-inventory.md`: every class, function, module, schema and test that moves, with the destination and the reason;
      everything that stays and why; the mixed methods; what `claims` does (Question 15); the baseline of task 1; the decision for each
      item of "What else is single-app". Corrects the design's lists against the code (counts the lines of `repository.py` that move).
    - _Requirements: 8.1, 8.2, 8.3, 8.5, 9.5_
  - [x] 10.2 **Stop for the owner's look.** Nothing moves before the answer.
    - _Requirements: 8.4_

- [x] 11. Guards and snapshots first (priority c)
  - [x] 11.1 Metadata baseline and the red guards
    - Save `tests/data/metadata_baseline.json` (tables, columns with type and nullability, server defaults, constraint names and texts,
      indexes, foreign keys) from the **current** metadata, in the ContentBu environment.
    - Write the guards that fail on today's base (the tables allowlist of Requirement 11.2, the moved-names scan, the "metadata equals
      baseline" test). They are red now and turn green as the steps land.
    - Make the model helpers public (`uuid_pk`, `created_at`, `updated_at`, `business_fk`, `jsonb_default`) with the old names kept as
      aliases until task 14 ends.
    - _Requirements: 9.3, 11.1, 11.2, 11.3, 11.4_

- [x] 12. Move `captions.py` and `postcheck.py` (priority c)
  - [x] 12.1 Move and repoint
    - To `contentbu/captions.py` and `contentbu/postcheck.py`; update the three importers in ContentBu; the base no longer has them.
      Suites at the baseline.
    - _Requirements: 9.1, 9.2_

- [x] 13. Move the ContentBu-only schemas (priority c)
  - [x] 13.1 Move and repoint
    - To `contentbu/schemas.py` per the Inventory; the base's `__all__` shrinks; the 14 importers are updated. `test_restructure_guards.py`
      passes unchanged (the OpenAPI hash does not move). The base tests `test_schemas.py` and `test_serialization_roundtrip.py` move
      their ContentBu cases.
    - _Requirements: 9.1, 9.2, 9.6_

- [x] 14. Move the models, load apps in `env.py`, build `agentbu.migrate` (priority c)
  - [x] 14.1 Move the models
    - `Idea`, `IdeaCapture`, `ContentPost`, `Claim`, `AdvisoryFlag`, `OwnerEdit` to `contentbu/models.py` on the same `Base`.
      `ContentBuPlugin` imports the module at load. The metadata baseline test and `test_empty_upgrade_matches_baseline` pass.
    - _Requirements: 9.1, 9.3, 10.3_
  - [x] 14.2 `env.py` and the wrapper
    - `env.py` calls `discover_plugins()` so installed apps register their models, and refuses `check` and autogenerate in a base-only
      environment with a message. `agentbu/migrate.py`: base chain plus each installed plugin's `migrations_dir`, one command
      (`python -m agentbu.migrate upgrade heads`). Plain `alembic` keeps working on the Base_Chain.
    - `test_check_at_0007` and `test_app_branch` (a temporary plugin, its own revision with `depends_on="0007"`, `heads` shows two,
      downgrade of the branch alone, base tables untouched) pass. The handover note for Team A (Question 5) is written in
      `docs/lean-base-handover.md`; no `deploy/` file is edited.
    - _Requirements: 10.2, 10.6, 10.7_

- [x] 15. Split the repository (priority c)
  - [x] 15.1 `ContentRepository`
    - The idea and post methods, inputs and errors move to `contentbu/repository.py` (`ContentRepository(MemoryRepository)`); the
      base keeps the rest; ContentBu's dependencies, services and routes use the new class; `apply_capture_sources`,
      `list_posts_citing_capture` and `get_capture_trust` land where the Inventory said. No function exists twice.
    - Base tests `test_repository_smoke.py`, `test_memory_isolation_property.py`, `business_support.py` and `test_models.py` lose their
      ContentBu cases to the app's suite (moved, not deleted).
    - _Requirements: 9.1, 9.4, 9.5_

- [x] 16. Tighten the guards and compare the counts (priority c)
  - [x] 16.1 Green guards, the counts
    - The red guards of task 11 are green. The old aliases of the model helpers are removed. Run the four suites; compare the counts and
      the names of the failures with the baseline; **every difference is explained** (a test moved, not lost). The web and private-capture
      suites did not change.
    - `git status`: only the paths of the move.
    - _Requirements: 9.2, 9.7, 11.1, 11.2, 11.3, 11.4, 15.6_

- [x] 17. ContentBu in the hook's shape, and the all-apps test (priority d)
  - [x] 17.1 The shape
    - ContentBu gets `migrations/versions/.gitkeep`, `GET /api/contentbu/health` (Question 17; the route snapshot is updated in the same
      commit, reviewed), `tests/test_app_shape.py`, a README section and `.kiro/steering/contentbu.md`.
    - Done. The README section and the steering note say plainly that ContentBu came first and the skeleton was extracted from it.
      The checker found two more things, both fixed: `postcheck.py` imported `agentbu.checks.non_empty_text` (not public), so
      `agentbu.checks` now exports `NonEmptyTextCheck` and ContentBu imports it from there; and `tests/test_deploy_config.py` named the
      other app, so it now reads the app names from `apps/`.
    - _Requirements: 12.1_
  - [x] 17.2 The all-apps test
    - `agentbu/backend/tests/test_all_apps_shape.py` reads `apps/*` and runs the checker on each folder with a `backend/`; the SupportBu
      placeholder is reported as not built. The public-tools-only scan passes for ContentBu (`PUBLIC_MODULES` lists what it uses;
      `agentbu.models` stays public).
    - Done. SupportBu is no longer a placeholder, so both apps are checked; a folder without a `backend/` is reported as not built
      (tested on a temporary folder). `PUBLIC_MODULES` did not change.
    - _Requirements: 12.2, 12.3, 12.4_

- [x] 18. A brand per business from its logo (priority e; **cut first if time runs short**)
  - [x]* 18.1 The script and the hook
    - `.kiro/scripts/brand_from_logo.mjs` (Chromium found by Playwright, contrast function shared with `theme.test.ts`) and
      `.kiro/hooks/new-brand.json`. A hand-made invented logo for each demo business (no AI-generated image). The script refuses a
      non-demo business; a test fails when such a `brand/` folder is tracked.
    - Done. The pure logic is in `.kiro/scripts/brand_core.mjs` (tested from the web suite); the allowlist is
      `.kiro/scripts/demo_businesses.json`; the logo and `brand.json` of Demo Home Repairs are in its `brand/` folder; the base test
      `test_brand_folders.py` fails when a non-demo `brand/` folder exists or is tracked and checks the hook's matcher on Windows and
      Linux paths. The hook was proved once (see `docs/kiro-log.md`).
    - _Requirements: 13.1, 13.3, 13.4_
  - [x]* 18.2 How the PWA learns it
    - **Changed by the owner:** the build-time option, not the database. No revision `0009`, no change to `AppSetupOut` or the OpenAPI
      snapshot. `VITE_DEMO_BRANDS` (a JSON map from a demo business id to its folder name) is read when the PWA is built; the PWA applies
      the brand, then the industry's `theme.json`, then the default green (`src/theme/brand.ts`, `App.tsx`). Question 19 is answered by
      this choice.
    - Done. Screenshots of the Idea Board at 390 px with and without the brand: `.local/screenshots-lean-base/`.
    - _Requirements: 13.2_

- [~] 19. The shared visual kit (priority e) — **CUT, by the owner**
  - Reason: the kit already exists. Task 5 (SupportBu's work) created `agentbu/web-kit/` (tokens, logo, a test that keeps it equal to the
    skeleton theme's tokens) and SupportBu's page uses it. What 19.1 still asked for (the alias in ContentBu's PWA, moving the states, the
    startup site's inline tokens test) is not needed by any app today. Nothing in Requirements 1 to 13 depends on it; Requirement 14 stays
    partly met by the kit that exists.
  - [ ]* 19.1 `agentbu/web-kit/` (not done)
    - Move the tokens, the logo and the states there; alias `@agentbu/kit` in the PWA's `vite.config.ts` and `tsconfig.json`
      (`server.fs.allow` gets the folder); the PWA's web suite passes unchanged; a screenshot of the Idea Board at 390 px matches; the
      startup site's inline tokens are tested equal to `tokens.css`.
    - _Requirements: 14.1, 14.2, 14.3_

- [ ] 20. Final checks and write-up
  - [ ] 20.1 Everything together
    - The four suites against the baseline, the K9 tests, the migration tests, the all-apps test, the EN/ES strings hook, `git status`.
      A summary in `docs/kiro-log.md`: what was built, the hook's measured time, the honest note (ContentBu came first), the answers
      to Questions 1 to 4, and what is left for Team A (the handover note).
    - **The plan stops here for the owner's review. Nothing is pushed, merged or released.**
    - _Requirements: 15.1, 15.6_

## Answers from the owner

Given on 19 Nov 2026 after reviewing the spec.

- **Question 14 (judges' code): YES.** Task 6 is built after task 5. ContentBu's demo mode is minimal: without the code, generation
  shows posts generated earlier for the demo business, clearly marked; with the code it runs live. The code is never in the
  repository: only its hash, read from settings.
- **Question 9 (public notes): YES, in this spec.** A public field on the business profile for services, hours and areas
  (`public_info`), in the same base revision (`0008`), part of the Public_Facts allowlist. `description` stays private unless the owner
  marks it public.
- **Question 16: `0008` is this spec's base revision.** By the coordination rule the first branch merged into `main` takes `0008`, and
  this one merges first. Team A has been asked to confirm; if they say otherwise, only the number changes.
- **Question 5: a handover note for Team A is enough.** Do not edit `deploy/` (Dockerfile, `release.sh`, `check_database.py`). The note
  names the new secret `PUBLIC_IP_HASH_KEY` (and the judges' code hash setting).
- **Question 8: the App Check gate as a protocol with a fake now; no new dependency.** The real verifier waits for Team A (task 5.4).
- **Questions 6, 10, 11, 12, 13, 15, 17, 18 and 21: the recommendations are accepted** (`deploy/sites/agentbu/` in scope; "from"/"desde"
  is a price word only with a currency or unit nearby; no retention code now; ContentBu keeps its status machine and does not use the
  Handoff; a separate cap for `public_` spend; `Claim` moves with `ContentPost`; one health route for ContentBu; `PUBLIC_MODULES` in
  `agentbu/__init__.py`; the public settings live in the base `AppLimits`).
- **Question 19 (brand storage): accepted**, and it stays in task 18 (cut first).
- **Question 20: yes**, fix the `new-industry` hook's Python path for Windows too, in the same task as the new hook (task 7.2).
- **Rules unchanged:** branch `esqueleto`, never read `.env`, no cloud command, migrations only on the test database, ports 8101 and
  5192 only (stop only what was started), no commit.
- **Checkpoint 1 report** (task 9): the four suites' counts against the baseline by failure name, `git status`, and a short demo of the
  new-app hook creating and deleting a throwaway app.

### After Checkpoint 1 (Team A's review)

- **Checkpoint 1 approved.**
- **Question 8: build the real App Check verifier now.** Team A and the owner accept PyJWT with `cryptography` as dependencies of the
  base. Keys from `https://firebaseappcheck.googleapis.com/v1/jwks` with a cache, RS256, `iss` and `aud` checked against the Firebase
  project number read from settings (`FIREBASE_PROJECT_NUMBER`, named in the handover note). The fake stays for tests; no test calls
  the network. Done as task 5.4.
- **Question 21: the base combines the limits of every installed app** instead of reading only the first plugin's, with a test of two
  fake plugins. Done as task 5.5.
- **Task 10 (the move) is not started.** SupportBu comes first, built with the new-app hook, from a separate brief.

### After Checkpoint 2 (the Inventory, `docs/lean-base-inventory.md`)

- **Checkpoint 2 approved. D1 to D7 accepted as written.** Stay in the base: `origin.py` (with the `Capture` tool), `style/capabilities.py`
  (whole), `PromptTemplate` and `AdvisoryRule`, the four `PWA_*`/`EXTENSION_*` limit instances, `testing/number_oracle.py`. Move to
  ContentBu: `claims.py`, `RawClaim` and `Claim` (with `ContentPost`).
- Tasks 11 to 16 follow section 10 of the Inventory; the plan **stops after task 16 (Checkpoint 3)** with the counts against the baseline
  of the Inventory (section 1) by failure name. Task 17 is not started.
- Task 14 is proved before and after: identical metadata snapshot, `alembic check` clean on a test database at the head, and
  `upgrade head` on an empty test database creating exactly what it creates today. No `DROP`, `RENAME` or `stamp`.
- Task 15 checks the `business_support.py` cascade risk of the Inventory (3.5).
- After the PowerShell 7 switch: the order change is approved (task 15 before task 14, same task 14 checks).

### Checkpoint 3 (tasks 11 to 16 done; task 17 not started)

- **Order actually run:** 11, 12, 13, 15, 14, 16. The repository split came before the models because the base's `repository.py`
  imported the six models; moving the models first would have made the base import the app.
- **Task 14 proof, before and after** (test database only, `.local/lb_db.py prove`): `upgrade head` exit 0, `alembic check` "No new
  upgrade operations detected", 16 tables in the metadata and in the database, 0 differences from `metadata_baseline.json` and from
  `database_baseline.json` (both taken before anything moved). In the suites: `test_the_metadata_equals_the_baseline`,
  `test_alembic_check_reports_no_pending_change_at_the_head`, `test_check_at_0007_reports_only_what_0008_adds` (ContentBu) and
  `test_empty_upgrade_matches_baseline` (base) pass. No `DROP`, `RENAME` or `stamp`; no revision file was added; `0001` to `0008` unchanged.
- **The cascade risk is real:** one `DELETE` of a business fails with `fk_claims_source_capture_id_captures` while a post's claim cites
  one of its captures. The base's helper deletes only the business (the base cannot create posts any more); ContentBu's fixtures keep
  deleting posts first. Proved by `apps/contentbu/backend/tests/test_business_delete_cascade.py`, written in the handover note.
- **Counts against the Inventory baseline, by failure name:** see `docs/lean-base-inventory.md`, section 11.

### After Checkpoint 3

- **Checkpoint 3 approved** by the owner. The move (tasks 11 to 16) is committed. Task 17 is next; the plan stops for review after
  task 17, and task 18 is not started.

## Notes for review

- Tasks 2 to 5 do not depend on the move; they can be reviewed by Team A at Checkpoint 1 on their own.
- Task 4.1 needs Team A's confirmation of `0008` before the file is created; task 5.4 needs Team A's yes on a JWT dependency; task 6 needs
  the owner's yes. None of the three is assumed.
- The Questions in `requirements.md` that change the work if answered the other way: 15 (`Claim`), 14 (judges' code), 19 (brand
  storage), 9 (public notes), 7 (network in the check signature).
