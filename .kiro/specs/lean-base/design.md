# Design Document: lean-base

## Overview

AgentBu becomes a lean skeleton with tools. Nothing here is code: this file says what will be built, where, and what was checked
first. The order is the brief's: (a) tools for SupportBu, (b) the new-app hook, **Checkpoint 1**, (c) the move, (d) ContentBu in
the hook's shape and the all-apps test, (e) the brand, last.

Six rules drive every decision:

- **The base holds only what every app shares.** Ideas, posts, captions and networks are ContentBu's. A business, its profile, a
  capture, a claim check, a token and a call log are everyone's.
- **A safety rule has two layers, and the code layer decides.** Code first, a model review as a backup, and a refused answer is
  replaced by a fixed sentence. The review can only add a refusal, never remove one.
- **Fail closed.** No App Check gate in production: the public routes are closed. The review fails: the fixed sentence is sent. A
  business not declared public: 404.
- **Applied migrations are history.** Moved models keep their tables; `0001` to `0007` never change; new tables go in new
  revisions; an app's own tables go in the app's own branch.
- **One decision, one function.** `guard_answer` is the only place an answer is cleared; `public_facts` the only place a profile
  is projected; `resolve_mode` the only place demo or live is decided; `public_router` the only way to mount a public route.
- **The shape is checked by a test, not by a promise.** The all-apps test reads every folder under `apps/`.

## Facts checked

Read from the repository on branch `esqueleto` (commit `4e29b1e`, 19 Nov 2026) with the file tools. The test suites were **not**
run; the counts are recorded by task 1 (Requirement 8.2). `coordinacion/ESTADO.md` is outside this repository and was not read.

