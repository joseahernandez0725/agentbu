# Requirements: restructure (AgentBu base and two apps)

Source: `docs/restructure-brief.md`. Status: **draft for review**. No file has been moved. Open points are in
`design.md`, section "Questions".

## Introduction

The product is presented as **AgentBu**: a base for agents that know a small business and never invent or leak
anything, with two apps on top, **ContentBu** (exists) and **SupportBu** (next spec). Today the repository says
something else: the base's Python package is `contentbu`, the base lives in `skeleton/`, and the two folders under
`apps/` are industries, not apps. The hackathon rules ask for two separate repo folders for the two separate
applications.

This spec reorganizes the repository. It changes no behavior.

## Glossary

- **Base**: `agentbu/`, the code and data every app shares. Python package `agentbu`.
- **App**: a folder under `apps/` with its own backend module, its own front end and its own prompts. Today
  `apps/contentbu/`; later `apps/supportbu/`.
- **Industry**: what a business in a trade has (rule data fields, languages, required lines, trade terms, example
  businesses). Shared by both apps. Lives in `agentbu/industries/<industry>/`.
- **Industry prompts and pack**: the ContentBu half of today's style pack (prompts, networks, hard and advisory
  rules, check list). Lives in `apps/contentbu/industries/<industry>/`.
- **Plugin**: the object an app gives the base so that the base can register the app's routes, error handlers and
  startup work on the one server.
- **Legacy name**: `CONTENTBU_APPS_DIR`.

## Requirements

### R1. No behavior change

**User story:** As the owner, I want the move to be invisible to every user, so that nothing that works today breaks.

1. Every HTTP route keeps its method, path, status codes, response bodies and `code` fields. A test compares the
   route table (method, path, label scope) before and after.
2. The database schema is unchanged. Alembic keeps its seven revisions with the same ids and one chain. No new
   revision is added.
3. Every existing backend test passes. Today `pytest --collect-only` reports **870** tests. After the move the
   count is 870 plus the new tests of R7 and R9, minus none. Any other difference is listed and explained in the
   task that causes it.
4. Every web and private-capture test passes with the same count as today.
5. Tokens keep the `cbt_` format, and existing tokens verify. Database names, browser storage keys `contentbu.*`,
   the MCP server name "ContentBu", ports and all route paths are unchanged.

### R2. One base and two app folders

**User story:** As a judge opening the repository, I want to see one base and two separate application folders.

1. The repository root has `agentbu/` (the base) and `apps/` with `contentbu/` and `supportbu/`. The folder
   `skeleton/` no longer exists.
