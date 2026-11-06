# Requirements Document

## Introduction

The **skeleton-core** is the shared foundation of ContentBu. It establishes the per-business data model, the capture
pipeline, and the end-to-end loop that turns a single manual capture into one generated text post for the ContaBu style
pack. Everything else in ContentBu — additional capture channels, the Master of the Fixes style pack, media rendering,
the calendar, and auto-publishing — builds on top of this skeleton.

This spec covers three pillars:

1. **Business profile and memory** — the per-business data store holding profile, audience, topics, trusted sources, voice
   samples, hard rules, captures, ideas used and rejected, and owner edits. Learning means this memory shapes the next
   generation, not model training. Learning must be demonstrable: the owner edits a post, and the next post reflects
   that edit.
2. **Capture data model** — the record for incoming material: source type (manual for this milestone), content,
   classification (business-relevant or personal), and timestamp. Every capture is classified on arrival:
   business-relevant material enters memory; personal material is discarded and never reaches the idea board.
3. **End-to-end loop for a single manual capture** — capture → memory → idea board → one generated text post, using the
   Nebius Token Factory (OpenAI-compatible API, Nemotron family for text) and the ContaBu style pack.

The skeleton is built in Python 3.12 with FastAPI, SQLAlchemy 2 + Alembic, and PostgreSQL for the backend, and React +
Vite PWA for the web frontend. Reasoning goes through the Nebius Token Factory, an OpenAI-compatible API surface.

## Glossary

- **ContentBu**: The overall system — an AI ghostwriter for small businesses. This spec defines its skeleton core.
- **Business**: A single business entity that uses ContentBu. Each business has its own profile, memory, style pack,
  and data. In this milestone, the ContaBu business is the sole business.
- **Business_Profile**: The persistent record describing a business: name, description, audience, topics, trusted
  sources, voice samples, and hard rules.
- **Memory**: The per-business data store holding captures, ideas used and rejected, and owner edits. Memory is scoped
  to a single business; no data crosses business boundaries. "Learning" means memory shapes the next generation — not
  that any model is trained on it.
- **Capture**: A single piece of incoming material from any source. Each capture has a source type, content, a
  classification, and a timestamp.
- **Source_Type**: The origin channel of a capture. In this milestone the only source type is `manual`. Other source
  types (WhatsApp, browser extension, MCP connector) are added by later specs.
- **Classification**: The label assigned to a capture on arrival: `business_relevant` or `personal`. Business-relevant
  captures enter memory; personal captures are discarded.
- **Classifier**: The component of ContentBu that assigns a classification to each capture.
- **Idea**: A content concept derived from one or more business-relevant captures. Each idea records the captures and
  sources it originated from. Ideas live on the Idea_Board.
- **Idea_Board**: The per-business collection of ideas, each displaying its source origin. The owner selects an idea to
  generate content from it.
- **Content_Post**: A generated piece of content ready for a social network. Each post carries its sources, passes the
  business's hard rules, and respects the target network's length and format limits.
- **Generator**: The component of ContentBu that produces a Content_Post from an Idea using the Nebius_Reasoner and the
  applicable Style_Pack.
- **Nebius_Reasoner**: The reasoning service ContentBu calls to generate text. It exposes an OpenAI-compatible API and
  uses the Nemotron model family for text generation.
- **Style_Pack**: The only thing an app adds to the skeleton: its channels, content formats, prompts, visual templates,
  hard rules, and networks. Each business has one style pack.
- **ContaBu_Style_Pack**: The style pack for the ContaBu business. Text-first content: deadlines, rule changes,
  explainers, data carousels. Networks: LinkedIn and X. Hard rules: no personalized tax advice; every number cites its
  source.
- **Hard_Rule**: A business-specific rule defined in the style pack and enforced by the Rule_Checker. ContaBu hard rules:
  no personalized tax advice, and every number cites its source.
- **Rule_Checker**: The component of ContentBu that validates each Content_Post against the business's hard rules and
  the target network's length and format limits.
- **Source**: The origin of a claim in a Content_Post. Every claim maps to an existing source — a capture the owner
  provided or a source ContentBu verified. No invented projects, clients, or numbers.
- **Claim**: An assertion within a Content_Post that must be traceable to an existing Source. Every claim links back to
  its source.
- **Network**: A social network a Content_Post targets. Each network defines a maximum length and format constraints.
  ContaBu targets LinkedIn and X.
