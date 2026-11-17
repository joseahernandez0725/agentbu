> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Requirements Document

## Introduction

The **skeleton-core** is the shared foundation of ContentBu. It establishes the per-business data model, the capture
pipeline, and the end-to-end loop that turns a single manual capture into one generated text post for the
professional-services style pack (the industry app that the ContaBu business belongs to). Everything else in
ContentBu — the MCP connector and browser extension, informative cards, "Copy & open", the construction industry app
(Master of the Fixes), and the calendar — builds on top of this skeleton in later specs.

Apps are organized on two levels: an **industry** is the app (`apps/<industry>/`, which owns the style pack) and a
**business** is data inside that app (`apps/<industry>/businesses/<business>/profile.json`).

This spec covers three pillars:

1. **Business profile and memory** — the per-business data store holding profile, audience, topics, trusted sources, voice
   samples, hard rules, captures, ideas used and rejected, and owner edits. Learning means this memory shapes the next
   generation, not model training. Learning must be demonstrable: the owner edits a post, and the next post reflects
   that edit.
2. **Capture data model** — the record for incoming material: source type (manual for this milestone), content,
   classification (business-relevant or personal), and timestamp. Every capture is classified on arrival:
   business-relevant material enters memory; personal material is discarded and never reaches the idea board.
3. **End-to-end loop for a single manual capture** — capture → memory → idea board → one generated text post, using the
   Nebius Token Factory (OpenAI-compatible API, Nemotron family for text) and the professional-services style pack.

The skeleton is built in Python 3.14 with FastAPI, SQLAlchemy 2 + Alembic, and PostgreSQL for the backend, and React +
Vite PWA for the web frontend. Reasoning goes through the Nebius Token Factory, an OpenAI-compatible API surface.

## Out of Scope

The following are covered by later specs and are NOT part of skeleton-core:

- The MCP connector and the browser extension (phase-1 capture specs), and photo upload.
- Informative cards and carousels (card rendering).
- "Copy & open" and the calendar. In skeleton-core the owner only marks a post as posted.
- The `construction` industry app (Master of the Fixes) and the new-industry hook.
- WhatsApp, voice notes and video (phases 2 and 3).

## Glossary

- **ContentBu**: The overall system — an AI ghostwriter for small businesses. This spec defines its skeleton core.
- **Industry**: An app of ContentBu, living in `apps/<industry>/` (e.g., `professional-services`, `construction`). An
  industry owns the Style_Pack: its inputs, formats, networks, prompts, industry rules, and visual templates.
- **Business**: A single business entity that uses ContentBu, belonging to one Industry. Each business has its own
  profile and memory, and its data lives in `apps/<industry>/businesses/<business>/profile.json`. In this milestone,
  the ContaBu business (industry `professional-services`) is the sole business.
- **Business_Profile**: The persistent record describing a business: name, description, audience, topics, trusted
  sources, voice samples, and hard rules.
- **Memory**: The per-business data store holding captures, ideas used and rejected, and owner edits. Memory is scoped
  to a single business; no data crosses business boundaries. "Learning" means memory shapes the next generation — not
  that any model is trained on it.
- **Capture**: A single piece of incoming material from any source. Each capture has a source type, content, a
  classification, and a timestamp.
- **Source_Type**: The origin channel of a capture. In this milestone the only source type is `manual`. Other source
  types (MCP connector, browser extension, photo upload) are added by later specs; WhatsApp and voice notes are phase 3
  (after the hackathon).
- **Classification**: The label assigned to a capture on arrival: `business_relevant` or `personal`. Business-relevant
  captures enter memory; personal captures are discarded.
- **Discarded_Counter**: A per-business count of Captures classified as `personal` and discarded. The counter stores
  only the count, never the content of discarded captures.
- **Classifier**: The component of ContentBu that assigns a classification to each capture.
- **Idea**: A content concept derived from one or more business-relevant captures. Each idea records the captures and
  sources it originated from. Ideas live on the Idea_Board.
- **Idea_Title**: The short headline of an Idea, at most 80 characters. Shown as the heading of the Idea_Board card.
- **Idea_Summary**: A separate, longer explanation of an Idea (one or two sentences). It is not part of the title. The
  Generator receives it as context.
- **Failed_Check**: The structured record of one failed deterministic check on a Content_Post: the check slug (an
  internal identifier) plus the data needed to explain it (for example the uncovered numbers). The owner never sees the
  slug; the UI turns the Failed_Check into a plain-language message.
