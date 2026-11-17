> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Design Document — capture

## Overview

This spec adds two capture channels (a remote **MCP connector** and a **Chrome extension**), gives every capture its
**origin**, shows that origin on the Idea Board and in the Post View, and introduces **per-channel API tokens** with a
**per-token rate limit**. The design adds channels and provenance around the pipeline that skeleton-core already built.
It does not add a second path into memory.

Three rules drive every decision:

- **One pipeline.** MCP, extension and PWA all end in `submit_capture`. Classification, the privacy boundary and idea
  generation are not duplicated anywhere.
- **The channel is decided by the token, never by the client.** The label of the token (`mcp`, `extension`, `pwa`)
  fixes `source_type`. A client cannot claim to be the PWA to get the owner override.
- **Nothing sensitive in logs.** Token values, captured content, URLs and titles never reach a log line we control.

Facts about the existing code this design builds on (read from the repository):

- `submit_capture(deps, business_id, content, owner_override)` hard-codes `source_type="manual"`.
- `captures` has `CHECK (source_type = 'manual')`, which migration `0003` replaces.
- Routes are thin, `get_repo` raises 404 for an unknown business, errors are mapped in `api/app.py`.
- There is no authentication, no CORS, no lifespan handler, and no logging configuration yet.
- `idea_generator.py` already sends `"source_url": ""` and `captured_at` as placeholders to its prompt.
- The web `ideaOrigin(idea)` builds the provenance line today ("From what you captured on [date] about …").
- Installed: Python 3.14.4, FastAPI 0.162, Starlette 1.10, uvicorn 0.54. The `mcp` SDK is at 2.3.0 on PyPI.

## Architecture

```mermaid
flowchart LR
    subgraph Clients
        CG["ChatGPT / Claude<br/>custom connector"]
        EXT["Chrome extension (MV3)"]
        PWA["PWA"]
    end
    subgraph Backend["FastAPI app"]
        LOG["AccessLog + redaction<br/>(outermost ASGI)"]
        GW["McpGateway (ASGI)<br/>/mcp/&lt;token&gt;  /mcp"]
        MCP["MCP server<br/>save_for_content"]
        REST["REST routes /api/..."]
        AUTH["Auth dependency<br/>token → (business, label)"]
        RL["RateLimiter<br/>(DB, per token)"]
        SUB["submit_capture<br/>(+ CaptureOrigin)"]
    end
    DB[("PostgreSQL<br/>api_tokens, rate_events,<br/>captures + origin")]
    CG -->|"streamable HTTP"| LOG
    EXT -->|"Bearer"| LOG
    PWA -->|"Bearer"| LOG
    LOG --> GW --> MCP
    LOG --> REST
    MCP --> AUTH
    REST --> AUTH
    AUTH --> RL --> SUB --> DB
    AUTH --> DB
    RL --> DB
```

The request order is fixed everywhere: **authenticate (401) → scope by label (403) → business match (404) → rate limit
(429) → validate input (422) → pipeline**. Nothing before the rate-limit step calls Nebius, and the unauthenticated
paths reveal nothing about which businesses or tokens exist.

### New and changed modules (`skeleton/backend/contentbu/`)

| Path | New/changed | Purpose |
|---|---|---|
| `auth/tokens.py` | new | Token format, hashing, issue, verify, label scopes |
| `auth/deps.py` | new | FastAPI dependencies: `authenticate`, `require(label_set)`, `AuthContext` |
| `auth/ratelimit.py` | new | `RateLimiter` over `rate_events`, sliding hour per token and kind |
| `token.py` | new | CLI: `python -m contentbu.token issue \| list \| revoke` |
| `mcp_server/server.py` | new | `save_for_content` tool, built on the `mcp` SDK |
| `mcp_server/gateway.py` | new | ASGI gateway: token from path or header, then forward to the MCP app |
| `logging_redaction.py` | new | Redaction filter, access-log middleware |
| `services/capture.py` | changed | `CaptureOrigin`, override rule enforced in the service |
| `origin.py` | new | Pure origin logic: `CaptureOrigin`, `normalize_origin`, `is_search_query`, `compute_verified`. Top level (not under `services/`) because the repository imports it and `services/` imports the repository |
| `services/idea_guard.py` | new | Pure idea number guard and fallback idea |
| `timeutil.py` | new | `today_in(timezone, now)` for the prompts |
| `repository.py` | changed | `add_capture` stores origin; `TokenRepository` (global by design, see below) |
| `models.py`, `schemas.py` | changed | Capture origin columns, `ApiToken`, `RateEvent`, claim source in `ClaimOut` |
| `api/routes.py`, `api/app.py` | changed | Protected routes, extension routes, CORS, MCP gateway, error mapping |
| `config.py` | changed | Rate limits, caps, CORS and MCP host settings |

New top-level pieces: `skeleton/extension/` (the Chrome extension) and, in `skeleton/web/src/`, `provenance.ts`,
`safeUrl.ts`, a settings screen for the PWA token, and API client changes.

## Data model

### Captures: origin columns (migration `0003`)

| Column | Type | Rule |
|---|---|---|
| `source_type` | VARCHAR | `CHECK IN ('manual','mcp','extension')`; replaces `source_type_manual` |
| `source_url` | TEXT NOT NULL DEFAULT '' | `CHECK (source_url = '' OR source_url ~ '^https?://')` |
| `source_title` | TEXT NOT NULL DEFAULT '' | |
| `origin_app` | VARCHAR NOT NULL DEFAULT '' | free text (`ChatGPT`, `Claude`, `Google`, a site name) |
| `captured_at` | TIMESTAMPTZ NOT NULL | the client's time, clamped to now (see below) |
| `sources` | JSONB NOT NULL DEFAULT '[]' | list of `{url, title}`; first entry equals `source_url` / `source_title` |
| `verified` | BOOLEAN NOT NULL DEFAULT true | `manual` → true; `mcp`/`extension` → true only with at least one source link; a search-query capture → false (see "Unverified captures") |

