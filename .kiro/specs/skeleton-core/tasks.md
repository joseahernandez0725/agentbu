> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Implementation Plan: skeleton-core

## Overview

The skeleton-core is the shared foundation of ContentBu. This plan implements the per-business data model, the
capture pipeline, and the end-to-end loop that turns a single manual capture into one generated text post for the
professional-services style pack (the industry of the ContaBu business). The implementation follows a layered architecture: project setup → database layer → style pack
→ pure domain logic → Nebius client and components → pipeline services → API → web frontend → integration tests. Each
step builds on the previous, with property-based tests placed close to the logic they verify. LLM-backed components
are defined as Protocols with fakes for testing, so the safety-critical pipeline logic is exercised without network
calls.

## Tasks

- [x] 1. Project setup and configuration
  - [x] 1.1 Initialize backend project structure and dependencies
    - Create `skeleton/backend/` with `pyproject.toml` targeting Python 3.14
    - Add dependencies: FastAPI, SQLAlchemy 2, alembic, asyncpg, pydantic, pydantic-settings, openai SDK, jinja2,
      pytest, pytest-asyncio, hypothesis, httpx
    - `skeleton/backend/.env.example` already exists; keep it, and keep it in sync with Settings
    - Create `contentbu` package structure: `__init__.py`, `config.py`, `models.py`, `repository.py`, `schemas.py`,
      `components/`, `services/`, `api/`, `style/`, `checks/`
    - Configure pytest with asyncio mode, Hypothesis settings (min 100 iterations), and integration-test markers
    - Create `conftest.py` with async DB session fixtures pointing to `TEST_DATABASE_URL`
    - _Requirements: 13.1, 13.5, 18.4_

  - [x] 1.2 Implement Settings configuration with environment variables
    - Create `pydantic-settings` `Settings` class reading: `DATABASE_URL` (required),
      `NEBIUS_API_KEY` (required), `NEBIUS_BASE_URL` (default `https://api.tokenfactory.nebius.com/v1/`),
      `NEBIUS_TEXT_MODEL` (default `nvidia/nemotron-3-super-120b-a12b`),
      `NEBIUS_FAST_MODEL` (default `nvidia/Nemotron-3_5-Lightning`),
      `NEBIUS_REVIEW_MODEL` (defaults to fast model), `NEBIUS_TIMEOUT_S` (default 30),
      `NEBIUS_MODEL_RATES` (JSON map of model_id to per-1K-token rates for cost estimation)
    - Encode verified per-model costs: `nemotron-3-super-120b-a12b` → input $0.30/1M, output $0.90/1M;
      `Nemotron-3_5-Lightning` → input $0.06/1M, output $0.24/1M
    - Also read an optional `.env` file in `skeleton/backend/`; real environment variables override it
    - Add optional `TEST_DATABASE_URL` to Settings and change `conftest.py` to read it through Settings, so tests
      find the test DB from `.env` too; when it is missing, skip with the reason "TEST_DATABASE_URL not set"
    - Document all env vars and defaults in Settings docstring and `skeleton/backend/README.md`
    - _Requirements: 18.1, 18.2, 18.3, 18.4_

  - [x] 1.3 Initialize web project structure and dependencies
    - Create `skeleton/web/` with Vite + React + TypeScript
    - Configure PWA: manifest.json, service worker registration, installability meta tags for iOS and Android
    - Add dependencies: react-router, API client (fetch wrapper or tanstack-query), vitest, fast-check,
      @playwright/test
    - Set up vitest config with fast-check and jsdom environment; set up Playwright config
    - _Requirements: 15.1, 15.5_