| Fact | Where |
|---|---|
| The base's modules: `api/` (app, deps, uploads), `auth/` (deps, errors, ratelimit, tokens), `checks/` (7 files), `components/` (nebius.py 277 lines, fakes.py 214), `media/`, `style/` (capabilities 101, loader 119, types 156), `testing/` (fixtures, images, nebius_support, number_oracle), and top-level `captions.py` 15, `claims.py` 90, `config.py` 195, `limits.py` 57, `logging_redaction.py` 153, `models.py` 427, `origin.py` 200, `plugin.py` 71, `postcheck.py` 44, `profile_rules.py` 80, `repository.py` 894, `schemas.py` 569, `seed.py` 230, `timeutil.py` 33, `token.py` 104 | `agentbu/backend/agentbu/` |
| **The plugin protocol** is `AgentApp` (a `runtime_checkable` Protocol): `name: str`, `register(app, ctx)`, `lifespan(app)`. `AppContext` holds `session_factory`, `limits` and `industries_dir`. `discover_plugins()` loads the entry-point group `agentbu.apps`, sorted by entry name, and raises when two plugins share a name. `plugin_limits(plugins, settings)` returns **the first** plugin's `build_limits()`, else `AppLimits.from_settings`. So with two apps only the first app's limits object is used | `agentbu/plugin.py:30-71` |
| `create_app(session_factory, plugins, industries_dir, limits)` stores `limits` on `app.state`, registers plugins first (their middleware is innermost), then adds CORS (only when origins are set; methods GET, POST, PUT; headers Authorization and Content-Type; no credentials), `UploadLimit` and `AccessLog`. The base's exception handlers map `AuthenticationError` 401, `ForbiddenError` 403, `RateLimitExceeded` 429 with `Retry-After`, `NotFoundError` 404, validation 422 without echoing input, `NebiusDailyLimitError` 503 `daily_limit_reached`, `NebiusError` 502. The base handles `InvalidPhotoError`, `CaptureTooLargeError`, `InvalidOriginError`, `OverrideNotAllowedError`, `InvalidLanguagesError` and `UnknownStylePackError` too, ContentBu-flavoured errors that live in the base | `agentbu/api/app.py` |
| **The models** in `models.py` (427 lines): `Business`, `BusinessProfile`, `DiscardedCounter`, `Capture`, `CapturePhoto`, `Idea`, `IdeaCapture`, `ContentPost`, `Claim`, `AdvisoryFlag`, `OwnerEdit`, `NebiusCallLog`, `ApiToken`, `RateEvent`. Helpers `_uuid_pk`, `_created_at`, `_updated_at`, `_business_fk`, `_jsonb_default` are private names used by every model; `Base` has the naming convention | `agentbu/models.py` |
| **Brief's moves exist as stated**: `Idea` (status `new/used/rejected`), `IdeaCapture` (join), `ContentPost` (status `draft/approved/posted`, `post_text`, `texts`, `network`, `photo_capture_id`, `posted_url`), `AdvisoryFlag`, `OwnerEdit`. They have no relationship from `Business`, `Capture` or `BusinessProfile` | `agentbu/models.py` |
| **`Claim` is tied to `ContentPost`**: `content_post_id` is a non-null foreign key to `content_posts.id` (`ondelete CASCADE`), and `Claim.content_post` is a relationship to `ContentPost`. `ContentPost.claims` is the other side. The brief keeps `Claim` in the base | `agentbu/models.py` (`Claim`, `ContentPost`) |
| Staying tables carry ContentBu-only constraints: `captures.source_type IN ('manual','mcp','extension')`, `captures.media_type IN ('','photo')`, `api_tokens.label IN ('mcp','extension','pwa')`, `rate_events.kind IN ('capture','generation')`. Changing any is a migration on a production table | `agentbu/models.py` |
| **`repository.py` is 894 lines.** One class, `MemoryRepository`. Idea and post methods are lines 473-795 (`add_idea` to `list_owner_edits`, about 320 lines); the input dataclasses `PostComplianceUpdate`, `IdeaInput`, `ClaimInput`, `AdvisoryFlagInput`, `PostInput` are lines 113-168; two errors (`StatusConflictError`, `AlreadyAttachedError`) are at 51-70; mixed methods `list_posts_citing_capture` (367) and `apply_capture_sources` (392) read and write posts; helpers `_get_idea`, `_get_post` (838, 849). That is **about 430 lines to move, not the whole file**. The rest stays: profile, captures, trust, discarded counter, Nebius log, daily cost | `agentbu/repository.py` |
| `schemas.py` (569 lines) holds the base's shapes **and** ContentBu's: `IdeaOut`, `CaptureSubmitOut`, `FailedCheckOut`, `ClaimSourceOut`, `ClaimOut`, `AdvisoryFlagOut`, `ContentPostOut`, `DroppedClaimOut`, `GeneratedPostOut`, `NetworkOut`, `MeOut`, `DemoBusinessOut`, `AppSetupOut`, `GeneratePostIn`, `AttachResearchIn`, `MarkPostedIn`, `EditPostIn`, `RawPost`, `OwnerEditMemory`, `GenerationMemory`. The brief's list does not mention them | `agentbu/schemas.py:245-569` |
| `captions.py` (15 lines, `compose_caption`) is imported only by `postcheck.py`. `postcheck.py` (44 lines, `run_post_checks`) builds the Caption, the check context and the report, and imports `CheckPack`, `Network`, `RuleChecker`, `NonEmptyTextCheck`. ContentBu imports each twice. No base test mentions either | `agentbu/captions.py`, `agentbu/postcheck.py` |
| **`style/` is not "style packs and networks" any more.** `style/loader.py` loads the **industry** half by path, `capabilities.py` reads optional capabilities with defaults, `types.py` holds `Industry`, `RuleDataField`, `RuleDataError`, `CheckResult`, `CheckContext`, `DeterministicCheck`, `CheckPack`, `Network`, `AdvisoryRule`, `PromptTemplate`. The packs live in ContentBu (`apps/contentbu/industries/<industry>/pack.py` and `contentbu/pack.py`). The checks import `Network` and `CheckContext` from it, so `style/` cannot leave the base | `agentbu/style/`, `apps/contentbu/backend/contentbu/pack.py` |
| **The check registry**: `checks/registry.py` (32 lines) has `register_check(slug, factory)` and `get_check(slug)`; checks register themselves on import in `checks/__init__.py`. Slugs today: `length_limit`, `number_coverage`, `own_voice`, `required_lines`; `non_empty_text` is added by `postcheck.py`, not registered. `RuleChecker.check(post_text, claims, network, context)` passes `context` only to checks with `accepts_context = True` | `agentbu/checks/` |
| Every check takes a `Network` (`DeterministicCheck.check(post_text, claims, network)`), a publishing idea. `LengthLimitCheck` uses `network.max_length` | `agentbu/style/types.py`, `agentbu/checks/length_limit.py` |
| `CheckContext` fields: `texts`, `languages`, `required_lines`, `rule_data_error`, `business_facts`, `first_person_words`. `number_coverage` ignores an exact occurrence of a business fact | `agentbu/style/types.py` |
| **Public vs private today (partial)**: `BusinessFacts` (phone, website, email; `extra="forbid"`; no street address) is described as public contact facts a post may use. Nothing else in the profile is marked either way; there is no function that returns "what may be said to a stranger" | `agentbu/schemas.py:73-118`, `models.py` (`business_facts`) |
| **Rate limits**: `RateLimiter.check(token_id, kind)` is per **token** (`rate_events.token_id` foreign key to `api_tokens`), serialized with `SELECT ... FOR UPDATE` on the token row, sliding hour, `KEEP` 2 h. A stranger has no token, so nothing in it fits a public route | `agentbu/auth/ratelimit.py`, `models.py` (`RateEvent`) |
| **Auth**: `PWA_AUTH`, `EXTENSION_AUTH` and the rate-limit dependencies are built in `auth/deps.py` from `require_business_token(label)`; an unknown or foreign business answers 404, a bad token 401. Labels are `mcp`, `extension`, `pwa` | `agentbu/auth/deps.py`, `auth/tokens.py` |
| **Nebius**: `NebiusClient.complete(messages, response_schema, model_id, purpose, business_id)` checks the daily cap first. The cap is `NEBIUS_DAILY_COST_CAP_USD` (default 1), summed over **all businesses** for the UTC day from `nebius_call_logs` (`nebius_cost_since`). `NebiusCallLog` has `purpose`. `Settings.NEBIUS_REASONING_BY_PURPOSE` defaults list `classification`, `idea`, `llm_review`, `vision`, `generation`; an unknown purpose keeps reasoning on. `fakes.py` has `FakeNebiusClient` | `agentbu/components/nebius.py`, `config.py`, `components/fakes.py` |
| **Public routes today: none.** Every route is behind a token except `GET /api/demo-businesses` (a list of deployment-declared business ids, `public_demo_business_ids` in `ContentBuLimits`) | `apps/contentbu/backend/contentbu/api/routes.py`, `limits.py` |
| **Log redaction**: `redact()` removes `cbt_` tokens and the segment after `/mcp/`; `AccessLog` logs method, redacted path, status and duration, and must be outermost | `agentbu/logging_redaction.py` |
| **The migration chain**: `0001_initial` ... `0007_posted_link`, linear (`down_revision` each previous, `branch_labels` and `depends_on` `None`). Production (Neon) is at `0007` per the brief (not verifiable from here). `alembic.ini` has `script_location = %(here)s/alembic`, `prepend_sys_path = .`, **no `version_locations`**. `env.py` imports only `agentbu.models.Base` for `target_metadata` and reads the URL from `-x url`, `-x db=test`, `ALEMBIC_DATABASE_URL` or `DATABASE_URL`. Autogenerate uses `compare_type` and `compare_server_default` | `agentbu/backend/alembic/`, `alembic.ini` |
| **Version locations in practice**: `pyproject.toml` ships only the package `agentbu` (`packages = ["agentbu"]`), so the `alembic/` folder is not in the wheel. The image copies `alembic.ini` and `alembic/` to `/srv/migrate/` and the job runs `alembic -c /srv/migrate/alembic.ini upgrade head`. `release.sh` prints `alembic heads | head -1` (the first head only). `check_database.py` runs `upgrade head`. The test fixture `migrated_schema` runs `python -m alembic -x db=test downgrade base` then `upgrade head` from `agentbu/backend` | `deploy/backend.Dockerfile:21-23`, `deploy/release.sh:86,100`, `deploy/check_database.py`, `agentbu/testing/fixtures.py:84-110` |
| **With a second head `upgrade head` fails** ("multiple head revisions"). An App_Branch is a second head. Until an app has a revision of its own, the chain has one head | Alembic behaviour |
| **The new-industry hook** (`.kiro/hooks/new-industry.json`): `version v1`, one hook, `trigger PostFileCreate`, `matcher agentbu/industries/[^/]+/INDUSTRY\.md$`, `action.type agent` with one long prompt that points at the steering file `.kiro/steering/new-industry.md` (`inclusion: auto`), says what may not change, and runs `.kiro/scripts/verify_industry.py <slug>` and the K9 tests with **`.venv/bin/python`**, which does not exist on Windows. The steering file has stop conditions, an input description, the exact output tree, a mapping table, and an "after building: verify, then report" section. `restaurant` is reserved for the demo | `.kiro/hooks/new-industry.json`, `.kiro/steering/new-industry.md` |
| **How `GET /app` is built.** It is **ContentBu's** route: `@router.get("/app", response_model=AppSetupOut)` in `contentbu/api/routes.py:155` under the prefix `/api/businesses/{business_id}`. It reads the profile (`business_name`, `owner_language`, `default_languages`) and the style pack (`industry` = `style_pack.slug`, `capture_inputs`, `languages`, `networks`). Its response model `AppSetupOut` is defined in the **base's** `schemas.py:420`. It holds capture screens and networks, which no other app has | `contentbu/api/routes.py:155-168`, `agentbu/schemas.py:420-432` |
| **A business has no folder name in the database.** `businesses` holds `style_pack` (the industry slug) and the profile holds `name`. `seed.py` reads `agentbu/industries/<industry>/businesses/<business>/profile.json` and writes the rows. The production image's `.dockerignore` drops every `businesses/` folder | `models.py`, `seed.py`, `deploy/backend.Dockerfile:25-28` |
| **ContentBu's registration**: `apps/contentbu/backend/pyproject.toml` has entry point `contentbu = "contentbu.plugin:plugin"` in group `agentbu.apps`; `contentbu/plugin.py` defines `ContentBuPlugin` (`name`, `build_limits`, `register`, `lifespan`) with MCP, three routers and 11 exception handlers. `ContentBuLimits` subclasses `AppLimits` (precedent for an app's own limits). **There is no health route** in the base or in ContentBu | `contentbu/plugin.py`, `limits.py`, `pyproject.toml` |
| **What ContentBu imports from the base** (26 modules, by import count): `schemas` 14, `repository` 10, `origin` 8, `components.nebius` 8, `config` 7, `style.capabilities` 6, `style.types` 5, `api.app` 4, `checks` 3, `postcheck` 3, then `components.fakes`, `auth.errors`, `captions`, `claims`, `timeutil`, `auth.tokens`, `api.deps`, `auth.deps`, `limits` (2 each), and `api.uploads`, `style.loader`, `media.images`, `media.store`, `profile_rules`, `plugin`, `auth.ratelimit` (1 each). No module is declared public | `apps/contentbu/backend/contentbu/` |
| **The guards**: `agentbu/backend/tests/test_agnostic_base.py` scans `agentbu/` (excluding `industries/`) for industry words (K9), scans **everything including tests and `.ini`/`.toml`** for the names `contentbu` and `supportbu`, and reads the syntax tree for imports of an app. `apps/contentbu/backend/tests/test_agnostic_app.py` scans the app for industry words. `test_restructure_guards.py` compares the OpenAPI `paths` (route list and a SHA-256 of the whole `paths` object) and the two packs to `tests/data/baseline_snapshot.json`, and the token labels, `TOKEN_RE` and tables | `agentbu/backend/tests/`, `apps/contentbu/backend/tests/` |
| Base tests that touch Moved_Code: `business_support.py` and `test_memory_isolation_property.py` (import `ContentPost`), `test_models.py` (lists table `ideas`), `test_repository_smoke.py` (`save_post`), `test_schemas.py` and `test_serialization_roundtrip.py` (`AdvisoryFlagOut`). `test_config.py` and `test_nebius_client.py` mention the purpose names `idea`, `llm_review` only as strings | `agentbu/backend/tests/` (search of 19 files) |
| **The startup site**: `deploy/sites/agentbu/index.html` (English) and `es/index.html`; the caption "The spine is the memory of one business: its profile and, soon, its money." is in the `figcaption`; the tokens are copied inline from the PWA's `styles.css` and "a web test keeps them equal"; `deploy/sites/supportbu/` exists as a three-line page | `deploy/sites/` |
| `apps/` has `contentbu/` and `supportbu/` (a README only). The base has a dependency list without any JWT or crypto library: fastapi, sqlalchemy, alembic, asyncpg, pydantic, pydantic-settings, openai, jinja2, uvicorn, Pillow | `apps/`, `agentbu/backend/pyproject.toml` |
| The web app already has `@playwright/test` and a contrast test (`theme.test.ts`); `vite.config.ts` allows only `.` and `../private-capture` in `server.fs.allow` | skeleton-theme spec, `apps/contentbu/web/` |