- **Reasoning_Mode**: Whether the Nebius_Reasoner is asked to "think" before answering. It is configured per call
  purpose: off for fast calls (classification, idea, llm_review), on for generation.
- **Idea_Status**: The lifecycle state of an Idea: `new`, `used`, or `rejected`. An Idea starts as `new`, moves to
  `used` when generation is triggered, and moves to `rejected` when the owner rejects it.
- **Idea_Board**: The per-business collection of ideas, each displaying its source origin. The owner selects an idea to
  generate content from it.
- **Content_Post**: A generated piece of content ready for a social network. Each post carries its sources, passes the
  business's hard rules, and respects the target network's length and format limits.
- **Generator**: The component of ContentBu that produces a Content_Post from an Idea using the Nebius_Reasoner and the
  applicable Style_Pack. The Generator returns structured output containing `post_text` and a list of claims, each with
  a `source_capture_id` referencing an existing Capture.
- **Post_Status**: The lifecycle state of a Content_Post: `draft`, `approved`, or `posted`. A Content_Post starts as
  `draft`, moves to `approved` when the owner approves, and moves to `posted` when the owner marks it as posted. Editing
  an approved post reverts its status to `draft`.
- **Nebius_Reasoner**: The reasoning service ContentBu calls to generate text. It exposes an OpenAI-compatible API and
  uses the Nemotron model family for text generation.
- **Nebius_Call_Log**: A persistent record of each call ContentBu makes to the Nebius_Reasoner, storing the model ID,
  input token count, output token count, estimated cost, latency in milliseconds, business ID, and call purpose. Scoped
  per Business.
- **Style_Pack**: The only thing an app adds to the skeleton: its channels, content formats, prompts, visual templates,
  hard rules, and networks. A style pack belongs to an Industry; every business in that industry uses it. A business
  selects its pack through `businesses.style_pack`, which holds the industry slug.
- **Professional_Services_Style_Pack**: The style pack of the `professional-services` industry, in
  `apps/professional-services/style/`. Text-first content: deadlines, rule changes, explainers. Networks: LinkedIn and
  X. Hard rules: no personalized tax advice; every number cites its source. The ContaBu business uses it.
- **Hard_Rule**: A rule defined in the style pack and enforced on every Content_Post. Rules live at two levels: the
  industry defines the rule and the business supplies any data it needs. Professional-services hard rules: no
  personalized tax advice, and every number cites its source.
- **Rule_Checker**: The component of ContentBu that performs deterministic, blocking validation of each Content_Post —
  network length limits and sourced-number coverage. Advisory, non-blocking checks (e.g., "no personalized tax advice")
  are handled by the LLM_Reviewer.