- **Status**: The lifecycle state of a Content_Post: `idea` → `draft` → `approved` → `posted`.
- **Owner_Edit**: A modification the owner makes to a Content_Post. Each edit is stored in Memory and shapes the next
  generation.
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

1. WHEN a Capture is submitted, THE ContentBu SHALL store a record with the fields: source type, content,
   classification, and timestamp.
2. THE Capture record SHALL record the source type as `manual` for this milestone.
3. THE Capture record SHALL record the timestamp at the moment the capture is received.
4. THE ContentBu SHALL persist each Capture to the database scoped to the Business that owns it.

### Requirement 3: Capture Classification

**User Story:** As a business owner, I want ContentBu to separate my business research from my personal browsing, so
that only business-relevant material reaches my idea board.

#### Acceptance Criteria

1. WHEN a Capture is received, THE Classifier SHALL classify it as `business_relevant` or `personal`.
2. IF a Capture is classified as `personal`, THEN THE ContentBu SHALL discard that Capture and SHALL NOT store it in
   Memory or present it on the Idea_Board.
3. IF a Capture is classified as `business_relevant`, THEN THE ContentBu SHALL store that Capture in the Business's
   Memory.
4. THE Classifier SHALL record the classification alongside the Capture at the time of classification.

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

### Requirement 8: Source Tracking and Honesty

**User Story:** As a business owner, I want every claim in my posts to link back to a real source, so that my content
is honest and my audience trusts me.

#### Acceptance Criteria

1. THE Generator SHALL attach a Source to every Claim in a Content_Post.
2. THE ContentBu SHALL NOT include any Claim in a Content_Post that does not map to an existing Source.
3. THE ContentBu SHALL NOT invent projects, clients, or numbers in a Content_Post.
4. WHEN the owner views a Content_Post, THE ContentBu SHALL display the Sources for each Claim.

### Requirement 9: Network Length and Format Limits

**User Story:** As a business owner, I want my posts to respect each network's length limits, so that they are accepted
by the platform and display correctly.

#### Acceptance Criteria

1. THE Rule_Checker SHALL enforce the length limit defined for each target Network on every Content_Post.
2. IF a Content_Post exceeds the Network length limit, THEN THE Rule_Checker SHALL flag the Content_Post as
   non-compliant.
3. THE ContentBu SHALL define length limits per Network in the Style_Pack configuration.
4. THE ContaBu_Style_Pack SHALL define length limits for LinkedIn and X.

### Requirement 10: Hard Rules Enforcement

**User Story:** As a business owner, I want my business's hard rules to be checked on every post, so that I never
publish content that violates them.

#### Acceptance Criteria

1. WHERE a Style_Pack defines Hard_Rules, THE Rule_Checker SHALL validate each Content_Post against those Hard_Rules.
2. IF a Content_Post violates a Hard_Rule, THEN THE Rule_Checker SHALL flag the Content_Post as non-compliant and SHALL
   report which Hard_Rule was violated.
3. THE ContaBu_Style_Pack SHALL define the Hard_Rules: no personalized tax advice, and every number cites its Source.
4. THE ContentBu SHALL NOT present a Content_Post to the owner as compliant while it has unresolved Hard_Rule
   violations.

### Requirement 11: Content Post Status Tracking

**User Story:** As a business owner, I want to track where each post is in the pipeline, so that I know what is an idea,
a draft, approved, or posted.

#### Acceptance Criteria

1. THE ContentBu SHALL assign a Status to each Content_Post from the set: `idea`, `draft`, `approved`, `posted`.
2. WHEN an Idea is selected for generation, THE ContentBu SHALL set the resulting Content_Post status to `draft`.
3. WHEN the owner approves a draft Content_Post, THE ContentBu SHALL set the Status to `approved`.
4. WHEN the owner marks an approved Content_Post as posted, THE ContentBu SHALL set the Status to `posted`.
5. THE Status SHALL advance only in the order: `idea` → `draft` → `approved` → `posted`.

### Requirement 12: End-to-End Loop for a Single Manual Capture

**User Story:** As a business owner, I want to submit a manual capture and receive a generated text post, so that the
core loop works end to end for my business.

#### Acceptance Criteria

1. WHEN a manual Capture is submitted and classified as `business_relevant`, THE ContentBu SHALL execute the loop:
   Capture → Memory → Idea_Board → Content_Post for the ContaBu_Style_Pack.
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

