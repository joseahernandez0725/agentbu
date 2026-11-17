> **Note (16 Nov 2026):** paths in this spec were updated to the new layout by `.kiro/specs/restructure/`.

# Requirements Document

## Introduction

The **deployment** spec puts ContentBu online in the Google Cloud project **contentbu-73210** (the owner's Firebase project) and
keeps it online and free or nearly free until **29 January 2027**. Nothing here changes what the product does. It adds the files, scripts
and runbook that run the existing backend and web apps in production.

- The backend runs as a container on **Cloud Run**.
- The PWA and the private-capture page are served by **Firebase Hosting**. Hosting forwards `/api/**` (and `/mcp/**`) to Cloud Run.
- The database is **PostgreSQL reached only through `DATABASE_URL`**. The owner chooses the provider (Cloud SQL, or a free hosted
  PostgreSQL such as Neon). The design works with either and lists what changes.
- Secrets live in **Secret Manager**. Migrations run as a separate step before a new revision gets traffic.

Facts checked against official documentation and the current code on 15 Nov 2026 are in `design.md` ("Facts checked"). Points that need the
owner's decision are in **Questions** at the end of this file. Where a question is open, the requirements say which assumption they use.

## Decisions of 17 Nov 2026 (the owner's answers; they override the text below where they differ)

| # | Decision | Effect on this spec |
|---|---|---|
| 1 | Database: **Neon free plan**, project `agentbu`, AWS US West 2 (Oregon), branch `production`. Direct (not pooled) connection, `ssl=require`. | Option B of the design is the plan. Cloud SQL stays documented as the alternative. |
| 2 | Photos are stored resized (2048 px long edge). | Confirmed by reading the code (task 3): `sanitize_photo` runs before `DbPhotoStore.put`. `PHOTO_MAX_BYTES` stays as it is. |
| 3 | ContaBu's profile stays in the repository. The Master of the Fixes file in the repository keeps its `TODO(owner)` markers. The real one is a local file outside git, seeded with `AGENTBU_INDUSTRIES_DIR`. | Requirement 7.4 is replaced: no profile is removed from git. Requirement 7.3: the repository's public demos are ContaBu and a new fictional `demo-home-repairs`. Task 5.3 and 5.5 have nothing to move. |
| 4 | Region `us-west1`. | As assumed. |
| 5 | The Cloud Run service is public. | As assumed (Requirement 1.8). |
| 6 | App Check: the owner registers the reCAPTCHA key in the console. | An [OWNER] step. The code also needed its reCAPTCHA provider branch (it threw "not set up in this build yet"); added in task 6. |
| 7 | No custom domain. Firebase Hosting multisite with site ids `agentbu`, `contentbu`, `supportbu` (`.web.app`), if free. The project keeps its id `contentbu-73210`. | One site becomes three. Task 11 (custom domain) is dropped. The public address of the app is `https://contentbu.web.app`. |
| 8 | The real Master of the Fixes profile is filled. | Nothing for Kiro to do; the owner seeds it. |
| 9 | **Blaze** plan on the owner's existing billing account, **$10 per month** budget alert set by the owner. | Requirement 8.2 amount is $10. |
| 10 | Cloud Run: min instances 0, max 2, startup CPU boost, small image. During judging the owner sets min instances to 1 by hand. | Runbook gives the command and its undo (`deploy/README.md`). |

Decisions of the second round (17 Nov 2026, after tasks 1 to 6 were approved):

| # | Decision | Effect |
|---|---|---|
| 11 | App Check uses **reCAPTCHA Enterprise** (Fraud Defense, score-based key for agentbu, contentbu and supportbu `.web.app` and the default domains), because Google marks Classic v3 deprecated. Config value `recaptcha-enterprise`, provider `ReCaptchaEnterpriseProvider`. | Requirement 2.7 reads this way. The production build reads `firebase-config.production.json`; the local file stays on debug for localhost. |
| 12 | Blaze is on. Gemini has a $2 spend cap (pauses the service). The $10 budget is alerts-only and scoped to `contentbu-73210`. | Requirements 8.2 and 8.3 are done. |
| 13 | **Daily Nebius cost cap inside the app.** Setting `NEBIUS_DAILY_COST_CAP_USD` (default 1). When today's logged cost (UTC day, all businesses) reaches it, every Nebius call is refused with 503 `daily_limit_reached` and a plain message, before Nebius is called. New requirement 8.6. | Tested (property D9, route tests, web strings in English and Spanish). |
| 14 | The owner creates a new production Nebius key `agentbu-production` at the secrets step. | Task 7.4. |
| 15 | Runbook commands use `.venv/bin/python` and `.venv/bin/alembic`, never bare ones. | `deploy/README.md`. |

Consequences found while doing tasks 1 to 6 (details in `design.md`):

- **The seed refuses a `TODO(owner)` profile already, always** (`read_seed_file`). Requirement 7.6's `--production` flag would change nothing, so it is **not added**. D7 tests the existing refusal through the command's exit code.
- **Hosting forwards `Host: <service>.run.app`** to Cloud Run (the public name is only in `X-Forwarded-Host`). The MCP SDK checks `Host`, so `MCP_ALLOWED_HOSTS` holds the service's `run.app` host name, not the web.app name (Requirement 6.2 is read that way).
- **Memory is 1 GiB**, not 512 MiB: the largest accepted photo peaks at about 479 MiB (Requirement 1.5).
- **Linking billing changes the Gemini Developer API used by Firebase AI Logic from the free tier to the paid tier**, for the whole project (cost and data terms). See `design.md`, "Billing and the Gemini Developer API".
- The `seed` and `token` commands need `NEBIUS_API_KEY` set (any dummy value) because the base's settings class requires it.

## Out of Scope

- Any change to capture, memory, ideas, generation, rule checks, cards or publishing behavior.
- CI/CD pipelines (GitHub Actions, Cloud Build triggers). Deploys are run by the owner (or by Kiro on the owner's machine) with the scripts
  this spec adds.
- Multiple environments. There is one production environment; local development stays as it is.
- Custom domains under `*.contabu.com` and Cloudflare DNS. The default `contentbu-73210.web.app` domain is the first target. The custom
  domain is a later, optional step (task 11) and is not needed to submit.
- Owner accounts or login. Tokens stay as they are (`python -m agentbu.token`).
- Rewriting git history of the public repository (see Question 3; the owner decides).
- Autoscaling beyond a small fixed ceiling, load testing, multi-region, backups beyond what the chosen database provider gives.

### Requirement 8.6 (added 17 Nov 2026): daily cost cap

THE backend SHALL refuse every call to Nebius once the estimated cost logged today (UTC day, all businesses) has reached `NEBIUS_DAILY_COST_CAP_USD` (default 1 USD): the route answers 503 with code `daily_limit_reached` and a plain message, the owner's content is not echoed, nothing is sent to Nebius, and nothing is stored. The MCP connector answers the same sentence. The PWA shows it in English and Spanish.

## Glossary

> Paths updated by the `restructure` spec (this spec is not built yet): the base is `agentbu/`, ContentBu is `apps/contentbu/`,
> and each industry has two halves (`agentbu/industries/<industry>/` and `apps/contentbu/industries/<industry>/`).

- **Backend_Image**: The container image built from `agentbu/backend` and `apps/contentbu/backend`, plus both halves of the industries (`industry.py`, `pack.py`, prompts), with no secrets and no real business data.
- **Service**: The Cloud Run service `contentbu-api` that serves the backend.
- **Migration_Job**: A Cloud Run job that runs `alembic upgrade head` with the same image and the same secrets as the Service.
- **Hosting_Site**: The Firebase Hosting site of contentbu-73210 that serves the static files and the rewrites.
- **Production_Database**: The PostgreSQL database named by the production `DATABASE_URL`.
- **Real_Business_Files**: The `profile.json` files of the two real businesses (ContaBu, Master of the Fixes) kept by the owner outside the repository.
- **Demo_Business**: A business with fictional data, shipped in the repository, listed publicly through `PUBLIC_DEMO_BUSINESS_IDS`.
- **Owner_Step**: A step only the owner can do (billing, console clicks, creating or rotating a secret, issuing tokens). Marked **[OWNER]**.
- **Release**: One deploy: build the image, run the Migration_Job, deploy a revision, deploy the Hosting_Site.

## Requirements

### Requirement 1: Backend container on Cloud Run

**User Story:** As the owner, I want the backend to run as a container on Cloud Run, so that it costs nothing while nobody uses it.

#### Acceptance Criteria

1. THE Backend_Image SHALL be built from `deploy/backend.Dockerfile` (context: the repository root) for Python 3.14, install the two packages (`agentbu` and `contentbu`)
   from their `pyproject.toml` files without the `dev` extra, and run as a non-root user.
2. THE Backend_Image SHALL start the app with `uvicorn agentbu.api.app:create_default_app --factory --no-access-log`, listening on the
   `PORT` environment variable that Cloud Run sets.
3. THE Backend_Image SHALL contain the `agentbu/industries/<industry>/` and `apps/contentbu/industries/<industry>/` files the app loads, and SHALL NOT contain any `.env` file, any `*.local.json`
   file, any Real_Business_Files, `.git`, `.kiro`, `.local`, tests or `node_modules`. A `.dockerignore` enforces this.
4. THE Service SHALL run with minimum instances 0 and a maximum of 2 instances, so cost stays bounded and the Service scales to zero.
5. THE Service SHALL use request-based billing, concurrency of at least 20, 512 MiB of memory or more as measured in task 4, and a request timeout of 300 seconds.
6. THE Service SHALL run as its own service account with only the roles it needs (Requirement 3 and, with Cloud SQL, `roles/cloudsql.client`), not the default Compute service account.
7. WHEN the Service starts with a missing or invalid required setting, THE Service SHALL exit with an error that names the setting and never prints its value (the existing `hide_input_in_errors`).
8. THE Service SHALL be reachable only through HTTPS (Cloud Run default) and SHALL allow public (unauthenticated) invocation, because the app authenticates its own requests with tokens and its read endpoints are open for the public demo. **[OWNER]** confirms this in Question 5.

### Requirement 2: Static apps on Firebase Hosting

**User Story:** As an owner on a phone, I want one address for the app, so that the PWA and the API share an origin.

#### Acceptance Criteria

1. THE Hosting_Site SHALL serve the PWA built from `apps/contentbu/web` (`npm run build`, output `dist/`) at `/`, with a single-page fallback to `/index.html` for any path that is not a file and not under `/api/`, `/mcp/` or `/private-capture/`.
2. THE Hosting_Site SHALL serve the private-capture page built from `apps/contentbu/private-capture` at `/private-capture/`.
3. THE Hosting_Site SHALL rewrite `/api/**` to the Service in the same region, so the PWA calls the API on its own origin and needs no CORS.
4. THE Hosting_Site SHALL rewrite `/mcp/**` to the Service, so the MCP connector uses the same public host.
5. THE Hosting_Site SHALL send `Cache-Control: no-cache` for `/index.html`, the service worker file and the web manifest, and a long immutable cache for the hashed files under `/assets/`.
6. THE Hosting_Site SHALL NOT serve the files `firebase-config.local.json`, `firebase-config.example.json`, source maps or any `.env` file.
7. THE private-capture page build SHALL use the Firebase web app configuration of contentbu-73210 and an App Check provider that is not `debug`. **[OWNER]** creates the Firebase web app and the App Check key (Question 6).
8. WHEN the PWA or the page is rebuilt, THE release script SHALL fail if the build output contains the string `"provider": "debug"` or `"provider":"debug"`.

### Requirement 3: Secrets in Secret Manager

**User Story:** As the owner, I want the keys outside the image and the repository, so that the public repository leaks nothing.

#### Acceptance Criteria

1. THE Nebius API key SHALL be stored in a Secret Manager secret `contentbu-nebius-api-key`, and the production database URL in `contentbu-database-url`. **[OWNER]** creates both secrets and every new version.
2. THE Service and the Migration_Job SHALL receive those two secrets as environment variables (`NEBIUS_API_KEY`, `DATABASE_URL`) through Cloud Run secret references, pinned to a version number, never to `latest`.
3. THE Service's service account SHALL have `roles/secretmanager.secretAccessor` on those two secrets only, not on the project.
4. THE repository, the Backend_Image, the build logs and `docs/kiro-log.md` SHALL contain no secret value. A release step SHALL scan the image context and the repository with a pattern check for `cbt_` tokens, `postgresql` URLs with a password, and long key-like strings, and fail the release on a match.
5. THE production environment SHALL NOT have a `.env` file. THE Backend_Image SHALL NOT copy one, and WHEN a `.env` file is present in the build context, THE release script SHALL fail.
6. IF the owner rotates a secret, THEN a new revision that references the new version SHALL be deployed, and the old version SHALL be disabled after the new revision serves traffic.

### Requirement 4: Database through DATABASE_URL only

**User Story:** As the owner, I want to choose and change the database provider without touching code.

#### Acceptance Criteria

1. THE backend SHALL need nothing about the database provider except `DATABASE_URL`, an SQLAlchemy async URL with the `postgresql+asyncpg://` scheme. Moving to another provider SHALL change only the secret's value and, for Cloud SQL, the Cloud Run connection setting.
2. THE design SHALL give the exact `DATABASE_URL` form, extra Cloud Run settings, connection limits and known pitfalls for each of the two options (Cloud SQL, and a free hosted PostgreSQL), and a table of what changes between them.
3. THE Production_Database SHALL be PostgreSQL 16 or newer (the repository targets 18; tasks 3 and 5 confirm the migrations run on the provider's version and record it).
4. THE Production_Database SHALL be a separate database from the one used by tests. THE `TEST_DATABASE_URL` SHALL NOT be set in production, and no test SHALL be run against the Production_Database.
5. Photo bytes SHALL stay in the database (`PHOTO_STORE=db`), because Cloud Run has no persistent disk. THE design SHALL state the storage this needs and the owner's size limit for the chosen provider (Question 2).

### Requirement 5: Migrations before traffic

**User Story:** As the owner, I want the schema to change before the code that needs it serves a request.

#### Acceptance Criteria

1. THE Release SHALL run `alembic upgrade head` as the Migration_Job, wait for it to finish and check its exit code, **before** the new Service revision receives traffic.
2. THE new revision SHALL be deployed with `--no-traffic` and a tag, SHALL pass a health check on its tagged URL, and only then SHALL receive 100% of traffic.
3. IF the Migration_Job fails, THEN THE Release SHALL stop, the Service SHALL keep serving the previous revision, and the script SHALL print the job's execution name and the command to read its logs.
4. THE Service SHALL NOT run migrations at startup.
5. Migrations SHALL stay compatible with the previous revision for one release (add columns and tables first, remove later), so a rollback of the Service to the previous revision works after a migration. Each new migration SHALL say in its docstring whether it is backward compatible.
6. THE Migration_Job SHALL use the same image tag as the new revision, so schema and code come from one commit.
7. THE Release SHALL record the image tag and the migration head in its output, so a rollback target is known.

### Requirement 6: Settings and protections that carry over

**User Story:** As the owner, I want the settings and protections I already have to work the same in production.

#### Acceptance Criteria

1. THE Service SHALL read `CORS_ALLOWED_ORIGINS`, `PUBLIC_DEMO_BUSINESS_IDS`, `MCP_ALLOWED_HOSTS`, `RATE_LIMIT_CAPTURES_PER_HOUR`, `RATE_LIMIT_GENERATIONS_PER_HOUR`, `CAPTURE_MAX_CONTENT_CHARS`, `CAPTURE_MAX_SOURCES`, `PHOTO_STORE`, `PHOTO_MAX_BYTES`, `PHOTO_MAX_PIXELS`, `PHOTO_NOTE_MAX_CHARS` and the `NEBIUS_*` model settings from plain Cloud Run environment variables (not secrets), set from one file in the repository, `deploy/service.env.yaml`, that holds no secret.
2. `MCP_ALLOWED_HOSTS` SHALL be the Hosting_Site's public host name (and the custom domain once it exists), never `*`. A release check SHALL fail when the production value is `*` or empty.
3. `CORS_ALLOWED_ORIGINS` SHALL list only the browser extension origin (`chrome-extension://<id>`) and any second origin that calls the API cross-origin. It SHALL NOT list the Hosting_Site's own origin (same origin needs no CORS) and SHALL NOT contain `*`.
4. `PUBLIC_DEMO_BUSINESS_IDS` SHALL list only the Demo_Business ids. A release check SHALL fail when a listed id belongs to a Real_Business.
5. THE rate limits SHALL keep working across instances. They are stored in the database (the `models.py` table for the sliding hour), so two instances share one count.
6. THE access-log redaction SHALL stay on: `create_default_app` calls `configure_logging()`, and the Backend_Image starts uvicorn with `--no-access-log`. A test SHALL start the production entry point and check that a request to `/mcp/<secret>` and a request with a `cbt_` token write no secret to the log output.
7. Cloud Run writes its **own** request log entry for each request, and that entry holds the full URL, including the secret segment of `/mcp/<secret>`. THE deployment SHALL exclude the request log of the Service (`run.googleapis.com/requests`) for paths that start with `/mcp/` from the `_Default` log sink, or from all storage, and SHALL verify with a real request that the secret does not appear in Cloud Logging. **[OWNER]** runs the sink change if the deploying account lacks the permission.
8. THE Service SHALL log in plain text lines to stdout and stderr only, and SHALL NOT log capture content, URLs, titles, tokens or photo bytes (the existing rule).

### Requirement 7: Seed data

**User Story:** As the owner, I want my real businesses in production without their data entering the public repository, and a public demo that exposes only invented data.

#### Acceptance Criteria

1. THE Real_Business_Files SHALL live in a folder the owner keeps outside the repository, with the same layout as `apps/` (`<industry>/businesses/<business>/profile.json`).
2. THE owner SHALL seed them from the owner's own machine with `AGENTBU_INDUSTRIES_DIR=<that folder>` and `DATABASE_URL` set for the Production_Database, using the existing `python -m agentbu.seed`. THE Backend_Image and the Migration_Job SHALL NOT contain or read them. **[OWNER]**
3. THE repository SHALL contain a Demo_Business for each industry, with fictional data only, in `agentbu/industries/<industry>/businesses/<demo>/profile.json`, and no real name, phone, e-mail, license number or address.
4. THE repository SHALL NOT keep the two real `profile.json` files after this spec's task 8. The existing tests that read them SHALL read the Demo_Business or fixtures instead (the design lists the tests).
5. THE seed command SHALL stay idempotent: running it twice against the Production_Database makes no new rows (the existing behavior, verified again on the real provider).
6. THE seed command SHALL refuse a profile that still contains a `TODO(owner)` marker when run with `--production` (a new flag), so a half-filled profile cannot reach production. The existing marker finder is reused.
7. THE Demo_Business ids SHALL be read from the Production_Database after seeding and set in `PUBLIC_DEMO_BUSINESS_IDS` by a service update, because ids are generated on first insert. THE runbook SHALL give the command.
8. THE tokens for the real businesses SHALL be issued by the owner with `python -m agentbu.token issue` against the Production_Database, shown once, and stored by the owner. They SHALL NOT be written to any file in the repository. **[OWNER]**
9. THE Demo_Business MAY have a read-only public view (open `GET` endpoints) and SHALL NOT have a token published anywhere. A visitor who wants to try writing gets no token from this spec.

### Requirement 8: Cost and budget alert

**User Story:** As the owner, I want to know what this costs through 29 January 2027 and be told before it costs more.

#### Acceptance Criteria

1. THE design SHALL list every billed or free-tier service with its expected monthly cost for one owner and a few demo visitors, the assumptions behind it, and the total until 29 January 2027 for each database option.
2. THE owner SHALL create a **budget alert** on the billing account (or filtered to contentbu-73210) with thresholds at 50%, 90% and 100% of the budget, e-mailing the owner. The amount follows the chosen database option (design table). **[OWNER]**
3. THE design SHALL say plainly that a budget alert **notifies and does not stop spending**, and SHALL list the controls that do limit it: `--max-instances 2`, the rate limits, Artifact Registry cleanup, and the Nebius account's own spending limit, which the owner sets in the Nebius console. **[OWNER]**
4. THE runbook SHALL include one command that shows the current month's cost per service (the billing export is not required; the console Reports page is enough), and a "stop everything" procedure that sets the Service's max instances to 0 and keeps the data.
5. THE cost figures SHALL be marked as an estimate with the date they were checked and the page they come from, because prices change.

### Requirement 9: Verification after a Release

**User Story:** As the owner, I want a short check that the deployed app works before I show it.

#### Acceptance Criteria

1. THE Release SHALL end with a smoke check against the Hosting_Site's public URL: `GET /` returns the PWA, `GET /api/demo-businesses` returns the Demo_Business, `GET /api/businesses/<demo id>/ideas` returns 200, a request without a token to a write endpoint returns 401, and `GET /private-capture/` returns the page.
2. THE smoke check SHALL NOT call Nebius and SHALL NOT write to the Production_Database.
3. THE runbook SHALL list a manual check the owner does once after the first Release: sign in with a real token, capture a note, generate a post in each industry, and read the Nebius call log, so a real call with the production secret is confirmed. **[OWNER]**
4. THE Release SHALL print the previous revision name and the command that routes traffic back to it.
5. THE demo SHALL stay online until 29 January 2027: THE runbook SHALL list what must not be deleted or paused before that date (the Service, the database, the Hosting_Site, the two secrets, the billing account).

### Requirement 10: Owner-only steps are marked

**User Story:** As the owner, I want to see at a glance which steps need me.

#### Acceptance Criteria

1. EVERY step of `tasks.md` and of the runbook that needs billing, a console click, a secret value or a login to an account SHALL carry the mark **[OWNER]**, and every other step SHALL be doable by Kiro with the owner's `gcloud` and `firebase` logins.
2. THE runbook SHALL end with a table of all Owner_Steps in the order they are needed, each with the exact thing the owner does and what Kiro needs back (for example "tell me when the secret exists", never "paste the key here").
3. NO step SHALL ask the owner to paste a secret into the chat, a file in the repository or a command that is saved in shell history. Secret values are entered with `gcloud secrets versions add --data-file=-` from a prompt or from the provider's console.

## Questions

> **All eight were answered on 17 Nov 2026.** The answers are in "Decisions of 17 Nov 2026" near the top. The questions are kept as history.

1. **Database provider (decision for the owner).** Assumed: the design supports both; the cost table gives both; the first Release uses the one the owner picks in task 1. Cloud SQL costs about $10 to $13 a month and has no storage ceiling that matters. A free hosted PostgreSQL (Neon free plan) costs $0 but has a storage cap (Question 2) and wakes from sleep in a few hundred milliseconds.
2. **Photo storage.** Photos live in the database and the app accepts up to 10 MiB each. Does the owner expect more than about 100 photos by January? On a 1 GB free database that is the limit. Assumed: construction photos are resized before storage (to be confirmed in task 3, which reads the photo code); if not, choose Cloud SQL or lower `PHOTO_MAX_BYTES`.
3. **The real profiles are already in the public repository's history.** `agentbu/industries/construction/businesses/master-of-the-fixes/profile.json` and `agentbu/industries/professional-services/businesses/contabu/profile.json` are tracked today. Moving them out stops new commits from carrying them; it does not remove the old ones. Assumed: the owner reviews what they contain (the construction one still has `TODO(owner)` placeholders) and decides if a history rewrite is worth it. This spec does not rewrite history.
4. **Region.** Assumed `us-west1` (Oregon) for Cloud Run, the Migration_Job and Cloud SQL, near the Bay Area owner of Master of the Fixes. A free hosted database should be in Oregon too (`aws-us-west-2` on Neon).
5. **Public Service.** Hosting reaches Cloud Run through a public URL, so the Service allows unauthenticated invocation. Anyone who finds the `*.run.app` URL can call the API directly, bypassing Hosting. Assumed this is acceptable because the app has its own token check, rate limits and open reads only for the demo. A stricter setup (ingress limited to a load balancer) adds a fixed monthly cost and is not used.
6. **App Check and Firebase web app.** The private-capture page needs a Firebase web app in contentbu-73210 and an App Check provider key (reCAPTCHA Enterprise or v3). The local file uses `debug`, which must never ship. Assumed: the owner creates the web app and the key in the console (task 2) and the build reads the config from a local file outside the repository.
7. **Custom domain.** Assumed not needed to submit. If wanted, the owner adds a DNS record in Cloudflare (task 11).
8. **Real profile content.** Whether the TODO fields of Master of the Fixes are filled before the first production seed. Assumed yes: the `--production` seed refuses markers (Requirement 7.6).
