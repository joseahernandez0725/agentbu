# AgentBu backend (the base)

The shared backend of the AgentBu base: per-business data model and repository, access tokens and rate limits, the
deterministic checks and the honesty validator, the industry loader, profiles and business facts, photo handling, log
redaction, and the FastAPI application factory that apps register on. FastAPI + SQLAlchemy 2 (async) + PostgreSQL.
Python 3.14. It imports no app: apps depend on it, never the other way round.

Apps are installed beside it and found at start-up through the entry-point group `agentbu.apps`
(`agentbu/plugin.py`). With no app installed the server starts and has no `/api` routes. The apps of this repository
are in `../../apps/`.

## Install and run the base suite

```
python3.14 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
```

The base suite needs only this package; it is the proof that the base does not depend on an app.

## Configuration

Settings live in `agentbu/config.py` (`Settings`, pydantic-settings). Values come from environment variables. An
optional settings file is also read: the file named by `AGENTBU_ENV_FILE`, otherwise `.env` in the **working
directory** (every command below runs from a backend folder). If no file is found, an error says exactly where it
looked and why. Real environment variables override the file. Copy `.env.example` to `.env` to start; `.env` is
gitignored. Never commit secrets.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | yes | none | Async SQLAlchemy URL, e.g. `postgresql+asyncpg://user:pass@localhost:5432/dbname` |
| `TEST_DATABASE_URL` | tests only | none | Separate database that tests may wipe. DB tests skip with "TEST_DATABASE_URL not set" when missing |
| `NEBIUS_API_KEY` | yes | none | Nebius Token Factory API key |
| `NEBIUS_BASE_URL` | no | `https://api.tokenfactory.nebius.com/v1/` | OpenAI-compatible endpoint |
| `NEBIUS_TEXT_MODEL` | no | `nvidia/nemotron-3-super-120b-a12b` | Text generation |
| `NEBIUS_FAST_MODEL` | no | `nvidia/Nemotron-3_5-Lightning` | Classification and idea generation |
| `NEBIUS_REVIEW_MODEL` | no | value of `NEBIUS_FAST_MODEL` | LLM advisory review |
| `NEBIUS_TIMEOUT_S` | no | `30` | Per-call timeout in seconds |
| `NEBIUS_REASONING_BY_PURPOSE` | no | `{"classification":false,"idea":false,"llm_review":false,"generation":true}` | JSON map purpose → reasoning on/off. Off sends `extra_body={"chat_template_kwargs": {"enable_thinking": False}}` (about 0.4 s instead of 2.3 s on Nebius, same answer). A purpose not listed keeps reasoning on |
| `NEBIUS_MODEL_RATES` | no | see below | JSON map `model_id -> {input_per_1k, output_per_1k}` (USD per 1K tokens) for cost estimation |

Default `NEBIUS_MODEL_RATES`:

| Model | Input | Output | Per 1K tokens (in / out) |
|---|---|---|---|
| `nvidia/nemotron-3-super-120b-a12b` | $0.30 / 1M | $0.90 / 1M | 0.0003 / 0.0009 |
| `nvidia/Nemotron-3_5-Lightning` | $0.06 / 1M | $0.24 / 1M | 0.00006 / 0.00024 |

Example override:

```
NEBIUS_MODEL_RATES={"my/model":{"input_per_1k":0.001,"output_per_1k":0.002}}
```


Public access and the judges' code (`agentbu/tools/public.py`; all fail closed):

| Variable | Default | Purpose |
|---|---|---|
| `PUBLIC_BUSINESS_IDS` | empty | Comma-separated business ids that public routes may serve; any other id is a 404 |
| `PUBLIC_IP_HASH_KEY` | empty | **Secret.** Key of the hash that stands for an address in the limits. Empty: public routes answer 503 |
| `PUBLIC_APP_CHECK` | `required` | `required`: no App Check gate configured means closed. `off` is refused at start unless the database is local |
| `FIREBASE_PROJECT_NUMBER` | empty | The Firebase project number whose App Check tokens public routes accept (RS256, keys from `https://firebaseappcheck.googleapis.com/v1/jwks`, cached up to 6 h). Empty: no gate, closed |
| `PUBLIC_PER_IP_PER_HOUR` / `PUBLIC_PER_BUSINESS_PER_HOUR` | `30` / `300` | Sliding-hour limits of public routes |
| `PUBLIC_TRUSTED_PROXY_HOPS` | `1` | The client address is the hop of `X-Forwarded-For` this many places from the end (1: the last hop; 2 behind Firebase Hosting). Fewer hops: the first; none: the socket address |
| `NEBIUS_PUBLIC_DAILY_COST_CAP_USD` | `0.25` | Daily cap on Nebius calls made for strangers, on top of `NEBIUS_DAILY_COST_CAP_USD` |
| `JUDGES_CODE_HASHES` | empty | **Secret.** Comma-separated SHA-256 hashes (hex) of the judges' codes. Never the code; without a hash every request is demo |
| `NEBIUS_JUDGES_DAILY_COST_CAP_USD` | `0.5` | Daily cap on live work done with a judges' code |
| `JUDGES_GUESSES_PER_HOUR` | `10` | Wrong codes per address per hour, then 429 |