Migration `0003` also adds `business_profiles.timezone` (VARCHAR NOT NULL DEFAULT `'America/Los_Angeles'`), validated as
an IANA zone in `ProfileFields` and optional in `profile.json`.

Migration steps (so existing rows stay valid): add `captured_at` nullable → `UPDATE captures SET captured_at =
created_at` → set `NOT NULL`; add the other columns with defaults; drop the old CHECK and add the new ones. Downgrade
restores `source_type_manual` after deleting nothing (rows with other types make the downgrade fail loudly, which is
the safe behavior).

The `CHECK` on the URL is defense in depth. The real validation is in `origin.py`, so the same code runs for
REST, MCP and tests.

### `api_tokens`

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | public part of the token |
| `business_id` | UUID FK, indexed | the one business this token acts on |
| `label` | VARCHAR | `CHECK IN ('mcp','extension','pwa')` |
| `token_hash` | CHAR(64) | SHA-256 of the secret part, hex |
| `created_at` | TIMESTAMPTZ | |
| `last_used_at` | TIMESTAMPTZ NULL | updated at most once per minute per token |
| `revoked_at` | TIMESTAMPTZ NULL | set by `revoke`; a revoked token never authenticates again |

**Token format:** `cbt_<id as 32 hex>_<secret as 64 hex>`. The secret is `secrets.token_bytes(32)` (256 bits, well
above the 128-bit minimum). Both parts are hex, so there is no separator ambiguity and the token is safe in a URL path.

**Verification:** parse the token, load the row by `id`, compute `sha256(secret)`, and compare to `token_hash` with
`hmac.compare_digest`. The row is looked up by the public id, so the secret comparison is a fixed-length constant-time
compare and the lookup does not branch on secret bytes. SHA-256 (not a slow hash) is right here because the secret is
256 random bits; there is nothing to brute-force.

A malformed token, an unknown id, a wrong secret and a revoked token all produce the same `401` body, so the response
does not tell which case it was.

### `rate_events`

| Column | Type | Notes |
|---|---|---|
| `id` | BIGSERIAL PK | |
| `token_id` | UUID FK → `api_tokens`, indexed with `kind, created_at` | |
| `kind` | VARCHAR | `CHECK IN ('capture','generation')` |
| `created_at` | TIMESTAMPTZ DEFAULT now() | database clock |

Rows older than two hours are deleted opportunistically inside the same transaction that writes a new event, so the
table stays small without a background job.

### Business scoping and the token repository

Skeleton-core rule: every repository method takes `business_id` and filters by it. Token lookup is the one place where
that cannot hold, because the token is what **tells** us the business. So tokens live in a separate
`TokenRepository` that is explicit about it:

- `get_by_id(token_id)` is global (needed to resolve a business) and returns only the row.
- Every other method (`list_for_business`, `issue`, `revoke`) takes `business_id`.
- Nothing outside `auth/` and the CLI imports `TokenRepository`; the pipeline only ever receives the resulting
  `business_id`.

## Authentication

### Dependencies

```python
@dataclass(frozen=True)
class AuthContext:
    token_id: UUID
    business_id: UUID
    label: Literal["mcp", "extension", "pwa"]

# One dependency per route family. Order of checks is the order in the Architecture section.
def require_business_token(*labels): ...   # routes with {business_id} in the path
def require_extension_token(): ...         # /api/extension/... (business comes from the token)
```

- Read from `Authorization: Bearer <token>` only (REST). No token in query strings.
- Registered with `dependencies=[Depends(...)]` on each protected route so it runs **before** `get_repo`. This is what
  makes an unknown business with no token answer `401`, not `404`. A test pins the order.
- After success, `last_used_at` is updated if it is more than a minute old.
- For routes with `{business_id}` in the path: if `ctx.business_id != business_id` → `404 Not found` (same body as an
  unknown business). If the label is not allowed → `403`.

### Label scopes

| Label | May call |
|---|---|
| `mcp` | `/mcp/<token>` and `/mcp` only |
| `extension` | `POST /api/extension/captures`, `GET /api/extension/topics` |
| `pwa` | every protected REST route (captures, generate, edit, approve, post, reject, profile update) |

### Protected and open routes

| Route | Protection | Rate kind |
|---|---|---|
| `POST /api/businesses/{id}/captures` | `pwa` | capture |
| `POST /api/extension/captures` | `extension` | capture |
| `GET /api/extension/topics` | `extension` | none (no Nebius, no write) |
| MCP `save_for_content` | `mcp` | capture |
| `POST .../ideas/{iid}/generate` | `pwa` | generation |
| `PUT .../posts/{pid}` (edit; re-runs the LLM review) | `pwa` | generation |
| `POST .../posts/{pid}/approve`, `.../post`, `POST .../ideas/{iid}/reject` | `pwa` | none |
| `PUT .../profile` | `pwa` | none |
| every `GET` (business, profile, captures, discarded-count, ideas, posts, networks, nebius-logs) | open | none |

`GET /api/extension/topics` returns `{"topics": [...]}` only, never the rest of the profile.

### Error contract (added to `api/app.py`)

| Case | Status | Body |
|---|---|---|
| Missing, malformed, unknown, wrong-secret or revoked token | 401 | `{"detail": "Missing or invalid access token."}` + `WWW-Authenticate: Bearer` |
| Valid token, wrong label for the route | 403 | `{"detail": "This access token cannot be used here."}` |
| Valid token for another business | 404 | `{"detail": "Not found"}` |
| Rate limit | 429 | `{"detail": "...", "limit": "captures"\|"generations", "retry_after_s": N}` + `Retry-After` |
| Override requested on a non-manual capture | 422 | `{"detail": "Owner override is only available for manual captures."}` |
| Invalid input (URL scheme, caps) | 422 | field errors **without** the submitted value |

