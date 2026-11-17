> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Requirements Document

## Introduction

The **capture** spec adds the two phase-1 capture channels that bring the owner's own research into ContentBu without
typing it into the app: a **remote MCP connector** (ChatGPT and Claude) and a **Chrome extension** (Manifest V3). It also
gives every capture its **origin** (where it came from, and when), shows that origin on the Idea Board and on each claim
in the Post View, and introduces the **per-business token**, the first piece of API authentication.

Everything goes through the pipeline that skeleton-core already built: classification, the privacy boundary, and idea
generation (`submit_capture`). This spec adds channels and provenance; it does not create a second path into memory.

Source: `docs/product-brief.md` §4.1 (capture channels), §6 (what makes ContentBu different: research saved with its
sources, personal material filtered, visible origin) and §9 (the demo opens with a question in ChatGPT, "save this for
content", then Monday's idea board naming where the idea came from).

## Out of Scope

- Photo upload (construction spec).
- WhatsApp, voice notes and self-research by cadence (phase 3).
- Owner accounts, login screens, OAuth for the MCP connector, and a token management UI. Tokens are issued and
  revoked from the command line (see Requirement 7).
- Authentication of read endpoints. They stay open for the public demo.
- Publishing to social networks. "Copy & open" and the calendar are separate specs.
- Browsers other than Chrome (Chromium-based browsers may work, but are not a goal).

## Glossary

- **Capture**: As defined in skeleton-core. This spec adds the origin fields below.
- **Source_Type**: The channel a Capture arrived through: `manual` (PWA), `mcp` (MCP connector) or `extension`
  (Chrome extension).
- **Origin**: The set of fields describing where a Capture came from: `source_type`, `source_url`, `source_title`,
  `origin_app` and `captured_at`.
- **Origin_App**: The application the research came from, as a display name, for example `ChatGPT`, `Claude` or
  `Google`. Free text supplied by the channel, not an enumeration.
- **Captured_At**: The moment the owner captured the material (the client's clock when provided, otherwise the time
  the server received it). Distinct from the row's `created_at`.
- **Passive_Capture**: A capture the owner did not explicitly ask for in that moment: the extension's opt-in search
  capture. Explicit "save" actions are not passive.
- **Explicit_Capture**: A capture the owner asked for directly: `save_for_content` in a chat, the extension's "Save for
  content" action, or a manual submit in the PWA.
- **MCP_Connector**: A remote MCP server (streamable HTTP transport) that ChatGPT and Claude can add as a custom
  connector. It exposes one tool, `save_for_content`.
- **Extension**: The ContentBu Chrome extension (Manifest V3).
- **Business_Token**: A secret that authenticates requests for exactly one Business. A Business can hold several, each
  with a label (`mcp`, `extension` or `pwa`). It is shown once when issued and stored only as a hash.
- **Protected_Endpoint**: An endpoint that writes data or spends Nebius calls and therefore requires a token
  (Requirement 7, criterion 6). Read endpoints are not protected.
- **Verified_Capture**: A capture the owner can stand behind: every `manual` capture (the owner vouches for it), and
  any `mcp` or `extension` capture that carries at least one source link. An **Unverified_Capture** is an `mcp` or
  `extension` capture with no source link, and every search-query capture (a query is a topic, not evidence). The flag
  is stored as `verified`.
- **Business_Time_Zone**: The IANA time zone of the business (default `America/Los_Angeles`), used to tell the models
  what "today" is.
- **Topic_Filter**: The in-browser check that decides whether a page or search is related to the business's topics
  before anything is sent. Uses the topics the business configured in its profile.
- **Owner_Override**: As defined in skeleton-core: the owner confirms a capture classified `personal` is for the
  business. It only applies to `manual` captures.

## Requirements

### Requirement 1: Capture origin

**User Story:** As a business owner, I want each capture to remember where it came from, so that ContentBu can tell me
the origin of every idea and link every claim to its source.

#### Acceptance Criteria

1. THE Capture record SHALL store `source_type`, `source_url`, `source_title`, `origin_app`, `captured_at` and
   `sources`, a JSON list of `{url, title}` objects holding every link the channel provided.
2. THE `source_type` SHALL be one of `manual`, `mcp` or `extension`; any other value SHALL be rejected.
3. THE `source_url`, `source_title` and `origin_app` fields SHALL be optional; WHEN a value is not provided, THE
   ContentBu SHALL store it as empty, not as a placeholder.
4. WHEN a `source_url` is provided, THE ContentBu SHALL accept only `http` and `https` URLs and SHALL reject any other
   scheme (for example `javascript:` or `file:`).
5. WHEN `captured_at` is not provided, THE ContentBu SHALL set it to the time the capture was received.
6. WHEN a client provides `captured_at` in the future, THE ContentBu SHALL replace it with the time the capture was
   received.
7. THE existing manual capture path SHALL set `source_type` to `manual` and keep working with no origin fields
   provided.
8. THE database migration SHALL keep existing capture rows valid: existing rows get `source_type = manual`,
   `captured_at` equal to their `created_at`, empty `source_url`, `source_title` and `origin_app`, and an empty
   `sources` list.
9. WHEN `sources` is provided, THE first entry SHALL be copied to `source_url` and `source_title`, so the two views
   never disagree; every `url` in `sources` is subject to the scheme rule in criterion 4.
10. THE skeleton-core constraint that limits `source_type` to `manual` SHALL be replaced by one that allows the three
   values in criterion 2.
11. THE Capture record SHALL store `verified` (boolean). `verified` SHALL be true for every `manual` capture, and for an
   `mcp` or `extension` capture that has at least one source link, and false otherwise, including every search-query
   capture. Existing rows SHALL be migrated to `verified = true` (they are all manual).

### Requirement 2: Origin on the Idea Board

**User Story:** As a business owner, I want each idea to say where it came from, so that I trust it comes from my own
research.

#### Acceptance Criteria

1. THE Idea Board provenance line SHALL name the origin app and the weekday of `captured_at` when the origin app is
   known, in the form "From what you asked ChatGPT on Tuesday about …", where "about …" is the idea's subject drawn
   from the capture.
2. WHEN the origin app is Google or the capture came from the extension, THE provenance line SHALL read "From what you
   searched on Google on Tuesday about …" for searches and "From a page you saved on Tuesday about …" for saved pages.
3. WHEN the origin app is unknown, THE provenance line SHALL fall back to the skeleton-core wording ("From what you
   captured on [date] about …").
4. WHEN the capture is older than seven days, THE provenance line SHALL show the date ("on Nov 3") instead of the
   weekday, so a weekday is never ambiguous.
5. WHEN an idea comes from several captures, THE provenance line SHALL describe the first capture and show how many
   others contributed, as in skeleton-core.
6. THE provenance line SHALL be built from stored origin fields only; THE ContentBu SHALL NOT infer an origin app that
   was not provided by the channel.
7. THE provenance line SHALL remain readable in English; its wording SHALL be defined in one place so Spanish strings
   can be added by the UI localization work.

### Requirement 3: Source links in the Post View

**User Story:** As a business owner, I want to open the source of each claim in a post, so that I can check it before I
publish.

#### Acceptance Criteria

1. THE Post View SHALL show, for each claim, the source link of the capture it maps to when that capture has a
   `source_url`.
2. THE source link SHALL show the capture's `source_title` as its text when available, otherwise the URL's host name.
3. THE source link SHALL open in a new browsing context with `rel="noopener noreferrer"`.
4. WHEN the claim's capture has no `source_url` (for example a manual note), THE Post View SHALL show the existing
   capture reference and no link.
5. THE Post View SHALL NOT render a link for any URL whose scheme is not `http` or `https`.
6. THE API SHALL return the origin fields of each claim's capture with the post, so the Post View needs no extra
   request per claim.
7. THE Post View SHALL say in plain words, next to each claim whose capture is unverified, that the claim comes from a
   capture with no source (for example "From a capture with no source: its figures can't be published until you add
   one"), and SHALL NOT use internal words or ids.
8. THE generation step SHALL pass each capture's `source_url`, `source_title`, `sources` and `verified` flag to the
   Generator, so claims can be attributed; THE claim-to-source rule from skeleton-core (every claim maps to an existing capture) SHALL NOT change.

### Requirement 4: Shared capture pipeline for every channel

**User Story:** As a business owner, I want captures from ChatGPT, Claude and Chrome to follow the same privacy rules
as anything I type, so that personal material never reaches my idea board.

#### Acceptance Criteria

1. THE MCP_Connector and the Extension SHALL submit captures through the same `submit_capture` service as the PWA:
   classification, privacy boundary, and idea generation.
2. IF a Capture from any channel is classified `personal`, THEN THE ContentBu SHALL increment the business's
   Discarded_Counter and SHALL NOT store the capture, its content, its URL, its title, or any other origin field.
3. THE ContentBu SHALL NOT offer or honor Owner_Override for captures with `source_type` of `mcp` or `extension`:
   a request that sets `owner_override` on those channels SHALL be rejected with a clear error, and the response to a
   discarded capture SHALL state that no override is available.
4. THE `submit_capture` service SHALL enforce criterion 3 itself (not only the routes), so no future caller can bypass it.
5. WHEN a capture is discarded as personal, THE response SHALL contain the discarded count and no part of the submitted
   content, URL or title.
6. THE ContentBu SHALL NOT write the content, URL or title of any capture to application logs.
7. Passive captures SHALL be classified like any other capture; being passive SHALL NOT lower the bar for storage.

### Requirement 5: MCP connector

**User Story:** As a business owner, I want to say "save this for content" in the middle of a ChatGPT or Claude chat,
so that the research I just did, with its sources, lands in ContentBu.

#### Acceptance Criteria

1. THE ContentBu SHALL expose a remote MCP server over streamable HTTP at `/mcp/<token>`, where `<token>` is a
   Business_Token with label `mcp`, so ChatGPT and Claude can add it as a custom connector by URL. These clients accept
   OAuth or no authentication, not custom headers, so the secret path is the primary method.
2. THE MCP endpoint SHALL also accept the token as `Authorization: Bearer <token>` at `/mcp`, for clients that allow
   headers. When both are present and differ, the request SHALL be refused.
3. THE MCP server SHALL expose exactly one tool, `save_for_content`.
4. THE `save_for_content` tool SHALL accept: `content` (the research to keep, required), `sources` (a list of links,
   each with a `url` and an optional `title`), and `origin_app` (optional, for example `ChatGPT` or `Claude`).
5. THE tool description SHALL tell the model to call it only when the owner asks to save something, to look up and cite
   its sources before saving (using its search tools when it has them), and to include every link it used in
   `sources`. A real check showed that a model answering from memory sends no links.
6. WHEN the tool is called, THE MCP_Connector SHALL create the capture with `source_type = mcp`, the provided
   `origin_app`, and `captured_at` set to the time of the call, through the shared pipeline in Requirement 4.
7. EACH call SHALL create one capture. THE first link SHALL be stored in `source_url` with its title in
   `source_title`, and every link SHALL be stored in the capture's `sources` list so the Generator can see all of
   them.
8. THE tool result SHALL tell the model, in one short plain sentence, whether the item was saved as an idea or
   discarded as personal; on a discard it SHALL NOT repeat the content. WHEN the call has no source links, the result
   SHALL say: "Saved, but without sources: its figures can't be published until you add one."
9. THE tool SHALL NOT accept `owner_override` or any parameter that selects a business.
10. THE MCP_Connector SHALL reject a call without a valid `mcp` Business_Token (Requirement 7) before any pipeline work
   and before any call to Nebius, and SHALL apply the rate limit of Requirement 9.
11. WHEN the Nebius reasoner fails, THE tool SHALL return an error result saying the save did not complete and can be
    retried, and SHALL NOT store a partial capture.
12. THE MCP server SHALL accept at most 20,000 characters of `content` and at most 10 `sources` per call, and SHALL
    return a clear error naming the exceeded cap otherwise. The caps SHALL be configuration values.

### Requirement 6: Chrome extension

**User Story:** As a business owner doing research at my laptop, I want to save a page or a selection with one click and
optionally let ContentBu notice my business searches, so that my research reaches my idea board without extra work.

#### Acceptance Criteria

1. THE Extension SHALL be a Manifest V3 Chrome extension with a service worker, and SHALL request only the
   permissions it needs.
2. THE Extension SHALL provide a "Save for content" action for the current page: when text is selected, THE selection
   is the content; otherwise THE page title and URL are sent, with the page's visible text excerpt capped at 5,000 characters. A selection is also capped at 5,000 characters.
3. THE "Save for content" action SHALL be an Explicit_Capture and SHALL be sent with `source_type = extension`,
   `source_url`, `source_title`, and `origin_app` set to the site's display name (for example `Google`).
4. THE Extension SHALL provide opt-in passive capture of searches, OFF by default, switchable by the owner at any time,
   with the current state always visible.
5. WHEN passive capture is on, THE Extension SHALL consider only search queries on supported search engines (Google
   first) and SHALL NOT read or send any other browsing.
6. THE Topic_Filter SHALL compare each candidate search or page against the business's configured topics inside the
   browser, and SHALL drop anything that does not match; a dropped item SHALL NOT be sent, stored, queued, or logged.
7. THE Extension SHALL obtain the topic list from the backend with its `extension` Business_Token and cache it locally; WHEN the
   topic list is not available, THE passive capture SHALL send nothing.
8. THE Topic_Filter SHALL err on the side of dropping: an empty topic list SHALL match nothing.
9. THE Extension SHALL never apply the Topic_Filter to hide the result of an Explicit_Capture: a "Save for content"
   click is sent, and the server classification decides.
10. THE Extension SHALL skip pages in incognito windows, and SHALL skip non-`http(s)` pages, in every mode.
11. THE Extension SHALL tell the owner the outcome of an explicit save in plain words (saved as an idea, discarded as
    personal with the count, or error with retry); a discard SHALL NOT offer an override.
12. THE Extension SHALL let the owner enter the backend URL and the `extension` Business_Token in its settings, and SHALL keep the
    token in extension storage only, never in page context or content scripts.
13. THE Extension SHALL send nothing until a token is configured.
14. THE Extension SHALL be buildable and packageable from the repository (`skeleton/extension/`), with its filtering
    logic in pure functions that run in unit tests.

### Requirement 7: Per-business token authentication

**User Story:** As a business owner, I want only my own tools to be able to add to my memory or spend my generation
budget, so that nobody else can act on my business.

#### Acceptance Criteria

1. THE ContentBu SHALL let a Business hold several active Business_Tokens at once, each with a label from the set
   `mcp`, `extension`, `pwa`, and each revocable on its own.
2. THE ContentBu SHALL generate each token with a cryptographically secure random source with at least 128 bits of
   entropy, and SHALL store only a hash of it, never the token itself.
3. THE ContentBu SHALL show a token exactly once, at issue.
4. THE ContentBu SHALL identify the Business from the token. A request SHALL never act on a different Business than
   the one its token belongs to.
5. THE token SHALL be accepted as `Authorization: Bearer <token>` on every protected endpoint, and, for the MCP
   endpoint only, as the secret path segment of `/mcp/<token>` (Requirement 5).
6. THE following endpoints are protected, and SHALL refuse a request with a missing, malformed, unknown or revoked
   token with `401`:
   - submit capture (`POST /businesses/{id}/captures`) and the extension capture endpoint,
   - generate content, edit post, approve post, mark post as posted, reject idea,
   - profile update (`PUT /businesses/{id}/profile`),
   - the extension topics endpoint,
   - the MCP endpoint.
7. THE read endpoints (business, profile, captures, discarded count, ideas, posts, networks, Nebius logs) SHALL stay
   open without a token, so the public demo can be browsed. THE Nebius logs endpoint SHALL NOT expose any token or
   token hash.
8. A token valid for another Business than the one in the request path SHALL get `404` (no existence leak).
9. THE token labels SHALL limit what a token may do:
   - `mcp`: the MCP endpoint only;
   - `extension`: the extension capture and topics endpoints only;
   - `pwa`: every protected endpoint except the MCP endpoint.

   A token used outside its label's scope SHALL get `403`.
10. THE token comparison SHALL be constant time, performed on the hash.
11. THE `401` response SHALL NOT reveal whether a token ever existed, and SHALL NOT include the token.
12. Revoking a token SHALL take effect on the next request.
13. THE ContentBu SHALL record when each token was last used, for the `list` command.
14. THE ContentBu SHALL provide a command-line tool, `python -m contentbu.token`, with three commands:
    - `issue --business <id> --label <label>`: creates a token and prints its value once;
    - `list --business <id>`: shows label, created, last used and status for each token, and NEVER the token value or
      its hash;
    - `revoke --token-id <id>`: revokes one token without affecting the others.
15. THE token value SHALL NOT appear in application logs, access logs, error messages, or the Nebius call log. In
    particular, request paths that contain a token (`/mcp/<token>`) SHALL be redacted to `/mcp/[redacted]` before any
    access log line is written, including by the ASGI server's own access log.
16. No token value SHALL be committed to the repository, including in tests, fixtures and sample configuration.
17. THE PWA SHALL let the owner enter its `pwa` token once in settings, SHALL keep it in browser storage, and SHALL send
    it on protected requests; WHEN the token is missing or rejected, THE PWA SHALL say so in plain words and point to
    settings, instead of showing a generic error.

### Requirement 8: Extension and PWA endpoints

**User Story:** As a developer, I want a small, stable API for the extension, so that it does not need to know about the
rest of the backend.

#### Acceptance Criteria

1. THE ContentBu SHALL expose a capture endpoint that accepts the origin fields from Requirement 1 and returns the same
   result shape as skeleton-core (idea created, or discarded with the count).
2. THE ContentBu SHALL expose an endpoint that returns the business's topics to the token holder, for the Topic_Filter.
   It SHALL return topics only, not the rest of the profile.
3. THE endpoints SHALL validate input sizes and URL schemes and SHALL return clear 4xx errors for invalid input. The
   REST capture endpoints SHALL apply the same 20,000-character content cap and 10-source cap as the MCP tool.
4. THE endpoints SHALL allow cross-origin requests from the Extension's origin only, and SHALL NOT enable wildcard CORS
   together with credentials.
5. THE MCP endpoint and the REST endpoints SHALL share one implementation of "authenticate token → resolve business →
   rate limit → submit capture".

### Requirement 9: Rate limiting per token

**User Story:** As the operator of a public demo that must stay online and free until Jan 29, 2027, I want each token to
have a spending limit, so that a leaked token or a loop cannot run up Nebius cost.

#### Acceptance Criteria

1. THE ContentBu SHALL limit each token to at most 30 captures per hour and at most 30 generations per hour. The two
   counters are independent.
2. A capture counts when a protected capture endpoint or the MCP tool accepts the call for processing, including
   captures that are then discarded as personal (they still cost a classification call).
3. A generation counts each call that starts content generation. Editing a post re-runs the LLM review and so also
   spends Nebius, therefore an edit SHALL count against the generation limit. Approve, mark as posted, reject idea and
   profile update spend no Nebius and SHALL NOT count.
4. THE window SHALL be a sliding hour per token.
5. WHEN a limit is exceeded, THE ContentBu SHALL return `429` with a `Retry-After` header and a plain message saying
   which limit was reached and when it resets, and SHALL NOT call Nebius or store anything.
6. THE MCP tool SHALL return the same limit message as a tool error the model can relay to the owner.
7. THE counters SHALL be kept in the database, so they hold across several backend instances and restarts.
8. THE limits SHALL be configuration values (default 30 and 30), not constants in code.
9. THE rate-limit check SHALL run after authentication and before classification, so unauthenticated requests never
   consume or reveal a token's budget.
10. THE Extension and the PWA SHALL show the limit message in plain words when they receive a `429`.

### Requirement 10: Honesty and privacy invariants (property-based)

**User Story:** As a business owner, I want the safety guarantees to hold for every channel, so that the product can be
trusted with my research.

#### Acceptance Criteria

1. THE test suite SHALL include a Hypothesis property: for any sequence of captures from any `source_type` with any
   classification and any override flag, no capture classified `personal` is stored unless it is `manual` with
   `owner_override = true`, and the Discarded_Counter equals the number of personal classifications.
2. THE test suite SHALL include a Hypothesis property: for any request to a Protected_Endpoint or the MCP tool with a
   missing, malformed, unknown, wrong-business, revoked or out-of-scope token, nothing is stored or changed and no
   Nebius call is made; and every read endpoint answers without a token.
3. THE test suite SHALL include a Hypothesis property: for any sequence of calls with one token, the number of
   accepted captures in any sliding hour never exceeds 30 and the number of accepted generations never exceeds 30;
   rejected calls store nothing and make no Nebius call.
4. THE test suite SHALL include a property: no log record, error body or `token list` output contains a token value,
   and a request path of the form `/mcp/<token>` is redacted in access logs.
5. THE test suite SHALL include a Hypothesis property: for any combination of origin fields, the stored values round
   trip unchanged and a non-`http(s)` `source_url` is never stored.
6. THE test suite SHALL include a property: the provenance line contains only words from the stored origin fields and
   the idea's subject, and never an origin app that was not stored.
7. THE test suite SHALL include a vitest + fast-check property: for any topic list and any candidate, the Topic_Filter
   sends nothing when no topic matches, and an empty topic list matches nothing.
8. THE test suite SHALL include a vitest + fast-check property: the Post View never renders a link for a non-`http(s)`
   URL.
9. THE test suite SHALL include a Hypothesis property (C9): a search-query capture never becomes evidence (Requirement
   12, criterion 6).
10. THE test suite SHALL include a Hypothesis property (C10): for any captures with any mix of verified and unverified
    status and any post text, a number covered only by claims that cite unverified captures makes the post
    non-compliant, and a number covered by a claim citing a verified capture does not.
11. THE test suite SHALL include a Hypothesis property (C11): for any capture and any fake idea generator output, the
    stored idea's title and summary contain no digit sequence that is absent from the capture's text and source titles.
12. ALL tests SHALL use fakes for Nebius; no test SHALL make a live call.

### Requirement 11: Unverified captures

**User Story:** As a business owner, I want ContentBu to refuse to publish figures that nobody sourced, so that a model
answering from memory cannot put an unchecked number on my posts.

#### Acceptance Criteria

1. THE `NumberCoverageCheck` SHALL count a number as covered only when it appears in the text of a retained claim whose
   capture is verified. A number that appears only in claims citing unverified captures SHALL be uncovered.
2. THE failed check SHALL name which uncovered numbers come only from unverified captures, so the UI can say so in plain
   words.
3. A post with an uncovered number is deterministically non-compliant, so the existing Approve gate stays closed
   until the owner removes the number (edit) or adds a source to the capture (criterion 5).
4. THE API SHALL return, with each claim, whether its capture is verified.
5. THE ContentBu SHALL let the owner add a source link to an existing capture of their business
   (`POST /businesses/{id}/captures/{capture_id}/sources`, `pwa` token, same URL rules as Requirement 1). Adding at
   least one valid link sets `verified = true` and re-runs the deterministic checks of the draft and approved posts
   that cite the capture. The capture's content is not changed. A search-query capture stays unverified.
6. THE Generator SHALL be told which captures are unverified and that figures from them will be flagged, and that a
   search-query capture is a topic and not a source.
7. Manual captures SHALL count as verified.

### Requirement 12: Honest ideas and the date

**User Story:** As a business owner, I want ideas that contain only what I captured, and prompts that know today's
date, so that an idea never carries an invented year or figure.

#### Acceptance Criteria

1. FOR every capture, whatever its channel, THE ContentBu SHALL check the generated idea's title and summary: every
   digit sequence in them must appear in the capture's text or in the titles of its source links.
2. WHEN the check fails, THE ContentBu SHALL ask the idea generator once more, naming the numbers to avoid; WHEN the
   second idea also fails, THE ContentBu SHALL use a title built from the first line of the capture (at most 80
   characters) and an empty summary. For a search-query capture the title is prefixed with "Research: ".
3. THE check SHALL be deterministic code, not a prompt instruction.
4. THE idea and generation prompts SHALL include today's date in the Business_Time_Zone, and SHALL tell the model to use
   it only to judge what is timely and not to write the date or the year unless a capture contains it.
5. THE Business_Time_Zone SHALL be a field of the business profile (optional in `profile.json`), validated as an IANA
   time zone, defaulting to `America/Los_Angeles`.
6. A search-query capture SHALL be treated as a topic: the idea says what to research, and a claim that cites a
   search-query capture SHALL be dropped with the reason "a search query is a topic, not a source".

