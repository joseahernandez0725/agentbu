> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Implementation Plan: capture

## Overview

This plan builds the capture channels in the order the brief demands: phase 1 ends Nov 16 and, if time runs short, the
extension is cut first, never the MCP connector. So:

1. **MCP spike** (task 1): a minimal `save_for_content` behind `/mcp/<token>`, checked by hand against a real Claude
   custom connector. **The plan stops after task 1** so the owner can run the manual check.
2. **Backend foundations** (tasks 2 to 6): origin fields and migration `0003`, tokens and CLI, rate limiting, log
   redaction, then the full MCP tool.
3. **PWA** (tasks 8 to 9): token settings, provenance line, source links, plain-language 401/403/429.
4. **Chrome extension** (task 10), last, with its own backend endpoints.

All property tests C1 to C11 are **required**. Other tests are written inside the task they belong to. Tasks marked `*`
are optional. Nebius is always faked in tests; no test makes a live call. Python runs from
`skeleton/backend/.venv`; web and extension tests use `npm test` (vitest `--run`).

Do not start task 2 until the owner confirms the task 1 manual check.

## Tasks

- [x] 1. MCP spike (stop here for the manual check)
  - [x] 1.1 Pin the MCP SDK and verify its real API
    - Add the `mcp` package to `skeleton/backend/pyproject.toml` with an **exact** version (the design assumes the 2.x
      `MCPServer`; PyPI shows 2.3.0). Install it in `.venv`.
    - Read the installed package and confirm: the server class and its name (`MCPServer` vs `FastMCP`), the tool
      decorator, `streamable_http_app(stateless_http=..., json_response=..., streamable_http_path=...)`, how its session
      manager is started, how a tool reports an error, and the transport-security (allowed hosts) option.
    - If 2.x differs from the design or is unusable, use the latest 1.x `FastMCP` and note the change in a comment at
      the top of `mcp_server/server.py` and in `docs/kiro-log.md`. The gateway design does not change either way.
    - _Requirements: 5.1, 5.2_

  - [x] 1.2 Minimal `save_for_content` tool behind a secret path (temporary spike auth)
    - Create `contentbu/mcp_server/server.py`: one tool `save_for_content(content, sources=None, origin_app=None)`,
      stateless, JSON responses, with the description from the design (call only when the owner asks to save; include
      the links used).
    - Create `contentbu/mcp_server/gateway.py`: an ASGI gateway installed on the FastAPI app. For `/mcp/<token>` it
      compares the path segment with `SPIKE_MCP_TOKEN` using `hmac.compare_digest`, answers `401` otherwise **before any
      MCP parsing**, then forwards to the MCP app with the path rewritten to `/mcp` so the SDK never sees the token.
    - The tool resolves the business from `SPIKE_BUSINESS_ID` and calls the **existing** `submit_capture` with the
      real Nebius components (so the manual check shows a real idea), then returns one plain sentence ("Saved. It
      became an idea: ..." or "That looked personal, so it was not saved."; never repeat the content on a discard).
    - Add the FastAPI `lifespan` that starts the SDK session manager. `SPIKE_MCP_TOKEN` and `SPIKE_BUSINESS_ID` come
      from environment variables, are documented in `.env.example` with **no values**, and are marked in code as
      temporary, to be removed in task 6.
    - Log nothing that contains the path while the spike runs: start uvicorn with `--no-access-log`.
    - _Requirements: 5.1, 5.2, 5.3, 5.5, 5.7, 5.9_

  - [x] 1.3 Automated test of the spike
    - In-process test with the SDK client over an ASGI transport: `tools/list` returns exactly `save_for_content`; a
      call with the right path token stores a capture and returns an idea sentence; a wrong token, a missing token and
      an extra path segment return `401`/`404` and store nothing; the fake Nebius client records zero calls on the
      refused requests.
    - Use fakes for the classifier and idea generator; real test Postgres via `TEST_DATABASE_URL`.
    - _Requirements: 5.2, 5.9_

  - [x] 1.4 Spike runbook and manual-check instructions
    - Create `docs/kiro-log.md` if it does not exist and add a "Capture: MCP spike" entry (what was built, SDK version
      chosen and why).
    - Add a "Manual check: Claude custom connector" section to `skeleton/backend/README.md` with exact steps:
      1. Set `SPIKE_MCP_TOKEN` (generate with `python -c "import secrets; print('cbt_spike_' + secrets.token_hex(32))"`)
         and `SPIKE_BUSINESS_ID` (the seeded ContaBu id) in `skeleton/backend/.env`.
      2. Start the backend on port 8001:
         `uvicorn contentbu.api.app:create_default_app --factory --port 8001 --no-access-log`.
      3. Start the tunnel: `cloudflared tunnel --url http://localhost:8001` and copy the printed
         `https://<random>.trycloudflare.com` address.
      4. In Claude (web), add a custom connector with the URL `https://<random>.trycloudflare.com/mcp/<SPIKE_MCP_TOKEN>`
         and no authentication.
      5. In a chat, ask a ContaBu-relevant question, then say "save this for content" and confirm the tool is offered and
         called; check the idea appears on the Idea Board; repeat with a personal sentence and confirm it is discarded.
      6. Note: what Claude showed when adding the connector, whether it sent the source links, how the tool result read,
         and any error. Paste the findings into `docs/kiro-log.md`.
    - State in the README that the quick-tunnel URL is public and temporary and that the spike token is revoked by
      stopping the process and unsetting the variable.
    - _Requirements: 5.1, 5.4_

  - [x] 1.5 CHECKPOINT: stop and hand over to the owner
    - Run the backend suite; it must pass.
    - **Stop. Do not start task 2.** Tell the owner the spike is ready and what to check in 1.4. Continue only after
      the owner reports the result of the manual check (and any change it implies for the design).

- [x] 2. Capture origin, migration 0003 and the shared pipeline changes
  - [x] 2.1 Models and migration `0003`
    - Update `models.py`: new `Capture` columns (`source_url`, `source_title`, `origin_app`, `captured_at`, `sources`
      JSONB, `verified` boolean default true), new `ApiToken` and `RateEvent` models, a read-only `Claim.source`
      relationship to the capture, and `BusinessProfile.timezone` (default `America/Los_Angeles`).
    - Create `alembic/versions/0003_capture_origin_tokens.py`: add `captured_at` nullable, backfill from `created_at`,
      set `NOT NULL`; add the other columns with defaults (`verified` true for existing rows, they are all manual);
      add `business_profiles.timezone` with its default; drop `source_type_manual`; add
      `CHECK source_type IN ('manual','mcp','extension')` and the URL scheme CHECK; create `api_tokens` (label CHECK,
      `token_hash` CHAR(64), `revoked_at`, `last_used_at`) and `rate_events` (kind CHECK, composite index
      `(token_id, kind, created_at)`). The downgrade restores the old constraint and fails loudly if non-manual rows exist.
    - Test: migrate from `0002` with existing rows and assert they stay valid (`manual`, `captured_at = created_at`,
      empty origin, empty `sources`, `verified = true`, profile timezone default); assert the CHECKs reject `javascript:` and an unknown `source_type`.
    - _Requirements: 1.1, 1.2, 1.4, 1.8, 1.10_

  - [x] 2.2 Pure origin logic: `contentbu/origin.py`
    - `SourceLink`, `normalize_origin(origin, now, max_sources, ...)`: accept only `http`/`https` URLs with a host,
      no embedded credentials, length ≤ 2048; clamp a future `captured_at` to `now`; enforce `sources[0]` equals
      `source_url`/`source_title` (copy from `sources[0]`, or build `sources` from a lone `source_url`); enforce the caps
      (content 20,000, sources 10, from `Settings`). Raise `InvalidOriginError` with a plain message.
    - `compute_verified(origin)`: `manual` true; a search query false; otherwise true only with at least one source link.
    - `is_search_query(origin)`: `source_type == "extension"` and `origin_app` in a configured set of search engines
      (`Google` to start). Shared by the idea generator, the claim resolver and the web provenance rule. The module is
      top level (not `services/`) so the repository can import it without a cycle.
    - Unit tests for each rule and boundary (2048, 10 sources, 20,000 characters).
    - _Requirements: 1.3, 1.4, 1.5, 1.6, 1.9_

  - [x] 2.3 `submit_capture` with `CaptureOrigin` and the override rule
    - Add `CaptureOrigin` and the `origin` / `now` parameters; keep the old call form working (default is a manual
      origin) so existing tests still pass.
    - Raise `OverrideNotAllowedError` when `owner_override` is true and `source_type != "manual"`; map it to `422` in
      `api/app.py`. Set `override_available = (source_type == "manual")` on a discard. A discard stores and returns no
      origin field, URL, title or content.
    - `repository.add_capture` / `CaptureInput` store the origin and `verified` (from `compute_verified`); `CaptureOut`
      exposes them.
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.7_

  - [x] 2.4 Required property test C1: channel-independent privacy boundary
    - **Property C1: Channel-independent privacy boundary** (extends skeleton-core Property 1)
    - Generate sequences of captures with any `source_type`, classification and override flag; assert no personal
      capture is stored unless `manual` with override; the discarded counter equals the number of personal
      classifications; an override on `mcp`/`extension` raises and stores nothing; no discard result contains the
      content, URL or title.
    - Fakes for classifier and idea generator; real test Postgres. Tag: `# Feature: capture, Property C1`
    - _Requirements: 4.2, 4.3, 4.5, 10.1_

  - [x] 2.5 Required property test C4: origin round trip and URL safety
    - **Property C4: Origin round trip and URL safety** (extends Property 7)
    - Generate arbitrary origin fields, including hostile schemes (`javascript:`, `data:`, `file:`), credentials in URLs,
      overlong values and future timestamps. Assert: unsafe URLs are rejected and never stored; accepted values read back
      unchanged; `sources[0]` equals `source_url` whenever `sources` is non-empty; a future `captured_at` becomes the
      receive time; omitted fields are stored empty; `CaptureOut` and `ClaimOut` round-trip through JSON.
    - Tag: `# Feature: capture, Property C4`
    - _Requirements: 1.1 to 1.9, 10.3_

  - [x] 2.6 Sources reach the Generator; claim source in the API
    - `idea_generator.py`: replace the `source_url: ""` placeholder with real `source_url`, `source_title`,
      `origin_app`, `captured_at`. `components/generator.py` and `generation.j2`: each capture carries `source_url`,
      `source_title`, `sources`. The claim-to-capture rule is unchanged.
    - Add `ClaimSourceOut` (with `verified`) and `ClaimOut.source`; eager-load `Claim.capture` in `get_post` and `list_posts` so the Post
      View needs no extra request.
    - Tests: the generation payload contains the origin fields (spy `FakeGenerator`); `GET posts/{id}` returns the
      origin of each claim's capture.
    - _Requirements: 3.6, 3.7_

  - [x] 2.7 Search queries are topics, not evidence
    - Pass `kind` (`search_query` | `research`, from `is_search_query`) to `IdeaGenerator.generate` and into the
      generation payload.
    - `idea.j2`: for `search_query`, the idea says what to research and must not state facts, figures, dates or amounts.
      The number guard (task 2.10) applies to it like to every capture; its fallback title is prefixed "Research: ".
    - `resolve_claims`: drop a claim whose `source_capture_id` is a `search_query` capture, with the reason "a search
      query is a topic, not a source"; the dropped-claim reason reaches the Post View like any other.
    - _Requirements: 4.7 and the owner's passive-capture note (design: "Search queries are topics of interest")_

  - [x] 2.8 Required property test C9: search queries never become evidence
    - **Property C9: Search queries never become evidence**
    - `FakeIdeaGenerator` returns arbitrary titles and summaries containing random numbers; `FakeGenerator` returns
      claims citing the query capture. Assert: stored idea title and summary contain no digit sequence absent from the
      query; every claim citing the query capture is dropped with the stated reason; a post from such an idea whose text
      contains a number is `deterministic_compliant = false`.
    - Real checker and test Postgres. Tag: `# Feature: capture, Property C9`
    - _Requirements: design "Search queries are topics of interest"_

  - [x] 2.9 Unverified captures cannot cover numbers (Requirement 11)
    - `RetainedClaim.verified` (default true). `resolve_claims_detailed(raw, valid_ids, *, unverified_ids, query_ids)`
      returns the retained claims (with `verified`) and the dropped claims with their reasons; `resolve_claims` keeps its
      old return shape as a wrapper. Add `MemoryRepository.get_capture_trust(business_id)`.
    - `NumberCoverageCheck`: covered numbers come only from claims with `verified = true`; when an uncovered number
      appears in an unverified claim, add `unverified_numbers` to the failed check's `data` and say so in the reason.
      Failed-check data is unchanged when there are none.
    - `generate_content` and `edit_post` use the trust map (not the model) to set `verified` on the claims they check.
    - `generation.j2` and `NebiusGenerator`: each capture carries `verified`, `kind` and the origin fields; the prompt
      marks `[no source]` and `[search query: a topic, not a source]` and says what follows from each.
    - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.6, 11.7_

  - [x] 2.10 Idea number guard for every capture, and the date (Requirement 12)
    - `services/idea_guard.py`: `invented_numbers`, `fallback_idea` as in the design. `submit_capture` asks the idea
      generator once more with `avoid_numbers` when the first idea has invented numbers, then falls back (first line,
      at most 80 characters, empty summary; "Research: " prefix for a search query). `IdeaGenerator.generate` gains the
      optional keywords `kind` and `avoid_numbers`; the fake and the Nebius implementation accept them.
    - `timeutil.today_in`; `ProfileFields.timezone` (validated IANA zone, default `America/Los_Angeles`) through the
      schemas, `BusinessProfileInput`, repository, seed file and `PUT profile`.
    - `idea.j2`, `generation.j2`, `NebiusIdeaGenerator` and `NebiusGenerator`: pass `today` (in the business zone) and
      the instruction to use it only to judge what is timely.
    - _Requirements: 12.1 to 12.6_

  - [x] 2.11 Required property test C10: unverified captures cannot cover numbers
    - **Property C10: Unverified captures cannot cover numbers**
    - As in the design: random verified/unverified claims and post text through `NumberCoverageCheck`; plus a service
      test through `generate_content` with fakes and real test Postgres. Tag: `# Feature: capture, Property C10`
    - _Requirements: 11.1, 11.2, 10.10_

  - [x] 2.12 Required property test C11: idea numbers come from the capture
    - **Property C11: Idea numbers come from the capture**
    - `FakeIdeaGenerator` scripted with random titles and summaries containing numbers (including repeated bad output):
      assert the stored idea has no digit sequence absent from the capture text and source titles, the generator is
      called at most twice, and the fallback shape after two bad ideas. Tag: `# Feature: capture, Property C11`
    - _Requirements: 12.1, 12.2, 10.11_

- [x] 3. Tokens, CLI and authentication of the existing routes
  - [x] 3.1 Token primitives and `TokenRepository`
    - `auth/tokens.py`: format `cbt_<32 hex id>_<64 hex secret>` (`secrets.token_bytes(32)`), SHA-256 of the secret,
      `parse_token` (malformed → `None`), `verify` using `hmac.compare_digest` on the hash after loading the row by id.
    - `TokenRepository`: `issue(business_id, label)` returns the token **once**; `get_by_id` (global by design, used
      only by auth); `list_for_business` (never selects `token_hash`); `revoke(token_id)` (idempotent);
      `touch_last_used` (at most once per minute).
    - Unit tests: round trip, every malformed variant parses to `None`, revoked never verifies, the hash is not the
      token, `list_for_business` returns no hash field.
    - _Requirements: 7.1, 7.2, 7.3, 7.10, 7.12, 7.13_

  - [x] 3.2 CLI `python -m contentbu.token`
    - `contentbu/token.py` with `issue --business --label`, `list --business`, `revoke --token-id`. `issue` prints the
      token on stdout and a one-line "shown once" warning on stderr; `list` prints label, created, last used, status;
      errors exit non-zero with a plain message.
    - Tests with the CLI entry function and `capsys`: output of `list` contains neither the token nor the hash;
      `revoke` of one token leaves the others active.
    - _Requirements: 7.1, 7.14_

  - [x] 3.3 Auth dependencies and the error contract
    - `auth/deps.py`: `AuthContext`, `require_business_token(*labels)`. Order: parse and verify (401) → label scope
      (403) → path business equals token business (404). Register with `dependencies=[...]` on each route so it runs
      **before** `get_repo` (unknown business with no token answers `401`).
    - `api/app.py`: add the 401 (with `WWW-Authenticate: Bearer`), 403 and 404 bodies from the design; a
      `RequestValidationError` handler that returns `loc` and `msg` only, never the submitted `input`.
    - Add a `CaptureSubmitIn` update: optional `source_url`, `source_title`, `sources` (max 10), `content` max 20,000.
      The PWA route sets `source_type = manual` from the token label; there is no client-supplied `source_type`.
    - _Requirements: 7.3, 7.4, 7.5, 7.6, 7.9, 7.11, 8.3_

  - [x] 3.4 Protect the existing write routes
    - Apply the `pwa` label to: `POST /captures`, `POST .../ideas/{id}/generate`, `PUT .../posts/{id}`, `POST
      .../approve`, `POST .../post`, `POST .../ideas/{id}/reject`, `PUT .../profile`. Every `GET` stays open.
    - Add a test helper/fixture `issue_token(business_id, label)` that creates a token in the test database at run
      time (no literals), and update **every existing test and fixture** that calls a protected route to send it.
    - The full existing backend suite must pass again after this task.
    - _Requirements: 7.6, 7.7, 7.16_

  - [x] 3.7 Add a source to an existing capture (Requirement 11.5)
    - `POST /api/businesses/{id}/captures/{capture_id}/sources` (`pwa` label): validate the links with the origin rules,
      append them to `sources`, fill `source_url`/`source_title` when empty, set `verified = true` (never for a
      search-query capture), and re-run the deterministic checks of the draft and approved posts that cite the capture,
      in one transaction. Add the route to the C2 registry.
    - Tests (fakes only): a post blocked by an unverified number becomes approvable after the source is added; a
      search-query capture stays unverified; another business's capture answers 404.
    - _Requirements: 11.3, 11.5_

  - [x] 3.5 Required property test C2: authentication gate
    - **Property C2: Authentication gate**
    - Through the real ASGI app with `httpx.AsyncClient`, generate token variants (missing, truncated, one flipped hex
      digit, swapped parts, unknown id, revoked, other business, each label against each route). Assert the status is
      401/403/404 as specified, nothing is stored or changed, and the fake Nebius client records **zero** calls; all
      read routes answer without a token; an unknown business with no token answers `401`.
    - Written over a route registry (route, method, allowed labels) so tasks 6 and 10 add their routes to it.
    - Tag: `# Feature: capture, Property C2`
    - _Requirements: 7.5, 7.6, 7.7, 7.8, 7.9, 10.2_

  - [x] 3.6 CORS and configuration
    - Add `CORSMiddleware` from `CORS_ALLOWED_ORIGINS` (methods GET/POST/PUT, headers `Authorization`, `Content-Type`,
      credentials off); empty setting allows no cross-origin access. Add the `Settings` fields from the design
      (`RATE_LIMIT_*`, `CAPTURE_MAX_*`, `CORS_ALLOWED_ORIGINS`, `MCP_ALLOWED_HOSTS`); document them in the `Settings`
      docstring, `.env.example` (no secret values) and the backend README.
    - Test the preflight for an allowed and a disallowed origin.
    - _Requirements: 8.4_

- [x] 4. Rate limiting
  - [x] 4.1 `RateLimiter` and wiring
    - `auth/ratelimit.py`: `check(token_id, kind, now=None)` as designed: lock the token row `FOR UPDATE`, count
      `rate_events` in the sliding hour, raise `RateLimitExceeded(kind, retry_after)` or insert an event, prune rows
      older than two hours and commit before any Nebius work. `now` defaults to the database clock.
    - Add a `rate_limit(kind)` dependency that runs after auth and before the work. Capture routes use `capture`;
      `generate` and `edit` use `generation`; approve, mark posted, reject and profile update use nothing.
    - `api/app.py`: `RateLimitExceeded` → `429` with `Retry-After` and the body `{detail, limit, retry_after_s}`.
    - Tests: the 31st capture in an hour gets 429 and calls Nebius zero times; an edit consumes a generation slot; a
      personal-discarded capture consumes a capture slot; `approve` does not consume anything.
    - _Requirements: 9.1 to 9.9_

  - [x] 4.2 Required property test C3: rate limit window
    - **Property C3: Rate limit window**
    - Use `RateLimiter.check` with explicit `now` and limits from 1 to 40. For any non-decreasing sequence of call
      times: accepted calls in any sliding hour never exceed the limit; captures and generations do not affect each
      other; a rejected call inserts nothing; `retry_after` is positive and at most one hour. Add one HTTP-level test at
      the default 30.
    - Include a concurrency case: many simultaneous calls on one token never accept more than the limit.
    - Tag: `# Feature: capture, Property C3`
    - _Requirements: 9.1, 9.4, 9.5, 9.7, 10.2_

- [x] 5. Log redaction and secret hygiene
  - [x] 5.1 Redaction filter and access-log middleware
    - `logging_redaction.py`: the regex `cbt_[0-9a-f]{32}_[0-9a-f]{64}` → `[redacted-token]`; `RedactionFilter` applied to
      the root logger and to `uvicorn.*`, `mcp.*`, `httpx` and `fastapi`, covering the message and its arguments.
    - `AccessLog`: the outermost ASGI middleware, logging method, **redacted** path, status and duration only (no query
      string, no body). Document that uvicorn must run with `--no-access-log` and make `create_default_app` configure
      logging so this is the default path.
    - Confirm the 422 handler from 3.3 and the Nebius call log carry no token or capture content.
    - _Requirements: 4.6, 7.15_

  - [x] 5.2 Required property test C8: secret hygiene
    - **Property C8: Secret hygiene**
    - Issue tokens, call every REST route and the MCP path with `caplog` capturing at DEBUG, then search all captured
      records, all error bodies, the `token list` output and every database column for the raw token value. The raw
      value must appear nowhere; `/mcp/<token>` appears only as `/mcp/[redacted-token]`; `list` output never contains the
      hash.
    - Tag: `# Feature: capture, Property C8`
    - _Requirements: 7.2, 7.15, 10.2_

- [x] 6. Full MCP tool
  - [x] 6.1 Token-authenticated gateway
    - Replace the spike comparison in `mcp_server/gateway.py` with real auth: token from `/mcp/<token>` or from
      `Authorization: Bearer` on `/mcp`; if both are present and differ → `401`; only label `mcp` is accepted (other
      labels → `403`). Authentication runs before any MCP parsing. Put the `AuthContext` in a `ContextVar` and strip the
      token from the path before forwarding.
    - **Remove** `SPIKE_MCP_TOKEN`, `SPIKE_BUSINESS_ID` and their documentation. Add the MCP route to the C2 route
      registry.
    - Configure the SDK's allowed hosts from `MCP_ALLOWED_HOSTS`.
    - _Requirements: 5.1, 5.9, 7.5, 7.9_

  - [x] 6.2 Complete `save_for_content`
    - The tool description tells the model to look up and cite sources before saving. When the call has no sources the
      result is exactly "Saved, but without sources: its figures can't be published until you add one."
      (implemented in the spike already; keep it).
    - Inputs: `content`, `sources` (url + optional title), `origin_app`. Validate the caps (20,000 characters, 10
      sources) and return a tool error naming the cap. Run the rate limiter (`capture`) and return the same plain
      message as the REST `429` as a tool error.
    - Call `submit_capture` with `CaptureOrigin("mcp", origin_app, sources, captured_at=now)`. One capture per call;
      first link in `source_url`/`source_title`; all links in `sources`. No business or override parameter.
    - Results: idea created, discarded as personal (no content repeated), "The save did not complete. Try again." on a
      Nebius failure before any write, and "Saved, but the idea could not be created yet." when the idea step fails
      after the write.
    - _Requirements: 5.2 to 5.11, 4.1 to 4.5_

  - [x] 6.3 MCP tests
    - In-process SDK client: `tools/list` shows exactly `save_for_content` and its description tells the model to call it
      only when asked; a valid `mcp` token creates a capture with `source_type = mcp`, the origin app and all sources; a
      personal capture is discarded with no content in the result; revoked, wrong-label and bearer/path-mismatch tokens
      are refused with zero Nebius calls; over-cap input and the 31st call in an hour return the specified tool errors.
    - _Requirements: 5.2 to 5.11, 9.6_

- [ ] 7. Checkpoint - Backend complete (automated part done; the manual Claude check is the owner's)
  - [x] Run the full backend suite and confirm the migration applies from an empty database and from `0002`.
  - [ ] Re-run the manual Claude connector check from task 1.4 against the real-token URL (issue an `mcp` token with the
    CLI) and note the result in `docs/kiro-log.md`. This needs a real Claude client, so the owner runs it; steps are in
    "Manual check: Claude custom connector" in `skeleton/backend/README.md`.

- [x] 8. PWA: token settings, provenance, source links, plain-language errors
  - [x] 8.1 Settings screen and API client
    - Add a Settings route with one field for the `pwa` token, stored in `localStorage`. The API client sends
      `Authorization: Bearer` on every non-GET request and on no GET.
    - Plain-language errors, no status codes or ids in the UI: `401` → "Add your access token in Settings." with a link;
      `403` → "This token cannot do that."; `429` → "You reached the hourly limit for captures/generations. Try again in
      N minutes." Update the Submit Capture, Idea Board and Post View error states.
    - Update `src/api/types.ts` for the new `Capture`, `Claim` and `ClaimSource` fields.
    - Tests (vitest): header present on POST/PUT and absent on GET; each status shows the right message; the token is
      never rendered back in full.
    - _Requirements: 7.17, 9.10_

  - [x] 8.2 Provenance line (`provenance.ts`)
    - Pure `provenanceLine(capture, now, locale = "en")` with a `STRINGS` table keyed by locale. Wording per the design:
      `mcp` + known app → "From what you asked ChatGPT on Tuesday about “...”"; extension + search engine → "From what
      you searched on Google on Tuesday about “...”"; extension otherwise → "From a page you saved on Tuesday about
      “...”"; manual or unknown app → "From what you captured on Nov 3 about “...”". Day: same day "today", 1 to 6 days
      weekday, older a date. "About" is the `source_title`, else the content snippet. Several captures: the first plus
      "(+N more)".
    - The search-engine set matches the backend's (`is_search_query`); keep it in one shared constant file.
    - Replace `ideaOrigin(idea)` in `IdeaBoard.tsx` with it.
    - _Requirements: 2.1 to 2.7_

  - [x] 8.3 Source links (`safeUrl.ts`) in the Post View
    - `safeHttpUrl(raw)` returns a URL only for `http:`/`https:`. The Post View shows, per claim, a link (text =
      `source_title`, else the host name) with `target="_blank"` and `rel="noopener noreferrer"`, plus an "Also from: ..."
      list of the capture's other `sources`. No link for other schemes or for an empty `source_url`; the existing capture
      reference stays as the fallback.
    - Show the dropped-claim reason "a search query is a topic, not a source" in plain words.
    - For a claim whose capture is unverified, show "From a capture with no source: its figures can't be published until
      you add one", with an "Add a source" control that calls the endpoint of task 3.7 and refreshes the post. The
      Approve message names the numbers that come only from unverified captures (`unverified_numbers`).
    - _Requirements: 3.1 to 3.5_

  - [x] 8.4 Required property test C5: provenance honesty
    - **Property C5: Provenance honesty** (vitest + fast-check)
    - For any capture and any "now": an app name appears only if `origin_app` equals it; the line contains no word outside
      the fixed templates, stored fields and the capture's text; weekday only for 1 to 6 days, a date when older, "today"
      for the same day.
    - Tag: `// Feature: capture, Property C5`
    - _Requirements: 2.1 to 2.6, 10.4_

  - [x] 8.5 Required property test C7: safe source links
    - **Property C7: Safe source links** (vitest + fast-check)
    - For any claim payload, the Post View renders a link only for `http`/`https`; every rendered link has `rel`
      containing `noopener noreferrer`; `javascript:`, `data:` and `file:` URLs never become links.
    - Tag: `// Feature: capture, Property C7`
    - _Requirements: 3.3, 3.5, 10.6_

  - [ ]* 8.6 Playwright UI check
    - With a seeded `mcp` capture and a seeded extension capture: the Idea Board shows the provenance lines and the Post
      View shows the source links (use the Playwright MCP). Take screenshots for `docs/kiro-log.md`.
    - _Requirements: 2.1, 3.1_

- [x] 9. Checkpoint - PWA complete
  - Run backend and web suites, typecheck and build. Ask the owner if questions arise. This is the last point at which
    the extension can be cut without touching the core loop.

- [ ] 10. Chrome extension (last; cut first if time runs short)
  - [ ] 10.1 Backend extension endpoints
    - `POST /api/extension/captures` (`ExtensionCaptureIn`, `extra="forbid"` so an `owner_override` field is a `422`):
      token label `extension`, business from the token, `source_type = extension`, rate kind `capture`, same result
      shape as the PWA route. `GET /api/extension/topics` returns `{"topics": [...]}` only (no rate limit).
    - Add both to the C2 route registry; test the CORS preflight from the extension origin and the 403 for a `pwa` token.
    - _Requirements: 6.7, 7.9, 8.1, 8.2, 8.4_

  - [ ] 10.2 Scaffold `skeleton/extension/`
    - Vite multi-entry build (background service worker, popup, options, search content script), TypeScript, vitest +
      fast-check, scripts `build`, `test`, `typecheck`, `package` (zip of `dist/`).
    - `manifest.json` (MV3): permissions `storage`, `activeTab`, `scripting`, `alarms`; no `tabs`, `history` or
      `<all_urls>`; content script only on `https://www.google.com/search*`; `"incognito": "not_allowed"`; a fixed `key`;
      no backend `host_permissions`.
    - _Requirements: 6.1, 6.10, 6.14_

  - [ ] 10.3 Topic filter (`topicFilter.ts`)
    - Pure functions: turn topics into phrases (split on commas and parentheses) and keywords (lowercase, accent
      stripped, ≥ 4 characters, minus English and Spanish stopwords); `matches(candidate, topics)` is true only for a
      whole phrase or two distinct keywords of one topic. Empty topics → false. Add the pure passive throttle decision
      (10 per hour, a 24 h de-duplication of hashed queries).
    - _Requirements: 6.6, 6.8_

  - [ ] 10.4 Required property test C6: topic filter is conservative
    - **Property C6: Topic filter is conservative** (vitest + fast-check)
    - For any topic list and candidate: an empty list never matches; a candidate with no shared phrase and fewer than two
      keywords with any topic never matches; a candidate containing a full topic phrase always matches; the result is
      independent of case and accents; the throttle never allows more than 10 passive sends in any hour.
    - Tag: `// Feature: capture, Property C6`
    - _Requirements: 6.6, 6.8, 10.5_

  - [ ] 10.5 Payload building, storage and API (`capture.ts`, `api.ts`, `messages.ts`)
    - `capture.ts`: selection (≤ 5,000 characters) else title + URL + the first 5,000 characters of visible text;
      non-`http(s)` pages refused in every mode; search URL normalized to `https://www.google.com/search?q=<query>`.
    - Settings in `chrome.storage.local` with `setAccessLevel("TRUSTED_CONTEXTS")`; nothing is sent until URL and token
      are set; URL must be `https` (or `http://localhost` for development).
    - `api.ts`: fetch with the bearer token from the worker/popup only; maps 401/403/422/429/5xx to the plain texts in
      `messages.ts` (saved as an idea; discarded as personal with the count and no override; hourly limit; error with
      retry).
    - Unit tests for caps, URL normalization, refusal of non-`http(s)`, and the gating (no token → nothing sent).
    - _Requirements: 6.2, 6.3, 6.11, 6.12, 6.13_

  - [ ] 10.6 Background, popup, options and content script
    - Service worker: handles the explicit "Save for content" (executes the page script via `activeTab`, builds the
      payload, **does not** apply the topic filter, sends); the passive pipeline in the designed order (off → no config →
      incognito → no cached topics → topic filter → throttle → send); topic cache refreshed on startup and every 6 hours
      via `alarms`; pauses passive capture until `Retry-After` on a 429; drops (never queues) failed passive sends.
    - Popup: Save button, outcome text, passive ON/OFF toggle (OFF by default, state always visible), Retry for explicit
      saves only. Options page: backend URL and token. Content script reads only the `q` parameter and sends nothing else.
    - Tests with a stubbed `chrome` API: explicit save is sent even when no topic matches; passive with no topic match
      sends nothing; incognito message dropped; no token → nothing sent; the token is never available to the content
      script module.
    - _Requirements: 6.2 to 6.13_

  - [ ] 10.7 Build, package and manual check
    - `npm run build` and `npm run package` produce `dist/` and a zip. Add `skeleton/extension/README.md` with: load
      unpacked, set URL and token, the passive-capture opt-in, and the privacy behavior in plain words.
    - Manual check (the owner): load unpacked in Chrome, save a page, save a selection, turn passive on and search a
      business topic and a personal topic; confirm only the business query reaches the Idea Board as a "what to research"
      idea and the personal one is dropped. Record the result in `docs/kiro-log.md`.
    - _Requirements: 6.1 to 6.14_

- [ ] 11. Final checkpoint - Ensure all tests pass
  - Run the backend suite, web typecheck/build/vitest, and extension typecheck/build/vitest. All of C1 to C11 must be
    present and passing.
  - Update `skeleton/backend/README.md` (tokens, CLI, rate limits, redaction, the Cloud Run request-log caveat), the
    steering/README notes if a rule changed, and `docs/kiro-log.md`. Ask the owner if questions arise.

## Notes

- Tasks marked `*` are optional. All eleven property tests (C1 to C11) are required.
- Task 1 ends with a stop. The owner runs the manual Claude connector check; nothing after it starts until the owner reports back.
- If time runs short, cut task 10 (the extension) and everything in it. Do not cut tasks 1 to 9: the MCP connector,
  tokens, rate limiting and the provenance/source-link UI are the core of this spec.
- The extension's backend endpoints are in task 10.1 on purpose: cutting the extension leaves no unused server code.
- Every task that changes a protected route must keep the C2 route registry up to date.
- No token value is ever committed: tests issue tokens at run time, `.env.example` lists variable names only.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["1.3", "1.4"] },
    { "id": 3, "tasks": ["1.5"] },
    { "id": 4, "tasks": ["2.1", "2.2"] },
    { "id": 5, "tasks": ["2.3", "3.1"] },
    { "id": 6, "tasks": ["2.4", "2.5", "2.6", "3.2", "3.3"] },
    { "id": 7, "tasks": ["2.7", "3.4", "3.6"] },
    { "id": 8, "tasks": ["2.8", "2.9", "2.10", "3.7", "3.5", "4.1", "5.1"] },
    { "id": 9, "tasks": ["2.11", "2.12"] },
    { "id": 10, "tasks": ["4.2", "5.2", "6.1"] },
    { "id": 11, "tasks": ["6.2"] },
    { "id": 12, "tasks": ["6.3", "7"] },
    { "id": 13, "tasks": ["8.1", "8.2", "8.3"] },
    { "id": 14, "tasks": ["8.4", "8.5", "8.6", "9"] },
    { "id": 15, "tasks": ["10.1", "10.2"] },
    { "id": 16, "tasks": ["10.3", "10.5"] },
    { "id": 17, "tasks": ["10.4", "10.6"] },
    { "id": 18, "tasks": ["10.7"] },
    { "id": 19, "tasks": ["11"] }
  ]
}
```