The default FastAPI 422 echoes the rejected input (`detail[].input`). For a 20,000-character capture that would copy the
owner's content into error bodies, and into any logger that records them. A custom `RequestValidationError` handler
returns `loc` and `msg` only.

## Rate limiting

`RateLimiter.check(token_id, kind, now=None)`:

1. `SELECT ... FROM api_tokens WHERE id = :id FOR UPDATE`. This serializes concurrent requests of one token, so the
   count-then-insert below cannot race past the limit across Cloud Run instances.
2. Count `rate_events` of this `token_id` and `kind` with `created_at > now - 1 hour`.
3. If the count is at or above the limit → raise `RateLimitExceeded(kind, retry_after)` where `retry_after =
   oldest_event_in_window + 1h - now`. Nothing is inserted.
4. Otherwise insert an event, delete rows older than two hours, and **commit** (releasing the lock) before any Nebius
   call.

`now` defaults to the database clock; tests pass an explicit time to exercise the sliding window without sleeping.

Counting rules (from the requirements): a capture counts when it is accepted for processing, so a capture later
discarded as personal still counts. A generation counts for `generate` and for `edit`. Counting happens before the
work, so a Nebius failure after acceptance still spent a slot. That is deliberate: a retry loop against a failing
upstream must not be free.

Limits come from `Settings`: `RATE_LIMIT_CAPTURES_PER_HOUR=30`, `RATE_LIMIT_GENERATIONS_PER_HOUR=30`.

## Capture pipeline changes

### `CaptureOrigin` and `submit_capture`

```python
@dataclass(frozen=True)
class CaptureOrigin:
    source_type: Literal["manual", "mcp", "extension"] = "manual"
    source_url: str = ""
    source_title: str = ""
    origin_app: str = ""
    captured_at: dt.datetime | None = None          # None -> now
    sources: tuple[SourceLink, ...] = ()            # SourceLink(url, title)

async def submit_capture(deps, business_id, content, owner_override=False,
                         origin: CaptureOrigin = CaptureOrigin(), *, now=None) -> CaptureSubmitOut
```

Rules enforced **inside the service**, so no caller can bypass them:

1. `owner_override and origin.source_type != "manual"` → raise `OverrideNotAllowedError` (mapped to 422).
2. `normalize_origin(origin, now)` (pure, in `origin.py`):
   - accepts only `http`/`https` URLs with a host, no embedded credentials, length ≤ 2048; any other scheme raises
     `InvalidOriginError`;
   - clamps a future `captured_at` to `now`;
   - enforces the first-source invariant: if `sources` is non-empty, `source_url` and `source_title` are copied from
     `sources[0]`; if only `source_url` is given, `sources = [{url, title}]`; so `sources[0].url == source_url` always;
   - enforces the caps: `content` ≤ 20,000 characters and `len(sources)` ≤ 10 (`CAPTURE_MAX_*` in settings).
3. Classification runs as today, unless `owner_override` (manual only).
4. If discarded: increment the counter, return `CaptureSubmitOut(discarded_count, override_available=
   origin.source_type == "manual")`. **No origin field, URL, title or content is stored or returned.**
5. If kept: `add_capture` with the normalized origin, then the idea generator, as today.

The classifier receives the content only. It does not receive the URL or title, so a URL cannot talk the classifier
into a decision, and nothing extra is sent to Nebius.

### Idea generation and the Generator see the sources

- `idea_generator.py`: replace the placeholders with real `source_url`, `source_title`, `origin_app`, `captured_at`.
- `components/generator.py` and `generation.j2`: each capture in the payload carries `source_url`, `source_title` and
  `sources`. The prompt tells the model to attribute with `source_capture_id` as before. **The honesty rule does not
  change:** a claim still must map to an existing capture, and the deterministic claim resolver is untouched.

### Search queries are topics of interest, not research

A passive search capture holds only the query the owner typed. It contains no facts, so it cannot be a source for a
claim. The design makes that explicit in three places, and the last one is deterministic:

1. **Detection (pure, shared).** `origin.py` exposes `is_search_query(origin) -> bool`: true when
   `source_type = "extension"` and `origin_app` is a known search engine (`Google` first). It is the same predicate the
   provenance line uses to say "searched" (decision 3), so the two never disagree. It errs toward treating a capture as
   a query: wrongly treating a research page as a query only makes the idea less specific, while the reverse could let
   a bare query pass as evidence.
