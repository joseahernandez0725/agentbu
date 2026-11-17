> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Design Document — skeleton-core

## Overview

The **skeleton-core** is the shared foundation of ContentBu. It implements three pillars on top of which every later
spec (MCP connector and browser extension, informative cards, "Copy & open", the construction industry app, calendar)
is built:

1. **Business profile and memory** — the per-business data store (profile, captures, ideas used/rejected, owner
   edits). Learning means this memory shapes the next generation, not model training, and the learning must be
   demonstrable.
2. **Capture data model** — the record for incoming manual material, classified on arrival into `business_relevant`
   (persisted) or `personal` (discarded, only a counter increments).
3. **End-to-end loop for a single manual capture** — capture → classify → memory → idea board → one generated text
   post for the professional-services style pack, via the Nebius Token Factory.

**Out of scope here (later specs):** the MCP connector, the browser extension, informative cards, "Copy & open", the
calendar, and the `construction` industry app.

This design covers the backend (Python 3.14, FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL), the web frontend (React +
Vite PWA), the Nebius integration, the style-pack interface, the pipeline orchestration, and the property-based testing
strategy. Two non-negotiable safety invariants drive the design:

- **Privacy boundary:** no capture classified `personal` is ever persisted unless the owner explicitly overrides
  (`owner_override=true`, manual captures only); only a per-business `Discarded_Counter` increments and the owner sees
  the count, never the content. Passive capture sources added in later specs get no override option.
- **Honesty:** the Generator returns structured output (`post_text` + `claims` with `source_capture_id`); the pipeline
  deterministically drops claims that don't resolve to a real capture and deterministically checks that every number in
  `post_text` is covered by a retained claim. Sources are captures only for this milestone.

## Architecture

The system is a layered skeleton with a pluggable style pack. The **skeleton** owns capture, memory, idea board,
generation, rule checks, and the API. The **style pack** is the only thing an app adds: its networks, prompt
templates, and hard-rule definitions. Two runtime tiers communicate over a REST API.

```mermaid
flowchart TB
    subgraph Web["skeleton/web — React + Vite PWA (mobile-first)"]
        SC["Submit Capture screen"]
        IB["Idea Board screen"]
        PV["Post View screen"]
    end
    subgraph API["skeleton/backend — FastAPI (async, Python 3.14)"]
        Routers["API Routers (Pydantic v2)"]
        Services["Service Layer / Pipeline Orchestration"]
        subgraph Components["Domain Components"]
            CLS["Classifier"]
            GEN["Generator"]
            RC["Rule_Checker"]
            LLMR["LLM_Reviewer"]
        end
        Nebius["Nebius Client Wrapper (OpenAI-compatible SDK)"]
        Repo["Repository / Memory (SQLAlchemy 2 async)"]
        SP["Style Pack Loader (plugin)"]
    end
    subgraph DB["PostgreSQL"]
        Tables[(businesses, profiles, captures, ideas, posts, claims, edits, logs)]
    end
    subgraph App["apps/professional-services/style"]
        ProfServ["Professional-services Style Pack (networks, prompts, rules)"]
    end
    subgraph Ext["Nebius Token Factory"]
        NebiusAPI["Nemotron text models (OpenAI-compatible API)"]
    end

    SC --> Routers
    IB --> Routers
    PV --> Routers
    Routers --> Services
    Services --> CLS
    Services --> GEN
    Services --> RC
    Services --> LLMR
    Services --> Repo
    CLS --> Nebius
    GEN --> Nebius
    LLMR --> Nebius
    GEN --> SP
    LLMR --> SP
    RC --> SP
    Repo -->|business.style_pack slug| SP
    SP --> ProfServ
    Nebius --> NebiusAPI
    Nebius -->|logs| Repo
    Repo --> Tables
    Nebius -.->|NEBIUS_* env vars| NebiusAPI
```

**Key architectural decisions and rationale**

- **Async end-to-end.** FastAPI is async, and SQLAlchemy 2.0's async API (with `asyncpg`) keeps the event loop
  unblocked during DB work. The `openai` SDK's async client is used for Nebius. This matters because Cloud Run scales
  to zero and a single instance may serve several concurrent requests.
- **Service layer orchestrates the pipeline.** Routers are thin: they validate input with Pydantic and delegate to
  service functions. The pipeline logic (capture → classify → idea → generate → check → save) lives in services, not
  in routes, so it is testable independently of HTTP and HTTP-independently of the pipeline.
- **Domain components behind interfaces.** `Classifier`, `Generator`, `Rule_Checker`, and `LLM_Reviewer` are defined
  as protocols. The LLM-backed implementations call Nebius; tests substitute fakes/mocks so property-based tests
  exercise pure skeleton logic without network calls.
- **Two-level apps; style pack as a plugin.** An *industry* is the app (`apps/<industry>/`, owning the style pack) and
  a *business* is data inside it (`apps/<industry>/businesses/<business>/profile.json`). The skeleton never imports an
  industry module directly. It loads a `StylePack` instance through a loader that reads the `style_pack` slug from the
  business's database record, which holds an **industry slug** (e.g., `professional-services`, `construction`), and
  returns the corresponding `StylePack`. There is no global `ACTIVE_STYLE_PACK` environment variable; several
  industries run side by side in one deployment. The industry supplies networks, prompt templates, and hard-rule
  definitions; the business supplies the data the rules need. Adding an industry means adding a folder under `apps/`,
  not editing the skeleton. In this spec only `professional-services` exists.
- **Deterministic checks in code, advisory checks via LLM.** Per the requirements, blocking validation (length limit,
  sourced-number coverage) is deterministic and in code; advisory validation (e.g. "no personalized tax advice") uses
  the Nebius_Reasoner and attaches a non-blocking flag with a reason.
- **Repositories enforce business scoping.** Every query takes a `business_id` and filters by it. Cross-business
  isolation is enforced at the data-access layer, not at the route, so it cannot be bypassed by a stray query.

### End-to-end pipeline flow

```mermaid
flowchart TD
    Start([Owner submits manual capture]) --> Check{"owner_override = true?"}
    Check -->|"yes (explicit consent)"| Store["Persist Capture as business_relevant<br/>(classifier skipped)"]
    Check -->|"no (default)"| Cls["Classifier.classify(content)"]
    Cls -->|personal| Disc["Increment Discarded_Counter<br/>Do NOT persist<br/>Return count + override available"]
    Disc --> End1([Owner sees 'N items discarded'])
    End1 -.->|"Owner taps 'It's for my business'"| Start
    Cls -->|business_relevant| Store["Persist Capture (scoped to business)"]
    Store --> IdeaGen["Idea generator derives title + summary from capture<br/>(Nebius, mocked in tests)"]
    IdeaGen --> StoreIdea["Persist Idea (status=new) referencing capture"]
    StoreIdea --> End2([Idea appears on Idea Board])
    End2 --> Sel([Owner selects an Idea])
    Sel --> Gen["Generator.generate(...)<br/>Nebius returns post_text + claims<br/>(idea stays 'new' until post is saved)"]
    Gen --> Resolve["Resolve claims: drop those whose<br/>source_capture_id has no real Capture"]
    Resolve --> RCheck["Rule_Checker: length limit + number coverage<br/>(deterministic, blocking)"]
    RCheck --> Review["LLM_Reviewer: advisory rules<br/>(Nebius, non-blocking flag + reason)"]
    Review --> Save["Save Content_Post (status=draft) + set Idea → used<br/>+ retained Claims + Advisory flags<br/>(single DB transaction)"]
    Save --> End3([Owner reviews Post View])
    End3 --> Edit([Owner edits post])
    Edit --> EditSave["Save Owner_Edit in Memory<br/>Post status → draft"]
    EditSave --> End3
    End3 --> Approve([Owner approves])
    Approve --> Approved["Post status → approved"]
    Approved --> Post([Owner marks as posted])
    Post --> Posted["Post status → posted"]
    EditSave -.re-runs deterministic checks on edited text.-> RCheck
```