- [x] 2. Database layer
  - [x] 2.1 Define SQLAlchemy 2 ORM models for all entities
    - Create models for: `businesses` (with `style_pack` VARCHAR NOT NULL column holding the industry slug), `business_profiles`
      (1:1 with business, JSONB for audience/topics/trusted_sources/voice_samples/hard_rules),
      `discarded_counters` (1:1, count default 0), `captures` (source_type, content, classification with
      CHECK = business_relevant), `ideas` (status CHECK in new/used/rejected, concept),
      `idea_captures` (join table linking ideas to captures), `content_posts` (post_text, network,
      status CHECK in draft/approved/posted, deterministic_compliant, non_compliance_reason),
      `claims` (text, source_capture_id FK to captures), `advisory_flags` (rule, reason),
      `owner_edits` (previous_text, new_text), `nebius_call_logs` (model_id, input_tokens,
      output_tokens, estimated_cost, latency_ms, purpose)
    - Use SQLAlchemy 2.0 `Mapped`/`mapped_column` typed declarations, PG UUID PKs, JSONB for JSON fields,
      indexed `business_id` FKs on all business-scoped tables
    - _Requirements: 1.1, 1.2, 2.1, 2.2, 4.1, 4.2, 13.1_

  - [x] 2.2 Set up Alembic with async engine and create initial migration
    - Configure `alembic.ini` at `skeleton/backend/` with script location `skeleton/backend/alembic/`
    - Configure migration env with `async_engine_from_config` for async stack consistency with the app
    - Create `0001_initial` migration with all tables, indexes, and CHECK constraints
    - _Requirements: 13.5_

  - [x] 2.3 Implement MemoryRepository with business-scoped queries
    - Implement async repository methods: `add_capture`, `list_captures`, `get_capture_ids`,
      `increment_discarded`, `add_idea`, `list_ideas` (with optional status filter), `update_idea_status`,
      `save_post` (with claims and advisory_flags in a single transaction), `add_owner_edit`,
      `list_owner_edits`, `list_rejected_ideas`, `log_nebius_call`, `list_nebius_logs`
    - Every method takes `business_id` and scopes its query by it — cross-business isolation enforced at
      the data-access layer, not at the route
    - `get_capture_ids` returns `set[UUID]` for the claim resolver to validate `source_capture_id` values
    - _Requirements: 2.4, 2.5, 4.1, 4.3, 4.4, 13.1_

  - [x] 2.4 Define Pydantic v2 API schemas for all data models
    - Create request/response schemas: `BusinessOut`, `BusinessProfileOut`/`UpdateProfileIn`,
      `CaptureSubmitIn` (content, owner_override), `CaptureSubmitOut` (discarded_count + override_available,
      or IdeaOut), `IdeaOut`, `ContentPostOut` (with nested `ClaimOut` and `AdvisoryFlagOut`), `EditPostIn`,
      `NebiusCallLogOut`
    - Create internal types: `RawPost` (post_text, claims), `RawClaim` (text, source_capture_id as str),
      `RetainedClaim` (text, source_capture_id as UUID), `GenerationMemory` (owner_edits, rejected_ideas)
    - Use consistent snake_case `alias_generator` so serialize → deserialize round-trips
    - Schemas are independent types — no ORM leakage through the API
    - _Requirements: 13.3, 13.4, 8.1_

  - [x] 2.5 Write property test for memory isolation
    - **Property 4: Memory Isolation — No Cross-Business Data Leakage**
    - **Validates: Requirements 1.3, 2.4, 4.3, 6.3, 16.2**
    - Create two businesses, submit captures to each, generate content for each; assert A's data is absent
      from B's scoped queries for all data models (captures, ideas, posts, owner_edits, nebius_logs) and
      vice versa
    - Use FakeClassifier, FakeGenerator, FakeLLMReviewer to remove Nebius dependency; real test Postgres
      via `TEST_DATABASE_URL`
    - Tag: `# Feature: skeleton-core, Property 4: Memory Isolation`

  - [x] 2.6 Write property test for serialization round-trip
    - **Property 7: Data Model Serialization Round-Trip**
    - **Validates: Requirements 13.3, 13.4**
    - Generate random instances of BusinessProfile, Capture, Idea, ContentPost (including nested claims
      and source references) via Hypothesis schema-aware strategies
    - Serialize to JSON (`model_dump_json`), deserialize back (`model_validate_json`), assert equality
    - No mocking needed — pure serialization test
    - Tag: `# Feature: skeleton-core, Property 7: Serialization Round-Trip`

  - [ ]* 2.7 Write unit tests for repository methods
    - Test business scoping, capture storage (only business_relevant rows), counter increment, idea CRUD,
      post save with claims and flags, owner edit storage, nebius log storage
    - Test that personal captures are never stored (privacy boundary at the repository level)
    - _Requirements: 2.4, 2.5, 4.3_

  - [x] 2.8 Implement the business seed loader and load the ContaBu profile
    - Create `skeleton/backend/contentbu/seed.py` with a CLI (`python -m contentbu.seed --industry professional-services
      --business contabu`; omit `--business` to load every business of the industry) that reads
      `apps/<industry>/businesses/<business>/profile.json` and creates or updates the Business (`style_pack` holds
      the industry slug, from the file) and its Business_Profile through the repository
    - The loader is generic: it knows nothing about ContaBu or any industry; any folder under
      `apps/<industry>/businesses/` with a `profile.json` can be loaded the same way
    - Idempotent: running it twice leaves one Business and one Business_Profile, updated to the file's values
    - Validate the file with the Pydantic profile schema before writing; fail with a clear message if invalid
    - Use `apps/professional-services/businesses/contabu/profile.json` (already written, `style_pack` is
      `professional-services`) as the ContaBu data; do not invent profile content
    - Unit test: load the file twice against the test DB and assert one business, one profile, fields match
    - _Requirements: 1.1, 1.2, 1.3, 1.4_