## What moves, what stays

Starting point for the Inventory (task 10). The Inventory corrects it against the code.

**Moves to `apps/contentbu/backend/contentbu/`**

| From the base | To | Why |
|---|---|---|
| Models `Idea`, `IdeaCapture`, `ContentPost`, `AdvisoryFlag`, `OwnerEdit` | `contentbu/models.py` | ContentBu's tables (brief) |
| Model `Claim` | `contentbu/models.py` | Foreign key and relationship to `ContentPost` (Question 15); the table stays |
| `captions.py`, `postcheck.py` | `contentbu/captions.py`, `contentbu/postcheck.py` | Caption and post checks are ContentBu's; nothing else in the base uses them |
| Idea and post methods and inputs of `repository.py` (`add_idea` ... `list_owner_edits`, `IdeaInput`, `PostInput`, `ClaimInput`, `AdvisoryFlagInput`, `PostComplianceUpdate`, `StatusConflictError`, `AlreadyAttachedError`, `_get_idea`, `_get_post`, `list_posts_citing_capture`, `apply_capture_sources`) | `contentbu/repository.py` (`ContentRepository`) | Only ContentBu has ideas and posts |
| Schemas `IdeaOut`, `CaptureSubmitOut`, `FailedCheckOut`, `ClaimSourceOut`, `ClaimOut`, `AdvisoryFlagOut`, `ContentPostOut`, `DroppedClaimOut`, `GeneratedPostOut`, `NetworkOut`, `MeOut`, `DemoBusinessOut`, `AppSetupOut`, `GeneratePostIn`, `AttachResearchIn`, `MarkPostedIn`, `EditPostIn`, `RawPost`, `OwnerEditMemory`, `GenerationMemory` (and, to be decided, `CaptureSubmitIn`, `ExtensionCaptureIn`, `AddSourcesIn`) | `contentbu/schemas.py` | ContentBu's request and response shapes. Class names stay, so the OpenAPI component names do not change |
| Tests of the above | `apps/contentbu/backend/tests/` | A test moves with its code |

