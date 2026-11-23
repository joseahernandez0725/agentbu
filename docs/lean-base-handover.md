# lean-base: handover note for Team A

Nothing under `deploy/` (the Dockerfile, `release.sh`, `check_database.py`, `firebase.json`, `cloudbuild.yaml`) was edited by this work,
as agreed. This note says what the release will need. It grows as the plan advances; this is the state at Checkpoint 3 (tasks 1 to 16).

## 1. Migration `0008` (the next release)

- **`0008_owner_handoffs_public_access`** is the base's own revision, on the same linear chain after `0007`. By the coordination rule the
  first branch merged into `main` takes `0008`, and this one merges first. **Please confirm the number**; if it changes, only the
  file name, `revision` and `down_revision` change.
- It is **additive**: two new tables (`owner_handoffs`, `public_rate_events`) and one new column with a server default
  (`business_profiles.public_info`, JSONB, default `{}`). No `DROP`, `RENAME` or `stamp`. Compatible with `0007`, so the running service
  keeps working while the job runs. The downgrade drops only what `0008` created.
- The chain still has **one head**, so the existing job (`alembic ... upgrade head`) is enough. Nothing in `deploy/` changes for `0008`.
- `0001` to `0007` are untouched (a test compares their SHA-256). Production's `0007` rows are not touched by anything here.
- Model-only alignment found on the way: `business_profiles.default_languages` has `server_default '[]'` in the database (revision
  `0005`) but the model left it out, so `alembic check` reported a pending change on a correct database. The model now declares the
  default. No DDL changes.

## 2. New settings (all optional; all fail closed)

| Setting | Secret | What it does |
|---|---|---|
| `PUBLIC_BUSINESS_IDS` | no | Business ids public routes may serve. Empty: none |
| **`PUBLIC_IP_HASH_KEY`** | **yes, Secret Manager** | Key of the hash that stands for an address in the public limits. Empty: public routes answer 503 |
| `PUBLIC_APP_CHECK` | no | `required` (default) or `off` (refused at start unless the database is local) |
| **`FIREBASE_PROJECT_NUMBER`** | no | The Firebase project number whose App Check tokens are accepted (`iss`, `aud`). Empty: public routes closed |
| `PUBLIC_PER_IP_PER_HOUR`, `PUBLIC_PER_BUSINESS_PER_HOUR` | no | `30`, `300` |
| `PUBLIC_TRUSTED_PROXY_HOPS` | no | `1`. Which hop of `X-Forwarded-For` is the visitor, counted from the end (section 3b) |
| `NEBIUS_PUBLIC_DAILY_COST_CAP_USD` | no | `0.25`; calls for strangers are capped apart from the owner's own use |
| **`JUDGES_CODE_HASHES`** | **yes, Secret Manager** | Comma-separated SHA-256 hashes (hex) of the judges' codes. **Only the hash**; the code goes in the Devpost form and is never in the repository. Empty: every request is demo |
| `NEBIUS_JUDGES_DAILY_COST_CAP_USD`, `JUDGES_GUESSES_PER_HOUR` | no | `0.5`, `10` |

Until `PUBLIC_IP_HASH_KEY` and `FIREBASE_PROJECT_NUMBER` are set, **no public route is open** and nothing changes for the owner's routes. Demo mode
of the first app (a business in `PUBLIC_DEMO_BUSINESS_IDS` shows a post generated earlier without the code) is active as soon as the code
is deployed, because it only needs `PUBLIC_DEMO_BUSINESS_IDS`, which already exists.

## 3. The App Check verifier (accepted after Checkpoint 1)

- **New dependency of the base:** `PyJWT[crypto]>=2.10` (PyJWT and `cryptography`) in `agentbu/backend/pyproject.toml`. The image
  installs it with the package, so the Dockerfile needs no change. Versions on this computer: PyJWT 2.15.1, cryptography 50.0.2 (the
  same ones the ContentBu venv already had through `mcp`).
- **New setting: `FIREBASE_PROJECT_NUMBER`** (not a secret; digits only). The Firebase project **number**, not its id: the token's
  `iss` must be `https://firebaseappcheck.googleapis.com/<number>` and its `aud` must contain `projects/<number>`. Empty: no gate,
  so public routes answer 503.
