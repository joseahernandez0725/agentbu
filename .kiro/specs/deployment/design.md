> **Note (16 Nov 2026):** paths in this spec were updated to the new layout by `.kiro/specs/restructure/`.

# Design Document: deployment

## Overview

> **Updated 17 Nov 2026** after the owner's answers (see `requirements.md`, "Decisions"): the database is Neon, Hosting has three sites
> (`agentbu`, `contentbu`, `supportbu`, no custom domain), the service has 1 GiB, and the facts and prices below were re-checked. Where an older
> sentence below still says `contentbu-73210.web.app`, read `contentbu.web.app`.

One public origin for the app, `https://contentbu.web.app` (Hosting site `contentbu`), served by Firebase Hosting. Two more sites
(`agentbu.web.app`, `supportbu.web.app`) are static pages. Hosting serves the static files itself and forwards
`/api/**` and `/mcp/**` to a Cloud Run service. The Cloud Run service runs the existing FastAPI app from a container image and talks to a
PostgreSQL database through `DATABASE_URL`. The two secrets come from Secret Manager. Migrations run as a Cloud Run job before a new revision
gets traffic.

```mermaid
flowchart LR
    Phone[PWA on phone / desktop] -->|HTTPS| Host[Firebase Hosting<br/>contentbu.web.app]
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
| Cloud Run free tier (**resolved 17 Nov 2026**: the two sets of figures were two billing modes, not a disagreement). Request-based billing: 180,000 vCPU-s, 360,000 GiB-s and 2 million requests a month. Instance-based billing and jobs: 240,000 vCPU-s and 450,000 GiB-s. The service uses request-based billing; the migration job uses the job figures. | [Cloud Run pricing](https://cloud.google.com/run/pricing) |
| Neon Free plan: no time limit, 1 GB storage per project, 100 CU-hours of compute per month, compute suspends after 5 minutes idle and wakes in a few hundred milliseconds. | [Neon: Free plan limits](https://neon.com/faqs/free-plan-limits-and-quotas) |
| Hosting without Blaze stops deploys at 10 GB of storage. | [Hosting quotas](https://firebase.google.com/docs/hosting/usage-quotas-pricing) |

### Billing and the Gemini Developer API (checked 17 Nov 2026)

The private-capture page uses **Firebase AI Logic with the Gemini Developer API** (`GoogleAIBackend` in `src/firebase/lazy.ts`). It calls the cloud model
only for the summary, only when the owner allows the cloud (`hybridModel`, `PREFER_ON_DEVICE`). Question: does linking a billing account (Blaze) change that?

**Yes, for the whole project.**

| Point | What the official pages say | Source |
|---|---|---|
| Tier follows billing | The free tier needs no Cloud Billing account (Spark plan). The paid tiers need a linked Cloud Billing account, which means the Firebase project is on Blaze. | [Firebase AI Logic: pricing](https://firebase.google.com/docs/ai-logic/pricing) |
| Cost | After linking, **all** usage of the Gemini Developer API is pay-as-you-go, including calls through the Firebase AI Logic SDKs. Most projects (especially with a new billing account) must prepay before they can use the API; "importing" the Firebase project in Google AI Studio shows the project's exact requirement. Google recommends budget alerts and spend caps, and a budget set for the API covers every use of it in the project. | same page |
| Prepayment | Moving from the free tier to the paid tier means linking a billing account and prepaying a minimum of $5 in credits. | [Gemini API billing](https://ai.google.dev/gemini-api/docs/billing) (snippet; the page now redirects to aistudio.google.com/docs/billing) |
| Data terms | Under Paid Services Google does not use prompts, system instructions, cached content, files or responses to improve its products. The unpaid (free) tier has the opposite default: its content may be used to improve products. | [Gemini API: zero data retention](https://ai.google.dev/gemini-api/docs/zdr), [data logging and sharing](https://ai.google.dev/gemini-api/docs/logs-policy), [Gemini API terms](https://ai.google.dev/gemini-api/terms) |
| App Check | The pricing page announces that, starting 2 Nov 2026, Firebase App Check enforcement is required to use Firebase AI Logic. The production page therefore needs the reCAPTCHA provider (the debug provider only works on localhost). | [Firebase AI Logic: pricing](https://firebase.google.com/docs/ai-logic/pricing) (notice on the page) |

What this means for the owner:

1. **Cost.** A cloud summary is a short prompt (the page caps the output at 300 tokens), so the amount is small, but it is billed and it is not capped by
   the Cloud Run `--max-instances 2` or the app's rate limits (those are on the Nebius path). **[OWNER]** sets a spend cap or budget on the Gemini API in
   Google AI Studio after linking billing, and checks whether the prepayment is asked.
2. **Data.** The change is in the owner's favour: on the paid tier Google does not use the text for product improvement. The privacy rule of the product
   (personal text never leaves the device; only business text reaches the cloud, and only when the owner allows it) is unchanged.
3. **Not tied to Nebius.** The backend never calls Gemini. The Nebius key and spending limit stay separate.

Facts taken from this repository (read on the same day):

- `create_default_app()` builds the engine from `DATABASE_URL` with `pool_pre_ping=True`, calls `configure_logging()` and reads limits from settings.
- Alembic resolves its URL from `-x url=`, `ALEMBIC_DATABASE_URL` or `DATABASE_URL`, and does not need `NEBIUS_API_KEY`.
- Rate limits are stored in the database, so they hold across instances.
- The MCP endpoint is `/mcp/<secret>`; the app redacts that segment in its own logs.
- `python -m agentbu.seed` reads `AGENTBU_INDUSTRIES_DIR` (the legacy `CONTENTBU_APPS_DIR` still works) and is idempotent. `python -m agentbu.token issue` issues tokens.
- Two `profile.json` files are tracked in git: ContaBu's (stays, owner decision 3) and Master of the Fixes' (stays with its `TODO(owner)` markers; a test requires them). `apps/contentbu/private-capture/firebase-config.local.json` exists locally (git-ignored) with `appCheck.provider = "debug"`.
- *(15 Nov, now done)* `apps/contentbu/private-capture` had no production build (`vite build` failed: no `index.html` at its root). Task 6 adds `vite.page.config.ts`.
- *(15 Nov, now done)* `Dockerfile`, `firebase.json`, `.dockerignore`, `.gcloudignore` and `deploy/` were missing; tasks 2 to 6 add them.
- `agentbu.seed` already refuses any profile with a `TODO(owner)` marker, always (`read_seed_file`), so no `--production` flag is needed.
- `seed` and `token` read the full base `Settings`, which requires `NEBIUS_API_KEY` (a dummy value is enough) and `DATABASE_URL`.
- `appCheck.ts` threw "reCAPTCHA is not set up in this build yet" for any provider but `debug`. Task 6 adds the `recaptcha-v3` branch (and changes the guard test that forbade `new ReCaptchaV3Provider` in that file so it checks the branch instead).
- Hosting sends `Host: <service>.run.app` to Cloud Run and the public name in `X-Forwarded-Host`; `mcp_transport_security` checks `Host`.
- Photo path: `submit_photo_capture` -> `sanitize_photo` (JPEG q85, 2048 px long edge, no metadata) -> `DbPhotoStore.put`. It runs on the event loop (no thread), so uploads do not overlap inside one instance.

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

**As built (task 4; the file is the source of truth, `deploy/backend.Dockerfile`):** two stages on `python:3.14-slim`.

1. *build*: copies `pyproject.toml` and the package folder of each backend, then `pip install --no-cache-dir --prefix=/install` for `agentbu` first and
   `contentbu` second (no `dev` extra; everything has wheels, so no compiler is needed).
2. *run*: copies `/install` to `/usr/local`; copies `alembic.ini` and `alembic/` to `/srv/migrate/`; copies the two `industries` folders to
   `/srv/agentbu/industries` and `/srv/apps/contentbu/industries`; byte-compiles them (the runtime user cannot write `__pycache__`, and a cold start
   should not compile); sets `AGENTBU_INDUSTRIES_DIR`, `CONTENTBU_INDUSTRIES_DIR`, `PYTHONUNBUFFERED`; runs as `USER 10001`; starts
   `uvicorn agentbu.api.app:create_default_app --factory --host 0.0.0.0 --port ${PORT:-8080} --no-access-log`.

The migration job runs `alembic -c /srv/migrate/alembic.ini upgrade head` (the app code is the installed package, so there is no second copy in `/srv`).

`.dockerignore` (repository root) excludes `.git`, `.kiro`, `.local`, `docs`, every `.env*` except `.env.example`, `*.local.json`, key files,
**every `businesses/` folder** (the image never carries a profile; the seed runs from the owner's machine), `tests`, `node_modules`, `dist`, `__pycache__`,
`.venv`, both web apps, scripts and `apps/supportbu`. `.gcloudignore` (same rules plus `#!include:.gitignore`) filters what `gcloud builds submit`
uploads, because Cloud Build's upload does not read `.dockerignore`. A test (D4) checks both against a list of paths that must stay out and a list that must
get in. The release script also fails if an `.env` file is in the context (Req 3.5).

