> **Note (16 Nov 2026):** paths in this spec were updated to the new layout by `.kiro/specs/restructure/`.

# Design Document: deployment

## Overview

One public origin, `https://contentbu-73210.web.app`, served by Firebase Hosting. Hosting serves the static files itself and forwards
`/api/**` and `/mcp/**` to a Cloud Run service. The Cloud Run service runs the existing FastAPI app from a container image and talks to a
PostgreSQL database through `DATABASE_URL`. The two secrets come from Secret Manager. Migrations run as a Cloud Run job before a new revision
gets traffic.

```mermaid
flowchart LR
    Phone[PWA on phone / desktop] -->|HTTPS| Host[Firebase Hosting<br/>contentbu-73210.web.app]
    Ext[Chrome extension] -->|HTTPS + CORS| Host
    Chat[ChatGPT / Claude MCP] -->|/mcp/secret| Host
    Host -->|/ and /private-capture/| Static[(Static files)]
    Host -->|rewrite /api/** and /mcp/**| Run[Cloud Run: contentbu-api<br/>us-west1, 0 to 2 instances]
    Run -->|DATABASE_URL| DB[(PostgreSQL<br/>Cloud SQL or free hosted)]
    Run -->|NEBIUS_API_KEY| Nebius[Nebius Token Factory]
    SM[Secret Manager<br/>2 secrets] -.->|env at start| Run
    Job[Cloud Run job: contentbu-migrate<br/>alembic upgrade head] -->|DATABASE_URL| DB
    SM -.-> Job
    Owner[Owner's machine<br/>seed + token commands] -->|DATABASE_URL, real profiles| DB
```

## Facts checked

Checked on 15 Nov 2026. Content was rephrased for compliance with licensing restrictions.

