# ContentBu backend (skeleton-core)

FastAPI + SQLAlchemy 2 (async) + PostgreSQL. Python 3.14.

## Configuration

Settings live in `contentbu/config.py` (`Settings`, pydantic-settings). Values come from environment variables.
An optional `.env` file in this folder is also read (resolved relative to the package, not the working directory).
Real environment variables override `.env`. Copy `.env.example` to `.env` to start; `.env` is gitignored.
Never commit secrets.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | yes | none | Async SQLAlchemy URL, e.g. `postgresql+asyncpg://user:pass@localhost:5432/contentbu` |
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

The style pack is per business (`businesses.style_pack`); there is no global style-pack variable.

## Tests

```
pytest
```

Unit tests do not depend on `.env`. Database tests need `TEST_DATABASE_URL` (environment or `.env`) and create their own
schema: the session fixture runs `alembic -x db=test downgrade base` + `upgrade head` first and `downgrade base` at the end
(in a subprocess, since `env.py` uses `asyncio.run`). No manual migration step; the test database must be disposable.

## Migrations (Alembic)

Config is `alembic.ini` (script location `alembic/`). `alembic/env.py` uses the async engine (`asyncpg`) and
`Base.metadata` from `contentbu.models`. It only reads database URLs, so `NEBIUS_API_KEY` is not needed.
Run from this folder (`skeleton/backend/`).

URL resolution, first match wins: `-x url=...`, `-x db=test` (`TEST_DATABASE_URL`), `ALEMBIC_DATABASE_URL`, `DATABASE_URL`.

```
alembic upgrade head                  # apply to DATABASE_URL (canonical way to change the schema)
alembic -x db=test upgrade head       # apply to TEST_DATABASE_URL
alembic -x db=test downgrade base     # drop everything
alembic -x db=test check              # fail if models drift from the migrations
alembic -x db=test revision --autogenerate -m "message"   # new migration; review it by hand
alembic upgrade head --sql            # print SQL without connecting
```

The initial migration is `alembic/versions/0001_initial.py`.

## Access tokens, rate limits and logs (capture spec)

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
hash. There are no owner accounts, so you manage tokens from the command line (run from `skeleton/backend/`):

```
python -m contentbu.token issue  --business <uuid> --label mcp|extension|pwa   # prints the token once
python -m contentbu.token list   --business <uuid>     # label, created, last used, status; never the value
python -m contentbu.token revoke --token-id <uuid>     # revokes that one token; the others keep working
```

Each token may take at most 30 captures and 30 generations per sliding hour (`RATE_LIMIT_*_PER_HOUR`); editing a
post counts as a generation. Over the limit the API answers `429` with `Retry-After`, and the MCP tool returns the
same message as a tool error. The counters live in the database, so they hold across instances.

Logs: the app writes its own access log (method, path, status, duration) and redacts token-shaped strings and
everything after `/mcp/` in every log record. Run uvicorn with `--no-access-log` (its own access line prints the
path before redaction; `create_default_app` also silences it):

```
uvicorn contentbu.api.app:create_default_app --factory --port 8001 --no-access-log
```

Caveat that code cannot fix: on Cloud Run, Google's own request log records the full URL, including
`/mcp/<token>`. That log lives in your Google Cloud project, not in this repository. The `mcp` token can only save
captures for one business, is rate limited, and can be revoked alone, so a leak is contained. The fix, if it ever
matters, is OAuth for the connector.

## Extension capture route (hybrid-capture)

`POST /api/extension/captures` takes a note from private capture (`skeleton/private-capture/`). No business in the path: the
`extension` token decides it, and the token's label fixes `source_type = extension`. Body (JSON, unknown fields are `422`, so
`owner_override` is refused):

```
{"content": "...", "source_url": "https://...", "source_title": "...", "sources": [], "origin_app": ""}
```

The answer has the same shape as the PWA route (`201` with the idea, or `200` with `discarded_count`; there is no owner override on
this channel). Captures share the token's hourly capture budget.

- **Issue a token** (run from `skeleton/backend/`; it is printed once, keep it out of the repository):
  `python -m contentbu.token issue --business <uuid> --label extension`
- **Allow the hosted page's origin** with the setting `CORS_ALLOWED_ORIGINS` (comma-separated origins, for example the page's
  `https://<project>.web.app` address) in the service's environment. Empty means no cross-origin access.

