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
