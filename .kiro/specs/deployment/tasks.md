> **Note (16 Nov 2026):** paths in this spec were updated to the new layout by `.kiro/specs/restructure/`.

# Implementation Plan: deployment

## Overview

Decisions first (task 1), then everything that can be built and tested without touching Google Cloud (tasks 2 to 5), then the cloud setup
(tasks 6 to 8), the first Release (task 9), and the final checks and write-up (task 10). Task 11 is optional. **The plan stops after task 10
for the owner's review.** No code is written until the owner approves the three spec files.

Steps marked **[OWNER]** need the owner (billing, console clicks, secret values, personal logins). Kiro does the rest with the owner's
`gcloud` and `firebase` sessions. Tasks marked `*` are optional.

Working rules for every task:

- **Never read `.env` or any `*.local.json`.** Settings come from the environment. The owner's private profile folder is never read by Kiro.
- **Never print, log, commit or ask for a secret.** The owner enters secret values at a prompt or in the console (Requirement 10.3).
- **Ports.** 8001, 5174, 5175 and 5191 belong to the owner. Local container checks use **8301**; stop only a process this work started, by its id.
- **Fictional data only** in tests and in the Demo_Business. No real business is touched until task 9.
- **Nothing is deployed, created in Google Cloud or changed in billing until the task says so**, and each cloud command that creates or changes a
  resource is shown to the owner first (the project and billing are shared, and some actions cost money).
- Do not run tests or any command against the Production_Database. `TEST_DATABASE_URL` stays the local test database.
- No new runtime dependency in the backend or the web apps.

## Tasks

- [ ] 1. Decisions and price check
  - [ ] 1.1 **[OWNER]** Answer the Questions in `requirements.md`: database option (A or B), expected photo volume, what to do about the real
    profiles in git history, region, and whether the custom domain is wanted.
    - Kiro needs back: "Option A" or "Option B", and the other four answers in one line each.
    - _Requirements: 4.2, 4.5, 8.1_
  - [ ] 1.2 Re-check each price in the design's cost table (Cloud SQL smallest instance and disk, Artifact Registry, Cloud Build free minutes,
    Secret Manager, Cloud Logging free ingestion, Hosting transfer quota, Cloud Run free tier) against its official pricing page, update the table with
    the date and the page, and fix the budget amount. Show the owner the result.
    - _Requirements: 8.1, 8.5_
  - [ ] 1.3 **[OWNER]** Log in on this machine: `gcloud auth login`, `gcloud config set project contentbu-73210`, `firebase login`.
    Kiro checks with read-only commands (`gcloud config list`, `firebase projects:list`).
    - _Requirements: 10.1_

- [ ] 2. Config check and secret scan (pure code, tested)
  - [ ] 2.1 Create `deploy/check_config.py` and `deploy/service.env.yaml` (non-secret values, with `<...>` placeholders for the extension id and the demo ids).
    The check applies Requirements 6.2 to 6.4 and exits non-zero with a message that names the setting and never the value.
    - _Requirements: 6.1, 6.2, 6.3, 6.4_
  - [ ] 2.2 Write property test **D1** (Hypothesis) for the config check, in `apps/contentbu/backend/tests/test_deploy_config.py`.
    - **Property D1: production settings are rejected exactly when they break the host, CORS or demo-id rules**
    - _Requirements: 6.2, 6.3, 6.4_
  - [ ] 2.3 Create `deploy/scan_secrets.py` (patterns: `cbt_` tokens, database URLs with a password, long key-like strings; ignores `.env.example`)
    and its example test **D3**.
    - _Requirements: 3.4, 3.5_
  - [ ] 2.4 Extend the existing log-redaction tests with property test **D2**: through the production entry point `create_default_app`, a request to
    `/mcp/<random segment>` and a request carrying a `cbt_` token write no secret to the log handlers' output.
    - **Property D2: no secret reaches the app's logs**
    - _Requirements: 6.6, 6.8_

- [ ] 3. Database provider checks (no production data)
  - [ ] 3.1 Write `deploy/README.md` section "Database": the exact `DATABASE_URL` form, extra flags and pitfalls of the chosen option (design table), and the
    "switch provider" procedure with `pg_dump` and `pg_restore`.
    - _Requirements: 4.1, 4.2_
  - [ ] 3.2 **[OWNER]** Create the database (Cloud SQL instance and database in `us-west1`, or the free hosted project in Oregon) and a user. Give Kiro the
    host and database name only.
    - _Requirements: 4.3, 10.1_
  - [ ] 3.3 Confirm on a **throwaway database of the chosen provider** (created by the owner in 3.2 with a second name, `contentbu_check`, deleted afterwards) that
    `alembic upgrade head` runs on the provider's PostgreSQL version, that an asyncpg connection with the chosen URL form works (SSL form, pooled vs direct),
    and record the version. Read the photo code (`contentbu/media/`, `PHOTO_*` settings) and report whether photos are resized before storage; propose
    `PHOTO_MAX_BYTES` for a 1 GB cap if they are not.
    - The password stays in the owner's shell environment for these commands; Kiro never sees it.
    - _Requirements: 4.3, 4.5_