**Stays in the base** (the brief's list, confirmed): `Business`, `BusinessProfile`, `DiscardedCounter`, `Capture`, `CapturePhoto`,
`NebiusCallLog`, `ApiToken`, `RateEvent`; every check (`length_limit`, `number_coverage`, `required_lines`, `non_empty_text`,
`own_voice`, the registry, `RuleChecker`); profile, tokens, limits, the Nebius client and its log; `style/` (industry loader,
capabilities and the types the checks need); and `RetainedClaim` and `claims.py` helpers while checks use them.

**What else is single-app** (Question 2). These are used by one app, and the Inventory decides each. The marker says what stops a
move.

| Item | Used by | Decision proposed |
|---|---|---|
| `origin.py` (capture origin rules, `SOURCE_TYPES`), `claims.py` (claim resolution), `profile_rules.py` | ContentBu's capture and generation pipeline | Stay for now: `Capture` rows and the profile validation use them, and `captures.source_type` is a table constraint. Revisit when a second app captures |
| `AppLimits.photo_*`, `captures_per_hour`, `generations_per_hour` and the `capture`/`generation` rate kinds | ContentBu | Stay: `rate_events.kind` is a check constraint on a production table |
| Token labels `mcp`, `extension` | ContentBu | Stay: `api_tokens.label` is a check constraint. SupportBu's owner uses `pwa` |
| `CapturePhoto`, `media/` | photo posts (construction) | Stay: brief says so, and the table is in `0006` |
| `Network` publishing fields (`open_url`, `text_param`, `post_domains`) | ContentBu | Stay in `style/types.py` while `DeterministicCheck` takes a `Network` (Question 7) |
| Exception handlers in `create_app` for photo, origin, language and style-pack errors | ContentBu | Move to ContentBu's plugin (`register`) only if the Inventory shows the errors move too. Handlers for those errors stay while their classes stay in the base |
| `components/fakes.py` | base tests and ContentBu | `FakeNebiusClient` and `ScriptedFake` stay; anything shaped by ContentBu's components lives in `contentbu/components/fakes.py` already |
| `config.py` purposes `classification`, `idea`, `vision`, `generation` in `DEFAULT_REASONING_BY_PURPOSE` | ContentBu | Stay (a setting default; unknown purposes keep reasoning on). New purposes `price_review` and `public_*` are added |
| `seed.py` | any business | Stays (it loads profiles; ContentBu-neutral) |
| `AppSetupOut`, `NetworkOut`, `MeOut`, `DemoBusinessOut` | ContentBu | **Move** (listed above) |

## Architecture

```mermaid
flowchart TB
  subgraph base["agentbu/ (the skeleton)"]
    plugin["plugin.py: AgentApp, AppContext, discover_plugins"]
    models["models.py: Base + shared tables + 0008 tables"]
    tools["tools/: prices, facts, guard, handoff, public"]
    checks["checks/: registry + honesty checks + never_a_price, no_private_facts"]
    migrate["migrate.py: base chain + app branches"]
    kit["web-kit/ (e)"]
  end
  subgraph a1["apps/contentbu/ (App_Shape)"]
    p1["plugin.py"] --> m1["models.py (moved)"]
    p1 --> r1["repository.py (moved)"]
    p1 --> v1["migrations/versions/"]
  end
  subgraph a2["apps/&lt;name&gt;/ (made by the hook)"]
    p2["plugin.py + /health"] --> v2["migrations/versions/"]
  end
  a1 -- "public tools only" --> base
  a2 -- "public tools only" --> base
  hook["new-app hook + verify_app.py"] -. builds .-> a2
  test["all-apps test"] -. reads .-> a1
  test -. reads .-> a2
```

### Where the new code lives in the base

```
agentbu/backend/agentbu/
├── tools/                       # priority (a): the four tools
│   ├── prices.py                # find_prices, the word table, FIXED_SENTENCES
│   ├── facts.py                 # public_facts, public_context, leaked_private_values
│   ├── guard.py                 # guard_answer, the PriceReviewer protocol, NebiusPriceReviewer
│   ├── handoff.py               # Handoff dataclass, HandoffRepository, status machine
│   ├── public.py                # public_router, the gates, PublicLimiter, AppCheckGate protocol, resolve_mode
│   └── __init__.py              # the list of public names (PUBLIC_API)
├── checks/never_a_price.py      # registers "never_a_price"
├── checks/no_private_facts.py   # registers "no_private_facts"
├── migrate.py                   # base chain + app branches, one command
└── testing/app_shape.py         # the one checker used by verify_app.py and the all-apps test
```

## Priority (a): the tools

### Tool 1: "never a price" (`tools/prices.py`, `checks/never_a_price.py`, `tools/guard.py`)

Two layers and one entry point.

- **Layer 1, code.** `find_prices(text) -> list[PriceMatch]`, pure, no I/O. A `PriceMatch` has the span and the rule that matched.
  The rules sit in one table so a word is added in one place:

  | Rule | Examples that match |
  |---|---|
  | Currency sign or code before or after an amount | `$50`, `US$ 1,200`, `50 USD`, `€40` |
  | Currency word near an amount | "50 dollars", "1.200 dólares", "20 bucks", "mil pesos" |
  | Spelled amount next to a currency word | "fifty dollars", "cincuenta dólares" (the currency word alone, with no number, also matches) |
  | Range of amounts | `50-80`, "between 50 and 80", "entre 50 y 80" (only with a currency, a price unit or the rest of this table nearby) |
  | "from"/"desde" before an amount with a currency or price unit | "from $50", "desde 50 dólares" |
  | Price units | "per hour", "per square foot", "por hora", "por metro", `/hr`, `/h` |

  A bare number after "from"/"desde" is read as a time or a quantity unless a currency or unit is near (Question 10). Normalization
  runs first: lower case, accent folding, full-width digits, the thousands separators of both languages, `$` with a space. The
  function is conservative: when unsure it matches.
- **Check class.** `NeverAPriceCheck` has slug `never_a_price`, `accepts_context = False`, ignores the network, and fails with the
  matched rule (no echo of the amount into stored data, because the text is never stored for a refused answer).
- **Layer 2, model review.** `PriceReviewer` is a protocol with one method (`review(text, language, business_id) -> bool`, true
  when the text states or implies a price). `NebiusPriceReviewer` calls `NebiusClient.complete` with purpose `price_review`
  (reasoning off, added to `DEFAULT_REASONING_BY_PURPOSE`), the review model and a one-field JSON schema. `FakePriceReviewer`
  goes in `components/fakes.py` and records its inputs.
- **Entry point.** `guard_answer(text, *, language, profile, reviewer, mode)` returns `GuardResult(text, refused, reason)`:
  1. `find_prices` finds something → refuse.
  2. `leaked_private_values` finds something → refuse.
  3. mode `live` and the reviewer says price, or fails → refuse (fail closed). In mode `demo` the review is skipped.
  4. otherwise the answer.
  A refusal returns the Fixed_Sentence of `language` (English default, Spanish `es`). `reason` is for the owner's logs and holds
  the rule name only, never the text.

### Tool 2: public versus private (`tools/facts.py`, `checks/no_private_facts.py`)

- `public_facts(profile) -> PublicFacts` is an allowlist: `name`, the set `business_facts` and `public_info` (`services`, `hours`,
  `areas`: owner-written lines for the public; a new JSONB column `business_profiles.public_info`, default `{}`, added by `0008`;
  the profile update treats an absent value as "unchanged"). **Adding a profile field never
  adds it here**; a test lists the profile's fields and fails when one appears in `PublicFacts` without being named in the
  allowlist table.
- `public_context(profile) -> str` renders Public_Facts in the language of the owner for use as model context. It is the only
  profile text a public answer is written from.
- `leaked_private_values(text, profile) -> list[str]` returns **rules, not values** (the field name), so the result can be logged.
  A Private_Value is any string found in the profile outside Public_Facts, flattened (lists, nested `rule_data`), at least 4
  characters, compared after the same normalization as `find_prices`. A value that equals a Public_Fact is public.
- `NoPrivateFactsCheck` (slug `no_private_facts`) reads `CheckContext.private_values` (a new optional field, default empty;
  adding a defaulted field changes no existing call). It fails like `required_lines` fails: with the field names.

### Tool 3: the owner hand-off (`tools/handoff.py`, table `owner_handoffs`)

```
owner_handoffs
  id          uuid pk
  business_id uuid fk businesses(id) on delete cascade, indexed
  app         text not null          -- the plugin name that made it
  kind        text not null          -- chosen by the app ("quote_request", ...)
  status      text not null default 'open'   -- check: open | seen | done
  summary     text not null          -- a short line for the owner
  details     jsonb not null default '{}'    -- whatever the app needs (a customer's contact, their message)
  created_at, updated_at  timestamptz
  index (business_id, status, created_at)
```

`HandoffRepository(session)` is business-scoped like `MemoryRepository`: every method takes a `business_id`, a foreign id answers
`NotFoundError`. `create` returns a `Handoff` dataclass whose `repr` shows ids and status only. `set_status` follows
`open → seen → done` and `open → done`; anything else raises `InvalidHandoffTransition` (a base error, mapped by the app, as
ContentBu maps its own transitions). There is **no log call** in the module, and the module has a test that reads its own syntax
tree and fails on `logging` or `print` use. The base adds no routes: an app exposes the items behind its own authentication.

### Tool 4: public access (`tools/public.py`, table `public_rate_events`)

The smallest design that meets the brief's rules (Question 3's answer):