How the app finds the industries: `agentbu/style/loader.py` (`resolve_industries_dir`) uses `AGENTBU_INDUSTRIES_DIR` when set (then the
legacy `CONTENTBU_APPS_DIR`, then the repository's `agentbu/industries`), and ContentBu's `contentbu/pack.py` uses `CONTENTBU_INDUSTRIES_DIR`
(default: `apps/contentbu/industries` next to the package). After `pip install` the packages sit in site-packages, so the defaults would be
wrong; the image sets both variables, which needs no code change. Task 4 proves it by starting the image and loading both packs. The industry
files (`industry.py`, `pack.py`) are Python modules loaded from files, so the image keeps both `industries` folders as plain files.

Resources (measured in task 4): **1 vCPU, 1 GiB**, concurrency 20, timeout 300 s (Cloud Run side), max instances 2, min instances 0, startup CPU boost on,
CPU only during requests. 512 MiB was the first choice, but a 40,000,000-pixel photo (the largest `PHOTO_MAX_PIXELS` accepts, rotated by EXIF) peaks at about
479 MiB inside `sanitize_photo`, on top of about 143 MiB for the idle app. Docker is not installed on the owner's machine, so the numbers come from a rebuild of
the image layout in a virtual environment (`.local/deploy-check/simulate_image.py`): packs load from the image's folders, the Alembic job migrates, uvicorn
answers `GET /api/demo-businesses` 200 in 2.4 s on a laptop, the log holds no secret, no `.env` or `businesses/` folder is present. The real `docker build` runs
on Cloud Build in task 9.

### 2. Service configuration: `deploy/service.env.yaml`

Plain values, no secrets (the file is the source of truth; a test checks every name in it against the backend's settings classes).
`MCP_ALLOWED_HOSTS` holds a `<run.app host of contentbu-api>` placeholder until the first deploy and must be the `run.app` name, because Hosting
forwards `Host: <service>.run.app` (see Facts). `CORS_ALLOWED_ORIGINS` and `PUBLIC_DEMO_BUSINESS_IDS` start empty, because the extension id and the demo ids are
not known yet. `check_config.py --release` refuses a `<placeholder>` and an empty demo list.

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

**Chosen (17 Nov 2026): Option B, Neon free plan**, project `agentbu`, AWS US West 2 (Oregon), branch `production`, direct connection with `ssl=require`.
`deploy/README.md` ("Database") gives the conversion from the string Neon shows (`postgresql://...?sslmode=require&channel_binding=require`) to the asyncpg form
(`postgresql+asyncpg://...?ssl=require`), because asyncpg knows neither `sslmode` nor `channel_binding`. `deploy/check_database.py` checks the URL form and, on a throwaway
`*_check` database, the server version, TLS, repeated prepared statements and a 1 MiB `bytea` round trip. **The owner runs it** (task 3.3 needs the owner's Neon
credentials, which Kiro never sees); the script refuses a database whose name does not end in `_check`.

Both options: create a dedicated database user with a long random password, a database named `contentbu`, and never reuse the test database.
**[OWNER]** creates the project, role and databases; Kiro prepares the exact steps.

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

### 5. Hosting: `firebase.json`, three sites and the static builds

Firebase Hosting **multisite** ([docs](https://firebase.google.com/docs/hosting/multisites)): one project, three sites, each with its own folder and rules.
`firebase.json` is a list of three entries addressed by `"site"` (no deploy targets needed); `.firebaserc` only names the default project.

| Site id | Folder (git-ignored, built by `deploy/build_static.sh`) | Rules |
|---|---|---|
| `contentbu` (`contentbu.web.app`) | `deploy/public/contentbu` = the PWA, plus `private-capture/` | `/api/**` and `/mcp/**` forwarded to Cloud Run `contentbu-api` in `us-west1`; `/private-capture/**` to its `index.html`; `**` to the PWA's `index.html` (last); `no-cache` for `index.html`, `sw.js`, `manifest.json` and the page's `index.html`; `immutable` for `assets/**` and `private-capture/assets/**` |
| `agentbu` (`agentbu.web.app`) | `deploy/public/agentbu` from `deploy/sites/agentbu` | static landing page (English and Spanish), no backend |
| `supportbu` (`supportbu.web.app`) | `deploy/public/supportbu` from `deploy/sites/supportbu` | static "coming soon" page, no backend |

Every site ignores dotfiles, `*.map` and `firebase-config*.json`. The ids are free only if nobody else has them (Firebase ids are global); task 7 creates them and
reports any that is taken. The project's default site (`contentbu-73210.web.app`) exists anyway and cannot be deleted.

The real names the build produces (checked in task 6): the PWA has `sw.js` and `manifest.json` (not `.webmanifest`) at its root, and hashed files under `assets/`.

`deploy/build_static.sh` builds two things and assembles the folders:

- `apps/contentbu/web` → `npm run build` (run with `VITE_BUSINESS_ID=""` so a local `.env` is not baked in) → `dist/` → `deploy/public/contentbu/`.
- `apps/contentbu/private-capture` → `npm run build` (new `vite.page.config.ts`: root `page/`, `base: "/private-capture/"`, output `dist/`) →
  `deploy/public/contentbu/private-capture/`. Before task 6 this module had **no** production build (`vite build` failed); the change is configuration only.

Then `deploy/check_static.py` fails the build when a folder holds a Firebase config file, a source map, an `.env`, the App Check debug provider (any quoting)
or test-only code.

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
3  migrate     gcloud run jobs deploy contentbu-migrate --image <tag> --command alembic --args=-c,/srv/migrate/alembic.ini,upgrade,head <secrets>
             gcloud run jobs execute contentbu-migrate --wait   -> stop on non-zero exit (Req 5.3)
4  deploy      gcloud run deploy contentbu-api --image <tag> --no-traffic --tag candidate --cpu-boost --min-instances 0 --max-instances 2
             --cpu 1 --memory 1Gi <env file, secrets>   (every command carries --project contentbu-73210 --region us-west1)
5  verify      GET <candidate url>/api/demo-businesses -> 200 (the candidate has no Hosting in front, so the direct URL is used)
6  promote     gcloud run services update-traffic contentbu-api --to-latest
7  hosting     deploy/build_static.sh (builds, assembles, check_static.py), then firebase deploy --only hosting --project contentbu-73210
8  smoke       the checks of Requirement 9.1 against https://contentbu.web.app
```

On any failure the script stops and prints the previous revision name and the rollback command
(`gcloud run services update-traffic contentbu-api --to-revisions <previous>=100`). It prints the image tag and migration head (Req 5.7).

The migration job image is the same tag as the Service (Req 5.6). Migration compatibility rule (Req 5.5) is added to the migration template's docstring.

### 7. Seed and tokens

```
repository (public)                                           owner's machine (outside git)
agentbu/industries/professional-services/businesses/contabu/    <PRIVATE>/industries/construction/industry.py            (a copy)
agentbu/industries/construction/businesses/demo-home-repairs/   <PRIVATE>/industries/construction/businesses/master-of-the-fixes/profile.json
agentbu/industries/construction/businesses/master-of-the-fixes/ (TODO markers, kept on purpose)
```

- **Real Master of the Fixes:** from the owner's machine, `AGENTBU_INDUSTRIES_DIR=<PRIVATE>/industries python -m agentbu.seed --industry construction --business master-of-the-fixes`
  with the production URL typed at the prompt. The folder needs the industry's own `industry.py` beside `businesses/`, because the seed validates the rule data against it
  (a test builds exactly this layout). **No `--production` flag:** `read_seed_file` already refuses any profile with a `TODO(owner)` marker, always, and names the file and
  the paths (never the placeholder text); D7 tests it through the command's exit code.
- **ContaBu** stays in the repository (owner decision 3) and is seeded from there. It is a public product description with no personal data.
- **Demo businesses:** ContaBu (professional-services) and **Demo Home Repairs** (construction), new in task 5: a fictional contractor with a phone in the reserved
  `(555) 555-01xx` range and the example license number `0000000`. They are the two ids in `PUBLIC_DEMO_BUSINESS_IDS`.
- **Seed and token commands need two extra variables**: `NEBIUS_API_KEY` (a dummy) because the base's settings class requires it, and `AGENTBU_ENV_FILE=/dev/null` so a local `.env` is not read.
- **Demo ids:** after seeding, the seed prints the business ids; the runbook sets `PUBLIC_DEMO_BUSINESS_IDS` with
  `gcloud run services update contentbu-api --project contentbu-73210 --region us-west1 --update-env-vars` and updates `deploy/service.env.yaml`.
- **Tokens:** the owner runs `python -m agentbu.token issue` against the production URL. The token is shown once; the owner stores it. **[OWNER]**
- **Nothing is removed from git** (owner decision 3). The old plan to `git rm` the two profiles and move tests is dropped; no test changed for it.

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

Prices checked on **17 Nov 2026** on the official pages named in the last column. They change; re-check before relying on them (Requirement 8.5).
Assumptions: one owner, two real businesses, a few hundred API requests a day at most, a handful of generations a day, a few visitors on the demo.
Billing months from 17 Nov 2026 to 29 Jan 2027: **2.4**.

**Free tiers are per billing account, not per project.** The owner's billing account also pays for `contabu-prod`, so some of the free allowances below may
already be used. The "worst case" column assumes they are all used up.

| Service | Price (us-west1 is Tier 1) | Free allowance | ContentBu usage | Per month | Worst case | Source |
|---|---|---|---|---|---|---|
| Cloud Run service, request-based | $0.000024 per vCPU-s and $0.0000025 per GiB-s while handling requests; $0.40 per million requests | 180,000 vCPU-s, 360,000 GiB-s, 2 million requests | about 5,000 vCPU-s and 5,000 GiB-s | $0 | about $0.15 | [Cloud Run pricing](https://cloud.google.com/run/pricing) |
| Cloud Run job (migration) | $0.000018 per vCPU-s, $0.000002 per GiB-s | 240,000 vCPU-s, 450,000 GiB-s | seconds per release | $0 | under $0.01 | same |
| Cloud Run, one warm instance (judging) | idle rate $0.0000025 per vCPU-s and per GiB-s | none for idle time is stated | 1 vCPU and 1 GiB all day | **$0.43 a day** | n/a | same |
| Firebase Hosting (Blaze) | $0.026 per GB stored beyond 10 GB; $0.15 per GB transferred beyond 10 GB a month | 10 GB and 10 GB a month | under 5 MB of files | $0 | $0 | [Hosting quotas](https://firebase.google.com/docs/hosting/usage-quotas-pricing) |
| Artifact Registry | $0.000136986 per GiB-hour (about $0.10 per GiB-month) | first 0.5 GiB-month per billing account | 3 images of about 60 MB, same region as Cloud Run (no transfer fee) | $0 | about $0.05 | [Artifact Registry pricing](https://cloud.google.com/artifact-registry/pricing) |
| Cloud Build | $0.006 per build-minute on `e2-standard-2` | 2,500 build-minutes a month per billing account | about 3 minutes per release | $0 | about $0.02 per release | [Cloud Build pricing](https://cloud.google.com/build/pricing) |
| Secret Manager | $0.06 per active version-month; $0.03 per 10,000 accesses | 6 active versions, 10,000 accesses per billing account | 2 to 4 versions, a few accesses per cold start | $0 | about $0.24 | [Secret Manager pricing](https://cloud.google.com/secret-manager/pricing) |
| Cloud Logging | $0.50 per GiB stored | 50 GiB per project a month | well under 1 GiB | $0 | $0 | [Observability pricing](https://cloud.google.com/products/observability/pricing) |
| Neon (database) | Free plan $0, no card; limits in the Database section of the runbook | 1 GB, 100 CU-hours | far below | $0 | $0 | [Neon free plan](https://neon.com/faqs/free-plan-limits-and-quotas) |
| Nebius Token Factory | per token; the code's rate table: $0.30 in and $0.90 out per million tokens for the 120B text model and the vision model; $0.06 and $0.24 for the fast model | none | cents per business per month by the brief | about $0.50 to $3 | owner's Nebius limit | not re-checked here (the code's own rate table) |
| Gemini Developer API through Firebase AI Logic | pay as you go once billing is linked; see "Billing and the Gemini Developer API" | none after linking | only the opt-in cloud summary, 300 output tokens at most | cents | set a cap | [Firebase AI Logic pricing](https://firebase.google.com/docs/ai-logic/pricing) |
| Domain | none: no custom domain | | | $0 | $0 | owner decision 7 |

| Total until 29 Jan 2027 (2.4 months) | Expected | Worst case (all free tiers already used) |
|---|---|---|
| Google Cloud infrastructure | $0 | under $1 a month, under $2.50 in all |
| Warm instance during judging | $0.43 a day: 14 days $6, 30 days $13, the whole 56 days from 4 Dec to 29 Jan $24 | same |
| Nebius and Gemini | about $1 to $8 | owner's limits |
| **Budget alert** | **$10 a month** (owner's decision) | |

A warm instance for a whole month ($13) is above a $10 alert, so the alert fires at about day 23 of a month with min instances 1. That is the alert doing its job, not a fault.

**Budget alert** (Requirement 8): a Cloud Billing budget on the billing account (filter it to project `contentbu-73210` so `contabu-prod` spending does not trip it) with e-mail
alerts at 50%, 90% and 100% of $10. A budget alert only notifies and does not stop spending. The controls that limit spending are `--max-instances 2`, the rate limits per token,
the Artifact Registry cleanup policy, the Nebius spending limit, and a spend cap on the Gemini API in Google AI Studio. "Stop everything":
`gcloud run services update contentbu-api --project contentbu-73210 --region us-west1 --max-instances 0` (data stays). Never use it before 29 Jan 2027 except in an emergency, because the demo must stay online.

### 10. What only the owner can do

Owner steps done or decided by 17 Nov 2026: O1 (Neon), photo limit, profiles in git, region, public service, App Check by the owner, no custom domain, filled profile,
Blaze with a $10 alert (the answers in `requirements.md`, "Decisions").

| # | Owner step | When | Why only the owner | What Kiro needs back |
|---|---|---|---|---|
| O3a | Create in Neon: a role for the app, databases `contentbu` and `contentbu_check` in branch `production` | before 3.3 | an external account | host name and database names, never the password |
| O3b | Run `deploy/check_database.py` on `contentbu_check` (runbook, "Check the provider"), then delete that database | task 3.3 | the URL is typed at the owner's prompt | the PostgreSQL version and "ok" |
| O8 | `gcloud auth login` and `firebase login` on this machine (**never** `gcloud config set`) | before task 7 | personal logins | "logged in" |
| O2 | Link the existing billing account to project `contentbu-73210` (upgrades Firebase to Blaze) | task 7.1 | payment method | "billing linked" |
| O2b | After linking: open Google AI Studio, import the project, read the Gemini API tier and any prepayment, set a spend cap | task 7.1 | console | what AI Studio says (tier, prepayment) |
| O6 | Create the budget alert: $10 a month, thresholds 50%, 90%, 100%, filtered to `contentbu-73210` | task 7.6 | billing admin | "created" |
| O7 | Set the spending limit in the Nebius console | task 7.6 | Nebius account | "set" |
| O4 | Create secrets `contentbu-nebius-api-key` and `contentbu-database-url` and their first versions from stdin | task 7.4 | secret values | "secrets exist" |
| O5 | Firebase console: register the web app, create the reCAPTCHA v3 site key, register it in App Check, fill `firebase-config.local.json` with `"provider": "recaptcha-v3"` and the site key | task 6.3 and 7 | console | "local file ready" |
| O9 | Put the filled Master of the Fixes profile and a copy of `industry.py` in a private folder (layout in the runbook) | task 9.2 | real data | "folder ready" |
| O10 | Run the seed commands and `python -m agentbu.token issue` against production | task 9.2 and 9.3 | production URL and real files | the business ids (not tokens) |
| O11 | The manual check after the first Release (Requirement 9.3) | task 9.6 | a real token | the result |
| O13 | During judging: set min instances to 1 and back to 0 (commands in the runbook) | judging weeks | the owner's decision and billing | none |

Everything else (scripts, `firebase.json`, role bindings with the owner's login, log exclusion, deploys, smoke check) Kiro does with the owner's `gcloud` and `firebase`
sessions, always with `--project contentbu-73210` spelled out.

## Correctness properties (tests)

Property-based where the input varies; the others are examples. No test calls Google Cloud, Firebase, Nebius or the Production_Database.

- **D1 (Hypothesis):** for any generated production environment map, `deploy/check_config.py` rejects it exactly when `MCP_ALLOWED_HOSTS` is empty or contains `*`, when `CORS_ALLOWED_ORIGINS` contains `*`, or when a `PUBLIC_DEMO_BUSINESS_IDS` entry is not a UUID. (Requirements 6.2 to 6.4.)
- **D2 (Hypothesis):** for any text containing a token-shaped string (`cbt_<32 hex>_<64 hex>`) or a `/mcp/<segment>` path, the redaction function removes the secret from what the production entry point's log handlers write. Extends the existing redaction tests to the entry point used in the image. (Requirement 6.6.)
- **D3 (example, plus a property):** the secret scanner flags a database URL that carries a password and a `cbt_` token in a temporary tree, ignores `.env.example` and placeholders, never prints the value, and finds nothing in the repository. (Requirement 3.4.)
- **D4 (example):** the Dockerfile and `.dockerignore` exclude the paths of Requirement 1.3: the test parses `.dockerignore` and checks each pattern, and checks that the Dockerfile has no `COPY` of `.env`, `.kiro`, `.local` or `apps/contentbu/web`.
- **D5 (example):** `firebase.json` has the three sites `agentbu`, `contentbu`, `supportbu`; only `contentbu` has the `/api/**` and `/mcp/**` rewrites to `contentbu-api` in `us-west1`, with the SPA fallback last; every site ignores `firebase-config*.json`, source maps and dotfiles; the cache rules name files the build produces.
- **D6 (example):** the built `deploy/public` has no file named `firebase-config.local.json`, no `.map` file, and no `"provider":"debug"` (the check script, run on a temporary fixture and on the real output in task 9).
- **D7 (example):** `python -m agentbu.seed` exits non-zero with a message naming the file for the shipped profile that holds `TODO(owner)` markers (no flag; the refusal already exists), the two public demo profiles validate, and a private folder with a copied `industry.py` seeds like the repository. Seeding twice makes no new rows (the existing idempotence test).
- **D8 (example, existing suites):** the full backend, web and private-capture suites pass after tasks 2 to 6.

## Risks

| Risk | Effect | Handling |
|---|---|---|
| Apps folder not found in the installed image | the Service cannot load style packs | `AGENTBU_INDUSTRIES_DIR` and `CONTENTBU_INDUSTRIES_DIR`; task 4 proves it before any deploy |
| Generation takes more than 60 s through Hosting | the PWA sees a 504 | task 9 measures; fallback: direct `run.app` URL for generation with CORS |
| Neon pooled endpoint with asyncpg | prepared statement errors | use the direct host; confirmed in task 3 |
| Free database fills with photos | writes fail | photos are stored at about 0.3 to 1 MB each (about 1,000 photos per GB); watch the Neon storage figure |
| MCP secret in Cloud Run request logs | secret stored in Cloud Logging | exclusion filter and proof (task 7) |
| Free tiers already used by `contabu-prod` on the same billing account | a few cents a month more | the worst-case column in section 9 |
| MCP host check sees the `run.app` host, not the public name | MCP calls through Hosting fail with 421 | `MCP_ALLOWED_HOSTS` holds the `run.app` name; task 9 proves a real call |
| Blaze moves Gemini to the paid tier | calls are billed; prepayment may be asked | spend cap in AI Studio; section "Billing and the Gemini Developer API" |
| Cold start of Cloud Run plus a sleeping free database | the first request after idle takes several seconds | accepted; the PWA already shows loading states; during judging the owner sets `min-instances 1` by hand ($0.43 a day) |
| Budget alert only notifies | surprise bill | the limiting controls in section 9 |