### Status machines

```mermaid
stateDiagram-v2
    [*] --> new: Idea created
    new --> used: Atomically with Content_Post creation
    new --> rejected: Owner rejects idea
    used --> [*]
    rejected --> [*]
    note right of used: No used→new, used→rejected (invalid).<br/>new→used happens atomically with<br/>Content_Post creation in the same DB<br/>transaction, not at selection time.
```

```mermaid
stateDiagram-v2
    [*] --> draft: Post created on generation
    draft --> approved: Owner approves
    approved --> posted: Owner marks as posted
    approved --> draft: Owner edits approved post
    note right of posted: No posted→draft, posted→approved (invalid)
    note right of draft: No draft→posted (invalid, must pass through approved)
```

## Components and Interfaces

All skeleton components are defined as Python `Protocol`s so the LLM-backed implementations can be swapped for fakes
during tests. Components live in `skeleton/backend/contentbu/`.

### StylePack

The only thing an app adds. The skeleton loads it via a loader that reads the `style_pack` slug from the business's
database record and never imports an app module directly.

```python
from typing import Protocol

class StylePack(Protocol):
    slug: str                       # industry slug, e.g. "professional-services"
    def network(self, slug: str) -> "Network": ...
    def networks(self) -> dict[str, "Network"]: ...
    @property
    def deterministic_checks(self) -> list["DeterministicCheck"]: ...
    @property
    def advisory_rules(self) -> list["AdvisoryRule"]: ...
    # Prompt templates (Jinja2) used by the LLM-backed components
    generation_prompt: "PromptTemplate"
    idea_prompt: "PromptTemplate"
    classification_prompt: "PromptTemplate"
    review_prompt: "PromptTemplate"
```

The **Style Pack Loader** takes a `style_pack` industry slug (read from the `businesses` table) and returns the
corresponding `StylePack` instance. It discovers packs by scanning `apps/<industry>/style/` and knows no industry by
name, so a new industry only adds a folder. An unknown slug raises a clear error naming the slug. Several industries
can coexist in a single deployment; this spec ships `professional-services` only (`construction` arrives in a later
spec).

```python
@dataclass(frozen=True)
class Network:
    slug: str            # "linkedin" | "x"
    max_length: int      # hard limit enforced by Rule_Checker
    display_name: str

@dataclass(frozen=True)
class AdvisoryRule:
    slug: str            # "no_personalized_tax_advice"
    description: str
    prompt_instruction: str   # injected into the LLM_Reviewer prompt
```

**Professional-services networks:** `x` with `max_length = 280`, `linkedin` with `max_length = 3000`.

### DeterministicCheck (extensible rule engine)

The Rule_Checker runs a list of deterministic checks supplied by the style pack. The skeleton ships reusable checks;
the style pack selects which apply. For professional-services, the configured checks are `LengthLimitCheck` and
`NumberCoverageCheck`.

```python
@dataclass(frozen=True)
class CheckResult:
    check_slug: str
    passed: bool
    reason: str | None = None   # human-readable when failed
    data: dict[str, Any] = field(default_factory=dict)   # structured facts for clients (JSON-serializable)

class DeterministicCheck(Protocol):
    slug: str
    def check(self, post_text: str, claims: list["RetainedClaim"], network: Network) -> CheckResult: ...
```

Skeleton-provided checks:

- `LengthLimitCheck` — `len(post_text) <= network.max_length`. On failure `data = {"length", "max_length",
  "network"}` (network is the display name).
- `NumberCoverageCheck` — every digit sequence in `post_text` appears in the text of at least one retained claim
  (see Data Models → algorithms). On failure `data = {"numbers": [...]}` (the uncovered digit sequences, in order of first appearance in the post).

**Failed checks (structured).** The report's failures are persisted on the post as `content_posts.failed_checks`
(JSONB list of `{"check": slug, "reason": str, "data": {...}}`) next to the free-text `non_compliance_reason`, and
exposed as `failed_checks` in `ContentPostOut`. The web UI builds the owner-facing message from `failed_checks`
(never from the free text, and it never displays `check` slugs). `data` carries only what the explanation needs.

### Classifier

```python
class Classifier(Protocol):
    async def classify(self, content: str, business_context: "BusinessContext") -> "Classification": ...
```

For this milestone the classifier is **LLM-based via Nebius**. It sends the capture content plus the business's
topics/audience (so relevance is judged against that business) and forces structured output:

```json
{ "classification": "business_relevant" | "personal" }
```

`BusinessContext` carries the topics and audience from the Business_Profile (never the full profile). The
LLM-backed implementation is `NebiusClassifier`, which uses `NEBIUS_FAST_MODEL` for classification calls; tests inject
a `FakeClassifier` that returns a predetermined classification, which is what property-based tests use to drive the
privacy boundary.

### IdeaGenerator

```python
class IdeaConcept(BaseModel):
    title: str      # 1..80 characters, the card heading
    summary: str    # separate longer explanation, may be empty

class IdeaGenerator(Protocol):
    async def generate(self, capture: CaptureOut, context: BusinessContext) -> IdeaConcept: ...
```

The idea prompt (`idea.j2`) asks the model for a `title` of at most 80 characters and a one-or-two-sentence `summary`.
`NebiusIdeaGenerator` keeps the first idea, strips both fields, and shortens a title over 80 characters at a word
boundary (ending in "…" within the 80-character budget). The two fields are stored separately in `ideas.title`
(`VARCHAR(80)`) and `ideas.summary` (`TEXT`, default `''`); they are never joined. Alembic migration `0002` renames
`concept` to `title` (truncating existing values to 80 characters), adds `summary`, and adds
`content_posts.failed_checks`. Rejected ideas handed to the prompts are listed by title.

### Generator

```python
class Generator(Protocol):
    async def generate(
        self,
        idea: "Idea",
        captures: list["Capture"],
        profile: "BusinessProfile",
        memory: "GenerationMemory",
        network: Network,
        style_pack: StylePack,
    ) -> "RawPost": ...
```

Inputs:
- `idea` and its source `captures` (the material the post is built from — the honesty sources).
- the idea's `title` and `summary`, both passed to the generation prompt (`idea_title`, `idea_summary`).
- `profile` voice samples (to match tone) and trusted sources.
- `memory`: the `Owner_Edits` (learning) and rejected `Idea`s (preference learning) from the business's memory.
- `network` (length/format target) and `style_pack` (prompt template + hard rules).

Output — structured, forced via `response_format = json_schema`:

```json
{
  "post_text": "...",
  "claims": [
    { "text": "...", "source_capture_id": "<uuid>" }
  ]
}
```