```
stranger ──► /api/public/businesses/{id}/...
              │ 1. declared public?       setting PUBLIC_BUSINESS_IDS (like the demo businesses); else 404
              │ 2. App Check              header X-Firebase-AppCheck, verified by AppCheckGate (protocol); no gate in production = 503 closed
              │ 3. per-IP limit           keyed hash of the IP, sliding hour, in the database
              │ 4. per-business limit     keyed hash of the business id, sliding hour, in the database
              │ 5. mode                   resolve_mode(request): demo (no Nebius) or live
              ▼
         the app's handler: builds context from public_context(profile), calls the model only in live mode,
         clears the answer with guard_answer, returns an allowlist response model
```

- **`public_router(prefix_suffix=...)`** returns an `APIRouter` mounted at `/api/public/businesses/{business_id}` with steps 1 to 5 as
  router-level dependencies. An app cannot add a route to it without them. It sets no cookie and its responses carry
  `Cache-Control: no-store`.
- **Declared public.** `AppLimits.public_business_ids` (a tuple of UUIDs, from `PUBLIC_BUSINESS_IDS`). The base `AppLimits` carries
  it, not an app's subclass, because `plugin_limits` uses only the first app's limits object.
- **The limit.** `PublicLimiter.check(scope, key)` where `scope` is `ip` or `business` and `key` is a keyed SHA-256 (HMAC with
  `PUBLIC_IP_HASH_KEY`, a secret from the environment; no key set in production = the public routes are closed). It counts rows
  in `public_rate_events` of the last hour, serializes calls of the same key with `pg_advisory_xact_lock(hashtext(key))` (there
  is no row to `FOR UPDATE`, unlike a token), inserts one row and prunes rows older than two hours, like `RateLimiter`. The IP is
  the last address of `X-Forwarded-For` that Cloud Run adds, never the first (a client can forge the first); a missing header
  uses the socket address. Counts per hour come from `AppLimits.public_per_ip_per_hour` and `public_per_business_per_hour`.
- **The cap for public spend.** `NebiusClient` gets an optional `purpose_prefix_cap`: calls whose purpose starts with `public_` are
  summed from the call log separately and refused at `NEBIUS_PUBLIC_DAILY_COST_CAP_USD` with the same error. The existing global
  cap still applies on top (Question 13).
- **App Check.** `AppCheckGate` is a protocol (`verify(token: str | None) -> None`, raising `AuthenticationError`). Two
  implementations: `FakeAppCheckGate` for tests, and `FirebaseAppCheckGate` (`agentbu/tools/app_check.py`, task 5.4, built after
  Team A accepted PyJWT with `cryptography`), set by `create_default_app` when `FIREBASE_PROJECT_NUMBER` is present. With
  `PUBLIC_APP_CHECK=off` the gate is skipped; a startup check refuses that value unless the database is local.
- **Decision: the App Check `sub` claim is not restricted to our web app ids.** The verifier requires `sub` to be present but
  accepts any app id. `iss` and `aud` already bind the token to our one Firebase project, and only apps registered in that project
  can obtain its tokens, so an allowlist of app ids would add a setting to keep in sync without stopping anyone we don't already
  stop. If the project ever registers an app whose tokens must not reach these routes, this decision is reopened.
- **Responses.** Only allowlist models defined next to the route (`PublicAnswerOut`: `text`, `mode`, `refused`). Nothing is derived
  from `ProfileFields` or `BusinessProfileOut` by `model_validate` of a row.
- **Owner tokens.** A public route never looks at `Authorization`. CORS for it allows no `Authorization` header (the base's CORS
  list is global; the test asserts the preflight of a public route does not list it, see Risks).