- [x] 3. Style pack system
  - [x] 3.1 Define StylePack protocol and supporting types
    - Define `StylePack` Protocol: `slug`, `network(slug)`, `networks()`, `deterministic_checks` property,
      `advisory_rules` property, prompt templates (`generation_prompt`, `idea_prompt`,
      `classification_prompt`, `review_prompt` as Jinja2 `PromptTemplate`)
    - Define `Network` dataclass (slug, max_length, display_name), `AdvisoryRule` dataclass (slug,
      description, prompt_instruction), `DeterministicCheck` Protocol (slug, check method),
      `CheckResult` dataclass (check_slug, passed, reason)
    - _Requirements: 7.1, 9.3, 10.1, 10.3_

  - [x] 3.2 Implement professional-services style pack
    - Create `apps/professional-services/style/` with the industry's pack: slug `professional-services`
    - Networks: `x` (max_length=280), `linkedin` (max_length=3000)
    - Deterministic checks configured: `LengthLimitCheck`, `NumberCoverageCheck`
    - Advisory rules: `no_personalized_tax_advice` with prompt instruction
    - Prompt templates (Jinja2): generation (instructs bullet points instead of numbered lists, no numbers
      outside sourced claims), idea, classification, review
    - Hard rules: no personalized tax advice; every number cites its source
    - _Requirements: 9.4, 10.3_

  - [x] 3.3 Implement Style Pack Loader
    - Create loader that reads the `style_pack` industry slug from the `businesses` table and returns the
      corresponding `StylePack` instance
    - Discover packs by industry folder: slug `<industry>` resolves to `apps/<industry>/style/`; the loader knows no
      industry by name, so a new industry only adds a folder. In this spec only `professional-services` exists; the
      `construction` pack comes in a later spec
    - An unknown slug raises a clear error naming the slug; several packs coexist in one deployment
    - No global `ACTIVE_STYLE_PACK` env var — selection is per-business via the database column
    - _Requirements: 7.1, 13.1_

- [x] 4. Pure domain logic and rule checks
  - [x] 4.1 Implement claim resolution function
    - Implement `resolve_claims(raw_claims, valid_capture_ids) -> (retained, dropped)` as a pure function
    - Parse each `source_capture_id` string to UUID; drop on parse failure (ValueError, AttributeError)
    - Partition into retained (UUID in valid_capture_ids) and dropped (not in set or unparseable)
    - Return `RetainedClaim` instances for retained, raw `RawClaim` for dropped
    - _Requirements: 8.1, 8.2_

  - [x] 4.2 Implement LengthLimitCheck
    - Implement `LengthLimitCheck` as a `DeterministicCheck`: `len(post_text) <= network.max_length`
    - Return `CheckResult` with passed/failed and human-readable reason on failure
    - _Requirements: 9.1, 9.2, 10.1_

  - [x] 4.3 Implement NumberCoverageCheck
    - Implement `NumberCoverageCheck` as a `DeterministicCheck`: extract digit sequences from `post_text`
      with `re.findall(r"\d+", post_text)`, extract covered numbers from all retained claims' text,
      compute uncovered set
    - Return `CheckResult` with passed/failed and reason listing uncovered numbers
    - A number is "covered" iff it appears verbatim in at least one retained claim's text
    - _Requirements: 8.3, 10.1_

  - [x] 4.4 Implement RuleChecker aggregator
    - Implement `RuleChecker` that runs a list of `DeterministicCheck`s supplied by the style pack
    - Return `DeterministicReport` (`compliant: bool`, `failures: list[CheckResult]`) — compliant iff all
      checks pass
    - Pure, deterministic, synchronous — no Nebius, no DB
    - _Requirements: 7.5, 10.1, 10.2_

  - [x] 4.5 Write property test for network length limit
    - **Property 3: Network Length Limit — No Post Exceeds Its Limit**
    - **Validates: Requirements 7.3, 9.1, 9.2, 10.1**
    - Generate `post_text` of random length and networks with random `max_length` via Hypothesis
    - Assert `passed == (len(post_text) <= max_length)`; assert checker is always invoked and
      `deterministic_compliant == all checks passed`
    - No Nebius, no DB needed — pure function test
    - Tag: `# Feature: skeleton-core, Property 3: Network Length Limit`

  - [x] 4.6 Write property test for sourced numbers
    - **Property 5: Sourced Numbers — Every Number in post_text Is Covered**
    - **Validates: Requirements 8.3, 10.1**
    - Generate `post_text` and claims with random digit sequences via Hypothesis (numbers only in claims,
      numbers only in post, overlapping, large numbers)
    - Assert non-compliant iff uncovered digits exist; reason lists uncovered numbers
    - No Nebius — pure function test
    - Tag: `# Feature: skeleton-core, Property 5: Sourced Numbers`

  - [ ]* 4.7 Write unit tests for claim resolution and rule checks
    - Test resolve_claims with valid UUIDs, invalid UUIDs, malformed strings, empty lists
    - Test LengthLimitCheck at boundary (exact limit, limit+1)
    - Test NumberCoverageCheck with no numbers, all covered, partially uncovered, edge cases
    - _Requirements: 8.1, 8.2, 8.3, 9.1, 9.2_