- [ ] 4. Backend image
  - [ ] 4.1 Create `.dockerignore` (repository root) and `deploy/backend.Dockerfile` as designed. Add example test **D4** that parses both.
    - _Requirements: 1.1, 1.2, 1.3, 3.5_
  - [ ] 4.2 Build the image locally (`docker build`, if Docker is available; otherwise skip to Cloud Build in task 9 and say so). Run it on port 8301 against the **local test
    database** with fake secrets, and check: both style packs load, `GET /api/demo-businesses` answers, the container runs as a non-root user, the image has no `.env`,
    `.git`, `.kiro`, `.local`, tests or `*.local.json` (`docker run ... find`).
    - _Requirements: 1.1, 1.2, 1.3, 1.6, 1.7_
  - [ ] 4.3 Measure peak memory of the container while storing and reading the largest allowed photo and rendering a card; set the memory size accordingly (512 MiB or 1 GiB).
    - _Requirements: 1.5_
  - [ ] 4.4 Add `deploy/cloudbuild.yaml` (build, push to Artifact Registry, tag by git short sha).
    - _Requirements: 1.1_
  - [ ] 4.5 Checkpoint: run the full backend suite. Ask the owner if questions arise.

- [ ] 5. Seed changes and the Demo_Business
  - [ ] 5.1 Add the `--production` flag to `agentbu.seed`: refuses a profile with a `TODO(owner)` marker, naming the file. Example test **D7**.
    - _Requirements: 7.5, 7.6_
  - [ ] 5.2 Create one fictional Demo_Business per industry (`agentbu/industries/professional-services/businesses/demo-bookkeeping/profile.json`,
    `agentbu/industries/construction/businesses/demo-home-repairs/profile.json`) with invented names, an invented phone and an obviously fictional license number. Both pass the profile validation.
    - _Requirements: 7.3_
  - [ ] 5.3 Search every test and script that reads the real profiles (`grep -rn "contabu\|master-of-the-fixes" agentbu apps docs`), list them for the owner, then move them
    to the Demo_Business or inline fixtures. The property tests keep the same strength. Run the full backend suite.
    - _Requirements: 7.4_
  - [ ] 5.4 **[OWNER]** Copy the two real `profile.json` files out of the repository to a private folder with the same layout (`<folder>/<industry>/businesses/<business>/profile.json`), and
    fill the `TODO(owner)` fields of Master of the Fixes. Tell Kiro "folder ready" (not its path or contents).
    - _Requirements: 7.1, 10.1_
  - [ ] 5.5 After the owner confirms 5.4, `git rm` the two real profile files. The owner commits (Kiro does not push). Note in the runbook that git history still holds the old files (Question 3).
    - _Requirements: 7.4_
  - [ ] 5.6 Checkpoint: backend suite green. Ask the owner if questions arise.

- [ ] 6. Static apps and Hosting config
  - [ ] 6.1 Add the production build config to `apps/contentbu/private-capture` (Vite multi-page input `page/index.html`, `base: "/private-capture/"`) and a `deploy/build_static.sh` that builds
    the PWA and the page into `deploy/public/` (git-ignored). Run the web and private-capture tests and typecheck.
    - _Requirements: 2.1, 2.2_
  - [ ] 6.2 Create `firebase.json` and `.firebaserc` (project `contentbu-73210`) as designed, after reading the real names of the service worker and manifest in `apps/contentbu/web/dist`. Add example tests **D5**
    and **D6** (rewrites, headers, no config files or source maps, no debug App Check provider in the output).
    - _Requirements: 2.3, 2.4, 2.5, 2.6, 2.8_
  - [ ] 6.3 **[OWNER]** In the Firebase console of contentbu-73210: register a web app, create the App Check key (reCAPTCHA provider), and fill the owner's local
    `firebase-config.local.json` with the production web config and provider. Tell Kiro "local file ready".
    - _Requirements: 2.7_
  - [ ] 6.4 Run the full web test suite and `npm run build` for both apps. Check the built output with the D6 check.
    - _Requirements: 2.7, 2.8_

- [ ] 7. Google Cloud setup (each command shown to the owner before it runs)
  - [ ] 7.1 **[OWNER]** Link a billing account to contentbu-73210. Tell Kiro "billing linked".
    - _Requirements: 8.2, 10.1_
  - [ ] 7.2 Enable the APIs (`run`, `artifactregistry`, `cloudbuild`, `secretmanager`, and `sqladmin` for option A). Create the Artifact Registry repository `contentbu` in `us-west1` with a cleanup policy that keeps the last 3 images.
    - _Requirements: 1.1, 8.3_
  - [ ] 7.3 Create the runtime service account `contentbu-run` and the deployer role bindings; grant `secretAccessor` per secret and, for option A, `cloudsql.client`. Print the resulting policy for review.
    - _Requirements: 1.6, 3.3_
  - [ ] 7.4 **[OWNER]** Create the secrets `contentbu-nebius-api-key` and `contentbu-database-url` and their first versions (Kiro supplies the commands; the owner types the values at a prompt or in the console). Tell Kiro "secrets exist".
    - _Requirements: 3.1, 10.3_
  - [ ] 7.5 Add the log exclusion for `run.googleapis.com/requests` with `/mcp/` in the URL. Prove it: after the first deploy (task 9) send a request to `/mcp/test-secret-segment` and show that a Cloud Logging query for that string returns nothing.
    **[OWNER]** runs the sink command if the logged-in account lacks permission.
    - _Requirements: 6.7_
  - [ ] 7.6 **[OWNER]** Create the budget alert (50%, 90%, 100%, amount from task 1.2), and set a spending limit in the Nebius console. Tell Kiro "created" with the amount.
    - _Requirements: 8.2, 8.3, 10.1_