`RawPost` is a Pydantic model: `post_text: str`, `claims: list[RawClaim]` where `RawClaim` has
`text: str` and `source_capture_id: str` (as returned by the model, validated against real captures later). The
LLM-backed implementation is `NebiusGenerator`, which uses `NEBIUS_TEXT_MODEL` for content-post generation; tests
inject a `FakeGenerator` returning canned `RawPost` values so claim resolution and rule checks run against controlled
data.

**Generation prompt constraints (professional-services):** The `generation_prompt` template instructs the model to use bullet
points instead of numbered lists and to never add numbers that are not present in a sourced claim's text. This
prompt-level constraint supports the deterministic `NumberCoverageCheck` — if the model never introduces numbers
outside of sourced claims, the checker is far less likely to flag generated posts, and any number that does appear is
guaranteed traceable.

### Rule_Checker

Pure, deterministic, synchronous. No Nebius, no DB.

```python
class RuleChecker:
    def __init__(self, checks: list[DeterministicCheck]) -> None: ...
    def check(self, post_text: str, claims: list["RetainedClaim"], network: Network) -> "DeterministicReport": ...
```

`DeterministicReport` = `{ compliant: bool, failures: list[CheckResult] }`. A post is non-compliant if any check
fails; the report lists which checks failed and why. This is the blocking gate: a non-compliant post is flagged and
the UI must not present it as compliant while an unresolved violation exists.

### LLM_Reviewer

Advisory, non-blocking. Uses Nebius to evaluate the style pack's `advisory_rules` against `post_text`.

```python
class LLMReviewer(Protocol):
    async def review(self, post_text: str, style_pack: StylePack) -> list["AdvisoryFlag"]: ...
```

Structured output:

```json
{ "flags": [ { "rule": "no_personalized_tax_advice", "flagged": true, "reason": "..." } ] }
```

A flag is attached to the Content_Post with its reason but never blocks it. The owner decides whether to edit or
approve. The LLM-backed implementation is `NebiusLLMReviewer`, which uses `NEBIUS_REVIEW_MODEL` (which defaults to
`NEBIUS_FAST_MODEL`); tests inject a `FakeLLMReviewer`.

### NebiusClient

The single integration point with the Nebius Token Factory. It is OpenAI-compatible, so the `openai` Python SDK is
used with a custom `base_url`. All LLM-backed components go through it, so retry, logging, and error handling live in
one place.

```python
class NebiusClient:
    def __init__(self, settings: Settings) -> None: ...
    async def complete(
        self,
        *,
        messages: list[ChatMessage],
        response_schema: dict | None,   # JSON schema for structured output
        model_id: str,
        purpose: str,                    # "classification" | "generation" | "llm_review" | "idea"
        business_id: UUID,
    ) -> "NebiusResponse": ...
```

**Model selection by purpose** — the caller passes `model_id` based on the operation:

| Purpose | Model ID |
|---|---|
| `classification` | `NEBIUS_FAST_MODEL` |
| `idea` | `NEBIUS_FAST_MODEL` |
| `generation` | `NEBIUS_TEXT_MODEL` |
| `llm_review` | `NEBIUS_REVIEW_MODEL` |

Responsibilities:
- Make the chat-completion call with `response_format={"type":"json_schema","json_schema":{...}}` (or
  `{"type":"json_object"}` when no schema is needed).
- Enforce a timeout. On `APITimeoutError`, **retry once**. If the retry also times out, raise `NebiusTimeoutError`.
- Parse the response JSON and validate it against the provided schema with Pydantic. A parse/validation failure
  raises `NebiusParseError` (the "invalid structured output" case) — the caller must not save any post.
- Measure latency, read token usage from `response.usage`, estimate cost from a per-model rate table in settings,
  and write a `Nebius_Call_Log` row scoped to the business.

### Memory / Repository

```python
class MemoryRepository(Protocol):
    async def add_capture(self, business_id: UUID, capture: "CaptureInput") -> "Capture": ...
    async def list_captures(self, business_id: UUID) -> list["Capture"]: ...
    async def get_capture_ids(self, business_id: UUID) -> set[UUID]: ...
    async def increment_discarded(self, business_id: UUID) -> int: ...
    async def add_idea(self, business_id: UUID, idea: "IdeaInput") -> "Idea": ...
    async def list_ideas(self, business_id: UUID, status: str | None = None) -> list["Idea"]: ...
    async def update_idea_status(self, business_id: UUID, idea_id: UUID, status: str) -> "Idea": ...
    async def save_post(self, business_id: UUID, post: "PostInput") -> "ContentPost": ...
    async def add_owner_edit(self, business_id: UUID, post_id: UUID, prev: str, new: str) -> "OwnerEdit": ...
    async def list_owner_edits(self, business_id: UUID, post_id: UUID | None = None) -> list["OwnerEdit"]: ...
    async def list_rejected_ideas(self, business_id: UUID) -> list["Idea"]: ...
    async def log_nebius_call(self, business_id: UUID, entry: "NebiusLogInput") -> None: ...
    async def list_nebius_logs(self, business_id: UUID) -> list["NebiusCallLog"]: ...
```

Every method takes `business_id` and scopes its query by it. `get_capture_ids` exists specifically so the claim
resolver can resolve `source_capture_id` values against real captures for that business.

## Data Models

### Entity-relationship diagram

```mermaid
erDiagram
    businesses ||--|| business_profiles : has
    businesses ||--|| discarded_counters : has
    businesses ||--o{ captures : owns
    businesses ||--o{ ideas : owns
    businesses ||--o{ content_posts : owns
    businesses ||--o{ owner_edits : owns
    businesses ||--o{ nebius_call_logs : owns
    ideas ||--o{ idea_captures : references
    captures ||--o{ idea_captures : referenced_by
    ideas ||--o{ content_posts : produces
    content_posts ||--o{ claims : has
    captures ||--o{ claims : sourced_by
    content_posts ||--o{ advisory_flags : has
    content_posts ||--o{ owner_edits : edited_by

    businesses {
        uuid id PK
        varchar style_pack "industry slug, e.g. professional-services"
        timestamp created_at
    }
    business_profiles {
        uuid id PK
        uuid business_id FK
        text name
        text description
        jsonb audience
        jsonb topics
        jsonb trusted_sources
        jsonb voice_samples
        jsonb hard_rules
        timestamp created_at
        timestamp updated_at
    }
    discarded_counters {
        uuid id PK
        uuid business_id FK
        int count "default 0"
    }
    captures {
        uuid id PK
        uuid business_id FK
        varchar source_type "manual"
        text content
        varchar classification "business_relevant only"
        timestamp created_at
    }
    ideas {
        uuid id PK
        uuid business_id FK
        varchar status "new|used|rejected"
        varchar title "max 80 chars"
        text summary
        timestamp created_at
        timestamp updated_at
    }
    idea_captures {
        uuid idea_id PK_FK
        uuid capture_id PK_FK
    }
    content_posts {
        uuid id PK
        uuid business_id FK
        uuid idea_id FK
        text post_text
        varchar network
        varchar status "draft|approved|posted"
        bool deterministic_compliant
        text non_compliance_reason
        jsonb failed_checks "structured: check slug + data"
        timestamp created_at
        timestamp updated_at
    }
    claims {
        uuid id PK
        uuid content_post_id FK
        text text
        uuid source_capture_id FK
        timestamp created_at
    }
    advisory_flags {
        uuid id PK
        uuid content_post_id FK
        text rule
        text reason
        timestamp created_at
    }
    owner_edits {
        uuid id PK
        uuid business_id FK
        uuid content_post_id FK
        text previous_text
        text new_text
        timestamp created_at
    }
    nebius_call_logs {
        uuid id PK
        uuid business_id FK
        varchar model_id
        int input_tokens
        int output_tokens
        numeric estimated_cost
        int latency_ms
        varchar purpose
        timestamp created_at
    }
```