- [x] 5. Nebius client and domain components
  - [x] 5.1 Implement NebiusClient wrapper
    - Create `NebiusClient` using the `openai` SDK async client with custom `base_url` from Settings
    - Implement `complete(messages, response_schema, model_id, purpose, business_id) -> NebiusResponse`
    - Use `response_format={"type":"json_schema","json_schema":{...}}` for structured output,
      `{"type":"json_object"}` when no schema needed
    - Enforce `NEBIUS_TIMEOUT_S` timeout; on `APITimeoutError` retry once; if retry times out, raise
      `NebiusTimeoutError`
    - Parse response JSON and validate with Pydantic; on parse/validation failure raise `NebiusParseError`
    - On other API errors (auth, rate limit, 5xx) raise `NebiusAPIError`
    - Measure latency, read token usage from `response.usage`, estimate cost from `NEBIUS_MODEL_RATES`,
      write `Nebius_Call_Log` row scoped to business via repository
    - _Requirements: 16.1, 16.2, 17.1, 17.2, 17.3_

  - [x] 5.2 Define domain component protocols
    - Define `Classifier` Protocol: `async classify(content, business_context) -> Classification`
    - Define `Generator` Protocol: `async generate(idea, captures, profile, memory, network,
      style_pack) -> RawPost`
    - Define `LLMReviewer` Protocol: `async review(post_text, style_pack) -> list[AdvisoryFlag]`
    - Define `IdeaGenerator` Protocol: `async generate(capture, context) -> IdeaConcept`
    - Define `BusinessContext` (topics, audience from profile — never the full profile) and
      `Classification` (business_relevant | personal) types
    - _Requirements: 3.1, 7.1, 7.2, 10.3_

  - [x] 5.3 Implement fake components for testing
    - `FakeClassifier`: returns predetermined classification from a queue/strategy — no Nebius, no I/O
    - `FakeGenerator`: returns canned `RawPost` values (with configurable `source_capture_id`s, possibly
      malformed); records received payload as a spy for Property 8
    - `FakeIdeaGenerator`: returns canned idea concepts so the business-relevant branch completes
    - `FakeLLMReviewer`: returns canned `AdvisoryFlag` sets; can flag every post for Property 9
    - `FakeNebiusClient`: raises `NebiusTimeoutError`/`NebiusParseError`/`NebiusAPIError` on demand; raises
      once then succeeds for single-retry-then-success edge case
    - _Requirements: 3.1, 7.1, 10.3, 17.1, 17.2, 17.3_

  - [x] 5.4 Implement NebiusClassifier
    - Implement `NebiusClassifier` using `NebiusClient` with `NEBIUS_FAST_MODEL`
    - Send capture content + business context (topics/audience) with structured output
      `{ "classification": "business_relevant" | "personal" }`
    - Use the style pack's `classification_prompt` template
    - _Requirements: 3.1, 3.3_

  - [x] 5.5 Implement NebiusGenerator
    - Implement `NebiusGenerator` using `NebiusClient` with `NEBIUS_TEXT_MODEL`
    - Assemble prompt from idea, captures, profile (voice samples, trusted sources), memory (owner edits,
      rejected ideas), network, and style pack's `generation_prompt` template
    - Force structured output: `{ "post_text": str, "claims": [{ "text": str, "source_capture_id": str }] }`
    - Parse into `RawPost` Pydantic model
    - _Requirements: 5.2, 7.1, 7.2, 7.3, 7.4, 8.1_

  - [x] 5.6 Implement NebiusLLMReviewer
    - Implement `NebiusLLMReviewer` using `NebiusClient` with `NEBIUS_REVIEW_MODEL`
    - Evaluate style pack's `advisory_rules` against `post_text` using the `review_prompt` template
    - Force structured output: `{ "flags": [{ "rule": str, "flagged": bool, "reason": str }] }`
    - Return `AdvisoryFlag` list — non-blocking, advisory only
    - _Requirements: 10.3, 10.4_