### Tool 5: the judges' code and demo mode (`tools/public.py`, `resolve_mode`)

*Approved by the owner (Question 14: yes).* `resolve_mode(request, limits)` returns `live` when the header
`X-Judges-Code` hashes (SHA-256) to a value in `JUDGES_CODE_HASHES` (an environment value from Secret Manager; no code is ever in the
repository) compared with `hmac.compare_digest`, else `demo`. A wrong code counts a `code_guess` row in `public_rate_events` against the
IP's limit (third scope value). Live mode has its own daily budget (`NEBIUS_JUDGES_DAILY_COST_CAP_USD`) on top of the Nebius cap, as a
second purpose-prefix cap. The code's header is added to `redact()` and to the access log's no-header rule (the log already prints no
headers). Without a code the public routes spend nothing. ContentBu's demo mode is not this requirement's move.

## Priority (b): the new-app hook

Twin of `new-industry`. Files:

| File | Role |
|---|---|
| `.kiro/hooks/new-app.json` | `PostFileCreate`, matcher `apps/[^/]+/APP\.md$`, agent action with a short prompt that points at the steering file |
| `.kiro/steering/new-app.md` | The recipe (`inclusion: auto`) and the developer guide (Requirement 7.1) |
| `.kiro/scripts/verify_app.py` | Runs `agentbu.testing.app_shape.check_app(<name>)`, the K9 scans and the app's tests; prints each result |
| `agentbu/testing/app_shape.py` | The one checker of the App_Shape, used by the script and by the all-apps test |

**The App_Shape** (what the hook builds and what the test checks):

```
apps/<name>/
├── APP.md                                    # the input, stays
├── README.md                                 # what it is, how to run its tests
└── backend/
    ├── pyproject.toml                        # name <name>, depends on "agentbu", entry point agentbu.apps: <name> = "<pkg>.plugin:plugin"
    ├── <pkg>/                                # <pkg> = the name with hyphens as underscores
    │   ├── __init__.py
    │   ├── plugin.py                         # class with name, register, lifespan; `plugin = ...`
    │   ├── api/health.py                     # GET /api/<name>/health -> {"app": "<name>", "ok": true}; no database
    │   └── migrations/versions/.gitkeep      # the app's Alembic branch folder; no revision until the app has a table
    └── tests/
        ├── conftest.py                       # the base's testing fixtures
        └── test_app_shape.py                 # plugin loads by entry point, name == folder, health answers, guards pass
.kiro/steering/<name>.md                      # a note: what it is, its tools, its rules
```

**Stop conditions** (same spirit as `new-industry.md`): the name is not lower-case letters, digits and hyphens; `apps/<name>/backend/`
already exists; the name equals an installed plugin's name; `APP.md` asks for something that would need a base change (a new tool,
a table, a route in the base): stop, change nothing, say what is missing. The hook never edits `agentbu/backend/`, another app,
`deploy/`, or `alembic.ini`.

**Does not name another app**: the generated text is built from `APP.md` and the recipe only. The verification greps the new folder
for the other apps' names.

**Windows**: the prompt gives each command with `.venv/Scripts/python` and `.venv/bin/python` ("use the one that exists"), and the
verification script is run with whichever interpreter `sys.executable` finds. The old hook is not changed here (Question 20).

**Verified by a throwaway**: a test creates `apps/zz-throwaway/APP.md` in a temporary copy of the repository layout (not the real
`apps/`), runs the recipe's checker and the app's tests, and deletes **only** that folder. Because the hook's agent cannot run inside a
pytest run, the test builds the folder from the recipe's templates (kept as files next to the steering file) and checks the
checker accepts it, then mutates it (missing entry point, a name that mentions another app, an import of a private name) and
checks the checker rejects each. The agent run itself is measured once by hand in task 7.3 and written in `docs/kiro-log.md`.

## Priority (c): the move

### Models

`contentbu/models.py` declares the moved models on `agentbu.models.Base`. The helper functions (`_uuid_pk`, `_created_at`,
`_updated_at`, `_business_fk`, `_jsonb_default`) become public names (`uuid_pk`, `created_at`, `updated_at`, `business_fk`,
`jsonb_default`) in the base, with the old names kept as aliases inside the base until the move is done, so the declarations are
byte-identical in effect: the same table names, column types, defaults, server defaults, checks, indexes and foreign keys. The
check `ContentBu models equal the baseline` compares `Base.metadata` of the app environment to a snapshot of the metadata taken
**before** the move (task 11 saves it as `tests/data/metadata_baseline.json`: tables, columns with type and nullability, server
defaults, constraint names and texts, indexes, foreign keys).

Import order: the models module of an app must be imported before the metadata is used (mapper configuration and `alembic`).
`ContentBuPlugin` imports `contentbu.models` at module load; `agentbu/backend/alembic/env.py` calls `discover_plugins()` so every
installed app registers its models on `Base`, and refuses an autogenerate or `check` run when no app is installed (a base-only
environment would propose to drop ContentBu's tables).

### Repository

`ContentRepository(MemoryRepository)` in `contentbu/repository.py` carries the moved methods. A subclass is chosen over composition
so that ContentBu's services and tests keep calling one object (no behaviour change, few edits); the subclass uses the base's
`_session` (protected, meant for subclasses). The all-apps public-tools test checks **imports**, not attribute use. `get_capture`
and `get_profile` are base methods the moved ones call. `ContentBu`'s `RepoDep` becomes a `ContentRepoDep` built from the same
`SessionDep`. If the Inventory finds a method that mixes the two families in one transaction (`apply_capture_sources`), it moves
whole.

### Schemas and errors

The moved schema classes keep their names (the OpenAPI component names do not change, so the snapshot hash holds). Base `__all__`
lists shrink. The two ContentBu errors in the base's `repository.py` (`StatusConflictError`, `AlreadyAttachedError`) move; the
base's `PersonalCaptureError` stays with `add_capture`.

### Order of steps (each leaves the suites at the baseline)

1. Inventory and baseline (stop).
2. Public names for the model helpers; the metadata baseline snapshot; the guards that fail on the old state (red first).
3. Move `captions.py` and `postcheck.py` (no model or table involved; the smallest step).
4. Move the schemas.
5. Move the models (`Idea`, `IdeaCapture`, `ContentPost`, `Claim`, `AdvisoryFlag`, `OwnerEdit`); `env.py` loads apps; the metadata
   baseline and the migration tests prove nothing changed.
6. Split the repository.
7. Move the tests; compare the counts; tighten the guards.

## Migrations (Question 1)

**Approach.** Three rules and one mechanism.

1. `0001` to `0007` are the Base_Chain's history, left alone and documented in `alembic/README.md` as "ContentBu's tables were born
   before the skeleton". Production is at `0007`.
2. The code of ContentBu's models moves; the tables do not. They stay on the same `Base` and metadata, so the DDL is identical.
3. The base's two new tables (`owner_handoffs`, `public_rate_events`) are **one new revision `0008` on the same chain** (they are
   the skeleton's, not an app's). It is additive and compatible with `0007`.
