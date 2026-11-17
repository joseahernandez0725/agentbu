# Deployment runbook (`deploy/`)

How ContentBu runs online: Cloud Run (backend, `us-west1`), Neon (PostgreSQL), Secret Manager (two secrets) and Firebase Hosting
(three sites). Spec: `.kiro/specs/deployment/`. **This file is written in steps: the sections below cover what exists after tasks 1 to 6
(everything local). The Google Cloud setup, the release script and the full owner-step table are added in tasks 7 and 8.**

Project id: `contentbu-73210` (display name AgentBu). Region: `us-west1`.

## Safety rules (every command, every task)

1. **The owner's default gcloud project is `contabu-prod`, a different product.** Every `gcloud` and `firebase` command in this
   repository passes the project explicitly: `--project contentbu-73210`. Nobody runs `gcloud config set` or changes the default
   project or account. `firebase` commands also pass `--project contentbu-73210`.
2. **No secret value is printed, logged or written to a file in the repository.** The database URL and the Nebius key go to Secret
   Manager from stdin, in a command the owner runs (task 7). The scripts here print the kind of a problem, never the value.
3. Nothing in this folder is run against the production database except the seed and token commands the owner runs (task 9).

## What is in this folder

| File | What it does |
|---|---|
| `backend.Dockerfile`, `../.dockerignore`, `../.gcloudignore`, `cloudbuild.yaml` | The backend image and how Cloud Build builds it |
| `service.env.yaml` | Non-secret settings of the Cloud Run service |
| `check_config.py` | Checks `service.env.yaml` (`--release` is stricter) |
| `scan_secrets.py` | Looks for secret-shaped strings and `.env` files in the repository |
| `check_database.py` | The owner's check of a database provider on a throwaway database |
| `build_static.sh`, `check_static.py`, `sites/` | Assemble and check the three Hosting folders under `deploy/public/` |
| `../firebase.json`, `../.firebaserc` | Hosting config: sites `agentbu`, `contentbu`, `supportbu` |

Local checks (no Google Cloud involved):

```
python3 deploy/check_config.py            # the settings file
python3 deploy/scan_secrets.py            # the repository
deploy/build_static.sh                    # builds both web apps, assembles deploy/public/, runs check_static.py
```

## Database: Neon (free plan)

The backend needs one thing: `DATABASE_URL`, a SQLAlchemy async URL with the `postgresql+asyncpg://` scheme. Nothing in the code
knows the provider.

| | Neon free plan (chosen) |
|---|---|
| Project, branch | project `agentbu`, AWS US West 2 (Oregon), branch `production` |
| Connection | the **direct** host (no `-pooler` in the name), `ssl=require` |
| URL form | `postgresql+asyncpg://ROLE:PASSWORD@ep-NAME-ID.us-west-2.aws.neon.tech/contentbu?ssl=require` |
| Cloud Run change | none (public internet, TLS) |
| Idle | compute suspends after 5 minutes without queries; the first query after that takes a few hundred milliseconds; `pool_pre_ping` already handles the dropped connection |
| Storage | 1 GB per project, no overage billing: writes fail above it |
| Compute | 100 CU-hours per month; when used up, the database is suspended until the next month |
| History | 6 hours of instant restore; take a manual snapshot (1 allowed) before risky changes |
| Cost | $0 |