## Correctness Properties

The following properties are suitable for property-based testing with Hypothesis (backend, pytest). They verify
invariants of ContentBu's own logic. LLM-dependent steps (classification, generation) are mocked to isolate the
pipeline logic; integration tests with a small number of representative examples cover the live Nebius_Reasoner calls.

### Property 1: Privacy Boundary — Personal Captures Never Reach the Idea Board

**Invariant:** No Capture classified as `personal` ever appears on the Idea_Board, in Memory, or in any Content_Post.

**Property:** For any sequence of Captures submitted to a Business, every Idea on the Idea_Board, every entry in
Memory, and every Claim in a Content_Post traces back only to Captures classified as `business_relevant`. A
`personal`-classified Capture has no downstream presence anywhere in the pipeline.

**Test approach:** Generate Captures with random classifications (`business_relevant` and `personal`). After processing,
assert that no Idea, Memory entry, or Content_Post references any Capture classified as `personal`. This is a core
safety property and must be verified with property-based testing.

### Property 2: Source Traceability — Every Claim Maps to an Existing Source

**Invariant:** Every Claim in a Content_Post maps to an existing Source (a Capture or verified source).

**Property:** For any Content_Post produced by the Generator, every Claim in that post has at least one Source, and
every Source referenced by a Claim exists in the Business's Memory or capture store. No Claim references a Source that
does not exist.

**Test approach:** Generate Content_Posts (with the Generator's LLM call mocked to produce posts with claims linked to
source IDs). After generation, assert that every Claim's Source ID resolves to an existing Capture or verified source
in the Business's data. This is a round-trip property: claims → sources → captures must close the loop.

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

### Property 5: Source Traceability Round-Trip — Capture to Post to Source

**Invariant:** A Content_Post can be traced back to the Captures it originated from, and every Source in the post
resolves to a real Capture.

**Property:** For any Content_Post generated from an Idea, following the chain Content_Post → Sources → Captures →
Idea → original Capture yields only Captures that exist in the Business's Memory and that were classified as
`business_relevant`. The chain is closed: no dangling references.

**Test approach:** Generate Ideas and Content_Posts from Captures (with LLM mocked). For each Content_Post, follow its
source references back to Captures and assert every reference resolves to an existing, business-relevant Capture.

### Property 6: Status Transition Validity

**Invariant:** Content_Post Status advances only in the order `idea` → `draft` → `approved` → `posted`; no backward or
skipped transitions.

**Property:** For any sequence of Status transitions applied to a Content_Post, each transition moves to the next
state in the defined order. An attempt to skip a state or move backward is rejected.

**Test approach:** Generate random sequences of status-update operations. Assert that valid forward transitions
succeed and produce the expected state, while backward or skipped transitions are rejected and leave the Status
unchanged.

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
business-relevant material enters Memory; personal material is discarded immediately and never stored, never reaches
the Idea_Board, and never appears in a Content_Post. This boundary must be verified with property-based testing
(Property 1) and must hold for all capture sources, not just manual captures. Later specs that add WhatsApp, browser
extension, and MCP connector capture channels inherit this same invariant.

### Honesty Rules

ContentBu only tells the truth. Every Claim in a Content_Post maps to an existing Source. No invented projects,
clients, or numbers. This is enforced by the Generator (which attaches Sources to claims), the Rule_Checker (which
validates source traceability), and verified by property-based testing (Properties 2 and 5). If a Claim cannot be
mapped to an existing Source, the Generator excludes it from the post.

### Per-Business Data Isolation

Memory is scoped to a single Business. No data crosses Business boundaries — a Business's Captures, Ideas, Memory
entries, and Content_Posts are inaccessible from any other Business's context. This isolation is verified by
property-based testing (Property 4) and enforced at the database query layer through Business-scoped queries.

### Secrets Management

API keys for the Nebius_Reasoner and any other external services live only in environment variables and are never
committed to the repository. The repository is public, so no secrets appear in code, configuration files, or
documentation.

### Hard Rules per Business

Hard Rules are defined in the Style_Pack and enforced by the Rule_Checker on every Content_Post. For ContaBu: no
personalized tax advice, and every number cites its Source. The Rule_Checker flags non-compliant posts and reports
which Hard_Rule was violated. A post with unresolved violations is not presented as compliant.