- **LLM_Reviewer**: The component of ContentBu that performs advisory, non-blocking checks on a Content_Post using the
  Nebius_Reasoner. The LLM_Reviewer flags posts that may violate business rules requiring human judgment (e.g., "no
  personalized tax advice"), attaching the flag and reason without blocking the post.
- **Source**: The origin of a Claim in a Content_Post. For this milestone, a Source is a Capture the owner provided.
  Every claim maps to an existing Source via `source_capture_id`. No invented projects, clients, or numbers.
- **Claim**: An assertion within a Content_Post, returned as structured output by the Generator. Each Claim contains a
  `text` field and a `source_capture_id` field referencing an existing Capture. Every Claim must be traceable to an
  existing Source.
- **Network**: A social network a Content_Post targets. Each network defines a maximum length and format constraints.
  The professional-services industry targets LinkedIn and X.
- **Owner_Edit**: A modification the owner makes to a Content_Post. Each edit is stored in Memory and shapes the next
  generation. Editing an approved Content_Post reverts its Post_Status to `draft`.
- **Voice_Sample**: Example content in the business's voice, stored in the Business_Profile. The Generator uses voice
  samples to match the business's tone.
- **Trusted_Source**: A source the business has identified as authoritative for its topics. The Generator prefers
  trusted sources.

## Requirements

### Requirement 1: Business Profile Management

**User Story:** As a business owner, I want ContentBu to store a profile for my business, so that the system knows my
audience, topics, trusted sources, voice, and hard rules.

#### Acceptance Criteria

1. THE ContentBu SHALL create and store a Business_Profile for each Business.
2. THE Business_Profile SHALL contain the fields: name, description, audience, topics, trusted sources, voice samples,
   and hard rules.
3. WHEN a Business_Profile is created, THE ContentBu SHALL store it in the database scoped to that Business.
4. THE ContentBu SHALL retrieve a Business_Profile by its Business identifier.

### Requirement 2: Capture Data Model

**User Story:** As a business owner, I want ContentBu to store what I capture, so that my research material is preserved
with a record of where it came from and when.

#### Acceptance Criteria

1. WHEN a Capture is classified as `business_relevant`, THE ContentBu SHALL store a Capture record with the fields:
   source type, content, classification, and timestamp.
2. THE Capture record SHALL record the source type as `manual` for this milestone.
3. THE Capture record SHALL record the timestamp at the moment the capture is received.
4. THE ContentBu SHALL persist each Capture record to the database scoped to the Business that owns it.
5. THE ContentBu SHALL NOT store a Capture record for any Capture classified as `personal`.

### Requirement 3: Capture Classification

**User Story:** As a business owner, I want ContentBu to separate my business research from my personal browsing, so
that only business-relevant material reaches my idea board and my personal content is never stored, with the option to
override a personal classification when I confirm a capture is for my business.

#### Acceptance Criteria

1. WHEN a Capture is received, THE Classifier SHALL classify it in memory as `business_relevant` or `personal`; the
   classification is not persisted for personal captures.
2. IF a Capture is classified as `personal`, THEN THE ContentBu SHALL increment that Business's Discarded_Counter and
   SHALL NOT write any Capture record, SHALL NOT store the content in Memory, and SHALL NOT present it on the
   Idea_Board.
3. IF a Capture is classified as `business_relevant`, THEN THE ContentBu SHALL store the Capture record in the
   Business's Memory and proceed to idea generation.
4. WHEN a Capture is classified as `personal`, THE ContentBu SHALL notify the owner with the current Discarded_Counter
   count (e.g., "1 item discarded as personal"), displaying only the count and not the content.
5. IF a manual Capture is classified as `personal` and the owner resubmits with `owner_override` set to `true`, THEN
   THE ContentBu SHALL skip the Classifier and store the Capture directly as `business_relevant` with explicit owner
   consent, and SHALL proceed to idea generation.
6. THE owner override SHALL be available for manual captures only. Passive capture sources added in later specs SHALL
   NOT provide an override option.
7. WHEN an owner override is applied, THE Discarded_Counter SHALL still reflect the original `personal` classification,
   and the Capture SHALL be stored as `business_relevant`.

### Requirement 4: Per-Business Memory

**User Story:** As a business owner, I want my business's memory to hold my captures, ideas, and edits, so that
ContentBu can learn my voice and improve over time.

#### Acceptance Criteria

1. THE ContentBu SHALL maintain a Memory for each Business.
2. THE Memory SHALL contain the Business's captures, ideas used and rejected, and owner edits.
3. THE ContentBu SHALL isolate Memory per Business; data from one Business SHALL NOT be accessible from another
   Business's Memory.
4. WHEN the owner edits a Content_Post, THE ContentBu SHALL store the Owner_Edit in that Business's Memory.

### Requirement 5: Learning from Edits

**User Story:** As a business owner, I want my edits to a post to shape the next post ContentBu generates, so that the
system learns my voice and preferences over time.

#### Acceptance Criteria

1. WHEN the owner edits a Content_Post, THE ContentBu SHALL store the Owner_Edit in Memory.
2. WHEN a new Content_Post is generated after an Owner_Edit, THE Generator SHALL use the stored Owner_Edit from Memory
   to shape the new Content_Post.
3. THE ContentBu SHALL make the learning demonstrable: the owner edits a Content_Post, and the next generated
   Content_Post reflects that edit.
4. THE ContentBu SHALL NOT train any model on Memory contents; learning SHALL occur solely through Memory shaping the
   next generation.

### Requirement 6: Idea Board

**User Story:** As a business owner, I want to see content ideas that came from my own research, so that I can turn my
captures into posts with one tap.

#### Acceptance Criteria

1. WHEN a business-relevant Capture is stored in Memory, THE ContentBu SHALL generate an Idea referencing that Capture.
2. THE Idea_Board SHALL display each Idea with its source origin, identifying the Capture or Captures the Idea
   originated from.
3. THE ContentBu SHALL present the Idea_Board scoped to the requesting Business.
4. WHEN the owner selects an Idea, THE ContentBu SHALL initiate content generation from that Idea.
5. EACH Idea SHALL have a title of at most 80 characters and a separate summary. THE ContentBu SHALL store them in
   separate fields (`title`, `summary`) and SHALL NOT join them into a single text.
6. WHEN the idea generator returns a title longer than 80 characters, THE ContentBu SHALL shorten it to 80 characters
   or fewer before saving; the Idea SHALL never be saved with a longer title.

### Requirement 7: Content Generation

**User Story:** As a business owner, I want ContentBu to generate a text post from my selected idea, so that I get
ready-to-use content in my business's voice.

#### Acceptance Criteria

1. WHEN an Idea is selected for content generation, THE Generator SHALL generate a Content_Post using the
   Nebius_Reasoner and the applicable Style_Pack.
2. THE Generator SHALL use the Business's voice samples and Memory to match the business's voice.
3. THE Generator SHALL produce a text Content_Post suitable for the target network defined by the Style_Pack.
4. THE Content_Post SHALL carry the Sources for every claim it contains.
5. THE Generator SHALL pass the generated Content_Post to the Rule_Checker before presenting it to the owner.
6. THE Generator SHALL pass both the Idea_Title and the Idea_Summary to the generation prompt.

### Requirement 8: Source Tracking and Honesty

**User Story:** As a business owner, I want every claim in my posts to link back to a real source, so that my content
is honest and my audience trusts me.

#### Acceptance Criteria

1. WHEN the Generator produces a Content_Post, THE Generator SHALL return structured output containing `post_text`
   and a `claims` list, where each claim contains a `text` field and a `source_capture_id` field referencing an
   existing Capture in the Business's Memory.
2. THE pipeline SHALL perform a deterministic check: for each claim, resolve `source_capture_id` against existing
   Capture IDs in the Business's Memory. Any claim whose `source_capture_id` does not resolve to a real Capture SHALL
   be dropped before the Content_Post is saved.
3. IF any number (digit sequence) in the final `post_text` is not covered by at least one retained claim, THEN THE
   ContentBu SHALL flag the Content_Post as non-compliant.
4. WHEN claims are dropped, THE ContentBu SHALL inform the owner which claims were dropped and why (unresolved
   `source_capture_id`).
5. For this milestone, Sources are Captures only; no external verified sources are used.
6. WHEN the owner views a Content_Post, THE ContentBu SHALL display each retained claim with its source Capture
   reference.

### Requirement 9: Network Length and Format Limits

**User Story:** As a business owner, I want my posts to respect each network's length limits, so that they are accepted
by the platform and display correctly.

#### Acceptance Criteria

1. THE Rule_Checker SHALL enforce the length limit defined for each target Network on every Content_Post.
2. IF a Content_Post exceeds the Network length limit, THEN THE Rule_Checker SHALL flag the Content_Post as
   non-compliant.
3. THE ContentBu SHALL define length limits per Network in the Style_Pack configuration.
4. THE Professional_Services_Style_Pack SHALL define length limits for LinkedIn and X.

### Requirement 10: Hard Rules Enforcement

**User Story:** As a business owner, I want my business's hard rules to be checked on every post, so that I never
publish content that violates them.

#### Acceptance Criteria

1. THE Rule_Checker SHALL perform deterministic, blocking checks on each Content_Post: the network length limit (as
   defined in Requirement 9) and sourced-number coverage (any number in `post_text` must be covered by a retained
   claim, as defined in Requirement 8).
2. IF a Content_Post fails a deterministic check, THEN THE Rule_Checker SHALL flag the Content_Post as non-compliant
   and SHALL report which check failed. THE ContentBu SHALL NOT present a Content_Post as compliant while it has an
   unresolved deterministic violation, and SHALL NOT allow it to be approved (see Requirement 11.10). THE ContentBu
   SHALL expose the result as a list of Failed_Checks (check slug plus explanatory data) alongside the stored
   non-compliance reason, so clients can explain it without parsing text.
3. WHERE a Style_Pack defines advisory Hard_Rules requiring human judgment, THE LLM_Reviewer SHALL review each
   Content_Post using the Nebius_Reasoner. For the Professional_Services_Style_Pack, the advisory rule is: no personalized tax
   advice.
4. IF the LLM_Reviewer flags a Content_Post, THE ContentBu SHALL attach the flag and the reviewer's reason to the
   Content_Post. The Content_Post SHALL NOT be blocked by an advisory flag.
5. THE owner SHALL see the advisory flag and reason and SHALL decide whether to edit or approve the Content_Post.

### Requirement 11: Status Tracking

**User Story:** As a business owner, I want to track the state of my ideas and posts, so that I know what is new, used,
rejected, a draft, approved, or posted.

#### Acceptance Criteria

1. THE ContentBu SHALL assign an Idea_Status to each Idea from the set: `new`, `used`, `rejected`.
2. WHEN an Idea is created, THE ContentBu SHALL set the Idea_Status to `new`.
3. WHEN an Idea is selected for content generation, THE ContentBu SHALL set the Idea_Status to `used` and SHALL create
   a Content_Post with Post_Status `draft`.
4. WHEN the owner rejects an Idea, THE ContentBu SHALL set the Idea_Status to `rejected`.
5. THE ContentBu SHALL assign a Post_Status to each Content_Post from the set: `draft`, `approved`, `posted`.
6. WHEN the owner approves a draft Content_Post, THE ContentBu SHALL set the Post_Status to `approved`.
7. WHEN the owner marks an approved Content_Post as posted, THE ContentBu SHALL set the Post_Status to `posted`.
8. WHEN the owner edits an approved Content_Post, THE ContentBu SHALL revert the Post_Status to `draft`.
9. The Post_Status SHALL advance only in the order: `draft` → `approved` → `posted`, except that editing an approved
   post reverts the Post_Status to `draft`.
10. IF the owner approves a draft Content_Post whose deterministic check result is non-compliant, THEN THE ContentBu
    SHALL refuse the approval, SHALL leave the Post_Status `draft`, and SHALL report the non-compliance reason
    (HTTP 409 Conflict). The owner edits the Content_Post until the deterministic checks pass (editing re-runs them), then approves. Advisory flags (Requirement 10.4) never block approval.

### Requirement 12: End-to-End Loop for a Single Manual Capture

**User Story:** As a business owner, I want to submit a manual capture and receive a generated text post, so that the
core loop works end to end for my business.

#### Acceptance Criteria

1. WHEN a manual Capture is submitted and classified as `business_relevant`, THE ContentBu SHALL execute the loop:
   Capture → Memory → Idea_Board → Content_Post for the Professional_Services_Style_Pack.
2. THE ContentBu SHALL complete the loop using the Nebius_Reasoner for text generation.
3. THE ContentBu SHALL present the resulting Content_Post with its Sources and Rule_Checker validation result.
4. IF a manual Capture is classified as `personal`, THEN THE ContentBu SHALL NOT execute the loop and SHALL discard the
   Capture.

### Requirement 13: Data Persistence and Serialization

**User Story:** As a developer, I want ContentBu to persist and retrieve all data models reliably, so that the system
state survives restarts and the API can serialize data consistently.

#### Acceptance Criteria

1. THE ContentBu SHALL persist Business_Profiles, Captures, Ideas, Content_Posts, and Owner_Edits to PostgreSQL via
   SQLAlchemy 2.
2. THE ContentBu SHALL expose a REST API using FastAPI for creating, retrieving, and updating each data model.
3. THE ContentBu SHALL serialize each data model to JSON for API responses using a consistent schema.
4. FOR ALL data models, serializing to JSON and deserializing back SHALL produce an equivalent object.
5. THE ContentBu SHALL apply database schema changes through Alembic migrations.

### Requirement 14: Idea Rejection

**User Story:** As a business owner, I want to reject ideas I don't like, so that ContentBu learns my preferences and
avoids generating similar ideas in the future.

#### Acceptance Criteria

1. WHEN the owner rejects an Idea, THE ContentBu SHALL set the Idea's status to `rejected`.
2. THE ContentBu SHALL store the rejected Idea in the Business's Memory.
3. WHEN new Ideas are generated, THE Generator SHALL use the stored rejected Ideas from Memory to avoid generating
   similar Ideas.
4. THE Idea_Board SHALL NOT display Ideas with status `rejected`.

### Requirement 15: Minimal Web UI

**User Story:** As a business owner, I want a mobile-first web interface with three screens, so that I can submit
captures, browse my idea board, and review and approve generated posts from my phone.

#### Acceptance Criteria

1. THE ContentBu SHALL provide a React PWA, mobile-first, with three screens: Submit Capture, Idea Board, and Post
   View.
2. WHEN the owner submits a capture on the Submit Capture screen, THE ContentBu SHALL provide a form where the owner
   enters text content and submits a manual capture. WHEN a capture is discarded as personal, THE ContentBu SHALL
   display "N item(s) discarded as personal" with the current Discarded_Counter count.
3. THE Idea Board screen SHALL display all Ideas with status `new` for the Business. Each Idea SHALL show its source
   origin, identifying the Capture or Captures the Idea originated from (e.g., "From what you captured on Tuesday
   about…"). THE Idea Board screen SHALL display a "Reject" button on each Idea. WHEN the owner taps "Reject", THE
   ContentBu SHALL set the Idea's status to `rejected` (per Requirement 14) and SHALL remove it from the Idea Board.
4. THE Post View screen SHALL display the post text, each claim with its source Capture reference, the rule-check
   results (deterministic flags and LLM-based advisory flags with reasons), and an Edit and Approve button. WHEN the
   owner edits the post text, THE ContentBu SHALL save the edit and revert the Post_Status to `draft`. WHEN the owner
   approves, THE ContentBu SHALL set the Post_Status to `approved`, unless the post is deterministically non-compliant,
   in which case the Approve action is refused and the reason is shown (Requirement 11.10; see 15.6). WHEN a Content_Post has Post_Status `approved`,
   THE Post View screen SHALL display a "Mark as posted" button. WHEN the owner taps "Mark as posted", THE ContentBu
   SHALL set the Post_Status to `posted` (per Requirement 11).
5. THE UI SHALL be installable as a PWA on iOS and Android.
6. WHEN a Content_Post has `deterministic_compliant` false, THE Post View screen SHALL disable the Approve button and
   SHALL show a plain-language message built from its Failed_Checks, for example "These numbers have no source: 40.
   Edit the post to remove them or add the source." for the number-coverage check. THE message SHALL name every
   uncovered number, and SHALL NOT contain check slugs, UUIDs or any other raw identifier. A Failed_Check the UI does
   not know SHALL fall back to a generic plain-language message.
7. THE Idea Board SHALL load the networks for the generate action from the Networks endpoint (Requirement 19); the web
   code SHALL NOT hard-code a list of networks. WHILE the networks are loading or failed to load, THE Generate action
   SHALL be unavailable and the card SHALL show a loading or error state with a retry.
8. EACH Idea Board card SHALL show the Idea_Title as its heading, the Idea_Summary below it (when not empty), and the
   source origin.

### Requirement 16: Nebius Call Logging

**User Story:** As a developer, I want every Nebius API call to be logged, so that I can monitor usage, cost, and
latency per business.

#### Acceptance Criteria

1. WHEN the ContentBu calls the Nebius_Reasoner, THE ContentBu SHALL log: model ID, input token count, output token
   count, estimated cost, latency in milliseconds, business ID, and call purpose (e.g., "generation",
   "llm_review").
2. THE log entry SHALL be persisted to the database scoped to the Business.
3. THE ContentBu SHALL expose an endpoint to retrieve Nebius_Call_Logs per Business.

### Requirement 17: Nebius Error Handling

**User Story:** As a business owner, I want ContentBu to handle Nebius failures gracefully, so that a timeout or bad
response doesn't break my workflow or save a broken post.

#### Acceptance Criteria

1. WHEN a Nebius call times out, THE ContentBu SHALL retry once. IF the retry also times out, THEN THE ContentBu SHALL
   surface a clear error message to the owner and SHALL NOT save a partial or broken Content_Post.
2. WHEN the Nebius_Reasoner returns invalid structured output (not parseable as the expected schema), THE ContentBu
   SHALL NOT save the Content_Post. THE ContentBu SHALL surface a clear error message to the owner.
3. THE ContentBu SHALL NOT save any Content_Post in a broken or partial state due to a Nebius error.
4. THE owner SHALL see a human-readable error message (e.g., "Content generation failed. Please try again.") for any
   Nebius failure.

### Requirement 18: Configurable Model IDs

**User Story:** As a developer, I want Nebius model IDs to be configurable via environment variables, so that I can
swap models without changing code.

#### Acceptance Criteria

1. THE ContentBu SHALL read the Nebius model ID for text generation from an environment variable (e.g.,
   `NEBIUS_TEXT_MODEL`).
2. THE ContentBu SHALL read the Nebius model ID for LLM-based review from an environment variable (e.g.,
   `NEBIUS_REVIEW_MODEL`).
3. IF an environment variable is not set, THE ContentBu SHALL use a documented default model ID.
4. THE ContentBu SHALL document the available environment variables and their defaults.
5. THE ContentBu SHALL configure the Reasoning_Mode per call purpose through a setting
   (`NEBIUS_REASONING_BY_PURPOSE`). The default is off for `classification`, `idea` and `llm_review`, and on for
   `generation`. A purpose missing from the setting SHALL keep reasoning on.
6. WHEN the Reasoning_Mode for a purpose is off, THE ContentBu SHALL send `extra_body={"chat_template_kwargs":
   {"enable_thinking": False}}` with that Nebius request. WHEN it is on, THE ContentBu SHALL send no reasoning
   override, leaving the model's default behavior.

### Requirement 19: Networks Endpoint

**User Story:** As a business owner, I want the networks I can publish to come from my industry's style pack, so that
the app offers exactly what my industry supports and a new industry needs no web code change.

#### Acceptance Criteria

1. THE ContentBu SHALL expose `GET /api/businesses/{business_id}/networks`, returning for each Network of the
   business's Style_Pack its `slug`, `display_name` and `max_length`.
2. THE endpoint SHALL return the networks of the business's own Style_Pack only, and SHALL return 404 for an unknown
   business.
3. THE web code SHALL NOT contain a hard-coded list of networks.

## Correctness Properties

The following properties are suitable for property-based testing with Hypothesis (backend, pytest). They verify
invariants of ContentBu's own logic. LLM-dependent steps (classification, generation) are mocked to isolate the
pipeline logic; integration tests with a small number of representative examples cover the live Nebius_Reasoner calls.

### Property 1: Privacy Boundary — No Personal Capture Record Exists in the Database

**Invariant:** No Capture classified as `personal` is ever persisted to the database unless the owner explicitly
overrides with `owner_override=true` (manual captures only). The database contains Capture records only for Captures
classified as `business_relevant` or overridden to `business_relevant` by explicit owner consent.

**Property:** For any sequence of manual Captures submitted to a Business with a mix of `business_relevant` and
`personal` classifications, some with `owner_override=true` and some without, after processing, the database contains
Capture records only for Captures classified as `business_relevant` or personal Captures with `owner_override=true`.
No Capture row with personal content exists unless `owner_override` was explicitly `true`. The Discarded_Counter
equals the count of all `personal`-classified Captures (including those later overridden).

**Test approach:** Generate Captures with random classifications (`business_relevant` and `personal`) and random
`owner_override` flags. After processing, assert that every Capture record in the database corresponds to either a
`business_relevant`-classified Capture or a `personal`-classified Capture with `owner_override=true`. Assert that no
Capture row contains content from a `personal`-classified Capture submitted without override. Verify that the
Discarded_Counter equals the count of all `personal`-classified Captures (including overridden ones). The property
tests both paths: the normal path (personal, no override → not stored) and the override path (personal +
`owner_override=true` → stored as `business_relevant`). This is a core safety property and must be verified with
property-based testing.

### Property 2: Source Traceability — Only Claims With Valid Source Capture IDs Are Retained

**Invariant:** The saved Content_Post contains only claims whose `source_capture_id` resolves to a real Capture in
the Business's Memory. Claims with invalid `source_capture_id` values are dropped before saving.

**Property:** For any structured Generator output containing a mix of valid and invalid `source_capture_id` values,
after the pipeline runs, the saved Content_Post contains only claims whose `source_capture_id` resolved to an
existing Capture. Claims with invalid IDs are absent from the saved post.

**Test approach:** Generate structured Generator outputs with claims referencing a mix of existing Capture IDs and
non-existent IDs (with the Generator's LLM call mocked). After the pipeline runs, assert that every retained claim in
the saved Content_Post has a `source_capture_id` that resolves to an existing Capture, and that no claim with an
invalid `source_capture_id` is present.

### Property 3: Network Length Limit — No Post Exceeds Its Limit

**Invariant:** No Content_Post exceeds the length limit of its target Network.

**Property:** For any Content_Post assigned to a Network, the length of the post text is less than or equal to the
length limit defined for that Network in the Style_Pack. If the Rule_Checker runs, non-compliant posts are flagged.

**Test approach:** Generate Content_Posts of random lengths and assign them to Networks with defined limits. Assert
that the Rule_Checker flags exactly those posts whose length exceeds the limit, and passes those within the limit.

### Property 4: Memory Isolation — No Cross-Business Data Leakage

**Invariant:** Memory, Captures, Ideas, and Content_Posts are scoped per Business; data from one Business never appears
in another Business's views or queries.

**Property:** For any two distinct Businesses A and B, after submitting Captures to A and generating Content_Posts for A,
querying B's Memory, Idea_Board, or Content_Posts returns zero results from A. Every query is scoped to the requesting
Business.

**Test approach:** Create two Businesses, submit Captures to each, and generate content for each. Assert that A's data
is absent from B's queries and vice versa, for all data models.

### Property 5: Sourced Numbers — Every Number in post_text Is Covered by a Retained Claim

**Invariant:** Every digit sequence (number) present in the final `post_text` of a saved Content_Post is covered by
at least one retained claim.

**Property:** For any saved Content_Post, every digit sequence in `post_text` appears in the text of at least one
retained claim. A number in `post_text` not covered by any retained claim causes the post to be flagged as
non-compliant.

**Test approach:** Generate Content_Posts with numbers embedded in `post_text` and numbers embedded in claim text
(with the Generator's LLM call mocked). For each saved post, assert that every digit sequence in `post_text` is
covered by at least one retained claim's text. When a number is uncovered, assert the post is flagged as
non-compliant.

### Property 6: Status Transition Validity

**Invariant:** Idea_Status and Post_Status follow their defined state machines with no invalid transitions.

**Property:** For any sequence of status-update operations applied to an Idea or a Content_Post, each transition is
valid for the corresponding state machine:
- Idea transitions: `new` → `used`, `new` → `rejected`. No other transitions are valid.
- Post transitions: `draft` → `approved` (only while deterministically compliant), `approved` → `posted`, `approved` → `draft` (on edit). No backward
  transition from `posted`, and no skip from `draft` to `posted`.

**Test approach:** Generate random sequences of status-update operations for both Ideas and Content_Posts. Assert that
valid transitions succeed and produce the expected state, while invalid transitions (e.g., `used` → `new`,
`posted` → `draft`, `draft` → `posted`) are rejected and leave the status unchanged.

### Property 7: Data Model Serialization Round-Trip

**Invariant:** Serializing a data model to JSON and deserializing it back produces an equivalent object.

**Property:** For any instance of Business_Profile, Capture, Idea, or Content_Post, the round-trip
`deserialize(serialize(obj)) == obj` holds. Field values, including nested structures and source references, are
preserved.

**Test approach:** Generate random instances of each data model. Serialize to JSON, deserialize back, and assert
equality. This is a standard round-trip property for serialization correctness — essential because the data models are
the backbone of the API and database layers.

## Security and Safety Considerations

### Privacy Boundary

The privacy boundary is a core safety property of ContentBu. Every Capture is classified on arrival:
business-relevant material enters Memory; personal material is never stored — its content and classification are not
persisted. Only the Business's Discarded_Counter is incremented. Personal material never reaches the Idea_Board and
never appears in a Content_Post. The owner is notified with the count (e.g., "1 item discarded as personal"), not the
content. This boundary must be verified with property-based testing (Property 1) and must hold for all capture
sources, not just manual captures. Later specs that add WhatsApp, browser extension, and MCP connector capture
channels inherit this same invariant.

### Honesty Rules

ContentBu only tells the truth. The Generator returns structured output with `post_text` and a list of claims, each
referencing an existing Capture by `source_capture_id`. The pipeline performs a deterministic check: claims whose
`source_capture_id` does not resolve to a real Capture are dropped before the post is saved. Any number in `post_text`
not covered by a retained claim flags the post as non-compliant. For this milestone, sources are Captures only. This
is entirely deterministic — no LLM is involved in the check. It is verified by property-based testing (Properties 2
and 5). No invented projects, clients, or numbers are permitted.

### Per-Business Data Isolation

Memory is scoped to a single Business. No data crosses Business boundaries — a Business's Captures, Ideas, Memory
entries, and Content_Posts are inaccessible from any other Business's context. This isolation is verified by
property-based testing (Property 4) and enforced at the database query layer through Business-scoped queries.

### Secrets Management

API keys for the Nebius_Reasoner and any other external services live only in environment variables and are never
committed to the repository. The repository is public, so no secrets appear in code, configuration files, or
documentation.

### Hard Rules per Business

Hard Rules are defined in the Style_Pack and enforced on every Content_Post in two categories. Deterministic rules —
the network length limit and sourced-number coverage — are checked in code by the Rule_Checker and are blocking: a
post failing a deterministic check is flagged as non-compliant. Advisory rules requiring human judgment — such as
"no personalized tax advice" for professional-services — are checked by the LLM_Reviewer and are non-blocking: the
flag and reason are attached to the post, and the owner decides whether to edit or approve.