- [x] 6. Pipeline services
  - [x] 6.1 Implement submit_capture service
    - Implement `submit_capture(business_id, content, owner_override=False)`:
      1. Load business context (topics/audience) from the profile
      2. If `owner_override=true`: skip the classifier entirely, store the capture directly as
         `business_relevant` (explicit owner consent), proceed to idea generation
      3. If `owner_override=false` (default): classify via `NEBIUS_FAST_MODEL`; if personal → increment
         `Discarded_Counter`, return `{ discarded_count, override_available: true }`, do NOT persist a
         capture, do NOT store content, do NOT create an idea; if business_relevant → proceed
      4. Store capture (timestamp=now, source_type=manual, classification=business_relevant); generate idea
         via Nebius using `NEBIUS_FAST_MODEL`; store idea with status `new` referencing the capture; return
         the idea
    - Owner override is manual captures only; passive capture sources get no override option
    - Discarded_Counter increments for the original personal classification even if the owner later
      overrides and resubmits
    - _Requirements: 2.1, 2.2, 2.3, 2.5, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 4.4, 6.1, 6.2, 12.1, 12.4_

  - [x] 6.2 Write property test for privacy boundary
    - **Property 1: Privacy Boundary — No Personal Capture Is Persisted**
    - **Validates: Requirements 2.5, 3.1, 3.2, 3.4, 12.4**
    - Generate random capture texts + classification sequences + override flags via Hypothesis
    - Use FakeClassifier, FakeGenerator, FakeIdeaGenerator; real test Postgres via `TEST_DATABASE_URL`
    - Assert: every `captures` row is `business_relevant` and none contains content from a
      personal-classified capture unless `owner_override=true`; `Discarded_Counter == count(personal
      captures)`; personal response contains count and excludes content
    - Test both paths: normal (personal, no override → not stored) and override (personal +
      `owner_override=true` → stored as `business_relevant`; counter still reflects original personal
      classification)
    - Tag: `# Feature: skeleton-core, Property 1: Privacy Boundary`

  - [x] 6.3 Implement generate_content service
    - Implement `generate_content(business_id, idea_id, network_slug)`:
      1. Load the idea (must belong to the business, must be `new`); do NOT change its status yet
      2. Load source captures, profile (voice samples), owner edits, and rejected ideas from memory
      3. Call `generator.generate(...)` via Nebius with `NEBIUS_TEXT_MODEL` → `RawPost`
      4. Resolve claims: `valid_ids = repo.get_capture_ids(business_id)`; partition into retained/dropped
         via `resolve_claims`
      5. Rule check: `rule_checker.check(post_text, retained, network)` → `DeterministicReport`
      6. LLM review: `llm_reviewer.review(post_text, style_pack)` → advisory flags (non-blocking)
      7. Save atomically: in a single DB transaction, save the Content_Post (status `draft`) with retained
         claims and flags, record `non_compliance_reason` from the report, AND set the idea's status to
         `used`
    - If any step 3–6 raises a Nebius error, the transaction never begins — the idea stays `new` and can be
      selected again
    - Surface which claims were dropped and why (unresolved `source_capture_id`) to the caller
    - _Requirements: 5.1, 5.2, 7.1, 7.2, 7.3, 7.4, 7.5, 8.1, 8.2, 8.4, 8.5, 8.6, 10.1, 10.2, 10.4, 10.5,
      11.3, 12.1, 12.2, 12.3, 17.1, 17.2, 17.3_

  - [x] 6.4 Write property test for source traceability
    - **Property 2: Source Traceability — Only Valid-Source Claims Are Retained**
    - **Validates: Requirements 7.4, 8.1, 8.2**
    - Use FakeGenerator returning `RawPost`s with claims referencing a mix of existing capture IDs,
      non-existent IDs, and malformed strings
    - Assert: every saved `Claim.source_capture_id` exists in the business's captures; no dropped claim is
      saved
    - Tag: `# Feature: skeleton-core, Property 2: Source Traceability`

  - [x] 6.5 Write property test for generator context assembly
    - **Property 8: Generator Context Assembly — Memory Shapes Generation**
    - **Validates: Requirements 5.2, 7.2, 14.3**
    - Use FakeGenerator as a spy recording the received payload; real repository provides memory data
    - Generate random profiles, owner edits, and rejected ideas via Hypothesis
    - Assert: the recorded payload contains all voice samples, every stored owner edit, and every rejected
      idea
    - Tag: `# Feature: skeleton-core, Property 8: Generator Context Assembly`

  - [x] 6.6 Write property test for advisory non-blocking
    - **Property 9: Advisory Flags Are Non-Blocking**
    - **Validates: Requirements 10.4**
    - Use FakeLLMReviewer returning arbitrary flag sets; FakeGenerator provides posts; real deterministic
      checker
    - Generate random flag sets and posts via Hypothesis
    - Assert: a flagged post's `deterministic_compliant` equals the deterministic report (unchanged by
      flags); the post can transition `draft → approved` regardless of flags
    - Tag: `# Feature: skeleton-core, Property 9: Advisory Non-Blocking`

  - [x] 6.7 Write property test for Nebius failure atomicity
    - **Property 10: Nebius Failure Atomicity — No Broken Post Is Saved**
    - **Validates: Requirements 17.1, 17.2, 17.3**
    - Use FakeNebiusClient that raises on cue (timeout after retry, parse error, API error); Hypothesis
      picks the failure type
    - Assert: after failure, `content_posts` has no new row for that business/idea, the idea's status is
      still `new` (not `used`), and the service returns a user-readable error
    - Edge case: single timeout then success retries and saves normally, setting the idea to `used` in the
      same transaction as the post
    - Tag: `# Feature: skeleton-core, Property 10: Nebius Failure Atomicity`

  - [x] 6.8 Implement edit_post service
    - Implement `edit_post(business_id, post_id, new_text)`:
      1. Load the post (must belong to the business); record the previous text
      2. Store `Owner_Edit` in memory via `repo.add_owner_edit`
      3. Re-run deterministic checks on the edited text; update `deterministic_compliant` /
         `non_compliance_reason`
      4. Revert status to `draft` (even if it was `approved`)
    - Default: re-run LLM review on edited text (configurable — default re-review)
    - _Requirements: 4.4, 5.1, 5.3, 11.8_

  - [x] 6.9 Implement status transition services
    - Implement `approve_post(business_id, post_id)`: validate `draft → approved`; reject invalid
      transitions with 409 Conflict and current status
    - Implement `mark_posted(business_id, post_id)`: validate `approved → posted`; reject invalid
    - Implement `reject_idea(business_id, idea_id)`: validate `new → rejected`; store rejected idea in
      memory; reject invalid
    - Invalid transitions leave status unchanged
    - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5, 11.6, 11.7, 11.9, 14.1, 14.2_

  - [x] 6.10 Write property test for status transition validity
    - **Property 6: Status Transition Validity**
    - **Validates: Requirements 11.1, 11.2, 11.3, 11.4, 11.5, 11.6, 11.7, 11.8, 11.9, 14.1, 14.4**
    - Generate random sequences of status-update operations for Ideas and Content_Posts via Hypothesis
    - Assert: valid transitions (new→used, new→rejected, draft→approved, approved→posted,
      approved→draft) succeed with expected state
    - Assert: invalid transitions (used→new, rejected→new, used→rejected, posted→draft, posted→approved,
      draft→posted) are rejected, status unchanged
    - Assert: `list_ideas(status='new')` returns only `new` ideas (rejected/used excluded)
    - Tag: `# Feature: skeleton-core, Property 6: Status Transition Validity`

