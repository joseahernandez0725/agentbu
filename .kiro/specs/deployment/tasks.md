> **Note (16 Nov 2026):** paths in this spec were updated to the new layout by `.kiro/specs/restructure/`.
> **Note (17 Nov 2026):** tasks 1 to 6 are done (all local; nothing was created in Google Cloud). The owner's decisions are in `requirements.md`
> ("Decisions of 17 Nov 2026"). Tasks 7 to 10 are updated to them. The plan stops before task 7.

# Implementation Plan: deployment

## Overview

Decisions first (task 1), then everything that can be built and tested without touching Google Cloud (tasks 2 to 6), then the cloud setup
(task 7), the release script and runbook (task 8), the first Release (task 9), and the final checks and write-up (task 10). **The plan stops after task 10
for the owner's review.** Task 11 (custom domain) is dropped: the owner chose no custom domain.

Steps marked **[OWNER]** need the owner (billing, console clicks, secret values, personal logins). Kiro does the rest with the owner's
`gcloud` and `firebase` sessions. Tasks marked `*` are optional.

Working rules for every task:

- **Every `gcloud` and `firebase` command passes `--project contentbu-73210` explicitly.** The owner's default gcloud project is `contabu-prod` (another product's
  production). Never run `gcloud config set`, never change the default project or account, never use a command that reads the default project.
- **Never read `.env` or any `*.local.json`.** Settings come from the environment. The owner's private profile folder is never read by Kiro.
- **Never print, log, commit or ask for a secret value** (database URL, Nebius key). Secrets go to Secret Manager from stdin in a command the owner runs.
- **Ports.** 8001, 5174, 5175 and 5191 belong to the owner. Local container checks use **8301**; stop only a process this work started, by its id.
- **Fictional data only** in tests and in the Demo_Business. No real business is touched until task 9.
- **Nothing is deployed, created in Google Cloud or changed in billing until the task says so**, and each cloud command that creates or changes a
  resource is shown to the owner first (the project and billing are shared, and some actions cost money).
- Do not run tests or any command against the Production_Database. `TEST_DATABASE_URL` stays the local test database.
- No new runtime dependency in the backend or the web apps.

## Progress (17 Nov 2026, second round)

Done before task 7: TLS wording of `check_database.py`; App Check changed to reCAPTCHA Enterprise (code, guard, tests, production build reads `firebase-config.production.json`);
daily Nebius cost cap (decision 13); runbook uses `.venv/bin/python`. Task 3.3, 5.4, 6.3 and 7.1 were done by the owner.
Task 7: 7.2 done (APIs, Artifact Registry `contentbu` with a keep-last-3 policy, Hosting sites `contentbu`, `agentbu`, `supportbu`); 7.3 runtime account `contentbu-run` and per-secret accessor done;
7.4 secrets created empty, **waiting for the owner to add the two values**; 7.5 log exclusion done (proof after the first deploy); 7.6 done by the owner.

Third round (17 Nov 2026): secrets exist (7.4 done). Task 8 done: `deploy/release.sh`, `deploy/smoke_check.py`, the runbook, the migration template note.
Task 9.1 done: image `api:53101a8-dirty` built on Cloud Build (the first build failed because two separate `pip install --prefix` calls cannot see each other; fixed with one command),
migration job ran 0001 to 0007 on the production database, service `contentbu-api` revision `contentbu-api-00001-lev` deployed (first revision takes the traffic), Hosting
deployed (three sites), smoke check passes (empty demo list allowed until seeding), and the `/mcp/` log exclusion is proven. **Stopped before 9.2 (seeding, owner).**
Still open: the MCP Host header proof needs a real `mcp` token (after seeding), `MCP_ALLOWED_HOSTS` may need the legacy `*.a.run.app` name too.

Fourth round (18 Nov 2026): demo ids set (ContaBu and Demo Home Repairs only; Master of the Fixes is private), revision 00002 promoted, strict smoke check passes (9.2 done by the owner,
9.3 tokens issued). The owner's MCP check returned 421; the app log named the Host Hosting sends (`contentbu-api-y2uwtmcgxq-uw.a.run.app`); `MCP_ALLOWED_HOSTS` now lists both run.app names
(revision 00004 promoted); the owner repeats the check. 9.5 done: capture 4 to 7 s and generation 9 to 16 s through Hosting, far under 45 s, so no fallback is needed.

