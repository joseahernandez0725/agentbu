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

## Manual check: Claude custom connector (capture spec, MCP spike)

TEMPORARY. This exercises `save_for_content` behind `/mcp/<token>` with one shared spike token. It is replaced by
per-business tokens in capture task 6. The spike needs the real database, the seeded ContaBu business and a real
`NEBIUS_API_KEY`, so you see a real idea.

Prerequisites: PostgreSQL running with `DATABASE_URL` migrated (`alembic upgrade head`), ContaBu seeded
(`python -m contentbu.seed --industry professional-services --business contabu`), and `cloudflared` installed
(it is not installed on this machine yet; see https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/).

1. Generate a spike token and find the ContaBu business id (re-running the seed is idempotent and prints
   `... id=<uuid>`):
   ```
   python -c "import secrets; print('cbt_spike_' + secrets.token_hex(32))"
   python -m contentbu.seed --industry professional-services --business contabu
   ```
   Put both in `skeleton/backend/.env` (gitignored; never commit them):
   ```
   SPIKE_MCP_TOKEN=<the token>
   SPIKE_BUSINESS_ID=<the ContaBu business id>
   ```
2. Make sure nothing else uses port 8001 (a previous backend may still be running there), then start the backend:
   ```
   uvicorn contentbu.api.app:create_default_app --factory --port 8001 --no-access-log
   ```
   `--no-access-log` matters: uvicorn's own access line would print the secret path.
3. In a second terminal start the tunnel and copy the printed `https://<random>.trycloudflare.com` address:
   ```
   cloudflared tunnel --url http://localhost:8001
   ```
4. In Claude (web): Settings, Connectors, add a custom connector with the URL
   `https://<random>.trycloudflare.com/mcp/<SPIKE_MCP_TOKEN>` and no authentication.
5. In a chat ask a ContaBu-relevant question (for example about quarterly estimated taxes), then say
   "save this for content". Check that the tool is offered and called, and that the Idea Board shows a new idea.
   Repeat with a personal sentence (for example "my kid's birthday party") and check that it is discarded.
6. Note and paste into `docs/kiro-log.md`: what Claude showed when adding the connector (any warning or auth prompt),
   whether it asked permission before calling the tool, how many source links it sent (the spike's tool result ends
   with "(spike: N source link(s) received, origin_app=...)"), how the tool result read, and any error.

The quick-tunnel URL is public and temporary: anyone with the full URL can call the tool. To revoke the spike token
stop the backend and remove `SPIKE_MCP_TOKEN` from `.env` (without it the `/mcp` endpoint does not exist).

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