### Database schema (SQLAlchemy 2 models)

Models use SQLAlchemy 2.0 `Mapped` / `mapped_column` typed declarations. UUIDs are `PG UUID` (PostgreSQL-native).
JSONB fields use `JSONB`. All `business_id` foreign keys are indexed. Async sessions via `asyncpg`.

The `businesses` table has a `style_pack` column (`VARCHAR`, `NOT NULL`) holding the **industry slug** of that
business (e.g., `professional-services`, `construction`). The Style Pack Loader reads this column to resolve which
`StylePack` to use for a given business; there is no global environment variable.

Key constraints:

- `businesses.style_pack` — `NOT NULL`. Holds the industry slug (e.g., `professional-services`).
- `business_profiles.business_id` — `UNIQUE` (1:1 with business).
- `discarded_counters.business_id` — `UNIQUE` (1:1 with business).
- `captures.classification` — `CHECK (classification = 'business_relevant')`. This column exists so business-relevant
  captures record their classification, but a row can never hold `personal` — that is the privacy boundary made
  enforceable at the schema level and verifiable by property tests. (Owner override stores a capture as
  `business_relevant` with explicit consent; the `personal` label itself is never persisted.)
- `captures.source_type` — `CHECK (source_type = 'manual')` for this milestone (other values arrive in later specs).
- `ideas.status` — `CHECK (status IN ('new','used','rejected'))`.
- `content_posts.status` — `CHECK (status IN ('draft','approved','posted'))`.
- `claims.source_capture_id` — `FK REFERENCES captures(id)`. Because claims are only saved after resolution, every
  stored claim resolves to a real capture. (The resolver filters before insert; the FK is a backstop.)
- `nebius_call_logs.business_id` — indexed; logs are scoped per business.

### Alembic migration approach

- `alembic.ini` at `skeleton/backend/` with the script location pointing to `skeleton/backend/alembic/`.
- The migration env uses the async engine (`async_engine_from_config`) so `revision --autogenerate` and upgrades run
  against the same async stack as the app.
- An initial migration `0001_initial` creates all tables, indexes, and check constraints above. Schema changes in
  later specs each get a new numbered migration; `alembic upgrade head` is the canonical way to apply changes
  (Requirement 13.5).
- CI runs `alembic upgrade head` against a Postgres service container before the test suite, so migrations are always
  exercised. Locally, `alembic upgrade head` runs against the `TEST_DATABASE_URL` database.

### Pydantic v2 API schemas

Request/response models mirror the ORM models but are independent types (no ORM leakage through the API). Nested
structures (e.g. a post response) embed its claims and advisory flags. Naming follows snake_case JSON with
`alias_generator` kept consistent so `serialize → deserialize` round-trips (Property 7).

Example post response:

```python
class ClaimOut(BaseModel):
    id: UUID
    text: str
    source_capture_id: UUID

class AdvisoryFlagOut(BaseModel):
    id: UUID
    rule: str
    reason: str

class ContentPostOut(BaseModel):
    id: UUID
    business_id: UUID
    idea_id: UUID
    post_text: str
    network: str
    status: Literal["draft", "approved", "posted"]
    deterministic_compliant: bool
    non_compliance_reason: str | None
    failed_checks: list[FailedCheckOut]   # structured; the UI builds plain-language text from it
    claims: list[ClaimOut]
    advisory_flags: list[AdvisoryFlagOut]
```

### REST API design

All endpoints are prefixed `/api` and scoped by `business_id` in the path. The ContaBu business is the sole business
for this milestone; it is loaded by the seed loader (`python -m contentbu.seed`) from
`apps/professional-services/businesses/contabu/profile.json`, whose `style_pack` is `professional-services`, so the
demo and tests have a known business.

| Method | Path | Purpose | Body / Query |
|---|---|---|---|
| GET | `/businesses/{id}` | Retrieve a business | — |
| GET | `/businesses/{id}/profile` | Retrieve the business profile | — |
| PUT | `/businesses/{id}/profile` | Update the business profile | profile fields |
| POST | `/businesses/{id}/captures` | Submit a manual capture; runs classification (or owner override) | `{ "content": str, "owner_override": bool }` → `{ "discarded_count": int, "override_available": bool }` or `{ "idea": IdeaOut }` |
| GET | `/businesses/{id}/captures` | List business-relevant captures | — |
| GET | `/businesses/{id}/discarded-count` | Get the discarded counter | — |
| GET | `/businesses/{id}/networks` | Networks of the business's style pack | — → `[{ "slug", "display_name", "max_length" }]` |
| GET | `/businesses/{id}/ideas` | List ideas (default `status=new`) | `status` query |
| POST | `/businesses/{id}/ideas/{idea_id}/reject` | Reject an idea | — |
| POST | `/businesses/{id}/ideas/{idea_id}/generate` | Generate a post from an idea | `{ "network": str }` → `ContentPostOut` |
| GET | `/businesses/{id}/posts` | List posts | `status` query |
| GET | `/businesses/{id}/posts/{post_id}` | Get a post with claims + flags | — |
| PUT | `/businesses/{id}/posts/{post_id}` | Edit post text (saves Owner_Edit, reverts to draft) | `{ "post_text": str }` → `ContentPostOut` |
| POST | `/businesses/{id}/posts/{post_id}/approve` | Approve a draft | — |
| POST | `/businesses/{id}/posts/{post_id}/post` | Mark an approved post as posted | — |
| GET | `/businesses/{id}/nebius-logs` | List Nebius call logs | — |

`POST /captures` is the entry point of the end-to-end loop: if `owner_override` is `true` it skips classification and
stores the capture directly as `business_relevant`; otherwise it classifies, then either bumps the counter (personal,
returning `override_available: true` so the UI can offer the "It's for my business" button) or stores the capture and
produces an idea (business_relevant). `POST /ideas/{id}/generate` runs the rest of the loop: generate, resolve claims,
rule-check, LLM-review, and save a `draft` post while setting the idea to `used` in the same transaction.

### Pipeline service layer

The service functions live in `skeleton/backend/contentbu/services/`. They are async, depend on the component
interfaces (not the LLM implementations), and orchestrate one DB transaction each.

`submit_capture(business_id, content, owner_override=False)`:

1. Load business context (topics/audience) from the profile.
2. If `owner_override` is `true`: skip the classifier entirely. Store the capture directly as
   `business_relevant` (explicit owner consent) and proceed to step 4. This path is available for manual captures
   only; passive capture sources (browser extension, MCP connector — added in later specs; WhatsApp is phase 3) get no override option.
3. If `owner_override` is `false` (default): `classification = await classifier.classify(content, context)` using
   `NEBIUS_FAST_MODEL`.
   - If `personal`: `count = await repo.increment_discarded(business_id)`; return
     `{ discarded_count: count, override_available: true }`. Do **not** persist a capture, do **not** store content,
     do **not** create an idea. The Discarded_Counter increments for the original personal classification even if the
     owner later overrides and resubmits.
   - If `business_relevant`: proceed to step 4.