- [x] 7. Checkpoint - Backend pipeline complete
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. API layer
  - [x] 8.1 Implement FastAPI routers for all endpoints
    - Create routers with `/api` prefix, all scoped by `business_id` in the path:
      - `GET /businesses/{id}`, `GET/PUT /businesses/{id}/profile`
      - `POST /businesses/{id}/captures` (submit capture; runs classification or owner override)
      - `GET /businesses/{id}/captures`, `GET /businesses/{id}/discarded-count`
      - `GET /businesses/{id}/ideas` (status query), `POST /businesses/{id}/ideas/{idea_id}/reject`,
        `POST /businesses/{id}/ideas/{idea_id}/generate`
      - `GET /businesses/{id}/posts` (status query), `GET /businesses/{id}/posts/{post_id}`,
        `PUT /businesses/{id}/posts/{post_id}` (edit, reverts to draft),
        `POST .../approve`, `POST .../post` (mark as posted)
      - `GET /businesses/{id}/nebius-logs`
    - Routers are thin: validate input with Pydantic, delegate to service functions
    - Cross-business access returns 404 (scoped queries return nothing; no existence leak)
    - Invalid status transitions return 409 Conflict with current status
    - Nebius failures return 502 with "Content generation failed. Please try again."
    - Load the ContaBu business and profile with the seed loader from task 2.8 (no separate seed here)
    - _Requirements: 1.3, 1.4, 2.3, 6.3, 6.4, 8.4, 8.6, 11.3, 11.6, 11.7, 11.8, 11.9, 13.2, 16.3, 17.4_

  - [ ]* 8.2 Write unit tests for API endpoints
    - Test each endpoint via FastAPI `TestClient`: create/retrieve business profile, submit capture
      (business_relevant and personal paths), override flow, list ideas, reject idea, generate post, get
      post with claims and flags, edit post (reverts to draft), approve, mark posted, list nebius logs
    - Test error cases: cross-business 404, invalid status transition 409, Nebius failure 502
    - _Requirements: 13.2, 13.3, 13.4_