## Tasks

- [x] 1. Decisions and price check
  - [x] 1.1 **[OWNER]** Answer the Questions. Answered 17 Nov 2026: `requirements.md`, "Decisions".
    - _Requirements: 4.2, 4.5, 8.1_
  - [x] 1.2 Re-check each price against its official page; update the cost table with the date and the page; check whether Blaze changes the Gemini Developer API
    tier (cost and data terms). Done: `design.md` sections "Billing and the Gemini Developer API" and 9. Result: yes, linking billing moves Gemini to the paid tier for the project.
    - _Requirements: 8.1, 8.5_
  - [x] 1.3 ~~`gcloud config set project`~~ Replaced by the safety rule above. Only read-only, project-explicit commands are used; the owner logs in with `gcloud auth login` and
    `firebase login` before task 7 (**[OWNER]**, O8). Nothing was run against Google Cloud in tasks 1 to 6.
    - _Requirements: 10.1_

- [x] 2. Config check and secret scan (pure code, tested)
  - [x] 2.1 `deploy/check_config.py` and `deploy/service.env.yaml`. The check applies Requirements 6.2 to 6.4, refuses a secret setting in the file, and has a stricter `--release` mode.
    - _Requirements: 6.1, 6.2, 6.3, 6.4_
  - [x] 2.2 Property test **D1** in `apps/contentbu/backend/tests/test_deploy_config.py`.
    - **Property D1: production settings are rejected exactly when they break the host, CORS or demo-id rules**
    - _Requirements: 6.2, 6.3, 6.4_
  - [x] 2.3 `deploy/scan_secrets.py` and test **D3** (plus a property for database URLs, and a test that the repository itself is clean).
    - _Requirements: 3.4, 3.5_
  - [x] 2.4 Property test **D2** in `test_secret_hygiene.py`: through `create_default_app`, requests to `/mcp/<random segment>` and with a `cbt_` token write no secret to the logs.
    - **Property D2: no secret reaches the app's logs**
    - _Requirements: 6.6, 6.8_

- [x] 3. Database provider checks (no production data)
  - [x] 3.1 `deploy/README.md`, section "Database": URL form, the conversion from Neon's string, pitfalls, the switch procedure.
    - _Requirements: 4.1, 4.2_
  - [x] 3.2 **[OWNER]** The Neon project and branch exist. Still to do by the owner before 3.3: a role and the databases `contentbu` and `contentbu_check` (O3a).
    - _Requirements: 4.3, 10.1_
  - [ ] 3.3 **[OWNER]** Run `deploy/check_database.py` on `contentbu_check` (runbook, "Check the provider"): URL form, PostgreSQL version, TLS, prepared statements, `bytea`, then
    `alembic upgrade head`. Kiro cannot do this: it needs the owner's Neon credentials. Kiro's part is done: the script is tested (URL form) and rehearsed on the local database; the photo
    code was read: **photos are stored resized** (`sanitize_photo`: JPEG q85, 2048 px long edge, no metadata, before `DbPhotoStore.put`), about 0.3 to 1 MB each. `PHOTO_MAX_BYTES` stays.
    - _Requirements: 4.3, 4.5_

- [x] 4. Backend image
  - [x] 4.1 `.dockerignore`, `.gcloudignore` and `deploy/backend.Dockerfile` (two stages, non-root, no `businesses/`). Test **D4**.
    - _Requirements: 1.1, 1.2, 1.3, 3.5_
  - [x] 4.2 Docker is **not installed** on the owner's machine, so `docker build` was not run. A rebuild of the same layout in a virtual environment passes: packs load from the image's folders,
    the Alembic job migrates, uvicorn answers on port 8301, no secret in the log, no `.env` or `businesses/` present. The real build runs on Cloud Build in task 9.
    - _Requirements: 1.1, 1.2, 1.3, 1.6, 1.7_
  - [x] 4.3 Peak memory with the largest allowed photo: about 479 MiB, so the service gets **1 GiB**.
    - _Requirements: 1.5_
  - [x] 4.4 `deploy/cloudbuild.yaml`.
    - _Requirements: 1.1_
  - [x] 4.5 Checkpoint: backend suite green (see the final report of task 6).