2. `apps/contentbu/` holds the ContentBu backend module, its PWA (today's `skeleton/web`), its private-capture
   module (today's `skeleton/private-capture`), its prompts per industry and its end-to-end check scripts.
3. `apps/supportbu/` holds a README that says what the app will do and that it is built in the next spec. It holds
   no code.
4. `apps/construction/` and `apps/professional-services/` no longer exist as top-level folders under `apps/`.
   Each is split into the industry half and the ContentBu half (R5).
5. Every top-level path and every module of today's `contentbu` package has a destination and a reason in
   `design.md`. No file is left unmapped.

### R3. Rename only what a reader sees

1. The base Python package is `agentbu`. The ContentBu backend package is `contentbu` (it holds only the app's own
   code).
2. `python -m agentbu.seed` and `python -m agentbu.token` replace `python -m contentbu.seed` and
   `python -m contentbu.token`.
3. `AGENTBU_INDUSTRIES_DIR` replaces `CONTENTBU_APPS_DIR`. The legacy name is still read when the new one is unset,
   and a warning naming the new variable is logged once per process. The warning never prints the value.
4. The kept names listed in R1.5 are listed again in a test, so a later rename cannot change them by accident.

### R4. The base never imports an app and names no industry and no app

1. A test fails if any file under `agentbu/` imports `contentbu`, `supportbu` or anything under `apps/`. It
   parses imports (ast), so a comment does not count and a string import does.
2. The K9 test (the base names no industry) is kept and pointed at `agentbu/`. Its scan covers the base code and
   excludes `agentbu/industries/` (data that names its industry by design). See Question 1.
3. A new test fails if the words "ContentBu" or "SupportBu" appear in any file under `agentbu/`, in any case,
   except the allowed list in the test itself (for example the `cbt_` token prefix is not a name; the list is empty
   unless review decides otherwise).
4. Every test of the base suite passes in a virtual environment where **only** `agentbu` is installed. This proves
   the base does not need an app at run time.

### R5. Industries are shared; ContentBu prompts are ContentBu's

1. `agentbu/industries/<industry>/` holds the industry data: `industry.py` (rule data fields and their validators,
   required lines, languages, trade terms), `businesses/<business>/profile.json`, a README, and, for a new
   industry, `INDUSTRY.md`.
2. `apps/contentbu/industries/<industry>/` holds `pack.py` (networks, hard rules, advisory rules, first-person
   words, capture inputs, check list), `prompts/*.j2` and a README.
3. The loaded ContentBu style pack exposes the same attributes as today's pack (`languages`, `required_lines`,
   `rule_data_fields`, `networks`, prompts, and so on), so callers outside the loader do not change.
4. The seed command validates a business's rule data using only the industry half. It does not need ContentBu.
5. Adding an industry is still "create a folder, a hook builds it". The hook now builds the two halves and
   changes no code in `agentbu/backend` or `apps/contentbu/backend`.

### R6. One server

1. The deployment still runs one backend process and one Cloud Run service. No second service is created.
2. The base's application factory takes a list of plugins. Each plugin registers its routers, error handlers,
   middleware and startup work. ContentBu is the only plugin today.
3. The production entry point discovers installed plugins through a Python entry-point group `agentbu.apps`, so
   adding SupportBu later needs no edit in the base.
4. Middleware order is the same as today (innermost to outermost: MCP gateway, CORS, upload limit, access log). A
   test asserts it, because a different order changes which responses carry CORS headers.

### R7. Private capture stays copyable

1. `apps/contentbu/private-capture/` has no import, path or configuration that points outside its own folder,
   except the web app's dependency on it (`file:../private-capture`), which points inward.
2. A test copies the folder to a temporary directory, installs, type-checks and runs its tests there. It passes.

### R8. History, specs, steering, hooks, agents and scripts

1. Files are moved with `git mv` so history follows them. Moves and content edits are in separate commits where
   possible, so git detects the renames.
2. Each spec written before this change (`skeleton-core`, `capture`, `construction`, `hybrid-capture`,
   `publishing`) gets a short note at the top: paths moved, see `.kiro/specs/restructure/`. Their text is not
   rewritten.
3. The `deployment` spec is updated to the new paths (it is not built yet), and says so in a note at the top.
4. Steering (`structure.md`, `testing.md`, `tech.md`, `new-industry.md`, `product.md` where it names paths), the
   hooks, the `honesty-reviewer` agent, `.kiro/scripts/verify_industry.py`, the root `scripts/`, every README, the
   web `i18n-review` script and the code comments that name a path all use the new paths. A search for `skeleton/`
   and `contentbu/` outside the notes of R8.2 finds nothing stale.
5. `.gitignore` is reviewed. It is expected to need no change, and the review is recorded.

### R9. Checks that prove the move

1. The full backend suite, the web suite, the private-capture suite and the type checks pass after each phase that
   leaves the tree runnable (`design.md`, "Phases").
2. A fresh clone installs and runs: base venv with `agentbu` only (base suite), app venv with both (app suite),
   `npm ci` and tests in the PWA and in private-capture.
3. `alembic upgrade head` and `downgrade base` work from the new location against the test database.
4. The app starts, `GET /api/...` answers on a port chosen for the check (not 8001, 5174, 5175 or 5191), and the
   MCP endpoint answers `initialize`. Kiro stops only what it started.
5. The owner's `.env` is never read. Untracked local files (`.env`, `.local/`, `firebase-config.local.json`) are
   moved as files by name, and their contents are not opened.

## Out of scope

- SupportBu code, tables, routes or prompts (next spec).
- Splitting `models.py`, `repository.py` or `schemas.py` between base and app (Question 2).
- Splitting the deployment into services.
- Renaming the cloud resources (`contentbu-73210`, `contentbu-api`, secrets), the database names, the `cbt_` token
  prefix, the storage keys or the MCP server name.
- Any new feature.
