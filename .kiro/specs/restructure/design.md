# Design: restructure (AgentBu base and two apps)

Status: **draft for review**. Nothing has been moved. Facts below come from reading the repository on 16 Nov 2026:
344 tracked files, 64 Python modules in the `contentbu` package (8,590 lines), 68 backend test files (870 tests),
a PWA and a private-capture module.

## 1. Target layout

```
agentbu/                              the base
  backend/
    pyproject.toml                    package `agentbu`
    alembic.ini, alembic/             env.py + the 7 revisions (one chain, unchanged)
    agentbu/                          Python package (table in section 3)
    tests/                            base suite
    README.md, .env.example
  industries/                         industry data, shared by both apps (section 4)
    construction/        {industry.py, businesses/master-of-the-fixes/profile.json, README.md}
    professional-services/ {industry.py, businesses/contabu/profile.json, README.md}
apps/
  contentbu/
    README.md
    backend/
      pyproject.toml                  package `contentbu`, depends on `agentbu`, declares the entry point
      contentbu/                      the app's backend module
      tests/                          app suite
      scripts/                        extension_route_check, newline_check, vision_check
    industries/                       ContentBu's prompts and pack per industry
      construction/        {pack.py, prompts/*.j2, README.md}
      professional-services/ {pack.py, prompts/*.j2, README.md}
    web/                              today's skeleton/web (the PWA)
    private-capture/                  today's skeleton/private-capture
    scripts/                          today's root scripts/*_check.py (end-to-end checks of ContentBu)
  supportbu/
    README.md                         placeholder
.kiro/                                stays; paths inside updated
docs/  LICENSE  .gitignore  .local/   stay
```

Refinements to the brief's layout (reasons in Questions 3 and 6): the backend module sits in
`apps/contentbu/backend/contentbu/` so it has its own `pyproject.toml`; the industry data is a sibling of
`backend/` (`agentbu/industries/`), not inside the Python package.

### Dependency direction

```mermaid
flowchart LR
  subgraph base[agentbu]
    A[agentbu package]
    I[industries data]
  end
  subgraph app[apps/contentbu]
    C[contentbu package]
    P[industries prompts and pack]
    W[web PWA]
    PC[private-capture]
  end
  C --> A
  P --> A
  P -. reads .-> I
  W -->|HTTP| C
  W --> PC
  A -. entry point group agentbu.apps .-> C
```

The dotted arrow from the base to the app is a **name in a group**, not an import. The base discovers installed
plugins at run time with `importlib.metadata.entry_points(group="agentbu.apps")`.

## 2. Where mixed modules are split, and where they stay whole

The rule: a module moves with its dependents. A module is split only when keeping it whole would make the base import
an app or name an app. Everything else stays whole, and the reason is written in the table.

Four modules stay whole in the base on purpose, although they hold ContentBu shapes (captures, ideas, posts):
`models.py`, `repository.py`, `schemas.py`, `origin.py`. Splitting them now means splitting one Alembic chain and one
`MemoryRepository` between two packages without knowing SupportBu's tables. The brief puts "models" in the base.
This is Question 2.

## 3. Mapping: every module of today's `contentbu` package

Base = `agentbu/backend/agentbu/` (written `B/`). App = `apps/contentbu/backend/contentbu/` (written `C/`).
"split" means two destinations, the content divided as described.