- [x] 9. Web frontend
  - [x] 9.1 Set up React PWA shell, routing, and API client
    - Create mobile-first app shell with three routes: Submit Capture, Idea Board, Post View
    - Implement API client wrapping fetch with base URL from env, error handling, loading/empty/error states
    - Configure PWA manifest and service worker for installability on iOS and Android
    - _Requirements: 15.1, 15.5_

  - [x] 9.2 Implement Submit Capture screen
    - Form with text content input and submit button
    - On submit: call `POST /businesses/{id}/captures`
    - If discarded as personal: display "N item(s) discarded as personal" with Discarded_Counter count,
      keep entered text, show "It's for my business" button that resubmits with `owner_override=true`
    - If business_relevant: navigate to Idea Board
    - Show error state on Nebius failure with retry affordance
    - _Requirements: 3.4, 15.2_

  - [x] 9.3 Implement Idea Board screen
    - Display all ideas with status `new` for the business
    - Each idea shows source origin: "From what you captured on [date] about..." identifying the
      capture(s) the idea originated from
    - Each idea has a "Reject" button that sets status to `rejected` and removes it from the board
    - Tapping an idea initiates content generation (navigates to Post View)
    - _Requirements: 6.2, 6.3, 14.4, 15.3_

  - [x] 9.4 Implement Post View screen
    - Display post text, each claim with its source Capture reference
    - Display rule-check results: deterministic flags (non-compliance reason) and LLM-based advisory flags
      with reasons, shown distinctly
    - Edit button: saves edit, reverts Post_Status to `draft`
    - Approve button: sets Post_Status to `approved`
    - When approved: show "Mark as posted" button that sets Post_Status to `posted`
    - Show dropped-claim reasons when claims were unresolved
    - _Requirements: 8.4, 8.6, 10.4, 10.5, 11.6, 11.7, 11.8, 15.4_

  - [ ]* 9.5 Write web component and property tests
    - Component tests (vitest): render each screen with mocked API responses; assert three screens,
      discarded count message with override button, idea source origin, Reject behavior, post
      claims/sources, rule-check results, advisory flags, edit-reverts-to-draft and approve→posted
      flows
    - Property tests (fast-check): Idea Board filters to `new` ideas for any returned idea list; Post View
      shows every claim's source for any post payload
    - _Requirements: 15.1, 15.2, 15.3, 15.4_

  - [ ]* 9.6 Write Playwright E2E tests
    - E2E flow: submit capture → see idea → generate → review/edit/approve/mark-as-posted
    - Verify discarded-count message on a personal capture and the "It's for my business" override flow
    - _Requirements: 12.1, 15.2, 15.3, 15.4_

  - [ ]* 9.7 Write PWA installability smoke test
    - Verify manifest.json present with correct icons, name, display mode
    - Verify service worker registered
    - Verify installability criteria pass (Lighthouse or Playwright audit)
    - _Requirements: 15.5_

- [ ] 10. Integration and end-to-end tests
  - [ ]* 10.1 Write end-to-end loop integration test with live Nebius
    - Submit a manual capture → classify → idea → generate → draft post with sources and rule-check result
    - Gate behind integration-test marker; skip in CI when `NEBIUS_API_KEY` absent
    - Assert full loop: capture stored, idea created, post saved with claims resolving to real captures,
      `deterministic_compliant` reflects rule checker
    - _Requirements: 12.1, 12.2, 12.3, 12.4_

  - [ ]* 10.2 Write Alembic migration smoke test
    - Run `alembic upgrade head` against `TEST_DATABASE_URL` from an empty DB
    - Assert all tables, indexes, and CHECK constraints exist
    - _Requirements: 13.1, 13.5_

  - [ ]* 10.3 Write Nebius call logging integration test
    - Mock a Nebius call and assert a log row is created with model ID, input/output token counts,
      estimated cost, latency in milliseconds, business ID, and purpose
    - Assert the logs endpoint returns only that business's logs (scoping)
    - _Requirements: 16.1, 16.2, 16.3_

  - [ ]* 10.4 Write config and model ID integration test
    - Set/unset `NEBIUS_TEXT_MODEL`, `NEBIUS_FAST_MODEL`, `NEBIUS_REVIEW_MODEL` env vars; assert configured
      vs documented default model is used
    - Assert SDK `base_url` and API key come from env
    - _Requirements: 18.1, 18.2, 18.3, 18.4_

  - [ ]* 10.5 Write learning demonstrability integration test
    - Edit a post, generate again, assert the generation request included the edit (via spy/FakeGenerator)
    - With a deterministic fake, assert the output reflects the edit
    - _Requirements: 5.1, 5.2, 5.3, 5.4_