Source: [Neon free plan limits](https://neon.com/faqs/free-plan-limits-and-quotas), checked 17 Nov 2026.

### Turn the string Neon shows into the URL the backend needs

Neon's console shows `postgresql://ROLE:PASSWORD@HOST/DB?sslmode=require&channel_binding=require`. asyncpg does not know `sslmode` or
`channel_binding`, so change three things:

1. scheme `postgresql://` becomes `postgresql+asyncpg://`;
2. `sslmode=require` becomes `ssl=require`;
3. delete `&channel_binding=require`.

Use the connection string **without** the pooler (turn the "Connection pooling" switch off in the dialog). Neon's pooler is PgBouncer in
transaction mode and breaks asyncpg's prepared statements.

Create a role for the app (not the project owner role) and two databases in the `production` branch: `contentbu` (production) and, for
the check below, `contentbu_check` (deleted afterwards). Never reuse the test database; `TEST_DATABASE_URL` is never set in production.

### Check the provider (task 3.3): the owner runs this once

`check_database.py` refuses any database whose name does not end in `_check`, so it cannot touch production. The URL is typed at the
shell prompt (nothing is echoed or saved) and the script never prints it.

```
cd agentbu/backend
read -rs CHECK_DATABASE_URL && export CHECK_DATABASE_URL     # paste the contentbu_check URL in the asyncpg form, Enter
python ../../deploy/check_database.py                         # URL form, server version, TLS, prepared statements, 1 MiB bytea
ALEMBIC_DATABASE_URL="$CHECK_DATABASE_URL" alembic upgrade head
python ../../deploy/check_database.py --after-migrate         # tables and migration head
unset CHECK_DATABASE_URL
```

Then delete the `contentbu_check` database in the Neon console. Tell Kiro the PostgreSQL version the script printed and "ok".

### Photos

Every uploaded photo is decoded and re-encoded by `sanitize_photo` (`agentbu/media/images.py`) before it is stored: JPEG, quality 85,
at most **2048 px on the long edge**, no metadata. `submit_photo_capture` calls it before the bytes reach `DbPhotoStore`. A stored photo is
about 0.3 to 1 MB, so the 1 GB Neon cap holds roughly 1,000 photos. `PHOTO_MAX_BYTES` (10 MiB) limits the **upload**, not the stored size, and
stays as it is.

### Switching provider later

Only the secret and the Cloud Run connection flag change; no code.

1. `pg_dump --format=custom --no-owner "$OLD_URL_WITHOUT_ASYNCPG" > backup.dump` (a normal `postgresql://` URL, typed at the prompt as above).
2. Create the new database, run `alembic upgrade head` on it, then `pg_restore --data-only --no-owner -d "$NEW_URL_WITHOUT_ASYNCPG" backup.dump`.
3. Add a new version of the `contentbu-database-url` secret, deploy a revision that points to it, check, disable the old version.
4. For Cloud SQL add `--add-cloudsql-instances contentbu-73210:us-west1:INSTANCE` to the service and the migration job, give the runtime account
   `roles/cloudsql.client`, and use `postgresql+asyncpg://ROLE:PASSWORD@/contentbu?host=/cloudsql/contentbu-73210:us-west1:INSTANCE`.

## Backend image

`backend.Dockerfile` builds from the repository root (`docker build -f deploy/backend.Dockerfile .`, or Cloud Build with `cloudbuild.yaml`).
Two stages: the first installs `agentbu` and `contentbu` (no `dev` extra) into a prefix, the second copies only that prefix, the migration
files and both `industries` folders. No `businesses/` folder, `.env`, test, or web app is in the image (`.dockerignore` and a test enforce it).
It runs as user `10001`.

Measured on 17 Nov 2026 with a rebuild of the same layout (Docker is not installed on the owner's machine, so this was a venv and a
folder layout, not `docker build`; the real build runs on Cloud Build in task 9):

| Measure | Result |
|---|---|
| Installed packages | about 149 MB |
| Start to first answer (laptop, warm disk) | 2.4 s |
| Resident memory after start | about 143 MB |
| Largest accepted photo (40,000,000 px, rotated) through `sanitize_photo` | peak about 479 MiB, 1.6 s |

The photo path decodes on the event loop, so two uploads do not overlap inside one instance. At 479 MiB the peak is too close to a 512 MiB
limit, so the service uses **1 GiB** (1 vCPU).

### Service settings (task 9 applies them)

`--min-instances 0 --max-instances 2 --cpu 1 --memory 1Gi --concurrency 20 --timeout 300 --cpu-boost --region us-west1`, request-based
billing (the default), `--allow-unauthenticated`. Startup CPU boost gives the container extra CPU while it starts and for 10 seconds after
([Cloud Run: set CPU limits](https://docs.cloud.google.com/run/docs/configuring/services/cpu)); the image is small and compiled at build
time so a cold start stays short.

### Judging weeks: keep one instance warm (the owner runs this by hand)

Switch on before judging starts:

```
gcloud run services update contentbu-api --project contentbu-73210 --region us-west1 --min-instances 1
```

Switch off afterwards (the undo):

```
gcloud run services update contentbu-api --project contentbu-73210 --region us-west1 --min-instances 0
```

An idle warm instance of 1 vCPU and 1 GiB is billed at the idle rate: (1 x $0.0000025 + 1 x $0.0000025) per second, about **$0.43 a day**
($13 for a 30-day month) before any free-tier credit. That is more than the $10 monthly budget alert, so the alert will fire if the instance stays
warm for more than about three weeks. Rates: [Cloud Run pricing](https://cloud.google.com/run/pricing), checked 17 Nov 2026. A release
(`gcloud run deploy` without `--min-instances`) keeps the value that is set.

## Hosting: three sites

| Site id | Address | Content |
|---|---|---|
| `contentbu` | `https://contentbu.web.app` | the PWA, `/private-capture/`, and `/api/**` and `/mcp/**` forwarded to Cloud Run `contentbu-api` |
| `agentbu` | `https://agentbu.web.app` | a one-page landing in English and Spanish |
| `supportbu` | `https://supportbu.web.app` | a "coming soon" page |

A site id must be a valid host label, at most 30 characters, and unique across all of Firebase, so `agentbu` or `supportbu` may already be taken
([Firebase Hosting: multiple sites](https://firebase.google.com/docs/hosting/multisites)). Creating sites is part of task 7. The project keeps its
default site `contentbu-73210.web.app`, which cannot be deleted.

**Host header and the MCP check.** Firebase Hosting forwards a rewritten request to Cloud Run with the `run.app` name in `Host` and the public name in
`X-Forwarded-Host`. The MCP SDK checks `Host`, so `MCP_ALLOWED_HOSTS` must hold the service's `run.app` host name (task 9 reads it from the deployed
service), not `contentbu.web.app`. The secret path still authenticates every call. Task 9 proves it with a real `/mcp/<secret>` call through Hosting.

**Build.** `deploy/build_static.sh` builds both web apps and assembles `deploy/public/{contentbu,agentbu,supportbu}`. It needs the owner's
`apps/contentbu/private-capture/firebase-config.local.json` (git-ignored) with the production Firebase web config and
`"appCheck": {"provider": "recaptcha-v3", "siteKey": "<reCAPTCHA v3 site key>"}`. With `"provider": "debug"` the final check
(`check_static.py`) fails on purpose, so a debug build cannot be deployed. The PWA is built with `VITE_BUSINESS_ID` empty, so no id from a local
`.env` is baked in.

## Seeding the real businesses (task 9, the owner runs it)

ContaBu's profile is in the repository (`agentbu/industries/professional-services/businesses/contabu/`) and is public. The repository's Master of the
Fixes file keeps its `TODO(owner)` markers on purpose (a test checks it), and `python -m agentbu.seed` refuses any profile that still has one. The
filled-in profile lives in a folder **outside the repository**. It needs the industry's own `industry.py` next to it, because the seed validates the rule
data against it:

```
<PRIVATE>/industries/construction/industry.py                                  (a copy of agentbu/industries/construction/industry.py)
<PRIVATE>/industries/construction/businesses/master-of-the-fixes/profile.json   (the filled-in file)
```

Then, from `apps/contentbu/backend`, with the production URL typed at the prompt for this command only:

```
read -rs DATABASE_URL && export DATABASE_URL
export AGENTBU_ENV_FILE=/dev/null NEBIUS_API_KEY=not-used-by-the-seed
AGENTBU_INDUSTRIES_DIR=<PRIVATE>/industries python -m agentbu.seed --industry construction --business master-of-the-fixes
python -m agentbu.seed --industry professional-services --business contabu
python -m agentbu.seed --industry construction --business demo-home-repairs
unset DATABASE_URL AGENTBU_ENV_FILE NEBIUS_API_KEY
```

`NEBIUS_API_KEY` is set to a dummy because the base's settings class requires the variable even though the seed never calls Nebius, and
`AGENTBU_ENV_FILE=/dev/null` keeps a local `.env` from being read. The same two lines apply to `python -m agentbu.token issue`. The seed is idempotent: running it again updates the same rows. The public demo list is ContaBu and Demo Home Repairs (a fictional contractor with an
example license number `0000000`). The ids are printed by the seed and go into `PUBLIC_DEMO_BUSINESS_IDS`.

## Not written yet

Google Cloud setup (task 7), the release script, smoke check, rollback, secret rotation, "stop everything", the cost-per-service command and the
table of owner steps (task 8).