Other base variables: `RATE_LIMIT_CAPTURES_PER_HOUR` and `RATE_LIMIT_GENERATIONS_PER_HOUR` (30 each),
`CORS_ALLOWED_ORIGINS` (comma-separated, empty: none), `PHOTO_STORE` (`db`), `PHOTO_MAX_BYTES` (10485760),
`PHOTO_MAX_PIXELS` (40000000), `PHOTO_NOTE_MAX_CHARS` (2000), `AGENTBU_ENV_FILE`, `AGENTBU_INDUSTRIES_DIR` (see
below). An app adds its own variables in its own README.

## Industries

`../industries/<industry>/` holds what a business in a trade has, shared by every app: `industry.py` (rule data
fields and their validators, required lines, languages, trade terms), `businesses/<business>/profile.json` and a
README. The loader (`agentbu/style/loader.py`) finds the folder through, first match wins: the argument,
`AGENTBU_INDUSTRIES_DIR`, the legacy `CONTENTBU_APPS_DIR` (read for now; a warning names the new variable, never the
value), then the repository's `agentbu/industries`. A business points at its industry through `businesses.style_pack`.

Seed a business (needs only the industry half, no app):

```
python -m agentbu.seed --industry professional-services --business contabu
python -m agentbu.seed --industry professional-services        # every business of the industry
python -m agentbu.seed --industry construction --industries-dir /path/to/private/industries
```

## Tests

```
pytest
```

Unit tests do not depend on `.env`. Database tests need `TEST_DATABASE_URL` (environment or the settings file) and create their own
schema: the session fixture runs `alembic -x db=test downgrade base` + `upgrade head` first and `downgrade base` at the end
(in a subprocess, since `env.py` uses `asyncio.run`). No manual migration step; the test database must be disposable.

## Migrations (Alembic)

Config is `alembic.ini` (script location `alembic/`). `alembic/env.py` uses the async engine (`asyncpg`) and
`Base.metadata` from `agentbu.models`. It only reads database URLs, so `NEBIUS_API_KEY` is not needed.
Run from the backend folder that holds your settings file (an app's, for example `apps/<app>/backend`), pointing at this
folder's `alembic.ini`; or from this folder with `AGENTBU_ENV_FILE` or the variables in the environment.

URL resolution, first match wins: `-x url=...`, `-x db=test` (`TEST_DATABASE_URL`), `ALEMBIC_DATABASE_URL`, `DATABASE_URL`.

```
alembic -c ../../agentbu/backend/alembic.ini upgrade head                  # apply to DATABASE_URL (canonical way to change the schema)
alembic -x db=test upgrade head       # apply to TEST_DATABASE_URL
alembic -x db=test downgrade base     # drop everything
alembic -x db=test check              # fail if models drift from the migrations
alembic -x db=test revision --autogenerate -m "message"   # new migration; review it by hand
alembic upgrade head --sql            # print SQL without connecting
```

The initial migration is `alembic/versions/0001_initial.py`.

Migration `0009_transactions` adds the `transactions` table (additive): one row per business and Row_Key, with date, direction,
share in cents and a cleaned description. The route `POST /api/transactions` (token label `extension`, the business comes from the
token, at most 500 rows, the capture rate budget) validates each row with `agentbu/privacy.py`, refuses the whole request with a
generic 422 if one row holds a private item, and stores replace-not-add by Row_Key.

Migrations are one chain for the database every app shares. The tests' schema fixture runs them from this folder.

## Access tokens, rate limits and logs 

Every endpoint that writes data or spends Nebius calls needs a token of the business:
`Authorization: Bearer <token>`. Read endpoints (`GET`) stay open for the public demo. Tokens have a label that
limits what they can do:

| Label | May call |
|---|---|
| `pwa` | every protected REST route (captures, add a source, generate, edit, approve, mark posted, reject, profile update) |
| `extension` | `POST /api/extension/captures` (private capture and, later, the browser extension) |
| `mcp` | the MCP endpoint only |

A missing, malformed, unknown or revoked token is `401` (always the same body), a token used outside its label is
`403`, a token of another business is `404`. Tokens are generated with 256 random bits and stored only as a SHA-256
hash. There are no owner accounts, so you manage tokens from the command line (run from a backend folder):

```
python -m agentbu.token issue  --business <uuid> --label mcp|extension|pwa   # prints the token once
python -m agentbu.token list   --business <uuid>     # label, created, last used, status; never the value
python -m agentbu.token revoke --token-id <uuid>     # revokes that one token; the others keep working
```

Each token may take at most 30 captures and 30 generations per sliding hour (`RATE_LIMIT_*_PER_HOUR`); editing a
post counts as a generation. Over the limit the API answers `429` with `Retry-After`, and the MCP tool returns the
same message as a tool error. The counters live in the database, so they hold across instances.

Logs: the app writes its own access log (method, path, status, duration) and redacts token-shaped strings and
everything after `/mcp/` in every log record. Run uvicorn with `--no-access-log` (its own access line prints the
path before redaction; `create_default_app` also silences it):

```
uvicorn agentbu.api.app:create_default_app --factory --port <port> --no-access-log
```

Caveat that code cannot fix: on Cloud Run, Google's own request log records the full URL, including
`/mcp/<token>`. That log lives in your Google Cloud project, not in this repository. The `mcp` token can only save
captures for one business, is rate limited, and can be revoked alone, so a leak is contained. The fix, if it ever
matters, is OAuth for the connector.