- [x] 11. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 12. Live-test follow-ups
  - [x] 12.1 Per-purpose reasoning control
    - Add `NEBIUS_REASONING_BY_PURPOSE` to Settings (default off for `classification`, `idea`, `llm_review`; on for
      `generation`); document it in the Settings docstring, `.env.example` and the backend README
    - `NebiusClient.complete` sends `extra_body={"chat_template_kwargs": {"enable_thinking": False}}` when the
      purpose's reasoning is off, and nothing when it is on or the purpose is unknown
    - Tests with a fake OpenAI client only (no live Nebius): each purpose, override of the setting, unknown purpose
    - _Requirements: 18.5, 18.6_
  - [x] 12.2 Idea title and summary
    - Alembic `0002`: rename `ideas.concept` to `title` (`VARCHAR(80)`, existing values truncated), add
      `ideas.summary`; update the ORM model, `IdeaInput`, `IdeaOut`, `IdeaConcept`, fakes
    - Update `idea.j2` (title at most 80 characters, separate summary); `NebiusIdeaGenerator` returns both fields and
      shortens an over-long title; `submit_capture` stores both; rejected ideas are passed by title
    - `NebiusGenerator` passes `idea.title` and `idea.summary` to the generation prompt (`idea_summary` no longer empty)
    - Idea Board card shows the title as heading, then the summary, then the origin
    - _Requirements: 6.5, 6.6, 7.6, 15.8_
  - [x] 12.3 Networks endpoint and Idea Board wiring
    - `GET /api/businesses/{business_id}/networks` returns `slug`, `display_name`, `max_length` from the business's
      style pack (404 for an unknown business)
    - Idea Board loads networks through the API (loading and error states with retry); remove `NETWORKS` from
      `src/config.ts`
    - _Requirements: 15.7, 19.1, 19.2, 19.3_
  - [x] 12.4 Structured failed checks and the Approve gate
    - `CheckResult.data`; `LengthLimitCheck` and `NumberCoverageCheck` fill it; migration `0002` adds
      `content_posts.failed_checks` (JSONB); generation and edit persist it; `ContentPostOut.failed_checks`
    - Web: `describeFailedChecks`, Approve disabled when `deterministic_compliant` is false with the plain-language
      message, no slugs or ids in the UI; the 409 message on approve is plain-language too
    - _Requirements: 10.2, 15.6_
  - [x] 12.5 Tests for the follow-ups
    - Backend (pytest, fakes only): reasoning flag per purpose, networks endpoint, title/summary round trip and
      80-character cap, summary reaches the generation prompt, failed checks persisted and re-computed on edit
    - Web (vitest + fast-check): Property 11 (messages never show slugs or UUIDs, name every number, Approve disabled),
      Idea Board uses API networks, idea card shows title and summary
    - _Requirements: 6.5, 6.6, 7.6, 10.2, 15.6, 15.7, 15.8, 18.5, 18.6, 19.1_
  - [x] 12.6 Run backend suite, typecheck, build and vitest
    - _Requirements: all_
## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP. All ten property tests (Properties 1–10) are required, not optional
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties; each runs a minimum of 100 Hypothesis iterations
- Unit tests validate specific examples and edge cases
- Integration tests cover the end-to-end loop with live Nebius (gated behind marker)
- LLM-backed components (Classifier, Generator, LLM_Reviewer) are defined as Protocols with fakes for
  testing, so pipeline logic is exercised without network calls
- The DB is real (local PostgreSQL 18 via `TEST_DATABASE_URL`) for property tests that exercise persistence
  and scoping; no Docker on the dev machine
- Apps are two-level: the professional-services style pack lives in `apps/professional-services/style/` and the
  ContaBu business data in `apps/professional-services/businesses/contabu/profile.json`; the skeleton loads the pack
  via the Style Pack Loader and never imports it directly
- Out of scope (later specs): MCP connector, browser extension, informative cards, "Copy & open", the
  `construction` industry app
- All 19 requirements are covered by implementation tasks; all correctness properties have dedicated
  property-based test sub-tasks

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.3"] },
    { "id": 1, "tasks": ["1.2", "2.1", "2.4", "3.1"] },
    { "id": 2, "tasks": ["2.2", "2.3", "3.2", "4.1", "9.1"] },
    { "id": 3, "tasks": ["2.5", "2.6", "2.7", "2.8", "3.3", "4.2", "4.3", "5.1", "9.2", "9.3", "9.4"] },
    { "id": 4, "tasks": ["4.4", "5.2", "9.7"] },
    { "id": 5, "tasks": ["4.5", "4.6", "4.7", "5.3", "5.4", "5.5", "5.6", "9.5"] },
    { "id": 6, "tasks": ["6.1", "6.3", "6.8", "6.9"] },
    { "id": 7, "tasks": ["6.2", "6.4", "6.5", "6.6", "6.7", "6.10", "8.1"] },
    { "id": 8, "tasks": ["8.2", "9.6", "10.1", "10.2", "10.3", "10.4", "10.5"] },
    { "id": 9, "tasks": ["12.1", "12.2", "12.3", "12.4"] },
    { "id": 10, "tasks": ["12.5", "12.6"] }
  ]
}
```