- `agentbu/tools/app_check.py` fetches the keys from `https://firebaseappcheck.googleapis.com/v1/jwks` (outbound HTTPS from Cloud Run),
  caches them for at most 6 hours (Firebase's limit), refetches on an unknown `kid` at most once a minute, and accepts only RS256 with
  type JWT. Keys that cannot be fetched close the route for that request (503); a bad token is a 401.

## 3b. The client address behind Firebase Hosting (`PUBLIC_TRUSTED_PROXY_HOPS`)

The per-address limits and the judges' guess limit key on `client_ip` (`agentbu/tools/public.py`). Until now it was the **last** hop
of `X-Forwarded-For`, which is right for Cloud Run alone. Cloud Run's request logs show that requests that come through
`contentbu.web.app` arrive from a Google address, and Firebase Hosting adds hops to the header, so the last hop is probably Hosting's
own server: every visitor would then share one per-address limit. This has not been measured on the real service.

- **Setting:** `PUBLIC_TRUSTED_PROXY_HOPS` (int, at least 1, default **1**, today's behaviour). The client is the hop that many places
  from the end of `X-Forwarded-For`; with fewer hops than that, the first hop; with no header, the socket address.
- **Trade-off:** with a value above 1, a request sent straight to the `run.app` address can put any address in the hops before the last
  one, so it chooses the key of its own per-address limit. App Check is still required on every public route, and a valid token is
  what such a sender cannot make, but the per-address limit is then no stronger than that gate on that path. With the default of 1 the
  last hop is always the platform's own and cannot be forged.
- **How to choose the value:** the first public call of each process writes one log event, logger `agentbu.public`:
  `public.proxy_shape forwarded_hops=<n> headers_present=<names>`. It holds the number of hops and the names (never the values) of
  those of `fastly-client-ip`, `x-fah-client-ip`, `x-appengine-user-ip` and `x-forwarded-for` that arrived. After the first release,
  read it in Cloud Logging from a call made through `contentbu.web.app` and from one made straight to `run.app`, then set the value
  (probably 2 if the Hosting call shows one more hop than the direct call). Until then the default stays.
- It applies to every public route and to SupportBu's handoff limits, which use the same function.

## 4. The move of the first app's code (tasks 11 to 16): what changes for the release

**Nothing in the database.** The six tables of the first app (`ideas`, `idea_captures`, `content_posts`, `claims`, `advisory_flags`,
`owner_edits`) stay exactly as `0001` to `0007` created them; only the Python code that declares them moved into the app's package, on
the same `Base`. Proved on the test database before and after: the metadata equals a snapshot taken before the move, `alembic check`
at the head reports no new operations, `upgrade head` on an empty database creates exactly the tables, columns, constraints, indexes and
foreign keys it created before, and a database at `0007` differs from the models only by what `0008` adds.

What to know for the release job:

- **Run Alembic where the apps are installed.** `agentbu/backend/alembic/env.py` now loads every installed app before reading the
  metadata. The image installs the apps, so the job is unaffected. In a base-only environment `alembic check` and autogenerate are
  refused with a message (upgrade and downgrade still work).
- **`python -m agentbu.migrate`** now exists: the same arguments as `alembic` (without `-c`), over the base chain plus each installed
  app's branch folder (the plugin's `migrations_dir`). No app has a revision of its own yet, so `alembic ... upgrade head` stays correct
  for this release. Once an app adds one:
  - the job must run `python -m agentbu.migrate ... upgrade heads` instead of `alembic ... upgrade head` (two heads make `head` fail);
  - `release.sh` line 86 prints `alembic heads | head -1`, the first head only;
  - `check_database.py` runs `upgrade head`.
  The image needs no new `COPY` (an app's branch is inside its installed package).
- **Deleting a business that has posts** (a script or a support task, never the app itself): one `DELETE FROM businesses` fails with
  `fk_claims_source_capture_id_captures` while a post's claim cites one of its captures (`claims.source_capture_id` has no
  `ON DELETE`, since `0001`). Delete the business's `content_posts` first; their claims, flags and edits cascade, then the business
  cascades the rest. Measured on the test database (`apps/contentbu/backend/tests/test_business_delete_cascade.py`). This was already
  true before the move; the move only made it visible.

## 4b. Limits of several apps

`create_default_app` now combines the limits every installed app offers (`agentbu.plugin.combine_limits`) instead of using only the
first app's. With one app nothing changes. With two apps, a shared limit set to different values by the two apps stops the start,
naming the limit and the apps (never the value).

## 5. CORS is one list

`CORS_ALLOWED_ORIGINS` applies to every route, including the owner's. A public page on its own origin (a later app) needs that origin in
the list, which then also applies to the owner routes. Public routes ignore `Authorization` either way.

## 5b. The demo brand: one build variable (task 18)

The PWA reads an optional **build-time** variable, `VITE_DEMO_BRANDS`: a JSON object from a demo business's id to its folder name (see
`apps/contentbu/web/README.md`). Without it nothing changes. There is no database column and no API field for the brand, so no
revision and no change to `AppSetupOut` or the OpenAPI snapshot. If the public demo should show the demo business's brand, set the
variable where the web bundle is built, with the real id of the deployed demo business. `deploy/build_static.sh` already blanks
`VITE_BUSINESS_ID` so a local `.env` cannot reach the production bundle; the same care applies to `VITE_DEMO_BRANDS`. `deploy/` was not
edited by this task. Ids are not secrets (the demo list is public), but never put a real business's id in the map.

## 6. The startup site

`deploy/sites/agentbu/index.html` and `es/index.html` were edited (the skeleton wording and the "Build your agent on AgentBu" section;
"and, soon, its money" removed). The developer guide link is a `TODO(owner)` comment: the public repository URL is not in the repository.