| Today (`skeleton/backend/contentbu/`) | Lines | Destination | Reason |
|---|---|---|---|
| `__init__.py` | 21 | `B/__init__.py` (rewritten) and `C/__init__.py` (new) | Docstring describes the whole product; each package gets its own, the base one names no app. |
| `api/__init__.py` | 1 | `B/api/__init__.py` and `C/api/__init__.py` | Empty package markers. |
| `api/app.py` | 261 | **split**: `B/api/app.py` and `C/api/app.py` | Base: `create_app(session_factory, plugins, limits, ...)`, base error handlers (401, 403, 429, 422 validation, 404, 502 Nebius, 500 style pack, photo errors), CORS, upload limit, access log, `create_default_app` with entry-point discovery. App: `ContentBuPlugin` (routers, MCP gateway and mount, handlers for conflict, language, posted link, origin, research, note and photo-note errors, MCP lifespan) and `create_app(...)` with today's signature, used by tests. Order of middleware is kept (R6.4). |
| `api/deps.py` | 148 | **split**: `B/api/deps.py` and `C/api/deps.py` | Base: `get_session`, `SessionDep`, `get_repo`, `RepoDep`. App: `Components`, `ComponentFactory`, `nebius_component_factory`, `get_style_pack`, `StylePackDep`, `PipelineContext`, `get_pipeline`. `auth/deps.py` only needs `SessionDep`. |
| `api/routes.py` | 522 | `C/api/routes.py` | Every route is ContentBu's (captures, ideas, posts, profile screen, devices, extension). Paths unchanged. The profile routes could be shared later; moving them now would change nothing and is not needed. |
| `api/uploads.py` | 97 | `B/api/uploads.py` | Generic body-size guard (`UploadLimit`) driven by the photo limit, which is a base setting (media is base). Sits between CORS and access log, so it must be a base middleware to keep R6.4. |
| `auth/__init__.py`, `auth/deps.py`, `auth/errors.py`, `auth/ratelimit.py`, `auth/tokens.py` | 1, 124, 56, 74, 216 | `B/auth/` (same names) | Tokens, scopes and rate limits are listed as base in the brief. `LABELS = ("mcp","extension","pwa")` and the `label_valid` constraint are ContentBu channels baked into the schema; they stay (Question 2). |
| `captions.py` | 15 | `B/captions.py` | Used by `postcheck.py` (honesty validator). Pure. |
| `checks/` (`__init__`, `length_limit`, `non_empty_text`, `number_coverage`, `own_voice`, `registry`, `required_lines`, `rule_checker`) | 26 to 85 each | `B/checks/` (same names) | "Checks and the honesty validator" are base in the brief. They import only `schemas` and `style.types`. |
| `components/__init__.py` | 75 | `C/components/__init__.py` (trimmed) and `B/components/__init__.py` (new, exports Nebius client) | Re-exports follow the modules. |
| `components/nebius.py` | 254 | `B/components/nebius.py` | Provider client with cost log; both apps call a model. It imports only `config` and `repository` (for `NebiusLogInput`). Not named in the brief (Question 5). |
| `components/classifier.py`, `generator.py`, `idea_generator.py`, `reviewer.py`, `vision.py`, `protocols.py` | 67, 169, 104, 92, 96, 147 | `C/components/` (same names) | Their prompts, schemas and protocols are about captures, ideas, posts and photos of the owner's work. |
| `components/fakes.py` | 439 | **split**: `B/components/fakes.py` and `C/components/fakes.py` | Base: the scripted-fake base class (today `_Scripted`, renamed `ScriptedFake` because another package imports it), `FakeScriptExhaustedError`, `CompleteCall`, `FakeNebiusClient`. App: `FakeClassifier`, `FakeGenerator`, `canned_post`, `GenerateCall`, `FakePhotoDescriber`, `FakeIdeaGenerator`, `FakeLLMReviewer`. |
| `config.py` | 181 | **split**: `B/config.py` and `C/config.py` | Base `Settings`: `DATABASE_URL`, `TEST_DATABASE_URL`, `NEBIUS_*`, `RATE_LIMIT_*`, `CORS_ALLOWED_ORIGINS`, `PHOTO_*`, `ENV_FILE`. App `ContentBuSettings(Settings)`: `CAPTURE_MAX_CONTENT_CHARS`, `CAPTURE_MAX_SOURCES`, `MCP_ALLOWED_HOSTS`, `PUBLIC_DEMO_BUSINESS_IDS` (with its UUID validator). Same variable names, same defaults. |
| `limits.py` | 68 | **split**: `B/limits.py` and `C/limits.py` | Base `AppLimits`: rate per hour, CORS origins, photo fields, `RATE_KINDS`, `split_csv`. App `ContentBuLimits(AppLimits)`: `max_content_chars`, `max_sources`, `mcp_allowed_hosts`, `public_demo_business_ids`, `photo_note_max_chars`. Test code that passes capture fields switches to `ContentBuLimits`: an import change, not a behavior change. |
| `logging_redaction.py` | 153 | `B/logging_redaction.py` | Redacts tokens from every log. The `cbt_` pattern stays. The logger name `contentbu.access` becomes `agentbu.access` (no log consumer exists yet; Question 7). |
| `mcp_server/__init__.py`, `gateway.py`, `server.py` | 1, 87, 173 | `C/mcp_server/` | The MCP connector and its server name "ContentBu" belong to the app. Imports `auth` and `origin` from the base. |
| `media/__init__.py`, `images.py`, `store.py` | 1, 91, 61 | `B/media/` | "Media" is base in the brief. `store.py` uses the `CapturePhoto` model that stays in `models.py`. |
| `models.py` | 427 | `B/models.py` (whole) | One `Base`, one metadata, one Alembic chain. Question 2. The one mention of the product name in the docstring is reworded. |
| `origin.py` | 200 | `B/origin.py` (whole) | Source-link validation and the trust rule ("verified"). `repository.py` and `limits.py` import it. It is the provenance half of the honesty rule. |
| `posted_link.py` | 54 | `C/posted_link.py` | "Posted" is a ContentBu status; only `services/status.py` and the routes use it. |
| `profile_rules.py` | 80 | `B/profile_rules.py` | Validates a business's rule data against an industry. Works on any object with the industry capabilities. Used by `seed`. |
| `repository.py` | 883 | `B/repository.py` (whole) | `MemoryRepository` serves business, capture, idea, post and token-adjacent data in one class. Question 2. |
| `schemas.py` | 569 | `B/schemas.py` (whole) | Imported by checks, components, services and the repository. The API shapes of ContentBu stay in it for now. Question 2. |
| `seed.py` | 232 | `B/seed.py` | Writes businesses and profiles; CLI `python -m agentbu.seed`. Reads `<industries dir>/<industry>/industry.py` and `businesses/`. `resolve_apps_dir` becomes `resolve_industries_dir` and reads `AGENTBU_INDUSTRIES_DIR`, then the legacy name. `--apps-dir` is still accepted. |
| `services/__init__.py` | 45 | `C/services/__init__.py` (trimmed) | Follows its modules. |
| `services/claims.py` | 90 | `B/claims.py` | "Every claim maps to an existing source": the core of the honesty validator. Imports only `schemas`. |
| `services/postcheck.py` | 44 | `B/postcheck.py` | Runs a pack's deterministic checks on a post; already duck-typed through `style.capabilities`. Needs `captions` (base). |
| `services/capture.py`, `edit.py`, `generation.py`, `idea_guard.py`, `photo_capture.py`, `photo_guard.py`, `research.py`, `sources.py`, `status.py`, `texts.py` | 196, 141, 213, 63, 111, 87, 98, 122, 150, 39 | `C/services/` (same names) | The pipeline of ContentBu: capture, ideas, generation, edits, photo posts, research, sources, status. They import only base modules and each other. |
| `style/__init__.py` | 30 | `B/style/__init__.py` | Re-exports of the base types and loaders. |
| `style/types.py` | 159 | **split**: `B/style/types.py` and `C/pack.py` | Base keeps `PromptTemplate`, `Network`, `AdvisoryRule`, `CheckResult`, `RuleDataField`, `RuleDataError`, `CheckContext`, `DeterministicCheck` and a new `Industry` protocol. The app keeps the `StylePack` protocol (prompts, networks, checks) as `contentbu.pack.StylePack`. |
| `style/capabilities.py` | 101 | `B/style/capabilities.py` | Readers with defaults (`pack_languages`, `pack_required_lines`, ...). Duck-typed on `Any`, so they serve an industry and a pack. |
| `style/loader.py` | 116 | **split**: `B/style/loader.py` and `C/pack_loader.py` | Base: path-based import helper, slug check, `load_industry(slug, industries_dir)` (reads `industry.py`, `build_industry()`), cache, `UnknownStylePackError`. App: `load_style_pack(slug, ...)` loads the industry, then `<ContentBu industries dir>/<slug>/pack.py`, calls `build_pack(industry)`, caches, and checks the slug. Directory: `CONTENTBU_INDUSTRIES_DIR`, else the folder next to the package (Question 4). |
| `timeutil.py` | 33 | `B/timeutil.py` | Timezone helpers used by the repository and schemas. |
| `token.py` | 104 | `B/token.py` | CLI `python -m agentbu.token issue`. Works on the token table. |