- [ ] 8. Release script and runbook
  - [ ] 8.1 Write `deploy/release.sh` (one function per step as in the design: preflight, build, migrate, deploy, verify, promote, hosting, smoke) and `deploy/smoke_check.py` (Requirement 9.1, no Nebius, no writes).
    Unit-test the parts that are code (smoke check against a stub server; check that `release.sh` runs `check_config.py` and `scan_secrets.py` first, by reading it).
    - _Requirements: 5.1, 5.2, 5.3, 5.6, 5.7, 9.1, 9.2, 9.4_
  - [ ] 8.2 Write `deploy/README.md`: first-time setup in the order of the Owner_Steps table, the Release, rollback, secret rotation, seed and token commands, "what must not be deleted before 29 Jan 2027", "stop everything", cost per service.
    - _Requirements: 5.5, 7.2, 7.7, 7.8, 8.4, 9.5, 10.2_
  - [ ] 8.3 Add the backward-compatibility note (Requirement 5.5) to the Alembic migration template (`script.py.mako`).
    - _Requirements: 5.5_
  - [ ] 8.4 Checkpoint: backend and web suites green. **Show the owner the release plan and the cost table; wait for approval before the first Release.**

- [ ] 9. First Release and checks
  - [ ] 9.1 Run the Release up to `verify` (build, migrate on the Production_Database, deploy with `--no-traffic`). Stop on any failure and report. Do not promote yet.
    - _Requirements: 5.1, 5.2, 5.3_
  - [ ] 9.2 **[OWNER]** Seed production from the owner's machine: the real businesses with `AGENTBU_INDUSTRIES_DIR` set to the private folder and `--production`, and the two Demo_Businesses from the repository. Kiro gives the exact commands.
    Tell Kiro the demo business ids (not tokens). Then Kiro sets `PUBLIC_DEMO_BUSINESS_IDS` and updates `deploy/service.env.yaml`.
    - _Requirements: 7.2, 7.5, 7.7, 10.1_
  - [ ] 9.3 **[OWNER]** Issue one token per real business with `python -m agentbu.token issue`. Store them. Tell Kiro "tokens issued".
    - _Requirements: 7.8, 10.1_
  - [ ] 9.4 Promote the revision, build and deploy Hosting, run the smoke check against `https://contentbu-73210.web.app`, and run the log-exclusion proof of task 7.5.
    - _Requirements: 2.1 to 2.6, 5.2, 6.7, 9.1_
  - [ ] 9.5 Measure a real generation in each industry through Hosting (Demo_Business, a throwaway token the owner issues and deletes). Report the time. If it is over 45 s, stop and propose the fallback in the design; do not build it unasked.
    - _Requirements: 9.3_
  - [ ] 9.6 **[OWNER]** The manual check of Requirement 9.3 with a real token: capture a note, generate a post in each industry, read the Nebius call log. Report the result.
    - _Requirements: 9.3, 10.1_

- [ ] 10. Final checks and write-up
  - [ ] 10.1 Run the full backend suite and the web suites. Check that `git status` shows no secret, `.env` or `*.local.json` to commit, and run `deploy/scan_secrets.py` on the repository.
    - _Requirements: 3.4, 3.5_
  - [ ] 10.2 Add a section to `docs/kiro-log.md` (no secret, no real business data): what was deployed, the revision and image tag, the measured costs, and the Owner_Steps done. Update the main README with the public URL.
  - [ ] 10.3 Stop for the owner's review. Report anything that differs from this spec.

- [ ]* 11. Custom domain
  - [ ]* 11.1 **[OWNER]** Connect `contentbu.contabu.com` (or the chosen name) in Firebase Hosting and add the DNS records in Cloudflare (DNS only, not proxied until the certificate is issued).
    Then add the host to `MCP_ALLOWED_HOSTS`, redeploy a revision and rerun the smoke check.
    - _Requirements: 6.2_

## Notes

- Tasks 2, 4, 5 and 6 can run without any Google Cloud access. If Docker is not installed, 4.2 and 4.3 run on Cloud Build in task 9 and the owner is told.
- If time runs short, the order to cut from the end: 11, then 9.5's fallback, then 6.1's private-capture page (the PWA alone still demos the core loop). The Service, the database, the secrets and the migration step are never cut.
- Total owner time: about 13 small steps, all listed in the design's table (O1 to O12) and marked in this plan.