4. `capture = await repo.add_capture(...)` (timestamp = now, source_type = manual,
   classification = business_relevant); `idea = await idea_generator.generate(capture, context)` via Nebius using
   `NEBIUS_FAST_MODEL`; `await repo.add_idea(...)` with status `new` referencing the capture; return the idea.

`generate_content(business_id, idea_id, network_slug)`:

1. Load the idea (must belong to the business, must be `new`). Do **not** change its status yet.
2. Load source captures, profile (voice samples), owner edits, and rejected ideas from memory.
3. `raw = await generator.generate(...)` (Nebius, structured output, `NEBIUS_TEXT_MODEL`).
4. **Resolve claims:** `valid_ids = await repo.get_capture_ids(business_id)`; partition `raw.claims` into
   `retained` (whose `source_capture_id ∈ valid_ids`) and `dropped` (the rest).
5. **Rule check:** `report = rule_checker.check(raw.post_text, retained, network)`.
6. **LLM review:** `flags = await llm_reviewer.review(raw.post_text, style_pack)` (advisory, non-blocking,
   `NEBIUS_REVIEW_MODEL`).
7. **Save atomically:** in a single DB transaction, save the Content_Post (status `draft`) with retained claims and
   flags, record `non_compliance_reason` and `failed_checks` from the report, **and set the idea's status to `used`**. If any step 3–6
   raises a Nebius error, the transaction never begins — the idea stays `new` and can be selected again. Surface which
   claims were dropped and why to the caller.

`edit_post(business_id, post_id, new_text)`:

1. Load the post (must belong to the business). Record the previous text.
2. `await repo.add_owner_edit(business_id, post_id, previous, new_text)` (learning memory).
3. Re-run deterministic checks on the edited text and update `deterministic_compliant` /
   `non_compliance_reason` / `failed_checks`; keep existing advisory flags or re-review (configurable — default re-review).
4. Revert status → `draft` (even if it was `approved`).

`approve_post`, `mark_posted`, `reject_idea` — validate the transition against the state machine, apply it, and
reject invalid transitions (e.g. `posted → draft`, `draft → posted`, `used → new`) leaving the status unchanged.
`approve_post` additionally enforces the deterministic gate: a draft with `deterministic_compliant == false` is refused
with `InvalidTransitionError` (409, `current_status='draft'`, message carrying `non_compliance_reason`). The owner edits
the post until it passes (`apply_post_edit` re-runs the checks), then approves. Advisory flags never block.

### Claim resolution and number-coverage algorithms

Both are pure functions (no Nebius, no DB beyond reading capture IDs), which is what makes them property-testable.

Claim resolution:

```python
def resolve_claims(raw_claims: list[RawClaim], valid_capture_ids: set[UUID]) -> tuple[list[RetainedClaim], list[RawClaim]]:
    retained, dropped = [], []
    for c in raw_claims:
        try:
            cid = UUID(c.source_capture_id)
        except (ValueError, AttributeError):
            dropped.append(c); continue
        (retained if cid in valid_capture_ids else dropped).append(
            RetainedClaim(text=c.text, source_capture_id=cid))
    return retained, dropped
```

Number coverage (a deterministic check):

```python
import re
def number_coverage(post_text: str, retained: list[RetainedClaim]) -> CheckResult:
    numbers_in_post = list(dict.fromkeys(re.findall(r"\d+", post_text)))  # first-appearance order
    covered: set[str] = set()
    for claim in retained:
        covered |= set(re.findall(r"\d+", claim.text))
    uncovered = [n for n in numbers_in_post if n not in covered]
    if uncovered:
        return CheckResult("number_coverage", passed=False,
                           reason=f"Numbers not covered by a claim: {', '.join(uncovered)}",
                           data={"numbers": uncovered})
    return CheckResult("number_coverage", passed=True)
```

A digit sequence in `post_text` is "covered" iff it appears verbatim in at least one retained claim's text.

### Configuration

A `pydantic-settings` `Settings` class reads from environment variables with documented defaults.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | (required, e.g. `postgresql+asyncpg://...`) | Async DB DSN |
| `NEBIUS_API_KEY` | (required) | Nebius API key (never committed) |
| `NEBIUS_BASE_URL` | `https://api.tokenfactory.nebius.com/v1/` | OpenAI-compatible endpoint |
| `NEBIUS_TEXT_MODEL` | `nvidia/nemotron-3-super-120b-a12b` | Model ID for content post generation |
| `NEBIUS_FAST_MODEL` | `nvidia/Nemotron-3_5-Lightning` | Model ID for classification and idea generation |
| `NEBIUS_REVIEW_MODEL` | `nvidia/Nemotron-3_5-Lightning` (same as fast) | Model ID for LLM-based advisory review |
| `NEBIUS_REASONING_BY_PURPOSE` | `{"classification": false, "idea": false, "llm_review": false, "generation": true}` | JSON map purpose → reasoning on/off (see below) |
| `NEBIUS_TIMEOUT_S` | `30` | Per-call timeout |
| `NEBIUS_MODEL_RATES` | JSON map of model_id → {input_per_1k, output_per_1k} | Cost estimation for logging |

**Reasoning per purpose.** Fast calls do not need chain-of-thought: verified on Nebius, turning it off cut a
classification call from 2.3 s to 0.4 s with the same answer. `NebiusClient.complete` looks up the call's `purpose`
in `NEBIUS_REASONING_BY_PURPOSE`. When the value is `false` it passes
`extra_body={"chat_template_kwargs": {"enable_thinking": False}}` to the OpenAI SDK; when `true` it sends no override,
so the model default (reasoning on) applies. A purpose absent from the map keeps reasoning on. Callers do not decide;
the setting does, so it can be changed without code changes.

Style pack is **per-business**, stored in the `businesses.style_pack` column — there is no global `ACTIVE_STYLE_PACK`
environment variable. Both businesses run side by side in one deployment.

The default `NEBIUS_MODEL_RATES` encodes the verified per-model costs (per 1K tokens):

- `nvidia/nemotron-3-super-120b-a12b` → `{input_per_1k: 0.0003, output_per_1k: 0.0009}` (from $0.30/1M in, $0.90/1M out)
- `nvidia/Nemotron-3_5-Lightning` → `{input_per_1k: 0.00006, output_per_1k: 0.00024}` (from $0.06/1M in, $0.24/1M out)

Defaults are documented in `skeleton/backend/README.md` and in the Settings module docstring (Requirement 18.4). If
an env var is unset, the documented default is used (Requirement 18.3). API keys live only in env, never in the repo
(secrets management rule).


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system —
essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable
specifications and machine-verifiable correctness guarantees.*

The first seven properties mirror the correctness properties in the requirements. The prework analysis of all 18
requirements surfaced three additional testable properties (8–10) that validate learning-context assembly,
advisory-flag non-blocking semantics, and Nebius-failure atomicity. These are included for comprehensive coverage of
the testable acceptance criteria.

### Redundancy review across properties

Before writing the properties, I reviewed all testable criteria from the prework and consolidated redundancy:

- **Length (9.x) and sourced-numbers (8.3)** validate different algorithms and stay separate. The composed rule
  report (10.2: `compliant == all checks passed`) is implied by testing each check and is asserted as part of
  Property 3/5 test approaches — not a separate property.
- **7.5 (every post passes through the Rule_Checker)** is implied by Properties 3 and 5: the saved post's
  `deterministic_compliant` reflects the checker, so the checker must have run. Folded into those test approaches.
- **14.4 (Idea Board excludes rejected ideas)** is a consequence of the status machine + listing filter and is folded
  into Property 6 as an additional assertion.
- **3.4 (discarded count, not content)** is part of the privacy boundary and folded into Property 1.
- **5.2, 7.2, 14.3 (Generator uses voice samples / owner edits / rejected ideas)** all assert that the generation
  request payload includes the right memory context. Combined into a single Property 8 (Generator Context Assembly).
- **17.1, 17.2, 17.3 (no partial save on Nebius failure)** generalize to one Property 10 (Nebius Failure Atomicity).
- **6.1 (each business-relevant capture → exactly one idea)** is a fixed 1:1 pipeline step for this milestone; kept
  as an integration test in the Testing Strategy rather than a PBT property to avoid over-proliferation.

### Property 1: Privacy Boundary — No Personal Capture Is Persisted

*For any* sequence of manual captures submitted to a business with an arbitrary mix of `business_relevant` and
`personal` classifications, after processing, the database contains Capture records only for captures classified
`business_relevant` — **unless `owner_override` was explicitly `true`**. No Capture row holds content from a
`personal`-classified capture submitted without override, and the response for any `personal` capture contains only the
Discarded_Counter count, never the submitted content.

**Validates: Requirements 2.5, 3.1, 3.2, 3.4, 12.4**

- **Code path:** `services.submit_capture` → `Classifier.classify` → `MemoryRepository.add_capture` /
  `increment_discarded`. The personal branch (no override) never calls `add_capture`. When `owner_override=true`, the
  classifier is skipped and the capture is stored directly as `business_relevant`.
- **Mocking:** `FakeClassifier` returns a predetermined `business_relevant`/`personal` label per capture (no Nebius).
  The DB is a real (test) Postgres exercised through the async session. Hypothesis generates random capture texts and
  random classification sequences; `FakeGenerator`/`FakeIdeaGenerator` return canned ideas so the business-relevant
  branch completes without Nebius.
- **Assertion:** every `captures` row is `business_relevant` and none contains a string from a personal-classified
  capture **unless `owner_override` was explicitly `true`**; `Discarded_Counter == count(personal captures)`; the
  submit response for personal captures contains the count and excludes the content string. The property tests both
  the normal path (personal, no override → not stored) and the override path (personal + `owner_override=true` →
  stored as `business_relevant`; the Discarded_Counter still reflects the original personal classification). Owner
  override is explicit consent for manual captures only; passive capture sources added in later specs do not get an
  override option.

### Property 2: Source Traceability — Only Valid-Source Claims Are Retained

*For any* structured Generator output containing a mix of valid and invalid `source_capture_id` values, after the
pipeline runs, the saved Content_Post contains only claims whose `source_capture_id` resolves to an existing Capture
in the business's memory; claims with unresolved IDs are absent.

**Validates: Requirements 7.4, 8.1, 8.2**

- **Code path:** `resolve_claims` (pure function in `services.generation`) filters `RawClaim`s against
  `MemoryRepository.get_capture_ids(business_id)` before insert; FK on `claims.source_capture_id` is a backstop.
- **Mocking:** `FakeGenerator` returns `RawPost`s with arbitrary claim lists (random `source_capture_id` strings —
  valid UUIDs that may or may not match existing captures, plus malformed strings). No Nebius. The resolver and the
  repository are real.
- **Assertion:** every saved `Claim.source_capture_id` exists in the business's captures; no dropped claim is saved.

### Property 3: Network Length Limit — No Post Exceeds Its Limit

*For any* Content_Post assigned to a Network, the Rule_Checker flags the post as non-compliant if and only if the
length of `post_text` exceeds the length limit defined for that Network in the Style_Pack.

**Validates: Requirements 7.3, 9.1, 9.2, 10.1**

- **Code path:** `RuleChecker.check` runs `LengthLimitCheck` (`len(post_text) <= network.max_length`); result drives
  `content_posts.deterministic_compliant` and `non_compliance_reason`.
- **Mocking:** `FakeGenerator` produces posts of arbitrary length; no Nebius, no DB needed for the check itself (the
  check is a pure function). Hypothesis generates `post_text` of random length and networks with random `max_length`.
- **Assertion:** `passed == (len(post_text) <= max_length)`; the saved post's compliant flag matches. Also asserts
  7.5/10.2: the checker is always invoked and `deterministic_compliant == all checks passed`.

### Property 4: Memory Isolation — No Cross-Business Data Leakage

*For any* two distinct businesses A and B, after submitting captures to each and generating content for each,
querying B's memory, idea board, captures, posts, owner edits, and Nebius logs returns zero results originating from
A, and vice versa.

**Validates: Requirements 1.3, 2.4, 4.3, 6.3, 16.2**

- **Code path:** every `MemoryRepository` method filters by `business_id`; every API route passes the path
  `business_id` through to the repository.
- **Mocking:** `FakeClassifier`/`FakeGenerator`/`FakeLLMReviewer` remove Nebius; the DB is real. Hypothesis generates
  two businesses with random data and assigns each capture/post to one of them.
- **Assertion:** for each data model, A's records are absent from B's scoped queries and vice versa.

### Property 5: Sourced Numbers — Every Number in post_text Is Covered

*For any* saved Content_Post, every digit sequence in `post_text` appears in the text of at least one retained claim.
A number in `post_text` not covered by any retained claim causes the post to be flagged non-compliant.

**Validates: Requirements 8.3, 10.1**

- **Code path:** `NumberCoverageCheck` (pure function) computes
  `set(re.findall(r"\d+", post_text)) - union(re.findall(r"\d+", claim.text) for retained claims)`.
- **Mocking:** `FakeGenerator` returns posts with random numbers embedded in `post_text` and claim texts; no Nebius.
  Hypothesis generates random `post_text`/claims including digit sequences and edge cases (numbers only in claims,
  numbers only in post, overlapping, large numbers).
- **Assertion:** non-compliant iff `uncovered` is non-empty; the reason lists the uncovered numbers.

### Property 6: Status Transition Validity

*For any* sequence of status-update operations applied to an Idea or a Content_Post, each transition is valid for
its state machine; invalid transitions are rejected and leave the status unchanged.

- Idea: `new → used`, `new → rejected`. No `used → new`, `rejected → new`, `used → rejected`.
- Post: `draft → approved` **only while `deterministic_compliant` is true**, `approved → posted`,
  `approved → draft` (on edit). No `posted → draft`, `posted → approved`, `draft → posted`. Approving a non-compliant
  draft is refused (409, status unchanged, reason reported); an edit re-runs the checks, so a fixed post becomes
  approvable and an edit that introduces a violation makes it non-approvable again.
- The new-ideas listing contains only ideas with `status == new` (rejected/used are excluded).

**Validates: Requirements 10.2, 11.1, 11.2, 11.3, 11.4, 11.5, 11.6, 11.7, 11.8, 11.9, 11.10, 14.1, 14.4**