- [x] 5. Seed changes and the Demo_Business
  - [x] 5.1 ~~`--production` flag~~ **Not needed**: `read_seed_file` already refuses a `TODO(owner)` profile, always. Test **D7** covers it through the command's exit code.
    - _Requirements: 7.5, 7.6_
  - [x] 5.2 `agentbu/industries/construction/businesses/demo-home-repairs/profile.json` (fictional). ContaBu is the professional-services demo (it stays in the repository).
    - _Requirements: 7.3_
  - [x] 5.3 ~~Move tests off the real profiles~~ **Nothing to move**: both profiles stay in the repository (owner decision 3) and the existing tests keep reading them.
    - _Requirements: 7.4_
  - [ ] 5.4 **[OWNER]** Make the private folder with the filled Master of the Fixes profile and a copy of the construction `industry.py` (layout in the runbook). Tell Kiro "folder ready" (not its path or contents).
    - _Requirements: 7.1, 10.1_
  - [x] 5.5 ~~`git rm` the two real profiles~~ Dropped (owner decision 3).
    - _Requirements: 7.4_
  - [x] 5.6 Checkpoint: backend suite green.

- [x] 6. Static apps and Hosting config
  - [x] 6.1 `apps/contentbu/private-capture/vite.page.config.ts` (production build of `page/`, base `/private-capture/`), `deploy/build_static.sh`, three Hosting folders. Also: the
    `recaptcha-v3` branch of `activateAppCheck`, which threw "not set up in this build yet" (the guard test that forbade `new ReCaptchaV3Provider` in that file now checks the branch).
    - _Requirements: 2.1, 2.2_
  - [x] 6.2 `firebase.json` (three sites `contentbu`, `agentbu`, `supportbu`) and `.firebaserc`; header rules use the real file names (`sw.js`, `manifest.json`). Tests **D5** and **D6**
    (`deploy/check_static.py`).
    - _Requirements: 2.3, 2.4, 2.5, 2.6, 2.8_
  - [ ] 6.3 **[OWNER]** Firebase console of contentbu-73210: register the web app, create the reCAPTCHA v3 site key and register it in App Check, and fill `firebase-config.local.json` with the
    production web config and `"appCheck": {"provider": "recaptcha-v3", "siteKey": "..."}`. Tell Kiro "local file ready". With the debug provider `build_static.sh` fails on purpose (it did, with the owner's current file).
    - _Requirements: 2.7_
  - [x] 6.4 Web and private-capture suites and both builds pass; `check_static.py` ran on the real output and flagged the debug provider in the owner's current local file (the expected result until 6.3).
    - _Requirements: 2.7, 2.8_

- [ ] 7. Google Cloud setup (each command shown to the owner before it runs; every command with `--project contentbu-73210`)
  - [ ] 7.1 **[OWNER]** `gcloud auth login` and `firebase login` (O8), then link the existing billing account to contentbu-73210 (upgrades Firebase to Blaze). In Google AI Studio import the project, read the Gemini API tier and any
    prepayment, and set a spend cap (O2b). Tell Kiro "billing linked" and what AI Studio showed.
    - _Requirements: 8.2, 10.1_
  - [ ] 7.2 Enable the APIs (`run`, `artifactregistry`, `cloudbuild`, `secretmanager`). Create the Artifact Registry repository `contentbu` in `us-west1` with a cleanup policy that keeps the last 3 images.
    Create the Hosting sites `contentbu`, `agentbu` and `supportbu` (`firebase hosting:sites:create ... --project contentbu-73210`); report any id that is taken.
    - _Requirements: 1.1, 8.3_
  - [ ] 7.3 Create the runtime service account `contentbu-run` and the deployer role bindings; grant `secretAccessor` per secret. Print the resulting policy for review.
    - _Requirements: 1.6, 3.3_
  - [x] 7.4 **[OWNER]** Create the secrets `contentbu-nebius-api-key` and `contentbu-database-url` and their first versions (Kiro supplies the commands; the owner types the values at a prompt, from stdin). Tell Kiro "secrets exist".
    - _Requirements: 3.1, 10.3_
  - [x] 7.5 Add the log exclusion for `run.googleapis.com/requests` with `/mcp/` in the URL. Prove it after the first deploy (task 9). **[OWNER]** runs the sink command if the logged-in account lacks permission.
    - _Requirements: 6.7_
  - [ ] 7.6 **[OWNER]** Create the budget alert ($10 a month, 50%, 90%, 100%, filtered to contentbu-73210) and set the spending limit in the Nebius console. Tell Kiro "created".
    - _Requirements: 8.2, 8.3, 10.1_

- [ ] 8. Release script and runbook
  - [x] 8.1 `deploy/release.sh` (one function per step: preflight, build, migrate, deploy, verify, promote, hosting, smoke) and `deploy/smoke_check.py` (Requirement 9.1, no Nebius, no writes). Unit-test the code parts.
    - _Requirements: 5.1, 5.2, 5.3, 5.6, 5.7, 9.1, 9.2, 9.4_
  - [x] 8.2 Finish `deploy/README.md`: first-time setup in the order of the owner-step table, the Release, rollback, secret rotation, seed and token commands, "what must not be deleted before 29 Jan 2027", "stop everything", cost per service.
    (The database, image, hosting, seed and min-instances sections exist already.)
    - _Requirements: 5.5, 7.2, 7.7, 7.8, 8.4, 9.5, 10.2_
  - [x] 8.3 Add the backward-compatibility note (Requirement 5.5) to the Alembic migration template (`script.py.mako`).
    - _Requirements: 5.5_
  - [ ] 8.4 Checkpoint: backend and web suites green. **Show the owner the release plan and the cost table; wait for approval before the first Release.**

- [ ] 9. First Release and checks
  - [x] 9.1 Run the Release up to `verify` (build, migrate on the Production_Database, deploy with `--no-traffic`). Stop on any failure and report. Do not promote yet.
    - _Requirements: 5.1, 5.2, 5.3_
  - [x] 9.2 **[OWNER]** Seed production from the owner's machine (commands in the runbook): Master of the Fixes from the private folder, ContaBu and Demo Home Repairs from the repository.
    Tell Kiro the demo business ids (not tokens). Then Kiro sets `PUBLIC_DEMO_BUSINESS_IDS` and `MCP_ALLOWED_HOSTS` (the `run.app` host) and updates `deploy/service.env.yaml`.
    - _Requirements: 7.2, 7.5, 7.7, 10.1_
  - [x] 9.3 **[OWNER]** Issue one token per real business with `python -m agentbu.token issue`. Store them. Tell Kiro "tokens issued".
    - _Requirements: 7.8, 10.1_
  - [ ] 9.4 Promote the revision, build and deploy Hosting (three sites), run the smoke check against `https://contentbu.web.app`, prove a real `/mcp/<secret>` call through Hosting is accepted
    (the Host header check), and run the log-exclusion proof of task 7.5.
    - _Requirements: 2.1 to 2.6, 5.2, 6.7, 9.1_
  - [x] 9.5 Measure a real generation in each industry through Hosting (a Demo_Business and a throwaway token the owner issues and deletes). If it is over 45 s, stop and propose the fallback in the design; do not build it unasked.
    - _Requirements: 9.3_
  - [ ] 9.6 **[OWNER]** The manual check of Requirement 9.3 with a real token: capture a note, generate a post in each industry, read the Nebius call log. Report the result.
    - _Requirements: 9.3, 10.1_

- [ ] 10. Final checks and write-up
  - [x] 10.1 Run the full backend suite and the web suites. Check that `git status` shows no secret, `.env` or `*.local.json` to commit, and run `deploy/scan_secrets.py` on the repository.
    - _Requirements: 3.4, 3.5_
  - [x] 10.2 Add a section to `docs/kiro-log.md` (no secret, no real business data): what was deployed, the revision and image tag, the measured costs, and the owner steps done. Update the main README with the public URL.
  - [x] 10.3 Stop for the owner's review. Report anything that differs from this spec.

- [-] 11. ~~Custom domain~~ Dropped (owner decision 7).

## Notes

- Tasks 2 to 6 ran without any Google Cloud access.
- If time runs short, the order to cut from the end: 9.5's fallback, then the private-capture page (the PWA alone still demos the core loop). The Service, the database, the secrets and the migration step are never cut.
- The full list of owner steps is in `design.md`, section 10.