4. **An app's own tables go in the app's branch**: the app's `migrations/versions/` folder, `branch_labels = ("<app>",)`,
   first revision `down_revision = None`, and `depends_on = "0007"` if it needs a base table. The app's plugin exposes
   `migrations_dir` (a `Path` from `importlib.resources`, so it works from site-packages), and `agentbu.migrate` builds an Alembic
   `Config` whose `version_locations` is the base folder plus every installed app's folder, then runs the command
   (`python -m agentbu.migrate upgrade heads`). `alembic.ini` stays free of app names (K9 scans `.ini`), and the plain `alembic`
   commands (used by the test fixture and today's release scripts) keep working on the Base_Chain alone.

**Why a wrapper.** `ScriptDirectory` reads `version_locations` before `env.py` runs, so `env.py` cannot add folders. `-x` arguments are
read too late as well. A static list in `alembic.ini` would name the apps.

**What changes for deploy** (handover note to Team A, nothing edited): once an app has a revision, `upgrade head` must become
`upgrade heads` (or `<app>@head` plus `head`), `release.sh`'s `heads | head -1` shows only one head, and the image's migrate folder
must run `agentbu.migrate` (the app's `migrations/` is inside its installed package, so no new `COPY`). While no app has a revision
none of this is needed.

**Tests.**

| Test | What it proves |
|---|---|
| `test_migration_chain_unchanged` | The SHA-256 of each file `0001` to `0007` equals the value recorded by task 1, the revision ids and `down_revision` links are the same, and `heads` is `["0008"]` |
| `test_empty_upgrade_matches_baseline` | `upgrade head` on an empty test database yields the metadata baseline plus the two new tables (inspector comparison of tables, columns, types, defaults, constraints, indexes, foreign keys) |
| `test_check_at_0007` | A database upgraded only to `0007` and then to `0008`; `alembic check` run **in the ContentBu environment** reports no pending change; `check` at `0007` after the move reports only `0008`'s tables (so the move itself adds nothing) |
| `test_app_branch` | A throwaway app (a temporary plugin with its own `migrations_dir` and one revision creating a table with `depends_on="0007"`): `upgrade heads` creates its table, `downgrade <app>@base` removes only it, the base tables are untouched, `heads` shows two heads while the branch is applied |
| `test_no_destructive_ops` | A scan of every revision file and of the new code for `op.drop_table`, `op.drop_column`, `rename`, `stamp`; the existing `0001` to `0007` downgrades are the only allowed `drop` |

The environment note: `alembic check` in the **base-only** venv will now list ContentBu's tables as "removed" (they are in the
database and no longer in the base's metadata). That is expected; the check that matters runs in the app environment, and
`env.py` refuses the autogenerate in a base-only one.

## Priority (d): ContentBu in the hook's shape, and the all-apps test

After the move ContentBu gets what the hook generates and lacks: `contentbu/migrations/versions/.gitkeep`, `GET /api/contentbu/health`
(Question 17), `tests/test_app_shape.py`, a README section and `.kiro/steering/contentbu.md` (a short note; `product.md` stays). Its
registration (`pyproject.toml` entry point, `plugin.py`) is already in the shape.

**The all-apps test** (`agentbu/backend/tests/test_all_apps_shape.py`, using `agentbu/testing/app_shape.py`) reads the folders under
`apps/` from the repository root, so it needs no app installed and names no app:

1. Each folder with a `backend/` has the App_Shape of the tree above (the checker lists what is missing). A folder with no `backend/`
   (the SupportBu placeholder: a README only) is reported as "not built" and does not fail.
2. The entry point key equals the folder name and the value is `<pkg>.plugin:plugin`.
3. **Public tools only**: the checker parses every `.py` under the app's package with `ast` and fails on an import from `agentbu`
   whose module is not listed in `agentbu.PUBLIC_MODULES`, or whose name starts with `_`. `PUBLIC_MODULES` is a tuple in
   `agentbu/__init__.py` (Question 18).
4. The app names no other app (the same words list as the base's guard).

The honest write-up (Requirement 12.4) lives in the README and `docs/kiro-log.md`.

## Priority (e): the brand, and the visual kit

### Brand from a logo (`brand.json`)

- **Hook** `.kiro/hooks/new-brand.json`: `PostFileCreate`, matcher
  `agentbu/industries/[^/]+/businesses/[^/]+/brand/logo\.(svg|png)$`. It runs `.kiro/scripts/brand_from_logo.mjs`.
- **Script**: opens the logo in the Chromium that `@playwright/test` already finds, draws it on a canvas, quantizes the pixels into
  colour buckets (ignoring transparent and near-white or near-black pixels), and returns the main colours by weight. It picks as the
  accent the most saturated main colour that has UI_Contrast on `--bg` and `--surface`; when none passes, it moves the best one's
  lightness in small steps until it does (and sets `"adjusted": true` with the original and the final value). The contrast
  function is the same one `theme.test.ts` uses (imported, not copied). No dependency is added.
- **`brand.json`**: `{"version": 1, "colors": ["#rrggbb", ...], "accent": "#rrggbb", "adjusted": false, "source": "logo.svg"}`.
- **Trademarks**: the script refuses a folder that is not a demo business (the profile's `demo: true` marker or the folder name
  listed in the hook's allowlist), and a test fails when a non-demo `brand/` folder is tracked. Master of the Fixes' brand lives in
  `apps/contentbu/backend/.local/` and is used by the seed from there.
- **How the PWA learns it** (Question 19): the seed copies `brand.json` into a new nullable JSON column of `business_profiles`
  (revision `0009`, additive); `AppSetupOut` gets an optional `brand` field; the PWA applies it by order (brand, `theme.json`, green).
  The logo file itself is built into the PWA's static assets for demo businesses only, keyed by business id at build time.
  Changing `AppSetupOut` changes the OpenAPI snapshot: the same commit updates it deliberately. If the owner prefers not to touch
  the database for a visual, the alternative is a build-time map keyed by the demo business id.

### The visual kit (Question 4's answer)

`agentbu/web-kit/`: `tokens.css` (the skeleton theme's tokens, the single source), `logo.svg`, `src/` with the logo component and
`States` (empty, loading, error), `README.md`. A consumer imports it by an alias (`@agentbu/kit` → `../../../agentbu/web-kit/src` in
`apps/contentbu/web/vite.config.ts` and `tsconfig.json`, with the folder added to `server.fs.allow`). No copy, no workspace, no
package manager change. The startup site's build step reads `tokens.css` (a `build_static.sh` change that is Team A's; until then a
test keeps the inline copy equal to the file). The kit's tests (contrast, no app name) run from the PWA's vitest by including the
folder in its `include` list. Base K9 scans `.css`, `.ts`, `.tsx` and `.svg` under `agentbu/`, so the kit names no app and no
industry by construction.

## Answers to the brief's questions

1. **Migration approach.** See "Migrations": the Base_Chain stays, the models move on the same `Base`, `0008` is the base's own,
   an app owns a branch found through its plugin and run by `agentbu.migrate`. Tested with a database at `0007`, an empty database,
   and a throwaway app.
2. **What else is single-app.** See "What else is single-app" (the table above).
3. **Smallest public-access design.** See "Tool 4": declared-public business, no token, per-IP and per-business database limits with a
   keyed hash, App Check as a protocol, no cookie, allowlist models, a separate public cap, and demo mode as the default if
   Question 14 is yes. Owner tokens are never read on these routes.
4. **Where the kit lives.** `agentbu/web-kit/` imported by an alias. Alternatives weighed: (a) `apps/contentbu/web/` and copy: a
   second app copies files, which is what the question says to avoid; (b) a new `packages/` folder with npm workspaces: a
   package-manager change and a new top-level folder; (c) a published package: out of reach before 4 Dec. The alias keeps one source
   and adds nothing to install.

## Testing

| File | Kind | What it covers |
|---|---|---|
| `tests/test_prices_property.py` | Hypothesis | Requirement 1.6: generated price text never survives `guard_answer`; text with no price passes |
| `tests/test_prices_examples.py` | examples | English and Spanish forms, the false-positive list (phone, street number, year, hours, counts) |
| `tests/test_public_facts_property.py` | Hypothesis | Requirement 2.5: `public_context` holds no Private_Value; a leak never leaves `guard_answer` |
| `tests/test_handoff.py` | integration | Isolation by business (property), the status machine, no `details` in logs, errors or `repr` |
| `tests/test_public_access.py` | integration | Undeclared business 404, per-IP and per-business 429 with `Retry-After`, App Check missing 401, no `Set-Cookie`, owner token ignored, allowlist schema walk, closed with no gate in production |
| `tests/test_migrations_lean.py` | integration | The five tests of "Migrations" |
| `tests/test_agnostic_base.py` (extended) | guard | The tables allowlist of Requirement 11.2, the moved-names import scan |
| `tests/test_all_apps_shape.py` | guard | Requirement 12.2, 12.3 |
| `tests/test_app_shape_checker.py` | examples | The checker accepts the template and rejects each mutation (Requirement 6.6) |
| Moved tests | existing | Moved with their code; counts compared to the baseline |
| `apps/contentbu/backend/tests/test_restructure_guards.py` | existing | Passes unchanged at every step of the move; updated once, for the health route (Question 17) |

Integration tests use the existing test database through `TEST_DATABASE_URL` (the base and the app suites run one after the other,
as `testing.md` says). The known Windows failures are not hidden: `test_d7`, `test_private_capture_standalone`, and the private-capture
H5 and H6 property tests are listed in the baseline and compared by name.

## Correctness properties

1. **No price reaches a customer.** For any generated Price_Shaped_Text in either language, `guard_answer` returns the Fixed_Sentence.
2. **A refusal is never weakened.** A review that says "no price" cannot clear a text `find_prices` matched.
3. **Fail closed.** A review error, a missing gate in production, an undeclared business and a missing hash key each end in a refusal
   or a closed route, never in an answer.
4. **No private value in a public answer.** For any profile, `public_context` holds no Private_Value that is not also public, and a
   text with one never passes `guard_answer`.
5. **The projection is an allowlist.** A profile field not named in the allowlist table never appears in `PublicFacts`.
6. **Handoffs are isolated and silent.** Nothing created for one business is visible to another, and no customer string reaches a log.
7. **Public routes are identical for any caller token.** The response to a Public_Route does not depend on an `Authorization` header.
8. **The move is invisible.** The route snapshot, the OpenAPI hash, the metadata baseline and the migration hashes are unchanged by
   the move (step by step).
9. **Production's chain is append-only.** `0001` to `0007` are unchanged; the only new revision on the chain is `0008` (and `0009`
   if Requirement 13 is built), additive.
10. **Every app has the shape.** For every folder under `apps/` with a `backend/`, the checker finds no missing piece and no private import.

## Risks

- **`Claim` stays versus moves** (Question 15) changes the brief's list. If the owner insists it stays, the only path is a migration
  on a production table, which the brief forbids.
- **The brief's size of `repository.py`** is about twice the work really needed (about 430 lines move). The risk is the mixed methods
  and the services that take one repository object: the subclass keeps that stable.
- **`plugin_limits` uses only the first plugin's limits.** With two apps, SupportBu's limits would be ignored; the public settings
  therefore live in the base `AppLimits`. Changing `plugin_limits` to merge is a base change for SupportBu's spec.
- **CORS is global.** `create_app` adds CORS once, with `Authorization` in `allow_headers`. A public page on another origin would
  need its own origin in `CORS_ALLOWED_ORIGINS`, which then also applies to the owner routes. The test only asserts the public
  routes ignore `Authorization`; the origin list is a deployment decision for Team A.
- **Advisory locks and Neon.** `pg_advisory_xact_lock` works on Neon's pooled connections only in transaction mode when the lock is
  taken and released in the same transaction, which the limiter does. Verified in the integration test, not assumed.
- **The `alembic check` trap** in a base-only environment (see "Migrations"). `env.py` refuses it with a message.
- **Time.** Three days for five things. The order of cuts is in Requirement 15.7.
- **The hook cannot run inside pytest.** The throwaway test checks the recipe's output and checker; the agent run is measured by hand
  once in task 7.3 (Requirement 6.8). Said plainly in the write-up.