## Publishing and businesses on a device (publishing spec)
- `POST /api/businesses/{id}/posts/{post_id}/post` marks an approved post as posted. Optional body `{"url": "https://..."}`: the public link
  of the published post. It must be `https`, with no credentials and no port but 443, on one of the network's `post_domains` (declared by the
  style pack); anything else is `422` and nothing changes. A post that fails a rule check is refused with `409`, even if it was approved before.
  The answer carries `posted_at` and `posted_url`.
- A pack's network declares `open_url` (where the owner posts), `text_param` (the query parameter that takes prefilled text, empty when the
  network documents none) and `post_domains`; `GET /networks` and `GET /app` return them. `GET /app` also returns `business_name`.
- `GET /api/me` (a `pwa` token, any other label is `403`) returns `{id, name, industry}` of the token's business and nothing else. The PWA uses
  it to learn which business a pasted token belongs to.
- `GET /api/demo-businesses` is open and returns `[{id, name}]` for the ids in `PUBLIC_DEMO_BUSINESS_IDS` (comma-separated UUIDs, default empty,
  so nothing is listed). An entry that is not a UUID stops the start-up, naming the setting and not the value.
- Migration `0007` adds `content_posts.posted_at` and `posted_url`.

## Manual check: Claude custom connector (capture spec)

The MCP endpoint is `https://<host>/mcp/<token>` with a token labeled `mcp`. It needs the real database, the seeded
business and a real `NEBIUS_API_KEY`, so you see a real idea. `cloudflared` must be installed
(https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/).

1. Seed the business and issue an `mcp` token (the seed prints `... id=<uuid>`):
   ```
   python -m contentbu.seed --industry professional-services --business contabu
   python -m contentbu.token issue --business <uuid> --label mcp
   ```
2. A quick tunnel's host name changes on every run, so tell the MCP host check to accept any host for this test only
   (put it in `skeleton/backend/.env`, which is gitignored): `MCP_ALLOWED_HOSTS=*`. For a fixed public name, list it
   instead (`MCP_ALLOWED_HOSTS=api.example.com`).
3. Make sure nothing else uses port 8001 (an old backend may still be running), then start the backend:
   ```
   uvicorn contentbu.api.app:create_default_app --factory --port 8001 --no-access-log
   ```
4. In a second terminal start the tunnel and copy the printed `https://<random>.trycloudflare.com` address:
   ```
   cloudflared tunnel --url http://localhost:8001
   ```
5. In Claude (web): Settings, Connectors, add a custom connector with the URL
   `https://<random>.trycloudflare.com/mcp/<token>` and no authentication.
6. In a chat ask a ContaBu-relevant question, then say "save this for content". Check that the tool is called, that
   Claude looked up and sent source links (the description asks it to), and that the Idea Board shows an idea. Say it
   again with a personal sentence and check that it is discarded. Ask Claude to save something without looking
   anything up and check that the result says the figures can't be published until a source is added.
7. Record the result in `docs/kiro-log.md`. The quick-tunnel URL is public and temporary: anyone with the full URL
   can call the tool. Revoke the token afterwards with `python -m contentbu.token revoke --token-id <id>`.

## Capture origin, trust and the date (capture spec)

Every capture stores where it came from: `source_type` (`manual`, `mcp`, `extension`), `source_url`, `source_title`,
`origin_app`, `captured_at` and `sources` (a list of `{url, title}`; the first entry is `source_url`/`source_title`).
Only `http`/`https` links are accepted.

`verified` says whether the owner can vouch for the capture. It is true for manual captures and for `mcp`/`extension`
captures that carry at least one source link. It is false for a capture with no link and for a search query (a query
is a topic, not evidence). A claim that cites an unverified capture does not cover its numbers, so a post that uses
them stays non-compliant and cannot be approved until the owner edits them out or adds a source. A claim that cites a
search-query capture is dropped.

An idea may only contain numbers that its capture (or its source link titles) contains. When the idea generator
invents one, it is asked once more; after a second miss the idea becomes the capture's first line (80 characters at
most) with an empty summary.

The idea and generation prompts include today's date in the business time zone. The zone is a profile field
(`timezone`, optional in `profile.json`, an IANA name, default `America/Los_Angeles`).