New files: `B/plugin.py` (the `AgentApp` protocol), `B/testing/fixtures.py` (the database and migration fixtures of
today's `conftest.py`, as a pytest plugin both suites load), `C/plugin.py` (`ContentBuPlugin`), and the two
`pyproject.toml` files.

Everything under `skeleton/backend/` that is not the package:

| Today | Destination | Reason |
|---|---|---|
| `alembic.ini`, `alembic/` (`env.py`, `script.py.mako`, 7 revisions) | `agentbu/backend/` | `models.py` stays whole in the base, so the migrations do. `env.py` changes its import to `agentbu.config`/`agentbu.models`. Revision ids and bodies are untouched (revision 0001 has one comment with the old path, reworded). |
| `conftest.py` | `agentbu/backend/tests/conftest.py` (base) and `apps/contentbu/backend/tests/conftest.py` (loads the same fixtures) | The database fixtures run Alembic in a subprocess with `cwd` = the Alembic folder (new constant). |
| `pyproject.toml` | **split**: `agentbu/backend/pyproject.toml` and `apps/contentbu/backend/pyproject.toml` | Base dependencies: fastapi, sqlalchemy, alembic, asyncpg, pydantic(-settings), openai, jinja2, uvicorn, Pillow. App adds: `agentbu`, `mcp==2.3.0`, `python-multipart==0.0.33`, and the entry point `[project.entry-points."agentbu.apps"] contentbu = "contentbu.plugin:plugin"`. Pytest settings (asyncio mode, markers, `testpaths`) are copied to both. |
| `README.md` | **split**: base README (settings table, migrations, seed, tokens) and app README (routes, MCP, extension, run it) | Each README describes its own folder. |
| `.env.example` | `agentbu/backend/.env.example` (base variables) and `apps/contentbu/backend/.env.example` (app variables) | Same split as `config.py`. |
| `.env` (untracked) | `apps/contentbu/backend/.env` (moved as a file, never read) | The process runs from the app folder. `ENV_FILE` becomes: `AGENTBU_ENV_FILE` if set, else `.env` in the working directory. Today it is relative to the package; the working-directory rule gives the same file for every documented command, because all of them run from the backend folder (Question 6). |
| `scripts/extension_route_check.py`, `newline_check.py`, `vision_check.py` | `apps/contentbu/backend/scripts/` | They drive ContentBu routes and prompts. |
| `.local/` (git-ignored; `apps/construction/{businesses,style}`, `vision-check/`) | `apps/contentbu/backend/.local/` | Moves with the backend by plain `mv`. Its `apps/construction` copy is a private old-layout copy of the industry; it must be re-split by the owner or by the vision check task, listed in the tasks. |
| `.venv/`, `.pytest_cache/`, `.hypothesis/`, `__pycache__/` | not moved; deleted and recreated | A venv holds absolute paths. The old editable install of `contentbu` would shadow the new one. |
| `tests/` (68 test files and 4 helper modules) | split, section 6 | By what each test imports. |

## 4. Mapping: every top-level path

| Today | Destination | Reason |
|---|---|---|
| `skeleton/backend/` | `agentbu/backend/` and `apps/contentbu/backend/` | Section 3. |
| `skeleton/web/` | `apps/contentbu/web/` | The PWA is ContentBu's screen set. Its dev server proxies to a ContentBu backend. Storage keys `contentbu.*` stay. |
| `skeleton/private-capture/` | `apps/contentbu/private-capture/` | The brief puts it in the app. It stays copyable (R7). `file:../private-capture` in the PWA's `package.json` is still correct because both move together. |
| `skeleton/` (the folder) | removed | Empty after the moves. |
| `apps/construction/style/pack.py` | **split**: `agentbu/industries/construction/industry.py` and `apps/contentbu/industries/construction/pack.py` | Industry half: `LANGUAGES`, `TRADE_TERMS`, `RULE_DATA_FIELDS`, the license validators, `LICENSE_LINE_TEMPLATES`, `required_license_lines`, `license_line_required`. ContentBu half: `NETWORKS` (Instagram, Facebook), `CAPTURE_INPUTS`, `FIRST_PERSON_WORDS`, `CHECK_SLUGS`, hard rules, advisory rules, the pack class, prompts. |
| `apps/construction/style/prompts/*.j2` (4) | `apps/contentbu/industries/construction/prompts/` | Prompts are ContentBu's. |
| `apps/construction/style/README.md`, `apps/construction/README.md` | rewritten into `agentbu/industries/construction/README.md` and `apps/contentbu/industries/construction/README.md` | One README per half. |
| `apps/construction/businesses/master-of-the-fixes/profile.json` | `agentbu/industries/construction/businesses/master-of-the-fixes/profile.json` | A business belongs to the industry data both apps share. |
| `apps/professional-services/...` (same 7 paths) | same pattern under `agentbu/industries/professional-services/` and `apps/contentbu/industries/professional-services/` | Industry half: `industry.py` with the default capabilities. ContentBu half: networks (LinkedIn, X), prompts, hard and advisory rules. |
| `scripts/languages_check.py`, `publishing_check.py`, `research_check.py` | `apps/contentbu/scripts/` | End-to-end checks of ContentBu. `ROOT` and `BACKEND` constants change. Their output stays in the root `.local/`. |
| `.kiro/` | stays | Specs, steering, hooks, agents, scripts, MCP settings. Contents updated (section 7). |
| `docs/` | stays | `restructure-brief.md` stays as the source. `kiro-log.md` gets a new entry. Older entries are history. |
| `.local/` (root, git-ignored) | stays | Screenshots and outputs of end-to-end checks (`playwright`, `screenshots*`, `*-check`). Not tied to one folder. |
| `.gitignore` | stays, reviewed | Its path patterns are root-anchored (`/data/`, `/media/`, `/renders/`) or unanchored (`.local/`, `.env*`, `node_modules/`). None names `skeleton`. Expected: no change. |
| `LICENSE` | stays | Whole-repository license. |
| `.git/` | stays | |
| new: `agentbu/README.md`, `apps/contentbu/README.md`, `apps/supportbu/README.md` | new | One entry point per folder. |
| new: root `README.md` | **Question 8** | The repository has none today. |

`apps/contentbu/private-capture/.local/` (holds `check-results-2026-11-15.json`) and
`apps/contentbu/private-capture/firebase-config.local.json` move with their folder, by `mv`, unread.

## 5. How an app registers on the base

```python
# agentbu/backend/agentbu/plugin.py  (no import of any app)
class AgentApp(Protocol):
    name: str                                    # "contentbu"
    def register(self, app: FastAPI, ctx: AppContext) -> None: ...
        # include routers, add exception handlers, add inner middleware, store app.state values
    def lifespan(self, app: FastAPI) -> AbstractAsyncContextManager[None]: ...
        # entered by the host for the app's lifetime (ContentBu: the MCP session manager)
```

`AppContext` carries `session_factory`, `limits` and `industries_dir`. The base `create_app` does, in this order:

1. install log redaction, check the photo store;
2. build `FastAPI(title="AgentBu")` with a lifespan that enters every plugin's `lifespan`;
3. call `plugin.register(app, ctx)` for each plugin (ContentBu adds its routers, its handlers, and the **MCP gateway**
   middleware, which is the innermost);
4. add base middleware in today's order: CORS, then `UploadLimit`, then `AccessLog` (outermost);
5. add the base exception handlers.

Plugins come from the argument `plugins=[...]` (tests pass them explicitly) or, for `create_default_app`, from
`entry_points(group="agentbu.apps")`. With no plugin installed the server starts and answers nothing but the
framework routes. The FastAPI title changes from "ContentBu" to "AgentBu": it shows only in `/docs` and
`/openapi.json` (Question 7).

ContentBu's side:

```python
# apps/contentbu/backend/contentbu/plugin.py
class ContentBuPlugin:
    name = "contentbu"
    def register(self, app, ctx): ...   # routers, handlers, McpGateway, app.state.component_factory
    def lifespan(self, app): ...        # mcp_server.session_manager.run()
plugin = ContentBuPlugin()               # target of the entry point
```

`apps_dir` on `app.state` becomes `industries_dir` (base) and `contentbu_industries_dir` (app). The ContentBu
`create_app(session_factory, component_factory, apps_dir, limits)` wrapper keeps the old keyword names for the tests,
so test code changes imports only.

**Pack prompts and checks.** A ContentBu pack file exposes `build_pack(industry) -> ContentBuPack`. The pack
delegates `languages`, `rule_data_fields`, `required_lines` and `trade_terms` to the `industry` it receives, and
adds `networks`, prompts, hard rules, advisory rules, `first_person_words`, `capture_inputs` and `check_slugs`.
Checks are not "registered" by the app: they are the base's registry, selected by slug in the pack. A future app
that needs a new check adds it to `agentbu/checks/`, which is a base change on purpose, since checks are the honesty
validator. The attribute names are exactly today's, so `style.capabilities` and every caller work unchanged.

## 6. How industries are shared

| Item | Where | Why |
|---|---|---|
| Rule data fields and validators (license number, state, line on/off) | `agentbu/industries/<i>/industry.py` | The industry defines the rule, the business supplies the data. SupportBu needs the same fields. |
| Required lines (`CSLB Lic. #...`) | `industry.py` | Listed as base in the brief. |
| Languages, trade terms | `industry.py` | Facts about the trade and the owner's audience. |
| Example businesses (`profile.json`) | `agentbu/industries/<i>/businesses/` | Seeded by the base command; shared. |
| Networks (Instagram, Facebook, LinkedIn, X) and their limits | `apps/contentbu/industries/<i>/pack.py` | Publishing. SupportBu has none. |
| Prompts (4 per industry) | `apps/contentbu/industries/<i>/prompts/` | Today's prompts are ContentBu prompts. |
| Hard rules, advisory rules | `pack.py` (ContentBu) | They are instructions about posts. SupportBu will have its own (never give prices). |
| `first_person_words`, `capture_inputs`, `check_slugs` | `pack.py` (ContentBu) | They exist for posts and the capture screens. |

Loading order: the seed command and ContentBu both call `load_industry(slug)`; only ContentBu then loads the pack.
Seeding therefore works with the base alone (R5.4).

`agentbu/industries/<i>/industry.py` exposes `build_industry() -> Industry`. The `Industry` protocol requires `slug`;
`languages`, `rule_data_fields`, `required_lines(rule_data)`, `trade_terms` and `default_languages` are optional with
the defaults of `style/capabilities.py`.

## 7. Everything outside the code that names a path

| Where | Today | Change |
|---|---|---|
| `alembic.ini`, `alembic/env.py` | `script_location = alembic`; imports `contentbu.config`, `contentbu.models` | Same `script_location` in the new folder; imports become `agentbu.*`. Run from `agentbu/backend`. |
| `pyproject.toml` | `name = "contentbu"`, `packages = ["contentbu"]` | Two files (section 3). Optional dev dependencies and pytest settings copied. |
| Test configuration | `testpaths = ["tests"]`; `conftest.py` builds `_BACKEND_DIR` for Alembic | Base suite: `agentbu/backend/tests`. App suite: `apps/contentbu/backend/tests`. Fixtures in `agentbu.testing.fixtures`; `_BACKEND_DIR` becomes `ALEMBIC_DIR` from the installed `agentbu` package location. |
| Vite config (PWA) | `fs.allow: [".", "../private-capture"]`; proxy 8001; port 5174 | No change to the values: both folders move together. Ports are the owner's and are not edited. |
| `package.json` of the PWA | `"private-capture": "file:../private-capture"`, name `contentbu-web` | No change. `package-lock.json` is regenerated only if `npm ci` complains. |
| `playwright.config.ts`, `tsconfig.json` (web and private-capture) | relative to their folder | No change. |
| Hook `en-es-strings-check.json` | matcher `skeleton/web/src/i18n/...`; command `cd skeleton/web && npx vitest ...` | `apps/contentbu/web/...`. |
| Hook `new-industry.json` | matcher `apps/[^/]+/INDUSTRY\.md$`; builds `apps/<slug>`; runs `verify_industry.py` from `skeleton/backend` | New trigger file: `agentbu/industries/<slug>/INDUSTRY.md` (matcher `agentbu/industries/[^/]+/INDUSTRY\.md$`). Builds both halves. Rule "do not change skeleton or the two apps" becomes "do not change `agentbu/backend`, `apps/contentbu/backend` or the two existing industries". "`apps/restaurant` is reserved for the demo" becomes "`agentbu/industries/restaurant`". Commands run from `apps/contentbu/backend`. |
| Steering `structure.md` | the old tree | Rewritten for the new tree. It already says "skeleton" and "apps"; the vocabulary changes to base, industry, app. |
| Steering `testing.md`, `tech.md`, `product.md` | mention `skeleton/backend`, `skeleton/web`, "skeleton" | Path updates. `product.md` also says "Two demo apps: professional-services, construction": these are industries; reworded. These edits keep the owner's rules and change names only. |
| Steering `new-industry.md` | recipe builds `apps/<slug>`; "skeleton" 9 times | Rewritten for the two halves and the new commands. |
| Agent `honesty-reviewer.md` | scope `apps/*/style/**`, `apps/*/businesses/*/profile.json`, `apps/*/INDUSTRY.md` | Scope `apps/contentbu/industries/**`, `agentbu/industries/**` (industry.py, profile.json, INDUSTRY.md). |
| `.kiro/scripts/verify_industry.py` | `APPS = parents[2]/"apps"`; imports `contentbu.*` | Looks in both halves; imports `agentbu.*` and `contentbu.*`; runs with the app venv. |
| `.kiro/settings/mcp.json` | Playwright, `.local/playwright` | No change. |
| Root `scripts/*_check.py` | `BACKEND = ROOT/"skeleton"/"backend"`, docstrings | Move to `apps/contentbu/scripts/`; `ROOT`, `BACKEND` and the docstrings change. |
| `skeleton/web/scripts/i18n-review.mjs` | writes `docs/es-review.md`, mentions `skeleton/web/...` in the generated header | New paths in the code and in the generated header. `docs/es-review.md` is regenerated once. |
| READMEs | `skeleton/backend/README.md`, `skeleton/web/README.md`, `skeleton/private-capture/README.md` and `check/README.md`, `apps/construction/README.md`, two `style/README.md` | Rewritten for their new places (section 3). |
| Code comments and docstrings that name a path or the old package | about 40 | Reworded to the new names. Includes `web/src/api/types.ts` ("mirroring skeleton/backend/contentbu/schemas.py"), `web/.env.example`. |
| Deployment spec `.kiro/specs/deployment/*` | Dockerfile copies `skeleton/backend/pyproject.toml`, `skeleton/backend/contentbu`, `skeleton/backend/alembic`; `CONTENTBU_APPS_DIR=/srv/apps`; `uvicorn contentbu.api.app:create_default_app`; `.dockerignore` lists `skeleton/web`, `skeleton/private-capture`; builds `skeleton/web` and `skeleton/private-capture`; seed commands | Updated in place (nothing is built yet): Dockerfile copies `agentbu/backend`, `apps/contentbu/backend`, `agentbu/industries` and `apps/contentbu/industries`; installs both packages; `AGENTBU_INDUSTRIES_DIR=/srv/agentbu/industries`, `CONTENTBU_INDUSTRIES_DIR=/srv/contentbu/industries`; CMD `uvicorn agentbu.api.app:create_default_app --factory ...`; migration job runs from `/srv/agentbu` where `alembic.ini` lives; `.dockerignore` and the "no COPY of ..." test use the new paths; seed commands become `python -m agentbu.seed`; the private demo tree keeps its layout (one dir with `<industry>/industry.py` and `businesses/`). Cloud names (`contentbu-73210`, `contentbu-api`, `contentbu-migrate`) are unchanged. |
| Older specs (`skeleton-core`, `capture`, `construction`, `hybrid-capture`, `publishing`) | paths and package names throughout | Not rewritten. One note at the top of each. |
| `docs/kiro-log.md` | running log | New entry. Old entries untouched. |
| `docs/product-brief.md`, `docs/publishing-brief.md`, `docs/private-capture-brief.md`, `docs/es-review.md` | mention `skeleton` | Briefs are history and are not edited. `es-review.md` is generated (above). |

## 8. Tests

The 68 test files and four helper modules split by what they import. Counts are by file; the exact list is made by a
script in the first task, from the import lines.

- **Base suite** (about 22 files; imports only base modules; runs with `agentbu` alone): `test_models`, `test_tokens`,
  `test_config` (base settings), `test_style_loader` and `test_style_types` (industry part), `test_length_limit_check`,
  `test_length_limit_property`, `test_number_coverage_check`, `test_rule_checker`, `test_sourced_numbers_property`,
  `test_claims`, `test_image_hygiene_property`, `test_seed`, `test_repository_smoke`, `test_memory_isolation_property`,
  `test_nebius_client`, `test_schemas`, `test_serialization_roundtrip`, `test_secret_hygiene` (its `api.app` part
  uses a stub plugin), the K9 test, and the three new tests (R4.1, R4.3, plugin order R6.4).
- **App suite** (about 46 files): everything that imports `api.app`, `components` (except Nebius), `services`,
  `mcp_server`, `posted_link`, the two pack tests, the construction and professional-services flow and property tests.
  Helpers `api_env.py`, `capture_support.py`, `photo_support.py`, `route_registry.py`, `number_oracle.py` go with them.
- Property tests keep their names and "Feature:" comments. The `Validates:` lines are untouched.

K9 and its siblings: `test_k9_the_skeleton_names_no_industry` is renamed `test_k9_the_base_names_no_industry` and scans
`agentbu/` excluding `agentbu/industries/`. Because the PWA and private-capture leave the scanned tree, a second scan
over `apps/contentbu/` (code, not `industries/`, tests and `node_modules`) keeps today's guarantee for them
(Question 1).

## 9. Phases (order that keeps the tree runnable)

A refactor first, in place, then a mechanical move, so every step can be tested and git sees the renames.

| Phase | What | Check at the end |
|---|---|---|
| 0 | Record the baseline: `pytest --collect-only` (870), test names, route table, `vitest` counts, K9 result | Files saved in `.local/` (git-ignored) |
| 1 | In place, still `skeleton/` and package `contentbu`: add `plugin.py`, split `api/app.py`, `api/deps.py`, `config.py`, `limits.py`, `fakes.py`, `style/` and the packs into two halves **inside the same package**; move the industry data under a new `industries/` folder; add the legacy-name shim | Full backend suite green; route-table test green |
| 2 | Mechanical move with `git mv` (no content edits): `skeleton/backend/contentbu/...` to `agentbu/backend/agentbu/` and `apps/contentbu/backend/contentbu/`; web, private-capture, scripts, tests, data | `git status` shows renames only |
| 3 | Rewrite imports (scripted, by module table), the two `pyproject.toml`, `alembic/env.py`, conftest, hooks, scripts; recreate venvs | Base suite green with only `agentbu` installed; app suite green; web and private-capture suites green |
| 4 | Add the new tests (R4, R6.4, R1.5 names, private-capture copy) | Green |
| 5 | Docs: steering, agent, hooks, READMEs, deployment spec, notes on old specs, kiro-log | Search finds no stale path outside notes |
| 6 | Fresh clone check (section 10) | R9 satisfied |

Phase 1 is where most review effort belongs. After it, phases 2 and 3 are mostly mechanical.

## 10. Size of the move

| Measure | Number |
|---|---|
| Tracked files under `skeleton/` that move | 287 |
| Tracked files under `apps/` (industries) that move or split | 15 |
| Root `scripts/` that move | 3 |
| Python modules of the package | 64: 8 split, about 30 to the base, about 26 to the app |
| `contentbu` import lines inside the package | 219 |
| `contentbu` import lines in tests, scripts, Alembic and `.kiro/scripts` | 425 in 76 files |
| Of those import lines | base modules become `agentbu.x`; app modules keep `contentbu.x` |
| Files with hand-written changes (splits, `pyproject`, `env.py`, `conftest`, plugin, loaders, 8 split modules, new tests) | about 25 |
| Non-code files edited for paths (steering 5, hooks 2, agent 1, scripts 5, READMEs 8, deployment spec 3, old-spec notes 5, `i18n-review`, `.env.example` 3, comments about 40) | about 70 |
| New files | about 15 (two pyprojects, plugin, `industry.py` x2, READMEs x4, tests x4, `testing/fixtures.py`) |

Imports of kept names (`cbt_`, the `contentbu.pwa` storage keys, "ContentBu" MCP name) do not change.

## 11. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| The reused name `contentbu` hides a wrong import: a base module left importing `contentbu.models` would still import if the old venv has the old package | Passes locally, breaks in the clean image | Recreate every venv. The base suite runs with `agentbu` alone. The AST import test fails on any base import of `contentbu`. |
| Middleware order changes when the gateway, upload limit and CORS are registered by two parties | A 413 or 401 response gains or loses CORS headers | The plugin adds only the innermost middleware; the host adds the rest in fixed order. A test asserts the order (R6.4) and one response each for 413 and 401. |
| Pack split changes what a pack exposes, so a check or prompt silently gets a default (`getattr` hides a missing attribute) | A rule stops applying with no error | The pack tests compare the composed pack's attributes with a saved snapshot of today's (languages, rule data fields, required lines, hard rules, advisory rules, networks, check slugs, prompt text hash) taken in phase 0. The construction and professional-services property tests (K2 to K9) run unchanged. |
| Alembic in a subprocess finds the wrong folder | Every database test skips or fails | `ALEMBIC_DIR` is computed from the installed `agentbu` package, tested by the migration round trip (R9.3). |
| `.env` and untracked files lost or read | Owner's secrets exposed, or the app cannot start | They are moved with `mv` by name and never opened. `ENV_FILE` rule documented. |
| Two entry points of the same app, or none, in a venv (old editable install) | Duplicate routes, or a server with no routes | `create_default_app` raises if two plugins share a `name`, and logs the list it loaded. Test: with no plugin, the factory starts and has no `/api` routes. |
| Deployment image paths | The first deploy fails | The deployment spec is updated before it is built; its Dockerfile test (D4) is updated with the new paths; the image check loads both industry halves. |
| Git history of split files | `git log --follow` loses part of the history for 8 modules and the two packs | Phase 1 splits in place and Phase 2 only moves, so the larger half of each file keeps its history. |
| The private `.local/apps/construction` copy uses the old layout | The vision check cannot find the pack | Task to re-split it by hand. It is git-ignored and may hold the owner's data; Kiro moves it by name only. |
| Behavior of `ENV_FILE` (working directory instead of package) | A command run from another directory finds no `.env` | Documented. Every command in the READMEs runs from the backend folder. A test covers `AGENTBU_ENV_FILE`. |
| Time: it is 16 Nov and feature freeze is 22 Nov | The move eats the polish window | Phases 1 to 3 are the whole risk; phase 5 can slip. If time runs out, Phase 1 alone is worth keeping, because it creates the seam without moving files. |

## 12. How the move is checked (R9)

1. Baseline from phase 0 versus after phase 3: test count (870 + new), route table, pack snapshots, K9.
2. Base suite in a venv with only `agentbu` installed. App suite in a venv with both.
3. `npm ci`, `vitest --run` and `tsc` in the PWA and in private-capture; the private-capture copy test.
4. Alembic `upgrade head`, `downgrade base`, `upgrade head` on the test database.
5. Start the app on an unused port (not 8001, 5174, 5175, 5191), call a route, call MCP `initialize`; stop it.
6. A fresh `git clone` of the branch into a temporary folder, then steps 2 to 4 there.
7. `grep` for `skeleton`, `contentbu.` and `CONTENTBU_APPS_DIR` outside the notes and the shim.

## Questions

Numbered; each says what I propose. I need an answer to 1, 2, 4 and 8 before `tasks.md`.

1. **K9 and the industry data.** The brief puts the industries inside the base, and the industry data names its
   industry (CSLB, "contractor", the license rule). K9 as written would fail on `agentbu/industries/`. I propose
   scanning `agentbu/` without `industries/` and adding a second scan over `apps/contentbu/` code, because the PWA and
   private-capture (scanned today) leave the base. Is that the intent?
2. **`models.py`, `repository.py`, `schemas.py`, `origin.py` stay whole in the base.** They hold the captures, ideas
   and posts tables and shapes of ContentBu, and the token labels `mcp`, `extension`, `pwa` and the rate kinds
   `capture`, `generation` are ContentBu channels fixed by database constraints. The brief lists "models" in the
   base and forbids schema change, so I keep them and reword the docstrings to satisfy the name test. This leaves the
   base holding ContentBu tables, which a reader may notice. The honest split (app-owned tables with their own
   Alembic branch) belongs to the SupportBu spec, when its tables exist. Agree?
3. **Layout refinement.** I put the app backend at `apps/contentbu/backend/contentbu/` and the industries data at
   `agentbu/industries/` (next to `backend/`, not inside it). The brief shows `agentbu/backend/` and
   `agentbu/industries/` as siblings, so this matches; for the app I added `backend/` to give it its own
   `pyproject.toml`. Agree?
4. **One variable cannot name two directories.** `AGENTBU_INDUSTRIES_DIR` finds `industry.py` and `businesses/`.
   ContentBu's `pack.py` and prompts live elsewhere, so the app needs its own variable, `CONTENTBU_INDUSTRIES_DIR`
   (the brief names only the base's). A legacy `CONTENTBU_APPS_DIR` can still point at a private tree of businesses
   and industry data, but it cannot also carry old-layout `style/pack.py` files, so a private tree in the old layout
   must be re-split. Is a second variable acceptable? The alternative is to ship the pack files inside the `contentbu`
   Python package, which removes the variable but breaks "adding an industry is only a folder".
5. **Modules the brief did not place.** I put the Nebius client (`components/nebius.py`), the upload-size middleware,
   `claims.py`, `postcheck.py` and `captions.py` in the base, and the classifier, generator, idea generator, reviewer,
   vision and every `services/` module in the app. The brief's base list is "models, auth and tokens, rate limits,
   checks and the honesty validator, style-pack loader, profiles and business facts, media, logging redaction". I read
   "honesty validator" as `claims` + `postcheck` + `captions`. Also, `Network` keeps its publishing fields
   (`open_url`, `post_domains`) in the base; a clean split (a base `Channel` with the limit, a ContentBu `Network`
   with the rest) is possible but changes the types every check receives, so I defer it.
6. **Two Python projects, `.env` in the app folder.** Two `pyproject.toml`, two venvs (the app venv installs the base
   in editable mode). `.env` moves to `apps/contentbu/backend/` and is found from the working directory (or
   `AGENTBU_ENV_FILE`) instead of from the package. Base tests need `TEST_DATABASE_URL` in the environment or their
   own `.env`. Is that acceptable?
7. **Small renames a reader never sees but the name test forces.** The access logger `contentbu.access` becomes
   `agentbu.access`; the FastAPI title becomes "AgentBu" (visible in `/docs`). No deployed consumer depends on either
   today. Keep the old logger name through an allow-list entry in the name test instead?
8. **Root README.** The repository has no root `README.md`. The point of this spec is that a reader sees one base and
   two apps; a short root README (three paragraphs and a map) would do that. It is outside the brief. Add it in
   phase 5?
9. **Where the brief and the code disagree on cost.** The brief says "no behavior change, same count of tests".
   Every test that builds `AppLimits` with capture fields, reads a tmp "apps dir" with `style/pack.py`, or imports
   `contentbu.style.StylePack` needs a line changed. The count stays 870 and the new tests add to it; I list this so it
   is not read as a change in coverage.
10. **Deployment spec timing.** The deployment spec is not built yet, so updating it is cheap. If the owner has
    started a deploy outside the spec, tell me before phase 5.

## Changes made while implementing (checkpoint A)

Differences from the design above, each small:

- **Photo limits stay in the base.** `PHOTO_NOTE_MAX_CHARS` and `photo_note_max_chars` are in the base `Settings` and
  `AppLimits` with the other photo settings. `ContentBuLimits` adds only `max_content_chars`, `max_sources`,
  `mcp_allowed_hosts` and `public_demo_business_ids`.
- **Industry loader name.** `agentbu.style.loader.load_industry_definition(slug, industries_dir)` (the seed module already
  has a `load_industry` that writes to the database).
- **`CheckPack` protocol** in `agentbu/style/types.py`: what `postcheck` needs from an app's pack, so `postcheck` does not
  name ContentBu's `StylePack`.
- **Plugin protocol.** `register(app, ctx)` and `lifespan(app)`, plus an optional `build_limits()` that `create_default_app`
  uses to build the limits object (the first plugin that offers one; with two apps the SupportBu spec defines how limits
  combine).
- **ContentBu `create_app`** keeps `session_factory, component_factory` and renames `apps_dir` to
  `contentbu_industries_dir`; it adds `industries_dir` for the base's folder. `app.state.apps_dir` became
  `app.state.industries_dir` (base) and `app.state.contentbu_industries_dir` (app).
- **Test helpers.** `number_oracle`, `images` (`make_image`) and `nebius_support` moved into `agentbu.testing`; the fixtures are
  `agentbu.testing.fixtures`; tests that name a business of an industry keep their helper in the app suite.
- **Legacy variable name.** The no-app-name test allows exactly one word: `CONTENTBU_APPS_DIR`, the legacy variable the
  loader still reads. Nothing else.
- **Alembic.** Run it from the backend folder that holds the settings file, with `-c ../../agentbu/backend/alembic.ini`.
- **Tests.** The base suite has 200 tests and the app suite 719 (919 in all: 870, minus the 3 old K9 scan tests, plus 52 new).