- **Code path:** `services.approve_post`, `mark_posted`, `edit_post`, `reject_idea`, and the listing filter
  `list_ideas(status='new')`. Transition validation lives in the service layer. The `new → used` transition happens
  atomically with Content_Post creation in the `generate_content` save transaction — never at idea selection time.
- **Mocking:** pure state-machine logic; no Nebius. The DB may be real or an in-memory fake repository; Hypothesis
  generates random sequences of operations.
- **Assertion:** valid transitions produce the expected status; invalid ones (including approving a non-compliant
  draft, whose error carries the non-compliance reason) are rejected and the status is unchanged;
  `deterministic_compliant` always matches the last edit; `list_ideas(new)` returns only `new` ideas.

### Property 7: Data Model Serialization Round-Trip

*For any* instance of Business_Profile, Capture, Idea, or Content_Post (including nested claims and source
references), `deserialize(serialize(obj)) == obj`.

**Validates: Requirements 13.3, 13.4**

- **Code path:** Pydantic v2 `*_Out` schemas with a consistent `alias_generator`; `model_dump_json` /
  `model_validate_json`.
- **Mocking:** none — pure serialization. Hypothesis generates random valid instances via schema-aware strategies.
- **Assertion:** round-trip equality, including nested structures and UUID/JSONB fields.

### Property 8: Generator Context Assembly — Memory Shapes Generation

*For any* business with voice samples, stored owner edits, and rejected ideas, the generation request payload sent to
Nebius includes the voice samples, the owner edits, and the rejected ideas.

**Validates: Requirements 5.2, 7.2, 14.3**

- **Code path:** `services.generate_content` assembles the Generator's memory payload from the profile (voice
  samples), `list_owner_edits`, and `list_rejected_ideas`, then calls `Generator.generate`.
- **Mocking:** `FakeGenerator` records the payload it receives (a spy); the real repository provides the memory data.
  No Nebius call leaves the process. Hypothesis generates random profiles/edits/rejected-ideas.
- **Assertion:** the recorded payload contains all voice samples, every stored owner edit, and every rejected idea.
  This makes learning demonstrable at the wiring level (the next generation is fed the edit memory).

### Property 9: Advisory Flags Are Non-Blocking

*For any* Content_Post the LLM_Reviewer flags, the flag and reason are attached to the post but `deterministic_compliant`
and the post's `status` are unaffected by the advisory flag; the post remains approvable.

**Validates: Requirements 10.4**

- **Code path:** `services.generate_content` saves `advisory_flags` independently of the deterministic report and the
  status (`draft`). Approval does not require zero advisory flags.
- **Mocking:** `FakeLLMReviewer` returns arbitrary flag sets; `FakeGenerator` provides posts; the deterministic
  checker is real. Hypothesis generates random flag sets and posts.
- **Assertion:** a flagged post's `deterministic_compliant` equals the deterministic report (unchanged by flags), and
  the post can transition `draft → approved` regardless of flags (when it is deterministically compliant; a
  deterministic violation, unlike an advisory flag, blocks approval — Property 6).

### Property 10: Nebius Failure Atomicity — No Broken Post Is Saved

*For any* Nebius failure during generation (timeout that fails the single retry, invalid structured output, or API
error), no Content_Post is saved and a human-readable error is surfaced to the owner.

**Validates: Requirements 17.1, 17.2, 17.3**

- **Code path:** `NebiusClient.complete` raises `NebiusTimeoutError` (after one retry) or `NebiusParseError`;
  `services.generate_content` does not catch these into a save — no `save_post` runs on the failure path. Because the
  idea status is only set to `used` inside the same DB transaction that saves the post, a failure before that
  transaction leaves the idea at `new`.
- **Mocking:** a `FakeNebiusClient` (or a `NebiusClient` with the SDK transport stubbed) that raises on cue;
  Hypothesis picks the failure type. The repository is real so we can assert zero rows were created.
- **Assertion:** after a failure, `content_posts` has no new row for that business/idea, the idea's status is still
  `new` (not `used`), and the service returns a user-readable error. (Edge case also covered: a single timeout
  followed by success retries and saves normally, setting the idea to `used` in the same transaction as the post.)

### Property 11: Owner-Facing Messages Never Expose Internal Identifiers
*For any* set of failed checks on a post, the plain-language message shown to the owner names every uncovered number
and contains no check slug and no UUID, and the Approve button is disabled whenever `deterministic_compliant` is false.

**Validates: Requirements 15.6**
- **Code path:** web `describeFailedChecks(failed_checks)` and `PostBody`.
- **Test approach (fast-check, vitest):** generate arbitrary lists of number-coverage, length-limit and unknown-slug
  failed checks (random slugs, numbers, lengths). Assert the message contains every number, matches no slug string and
  no UUID pattern, and that the rendered Approve button is disabled.
## Error Handling

### Nebius failures

- **Timeout:** `NebiusClient` sets `NEBIUS_TIMEOUT_S`. On `APITimeoutError` it retries **once**. If the retry also
  times out, it raises `NebiusTimeoutError`. The generation service does not save any post and returns an HTTP 502 with
  the message "Content generation failed. Please try again." (Requirement 17.1, 17.4). A single timeout that succeeds
  on retry is transparent to the caller.
- **Invalid structured output:** if the model's JSON does not parse or fails Pydantic validation against the expected
  schema, `NebiusClient` raises `NebiusParseError`. No post is saved; the owner sees "Content generation failed.
  Please try again." (Requirement 17.2, 17.4). The raw malformed payload is logged for debugging (without being
  shown to the owner).
- **API errors** (auth, rate limit, 5xx): raised as `NebiusAPIError`; same no-save, clear-message behavior
  (Requirement 17.3).
- **Atomicity:** the generation service writes the Content_Post, claims, flags, **and the idea status update to
  `used`** inside a single DB transaction. A Nebius failure occurs before the transaction begins, so there is nothing
  to roll back and the idea stays `new`; the "no partial save" invariant holds structurally.

### Pipeline invariants that surface as errors

- **Invalid status transitions:** the service rejects `used → new`, `rejected → new`, `used → rejected`,
  `posted → draft`, `posted → approved`, and `draft → posted` with HTTP 409 Conflict and the current status, leaving
  the status unchanged. Approving a draft whose `deterministic_compliant` is false is also refused with 409 (current
  status `draft`) and the `non_compliance_reason`; the owner edits the post until the checks pass.
- **Cross-business access:** a request for business B's resource that belongs to business A returns 404 (scoped
  queries return nothing; we do not leak existence).
- **Unresolved source_capture_id:** dropped claims are reported to the owner (Requirement 8.4) but do not fail
  generation — the post is saved with only the retained claims and its compliance flag.
- **Non-compliant deterministic checks:** the post is still saved as a `draft` but flagged non-compliant with the
  reason; it is never presented as compliant while an unresolved violation exists (Requirement 10.2), and
  `approve_post` refuses it with 409 until an edit makes it pass (Requirement 11.10). Advisory flags never block
  (Requirement 10.4).

### Frontend error and empty states
- **Approve gate (Req 15.6).** `PostBody` disables Approve when `deterministic_compliant` is false and renders a
  plain-language message from `failed_checks` through a pure `describeFailedChecks` function: `number_coverage` →
  "These numbers have no source: 40. Edit the post to remove them or add the source."; `length_limit` → "This post is
  312 characters and LinkedIn allows 280. Shorten it by 32." Unknown checks fall back to a generic sentence. Slugs and
  ids are never rendered. The same function builds the message for any 409 on approve.