| Fact | Source |
|---|---|
| Hosting forwards a path to Cloud Run with a `rewrites` entry (`run.serviceId`, `region`). Associating a Cloud Billing account upgrades a Spark project to Blaze. | [Firebase: Hosting with Cloud Run](https://firebase.google.com/docs/hosting/cloud-run) |
| Hosting answers a rewritten request only if the backend responds within **60 seconds**, even though Cloud Run's own timeout defaults to 300 s. | [Firebase blog: Hosting and Cloud Run](https://firebase.blog/posts/2019/04/firebase-hosting-and-cloud-run), [Cloud Run request timeout](https://docs.cloud.google.com/run/docs/configuring/request-timeout) |
| Cloud Run request-based billing gives a monthly free tier per billing account. Sources disagree on the CPU and memory figures (180,000 vCPU-s and 360,000 GiB-s on most pages; 240,000 and 450,000 on the pricing page snippet). Both include 2 million requests. This design uses the lower figures. | [Cloud Run pricing](https://cloud.google.com/run/pricing), [worked examples](https://dev.to/elimio/what-cloud-run-costs-with-worked-examples-378i) |
| Neon Free plan: no time limit, 1 GB storage per project, 100 CU-hours of compute per month, compute suspends after 5 minutes idle and wakes in a few hundred milliseconds. | [Neon: Free plan limits](https://neon.com/faqs/free-plan-limits-and-quotas) |
| Hosting without Blaze stops deploys at 10 GB of storage. | [Hosting quotas](https://firebase.google.com/docs/hosting/usage-quotas-pricing) |

Facts taken from this repository (read on the same day):

- `create_default_app()` builds the engine from `DATABASE_URL` with `pool_pre_ping=True`, calls `configure_logging()` and reads limits from settings.
- Alembic resolves its URL from `-x url=`, `ALEMBIC_DATABASE_URL` or `DATABASE_URL`, and does not need `NEBIUS_API_KEY`.
- Rate limits are stored in the database, so they hold across instances.
- The MCP endpoint is `/mcp/<secret>`; the app redacts that segment in its own logs.
- `python -m agentbu.seed` reads `AGENTBU_INDUSTRIES_DIR` (the legacy `CONTENTBU_APPS_DIR` still works) and is idempotent. `python -m agentbu.token issue` issues tokens.
- Two real `profile.json` files are tracked in git today; `apps/contentbu/private-capture/firebase-config.local.json` exists locally (git-ignored) with `appCheck.provider = "debug"`.
- `apps/contentbu/private-capture` has a dev server and a `build` script, but no multi-page build configuration for `page/index.html`.
- There is no `Dockerfile`, `firebase.json`, `.dockerignore` or `deploy/` folder yet.

## Architecture decisions

| Decision | Choice | Why | Alternative |
|---|---|---|---|
| Same origin | Hosting rewrites for `/api/**` and `/mcp/**` | No CORS for the PWA, one host to put in `MCP_ALLOWED_HOSTS` | PWA calls the `run.app` URL (needs CORS, two hosts) |
| Region | `us-west1` | Tier 1 pricing, near the Bay Area | `us-central1` |
| Migrations | Cloud Run **job**, run by the release script, `--wait` | Separate step, exit code checked, same image and secrets | Run at app startup (races between instances, slow cold start) |
| Traffic switch | `--no-traffic --tag` then `update-traffic` | Health check on the new revision before users see it | Deploy straight to 100% |
| Real seed data | Run from the owner's machine | Real files never enter the image or a bucket | Secret Manager secret per profile; GCS bucket |
| Build | `gcloud builds submit` of the Dockerfile (Cloud Build), or local `docker build` and push | Either; Cloud Build needs no local Docker | CI pipeline (out of scope) |
| Config | `deploy/service.env.yaml` for non-secrets, secret references for the two secrets | Reviewable, no secret in it | Console clicks |

## Components

All new files live in `deploy/` (and a root `.dockerignore`). No application behavior changes except the two small items marked "code change"
(the `--production` seed flag, and the private-capture production build config).

### 1. Backend image: `deploy/backend.Dockerfile`

> Paths updated by the `restructure` spec (the image is not built yet): the base is `agentbu/`, ContentBu is
> `apps/contentbu/`, and the industries are split in two halves. The cloud names do not change.

The build context is the **repository root**, because the image needs the base (`agentbu/backend`), the ContentBu backend
(`apps/contentbu/backend`) and both halves of the industries. The file is therefore `deploy/backend.Dockerfile`, built with
`-f deploy/backend.Dockerfile .`. One image, one process: ContentBu registers on the base through the entry point
`agentbu.apps`, so the image installs both packages.

```
FROM python:3.14-slim
WORKDIR /srv
COPY agentbu/backend/pyproject.toml ./agentbu/backend/pyproject.toml
COPY agentbu/backend/agentbu ./agentbu/backend/agentbu
COPY agentbu/backend/alembic.ini ./agentbu/backend/alembic.ini
COPY agentbu/backend/alembic ./agentbu/backend/alembic
COPY apps/contentbu/backend/pyproject.toml ./apps/contentbu/backend/pyproject.toml
COPY apps/contentbu/backend/contentbu ./apps/contentbu/backend/contentbu
COPY agentbu/industries ./agentbu/industries                 # industry.py and Demo_Business only (real files are gone, Req 7.4)
COPY apps/contentbu/industries ./apps/contentbu/industries   # packs and prompts
RUN pip install --no-cache-dir ./agentbu/backend ./apps/contentbu/backend      # no [dev] extra
USER 10001
ENV AGENTBU_INDUSTRIES_DIR=/srv/agentbu/industries CONTENTBU_INDUSTRIES_DIR=/srv/apps/contentbu/industries PYTHONUNBUFFERED=1
CMD exec uvicorn agentbu.api.app:create_default_app --factory --host 0.0.0.0 --port ${PORT} --no-access-log --proxy-headers
```

(The migration job runs `alembic` from `/srv/agentbu/backend`, where `alembic.ini` lives, with the same environment variables.)

`.dockerignore` (repository root) excludes `.git`, `.kiro`, `.local`, `docs`, every `.env*` except `.env.example`, `*.local.json`,
`node_modules`, `dist`, `apps/contentbu/web`, `apps/contentbu/private-capture`, `tests`, `__pycache__`, `.venv`. The release script fails if an `.env`
file is in the context (Req 3.5).

How the app finds the industries: `agentbu/style/loader.py` (`resolve_industries_dir`) uses `AGENTBU_INDUSTRIES_DIR` when set (then the
legacy `CONTENTBU_APPS_DIR`, then the repository's `agentbu/industries`), and ContentBu's `contentbu/pack.py` uses `CONTENTBU_INDUSTRIES_DIR`
(default: `apps/contentbu/industries` next to the package). After `pip install` the packages sit in site-packages, so the defaults would be
wrong; the image sets both variables, which needs no code change. Task 4 proves it by starting the image and loading both packs. The industry
files (`industry.py`, `pack.py`) are Python modules loaded from files, so the image keeps both `industries` folders as plain files.

Resources: 1 vCPU, 512 MiB (Pillow card rendering and photo decoding may need 1 GiB; task 4 measures peak memory with the largest allowed photo
and chooses), concurrency 20, timeout 300 s (Cloud Run side), max instances 2, min instances 0, CPU only during requests.

### 2. Service configuration: `deploy/service.env.yaml`

Plain values, no secrets. Example (values with `<...>` are filled when known):

```yaml
MCP_ALLOWED_HOSTS: "contentbu-73210.web.app"
CORS_ALLOWED_ORIGINS: "chrome-extension://<extension-id>"
PUBLIC_DEMO_BUSINESS_IDS: "<demo uuids, set after seeding>"
RATE_LIMIT_CAPTURES_PER_HOUR: "30"
RATE_LIMIT_GENERATIONS_PER_HOUR: "30"
CAPTURE_MAX_CONTENT_CHARS: "20000"
CAPTURE_MAX_SOURCES: "10"
PHOTO_STORE: "db"
PHOTO_MAX_BYTES: "10485760"
```

Secrets are attached with `--set-secrets NEBIUS_API_KEY=contentbu-nebius-api-key:<N>,DATABASE_URL=contentbu-database-url:<N>`.
A check script (`deploy/check_config.py`, with tests) reads this file and applies Requirements 6.2 to 6.4: `MCP_ALLOWED_HOSTS` not empty and not
`*`; `CORS_ALLOWED_ORIGINS` has no `*` and not the Hosting origin; `PUBLIC_DEMO_BUSINESS_IDS` are UUIDs.

### 3. Database: the two options

The app needs a `postgresql+asyncpg://` URL. That is the whole contract.

| | Option A: Cloud SQL for PostgreSQL | Option B: free hosted PostgreSQL (Neon free plan) |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://USER:PASSWORD@/DB?host=/cloudsql/contentbu-73210:us-west1:INSTANCE` | `postgresql+asyncpg://USER:PASSWORD@HOST/DB?ssl=require` (the **direct** connection string, not the pooled one) |
| Cloud Run change | `--add-cloudsql-instances contentbu-73210:us-west1:INSTANCE` on the Service **and** the Migration_Job; runtime service account needs `roles/cloudsql.client`; enable the Cloud SQL Admin API | none |
| Network | Unix socket, no public IP needed | Public internet, TLS |
| asyncpg detail | none | Neon's pooled endpoint (PgBouncer, transaction mode) breaks asyncpg's prepared statements; use the direct host or add `prepared_statement_cache_size=0`. asyncpg takes `ssl=require`, not `sslmode=require`; task 3 confirms it on the real server |
| Idle behavior | always on | compute suspends after 5 minutes; first query after sleep takes a few hundred ms; `pool_pre_ping=True` already handles dropped connections |
| Storage | disk grows as needed (cost per GB) | **1 GB cap**; photos live in the database (Question 2) |
| Backups | automated backups (setting) | provider's history window; short on the free plan |
| Seed/token from owner's machine | Cloud SQL Auth Proxy to `127.0.0.1:5432`, URL `postgresql+asyncpg://USER:PASSWORD@127.0.0.1:5432/DB` | the same URL as the Service, from the owner's machine |
| Cost until 29 Jan 2027 | about $25 to $33 (estimate) | $0 |
| What the code needs | nothing | nothing |

Both options: create a dedicated database user with a long random password, a database named `contentbu`, and never reuse the test database.
**[OWNER]** creates the instance or project and the user; Kiro prepares the exact commands or console steps.

**What changes if the owner switches later:** the `contentbu-database-url` secret gets a new version, the Cloud Run `--add-cloudsql-instances`
flag is added or removed, the data is moved with `pg_dump` and `pg_restore` (a runbook section), and the Release runs again. No code changes.

### 4. Secrets

| Secret | Holds | Accessor |
|---|---|---|
| `contentbu-nebius-api-key` | the Nebius key | runtime service account `contentbu-run@contentbu-73210.iam.gserviceaccount.com` |
| `contentbu-database-url` | the full production URL | same account |

- The accessor role is granted per secret, not on the project.
- Secret values are added with `gcloud secrets versions add NAME --data-file=-` typed at a prompt, or pasted into the console. No value in a
  file, argument or the chat (Req 10.3).
- The service references a **numbered version**. Rotation: add a version, deploy a revision that points to it, check, disable the old version.
- The release script scans the repository and the image context for secret-shaped strings before building (Req 3.4).
- No `.env` in production. `Settings` reads the real environment first; the image has no `.env` to read.

### 5. Hosting: `firebase.json` and the two static builds

```json
{
  "hosting": {
    "site": "contentbu-73210",
    "public": "deploy/public",
    "ignore": ["**/.*", "**/*.map", "**/firebase-config*.json"],
    "rewrites": [
      { "source": "/api/**", "run": { "serviceId": "contentbu-api", "region": "us-west1" } },
      { "source": "/mcp/**", "run": { "serviceId": "contentbu-api", "region": "us-west1" } },
      { "source": "/private-capture/**", "destination": "/private-capture/index.html" },
      { "source": "**", "destination": "/index.html" }
    ],
    "headers": [
      { "source": "/index.html", "headers": [{ "key": "Cache-Control", "value": "no-cache" }] },
      { "source": "/sw.js", "headers": [{ "key": "Cache-Control", "value": "no-cache" }] },
      { "source": "/manifest.webmanifest", "headers": [{ "key": "Cache-Control", "value": "no-cache" }] },
      { "source": "/assets/**", "headers": [{ "key": "Cache-Control", "value": "public, max-age=31536000, immutable" }] }
    ]
  }
}
```

Task 6 checks the real names of the service worker and manifest in `apps/contentbu/web/dist` and adjusts the header rules to them.

`deploy/public/` is assembled by a script from two builds and is git-ignored:

- `apps/contentbu/web` → `npm run build` → `dist/` copied to `deploy/public/`.
- `apps/contentbu/private-capture` → a new production build (Vite multi-page input `page/index.html`, `base: "/private-capture/"`) → `deploy/public/private-capture/`.
  The `vite.config.ts` of that module has no production build config today, so this is a **code change** (config only), tested by building it.

The Firebase web config of contentbu-73210 and the App Check site key are read at build time from `firebase-config.local.json` (git-ignored, the owner's
file, `appCheck.provider` set to the real provider). The release script fails when the built output contains the debug provider (Req 2.8).
Firebase web config values are not secret (they identify the project), but the file stays out of the repository to keep one rule.

**60-second limit.** Hosting gives a rewritten request at most 60 seconds, while generation can chain several Nebius calls (`NEBIUS_TIMEOUT_S` is 30 per call).
Task 9 measures a real generation of each industry through Hosting.

- If every generation finishes within about 45 s, nothing else changes.
- If one does not, the fallback is that the PWA calls the `run.app` URL directly for generation only, with that origin in `CORS_ALLOWED_ORIGINS`.
  That is a small web change and is **not** built unless the measurement requires it.

### 6. Release: `deploy/release.sh` and the runbook `deploy/README.md`

The script is a thin wrapper of documented commands, one function per step, each printable on its own (so the owner or Kiro can run any step alone).

```
1  preflight   gcloud auth + project check; no .env in context; secret scan; check_config.py; backend tests pass
2  build       gcloud builds submit --config deploy/cloudbuild.yaml (docker build -f deploy/backend.Dockerfile, push to
             us-west1-docker.pkg.dev/contentbu-73210/contentbu/api:<git sha>)
3  migrate     gcloud run jobs deploy contentbu-migrate --image <tag> --command alembic --args upgrade,head <secrets, cloudsql flag>
             gcloud run jobs execute contentbu-migrate --wait   -> stop on non-zero exit (Req 5.3)
4  deploy      gcloud run deploy contentbu-api --image <tag> --no-traffic --tag candidate <env file, secrets, resources>
5  verify      GET <candidate url>/api/demo-businesses -> 200 (the candidate has no Hosting in front, so the direct URL is used)
6  promote     gcloud run services update-traffic contentbu-api --to-latest
7  hosting     build static, assemble deploy/public, bundle checks, firebase deploy --only hosting
8  smoke       the checks of Requirement 9.1 against https://contentbu-73210.web.app
```

On any failure the script stops and prints the previous revision name and the rollback command
(`gcloud run services update-traffic contentbu-api --to-revisions <previous>=100`). It prints the image tag and migration head (Req 5.7).

The migration job image is the same tag as the Service (Req 5.6). Migration compatibility rule (Req 5.5) is added to the migration template's docstring.

### 7. Seed and tokens

```
real files (owner, outside repo)        repo (public)
~/contentbu-private/apps/               agentbu/industries/<industry>/businesses/<demo>/profile.json   (fictional)
   professional-services/businesses/contabu/profile.json
   construction/businesses/master-of-the-fixes/profile.json
```

- **Real businesses:** from the owner's machine, with the production URL in the shell environment for that command only:
  `AGENTBU_INDUSTRIES_DIR=~/contentbu-private/industries python -m agentbu.seed --industry construction --production`. The `--production` flag
  (code change, small) refuses any `TODO(owner)` marker using the existing marker finder.
- **Demo business:** `python -m agentbu.seed --industry <industry> --business <demo>` from the repository `agentbu/industries/`. Demo names are fictional (for
  example "Demo Bookkeeping Co." and "Demo Home Repairs"), with an invented phone, a made-up license number labeled as an example, and no real address.
- **Demo ids:** after seeding, the script prints the business ids; the runbook sets `PUBLIC_DEMO_BUSINESS_IDS` with
  `gcloud run services update contentbu-api --update-env-vars` and updates `deploy/service.env.yaml`.
- **Tokens:** the owner runs `python -m agentbu.token issue` against the production URL. The token is shown once; the owner stores it. **[OWNER]**
- **Moving the real profiles out of the repo (task 8):** `git rm` the two files and replace them by the demo files. These existing tests read the real
  profiles and move to the demo business or inline fixtures: `test_professional_services_languages.py` (`read_seed_file(... "contabu" ...)`,
  one test), and any test that Task 8's search finds (`grep -rn "contabu\|master-of-the-fixes" apps/contentbu/backend/tests`). The suite must stay green; the
  property tests are not weakened.
  The history still holds the old files (Question 3).

### 8. Logging

- App logs: unchanged. The log-record factory redacts `cbt_` tokens and the `/mcp/<secret>` segment; uvicorn's access log is off.
- **Cloud Run's request log is separate and not covered by the app's redaction.** For each request Cloud Run writes a `run.googleapis.com/requests`
  entry with the full URL. For `/mcp/<secret>` that stores the secret in Cloud Logging.
  Mitigation: add an exclusion filter to the `_Default` sink:
  `resource.type="cloud_run_revision" AND log_id("run.googleapis.com/requests") AND httpRequest.requestUrl:"/mcp/"`.
  Task 7 adds it and proves it with a request to a throwaway `/mcp/test-secret-segment` path, then a log query that finds nothing.
  Hosting also forwards the original path to Cloud Run, so the filter applies to calls through Hosting too.
- The MCP secret is also in the Hosting request itself and in the owner's chat connector settings, which this spec does not control.

### 9. Cost

Assumptions: one owner, two real businesses, a few hundred API requests a day at most, a handful of generations a day, a few visitors on the demo.
Billing months from 15 Nov 2026 to 29 Jan 2027: **2.5**. Cloud prices are estimates checked on 15 Nov 2026 from the pages in "Facts checked"; the unlisted
ones (Cloud SQL, Artifact Registry, Cloud Build, Secret Manager, Logging) come from memory of the public price lists and **task 1 re-checks each against its pricing page before the owner decides**.

| Service | Expected per month | Why |
|---|---|---|
| Cloud Run `contentbu-api` | $0 | far below the free tier (2 M requests, 180,000 vCPU-s, 360,000 GiB-s) |
| Cloud Run job `contentbu-migrate` | $0 | seconds per release |
| Firebase Hosting | $0 | static files are far below 10 GB storage and the daily transfer quota |
| Artifact Registry | $0 to $0.10 | about 0.5 GB free; a cleanup policy keeps the last 3 images |
| Cloud Build | $0 | within the monthly free build minutes; or $0 when building locally |
| Secret Manager | $0 | 2 secrets, a few versions, a few accesses per cold start |
| Cloud Logging | $0 | far below the monthly free ingestion; request logs for `/mcp/` are excluded |
| **Database, option A:** Cloud SQL (smallest shared-core instance, 10 GB SSD, no HA) | about $10 to $13 | always on; **re-check on the pricing calculator** |
| **Database, option B:** free hosted PostgreSQL | $0 | Neon Free plan limits above |
| Nebius Token Factory | about $0.50 to $3 | per-use; cents per business per month by the brief; the owner sets a limit in the Nebius console |
| Domain (`*.contabu.com`) | $0 extra | optional; Cloudflare DNS record on a domain the owner already holds |
| Billing account | $0 | a card is required; the new-account credit may cover the first months (not counted on) |

| Total until 29 Jan 2027 (2.5 months) | Option A (Cloud SQL) | Option B (free hosted) |
|---|---|---|
| Infrastructure | about $25 to $33 | $0 to $1 |
| Nebius | about $1 to $8 | about $1 to $8 |
| **Budget alert amount** | **$40 per month** | **$10 per month** |

**Budget alert** (Requirement 8): a Cloud Billing budget on the billing account with e-mail alerts at 50%, 90% and 100%. A budget alert only notifies. The
controls that limit spending are max instances 2, the rate limits per token, the cleanup policy, and the Nebius spending limit. "Stop everything":
`gcloud run services update contentbu-api --max-instances 0` (data stays), and for Cloud SQL `gcloud sql instances patch INSTANCE --activation-policy NEVER`
(stops compute charge; storage still bills). Never use these before 29 Jan 2027 except in an emergency, because the demo must stay online.

### 10. What only the owner can do

| # | Owner step | Why only the owner | What Kiro needs back |
|---|---|---|---|
| O1 | Decide the database option (and photo limit) | money and data decision | "Option A" or "Option B" |
| O2 | Link a billing account to contentbu-73210 (upgrades Firebase to Blaze) | payment method | "billing linked" |
| O3 | Create the database (Cloud SQL instance, or the hosted project in Oregon) and its user | billing or an external account | the connection **host and database name**, never the password |
| O4 | Create the two secrets and their first versions | secret values | "secrets exist" |
| O5 | Create the Firebase web app and the App Check key; put the config in the local file | console | "local file ready" |
| O6 | Create the budget alert | billing admin | the amount and "created" |
| O7 | Set a spending limit in the Nebius console | Nebius account | "set" |
| O8 | Run `gcloud auth login` and `firebase login` on the machine | personal logins | "logged in" |
| O9 | Put the real profile files in a folder outside the repo, fill the TODOs of Master of the Fixes | real data | "folder ready" |
| O10 | Run the seed and the token command against production | needs the production URL and real files | the business ids (not tokens) |
| O11 | Do the manual check after the first Release (Requirement 9.3) | a real token | the result |
| O12 | Optional: custom domain DNS record in Cloudflare | DNS account | "record added" |

Everything else (Dockerfile, scripts, `firebase.json`, role bindings with the owner's login, log exclusion, deploys, smoke check) Kiro can do with the
owner's `gcloud` and `firebase` sessions once O1 to O8 are done.

## Correctness properties (tests)

Property-based where the input varies; the others are examples. No test calls Google Cloud, Firebase, Nebius or the Production_Database.

- **D1 (Hypothesis):** for any generated production environment map, `deploy/check_config.py` rejects it exactly when `MCP_ALLOWED_HOSTS` is empty or contains `*`, when `CORS_ALLOWED_ORIGINS` contains `*`, or when a `PUBLIC_DEMO_BUSINESS_IDS` entry is not a UUID. (Requirements 6.2 to 6.4.)
- **D2 (Hypothesis):** for any text containing a token-shaped string (`cbt_<32 hex>_<64 hex>`) or a `/mcp/<segment>` path, the redaction function removes the secret from what the production entry point's log handlers write. Extends the existing redaction tests to the entry point used in the image. (Requirement 6.6.)
- **D3 (example):** the secret scanner flags a `postgresql+asyncpg://user:password@host/db` string and a `cbt_` token in a temporary tree, and ignores `.env.example`. (Requirement 3.4.)
- **D4 (example):** the Dockerfile and `.dockerignore` exclude the paths of Requirement 1.3: the test parses `.dockerignore` and checks each pattern, and checks that the Dockerfile has no `COPY` of `.env`, `.kiro`, `.local` or `apps/contentbu/web`.
- **D5 (example):** `firebase.json` has the `/api/**` and `/mcp/**` rewrites to `contentbu-api` in `us-west1`, the SPA fallback last, and no `**/firebase-config*.json` in `public`.
- **D6 (example):** the built `deploy/public` has no file named `firebase-config.local.json`, no `.map` file, and no `"provider":"debug"` (the check script, run on a temporary fixture and on the real output in task 9).
- **D7 (example):** `python -m agentbu.seed --production` exits non-zero with a message naming the file for a profile with a `TODO(owner)` marker, and exits zero for the demo profiles. Seeding twice makes no new rows (the existing idempotence test).
- **D8 (example, existing suites):** the full backend and web suites pass after the real profiles move out (task 8).

## Risks

| Risk | Effect | Handling |
|---|---|---|
| Apps folder not found in the installed image | the Service cannot load style packs | `AGENTBU_INDUSTRIES_DIR` and `CONTENTBU_INDUSTRIES_DIR`; task 4 proves it before any deploy |
| Generation takes more than 60 s through Hosting | the PWA sees a 504 | task 9 measures; fallback: direct `run.app` URL for generation with CORS |
| Neon pooled endpoint with asyncpg | prepared statement errors | use the direct host; confirmed in task 3 |
| Free database fills with photos | writes fail | Question 2; keep `PHOTO_MAX_BYTES`, or choose Cloud SQL |
| MCP secret in Cloud Run request logs | secret stored in Cloud Logging | exclusion filter and proof (task 7) |
| Real profiles remain in git history | personal data public | Question 3, owner decides |
| Cold start of Cloud Run plus a sleeping free database | the first request after idle takes several seconds | accepted; the PWA already shows loading states; `min-instances 1` is a paid option, not used |
| Budget alert only notifies | surprise bill | the limiting controls in section 9 |