2. **Idea generation.** `IdeaGenerator.generate` receives `kind: "search_query" | "research"` in its context. For
   `search_query`, `idea.j2` instructs the model: the idea says **what to research** ("Look up the new
   quarterly-deadline guidance for contractors"); the title and summary must **not state facts, figures, dates or
   amounts**. A deterministic guard then runs on the result: any digit sequence in the idea's title or summary that does
   not appear in the query itself is caught by the idea number guard below, which applies to every capture. The guard is
   code, not a prompt request, so a model that ignores the instruction still cannot put a number on the board.
3. **Generation.** The generator payload marks each capture with `kind`. `resolve_claims` gets one more deterministic
   rule: a claim whose `source_capture_id` points at a `search_query` capture is **dropped** with the reason "a search
   query is a topic, not a source". The idea can still be turned into a post, but with no claims every number in the
   text is uncovered, so `NumberCoverageCheck` marks the draft non-compliant and the Approve gate (skeleton-core 12.4)
   stays closed until the owner adds real research. This reuses the existing checks; no new rule type is introduced.

The `kind` is derived from stored origin fields when needed (`is_search_query`), not stored as a new column.

### Unverified captures (changed after the Claude connector check)

A real check showed that a model answering from memory saves with no source links. Such a capture must not be able to
cover a number in a post.

- **Where `verified` is set.** `origin.compute_verified(origin)`: `manual` → true; `is_search_query` → false;
  otherwise `bool(sources)`. `submit_capture` stores it with the capture.
- **Claims carry it.** `RetainedClaim` gets `verified: bool = True`. `resolve_claims_detailed(raw, valid_ids, *,
  unverified_ids, query_ids)` returns `(retained, dropped_with_reason)`; `resolve_claims` stays as a wrapper with the old
  return shape. `generate_content` and `edit_post` read the per-capture trust from
  `MemoryRepository.get_capture_trust(business_id)` (a dict of `CaptureTrust(verified, search_query)`), so the check never
  trusts the model about it.
- **`NumberCoverageCheck`** builds its `covered` set only from claims with `verified = true`. When a number is uncovered
  but appears in a claim from an unverified capture, the failed check's `data` gains
  `"unverified_numbers": [...]` (absent otherwise, so existing failed-check payloads are unchanged), and the reason
  text says so. The Approve gate (skeleton-core 12.4) is therefore unchanged and closed.
- **API.** `ClaimOut.source` is a `ClaimSourceOut` (capture id, origin fields, `sources`, `verified`). The Post View
  renders "From a capture with no source: its figures can't be published until you add one" for `verified = false`.
- **Adding a source later.** `POST /api/businesses/{id}/captures/{capture_id}/sources` (`pwa` token) validates the links
  with the same origin rules, appends them, copies the first link to `source_url`/`source_title` when empty, sets
  `verified = true` (never for a search-query capture), and re-runs the deterministic checks of the draft and approved
  posts that cite the capture, in the same transaction. This is what "adds a source" means in the Approve message.
- **Prompt.** `generation.j2` marks each capture `[no source]` or `[search query: a topic, not a source]` and says that
  figures from the first kind will be flagged and the second kind must not be cited.

### Idea number guard (every capture) and the date

- `services/idea_guard.py`: `invented_numbers(idea, texts)` returns digit sequences (`\d+`, compared verbatim, as in
  `NumberCoverageCheck`) of the idea's title and summary that appear in none of `texts`. `texts` is the capture's content
  and its source link titles (URLs are not included: a publication number inside a URL is not text the owner read).
  `fallback_idea(capture, kind)` returns the first non-empty line of the capture clipped to 80 characters and an empty
  summary, prefixed with "Research: " for a search query.
- `submit_capture` calls the idea generator; if `invented_numbers` is not empty it calls it once more with
  `avoid_numbers=<those numbers>`; if that also fails it stores `fallback_idea`. The guard lives in the service, so it
  applies to fakes and to every channel, and it is not a prompt request.
- **Date.** `timeutil.today_in(timezone, now)` renders, for example, "Sunday, November 8, 2026". `NebiusIdeaGenerator`
  and `NebiusGenerator` take a clock (default: UTC now) and pass `today` and `timezone` to the prompts. The prompts say
  to use the date only to judge what is timely and not to write the date or the year unless a capture contains it.
  `BusinessContext` carries the zone; the generator reads it from the profile.

### REST schemas

```python
class SourceLinkIn(ApiModel):  url: AnyHttpUrl-like str; title: str = ""   # max 300 chars

class CaptureSubmitIn(ApiModel):           # PWA: POST /api/businesses/{id}/captures
    content: str = Field(min_length=1, max_length=20_000)
    owner_override: bool = False
    source_url: str = ""; source_title: str = ""
    sources: list[SourceLinkIn] = Field(default_factory=list, max_length=10)
    # no source_type, no origin_app: the token decides the channel

class ExtensionCaptureIn(ApiModel):        # POST /api/extension/captures
    model_config = ConfigDict(extra="forbid")   # an owner_override field is a 422
    content: str = Field(min_length=1, max_length=20_000)
    source_url: str; source_title: str = ""; origin_app: str = ""
    captured_at: dt.datetime | None = None
    passive: bool = False                       # informational for tests, not stored

class CaptureOut:  + source_type, source_url, source_title, origin_app, captured_at, sources
class ClaimOut:    + source: ClaimSourceOut | None   # origin of the claim's capture
class ClaimSourceOut: capture_id, source_type, source_url, source_title, origin_app, captured_at, sources
```

`ClaimOut.source` is filled by loading the capture with the claim (a read-only relationship `Claim.capture`, eager
loaded in `get_post` / `list_posts`). The Post View needs no extra request per claim.

## MCP connector

### Server

Built with the official `mcp` SDK (2.x `MCPServer`, the successor of `FastMCP`), run **stateless** with JSON responses:
`streamable_http_app(stateless_http=True, json_response=True, streamable_http_path="/mcp")`. Stateless means no
session affinity is needed on Cloud Run, and each request carries its own auth. The version is pinned exactly in
`pyproject.toml`; the first implementation task verifies the exact import paths and options against the installed
version, because the 1.x to 2.x rename may differ from what I describe here.

One tool:

```python
@mcp.tool(name="save_for_content", description=SAVE_DESCRIPTION)
async def save_for_content(content: str, sources: list[SourceItem] | None = None,
                           origin_app: str | None = None) -> str: ...
```

`SAVE_DESCRIPTION` tells the model to call the tool only when the owner asks to save something, to look up and cite
its sources first (with its search tools when it has them), to put the research in `content`, and to include every link
it actually used in `sources`. Without links the capture is unverified, and the result says so: "Saved, but without
sources: its figures can't be published until you add one." There is no business parameter and no override
parameter.

Handler flow:

1. Read the `AuthContext` from a `ContextVar` set by the gateway (below).
2. Validate caps with Pydantic (content ≤ 20,000, sources ≤ 10); an exceeded cap returns a tool error that names it.
3. `RateLimiter.check(token_id, "capture")`. On `RateLimitExceeded`, return a tool error with the same plain message as
   the REST `429`.
4. Call `submit_capture(..., origin=CaptureOrigin("mcp", origin_app=..., sources=..., captured_at=now))`.
5. Return one plain sentence: "Saved. It became an idea: <title>." or "That looked personal, so it was not saved." On a
   discard the text never repeats the content. A Nebius failure returns "The save did not complete. Try again."
   and stores nothing (the classifier runs before any write; if the idea generator fails after the write, the existing
   skeleton-core behavior applies: the capture is kept and no idea is created, and the message says so honestly:
   "Saved, but the idea could not be created yet.").

### Gateway: how the token reaches the tool

The MCP app is a Starlette sub-application. Mounting it at `/mcp` would not let us read a path parameter, so the
gateway is a small ASGI app in front of it, installed as middleware on the FastAPI app:

```python
class McpGateway:
    async def __call__(self, scope, receive, send):
        path = scope["path"]
        if not (path == "/mcp" or path.startswith("/mcp/")): return await self.app(scope, receive, send)
        token = token_from_path(path) or token_from_bearer(scope)     # both present and different -> 401
        ctx = await authenticate(token, allowed_labels={"mcp"})        # 401 / 403 written here
        scope2 = {**scope, "path": "/mcp", "raw_path": b"/mcp"}        # downstream never sees the token
        _current_auth.set(ctx)
        await mcp_asgi(scope2, receive, send)
```

Properties of this approach:

- Authentication happens **before** any MCP parsing, so a bad token never reaches the tool and never costs a Nebius call.
- The token is stripped from the path before it reaches the SDK, so nothing in the SDK can log it.
- `/mcp` with a bearer header is accepted for clients that support headers; two different tokens in one request are
  refused.
- The FastAPI app starts the SDK's session manager in a `lifespan` (new in `create_app`), which the SDK requires.
- DNS-rebinding protection of the SDK is configured from `MCP_ALLOWED_HOSTS` (the public hostnames), because behind
  Cloud Run the `Host` header is not `localhost`.

**What I could not verify:** I have not connected a real ChatGPT or Claude client. The path-secret design follows your
statement that those clients support only OAuth or no authentication. The first implementation task connects both for
real over a tunnel before anything else is built on top.

## Log redaction

A token in a URL path is the weakest part of this design, so the logging is explicit:

1. **Outermost ASGI middleware `AccessLog`** writes our only access log. It logs method, **redacted** path, status and
   duration. Path redaction replaces anything matching `cbt_[0-9a-f]{32}_[0-9a-f]{64}` with `[redacted-token]`. Query
   strings are not logged. Request and response bodies are never logged.
2. **uvicorn runs with `--no-access-log`.** Its own access line would print the path before our middleware could
   redact it.
3. **`RedactionFilter`** (a `logging.Filter`) is attached to the root logger and to `uvicorn.*`, `mcp.*`, `httpx` and
   `fastapi` handlers. It applies the same regex to the message and arguments, as defense in depth for exception
   traces or library logs that print a URL.
4. The Nebius call log stores model, tokens, cost, latency, purpose and `business_id`, as today. It never receives a
   token, and capture content is not added to it.
5. Exceptions raised with user content inside (for example a Pydantic error) are not logged with their input; the 422
   handler drops `input` (see Error contract).

**Residual risk, not solvable in code:** Cloud Run writes its own request log with the full request URL, which includes
`/mcp/<token>`. That log lives in the owner's Google Cloud project, not in the public repository, but it does hold the
secret. Mitigations: the `mcp` token can only save captures for one business, it is rate-limited to 30 per hour,
and it is revocable alone with `revoke`. The README will say this plainly. If it matters later, the
fix is OAuth for the connector (a later spec).

## CLI: `python -m contentbu.token`

```
issue  --business <uuid> --label mcp|extension|pwa     prints the token once, then never again
list   --business <uuid>                                label, created, last used, status (active|revoked)
revoke --token-id <uuid>                                revokes that one token
```

- `list` selects only `id, label, created_at, last_used_at, revoked_at`. It never selects `token_hash`, so the hash
  cannot be printed even by mistake.
- `issue` prints the token on stdout with a one-line warning on stderr that it will not be shown again.
- `revoke` is idempotent and takes effect on the next request, because every request reads `revoked_at`.
- Errors (unknown business, bad label) exit non-zero with a plain message.
- No token is ever written to the repository: tests create tokens at run time in the test database, fixtures hold no
  literals, and `.env.example` documents variables without token values.

## Web (PWA) changes

- **Settings screen:** one field for the `pwa` token, stored in `localStorage`. The API client sends
  `Authorization: Bearer` on every non-GET request and never on GET.
- **Errors in plain words:** `401` → "Add your access token in Settings." with a link; `403` → "This token cannot do
  that."; `429` → "You reached the hourly limit for captures/generations. Try again in N minutes." No status
  codes or ids in the UI, as in skeleton-core.
- **`provenance.ts`:** one pure function `provenanceLine(capture, now, locale = "en")`, wording in a `STRINGS` table
  keyed by locale so Spanish is a table addition later.
  - `source_type = mcp` and `origin_app` known → "From what you asked **ChatGPT** on **Tuesday** about “…”".
  - `source_type = extension` and `origin_app` is a search engine (`Google`) → "From what you searched on Google on
    Tuesday about “…”".
  - `source_type = extension`, any other app → "From a page you saved on Tuesday about “…”".
  - `manual`, or no known app → the skeleton-core wording "From what you captured on Nov 3 about “…”".
  - Day: same calendar day → "today"; 1 to 6 days ago → weekday name; older → "Nov 3".
  - "about …": the capture's `source_title` when present, otherwise the content snippet (as today).
  - It reads stored fields only. An app name is printed only when `origin_app` holds it.
  - With several captures: the first, plus "(+N more)", as today.
- **`safeUrl.ts`:** `safeHttpUrl(raw): URL | null` returns a URL only for `http:` and `https:`. The Post View renders a
  link (text = `source_title`, else the host name; `target="_blank" rel="noopener noreferrer"`) only when it returns a
  value. With several links on the capture, the claim shows the first and an "Also from: …" list of the others, so a
  claim built from a capture with three sources is not pinned to link 1 alone.

## Chrome extension (`skeleton/extension/`)

TypeScript, bundled with Vite (multi-entry: background service worker, popup, options, search content script), tested
with vitest + fast-check. Manifest V3.

```
skeleton/extension/
├── manifest.json
├── src/
│   ├── background.ts        service worker: messages, passive pipeline, topic cache, sending
│   ├── popup.ts / popup.html   "Save for content", passive toggle, last result
│   ├── options.ts / options.html   backend URL + extension token
│   ├── content-search.ts    reads the search query on supported search pages, nothing else
│   ├── topicFilter.ts       pure: keywords, matching, throttling decision
│   ├── capture.ts           pure: build payloads (excerpt cap, URL normalization)
│   ├── api.ts               fetch wrapper (token from storage, error mapping)
│   └── messages.ts          result texts in plain words
└── tests/
```

### Manifest

- `permissions`: `storage`, `activeTab`, `scripting`, `alarms`. No `tabs`, no `history`, no `<all_urls>`.
- `content_scripts`: only `https://www.google.com/search*`, running `content-search.ts` (which reads the `q`
  parameter and posts it to the service worker). Google is the first supported engine; others are a one-line addition.
- `"incognito": "not_allowed"`. As a second layer the service worker also drops any message whose `sender.tab.incognito`
  is true.
- No `host_permissions` for the backend. The backend answers CORS for the extension origin (below), so the service
  worker can `fetch` it without a broad permission. A fixed `key` in the manifest gives the extension a stable ID, so
  the allowed origin can be configured.

### Saving the current page or selection (explicit)

1. The owner clicks the action. The popup asks the service worker to capture the active tab.
2. The worker runs `chrome.scripting.executeScript` (allowed by `activeTab`) to read `getSelection().toString()` and
   `document.body.innerText`. Only the result, not the token, is in the page world.
3. `capture.ts` builds the payload: the selection if present (cut at 5,000 characters), otherwise title + URL + the
   first 5,000 characters of visible text. URLs that are not `http(s)` are refused here, in every mode.
4. The worker sends it to `POST /api/extension/captures`. The Topic_Filter is **not** applied: an explicit save is
   always sent and the server classification decides (Req. 6.9).
5. The popup shows the outcome in plain words: saved as an idea, discarded as personal with the count (no override
   button), the rate-limit message, or an error with Retry. The popup keeps the payload in memory for Retry only.

### Passive capture of searches (opt-in)

OFF by default; the popup shows ON/OFF at all times. Pipeline, all inside the browser, in this order:

1. `content-search.ts` extracts only the query `q`. It sends nothing else from the page.
2. Service worker drops it if: passive is off, no token/URL configured, incognito, no cached topics, or the query is
   empty.
3. **Topic_Filter** (`topicFilter.ts`, pure):
   - Topics from the profile are long phrases (for example "Federal and California tax deadlines (quarterly estimated
     taxes, 1099-NEC, payroll filings)"). Each topic is turned into **phrases** (comma and parenthesis separated parts)
     and **keywords** (lowercased, accent-stripped words of 4+ characters, minus an English and Spanish stopword list).
   - A candidate matches a topic if it contains one of its phrases whole, or **two distinct keywords** of that topic.
     One generic word never matches by itself.
   - Empty topic list, or no match → `false`. The function is conservative by construction: it can only say yes after
     positive evidence.
   - This is a coarse first gate, not the privacy boundary. The server classifier is still the boundary, and a query
     that passes the gate but is personal is discarded there and never stored.
4. **Throttle:** at most 10 passive sends per hour (kept below the token's 30-per-hour budget so explicit saves always
   have room), and the same normalized query is not sent twice in 24 hours (a local set of hashes, not the text). On a
   `429`, passive capture pauses until `Retry-After`.
5. Send `content = query`, `source_url` normalized to `https://www.google.com/search?q=<query>` (tracking parameters
   dropped), `source_title`, `origin_app = "Google"`.

A dropped item is not sent, not stored, not queued and not logged. A matched passive item that fails to send is
dropped too (no retry queue), because a queue would keep browsing history in storage.

### Settings, token and topics

- Options page: backend URL (must be `https`, or `http://localhost` for development) and the `extension` token.
  Stored in `chrome.storage.local`, with `setAccessLevel("TRUSTED_CONTEXTS")` so content scripts cannot read it. The
  token is used only in the service worker and popup.
- Nothing is sent until both are set.
- Topics: `GET /api/extension/topics` on startup and every 6 hours (an `alarms` entry), cached with a timestamp. If
  the fetch fails and there is no cache, passive capture sends nothing.

### CORS (backend)

`CORSMiddleware` with `allow_origins` from `CORS_ALLOWED_ORIGINS` (the extension origin
`chrome-extension://<id>` and the PWA origins), `allow_methods=["GET","POST","PUT"]`,
`allow_headers=["Authorization","Content-Type"]`, `allow_credentials=False`. Bearer tokens need no cookies, so
credentials stay off and the wildcard is never combined with them. An empty setting allows no cross-origin access.

### Packaging

`npm run build` writes `dist/` (load unpacked) and `npm run package` zips it. The filtering and payload code is in
pure modules so unit tests run without a browser.

## Configuration additions

| Variable | Default | Meaning |
|---|---|---|
| `RATE_LIMIT_CAPTURES_PER_HOUR` | `30` | per token, sliding hour |
| `RATE_LIMIT_GENERATIONS_PER_HOUR` | `30` | per token; `generate` and `edit` |
| `CAPTURE_MAX_CONTENT_CHARS` | `20000` | REST and MCP |
| `CAPTURE_MAX_SOURCES` | `10` | REST and MCP |
| `CORS_ALLOWED_ORIGINS` | empty | comma-separated origins |
| `MCP_ALLOWED_HOSTS` | empty (localhost only) | public hostnames for the MCP host check |

All documented in the `Settings` docstring, `.env.example` and the backend README.

## Correctness Properties

Numbered `C1`–`C11` to keep them apart from skeleton-core's Properties 1–11. Each runs at least 100 Hypothesis or
fast-check iterations and uses fakes for Nebius.

**C1 — Channel-independent privacy boundary** *(extends Property 1; Requirement 4, Requirement 10)*
For any sequence of captures with any `source_type`, any classification and any `owner_override` flag, no capture
classified `personal` is stored unless it is `manual` with `owner_override = true`; `Discarded_Counter` equals the
number of personal classifications; an override on `mcp` or `extension` raises and stores nothing; and no response for
a discard contains the content, URL or title.
*Code path:* `submit_capture` with `FakeClassifier`/`FakeIdeaGenerator`, real test Postgres.

**C2 — Authentication gate** *(Requirement 7, Requirement 10)*
For any request to a protected route or the MCP endpoint carrying a missing, malformed, unknown, wrong-secret,
revoked, wrong-business or wrong-label token: the status is 401, 404 or 403 as specified, **nothing is stored or
changed, and the fake Nebius client records zero calls**. For any read route, no token is needed. An unknown business
with no token answers 401, not 404.
*Strategy:* generate token variants (truncate, flip a hex digit, swap parts, other business, each label against each
route) through the real ASGI app with `httpx.AsyncClient`.

**C3 — Rate limit window** *(Requirement 9, Requirement 10)*
For any non-decreasing sequence of call times with one token, the number of accepted captures in any sliding hour never
exceeds the limit, same for generations, the two counters do not affect each other, and a rejected call stores nothing
and records zero Nebius calls. `Retry-After` is positive and not more than one hour.
*Strategy:* `RateLimiter.check` with explicit `now`, limits drawn from 1 to 40, plus one HTTP-level test at 30.

**C4 — Origin round trip and URL safety** *(Requirement 1, Requirement 10)*
For any origin fields: a non-`http(s)` or credential-bearing URL is rejected and never stored; accepted values read
back unchanged; `sources[0]` equals `source_url`/`source_title` whenever `sources` is non-empty; a future `captured_at`
is stored as the receive time; omitted fields are stored empty. Serialization of `CaptureOut` and `ClaimOut` round-trips
(extends Property 7).

**C5 — Provenance honesty** *(Requirement 2, Requirement 10)*
For any capture and any "now": the line contains an app name only if `origin_app` equals it; it contains no word
outside the fixed templates, the stored fields and the capture's text; a weekday is shown only for 1 to 6 days ago,
a date for older, and "today" for the same day.
*Web:* vitest + fast-check on `provenanceLine`.

**C6 — Topic filter is conservative** *(Requirement 6, Requirement 10)*
For any topic list and any candidate: an empty topic list never matches; a candidate sharing no phrase and fewer than
two keywords with any topic never matches; a candidate containing a full topic phrase always matches; the result does
not depend on case or accents. The throttle never allows more than 10 passive sends in any hour.
*Extension:* vitest + fast-check on `topicFilter.ts`.

**C7 — Safe source links** *(Requirement 3, Requirement 10)*
For any claim payload, the Post View renders a link only for `http`/`https` URLs, every rendered link has `rel`
containing `noopener noreferrer`, and `javascript:`, `data:` and `file:` URLs are never rendered as links.
*Web:* vitest + fast-check on `safeHttpUrl` and the Post View.

**C9 — Search queries never become evidence** *(search-query rule above; covers the honesty principle for passive capture)*
For any capture that `is_search_query` and any fake model output: the stored idea's title and summary contain no digit
sequence absent from the query; every claim citing that capture is dropped with the stated reason; and a post built from
such an idea is `deterministic_compliant = false` whenever its text contains a number.
*Strategy:* `FakeIdeaGenerator` returns arbitrary titles and summaries with random numbers; `FakeGenerator` returns
claims citing the query capture; real checker and test Postgres.

**C10 — Unverified captures cannot cover numbers** *(Requirement 11, Requirement 10)*
For any set of captures with a random mix of verified and unverified status, any claims citing them, and any post text:
the check is non-compliant iff the post has a digit sequence that no claim citing a verified capture contains; the
`unverified_numbers` data lists exactly the uncovered numbers that appear in unverified claims; marking the capture
verified (adding a source) makes a post that was non-compliant only for that reason compliant after the re-check.
*Strategy:* `NumberCoverageCheck` directly with generated `RetainedClaim`s, plus the generation service with
`FakeGenerator` over real test Postgres for the stored `verified` flags.

**C11 — Idea numbers come from the capture** *(Requirement 12, Requirement 10)*
For any capture (any channel) and any scripted fake idea generator output, including repeated bad output: the stored
idea's title and summary contain no digit sequence absent from the capture's text and source titles; the generator is
called at most twice; a clean first idea is stored unchanged and called once; after two bad ideas the stored title is
the capture's first line (at most 80 characters) and the summary is empty.

**C8 — Secret hygiene** *(Requirement 7, Requirement 10)*
For any issued token: the raw value appears in no captured log record (including the access log for `/mcp/<token>`),
no error body, no `token list` output and no database column (only its hash); `list` output never contains the hash.
*Strategy:* issue tokens, call every route and the MCP path with `caplog` capturing, then search all output for the value.

## Testing Strategy

- **Backend (pytest + Hypothesis):** properties C1–C4 and C8 above, plus examples: migration `0003` on a database with
  existing rows (rows keep `source_type = manual`, `captured_at = created_at`), the CHECK constraints, the order
  "auth before `get_repo`", 429 body and header, CORS preflight for the extension origin, the 422 handler drops input.
- **MCP:** an in-process test with the SDK client over an ASGI transport: `tools/list` shows exactly
  `save_for_content`; a call with a valid `mcp` token creates a capture with `source_type = mcp`; wrong-label and
  revoked tokens are refused; the tool result for a discard does not repeat the content. A **manual end-to-end check**
  with real ChatGPT and Claude over a tunnel is a task of its own, because no automated test can prove client
  behavior.
- **Extension (vitest + fast-check):** C6, payload building (excerpt cap 5,000, URL normalization, `http(s)` only),
  settings gating (nothing sent without token), incognito drop, and plain-language result messages.
- **Web (vitest + fast-check):** C5, C7, the settings screen and the 401/403/429 messages.
- **Playwright (UI checks through the Playwright MCP):** the Idea Board provenance line and the Post View links with a
  seeded capture; the extension itself is checked by loading `dist/` unpacked.
- **Existing tests:** every test that calls a now-protected route gains a fixture that issues a token of the right
  label in the test database. The suite keeps using fakes for Nebius; no live calls.
- **Dev loop:** the ContentBu MCP server is what Kiro calls during development to test capture end to end. The token
  for that comes from the environment and is documented in the README, never committed.

## Decisions (1 to 7 accepted by the owner; 8 added with the search-query note)

1. **Cloud Run request logs will contain `/mcp/<token>`** (see Log redaction). I can redact our own logs but not
   Google's. Accepting this is the price of the path-secret method; the `mcp` token is narrow, rate-limited and
   revocable alone.
2. **Label scopes (403).** An `extension` token cannot call the PWA routes and vice versa. This follows requirement 7.9
   and keeps a leaked extension token from approving or editing posts.
3. **"Search" versus "page" wording** is decided by `source_type = extension` plus `origin_app` being a known search
   engine, because there is no separate field for it. A page saved on a Google results page would read "searched on
   Google". I think that is acceptable; a `kind` field would fix it if you want it.
4. **"today" wording** is added to the provenance line, because a weekday name for a capture from today or from seven
   days ago would be ambiguous. Requirement 2.4 only covers older than seven days.
5. **Passive throttle of 10 per hour** is my number. It keeps explicit saves from being starved by background
   searches under the shared 30 per hour.
6. **Multiple links per claim.** A claim maps to a capture, so it shows that capture's first link and an "Also from"
   list. Per-claim URL attribution by the model would be more precise, but it would change the claim schema and the
   resolver; I left that out.
7. **`mcp` SDK 2.x.** The 2.x line is new. If its API differs from what I describe, the fallback is the 1.x
   `FastMCP` with the same stateless streamable HTTP setup; the gateway design does not change.
8. **A claim cannot cite a search-query capture.** The owner asked that a query-only capture be treated as a topic
   with no facts. Besides the prompt and the number guard on the idea, I added the deterministic claim rule in the
   "Search queries are topics of interest" section. It is stricter than prompting alone; the cost is that an idea from
   a query alone cannot produce a compliant post until real research is captured, which matches the intent.

9. **A search-query capture is always unverified** and a source link added later never verifies it, because a query has
   no facts to vouch for even though the extension attaches the search URL as its link.
10. **Idea guard allows source link titles but not URLs.** A title the model read (for example "Form 1040-ES 2026") is
    legitimate evidence for a number in an idea; a number inside a URL path is not text the owner read.
11. **Existing tests keep the old call form.** `submit_capture`, `resolve_claims` and `IdeaGenerator.generate` keep their
    old signatures working (new parameters are optional), so skeleton-core tests do not change.

## Implementation notes (tasks 3 to 6)

Where the code differs from, or adds to, the text above:

- **`AppLimits`** (`contentbu/limits.py`) holds the rate limits, caps, CORS origins and MCP hosts. `create_app` stores it
  on `app.state`; `create_default_app` builds it from `Settings`. Tests pass their own, so none needs the environment.
- **Auth dependencies read the path `business_id` as text**, so a malformed id is a 404 only after the token is accepted
  and never a 422 for an anonymous caller. FastAPI raises a dependency's exception before it reports body or path
  validation errors, so 401 wins over 422.
- **`MCP_ALLOWED_HOSTS`**: empty means localhost only, a list means exactly those public names, and `*` turns the host
  check off (for a throwaway quick tunnel, whose name changes on every run; the secret path still authenticates).
  The SDK only matches exact names or `name:*`, so it cannot express a wildcard domain.
- **Redaction** formats a log record's message before redacting it (redacting the template `"/mcp/%s"` would otherwise
  remove its own placeholder), and a log-record factory applies it to every record at creation.
- **The MCP tool validates links before it spends a rate slot**, in addition to the service validating them, so an
  invalid call costs nothing. A failure after the capture was written is reported as "Saved, but the idea could not be
  created yet." (`submit_capture` marks such errors with `capture_stored`).
- **Rate limit**: `FOR UPDATE` on the token row, `clock_timestamp()` for the database clock (the transaction start time
  would be stale after waiting for the lock), and a rejected call rolls back, which releases the lock.
- **Adding a source** is `services/sources.py`; it appends links, keeps the first link first, never verifies a
  search-query capture and re-checks draft and approved posts in one transaction.

## Build order

Phase 1 ends Nov 16, and the brief cuts from the end (the extension first), never the MCP connector. The tasks follow
that order: an MCP spike checked by hand against a real Claude connector first; then origin, tokens, rate limiting, log
redaction and the full tool; then the PWA; the extension last. The extension's backend endpoints are built with the
extension, so cutting it leaves no unused server code.