- **Networks (Req 15.7, 19).** The Idea Board reads `GET /networks` once (React Query, shared by all cards). Until
  it loads the Generate button is disabled; on failure an error state with retry replaces the network select.

- Each screen has empty, loading, and error states. The Post View shows dropped-claim reasons, deterministic
  non-compliance reasons, and advisory flags distinctly. A Nebius failure on the Submit Capture or generation flow
  shows the human-readable error with a retry affordance.
- **Submit Capture override:** when a capture is discarded as personal, the UI keeps the entered text and shows an
  "It's for my business" button. Tapping it resubmits the capture with `owner_override=true`, which stores it as
  `business_relevant` and proceeds to idea generation. Passive capture sources added in later specs get no override
  button.

## Testing Strategy

**Dual approach:** property-based tests (Hypothesis, backend) verify universal invariants over wide input spaces;
example/integration tests verify wiring, specific scenarios, and external behavior. The web layer uses vitest +
fast-check for component/property tests and Playwright for the three-screen flows.

### Property-based tests (backend, pytest + Hypothesis)

Each property test runs a minimum of 100 iterations and is tagged
`# Feature: skeleton-core, Property N: <property text>`. LLM-backed components are replaced with fakes/spies so the
tests exercise skeleton logic, not Nebius.

| Property | Fakes used | What varies (Hypothesis strategy) | What is asserted |
|---|---|---|---|
| 1 Privacy Boundary | FakeClassifier, FakeGenerator, FakeIdeaGenerator | random capture texts + classification sequences + override flag | only business_relevant rows stored (unless override=true); counter == personal count; response excludes personal content |
| 2 Source Traceability | FakeGenerator | RawPost claims with random/valid/malformed source_capture_id | only resolvable claims saved |
| 3 Network Length Limit | FakeGenerator | random post_text length + network max_length | non-compliant iff len > max; checker always invoked; compliant == all checks pass |
| 4 Memory Isolation | FakeClassifier, FakeGenerator, FakeLLMReviewer | two businesses + random data assignment | zero cross-business leakage across all models |
| 5 Sourced Numbers | FakeGenerator | random post_text + claims with digit sequences | non-compliant iff uncovered digits exist |
| 6 Status Transitions | none (pure logic) | random sequences of status operations | valid transitions succeed; invalid rejected, status unchanged; new-listing excludes non-new |
| 7 Serialization Round-Trip | none | random model instances | deserialize(serialize(obj)) == obj |
| 8 Generator Context Assembly | FakeGenerator (spy) | random profiles, edits, rejected ideas | payload includes voice samples, edits, rejected ideas |
| 9 Advisory Non-Blocking | FakeLLMReviewer, FakeGenerator | random flag sets + posts | flags attached; compliant/status unaffected; still approvable (if deterministically compliant) |
| 10 Nebius Failure Atomicity | FakeNebiusClient (raises) | failure type (timeout/parse/api) | no post saved; idea stays new; clear error; single-retry-then-success still saves |

**Mocking approach (how components are mocked):**

- `FakeClassifier` implements `Classifier` and returns a label from a queue/strategy — no Nebius, no I/O. This is what
  lets Property 1 drive the privacy boundary over arbitrary classification sequences.
- `FakeGenerator` implements `Generator` and returns canned `RawPost` values (possibly with malformed
  `source_capture_id`s) and, for Property 8, records the payload it received as a spy. No Nebius.
- `FakeIdeaGenerator` returns canned idea titles and summaries so the business-relevant branch completes end to end in tests.
- `FakeLLMReviewer` returns canned `AdvisoryFlag` sets; for Property 9 it can flag every post to test non-blocking.
- `FakeNebiusClient` raises `NebiusTimeoutError` / `NebiusParseError` / `NebiusAPIError` on demand; for the
  single-retry-then-success edge case it raises once then succeeds. Properties 1–9 use the component fakes; Property 10
  targets the client itself.
- The **DB is real** — local PostgreSQL 18 via `TEST_DATABASE_URL` (a separate test database, not the dev database).
  There is **no Docker** on the dev machine; CI may use a Postgres service container (GitHub Actions service
  container or similar). This applies to Properties 1, 2, 4, 8, 9, 10 so that persistence and scoping are genuinely
  exercised. Properties 3, 5, 6, 7 are pure and need no DB (an in-memory fake repository suffices for 6).

### Example and integration tests

- **End-to-end loop (Req 12):** one or two representative captures through the live Nebius_Reasoner (gated behind an
  integration-test marker; skipped in CI when `NEBIUS_API_KEY` is absent). Asserts capture → idea → draft post with
  sources and a rule-check result.
- **Persistence + API (Req 13):** round-trip each model through the DB and through the FastAPI `TestClient`; assert
  every endpoint creates/retrieves/updates correctly.
- **Alembic smoke (Req 13.5):** `alembic upgrade head` against the `TEST_DATABASE_URL` (local PostgreSQL 18) from an
  empty DB succeeds and all tables exist.
- **Nebius logging (Req 16):** a mocked Nebius call produces a log row with model ID, tokens, cost, latency, business
  ID, purpose; the logs endpoint returns only that business's logs.
- **Config (Req 18):** set/unset `NEBIUS_TEXT_MODEL` / `NEBIUS_FAST_MODEL` / `NEBIUS_REVIEW_MODEL` and assert the
  configured vs documented default model is used; assert the SDK base_url/key come from env.
- **Learning demonstrability (Req 5.3):** integration test with a scripted fake — edit a post, generate again, assert
  the generation request included the edit (Property 8) and, with a deterministic fake, that the output reflects it.
- **Pipeline steps:** each capture → exactly one idea referencing it (Req 6.1); selecting an idea initiates generation
  (Req 6.4); dropped-claim reporting (Req 8.4); owner override stores the capture as `business_relevant` and proceeds
  to idea generation while the Discarded_Counter still reflects the original personal classification.

### Web tests (vitest + fast-check + Playwright)

- **Component/unit (vitest):** render each screen with mocked API responses; assert the three screens, the discarded
  count message with "It's for my business" override button, idea source origin, Reject behavior, post claims/sources,
  rule-check results, advisory flags, and the edit-reverts-to-draft and approve→posted flows.
- **Property (fast-check):** e.g. the Idea Board filters to `new` ideas for any returned idea list; the Post View
  shows every claim's source for any post payload.
- **E2E (Playwright):** submit capture → see idea → generate → review/edit/approve/mark-as-posted; verify the
  discarded-count message on a personal capture and the "It's for my business" override flow.
- **PWA smoke (Req 15.5):** manifest + service worker present; installability criteria pass.

### PBT applicability note

PBT applies to the skeleton because the safety-critical logic is pure or mockable: the Rule_Checker checks, claim
resolution, number coverage, status-machine validation, and serialization are pure functions; the privacy boundary,
memory isolation, context assembly, advisory non-blocking, and Nebius-failure atomicity are testable with the LLM
components faked. The only behaviors unsuitable for PBT — live Nebius calls, DB wiring, UI rendering, config presence
— are covered by integration/example/smoke tests with 1–3 representative cases, not property tests.
